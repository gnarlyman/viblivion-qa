"""The ways to doors that stand off the paths of a room, as the ground there really is (AI-799).

Forty doors of the game are farther than a few steps from every path. One comes out of the shrine at Lake
Arrius into a tunnel without any: its handle opens a rock wall, and the paths begin behind that. For the
search for a way this door led nowhere, so batch1_good_026 to 029 walked back to the entrance of the shrine,
which had locked itself behind her, until they gave up.

From every such door the ground is searched once (`solid`), and what was found becomes a way of the path
grid. Where only something that moves is in the way, it counts if its switch is known. The gate then stands
across this way like any other.
"""

from __future__ import annotations

import json
import math
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path
from typing import Any

from vibqa.play import floorroute, ledges, levers, solid

VERSION = 1
REACH = (1200.0, 2600.0)  # so far around the door, and when that finds nothing
EDGE = 50.0  # of that map, where the ground ends
MOST = 6000.0  # what a way may cost
GOALS = 60  # points of the paths looked at, the nearest first
WORKERS = 6

# From where, to where, the cost, the spots by the way (see crossings.Row), and whether something that moves
# is on it.
Row = list[Any]


def off(nav: Any, world: Any) -> dict[int, list[tuple[float, ...]]]:
    """Where one stands before each door of a room that is on none of its paths."""
    out: dict[int, list[tuple[float, ...]]] = {}
    for cell, doors in floorroute._doors_by_cell(world).items():
        grid = nav.for_cell(cell) if cell in nav.interiors else None
        for rec in doors if grid is not None and grid.pts else ():
            front = floorroute._front(rec)
            if front and floorroute.part_at(grid, front) is None and front not in out.get(cell, ()):
                out.setdefault(cell, []).append(front)
    return out


def _between(placed: Any, cell: int, start: Any, goals: list[Any], rest: bool) -> tuple[int, Any] | None:
    """(which of these goals is the nearest on foot, the cost and the way)."""
    for reach in REACH:
        near = sorted((math.dist(p, start), g) for g, p in enumerate(goals)
                      if max(abs(p[0] - start[0]), abs(p[1] - start[1])) < reach - EDGE)[:GOALS]
        if near:
            ground = solid.surfaces(placed, None, None, cell, list(start), reach, rest=rest)
            if found := ground.ways(list(start), [list(goals[g]) for _, g in near], MOST):
                k = min(found, key=lambda k: found[k][0])
                return near[k][1], found[k]
    return None


def search(placed: Any, cell: int, fronts: list[Any], pts: list[Any]) -> list[Row]:
    """The way from each of these doors to the paths of its room, or to another of them."""
    out: list[Row] = []
    for n, front in enumerate(fronts):
        goals = [*pts, *fronts[:n], *fronts[n + 1:]]
        moves, got = False, _between(placed, cell, front, goals, rest=True)
        if got is None:
            moves, got = True, _between(placed, cell, front, goals, rest=False)
        if got is None:
            continue
        end, (cost, way) = goals[got[0]], got[1]
        out.append([list(front), list(end), cost, way, moves])
        if any(hop for _, hop in way):  # that was a way for one direction
            back = _between(placed, cell, end, [front], rest=not moves)
            if back:
                out.append([list(end), list(front), *back[1], moves])
    return out


def _room(job: tuple[Path, Path, int, list[Any], list[Any]]) -> list[Row]:
    esm, cache, cell, fronts, pts = job
    return search(solid.load(esm, cache), cell, fronts, pts)


def load(nav: Any, world: Any, master: Path, cache_dir: Path) -> dict[int, list[Row]]:
    """Of every room. Looked for once: it takes a quarter of a minute."""
    stat = Path(master).stat()
    source = f"{Path(master).name}_{stat.st_size}_{int(stat.st_mtime)}"
    cache = Path(cache_dir) / f"byways_{source}_v{VERSION}_{ledges.VERSION}_{solid.VERSION}.json"
    if cache.is_file():
        return {int(cell, 16): rows for cell, rows in json.loads(cache.read_text(encoding="utf-8")).items()}
    rooms = off(nav, world)
    jobs = [(Path(master), Path(cache_dir), cell, fronts, [tuple(p) for p in nav.for_cell(cell).pts])
            for cell, fronts in rooms.items()]
    found: dict[int, list[Row]] = {}
    if jobs:
        solid.load(Path(master), Path(cache_dir))  # one of them makes the map, not each
        with ProcessPoolExecutor(WORKERS) as pool:
            found = {job[2]: rows for job, rows in zip(jobs, pool.map(_room, jobs), strict=True) if rows}
    cache.parent.mkdir(parents=True, exist_ok=True)
    cache.write_text(json.dumps({f"{cell:08X}": rows for cell, rows in found.items()}, default=float),
                     encoding="utf-8")
    return found


def add(nav: Any, known: levers.Levers, found: dict[int, list[Row]]) -> levers.Levers:
    """Make them ways of the path grids. Returns the gates, of which some stand on such a way now."""
    cells, works = dict(known.cells), dict(known.works)
    for cell, rows in found.items():
        if (grid := nav.for_cell(cell)) is None:
            continue
        gates = [gate for gate in cells.get(cell, ()) if gate.at and gate.switches]
        across: dict[levers.Gate, tuple[Any, ...]] = {}
        ways, both = [], {(tuple(end), tuple(start)) for start, end, *_ in rows}
        for start, end, cost, way, moves in rows:
            if any(hop for _, hop in way) and (tuple(start), tuple(end)) not in both and (
                    floorroute._beside(grid, start) is not None):
                continue  # it counts as joined to the only path there, and a way down only would part them
            spots = [tuple(start), *(tuple(p) for p, _ in way), tuple(end)]
            chain = [[j for j in (i - 1, i + 1) if 0 <= j < len(spots)] for i in range(len(spots))]
            on = {gate: ends for gate in gates if (ends := levers._on_a_link(gate.at, spots, chain))}
            if on or not moves:
                across |= on
                ways.append([start, end, cost, way])
        for p in {tuple(p) for row in ways for p in row[:2]}:
            if not any(abs(grid.pts[n][2] - p[2]) <= 2.0 for _, n in grid.near(p[0], p[1], 2.0)):
                floorroute._point(grid, p)
        grid._index()
        floorroute.cross(grid, ways)
        if across:
            now = {gate: gate._replace(points=ends, at=None, first=True) for gate, ends in across.items()}
            cells[cell] = grid.gates = tuple(now.get(gate, gate) for gate in cells[cell])
            for gate in now:
                for switch in gate.switches:
                    works[switch.ref] = tuple(now.get(g, g) for g in works[switch.ref])
    return known._replace(cells=cells, works=works)
