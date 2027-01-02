"""Door chains between the separate floors of interiors.

An interior pathgrid can fall apart into parts that no walk joins: the Kvatch gate's Blood Feast
(0001D0C8) has four, one per stretch of its tower, and the way from one to the next goes out through a
door into another cell (Rending Halls, Corridors of Dark Salvation) and back in higher up. The world index
plans between cells only, so a go_to of a door on another floor of the same cell walked the floor and
returned wrong_floor (sig_p8 stalled on 0001D4F0 for 13 turns, from the floor that holds 0001D580, the
door that climbs). Here each node is one pathgrid part of one cell, and each load door is an edge from the
part in front of it to the part in front of its paired door.

The way to a goal in the open air has the same trouble (AI-385). The Elven Garden Sewers (0000ABB3) have two
parts, and the public exit is on the one shara_after_012 did not stand on. She walked into the wall between
them three times. `ways_out` follows the parts to every door that leads outside.

The land of a plane of Oblivion falls apart too, into terraces a thousand units apart in height that only its
caves and towers join. rt_shara_09 walked straight at a cave door on the terrace above and got stuck below it
(AI-568). So such a land is one more floor plan here. Its caves are drawn by lot when she goes in, but each of
them leads back to the land of the gate she came by.

Bridges join its towers high above the ground, and the path data leaves them out. The keep of the plane beyond
the gate at Chorrol has no other way in. `bridge` puts points on them (AI-586).
"""
from __future__ import annotations

import math
from collections.abc import Iterable
from typing import Any, NamedTuple

from vibqa.play import levers, navgrid
from vibqa.play.protocol import fmt_id, parse_hex_id

PART_XY = 400.0  # a point this close (xy) to a node of a part, at its level, stands on that part
PART_DZ = 150.0
LAND_XY = 1200.0  # open land has its nodes farther apart than a room
LAND_DZ = 300.0
FALL_DZ = 1100.0  # how deep the game's own ones are
OTHER_LEVEL = 600.0  # nearer than this, a gap in the path data may be all there is between
GAP_XY = 900.0  # and she walks over such a gap between two parts of it, when it is no steeper than this
GAP_SLOPE = 0.7
AIR = 800.0  # a door this high above all paths near it opens onto a bridge
SPAN, LEVEL = 3000.0, 60.0  # how long a bridge gets, and how level it is
PLANK = 250.0  # units between the points on it
WING, UNDER = 1300.0, 1200.0  # so far to each side a great gate and its walls shut the way, and so high
BELOW = 300.0  # it may stand on a bridge: what is so far down leads through under it
NOWHERE = -1e6
_CACHE: dict[tuple[str, int], tuple[Any, Any]] = {}  # (kind, id(obj)) -> (obj, value); NavGrid has slots


def _cached(kind: str, obj: Any) -> Any:
    hit = _CACHE.get((kind, id(obj)))
    return hit[1] if hit is not None and hit[0] is obj else None


def _fact(kind: str, obj: Any) -> Any:
    """What was put in once and cannot be worked out again from `obj`: its gates, floors and crossings. It is
    kept with it, so a session that starts from the stored catalogs has it too. In `_CACHE` it was lost there:
    no plane had a great gate, and Mograsha went over the rocks beside one that stood open."""
    return (getattr(obj, "facts", None) or {}).get(kind)


def _put(kind: str, obj: Any, value: Any) -> None:
    if getattr(obj, "facts", None) is None:
        obj.facts = {}
    obj.facts[kind] = value


def _parts(grid: Any) -> list[int]:
    """The part (lowest node index reached) of each node, cached on the grid. A shut gate parts them too."""
    made = levers.split(grid)
    return made.part if made else _whole(grid)


