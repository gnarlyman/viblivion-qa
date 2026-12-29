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

import heapq
import json
import math
from collections.abc import Iterable
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import levers
from vibqa.play.protocol import fmt_id, is_interior, parse_hex_id

PART_XY = 400.0  # a point this close (xy) to a node of a part, at its level, stands on that part
PART_DZ = 150.0
SHORT_OF = 1200.0  # so far from the only path of a place a door in it may be
POCKET = 600.0  # units around a place without paths that she could not walk out of
DEAD_ENDS = ("_places", "dead_ends.jsonl")  # beside the sessions
DOOR_COST = 400.0  # a door costs as much as this much walking: prefer fewer transitions
MAX_DOORS = 8
# Two caves, a tower's keep and all its floors lie between a gate and its Sigil Stone. Where bridges have to
# be brought first, it is three towers (AI-732).
MAX_DOORS_PLANE = 26
PRIVATE_COST = 8000.0  # somebody's rooms, or a locked door: only when the way round is this much longer
DROP_COST = 20000.0  # nobody has tried this ledge, and there is no way back up: only when no door will do
HOP_COST = 1500.0  # such a one in a plane has been looked at, but there may be no way back up
LAND_XY = 1200.0  # open land has its nodes farther apart than a room
LAND_DZ = 300.0
FALL_COST, FALL_DZ = 8000.0, 1100.0  # there is no way back up. How deep the game's own ones are
OTHER_LEVEL = 600.0  # nearer than this, a gap in the path data may be all there is between
GAP_XY = 900.0  # and she walks over such a gap between two parts of it, when it is no steeper than this
GAP_SLOPE = 0.7
GAP_PRICE = 400.0  # nobody has walked it: a way round that is not much longer comes first
AIR = 800.0  # a door this high above all paths near it opens onto a bridge
SPAN, LEVEL = 3000.0, 60.0  # how long a bridge gets, and how level it is
PLANK = 250.0  # units between the points on it
WING, UNDER = 1300.0, 1200.0  # so far to each side a great gate and its walls shut the way, and so high
BELOW = 300.0  # it may stand on a bridge: what is so far down leads through under it
PULL_COST = 1000.0
NOWHERE = -1e6
BY_CHANCE = "a place drawn by lot: look again from there"
_CACHE: dict[tuple[str, int], tuple[Any, Any]] = {}  # (kind, id(obj)) -> (obj, value); NavGrid has slots


def _cached(kind: str, obj: Any) -> Any:
    hit = _CACHE.get((kind, id(obj)))
    return hit[1] if hit is not None and hit[0] is obj else None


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
    _CACHE[("gates", id(nav))] = (nav, tuple(gates))


def _pulls(nav: Any, opened: frozenset[str]) -> list[_Pull]:
    shut: dict[Any, list[Any]] = {}
    for gate in _cached("gates", nav) or ():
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
    walls = [gate for gate in _cached("walls", grid) or () if not gate.locks]
    done = _cached("open", grid) or {}
    want = {gate.ref for gate in walls} & opened
    if want == {ref for ref, (_, ends) in done.items() if ends}:
        return
    done = dict(done)
    for gate in walls:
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
    return _cached("walls", grid) or ()


def pieces(grid: Any) -> list[int]:
    """The parts of an open land by its paths alone, parted by its great gates, shut or not."""
    gates = walls(grid)
    return _parts(grid) if not gates else _parts_of(
        [[j for j in row if not any(_through(gate, grid.pts[i], grid.pts[j]) for gate in gates)]
         for i, row in enumerate(grid.adj)])


def cross(grid: Any, rows: list[Any]) -> None:
    """Put the ways between the paths of a land that were found on its ground into them, once (see
    `crossings`). Where she jumps or falls it is a way for this direction only."""
    if _cached("crossed", grid) is not None:
        return
    _CACHE[("crossed", id(grid))] = (grid, lay(grid, rows))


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
                met += 1
            if p and 0 < met < hops:
                between.add(j)
            i, extra = j, 0.0
    grid._index()
    return between


def _point(grid: Any, p: Any) -> int:
    grid.pts.append(tuple(float(v) for v in p))
    grid.adj.append([])
    return len(grid.pts) - 1


