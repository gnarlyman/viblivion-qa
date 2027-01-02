"""Which places of the open air one walks to, and which only doors lead to.

From every load door outdoors the floors are followed on foot (`solid`), over steps and slopes as the engine
allows them. A door whose floor comes to the land, or to a path that does, is on the ground. The others stand
on an island: a balcony, a roof, the deck of a ship. All that lies on the same floor belongs to it, and one
gets there through its doors.

The path data also leave pieces of the land unjoined that one can walk between, like the bridge at the Arcane
University and the hill below it. Such a piece with a door or a place of the map on it gets the way that the
floors show. On the mountain of Boethia's Shrine it is a long one, and some of it goes by jumps.

And a door may stand in a yard, with the nearest points of the paths behind its walls. It gets the way that
leads to it, and the search takes no other.

Looked for once for each master file, and kept.
"""

from __future__ import annotations

import json
import math
import uuid
from collections import Counter, defaultdict
from collections.abc import Callable, Iterable
from concurrent.futures import ProcessPoolExecutor
from functools import cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import crossings, esm_names, floorroute, solid
from vibqa.play.ground import DEEP

VERSION = 4
NEAR, REACH = 400.0, 1400.0  # of the floor map round a door: most are on the ground at the first look
TILE = 64.0
WORKERS = 8
PIECE = 3000.0  # the farthest map for the way from one piece of the paths to the rest
ROUND = 800.0  # so much wider than straight there, for the way round
TRIES = 4  # starts looked at in each piece
WIDE = 10000.0  # the map for a piece that none of those joins. It leaves out what she would swim over
LONG = 300.0  # a way this much longer than twice the straight leg goes round a wall
MOST = 4000.0  # what the way to a door may cost
NODES = 40  # points of the paths looked at for it, the nearest first

Point = tuple[float, float, float]
Tiles = dict[tuple[int, int], tuple[float, ...]]


class Island(NamedTuple):
    space: int  # the worldspace
    doors: frozenset[int]
    tiles: Tiles  # the heights of its floor
    down: bool  # whether a fall that hurts nobody leads off it

    def holds(self, p: Any) -> bool:
        i, j = (math.floor(v / TILE) for v in p[:2])
        return any(abs(z - p[2]) <= solid.BODY for a in (-1, 0, 1) for b in (-1, 0, 1)
                   for z in self.tiles.get((i + a, j + b), ()))

    def squares(self, size: float) -> set[tuple[int, int]]:
        """The squares of the land that it may be stood on in."""
        return {(math.floor((i + a) * TILE / size), math.floor((j + b) * TILE / size)) for i, j in self.tiles
                for a in (-1, 2) for b in (-1, 2)}


class Outside(NamedTuple):
    islands: tuple[Island, ...] = ()
    ways: dict[int, list[crossings.Row]] = {}  # by worldspace, between pieces of its paths
    doors: dict[int, list[crossings.Row]] = {}  # and the only ways to the spots before doors, from there


def _tiles(spots: Iterable[Any]) -> Tiles:
    found: dict[tuple[int, int], list[float]] = defaultdict(list)
    for x, y, z in spots:
        levels = found[math.floor(x / TILE), math.floor(y / TILE)]
        if not any(abs(z - level) <= solid.STEP for level in levels):
            levels.append(round(float(z), 1))
    return {at: tuple(levels) for at, levels in found.items()}


class _Land:
    """The land and the paths of one worldspace, to tell what is on the ground."""

    def __init__(self, height: Any, grid: Any) -> None:
        self.height, self.grid = height, grid
        self._sound: dict[int, bool] = {}

    def under(self, p: Any) -> bool:
        floor = self.height(p[0], p[1])
        return floor is not None and abs(p[2] - floor) <= solid.SAME

    def leads(self, node: int) -> bool:
        """Whether the paths lead from this point of them to the land."""
        seen, todo = {node}, [node]
        while todo and node not in self._sound:
            at = todo.pop()
            p = self.grid.pts[at]
            floor = self.height(p[0], p[1])
            if self._sound.get(at) or floor is not None and abs(p[2] - floor) <= solid.STEP:
                self._sound[node] = True
            new = [j for j in self.grid.adj[at] if j not in seen]
            seen.update(new)
            todo += new
        return self._sound.setdefault(node, False)


def _at_end(ground: solid.Surfaces, p: Any) -> bool:
    """Whether this spot is at the end of the map."""
    column = ground.column(p[0], p[1])
    return min(column) < 2 or max(column) > ground.n - 3


