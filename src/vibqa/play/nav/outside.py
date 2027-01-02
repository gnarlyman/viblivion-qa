"""Which places of the open air one walks to, and which only doors lead to.

From every load door outdoors the floors are followed on foot (`solid`), over steps and slopes as the engine
allows them. A door whose floor comes to the land, or to a path that does, is on the ground. The others stand
on an island: a balcony, a roof, the deck of a ship. All that lies on the same floor belongs to it, and one
gets there through its doors.

The path data also leave pieces of the land unjoined that one can walk between, like the bridge at the Arcane
University and the hill below it. Such a piece with a door on it gets the way that the floors show.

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

VERSION = 3
NEAR, REACH = 400.0, 1400.0  # of the floor map round a door: most are on the ground at the first look
TILE = 64.0
WORKERS = 8
PIECE = 3000.0  # the farthest map for the way from one piece of the paths to the rest
ROUND = 800.0  # so much wider than straight there, for the way round
TRIES = 4  # starts looked at in each piece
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


def join(ground: Any, pts: list[Any], piece: list[int], rest: Any) -> crossings.Row | None:
    """The way on foot from a piece of the paths to the rest of them. `rest(p)` gives those near a point, the
    nearest first, and `ground(p, reach)` the floors."""
    starts = sorted((near[0][0], i, near) for i in piece if (near := rest(pts[i])))
    begun: list[int] = []
    for far, i, near in starts:
        if any(math.dist(pts[i], pts[k]) < crossings.APART for k in begun):
            continue
        begun.append(i)
        reach = min(far + ROUND, PIECE)
        goals = [j for _, j in near if max(abs(pts[j][k] - pts[i][k]) for k in (0, 1)) < reach - TILE]
        found = ground(pts[i], reach).way(
            list(pts[i]), [(list(pts[j]), 0.0) for j in goals], fall=0.0, leaps=False) if goals else None
        if found:
            g, way, cost = found
            return [list(pts[i]), list(pts[goals[g]]), cost, [[p, False] for p in way[:-1]]]
        if len(begun) >= TRIES:
            break
    return None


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


def _piece(job: tuple[int, int, list[int]]) -> crossings.Row | None:
    space, cell, piece = job
    grid = _KNOWN["nav"].for_world(space)
    part = floorroute._whole(grid)
    most = Counter(part).most_common(1)[0][0]

    def rest(p: Any) -> list[tuple[float, int]]:
        return sorted((math.dist(p, grid.pts[j]), j) for _, j in grid.near(p[0], p[1], PIECE)
                      if part[j] == most)

    def floors(p: Any, reach: float) -> solid.Surfaces:
        return solid.surfaces(_KNOWN["placed"], _KNOWN["land"], space, cell, list(p), reach)

    return join(floors, grid.pts, piece, rest)


def _doors(world: Any) -> list[tuple[int, int, int, Point]]:
    """Every load door outdoors, and where one stands before it. The planes of Oblivion have their own rules:
    their doors stand on bridges between towers (`floorroute.bridge`)."""
    return [(r.ref, land, r.cell, tuple(r.approach[:3])) for r in world._by_ref.values()
            if r.link in world._by_ref and r.approach and (land := world._cells[r.cell].world) is not None
            and not world.plane(r.cell)]


def _pieces(nav: Any, doors: list[tuple[int, int, int, Point]]) -> list[tuple[int, int, list[int]]]:
    """The small pieces of the paths of the wide lands that one of these doors stands on. The towns are
    searched as a whole (`crossings`)."""
    out = {}
    for space in {space for _, space, _, _ in doors}:
        grid = nav.for_world(space)
        if grid is None or len(grid.pts) <= crossings.TOWN:
            continue
        part, points = floorroute._whole(grid), defaultdict(list)
        for i, p in enumerate(part):
            points[p].append(i)
        most = max(points, key=lambda p: len(points[p]))
        for _, land, cell, at in doors:
            near = [i for _, i in grid.near(at[0], at[1], REACH)] if land == space else ()
            node = min(near, key=lambda i: math.dist(grid.pts[i], at), default=None)
            if node is not None and part[node] != most:
                out.setdefault((space, part[node]), (space, cell, points[part[node]]))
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
        pieces = _pieces(nav, ground)
        ways: dict[int, list[crossings.Row]] = defaultdict(list)
        for (space, _, _), row in zip(pieces, pool.map(_piece, pieces), strict=True):
            if row:
                ways[space].append(row)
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
