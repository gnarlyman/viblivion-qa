"""The way from one place to another: which doors to take, which switches to use, and how far it is.

One search answers it for every place there is. She stands before a door or comes out of one, and
gets from there to all doors on the same ground: on the same floor of a room (`rooms`), on the same terrace of
Oblivion, on the open land or on one of its islands (`outside`). In the open air the walks are those of its
paths (`walks`), so a cave that leads under a lake is the shorter way when it is one.

`Atlas.plan` tells the way or why there is none. `Atlas.reach` keeps the search from one spot, for
whoever asks for many places.
"""

from __future__ import annotations

import heapq
import math
from collections import OrderedDict, defaultdict
from collections.abc import Callable, Iterable, Iterator
from typing import Any, NamedTuple

from vibqa.play import floorroute, protocol
from vibqa.play.nav import NoWay, Way, walks

DOOR_COST = 400.0  # a door costs as much as this much walking: prefer fewer transitions
PRIVATE_COST = 8000.0  # through somebody's rooms, or a lock: only when the way round is this much longer
CROSSING_COST = 4000.0  # in from the open air and out again elsewhere: there are those who live in there
DROP_COST = 20000.0  # nobody has tried this ledge, and there is no way back up: only when no door will do
HOP_COST = 1500.0  # such a one in a plane has been looked at, but there may be no way back up
FALL_COST = 8000.0  # there is no way back up
BALCONY_COST = 5000.0  # off an island, where that hurts nobody
PULL_COST = 1000.0
UNSURE_COST = 1e7  # a door that may not lead there: only for what no other way leads to
BY_MAP = 6000.0  # as if the map took so much walking: for what is near she goes on foot
MOST = 26  # doors and switches: two caves, a keep and all its floors lie between a gate and its Sigil Stone
KEPT = 64
LOT, LATER, OPENS = 1, 2, 3  # drawn by lot; there later; on a floor that something has to open first

Space = Any
Node = tuple[Space, "int | None"]


class Can(NamedTuple):
    """What she can do, and what stands open for her."""

    shut: frozenset[int] = frozenset()  # doors not to take
    opened: frozenset[str] = frozenset()  # great gates that stand open, and levers of bridges she has used
    falls: tuple[Any, ...] = ()  # the switches that drop the floor she stands on
    unlocked: frozenset[int] = frozenset()  # locked in the game's data, and seen open


class _Stand(NamedTuple):
    """She stands there."""

    cost: float
    walk: float
    node: Node
    at: tuple[float, ...]
    door: int | None  # the one she came out of
    path: Any  # (the path before, the door or switch, where she came from, the walk up to it)
    long: int
    free: frozenset[str]
    unsure: int
    toll: float = 0.0  # due when she leaves for the open air by another door


def steps_of(path: Any) -> list[tuple[Any, Any, float]]:
    out = []
    while path:
        path, rec, at, walk = path
        out.append((rec, at, walk))
    return out[::-1]