def follow(ground: solid.Surfaces, start: Any, land: _Land, fall: float = 0.0) -> tuple[list[Any], Any]:
    """The spots she gets to from there, and the first of them that is on the ground or at the end of this
    map, if any: beyond that nobody looks."""
    nodes = defaultdict(list)
    if land.grid is not None:
        for _, i in land.grid.near(start[0], start[1], REACH):
            if column := ground.column(*land.grid.pts[i][:2]):
                nodes[column].append(i)
    out = []
    for p in ground.reached(list(start), fall):
        if _at_end(ground, p) or land.under(p) or any(
                abs(land.grid.pts[i][2] - p[2]) <= solid.BODY and land.leads(i)
                for i in nodes.get(ground.column(p[0], p[1]), ())):
            return out, p
        out.append(p)
    return out, None


def island(ground: solid.Surfaces, at: Any, land: _Land) -> tuple[Tiles, bool] | None:
    """The island this spot is on: its floor, and whether a harmless fall leads off it. None on the ground, or
    where a jump leads up to it from there."""
    spots, end = follow(ground, at, land)
    if end or not spots:
        return None
    _, below = follow(ground, at, land, solid.JUMP)
    if below and ground.way(below, [(list(at), 0.0)], fall=0.0):
        return None
    return _tiles(spots), follow(ground, at, land, solid.FALL)[1] is not None


def join(ground: Any, pts: list[Any], piece: list[int], rest: Any) -> list[crossings.Row]:
    """The way from a piece of the paths to the rest of them, on foot. Where the widest map shows none, the
    way there and the one back by jumps and harmless falls. `piece` begins with the point at its door or
    place, `rest(p, far)` gives those near a point, the nearest first, and `ground(p, reach)` the floors."""
    starts = sorted((near[0][0], i, near) for i in piece if (near := rest(pts[i], PIECE)))
    near = {i: (far, goals) for far, i, goals in starts}
    for i in _spread(pts, [i for _, i, _ in starts]):
        reach = min(near[i][0] + ROUND, PIECE)
        if row := _on_foot(ground(pts[i], reach), pts, i, _inside(pts, pts[i], near[i][1], reach)):
            return [row]
    # Each start has a map of its own: whether a ledge can be jumped onto hangs on where its columns lie.
    for i in _spread(pts, sorted(piece, key=lambda i: math.dist(pts[i], pts[piece[0]]))):
        goals = _inside(pts, pts[i], rest(pts[i], 1.5 * WIDE), WIDE)
        if not goals:
            continue
        floors = ground(pts[i], WIDE)
        if row := _on_foot(floors, pts, i, goals):
            return [row]
        if found := floors.way(list(pts[i]), [(list(pts[j]), 0.0) for j in goals]):
            ends = list(pts[i]), list(pts[goals[found[0]]])
            rows = [[a, b, *way] for a, b in (ends, ends[::-1])
                    if (way := floors.ways(a, [b], math.inf).get(0))]
            if len(rows) == 2:
                return rows
    return []


def _spread(pts: list[Any], order: list[int]) -> list[int]:
    """The first of these points that lie apart from each other, TRIES at most."""
    out: list[int] = []
    for i in order:
        if len(out) < TRIES and all(math.dist(pts[i], pts[k]) >= crossings.APART for k in out):
            out.append(i)
    return out


def _inside(pts: list[Any], at: Any, near: list[tuple[float, int]], reach: float) -> list[int]:
    """Those of the points `near` this spot that are on its map."""
    return [j for _, j in near if max(abs(pts[j][k] - at[k]) for k in (0, 1)) < reach - TILE]


def _on_foot(floors: solid.Surfaces, pts: list[Any], i: int, goals: list[int]) -> crossings.Row | None:
    found = floors.way(
        list(pts[i]), [(list(pts[j]), 0.0) for j in goals], fall=0.0, leaps=False) if goals else None
    if not found:
        return None
    g, way, cost = found
    return [list(pts[i]), list(pts[goals[g]]), cost, [[p, False] for p in way[:-1]]]