def _whole(grid: Any) -> list[int]:
    """The same, as if every gate stood open."""
    kind = f"parts{len(getattr(grid, 'gaps', ()))}"  # a supposed passage that was none splits a part
    cached = _cached(kind, grid)
    if cached is not None and len(cached) == len(grid.pts):
        return cached
    part = _parts_of(grid.adj)
    _CACHE[(kind, id(grid))] = (grid, part)
    return part


def _parts_of(adj: list[list[int]]) -> list[int]:
    part = [-1] * len(adj)
    for i in range(len(adj)):
        if part[i] >= 0:
            continue
        part[i] = i
        stack = [i]
        while stack:
            for j in adj[stack.pop()]:
                if part[j] < 0:
                    part[j] = i
                    stack.append(j)
    return part


class _Pull(NamedTuple):
    """A switch far from the gate it opens, like a door of the world index."""

    ref: int
    cell: int
    pos: tuple[float, float, float]
    opens: tuple[Any, ...]  # gates
    name: str
    approach: None = None
    link: None = None


def gated(nav: Any, gates: Any) -> None:
    """These great gates stand in the lands of `nav` (see levers._walls)."""
    _put("gates", nav, tuple(gates))


def great_gates(nav: Any) -> tuple[Any, ...]:
    return _fact("gates", nav) or ()


def _pulls(nav: Any, opened: frozenset[str]) -> list[_Pull]:
    shut: dict[Any, list[Any]] = {}
    for gate in great_gates(nav):
        for switch in gate.switches if gate.ref not in opened or gate.locks else ():
            if switch.ref not in opened:
                shut.setdefault(switch, []).append(gate)
    return [_Pull(parse_hex_id(s.ref), s.cell, s.pos, tuple(gates), s.name) for s, gates in shut.items()]


def _after(pull: _Pull, free: frozenset[str]) -> frozenset[str]:
    """What stands open once this switch is used too. Two levers bring some bridges, and one of these goes
    again with the second (AI-732)."""
    if not any(gate.locks for gate in pull.opens):
        return free | {gate.ref for gate in pull.opens}
    free |= {fmt_id(pull.ref)}
    for gate in pull.opens:
        there = gate.locks <= sum(s.ref in free for s in gate.switches) < gate.until
        free = free | {gate.ref} if there else free - {gate.ref}
    return free


def _hung(grid: Any) -> dict[str, list[tuple[int, int]]]:
    """The links of the paths over each bridge that can be drawn back."""
    if (cached := _cached("hung", grid)) is None and walls(grid):
        cached = {gate.ref: [(i, j) for i, row in enumerate(grid.adj) for j in row
                             if i < j and _through(gate, grid.pts[i], grid.pts[j])]
                  for gate in walls(grid) if gate.locks}
        _CACHE[("hung", id(grid))] = (grid, cached)
    return cached or {}


def _draw(grid: Any, opened: frozenset[str]) -> None:
    """Take the ways over the bridges that are drawn back out of the paths, and put the others back in."""
    changed = False
    for ref, links in _hung(grid).items():
        for i, j in links:
            if (j in grid.adj[i]) != (ref in opened):
                changed = True
                for a, b in ((i, j), (j, i)):
                    grid.adj[a].append(b) if ref in opened else grid.adj[a].remove(b)
    if changed:
        for kind in ("parts", "land"):
            _CACHE.pop((f"{kind}{len(getattr(grid, 'gaps', ()))}", id(grid)), None)
        _CACHE.pop(("passes", id(grid)), None)


def _through(gate: Any, a: Any, b: Any) -> bool:
    """Whether the straight way from a to b leads through this gate."""
    (x, y, z), cos, sin = gate.points[0], math.cos(gate.facing), math.sin(gate.facing)
    if min(a[2], b[2]) - z > UNDER or z - max(a[2], b[2]) > BELOW:
        return False
    (ax, ay), (bx, by) = (((p[0] - x) * cos - (p[1] - y) * sin, (p[0] - x) * sin + (p[1] - y) * cos)
                          for p in (a, b))
    return ay * by < 0 and abs(ax + (bx - ax) * ay / (ay - by)) <= WING