def _link(grid: Any, i: int, j: int, extra: float) -> None:
    for a, b in ((i, j), (j, i)):
        grid.adj[a].append(b)
        grid.gaps.add((a, b))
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
    if _cached("crossed", grid) is not None:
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
    between = _cached("crossed", grid) or ()
    near = (i for _, i in grid.near(p[0], p[1], LAND_XY)
            if abs(grid.pts[i][2] - p[2]) <= LAND_DZ and i not in between)
    i = min(near, key=lambda i: math.dist(grid.pts[i], p[:3]), default=None)
    return None if i is None else _terraces(grid)[i]


def bridge(nav: Any, world: Any) -> None:
    """Put points on the bridges between the towers of each plane, once.

    rt_shara_12 stood at the foot of a keep, was offered the doors 2,500 units above her as 37 and 59 m away,
    and walked at the wall below them for twelve minutes. Every door up there has one partner at its height,
    in another tower, and the bridge between the two is straight."""
    if not (hasattr(nav, "for_world") and hasattr(world, "plane") and hasattr(world, "_by_ref")) or (
            _cached("bridges", nav) is world):
        return
    _CACHE[("bridges", id(nav))] = (nav, world)
    gates = _cached("gates", nav) or ()
    for land in {gate.cell for gate in gates}:
        if (grid := nav.for_world(land)) is not None:
            _CACHE[("walls", id(grid))] = (grid, tuple(gate for gate in gates if gate.cell == land))
    for space, doors in _doors_by_cell(world).items():
        if any(rec.cell != space for rec in doors) and (grid := nav.for_world(space)) is not None:
            for a, b in _spans(grid, world, doors):
                n, first = math.ceil(math.dist(a, b) / PLANK), len(grid.pts)
                grid.pts.extend(tuple(p + (q - p) * i / n for p, q in zip(a, b, strict=True))
                                for i in range(n + 1))
                grid.adj.extend([j for j in (i - 1, i + 1) if first <= j <= first + n]
                                for i in range(first, first + n + 1))
                grid._index()


def close_gaps(grid: Any, space: int, land: Any, dry: bool = False) -> None:
    """Link the paths of an open land where one ends and the next goes on, with clear ground between, once.

    `_terraces` counts such parts as one, but no route led from one to the next. In the plane outside
    Cheydinhal the path from the gate ends 200 units before the one to the cave that leads on. rt_life_16 to
    rt_life_18 turned round there, looked for a way over the rocks and got wedged (AI-645). `block` takes a
    link away when she is stopped on it."""
    if not hasattr(land, "clear") or getattr(grid, "gaps", None) is None or _cached("closed", grid) or (
            _cached("crossed", grid) is not None):
        return
    _CACHE[("closed", id(grid))] = (grid, True)
    parts, walls, best = _parts(grid), _cached("walls", grid) or (), {}
    for i in [i for i, near in enumerate(grid.adj) if len(near) == 1]:
        a = grid.pts[i]
        for d, j in grid.near(a[0], a[1], GAP_XY):
            b, pair = grid.pts[j], tuple(sorted((parts[i], parts[j])))
            if parts[i] == parts[j] or d >= best.get(pair, (math.inf,))[0] or (
                    abs(b[2] - a[2]) > max(GAP_SLOPE * d, LEVEL)):
                continue
            floors = [(p[2], land.height(space, *p[:2])) for p in (a, b)]
            on_it = all(h is not None and abs(z - h) <= PART_DZ for z, h in floors)
            if on_it and land.clear(space, a, b, dry) and not any(_through(gate, a, b) for gate in walls):
                best[pair] = d, i, j
                break  # the nearest are first
    for _, i, j in best.values():
        grid.adj[i].append(j)
        grid.adj[j].append(i)
        grid.gaps |= {(i, j), (j, i)}
        grid.risk[i, j] = grid.risk[j, i] = GAP_PRICE


def _spans(grid: Any, world: Any, doors: list[Any]) -> list[tuple[Any, Any]]:
    """Both ends of each bridge."""
    ends = []
    for rec in doors:
        front = _front(rec)
        below = [grid.pts[i][2] for _, i in grid.near(*front[:2], LAND_XY)] if front and rec.link else ()
        if below and front[2] - max(below) >= AIR:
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