class Atlas:
    """All places and the doors between them. `nav` has the paths, if there are any."""

    def __init__(self, world: Any, nav: Any = None) -> None:
        self.world, self.nav = world, nav
        self.can = Can()
        self.heading: tuple[int, Any] | None = None  # the cell and the spot she is on her way to
        self.lost: dict[Any, bool] = {}  # by place: whether no way led back from there to the gate
        self.tables: dict[int, walks.Table] = {}
        self._lands: dict[Space, walks.Walks] = {}
        self._seen: OrderedDict[Any, tuple[dict[Any, Any], dict[Any, Any]]] = OrderedDict()
        self._reach: OrderedDict[Any, Reach] = OrderedDict()
        self.doors: dict[Space, list[Any]] = defaultdict(list)
        self.later: dict[Space, list[Any]] = defaultdict(list)
        for rec in world._by_ref.values():
            if rec.link in world._by_ref and not world._by_ref[rec.link].later:
                self.doors[world._place(rec)].append(rec)
        for rec in world.by_chance:
            self.doors[world._place(rec)].append(rec)
        for ways in world._later_ways.values():
            for _, rec in ways:
                self.later[world._place(rec)].append(rec)
        self._into: dict[Space, set[Space]] = defaultdict(set)
        for space, rows in (*self.doors.items(), *self.later.items()):
            for rec in rows:
                self._into[world._place(world._by_ref[rec.link])].add(space)
            if len(space) == 3:
                self._into[space[:2]].add(space)
        self._before: dict[Space, set[Space]] = {}

    def walk_on(self, nav: Any, tables: dict[int, walks.Table] | None = None) -> None:
        """These are the paths. `tables`: the walks between the doors of the open lands (`walks.load`)."""
        self.nav, self.tables = nav, tables or {}
        self._lands.clear()
        self._seen.clear()
        self._reach.clear()

    def open_lands(self) -> dict[int, walks.Walks]:
        """The lands whose walks are worth measuring."""
        spaces = [space for space in self.doors if space[0] and len(space) == 2 and not self._parted(space)]
        return {space[1]: land for space in spaces if (land := self.land(space)) and land.grid is not None}

    # The places

    def _paths(self, space: Space) -> Any:
        """The paths of a room, or of a land whose parts are places of their own."""
        if self.nav is None:
            return None
        if not space[0]:
            return self.nav.for_cell(space[1])
        if len(space) == 3 or not self._parted(space):
            return None
        floorroute.bridge(self.nav, self.world)
        return self.nav.for_world(space[1])

    def _parted(self, space: Space) -> bool:
        """Whether only doors may join two places of this land: a plane of Oblivion, or a town in pieces."""
        return space[1] in getattr(self.world, "in_pieces", ()) or space[1] in self.world.planes

    def place(self, cell: int | None, p: Any) -> Node:
        """What this spot hangs together with on foot. The second is None where that is not known."""
        space = self.world._at(cell, p)
        grid = self._paths(space) if p is not None and len(p) > 2 else None
        if grid is None or not grid.pts:
            return space, None
        return space, floorroute._on_land(grid, p) if space[0] else floorroute.part_at(grid, p)

    def _state(self, can: Can) -> tuple[Any, ...]:
        """The gates as she knows them: they part the floors."""
        return tuple(getattr(self.nav, "told", {}).items()), can.opened

    def seen(self, state: Any) -> tuple[dict[Any, Any], dict[Any, Any]]:
        """What has been looked up while the gates stood so: the places of the doors, and the parts of rooms
        that hang together without one."""
        self._seen[state] = found = self._seen.pop(state, None) or ({}, {})
        if len(self._seen) > KEPT:
            self._seen.popitem(last=False)
        return found

    def stand(self, rec: Any, out: bool = False) -> tuple[Node, tuple[float, ...] | None]:
        """Where one stands to use this door, or with `out` where one comes out of it."""
        front = floorroute.landing(rec) if out else floorroute._front(rec)
        if front is None:
            return (self.world._place(rec), None), None
        # Without the spot before it, the middle of the door is known: 290 units up in a citadel.
        for drop in (0.0,) if rec.approach is not None else (0.0, 150.0, 300.0):
            if (node := self.place(rec.cell, (*front[:2], front[2] - drop)))[1] is not None:
                break
        return node, front

    def land(self, space: Space) -> walks.Walks | None:
        """The walks of an open land. None where the straight line will do."""
        return None if not space[0] or len(space) == 3 or self._parted(space) else self.walks(space)

    def walks(self, space: Space) -> walks.Walks:
        """The walks along the paths of this place."""
        if space not in self._lands:
            ends = {rec.ref: front for rec in (*self.doors.get(space, ()), *self.later.get(space, ()))
                    if (front := floorroute._front(rec))}
            get = getattr(self.nav, "for_world" if space[0] else "for_cell", lambda _: None)
            grid = get(space[1]) if len(space) == 2 else None
            stops = {rec.ref: rec.pos[:3] for rec in self.world._landmarks.get(space[1], ())
                     if rec.ref} if space[0] else {}
            self._lands[space] = walks.Walks(grid, ends, self.tables.get(space[1]), stops)
        return self._lands[space]

    def leads(self, here: Space, there: Space) -> bool:
        """Whether any doors at all lead from the one place to the other, open or shut."""
        if there not in self._before:
            found, todo = {there}, [there]
            while todo:
                new = self._into.get(todo.pop(), set()) - found
                found |= new
                todo += new
            self._before[there] = found
        return here in self._before[there]

    # The questions

    def stands_on(self, cell: int, p: Any, can: Can | None = None) -> tuple[Any, ...]:
        """All that decides which places there is a way to from this spot. How long the ways are is another
        matter: from anywhere on the same floor the same ones are open."""
        can, world = can or self.can, self.world
        return (self.place(cell, p), can, world.came_by, world.gate_in, tuple(world.fallen.items()),
                frozenset(getattr(world, "barred", ())), self._state(can))

    def reach(self, cell: int, p: Any, can: Can | None = None, exact: bool = True) -> Reach:
        """All that one gets to from this spot, as far as anybody has asked. Without `exact` it may be the
        search from another spot of the same floor: enough to tell whether there is a way at all."""
        can = can or self.can
        where = self.stands_on(cell, p, can)
        key = tuple(round(v) for v in p[:3]) if exact else None, where
        found = self._reach.pop(key, None) or Reach(self, where[0], tuple(map(float, p[:3])), can)
        self._reach[key] = found
        if len(self._reach) > KEPT:
            self._reach.popitem(last=False)
        return found

    def plan(self, src: tuple[int, Any], dst: tuple[int, Any], abilities: Can | None = None,
             snapshot: Any = None) -> Way | NoWay:
        """The way from a cell and the spot in it to another. Any spot of the other cell will do when it has
        none, or hangs above every path. `snapshot` is what the game tells about the locks around her."""
        can = abilities or self.can
        if snapshot is not None:
            can = with_locks(can, snapshot, self.world)
        reach = self.reach(*src, can)
        there = self.place(*dst)
        up = round(dst[1][2] - src[1][2]) if dst[1] is not None and len(dst[1]) > 2 else 0
        return reach.to(there, dst[1]) or NoWay("cut_off", up, reach.nearest(there, dst[1]))

    def certain(self, way: Way) -> list[Any]:
        """The steps as far as anybody can tell: not beyond a door that leads wherever the lot falls."""
        out = []
        for rec, _ in way.steps:
            out.append(rec)
            if self.drawn(rec):
                break
        return out

    def drawn(self, rec: Any) -> bool:
        """Whether nobody knows yet where this door leads."""
        return bool(getattr(rec, "leads", ())) and rec.ref not in self.world.fallen