def _across(gate: Any, p: Any) -> float:
    """How far before or behind this gate a point is."""
    x, y, _ = gate.points[0]
    return (p[0] - x) * math.sin(gate.facing) + (p[1] - y) * math.cos(gate.facing)


def let_through(grid: Any, opened: frozenset[str]) -> None:
    """Join the paths on both sides of each great gate that stands open, by a point in the gateway. The path
    grid ends before and behind it. rt_shara_14 opened one, walked straight at the door that lies beyond it,
    and went over a ledge (AI-588)."""
    _draw(grid, opened)
    shut = [gate for gate in walls(grid) if not gate.locks]
    done = _cached("open", grid) or {}
    want = {gate.ref for gate in shut} & opened
    if want == {ref for ref, (_, ends) in done.items() if ends}:
        return
    done = dict(done)
    for gate in shut:
        here, ends = done.get(gate.ref) or (None, ())
        if gate.ref in want and not ends:
            x, y, z = gate.points[0]
            sides: dict[bool, int] = {}
            for _, i in grid.near(x, y, GAP_XY):  # the nearest first, and not on the bridge above
                if i != here and grid.pts[i][2] - z <= UNDER and (off := _across(gate, grid.pts[i])):
                    sides.setdefault(off > 0, i)
            if len(sides) < 2:
                continue
            ends = tuple(sides.values())
            if here is None:
                here = len(grid.pts)
                grid.pts.append(())
                grid.adj.append([])
            grid.pts[here] = x, y, sum(grid.pts[i][2] for i in ends) / 2
        elif gate.ref not in want and ends:  # another save, from before she opened it
            for i in ends:
                grid.adj[i].remove(here)
            grid.adj[here], ends = [], ()
            grid.pts[here] = (*grid.pts[here][:2], NOWHERE)  # near to nothing
        else:
            continue
        for i in ends:
            grid.adj[i].append(here)
            grid.adj[here].append(i)
        done[gate.ref] = here, ends
    grid._index()
    _CACHE[("open", id(grid))] = (grid, done)
    for kind in ("parts", "land"):
        _CACHE.pop((f"{kind}{len(getattr(grid, 'gaps', ()))}", id(grid)), None)
    _CACHE.pop(("passes", id(grid)), None)


def _passes(grid: Any) -> list[tuple[Any, int, int]]:
    """The shortest way through each great gate, from terrace to terrace."""
    if (cached := _cached("passes", grid)) is None:
        land, best = _terraces(grid), {}
        hung = [(gate, i, j) for gate in walls(grid) for i, j in _hung(grid).get(gate.ref, ())]
        for gate in (gate for gate in walls(grid) if not gate.locks):
            around = [i for _, i in grid.near(*gate.points[0][:2], GAP_XY)]
            for i in around:
                for j in around:
                    if land[i] < land[j] and _through(gate, grid.pts[i], grid.pts[j]):
                        key = gate, land[i], land[j]
                        best[key] = min(best.get(key, (math.inf, 0, 0)),
                                        (math.dist(grid.pts[i], grid.pts[j]), i, j))
        cached = hung + [(gate, i, j) for (gate, _, _), (far, i, j) in best.items() if far <= GAP_XY]
        _CACHE[("passes", id(grid))] = (grid, cached)
    return cached


def walls(grid: Any) -> tuple[Any, ...]:
    """The great gates of this land."""
    return _fact("walls", grid) or ()


def pieces(grid: Any) -> list[int]:
    """The parts of an open land by its paths alone, parted by its great gates, shut or not."""
    gates = walls(grid)
    return _parts(grid) if not gates else _parts_of(
        [[j for j in row if not any(_through(gate, grid.pts[i], grid.pts[j]) for gate in gates)]
         for i, row in enumerate(grid.adj)])