def stand(nav: Any, world: Any, cell: int | None, p: list[float] | tuple[float, ...] | None
          ) -> tuple[int | None, int | None]:
    """The space of this point, and the part of it that it stands on: None when no path is near."""
    space = _space(world, cell)
    if nav is None or p is None or len(p) < 3:
        return space, None
    if space == cell:
        grid = nav.for_cell(cell)
        part = part_at(grid, p)
        return space, _beside(grid, p) if part is None else part
    bridge(nav, world)
    grid = nav.for_world(space)
    return space, _on_land(grid, p) if grid is not None and grid.pts else None


def apart(session: Any, obs: dict[str, Any]) -> bool:
    """Whether she is where only doors may join two places: under a roof, or in a plane of Oblivion."""
    cell = parse_hex_id(str(obs.get("cell_id") or obs.get("cell") or ""))
    return bool(is_interior(obs)) or _space(getattr(session, "world", None), cell) != cell


def part_at(grid: Any, p: list[float] | tuple[float, ...], whole: bool = False) -> int | None:
    """The part `p` stands on, or None when no node is near it at its level. `whole`: shut gates or not."""
    if grid is None or not grid.pts or len(p) < 3:
        return None
    best, best_d = None, math.inf
    # Beside the gate to Sel Vanua the nearest point is one behind it, and rt_life_26 counted as through.
    beyond = set() if whole else levers.behind(grid, p)
    for i, q in enumerate(grid.pts):
        if abs(q[2] - p[2]) > PART_DZ or i in beyond:
            continue
        d = math.hypot(q[0] - p[0], q[1] - p[1])
        if d < best_d:
            best, best_d = i, d
    if best is None or best_d > PART_XY:
        return None
    return (_whole if whole else _parts)(grid)[best]


def _beside(grid: Any, p: list[float] | tuple[float, ...]) -> int | None:
    """The path of a floor that has only one, when it ends short of `p`. Both doors of the Corridors of Dark
    Salvation behind the Chorrol gate are 458 and 941 units from it (AI-586), and both on the ground floor of
    the Chaos Stronghold 450: rt_climb_01 was sent out of the tower again, eight times (AI-621). With a second
    path on this floor, `p` may as well be behind a wall. A pocket is a floor of its own, see `pocket`."""
    if grid is None or not grid.pts:
        return None
    for i, at in enumerate(_cached("pockets", grid) or ()):
        if math.dist(at[:2], p[:2]) <= POCKET and abs(at[2] - p[2]) <= PART_DZ:
            return -2 - i
    level = [(math.hypot(q[0] - p[0], q[1] - p[1]), part)
             for q, part in zip(grid.pts, _parts(grid), strict=True) if abs(q[2] - p[2]) <= PART_DZ]
    if len({part for _, part in level}) != 1 or min(level)[0] > SHORT_OF:
        return None
    return level[0][1]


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


def chain(nav: Any, world: Any, cell: int, pos: list[float], goal_cell: int,
          goal: list[float] | tuple[float, ...] | None, plane: int | None = None,
          shut: Any = frozenset(), falls: Any = (), opened: frozenset[str] = frozenset(),
          ) -> list[dict[str, Any]] | None:
    """The doors to take, in order, from `pos` to stand on the part of `goal`. Both are indoors or in a plane
    of Oblivion, and `plane` is the one she came by. `shut` are doors not to take, `falls` the
    switches that drop a floor. Of the great gates those in `opened` stand open, and the switch of another
    one may be a step of the way.

    Any part of the other cell will do when the goal is the room itself, or hangs in the air above every
    path. A Sigil Stone does, and rt_shara_08 was sent out of the tower to get to it (AI-562).

    None when there is no pathgrid to judge by, when `pos` already shares a part with `goal`, or when no
    chain of interior doors joins them. Empty when the way is a drop off a ledge of this very place."""
    if nav is None or world is None:
        return None
    start = stand(nav, world, cell, pos)
    target = stand(nav, world, goal_cell, goal)
    if start[1] is None or _at(start, target) or target[0] == goal_cell and nav.for_cell(goal_cell) is None:
        return None
    lands = {plane} - {None} | {start[0]} - {cell} | {target[0]} - {goal_cell}
    found = (path for _, node, _, path in _spread(
        nav, world, start, pos, lambda rec: None if fmt_id(rec.ref) in shut else _drop(world, rec),
        lands, falls, opened)
        if _at(node, target))
    return next((_steps(world, path) for path in found), None)


