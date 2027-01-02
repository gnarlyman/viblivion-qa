"""Which floor of a room, a cave or a tower a spot is on, and the ways from its doors to its paths.

The path data of a place are lines. What one can walk on is more than those, and two spots that are near each
other may be on two floors. So the floors of each place are laid out once as they really are (`solid`): all
spots that one can walk between are one floor, and a floor counts when a path or a door is on it.

A door from which no straight line leads to the paths gets the way there that the floors show. Where only
something that moves is in the way, it counts if its switch is known, and that gate then stands across the way
like any other.

Some lines of the paths run through a wall. Of the 44 that were only supposed (see `navgrid._join_gaps`) 16
do, like the one behind the entrance of Lindai. Those are no way, until something moves there. A line that the
game has keeps its place, at its full price where the paths also lead round it. The ways over the floors are
looked for as if there was no such line.

Looked for once for each master file, and kept.
"""

from __future__ import annotations

import json
import math
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from functools import cache, cached_property
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from vibqa.play import esm_names, floorroute, levers, navgrid, solid
from vibqa.play.nav import pathside

VERSION = 2
TILE = 64.0
WIDE = 1 << 20  # more squares than any place is wide
MARGIN = 300.0  # of the map round the paths and doors of a place
ROOM = 1500.0  # and so far over and under them
MOST = 6000.0  # what a way may cost
ASIDE = 200.0  # and so much more than twice the line, one round what stands on it
GOALS = 60  # points of the paths looked at, the nearest first
WORKERS = 12

# From where, to where, the cost, the spots by the way (see crossings.Row), and whether something that moves
# is on it.
Row = list[Any]
Point = tuple[float, float, float]


class Floors:
    """The floors of one place."""

    def __init__(self, tiles: Any, nodes: dict[int, list[int]]) -> None:
        """`tiles`: rows of (i, j, height, floor). `nodes`: the points of the paths on each floor."""
        self.nodes, self._rows = nodes, tiles

    @cached_property
    def _tiles(self) -> tuple[np.ndarray, np.ndarray]:
        """The rows in the order of their squares, and the number of the square of each."""
        square = self._rows[:, 0].astype(np.int64) * WIDE + self._rows[:, 1].astype(np.int64)
        order = np.argsort(square, kind="stable")
        return square[order], self._rows[order]

    def at(self, p: Any) -> int | None:
        """The floor under this spot, or under what it lies on: a table, a shelf."""
        i, j = (math.floor(v / TILE) for v in p[:2])
        squares, rows = self._tiles
        near = []
        for a in (-1, 0, 1):  # three squares side by side are numbered one after the other
            first, last = np.searchsorted(squares, ((i + a) * WIDE + j - 1, (i + a) * WIDE + j + 2))
            near += [(max(abs(a), abs(int(y) - j)), abs(z - p[2]), int(floor))
                     for _, y, z, floor in rows[first:last].tolist()
                     if -solid.BODY <= z - p[2] <= solid.STEP]
        return min(near, default=(0, 0.0, None))[2]


class Room(NamedTuple):
    tiles: np.ndarray
    nodes: dict[int, list[int]]
    ways: list[Row]
    walled: list[list[int]] = []  # two points of the paths each, with a wall on the line between them


def _floors(ground: solid.Surfaces) -> dict[tuple[int, int, float], int]:
    """The floor of every spot: those that one can walk between are one."""
    net = ground._net
    of = [-1] * len(net.spots)
    for first in range(len(of)):
        if of[first] < 0:
            of[first], todo = first, [first]
            while todo:
                for to, _ in net.walks(todo.pop()):
                    if of[to] < 0:
                        of[to] = first
                        todo.append(to)
    return dict(zip(net.spots, of, strict=True))


def _way(ground: solid.Surfaces, start: Point, goals: list[Point], fall: float = solid.FALL
         ) -> tuple[Point, float, Any] | None:
    """The nearest of these goals on foot, the cost and the way there."""
    near = sorted(goals, key=lambda p: math.dist(p, start))[:GOALS]
    found = ground.ways(list(start), [list(p) for p in near], MOST, fall)
    if not found:
        return None
    k = min(found, key=lambda k: found[k][0])
    return near[k], *found[k]