def cross(grid: Any, rows: list[Any]) -> None:
    """Put the ways between the paths of a land that were found on its ground into them, once (see
    `crossings`). Where she jumps or falls it is a way for this direction only."""
    if _fact("crossed", grid) is None:
        _put("crossed", grid, lay(grid, rows))


def lay(grid: Any, rows: list[Any]) -> set[int]:
    """Put these ways into the paths. Returns the points between two leaps of one way."""
    between: set[int] = set()
    for start, end, cost, way in rows:
        i, last = (next((n for _, n in grid.near(p[0], p[1], 2.0) if abs(grid.pts[n][2] - p[2]) <= 2.0), None)
                   for p in (start, end))
        if i is None or last is None:
            continue
        long = sum(math.dist(a, b) for a, b in zip(
            [start, *(p for p, _ in way)], [*(p for p, _ in way), end], strict=True))
        hops = sum(hop for _, hop in way)
        extra, met = max(0.0, cost - long), 0
        for p, hop in [*way, (None, False)]:
            if hop and i in grid.drops:  # one point leads down one ledge
                i = _linked(grid, i, grid.pts[i], extra)
            j = _linked(grid, i, p, extra) if p and not hop else last if p is None else _point(grid, p)
            if p is None:
                _link(grid, i, j, extra)
            elif hop:
                grid.drops[i] = j
                grid.found.add((i, j))
                met += 1
            if p and 0 < met < hops:
                between.add(j)
            i, extra = j, 0.0
    grid._index()
    return between


def only_ways(grid: Any, rows: list[Any]) -> None:
    """Put the ways to the spots before these doors into the paths, as the only ones that lead there. Each
    begins at such a spot, or ends at one where the way back differs (see `nav.outside`)."""
    first, fronts = len(grid.pts), set()
    for row in rows:
        if not any(abs(grid.pts[n][2] - row[0][2]) <= 2.0 for _, n in grid.near(*row[0][:2], 2.0)):
            fronts.add(_point(grid, row[0]))
            grid._index()
    lay(grid, rows)
    _put(navgrid.YARDS, grid, {**(_fact(navgrid.YARDS, grid) or {}),
                               **{i: i in fronts for i in range(first, len(grid.pts))}})


def _point(grid: Any, p: Any) -> int:
    grid.pts.append(tuple(float(v) for v in p))
    grid.adj.append([])
    return len(grid.pts) - 1


def _link(grid: Any, i: int, j: int, extra: float) -> None:
    for a, b in ((i, j), (j, i)):
        grid.adj[a].append(b)
        grid.gaps.add((a, b))
        grid.found.add((a, b))
        if extra:
            grid.risk[a, b] = extra


def _linked(grid: Any, i: int, p: Any, extra: float) -> int:
    j = _point(grid, p)
    _link(grid, i, j, extra)
    return j


def _terraces(grid: Any) -> list[int]:
    """The parts of an open land. A great gate parts them, also when it stands open: `_spread` leads through
    that one. Where nobody has looked at the ground between them (`cross`), those that a short and gentle gap
    parts are one."""
    kind = f"land{len(getattr(grid, 'gaps', ()))}"
    cached = _cached(kind, grid)
    if cached is not None and len(cached) == len(grid.pts):
        return cached
    parts, gates = pieces(grid), walls(grid)
    if _fact("crossed", grid) is not None:
        _CACHE[(kind, id(grid))] = (grid, parts)
        return parts

    def apart_by_gate(i: int, j: int) -> bool:
        return any(_through(gate, grid.pts[i], grid.pts[j]) for gate in gates)

    joined = {part: part for part in parts}

    def root(part: int) -> int:
        while joined[part] != part:
            part = joined[part]
        return part

    for i, p in enumerate(grid.pts):
        for d, j in grid.near(p[0], p[1], GAP_XY):
            if parts[i] != parts[j] and abs(grid.pts[j][2] - p[2]) <= GAP_SLOPE * d and not (
                    apart_by_gate(i, j)):
                a, b = sorted((root(parts[i]), root(parts[j])))
                joined[b] = a
    out = [root(part) for part in parts]
    _CACHE[(kind, id(grid))] = (grid, out)
    return out