def no_way(nav: Any, world: Any, cell: int, pos: list[float], goal_cell: int, goal: Any) -> bool:
    """Whether it means that there is none when `chain` finds no way: both places are on the paths, and she is
    not there yet."""
    start, target = stand(nav, world, cell, pos), stand(nav, world, goal_cell, goal)
    return None not in (start[1], target[1]) and start != target


def _at(node: tuple[int, int | None], goal: tuple[int, int | None]) -> bool:
    return node[0] == goal[0] and goal[1] in (None, node[1])


def _steps(world: Any, path: tuple[Any, ...]) -> list[dict[str, Any]]:
    """As far as anybody can tell: not beyond a door that leads wherever the lot falls."""
    known = next((i for i, (rec, _) in enumerate(path, 1) if _drawn(world, rec)), len(path))
    return [_step(world, rec, i == 0, at) for i, (rec, at) in enumerate(path[:known])]


def _drop(world: Any, rec: Any) -> float | None:
    """What a door costs that leads to a balcony, or None when nothing leads down from there."""
    return world.drop_beyond(rec) if hasattr(world, "drop_beyond") else 0.0


def _drawn(world: Any, rec: Any) -> bool:
    """Whether nobody knows yet where this door leads."""
    return bool(getattr(rec, "leads", ())) and rec.ref not in getattr(world, "fallen", ())


def _before(nav: Any, world: Any, rec: Any, out: bool = False) -> tuple[int | None, int | None]:
    """The part of its place this door stands on, or with `out` the one that one comes out on. Where that is
    is known of linked doors only: of the others it is the middle of the door, 290 units above the floor in a
    citadel."""
    front = landing(rec) if out else _front(rec)
    if front is None:
        return _space(world, rec.cell), None
    drops = (0.0,) if rec.approach is not None else (0.0, 150.0, 300.0)
    at = (stand(nav, world, rec.cell, (*front[:2], front[2] - drop)) for drop in drops)
    return next((node for node in at if node[1] is not None), (_space(world, rec.cell), None))


def _on(nav: Any, world: Any, node: tuple[int, int | None], rec: Any) -> tuple[float, float, float] | None:
    """Where to stand before this door, if that is on this part of its place."""
    front = _front(rec)
    return front if node[1] is not None and _before(nav, world, rec) == node else None