def only_way(ground: solid.Surfaces, front: Any, pts: list[Any], main: Callable[[int], bool]
             ) -> list[crossings.Row]:
    """The way from the spot before a door to the paths, and the one back where a leap makes them differ. None
    where the straight leg to the nearest point (the first of `pts`) will do, or no way leads back. `main`:
    whether that point is on the paths that lead everywhere."""
    found = ground.ways(list(front), pts, MOST)
    if not found or 0 in found and found[0][0] <= 2 * math.dist(front, pts[0]) + LONG:
        return []
    for fall, leaps in ((0.0, False), (solid.FALL, True)):
        found = ground.ways(list(front), pts, MOST, fall, leaps)
        for k in sorted(found, key=lambda k: (not main(k), found[k][0])):
            row = [list(front), list(pts[k]), *found[k]]
            if not any(hop for _, hop in found[k][1]):
                return [row]
            if back := ground.ways(list(pts[k]), [list(front)], MOST).get(0):
                return [row, [row[1], row[0], *back]]
    return []


_KNOWN: dict[str, Any] = {}  # of one worker


def _begin(*files: Any) -> None:
    from vibqa.play import ground, navgrid

    _KNOWN.update(nav=navgrid.load(*files), land=ground.load(*files), placed=solid.load(*files))


@cache
def _land(space: int) -> _Land:
    height = _KNOWN["land"].height
    return _Land(lambda x, y: height(space, x, y), _KNOWN["nav"].for_world(space))


def _door(job: tuple[int, int, int, Point]) -> tuple[Tiles, bool] | None:
    """The island a door stands on."""
    _, space, cell, at = job
    land = _land(space)
    for reach in (NEAR, REACH):
        ground = solid.surfaces(_KNOWN["placed"], _KNOWN["land"], space, cell, list(at), reach)
        _, end = follow(ground, at, land)
        if end and not _at_end(ground, end):
            return None
    return island(ground, at, land)


def _yard(job: tuple[int, int, int, Point]) -> list[crossings.Row]:
    """The only way to a door, if it needs one."""
    _, space, cell, at = job
    grid = _land(space).grid
    near = [] if grid is None else sorted(
        (math.dist(grid.pts[i], at), i) for _, i in grid.near(at[0], at[1], REACH - TILE)
        if abs(grid.pts[i][2] - at[2]) < REACH)[:NODES]
    if not near:
        return []

    def ground(reach: float) -> solid.Surfaces:
        return solid.surfaces(_KNOWN["placed"], _KNOWN["land"], space, cell, list(at), reach)

    pts = [list(grid.pts[i]) for _, i in near]
    if near[0][0] < NEAR - TILE and ground(NEAR).clear(list(at), pts[0]):
        return []
    part = floorroute._whole(grid)
    most = Counter(part).most_common(1)[0][0]
    return only_way(ground(REACH), at, pts, lambda k: part[near[k][1]] == most)


def _piece(job: tuple[int, int, list[int]]) -> list[crossings.Row]:
    space, cell, piece = job
    grid = _KNOWN["nav"].for_world(space)
    part = floorroute._whole(grid)
    most = Counter(part).most_common(1)[0][0]

    def rest(p: Any, far: float) -> list[tuple[float, int]]:
        return sorted((math.dist(p, grid.pts[j]), j) for _, j in grid.near(p[0], p[1], far)
                      if part[j] == most)

    wide = {"dry_above": DEEP, "deep": 2 * WIDE, "high": 2 * WIDE}  # all of a mountain

    def floors(p: Any, reach: float) -> solid.Surfaces:
        return solid.surfaces(_KNOWN["placed"], _KNOWN["land"], space, cell, list(p), reach,
                              **(wide if reach >= WIDE else {}))

    return join(floors, grid.pts, piece, rest)


def _doors(world: Any) -> list[tuple[int, int, int, Point]]:
    """Every load door outdoors, and where one stands before it. The planes of Oblivion have their own rules:
    their doors stand on bridges between towers (`floorroute.bridge`)."""
    return [(r.ref, land, r.cell, tuple(r.approach[:3])) for r in world._by_ref.values()
            if r.link in world._by_ref and r.approach and (land := world._cells[r.cell].world) is not None
            and not world.plane(r.cell)]


def _marks(world: Any) -> list[tuple[int, int, int, Point]]:
    """The same of every place of the map: many have no door, like the shrines and the camps."""
    return [(r.ref, land, r.cell, tuple(r.pos[:3])) for rows in world._map_points.values() for r in rows
            if r.pos and (land := world._cells[r.cell].world) is not None and not world.plane(r.cell)]