def _on_land(grid: Any, p: list[float] | tuple[float, ...]) -> int | None:
    """The part of the land that this spot is on. None at a height that no path near it has. An isle that no
    path comes near belongs to the nearest one. As a place of its own it led everywhere: from a cave in the
    lava to the tower behind the great gates was a way on foot, and Mograsha walked into the lava."""
    between = _fact("crossed", grid) or ()
    near = grid.near(p[0], p[1], LAND_XY)
    here = [i for _, i in near if abs(grid.pts[i][2] - p[2]) <= LAND_DZ] if near else range(len(grid.pts))
    i = min((i for i in here if i not in between), key=lambda i: math.dist(grid.pts[i], p[:3]), default=None)
    return None if i is None else _terraces(grid)[i]


def bridge(nav: Any, world: Any) -> None:
    """Put points on the bridges between the towers of each plane, once.

    rt_shara_12 stood at the foot of a keep, was offered the doors 2,500 units above her as 37 and 59 m away,
    and walked at the wall below them for twelve minutes. Every door up there has one partner at its height,
    in another tower, and the bridge between the two is straight."""
    if not (hasattr(nav, "for_world") and hasattr(world, "plane") and hasattr(world, "_by_ref")) or (
            _fact("bridges", nav)):
        return
    _put("bridges", nav, True)
    gates = great_gates(nav)
    for land in {gate.cell for gate in gates}:
        if (grid := nav.for_world(land)) is not None:
            _put("walls", grid, tuple(gate for gate in gates if gate.cell == land))
    for space, doors in _doors_by_cell(world).items():
        if any(rec.cell != space for rec in doors) and (grid := nav.for_world(space)) is not None:
            for a, b in _spans(grid, world, doors):
                n, first = math.ceil(math.dist(a, b) / PLANK), len(grid.pts)
                grid.pts.extend(tuple(p + (q - p) * i / n for p, q in zip(a, b, strict=True))
                                for i in range(n + 1))
                grid.adj.extend([j for j in (i - 1, i + 1) if first <= j <= first + n]
                                for i in range(first, first + n + 1))
                grid._index()


def _spans(grid: Any, world: Any, doors: list[Any]) -> list[tuple[Any, Any]]:
    """Both ends of each bridge: paths run below them, and none at their height.

    One may run above. In the plane before Leyawiin a path leads over the bridges between the towers. So they
    got no points, their doors stood on no floor, and the way there was a walk from anywhere. Brienne came to
    the broken end of another bridge, 3,000 units below."""
    ends = []
    for rec in doors:
        front = _front(rec)
        off = [front[2] - grid.pts[i][2] for _, i in grid.near(*front[:2], LAND_XY)] if (
            front and rec.link) else ()
        if off and max(off) >= AIR and min(map(abs, off)) > LAND_DZ:
            ends.append((front, world._by_ref[rec.link].cell))

    def partner(end: Any) -> Any:
        return min((to for to in ends if to[1] != end[1] and abs(to[0][2] - end[0][2]) <= LEVEL
                    and math.dist(to[0], end[0]) <= SPAN),
                   key=lambda to: math.dist(to[0], end[0]), default=None)

    pairs = ((end, partner(end)) for end in ends)
    return [(a[0], b[0]) for a, b in pairs if b and a[0] < b[0] and partner(b) is a]


def _space(world: Any, cell: int | None) -> int | None:
    """What hangs together on foot: a room, or the whole land of a plane, or of a town in pieces (AI-697)."""
    plane = getattr(world, "plane", None)
    if plane and (land := plane(cell)):
        return land
    lands = getattr(world, "in_pieces", None)
    row = world._cells.get(cell) if lands else None
    return row.world if row is not None and row.world in lands else cell