def _spread(nav: Any, world: Any, start: tuple[int, int | None], pos: Any, dear: Any = None,
            lands: Any = frozenset(), falls: Any = (), opened: frozenset[str] = frozenset()) -> Any:
    """The parts that doors lead to from here, the nearest first: cost, part, the place in it, doors taken.
    `dear` tells what a door costs beyond the walk, or None for one not to take. `lands` are the planes of
    Oblivion she may cross, `falls` the switches that drop her to the level below, `opened` the great gates
    that stand open."""
    doors = _doors_by_cell(world)
    best: dict[Any, float] = {(start, opened): 0.0}
    heap: list[Any] = [(0.0, 0, start, tuple(pos[:3]), (), opened)]
    pulls = _pulls(nav, opened) if lands else ()
    tie = 0

    def add(cost: float, node: tuple[int, int | None], at: Any, path: tuple[Any, ...],
            free: frozenset[str]) -> None:
        nonlocal tie
        if cost < best.get((node, free), math.inf):
            best[node, free] = cost
            tie += 1
            heapq.heappush(heap, (cost, tie, node, at, path, free))

    while heap:
        cost, _, node, at, path, free = heapq.heappop(heap)
        if cost > best.get((node, free), math.inf):
            continue
        yield cost, node, at, path
        if node[0] in lands and (land := nav.for_world(node[0])) is not None:
            for gate, *ends in _passes(land) if free else ():
                for i, j in (ends, ends[::-1]) if gate.ref in free else ():
                    if _terraces(land)[i] == node[1]:
                        add(cost + math.dist(at, land.pts[i]) + math.dist(land.pts[i], land.pts[j]),
                            (node[0], _terraces(land)[j]), tuple(land.pts[j]), path, free)
            for i, j in getattr(land, "drops", {}).items():
                if _terraces(land)[i] == node[1] != _terraces(land)[j]:
                    add(cost + math.dist(at, land.pts[i]) + math.dist(land.pts[i], land.pts[j]) + HOP_COST,
                        (node[0], _terraces(land)[j]), tuple(land.pts[j]), path, free)
        for pull in pulls:
            new = _after(pull, free)
            if new != free and pull.cell == node[0] and (front := _on(nav, world, node, pull)) is not None:
                add(cost + math.dist(at, front) + PULL_COST, node, front, (*path, (pull, at)), new)
        grid = nav.for_cell(node[0])
        for part, (i, price) in _on_foot(grid, node[1]).items():
            add(cost + math.dist(at, grid.pts[i]) + price, (node[0], part), tuple(grid.pts[i]), path, free)
        if len(path) >= (MAX_DOORS_PLANE if lands else MAX_DOORS):
            continue
        for fall in falls:
            if fall.cell != node[0] or (front := _on(nav, world, node, fall)) is None or (
                    below := _below(grid, fall.floor)) is None:
                continue
            add(cost + math.dist(at, front) + FALL_COST, (node[0], _parts(grid)[below]),
                tuple(grid.pts[below]), (*path, (fall, at)), free)
        for rec in doors.get(node[0], ()):
            if getattr(rec, "leads", ()) and not world.may_lead(rec):
                continue
            if _drawn(world, rec) and any(rec.ref == last.link for last, _ in path):
                continue  # the lot has fallen: back in through that door is the same cave
            front, extra = _on(nav, world, node, rec), dear(rec) if dear else 0.0
            if front is None or extra is None:
                continue
            other = world._by_ref[rec.link]
            out, nxt = landing(other), _before(nav, world, other, out=True)
            if nxt[1] is None or nxt[0] != other.cell and nxt[0] not in lands:
                continue  # an exterior or an unmapped cell: not a floor of this building
            add(cost + math.dist(at, front) + DOOR_COST + extra, nxt, out, (*path, (rec, at)), free)


def _on_foot(grid: Any, part: int | None) -> dict[int, tuple[int, float]]:
    """The other parts of this place one gets to from `part` without a door: where one comes in, and what
    that costs. Through gates that can be opened from here, and off a ledge (_add_drops)."""
    if part is None:
        return {}
    walked = levers.beyond(grid, part, falls=False) if part >= 0 else {}
    out = {to: (i, PULL_COST) for to, i in walked.items()}
    if getattr(grid, "drops", None):
        parts = _parts(grid)
        for to, i in levers.beyond(grid, part, falls=True).items() if part >= 0 else ():
            out.setdefault(to, (i, DROP_COST))
        for i, j in grid.drops.items():
            if parts[i] == part != parts[j]:
                out.setdefault(parts[j], (j, DROP_COST))
    return out


def _below(grid: Any, floor: tuple[float, float, float]) -> int | None:
    """The point she lands at when this floor falls."""
    rows = [(math.hypot(q[0] - floor[0], q[1] - floor[1]) + (floor[2] - q[2]) / 2, i)
            for i, q in enumerate(grid.pts) if PART_DZ < floor[2] - q[2] <= FALL_DZ]
    near, i = min(rows, default=(math.inf, None))
    return i if near <= PART_XY + FALL_DZ / 2 else None


def ways_out(nav: Any, world: Any, cell: int, pos: list[float], shut: Any = frozenset()
             ) -> list[tuple[float, list[dict[str, Any]], Any]]:
    """The ways from here to the open air, the best first: cost, the doors in order, the last of them.
    `shut` are doors not to take."""
    grid = nav.for_cell(cell) if nav is not None and world is not None else None
    part = part_at(grid, pos)
    if part is None:
        return []

    def dear(rec: Any) -> float | None:
        if fmt_id(rec.ref) in shut or (drop := _drop(world, rec)) is None:
            return None
        beyond = world._by_ref[rec.link].cell
        return PRIVATE_COST * (bool(rec.mapped_lock) + (fmt_id(beyond) in world._owners)) + drop

    out: list[tuple[float, list[dict[str, Any]], Any]] = []
    for cost, node, at, path in _spread(nav, world, (cell, part), pos, dear):
        if out and cost > out[0][0] + PRIVATE_COST:
            break
        for rec in _doors_by_cell(world).get(node[0], ()):
            if world._cells[world._by_ref[rec.link].cell].world is None:
                continue
            front, extra = _on(nav, world, node, rec), dear(rec)
            if front is not None and rec.ref not in {last.ref for _, _, last in out} and extra is not None:
                total = cost + math.dist(at, front) + DOOR_COST + extra
                out.append((total, _steps(world, (*path, (rec, at))), rec))
        out.sort(key=lambda way: way[0])
    return out