def _row(start: Point, found: tuple[Point, float, Any], moves: bool) -> Row:
    return [list(start), list(found[0]), found[1], found[2], moves]


def ways(still: Callable[..., solid.Surfaces], bare: solid.Surfaces, pts: list[Point], fronts: list[Point]
         ) -> list[Row]:
    """The ways from the doors of a place to its paths, or to another door. `still()`: the floors with what
    can move at its place, or `still(a, b)`: those round these two spots. `bare`: the floors without it."""
    out: list[Row] = []
    for n, front in enumerate(fronts):
        next_to = min(pts, key=lambda p: math.dist(p, front))
        if still(front, next_to).clear(list(front), list(next_to)):
            continue
        goals = [*pts, *fronts[:n], *fronts[n + 1:]]
        moves, ground, got = False, still(), _way(still(), front, goals)
        if got is None:
            moves, ground, got = True, bare, _way(bare, front, goals)
        if got is None:
            continue
        out.append(_row(front, got, moves))
        if any(hop for _, hop in got[2]) and (back := _way(ground, got[0], [front])):  # else one way only
            out.append(_row(got[0], back, moves))
    return out


def leads(placed: Any, cell: int, row: Row) -> bool:
    """Whether one gets along this way there, as far as it depends on what never moves."""
    spots = np.array([row[0], *(p for p, _ in row[3]), row[1]])
    low, high = spots.min(0).tolist(), spots.max(0).tolist()
    x, y = (low[0] + high[0]) / 2, (low[1] + high[1]) / 2
    reach = max(high[0] - low[0], high[1] - low[1]) / 2 + MARGIN
    faces = solid.around(placed, None, cell, x, y, reach, low[2] - ROOM, high[2] + ROOM)
    ground = solid.Surfaces(faces, x, y, reach)
    return bool(ground.ways(row[0], [row[1]], MOST, solid.FALL))


def joins(ground: solid.Surfaces, pts: list[Point], part: list[int], nodes: dict[int, list[int]]
          ) -> list[Row]:
    """Between pieces of the paths that lie on one floor: the path data only left out a few steps."""
    out, whole = [], {p: p for p in part}

    def root(p: int) -> int:
        while whole[p] != p:
            p = whole[p]
        return p

    for on in nodes.values():
        while len(pieces := {root(part[i]) for i in on}) > 1:
            least = min(pieces, key=lambda p: (sum(root(part[i]) == p for i in on), p))
            own, rest = ([i for i in on if (root(part[i]) == least) is mine] for mine in (True, False))
            start = min(own, key=lambda i: min(math.dist(pts[i], pts[j]) for j in rest))
            found = _way(ground, pts[start], [pts[j] for j in rest], 0.0)
            if found:
                out.append(_row(pts[start], found, False))
            whole[least] = next(root(part[j]) for j in rest if not found or pts[j] == found[0])
    return out


def walled(ground: solid.Surfaces, pts: list[Point], adj: list[list[int]]) -> list[list[int]]:
    """The links of the paths that nobody can walk, not even with some steps aside."""
    out = []
    for i, j in ((i, j) for i, row in enumerate(adj) for j in row if i < j):
        ends = list(pts[i]), list(pts[j])
        both = ends, ends[::-1]
        most = 2 * math.dist(*ends) + ASIDE
        if all(ground.clear(a, b) is False for a, b in both) and not any(
                ground.ways(a, [b], most) for a, b in both):
            out.append([i, j])
    return out