def in_pieces(world: Any, lands: Iterable[int]) -> None:
    """The small lands of which it is known what hangs together there."""
    world.in_pieces = frozenset(lands)
    _CACHE.pop(("doors", id(world)), None)


def on_floors(grid: Any, floors: Any) -> None:
    """The floors of this place as they really are (see `nav.rooms`)."""
    _put("floors", grid, floors)


def part_at(grid: Any, p: list[float] | tuple[float, ...], whole: bool = False) -> int | None:
    """The part `p` stands on. A floor that no path is on is a part of its own, below zero. Where the floor is
    not known it is the part of the nearest node at this level, or None when none is near. `whole`: shut gates
    or not."""
    if grid is None or not grid.pts or len(p) < 3:
        return None
    parts = (_whole if whole else _parts)(grid)
    # Beside the gate to Sel Vanua the nearest point is one behind it, and rt_life_26 counted as through.
    beyond = set() if whole else levers.behind(grid, p)
    floors = _fact("floors", grid)
    if floors is not None and (floor := floors.at(p)) is not None:
        if not (on := floors.nodes.get(floor)):
            return -2 - floor
        if near := [i for i in on if i not in beyond]:
            return parts[min(near, key=lambda i: math.dist(grid.pts[i], p[:3]))]
    best, best_d = None, math.inf
    for i, q in enumerate(grid.pts):
        if abs(q[2] - p[2]) > PART_DZ or i in beyond:
            continue
        d = math.hypot(q[0] - p[0], q[1] - p[1])
        if d < best_d:
            best, best_d = i, d
    return None if best is None or best_d > PART_XY else parts[best]


def _doors_by_cell(world: Any) -> dict[int, list[Any]]:
    cached = _cached("doors", world)
    if cached is None:
        cached = {}
        for rec in world._by_ref.values():
            if rec.link is not None and rec.link in world._by_ref:
                cached.setdefault(_space(world, rec.cell), []).append(rec)
        for rec in getattr(world, "by_chance", ()):
            cached.setdefault(_space(world, rec.cell), []).append(rec)
        _CACHE[("doors", id(world))] = (world, cached)
    return cached


def _front(rec: Any) -> tuple[float, float, float] | None:
    """Where to stand to go through it."""
    if stand := getattr(rec, "stand", None):
        return tuple(stand[:3])
    return landing(rec)


def landing(rec: Any) -> tuple[float, float, float] | None:
    """Where one comes out who arrives by it."""
    if rec.approach is not None:
        return tuple(rec.approach[:3])
    return tuple(rec.pos[:3]) if rec.pos is not None else None


def _on_foot(grid: Any, part: int | None) -> dict[int, tuple[int, bool]]:
    """The other parts of this place one gets to from `part` without a door: where one comes in, and whether
    it is off a ledge (_add_drops). Else it is through gates that can be opened from here."""
    if part is None:
        return {}
    walked = levers.beyond(grid, part, falls=False) if part >= 0 else {}
    out = {to: (i, False) for to, i in walked.items()}
    if getattr(grid, "drops", None):
        parts = _parts(grid)
        for to, i in levers.beyond(grid, part, falls=True).items() if part >= 0 else ():
            out.setdefault(to, (i, True))
        for i, j in grid.drops.items():
            if parts[i] == part != parts[j]:
                out.setdefault(parts[j], (j, True))
    return out


def _below(grid: Any, floor: tuple[float, float, float]) -> int | None:
    """The point she lands at when this floor falls."""
    rows = [(math.hypot(q[0] - floor[0], q[1] - floor[1]) + (floor[2] - q[2]) / 2, i)
            for i, q in enumerate(grid.pts) if PART_DZ < floor[2] - q[2] <= FALL_DZ]
    near, i = min(rows, default=(math.inf, None))
    return i if near <= PART_XY + FALL_DZ / 2 else None