def _pieces(nav: Any, spots: list[tuple[int, int, int, Point]]) -> list[tuple[int, int, list[int]]]:
    """The small pieces of the paths of the wide lands that one of these doors or places stands on. The towns
    are searched as a whole (`crossings`)."""
    out = {}
    for space in {space for _, space, _, _ in spots}:
        grid = nav.for_world(space)
        if grid is None or len(grid.pts) <= crossings.TOWN:
            continue
        part, points = floorroute._whole(grid), defaultdict(list)
        for i, p in enumerate(part):
            points[p].append(i)
        most = max(points, key=lambda p: len(points[p]))
        for _, land, cell, at in spots:
            near = [i for _, i in grid.near(at[0], at[1], REACH)] if land == space else ()
            node = min(near, key=lambda i: math.dist(grid.pts[i], at), default=None)
            if node is not None and part[node] != most:
                here = points[part[node]]
                out.setdefault((space, part[node]), (space, cell, sorted(here, key=lambda i: i != node)))
    return list(out.values())


def _merged(rows: list[tuple[int, int, Tiles, bool]]) -> list[Island]:
    """Doors on the same floor are on one island."""
    out: list[Island] = []
    for ref, space, tiles, down in rows:
        new = Island(space, frozenset({ref}), tiles, down)
        spots = [((i + 0.5) * TILE, (j + 0.5) * TILE, z) for (i, j), levels in tiles.items() for z in levels]
        for old in [o for o in out if o.space == space and any(o.holds(p) for p in spots)]:
            out.remove(old)
            both = {at: tuple(sorted({*new.tiles.get(at, ()), *old.tiles.get(at, ())}))
                    for at in {*new.tiles, *old.tiles}}
            new = Island(space, new.doors | old.doors, both, new.down or old.down)
        out.append(new)
    return out


def _bake(nav: Any, world: Any, *files: Any) -> Outside:
    doors = _doors(world)
    with ProcessPoolExecutor(WORKERS, initializer=_begin, initargs=files) as pool:
        floors = list(pool.map(_door, doors, chunksize=4))
        islands = _merged([(door[0], door[1], *found) for door, found in zip(doors, floors, strict=True)
                           if found])
        ground = [door for door, found in zip(doors, floors, strict=True) if not found]
        pieces = _pieces(nav, ground + _marks(world))
        ways: dict[int, list[crossings.Row]] = defaultdict(list)
        for (space, _, _), rows in zip(pieces, pool.map(_piece, pieces), strict=True):
            if rows:
                ways[space] += rows
        yards: dict[int, list[crossings.Row]] = defaultdict(list)
        for (_, space, _, _), rows in zip(ground, pool.map(_yard, ground, chunksize=4), strict=True):
            yards[space] += rows
    return Outside(tuple(islands), dict(ways), {space: rows for space, rows in yards.items() if rows})


def load(nav: Any, world: Any, master: Path, cache_dir: Path,
         plugins: Iterable[str | Path] | None = None) -> Outside:
    cache = Path(cache_dir) / f"outside_{esm_names.source(master, plugins)}_v{VERSION}_{solid.VERSION}.json"
    if not cache.is_file():
        files = Path(master), Path(cache_dir), plugins
        solid.load(*files)  # one makes the map, not each worker
        found = _bake(nav, world, *files)
        cache.parent.mkdir(parents=True, exist_ok=True)
        new = cache.with_suffix(f".{uuid.uuid4().hex}.tmp")  # another session may be reading
        new.write_text(json.dumps({
            "islands": [[i.space, sorted(i.doors), [[*at, *z] for at, z in sorted(i.tiles.items())], i.down]
                        for i in found.islands],
            "ways": list(found.ways.items()), "doors": list(found.doors.items())}, default=float),
            encoding="utf-8")
        new.replace(cache)
    data = json.loads(cache.read_text(encoding="utf-8"))
    return Outside(
        tuple(Island(space, frozenset(doors), {(i, j): tuple(z) for i, j, *z in tiles}, down)
              for space, doors, tiles, down in data["islands"]),
        *({space: rows for space, rows in data[kind]} for kind in ("ways", "doors")))


def add(nav: Any, world: Any, found: Outside) -> None:
    """Make the islands places of the world, and the ways ways of the path grids."""
    world.part(found.islands)
    for space, rows in found.ways.items():
        if (grid := nav.for_world(space)) is not None:
            floorroute.lay(grid, rows)
    for space, rows in found.doors.items():
        if (grid := nav.for_world(space)) is not None:
            floorroute.only_ways(grid, rows)