def with_locks(can: Can, snapshot: Any, world: Any) -> Can:
    """The locks as the game tells them now. Of a door that has its lock on the other side it tells nothing:
    it says that the door itself has none."""
    seen = {ref: row for row in snapshot.locks if row.is_door and (ref := protocol.parse_hex_id(row.ref))}
    known = getattr(world, "_by_ref", {})
    free = frozenset(ref for ref, row in seen.items() if row.locked is False
                     and not getattr(known.get(ref), "lock_beyond", False))
    return can._replace(unlocked=can.unlocked | free) if free else can


class Reach:
    """The search from one spot. It goes on as far as each question needs."""

    def __init__(self, atlas: Atlas, start: Node, at: tuple[float, ...], can: Can) -> None:
        self.atlas, self.start, self.at, self.can = atlas, start, at, can
        world = atlas.world
        self._barred = can.shut | getattr(world, "barred", frozenset())
        self._nodes, self._feet = atlas.seen(atlas._state(can))
        self._gates: dict[Space, frozenset[str]] = {}
        self._switches: dict[frozenset[str], dict[Space, list[Any]]] = {}
        self._best: dict[Any, float] = {}
        self._before: dict[Any, float] = {}  # doors of the open land
        self._tie = 0
        self._heap: list[tuple[float, int, Any, _Stand]] = []
        self.arrived: dict[Space, list[_Stand]] = defaultdict(list)
        self._add(("start",), _Stand(0.0, 0.0, start, at, None, None, 0, can.opened, 0))

    def _add(self, key: Any, stand: _Stand) -> None:
        key = (*key, stand.free, stand.unsure)
        if stand.cost < self._best.get(key, math.inf):
            self._best[key] = stand.cost
            self._tie += 1
            heapq.heappush(self._heap, (stand.cost, self._tie, key, stand))

    def _go_on(self) -> _Stand | None:
        """The next nearest place she comes to."""
        while self._heap:
            cost, _, key, stand = heapq.heappop(self._heap)
            if cost > self._best[key]:
                continue
            self.arrived[stand.node[0]].append(stand)
            if stand.long < MOST:
                for new, there in self._from(stand):
                    self._add(new, there)
            return stand
        return None

    def stands(self, space: Space, most: list[float]) -> Iterator[_Stand]:
        """Where she comes to in this space, the nearest first, up to a cost of `most`: whoever asks lowers
        it on the way."""
        if not self.atlas.leads(self.start[0], space):
            return
        n = 0
        while True:
            known = self.arrived.get(space, ())
            while n < len(known):
                yield known[n]
                n += 1
            if self._heap and self._heap[0][0] < most[0]:
                self._go_on()
            elif n >= len(self.arrived.get(space, ())):
                return

    def _node(self, rec: Any, out: bool = False) -> tuple[Node, tuple[float, ...] | None]:
        if (found := self._nodes.get((rec.ref, out))) is None:
            found = self._nodes[rec.ref, out] = self.atlas.stand(rec, out)
        return found

    def _leg(self, stand: _Stand, to: Any) -> float:
        """The walk from there to a spot on the same ground."""
        land = self.atlas.walks(stand.node[0])
        if stand.door in land.index:
            return float(land.from_spot(to)[land.index[stand.door]])  # as far as the other way round
        return land.between(stand.at, to)

    def to(self, there: Node, at: Any) -> Way | None:
        """The best way there. `at`: the spot, when only that one will do."""
        best, found = [math.inf], None
        open_land = self.atlas.land(there[0])
        same = self.start[0] == there[0] and (None in (self.start[1], there[1]) or self.start == there)
        if same and open_land is None:
            walk = self.atlas.walks(there[0]).between(self.at, at) if at is not None else 0.0
            return Way((), walk, walk, walk, walk)
        by_map = BY_MAP + open_land.from_map_to(at) if open_land is not None and at is not None else math.inf
        for stand in self.stands(there[0], best):
            if stand.cost >= best[0] or None not in (stand.node[1], there[1]) and stand.node[1] != there[1]:
                continue
            leg = self._leg(stand, at) if at is not None else 0.0
            cost = stand.cost + min(leg, by_map)
            if cost < best[0]:
                best[0], found = cost, (stand, leg)
        return self._way(*found, best[0]) if found else None

    def out(self, there: Callable[[Space], bool]) -> Way | None:
        """The best way to any space that is `there`."""
        for stand in self.everywhere():
            if there(stand.node[0]) and stand.door is not None:
                return self._way(stand, 0.0, stand.cost)
        return None

    def everywhere(self) -> Iterator[_Stand]:
        """All places she comes to, the nearest first."""
        every = sorted((stand for rows in self.arrived.values() for stand in rows), key=lambda s: s.cost)
        yield from every
        while (stand := self._go_on()) is not None:
            yield stand

    def _way(self, stand: _Stand, leg: float, cost: float) -> Way:
        rows = steps_of(stand.path)
        walk = stand.walk + leg
        return Way(tuple((rec, at) for rec, at, _ in rows), walk, rows[0][2] if rows else walk,
                   rows[1][2] if len(rows) > 1 else walk, cost, stand.door, stand.unsure)

    def nearest(self, there: Node, at: Any) -> str | None:
        """The first door towards the place nearest to one that no way leads to."""
        rows = [stand for stand in self.arrived.get(there[0], ()) if stand.path]
        if at is None or not rows:
            return None
        first = steps_of(min(rows, key=lambda s: math.dist(s.at, at[:3])).path)[0][0]
        return protocol.fmt_id(first.ref)

    # One step of the search

    def _from(self, s: _Stand) -> Iterable[tuple[Any, _Stand]]:
        space, part = s.node
        grid = self.atlas._paths(space)
        if len(space) == 3 and (island := self.atlas.world._islands.get(space)) and island.down:
            yield ("down", s.door), s._replace(cost=s.cost + BALCONY_COST, node=(space[:2], None))
        if grid is not None and grid.pts and part is not None:
            yield from self._over_land(s, grid) if space[0] else self._over_floor(s, grid)
        yield from self._by_switch(s, grid)
        yield from self._by_door(s)

    def _moved(self, s: _Stand, part: int, to: Any, cost: float, off: Any) -> tuple[Any, _Stand]:
        walk = math.dist(s.at, off) + math.dist(off, to)
        return ("part", s.node[0], part), s._replace(
            cost=s.cost + walk + cost, walk=s.walk + walk, node=(s.node[0], part), at=tuple(to), door=None)

    def _over_land(self, s: _Stand, land: Any) -> Iterable[tuple[Any, _Stand]]:
        """Through the great gates that stand open, over the bridges that are out, and down the ledges."""
        terrace = floorroute._terraces(land)
        for gate, *ends in floorroute._passes(land) if s.free else ():
            for i, j in (ends, ends[::-1]) if gate.ref in s.free else ():
                if terrace[i] == s.node[1]:
                    yield self._moved(s, terrace[j], land.pts[j], 0.0, land.pts[i])
        for i, j in getattr(land, "drops", {}).items():
            if terrace[i] == s.node[1] != terrace[j]:
                yield self._moved(s, terrace[j], land.pts[j], HOP_COST, land.pts[i])

    def _over_floor(self, s: _Stand, grid: Any) -> Iterable[tuple[Any, _Stand]]:
        """Through a gate that she can open from here, and off a ledge."""
        if (found := self._feet.get(s.node)) is None:
            found = self._feet[s.node] = floorroute._on_foot(grid, s.node[1])
        for part, (i, falls) in found.items():
            yield self._moved(s, part, grid.pts[i], DROP_COST if falls else PULL_COST, grid.pts[i])

    def _pulls(self, free: frozenset[str]) -> dict[Space, list[Any]]:
        """The switches that still open something, by place."""
        if free not in self._switches:
            found = self._switches[free] = defaultdict(list)
            for pull in floorroute._pulls(self.atlas.nav, free):
                if pull.cell in self.atlas.world._cells:
                    found[self.atlas.world._space(pull.cell)].append(pull)
        return self._switches[free]

    def _by_switch(self, s: _Stand, grid: Any) -> Iterable[tuple[Any, _Stand]]:
        space, part = s.node
        if grid is None or part is None:
            return
        for pull in self._pulls(s.free).get(space[:2], ()):
            free = floorroute._after(pull, s.free)
            if free == s.free or (front := self._used_from(pull, s, grid)) is None:
                continue
            walk = math.dist(s.at, front)
            yield ("part", space, part), s._replace(
                cost=s.cost + walk + PULL_COST, walk=s.walk + walk, at=front, door=None, free=free,
                path=(s.path, pull, s.at, s.walk + walk), long=s.long + 1)
        for fall in self.can.falls:
            if space != (False, fall.cell) or (front := self._used_from(fall, s, grid)) is None or (
                    below := floorroute._below(grid, fall.floor)) is None:
                continue
            walk = s.walk + math.dist(s.at, front)
            key, there = self._moved(s, floorroute._parts(grid)[below], grid.pts[below], FALL_COST, front)
            yield key, there._replace(path=(s.path, fall, s.at, walk), long=s.long + 1)

    @staticmethod
    def _used_from(rec: Any, s: _Stand, grid: Any) -> tuple[float, ...] | None:
        """Where she stands to use this switch, if that is on this part. It hangs on a wall, or stands on a
        pillar."""
        if (front := floorroute._front(rec)) is None:
            return None
        look = floorroute._on_land if s.node[0][0] else floorroute.part_at
        parts = (look(grid, (*front[:2], front[2] - drop)) for drop in (0.0, 150.0, 300.0))
        return front if next((part for part in parts if part is not None), None) == s.node[1] else None

    def _by_door(self, s: _Stand) -> Iterable[tuple[Any, _Stand]]:
        atlas, (space, part) = self.atlas, s.node
        # Every place is measured along its paths, from wherever one looks at it. Where only the place she was
        # in was, a yard sent her into the hall, and the hall out again. So did the two halves of New Sheoth.
        land = atlas.walks(space)
        doors = atlas.doors.get(space, ())
        later = atlas.later.get(space, ())
        if not doors and not later:
            return
        by_map = land.from_map
        legs = land.from_door(s.door) if s.door in land.index else land.from_spot(s.at)
        for n, rec in enumerate((*doors, *later)):
            if rec.ref in self._barred or rec.ref == s.door and not rec.leads:
                continue
            node, front = self._node(rec)
            if front is None:
                continue
            opens = part is not None and part >= 0 and self._apart(node)
            if None not in (part, node[1]) and part != node[1] and not opens:
                continue
            walk = float(legs[land.index[rec.ref]])
            here = s.cost + min(walk, BY_MAP + float(by_map[land.index[rec.ref]]))
            spot = rec.ref, rec.link, s.free, s.unsure, s.toll
            if here >= self._before.get(spot, math.inf):
                continue  # she has stood there before, by a shorter way
            self._before[spot] = here
            go = self._through(s, rec, max(s.unsure, OPENS if opens else LATER if n >= len(doors) else 0))
            if go is None:
                continue
            other, price, unsure, toll = go
            if part is not None and node[1] is None:
                price += PRIVATE_COST  # it is off the paths: nobody knows whether one gets to it
            to, out = self._node(other, out=True)
            if to[1] is None and (paths := atlas._paths(to[0])) is not None and paths.pts:
                price += PRIVATE_COST  # where in there one comes out nobody knows
            yield ("door", other.ref), _Stand(
                here + DOOR_COST + price, s.walk + walk, to, tuple((out or front)[:3]), other.ref,
                (s.path, rec, s.at, s.walk + walk), s.long + 1, self._opened(s.free, to[0]), unsure, toll)

    @staticmethod
    def _apart(node: Node) -> bool:
        """Whether it is on a floor of a room that no path is on and that no way was found to: below stairs
        that a ring opens in the Priory of the Nine, behind the pillar of Vahtacen."""
        return not node[0][0] and node[1] is not None and node[1] < 0

    def _opened(self, free: frozenset[str], space: Space) -> frozenset[str]:
        """What she has opened on the way, as far as it matters in the land she comes to."""
        if not space[0] or free == self.can.opened:
            return free
        if space not in self._gates:
            here = [gate for gate in floorroute.great_gates(self.atlas.nav) if gate.cell == space[1]]
            self._gates[space] = frozenset(
                ref for gate in here for ref in (gate.ref, *(switch.ref for switch in gate.switches)))
        return self.can.opened | free & self._gates[space]

    def _through(self, s: _Stand, rec: Any, unsure: int) -> tuple[Any, float, int, float] | None:
        """The door she comes out of behind this one, what that costs, how sure it is, and the toll."""
        world, other = self.atlas.world, self.atlas.world._by_ref[rec.link]
        dest = world._space(other.cell)
        if rec.leads:
            if not world.may_lead(rec) or world.elsewhere(rec, dest):
                return None
            back = world._by_ref.get(world.gate_in) if world.leads_home(rec) else None
            if back is not None:
                other = back  # one record for the gates of all planes, and linked to one near Cheydinhal
            elif rec.ref not in world.fallen:
                if any(row.ref == rec.link or row.link == rec.ref for row, _, _ in steps_of(s.path)):
                    return None  # the lot has fallen: back in through that door is the same cave
                unsure = max(unsure, LOT)
        price = (unsure - s.unsure) * UNSURE_COST
        if rec.mapped_lock and rec.ref not in self.can.unlocked:
            price += PRIVATE_COST
        if dest[0]:
            return other, price + s.toll, unsure, 0.0
        toll = PRIVATE_COST if protocol.fmt_id(dest[1]) in world._owners else (
            CROSSING_COST if s.node[0][0] else 0.0)
        return other, price, unsure, max(s.toll, toll)
