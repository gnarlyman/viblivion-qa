"""Where one can step off a ledge onto another part of the same place (AI-661).

The way into Miscarcand is such a drop: off a walkway, 356 units down into the lower hall, where stairs lead
to the block that opens the gate above. The path data of the game knows nothing of it, for nobody but the
player falls on purpose. Here every floor that lies under or beside the paths of another part is looked at
with the solid things around it (`solid`), and a way that leads over one edge becomes a drop of the path grid.
It is a way down only, and still the last thing to try: any chain of doors comes first (see nav.plan).
Where no edge is on the way, the path data only left out a few steps, and they are joined.
"""

from __future__ import annotations

import json
import math
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from vibqa.play import esm_names, floorroute, levers, solid

VERSION = 3  # starting path parts include scripted gates and moving stairs
OUT, LOW, DEEP = 320.0, 60.0, 500.0  # units over the ground, and down. 600 hurts
REACH = 480.0
WORKERS = 8
TRIES = 6  # places looked at for each two parts
ROUND = 2.0  # so many times as far as straight there, and 300: a longer way is no step off a ledge
PRICE = 400.0  # of a way that the path data leaves out: nobody has walked it
RUN = (130.0, 100.0, 70.0)  # so far from the edge she comes down when she runs over it


def _over_edge(ground: solid.Surfaces, top: Any, low: Any) -> tuple[list[Any], list[Any] | None] | None:
    """(the points to the edge, where she lands and the points from there on). When no edge is on the way, all
    its points and None. None when there is no way, or a jump is on it."""
    found = ground.way(list(top), [(list(low), 0.0)], fall=DEEP)
    if found is None:
        return None
    way = [list(top), *found[1]]
    steps = list(zip(way, way[1:], strict=False))
    falls = [k for k, (a, b) in enumerate(steps, 1) if a[2] - b[2] > max(LOW, 1.2 * math.dist(a[:2], b[:2]))]
    far = sum(math.dist(a[:2], b[:2]) for a, b in steps)
    if len(falls) > 1 or far > ROUND * math.dist(top[:2], low[:2]) + 300.0 or any(
            b[2] - a[2] > max(solid.STEP, 1.2 * math.dist(a[:2], b[:2])) for a, b in steps):
        return None
    if not falls:
        return way[1:], None
    edge, land = way[falls[0] - 1], way[falls[0]]
    size = math.dist(edge[:2], land[:2]) or 1.0
    for run in RUN:
        x, y = (edge[k] + (land[k] - edge[k]) / size * run for k in (0, 1))
        out = next(([x, y, h] for h in ground.heights(x, y) if abs(h - land[2]) <= solid.STEP), None)
        if out and size < run and ground.clear(land, out) and (
                on := ground.way(out, [(list(low), 0.0)], fall=0)):
            return way[1:falls[0]], [out, *on[1]]
    return way[1:falls[0]], way[falls[0]:]


def search(placed: Any, cell: int, grid: Any) -> list[list[Any]]:
    """[point above, points to the edge, landing and points from there, point below] of this place. Where the
    path data leaves out a level way, [point, points between, None, point]."""
    part, whole, near = floorroute._parts(grid), floorroute._whole(grid), {}
    if len(set(part)) < 2:
        return []
    made = levers.split(grid)
    gates = {i for i in made.floor.of if i < len(part)} if made else set()
    on = {p: {to for to in floorroute._on_foot(grid, p)} for p in set(part)}
    for i, a in enumerate(grid.pts):
        for d, j in grid.near(a[0], a[1], OUT) if i not in gates else ():
            down = a[2] - grid.pts[j][2]
            # What parts two halves of one path is a gate: past that there is no level way.
            if (LOW if whole[i] == whole[j] else -LOW) <= down <= DEEP and part[i] != part[j] and (
                    part[j] not in on[part[i]] and j not in gates):
                near.setdefault((part[i], part[j]), []).append((d + abs(down) / 4, i, j))
    out, level = [], set()
    for rows in near.values():
        looked: list[Any] = []
        for _, i, j in sorted(rows):
            if any(math.dist(grid.pts[i], p) < 100.0 for p in looked):
                continue
            looked.append(grid.pts[i])
            ground = solid.surfaces(placed, None, None, cell, list(grid.pts[i]), REACH)
            got = _over_edge(ground, grid.pts[i], grid.pts[j])
            if got and (got[1] is not None or whole[i] != whole[j]):
                if got[1] is None and (part[j], part[i]) in level:
                    break  # there and back is one way
                level |= {(part[i], part[j])} if got[1] is None else set()
                out.append([grid.pts[i], *got, grid.pts[j]])
                break
            if len(looked) >= TRIES:
                break
    return out


_PLACED: list[solid.Placed] = []  # of one worker


def _begin(*files: Any) -> None:
    _PLACED[:] = [solid.load(*files)]


def _place(job: tuple[int, Any]) -> list[list[Any]]:
    return search(_PLACED[0], *job)


def load(nav: Any, master: Path, cache_dir: Path,
         plugins: Iterable[str | Path] | None = None) -> dict[int, list[list[Any]]]:
    """Of every interior. Looked for once: it takes half a minute."""
    cache = Path(cache_dir) / f"ledges_{esm_names.source(master, plugins)}_v{VERSION}_{solid.VERSION}.json"
    if cache.is_file():
        return {int(cell, 16): rows for cell, rows in json.loads(cache.read_text(encoding="utf-8")).items()}
    files = Path(master), Path(cache_dir), plugins
    solid.load(*files)  # one makes the map, not each worker
    split = {cell: grid for cell, grid in nav.interiors.items() if len(set(floorroute._parts(grid))) > 1}
    with ProcessPoolExecutor(WORKERS, initializer=_begin, initargs=files) as pool:
        found = {cell: rows for cell, rows in zip(split, pool.map(_place, split.items()), strict=True)
                 if rows}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({f"{cell:08X}": rows for cell, rows in found.items()}, default=float),
                     encoding="utf-8")
    return found


def add(nav: Any, found: dict[int, list[list[Any]]]) -> None:
    """Make them drops of the path grids: the points before the edge belong to the paths above, those from
    where she lands to the ones below."""
    for cell, rows in found.items():
        if (grid := nav.for_cell(cell)) is None:
            continue
        for top, before, after, low in rows:
            ends = [next((i for _, i in grid.near(p[0], p[1], 2.0) if abs(grid.pts[i][2] - p[2]) <= 2.0),
                         None) for p in (top, low)]
            if None in ends:
                continue
            if after is None:
                last = _joined(grid, ends[0], before)
                for i, j in ((last, ends[1]), (ends[1], last)):
                    grid.adj[i].append(j)
                    grid.gaps.add((i, j))
                    grid.found.add((i, j))
                    grid.risk[i, j] = PRICE
                continue
            edge, land = (_joined(grid, end, points) for end, points in zip(
                ends, (before, after[::-1]), strict=True))
            if edge not in grid.drops:
                grid.drops[edge] = land
                grid.found.add((edge, land))
        grid._index()


def _joined(grid: Any, end: int, points: list[Any]) -> int:
    """These points as a way that begins at `end`. Its last one."""
    for p in points:
        new = len(grid.pts)
        grid.pts.append(tuple(float(v) for v in p))
        grid.adj.append([end])
        grid.adj[end].append(new)
        end = new
    return end
