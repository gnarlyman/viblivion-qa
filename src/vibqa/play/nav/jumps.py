"""Where one jumps from one part of a room or a cave to another.

Nobody but the player jumps, so the path data of the game says nothing of it. The Shrine of the Crusader is
built for it: up a broken ledge behind its entrance, over a gap in the Lost Catacombs, down to the Helm. All
three counted as places that no way leads to. The floors are looked at as they are (`solid`), like those of a
land of Oblivion (`crossings`), and a jump becomes a drop of the path grid: a way in this direction only.

It is looked for between two parts only when no path, no gate and no ledge (`ledges`) leads from one to the
other, the cheapest first. A gate that opens from one side only leads nowhere from the other. In Fanacas the
way to the statue goes over the rail of a gallery, and comes back through such a gate (AI-1192).
"""

from __future__ import annotations

import json
import uuid
from collections import defaultdict
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np

from vibqa.play import crossings, esm_names, floorroute, levers, solid
from vibqa.play.nav import pathside, rooms

VERSION = 2
WORKERS = 8


def _led_to(ways: dict[int, set[int]], part: int) -> set[int]:
    """All parts that one gets to from this one."""
    found, todo = {part}, [part]
    while todo:
        new = ways[todo.pop()] - found
        found |= new
        todo += new
    return found


def search(placed: Any, cell: int, grid: Any) -> list[crossings.Row]:
    """From where to where one jumps in this place, as rows of `crossings`."""
    part = floorroute._parts(grid)
    ways: dict[int, set[int]] = defaultdict(set)
    for p in set(part):
        ways[p].update(levers.beyond(grid, p, falls=False))
    for i, j in grid.drops.items():
        ways[part[i]].add(part[j])
    parts = set(part)
    if all(_led_to(ways, p) == parts for p in parts):
        return []
    pts = np.array([p[:3] for p in grid.pts])
    low, high = pts.min(axis=0), pts.max(axis=0)
    x, y = ((low + high) / 2).tolist()[:2]
    reach = float((high - low)[:2].max()) / 2 + rooms.MARGIN
    around = solid.around(placed, None, cell, x, y, reach, low[2] - rooms.ROOM, high[2] + rooms.ROOM, True)
    ground = solid.Surfaces(around, x, y, reach)
    out = []
    shut = levers.split(grid)
    gates = [gate.leaf or gate.points[0] for gate in shut.walls if gate.leaf or gate.points] if shut else []
    # A point that a shut gate closes may lie on either side of it.
    use = [i for i in range(len(part)) if not (shut and shut.floor.of.get(i) in shut.walls)]

    def barred(a: Any, b: Any) -> bool:
        """The leaf of a gate is not always on the map, and its doorway looks open then."""
        return any(pathside.nearest(a, b, leaf)[1] <= levers.BLOCKS for leaf in gates)

    found = crossings.search(lambda _: ground, [grid.pts[i] for i in use], [part[i] for i in use], barred)
    for i, j, cost, way in sorted(([use[i], use[j], *rest] for i, j, *rest in found), key=lambda row: row[2]):
        if part[j] not in _led_to(ways, part[i]):
            ways[part[i]].add(part[j])
            if not any(hop for _, hop in way):
                ways[part[j]].add(part[i])
            out.append([list(grid.pts[i]), list(grid.pts[j]), cost, way])
    return out


_PLACED: list[solid.Placed] = []  # of one worker


def _begin(*files: Any) -> None:
    _PLACED[:] = [solid.load(*files)]


def _place(job: tuple[int, Any]) -> list[crossings.Row]:
    return search(_PLACED[0], *job)


def load(nav: Any, master: Path, cache_dir: Path,
         plugins: Iterable[str | Path] | None = None) -> dict[int, list[crossings.Row]]:
    """Of every interior whose paths lie in pieces. Looked for once."""
    cache = Path(cache_dir) / f"jumps_{esm_names.source(master, plugins)}_v{VERSION}_{solid.VERSION}.json"
    if cache.is_file():
        return {int(cell, 16): rows for cell, rows in json.loads(cache.read_text(encoding="utf-8")).items()}
    files = Path(master), Path(cache_dir), plugins
    solid.load(*files)  # one makes the map, not each worker
    split = sorted(((cell, grid) for cell, grid in nav.interiors.items()
                    if len(set(floorroute._parts(grid))) > 1), key=lambda job: -len(job[1].pts))
    with ProcessPoolExecutor(WORKERS, initializer=_begin, initargs=files) as pool:
        found = {cell: rows for (cell, _), rows in zip(split, pool.map(_place, split), strict=True) if rows}
    cache.parent.mkdir(parents=True, exist_ok=True)
    new = cache.with_suffix(f".{uuid.uuid4().hex}.tmp")  # another session may be reading
    new.write_text(json.dumps({f"{cell:08X}": rows for cell, rows in found.items()}, default=float),
                   encoding="utf-8")
    new.replace(cache)
    return found


def add(nav: Any, found: dict[int, list[crossings.Row]]) -> None:
    """Make them ways of the path grids."""
    for cell, rows in found.items():
        if (grid := nav.for_cell(cell)) is not None:
            floorroute.lay(grid, rows)
