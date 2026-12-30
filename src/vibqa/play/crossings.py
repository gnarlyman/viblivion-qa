"""The ways between the paths of a plane of Oblivion or a town, as the ground there really is (AI-685).

The paths of such a land lie in pieces. Two of them counted as one place when a short and gentle gap parted
them, whatever lay in between. In the plane behind the Great Gate a broken bridge and the walls of the towers
did: from the ground there `rt_life_33` was sent to a door 1,800 units above it, by way of the end of that
bridge, while the door that leads up was 60 units away.

Every gap is walked once on the map of the floors (`solid`), the drops and jumps with it, and what was found
is kept in a file.

Towns have such gaps at their inner gates. The two halves of the Arcane University meet only there, and no
path says so: rt_shara_47 was led along the wall to where the other half is nearest, and into it (AI-694).
"""

from __future__ import annotations

import json
import math
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from vibqa.play import esm_names, floorroute, solid

VERSION = 5
NEAR, DEEP, RISE = 1500.0, 1000.0, 0.7  # how far apart two paths may be, how far down and how steep up
ROOM = 300.0  # the map reaches so much farther, for the way round
APART = 400.0  # of two starts nearer to each other than this one is enough
MOST = 4000.0  # what a way may cost
WORKERS = 8
TOWN = 4000  # points of paths at most. Of Cyrodiil and the Shivering Isles it would take hours

# From which point of the paths, to which, the cost, and the spots by the way, each with whether she jumps or
# falls to it.
Row = list[Any]


def search(ground: Callable[[list[float]], solid.Surfaces], pts: list[Any], parts: list[int],
           barred: Callable[[Any, Any], bool] = lambda a, b: False) -> list[Row]:
    """The cheapest way from each part of the paths to each other one near it. Parts that one can walk between
    are one from then on."""
    group = {part: part for part in parts}

    def of(i: int) -> int:
        part = parts[i]
        while group[part] != part:
            part = group[part]
        return part

    near: dict[int, list[tuple[float, int]]] = {}
    for i, a in enumerate(pts):
        near[i] = sorted((math.dist(a, b), j) for j, b in enumerate(pts) if parts[i] != parts[j]
                         and (d := math.dist(a[:2], b[:2])) <= NEAR
                         and -DEEP <= b[2] - a[2] <= max(RISE * d, solid.JUMP))
    best: dict[tuple[int, int], Row] = {}
    begun: list[int] = []
    for i in sorted((i for i in near if near[i]), key=lambda i: near[i][0]):
        goals = [j for _, j in near[i] if of(j) != of(i)]
        if not goals or any(parts[k] == parts[i] and math.dist(pts[k], pts[i]) < APART for k in begun):
            continue
        begun.append(i)
        reached = ground(pts[i]).ways(list(pts[i]), [list(pts[j]) for j in goals], MOST)
        for g, (cost, way) in sorted(reached.items(), key=lambda row: row[1][0]):
            j, spots = goals[g], [pts[i], *(p for p, _ in way), pts[goals[g]]]
            if any(barred(a, b) for a, b in zip(spots, spots[1:], strict=False)):
                continue
            pair = parts[i], parts[j]
            if pair not in best or cost < best[pair][2]:
                best[pair] = [i, j, cost, way]
            if not any(hop for _, hop in way):
                group[of(j)] = of(i)
    return list(best.values())


def _plane(job: tuple[Path, Path, Any, int]) -> list[Row]:
    """Of one land, in a process of its own."""
    from vibqa.play import ground, levers, navgrid, world

    *files, space = job
    nav, places = navgrid.load(*files), world.load(*files)
    floorroute.gated(nav, levers.load(files[0], files[2]).walls)
    floorroute.bridge(nav, places)
    grid, land, placed = nav.for_world(space), ground.load(*files), solid.load(*files)
    cell = next(cell for cell, row in places._cells.items() if row.world == space)
    hot = places.lava(cell)
    walls = floorroute.walls(grid)
    rows = search(
        lambda p: solid.surfaces(placed, land, space, cell, list(p), NEAR + ROOM,
                                 -math.inf if hot is None else hot + 10.0),
        grid.pts, floorroute.pieces(grid),
        lambda a, b: any(floorroute._through(gate, a, b) for gate in walls))
    return [[list(grid.pts[i]), list(grid.pts[j]), cost, way] for i, j, cost, way in rows]


def load(nav: Any, world: Any, master: Path, cache_dir: Path,
         plugins: Iterable[str | Path] | None = None) -> dict[int, list[Row]]:
    """Of every plane and town. Looked for once: it takes a few minutes."""
    cache = Path(cache_dir) / f"crossings_{esm_names.source(master, plugins)}_v{VERSION}_{solid.VERSION}.json"
    found: dict[int, list[Row]] = {}
    if cache.is_file():
        found = {int(space, 16): rows
                 for space, rows in json.loads(cache.read_text(encoding="utf-8")).items()}
    lands = {row.world: world.plane(cell) for cell, row in world._cells.items() if row.world is not None}
    spaces = sorted(space for space, plane in lands.items() if space not in found
                    and (grid := nav.for_world(space)) is not None and (plane or len(grid.pts) <= TOWN)
                    and len(set(floorroute.pieces(grid))) > 1)
    if not spaces:
        return found
    files = Path(master), Path(cache_dir), plugins
    with ProcessPoolExecutor(WORKERS) as pool:
        found |= dict(zip(spaces, pool.map(_plane, [(*files, s) for s in spaces]), strict=True))
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({f"{space:08X}": rows for space, rows in found.items()}, default=float),
                     encoding="utf-8")
    return found


def add(nav: Any, world: Any, found: dict[int, list[Row]]) -> None:
    """Make them ways of the path grids."""
    floorroute.bridge(nav, world)
    for space, rows in found.items():
        if (grid := nav.for_world(space)) is not None:
            floorroute.cross(grid, rows)
    floorroute.in_pieces(world, found)