def lay_out(placed: Any, cell: int, pts: list[Point], part: list[int], fronts: list[Point],
            adj: list[list[int]] | tuple = ()) -> Room | None:
    """The floors of one place, and what they add to its paths."""
    low, high = (pick(np.array([*pts, *fronts])[:, :3], axis=0) for pick in (np.min, np.max))
    x, y = ((low + high) / 2).tolist()[:2]
    reach, span = float((high - low)[:2].max()) / 2 + MARGIN, (low[2] - ROOM, high[2] + ROOM)
    bare = solid.Surfaces(solid.around(placed, None, cell, x, y, reach, *span), x, y, reach)
    if not bare.floors:
        return None

    @cache
    def still(*spots: Point) -> solid.Surfaces:
        u, v, wide = x, y, reach
        if spots:
            a, b = spots
            u, v, wide = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2, math.dist(a[:2], b[:2]) / 2 + TILE
        return solid.Surfaces(solid.around(placed, None, cell, u, v, wide, *span, True), u, v, wide)

    of = _floors(bare)

    def floor(p: Point) -> int | None:
        spots = bare._near(list(p), 60.0, 90.0, 2)
        return of[spots[0]] if spots else None

    nodes: dict[int, list[int]] = defaultdict(list)
    for i, p in enumerate(pts):
        if (f := floor(p)) is not None:
            nodes[f].append(i)
    kept = {*nodes, *(f for p in fronts if (f := floor(p)) is not None)}
    name = {f: n for n, f in enumerate(sorted(kept))}
    tiles: dict[tuple[int, int, int], list[float]] = defaultdict(list)
    for spot, f in of.items():
        if f in name:
            x, y, z = bare.spot(*spot)
            levels = tiles[math.floor(x / TILE), math.floor(y / TILE), name[f]]
            if not any(abs(z - level) <= solid.STEP for level in levels):
                levels.append(z)
    rows = [(i, j, z, f) for (i, j, f), levels in tiles.items() for z in levels]
    lines = walled(bare, pts, adj)
    part = _parts(adj, lines) if lines else part
    return Room(np.array(rows, np.float32).reshape(-1, 4), {name[f]: on for f, on in nodes.items()},
                [*ways(still, bare, pts, fronts), *joins(bare, pts, part, nodes)], lines)


_PLACED: list[solid.Placed] = []  # of one worker


def _begin(*files: Any) -> None:
    _PLACED[:] = [solid.load(*files)]


def _room(job: tuple[int, list[Point], list[int], list[Point], list[list[int]]]) -> Room | None:
    return lay_out(_PLACED[0], *job)


def _bake(nav: Any, world: Any, *files: Any) -> dict[int, Room]:
    jobs = []
    for cell, grid in nav.interiors.items():
        if grid.pts:
            doors = (floorroute._front(rec) for rec in floorroute._doors_by_cell(world).get(cell, ()))
            jobs.append((cell, [tuple(p) for p in grid.pts], floorroute._whole(grid),
                         list(dict.fromkeys(p for p in doors if p)), grid.adj))
    jobs.sort(key=lambda job: -len(job[1]))  # the big ones first
    with ProcessPoolExecutor(WORKERS, initializer=_begin, initargs=files) as pool:
        return {job[0]: room for job, room in zip(jobs, pool.map(_room, jobs, chunksize=2), strict=True)
                if room}


def load(nav: Any, world: Any, master: Path, cache_dir: Path,
         plugins: Iterable[str | Path] | None = None) -> dict[int, Room]:
    """Of every place with paths."""
    cache = Path(cache_dir) / f"rooms_{esm_names.source(master, plugins)}_v{VERSION}_{solid.VERSION}.npz"
    if not cache.is_file():
        files = Path(master), Path(cache_dir), plugins
        solid.load(*files)  # one makes the map, not each worker
        found = _bake(nav, world, *files)
        ends = np.cumsum([0, *(len(room.tiles) for room in found.values())])
        rest = json.dumps([[cell, int(end), list(room.nodes.items()), room.ways, room.walled]
                           for (cell, room), end in zip(found.items(), ends[1:], strict=True)], default=float)
        cache.parent.mkdir(parents=True, exist_ok=True)
        new = cache.with_suffix(f".{uuid.uuid4().hex}.tmp")  # another session may be reading
        with new.open("wb") as out:
            np.savez_compressed(out, tiles=np.concatenate([np.zeros((0, 4), np.float32), *(
                room.tiles for room in found.values())]), rest=np.array(rest))
        new.replace(cache)
    with np.load(cache) as data:
        tiles, rows = data["tiles"], json.loads(str(data["rest"]))
    begin, out = 0, {}
    for cell, end, nodes, found_ways, lines in rows:
        out[cell] = Room(tiles[begin:end], {f: on for f, on in nodes}, found_ways, lines)
        begin = end
    return out