def _step(world: Any, rec: Any, first: bool, at: tuple[float, ...]) -> dict[str, Any]:
    if isinstance(rec, _Pull):
        place = f"nowhere: it opens the {rec.opens[0].name}"
    elif rec.link is None:
        place = "the level below: it drops the floor she stands on"
    else:
        beyond = world._by_ref[rec.link].cell
        place = BY_CHANCE if _drawn(world, rec) else world._cell_name(beyond) or fmt_id(beyond)
    step: dict[str, Any] = {"ref": fmt_id(rec.ref), "leads_to": place}
    front = _front(rec)
    if first and front is not None:
        step["dist"] = round(math.dist(at[:2], front[:2]))
        step["dz"] = round(front[2] - at[2])
    return step


def for_target(session: Any, obs: dict[str, Any], target: dict[str, Any] | None) -> dict[str, Any] | None:
    """A door chain to the floor of `target` (a live nearby entry) in the player's own building or plane."""
    nav, world = getattr(session, "nav", None), getattr(session, "world", None)
    cell = parse_hex_id(str(obs.get("cell_id") or obs.get("cell") or ""))
    if nav is None or world is None or cell is None or not target or not obs.get("pos"):
        return None
    _dead_ends(session)
    ref = parse_hex_id(str(target.get("ref") or ""))
    rec = world._by_ref.get(ref) if ref is not None else None
    here = rec is not None and _space(world, rec.cell) == _space(world, cell)
    goal = _front(rec) if here else target.get("pos")
    if not goal:
        return None
    steps = chain(nav, world, cell, obs["pos"], cell, goal, shut=levers.doors_off(session),
                  falls=levers.drops(session).values(), opened=levers.stand_open(session))
    if not steps:
        return None
    session._floor_route = {"steps": steps, "goal": stand(nav, world, cell, goal), "at": 0}
    return {
        "via_ref": steps[0]["ref"], "via_leads_to": steps[0]["leads_to"],
        "door_chain": steps,
        "hint": "That is on another floor that no walk here reaches. go_to via_ref and activate it, "
                "then follow door_chain door by door: each door's far side is the floor of the next.",
    }


def _dead_ends(session: Any, new: dict[str, Any] | None = None) -> None:
    """What any character has found of such places counts for all of them: a place is the same for everybody.
    `new` is one more. The rest is read once in a session."""
    home, nav = getattr(session, "dir", None), getattr(session, "nav", None)
    if home is None or nav is None:
        return
    path = Path(home).parent.joinpath(*DEAD_ENDS)
    if new is not None:
        path.parent.mkdir(exist_ok=True)
        with path.open("a", encoding="utf-8") as out:
            out.write(json.dumps(new) + "\n")
        return
    if session.__dict__.get("_dead_ends_read"):
        return
    session._dead_ends_read = True
    try:
        rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
    except (OSError, ValueError):
        return
    for row in rows:
        grid = nav.for_cell(parse_hex_id(row["cell"]))
        if grid is not None and (_beside(grid, row["pos"]) or 0) >= 0:
            _CACHE[("pockets", id(grid))] = (grid, (*(_cached("pockets", grid) or ()), tuple(row["pos"])))


def pocket(session: Any, obs: dict[str, Any], ref: str | None, goal: Any, stuck: bool = False
           ) -> dict[str, Any] | None:
    """She stands where no path is near and cannot walk to `goal`: the way out by the doors, as `for_target`
    tells it. `stuck`: a walk there has just shown it, and from now on the place is a floor of its own, if
    doors do lead round.

    The door from the Catacombs of Sancre Tor opens onto a pool in the Entry Hall, 1,100 units from the paths.
    rt_life_13 walked at them from there for four minutes, though the Catacombs have a second door to that
    hall (AI-626)."""
    nav, world, pos = getattr(session, "nav", None), getattr(session, "world", None), obs.get("pos")
    cell = parse_hex_id(str(obs.get("cell_id") or ""))
    if nav is None or not hasattr(world, "_by_ref") or not pos or not goal or not is_interior(obs):
        return None
    _dead_ends(session)
    grid = nav.for_cell(cell)
    if part_at(grid, pos) is not None:
        return None
    if (_beside(grid, pos) or 0) < 0:
        return for_target(session, obs, {"ref": ref, "pos": goal})
    if not stuck or grid is None:
        return None
    known, kind = _cached("pockets", grid) or (), ("pockets", id(grid))
    _CACHE[kind] = (grid, (*known, tuple(pos[:3])))
    out = for_target(session, obs, {"ref": ref, "pos": goal})
    if out is None:
        _CACHE[kind] = (grid, known)
    else:
        _dead_ends(session, {"cell": fmt_id(cell), "pos": [round(v) for v in pos[:3]],
                             "by": Path(getattr(session, "dir", None) or "").name})
    return out


def cut_off(session: Any, obs: dict[str, Any], goal: Any) -> bool:
    """Whether that is on another level of this place, and no way there is known. rt_life_02 walked at two
    pads and a Grummite below her for 75 seconds (AI-573)."""
    nav, world = getattr(session, "nav", None), getattr(session, "world", None)
    cell = parse_hex_id(str(obs.get("cell_id") or ""))
    if nav is None or not hasattr(world, "_by_ref") or not obs.get("pos") or not goal:
        return False
    if not apart(session, obs):
        return False
    shut = levers.doors_off(session)
    here, there = (stand(nav, world, cell, p) for p in (obs["pos"], goal))
    if here[1] is None or there[1] is None or here == there:
        return False
    opened, made = levers.stand_open(session), levers.split(nav.for_cell(cell))
    key = here, there, opened, made and made.walls, *sorted(shut)
    known = session.__dict__.setdefault("_cut_off", {})
    if key not in known:
        known[key] = chain(nav, world, cell, obs["pos"], cell, goal, shut=shut,
                           falls=levers.drops(session).values(), opened=opened) is None
    return known[key]


def worked(session: Any, ref: str | None) -> dict[str, Any] | None:
    """The switch that is a step of the way, told like a door: of a great gate, or of a floor that falls."""
    world = getattr(session, "world", None)
    rec = _by_hand(session, ref)
    return rec and {
        "ref": ref, "type": "ACTI", "name": rec.name, "cell": fmt_id(rec.cell), "pos": list(rec.pos),
        "static": True, **({"cell_name": name} if (name := world._cell_name(rec.cell)) else {})}


def _by_hand(session: Any, ref: str | None) -> Any:
    pulls = _pulls(getattr(session, "nav", None), frozenset())
    return levers.drops(session).get(ref) or next((p for p in pulls if fmt_id(p.ref) == ref), None)


def pending(session: Any, obs: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The doors of the last door_chain still ahead, from the floor the player stands on now.

    The chain is cleared once the player reaches the goal's floor, or stands on no floor the chain uses."""
    route = getattr(session, "_floor_route", None)
    nav, world = getattr(session, "nav", None), getattr(session, "world", None)
    cell = parse_hex_id(str(obs.get("cell_id") or obs.get("cell") or ""))
    if not route or nav is None or world is None or cell is None or not obs.get("pos"):
        return None
    here = stand(nav, world, cell, obs["pos"])
    if _at(here, route["goal"]) or is_interior(obs) is False and here[0] == cell:
        session._floor_route = None
        return None
    # Driven back through one of them she takes it again: rt_shara_21 fled down to the Rending Halls, and of
    # the two doors to the Chaos Stronghold there she took the one to its ground floor (AI-623).
    for i in (*range(route["at"], len(route["steps"])), *reversed(range(route["at"]))):
        ref = route["steps"][i]["ref"]
        rec = world._by_ref.get(parse_hex_id(ref)) or _by_hand(session, ref)
        if rec is not None and not levers.needless(session, ref) and _on(nav, world, here, rec):
            route["at"] = i
            return [{"ref": step["ref"], "leads_to": step["leads_to"]} for step in route["steps"][i:]]
    if here[1] is not None:
        session._floor_route = None  # off the chain: a different plan now
    return None