def _stairs(gate: levers.Gate, grid: Any, room: Room) -> tuple[Point, Point] | None:
    """A moving staircase leaves a door on a floor with no path. Require both landings
    within the mesh, with a path at the top and one unambiguous floor below."""
    if not gate.stairs:
        return None
    low, high = gate.stairs
    top = gate.switches[0].pos
    paths = [p for p in grid.pts if abs(p[2] - high[2]) <= solid.STEP and
             all(low[i] <= p[i] <= high[i] for i in (0, 1))]
    if not paths:
        return None
    landings: dict[int, list[Point]] = defaultdict(list)
    for i, j, z, floor in room.tiles.tolist():
        x, y = (i + 0.5) * TILE, (j + 0.5) * TILE
        if (not room.nodes.get(int(floor)) and low[2] <= z < high[2] - solid.STEP
                and low[0] <= x <= high[0] and low[1] <= y <= high[1]):
            landings[int(floor)].append((x, y, z))
    if len(landings) != 1:
        return None
    return (min(paths, key=lambda p: math.dist(p, top)),
            min(next(iter(landings.values())), key=lambda p: math.dist(p, top)))


def _parts(adj: list[list[int]], lines: list[list[int]]) -> list[int]:
    """The pieces of the paths without these lines."""
    shut = {(i, j) for a, b in lines for i, j in ((a, b), (b, a))}
    return floorroute._parts_of([[j for j in row if (i, j) not in shut] for i, row in enumerate(adj)])


def _go_round(grid: Any, lines: list[list[int]]) -> None:
    """No way through these walls where it was only supposed, or where the paths lead round. Any other line of
    the game is all there is, and the floors may be wrong."""
    part = _parts(grid.adj, lines)
    for a, b in lines:
        if (a, b) in grid.gaps:
            grid.block(grid.pts[a], grid.pts[b])
        elif part[a] == part[b]:
            grid.risk[a, b] = grid.risk[b, a] = navgrid.BLOCKED[-1]


def add(nav: Any, known: levers.Levers, found: dict[int, Room]) -> levers.Levers:
    """Tell the path grids their floors, and make the ways a part of them. Returns the gates, of which some
    stand on such a way now."""
    cells, works = dict(known.cells), dict(known.works)
    for cell, room in found.items():
        if (grid := nav.for_cell(cell)) is None:
            continue
        gates = [gate for gate in cells.get(cell, ()) if gate.at and gate.switches]
        across: dict[levers.Gate, tuple[Any, ...]] = {}
        new = []
        for start, end, cost, way, moves in room.ways:
            spots = [tuple(start), *(tuple(p) for p, _ in way), tuple(end)]
            chain = [[j for j in (i - 1, i + 1) if 0 <= j < len(spots)] for i in range(len(spots))]
            on = {gate: ends for gate in gates if (ends := pathside.on_a_link(gate.at, spots, chain))}
            if on or not moves:
                across |= on
                new.append([start, end, cost, way])
        for gate in gates:
            if gate not in across and (ends := _stairs(gate, grid, room)):
                across[gate] = ends
                new.append([*ends, math.dist(*ends), []])
        first = len(grid.pts)
        for p in {tuple(p) for row in new for p in row[:2]}:
            if not any(abs(grid.pts[n][2] - p[2]) <= 2.0 for _, n in grid.near(p[0], p[1], 2.0)):
                floorroute._point(grid, p)
        grid._index()
        floorroute.lay(grid, new)
        _go_round(grid, room.walled)
        floors = Floors(room.tiles, defaultdict(list, {f: list(on) for f, on in room.nodes.items()}))
        for i in range(first, len(grid.pts)):
            if (f := floors.at(grid.pts[i])) is not None:
                floors.nodes[f].append(i)
        floorroute.on_floors(grid, floors)
        if across:
            now = {gate: gate._replace(points=ends, at=None, first=True) for gate, ends in across.items()}
            cells[cell] = grid.gates = tuple(now.get(gate, gate) for gate in cells[cell])
            for gate in now:
                for switch in gate.switches:
                    works[switch.ref] = tuple(now.get(g, g) for g in works[switch.ref])
    return known._replace(cells=cells, works=works)
