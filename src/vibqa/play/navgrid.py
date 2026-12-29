"""Route planning on the game's own pathgrids (`PGRD`), for the senses v3 `go_to {marker}` skill.

Oblivion's exterior cells carry the node graphs its NPCs path on. Each `PGRD` record holds points in
world coordinates (`PGRP`: x, y, z float, connection count, 3 pad bytes), the connections of every point
in order (`PGRR`: int16 point indexes) and the links into the neighbouring cells (`PGRI`: a local point
index, 2 pad bytes and the x, y, z of the point it joins over the cell border).

Each exterior worldspace gets its own graph, built in one pass over `Oblivion.esm` and cached. `route` runs
A* from the player's position to a goal that may be off the graph (a creature in the lake): leaving the
graph for the goal costs OFF_GRID_FACTOR times the straight distance, so the route follows paths as far
as they help and then heads straight for it. Steep land routes first try a path with a level anchor at
each end. The skill walks the route's waypoints with the same
synthetic input as every other turn; the graph only chooses where to aim.

Interior cells carry one `PGRD` each (in the cell's temporary children; no PGRI: an interior links to
nothing outside). Each becomes its own small NavGrid in `NavGrid.interiors`, keyed by the cell's form ID,
and is never joined to Tamriel or another interior: `for_cell` hands out one graph. Interior graphs set
`z_tol`: a building has floors above each other, so the legs off the graph (start to node, node to goal)
only join nodes about level with their end; floors meet only by the PGRR edges of the stairs.
"""

from __future__ import annotations

import heapq
import json
import math
import struct
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from vibqa.play.esm_names import _GRP, _REC, _record_data, _subrecords

NAV_VERSION = 3  # v3: independent exterior worldspaces
TAMRIEL = 0x0000003C
CELL = 4096.0
OFF_GRID_FACTOR = 2.0  # a straight leg off the graph (water, open ground) costs this much per unit
START_LINKS = 6  # nearest nodes the start joins
START_RADIUS = 900.0
LAND_ANCHOR = 300.0  # Long land routes should reach a node near their destination.
INDOOR_ANCHOR = 120.0  # One waypoint's arrival radius. Longer jumps can cross partitions.
INDOOR_STRAIGHT = 600.0  # a straight leg indoors is this long at most where the grid has a way
EXTRA_EXPANSIONS = 6000  # Bound the search past the cheapest off-grid shortcut.
START_FREE = 200.0  # start legs up to this long cost their length; longer ones (not the nearest) cost double
AVOID_RADIUS = 60.0  # nodes this close to a point the walker could not reach are skipped on a replan
OTHER_SIDE = math.radians(45.0)  # a link this far aside comes to a node from another side
LINK_SNAP = 48.0  # a PGRI foreign point matches the nearest node within this distance
# Interior floors (WawnetInnTavern: cellar ~800, main floor ~914, entry ~978, upstairs ~1100). A start leg
# joins nodes within START_Z_TOL of the player's feet; the goal leg leaves from nodes at most GOAL_Z_BELOW
# under the goal (a door's or a person's reference point is at or above the floor) or GOAL_Z_ABOVE over it.
START_Z_TOL = 100.0
# AI-352 sig_p32: on the Oblivion plane the walkways are stacked. Outdoors the start joined the nodes nearest
# across the floor, a walkway 400-500 above, and travel walked the ground beneath it toward nodes it could
# never reach, ending off the grid by the lava. Outdoor starts now rank nodes with the height counted this
# many times. When a node within START_Z_TOL of our height is among them, a leg to one more than START_Z_TOL
# above or below costs the rise as a leg off the graph.
START_RISE_WEIGHT = 2.0
BLOCKED = (600.0, 4000.0)  # price of a link she was stopped on, once and again: how much longer a way round
# may be. A post beside the line is stepped around, a wall is not.
# AI-424: a passage the graph leaves out. One way ends at it and points at the next one.
GAP, GAP_RISE = 320.0, 40.0  # how long it is at most, and how far up or down
GAP_FACING = 600.0  # and between two ends that face each other, as before and behind a door
GAP_LINE, GAP_ON = 0.97, 0.95  # cosine of the turn into it at the end of the one way, and out of it
GAP_PRICE = 400.0  # nobody has walked it: a way round that is not much longer comes first
DROP_OUT, DROP_DOWN = (100.0, 320.0), 500.0  # how far out from a ledge one lands, and how deep. 600 hurts
DROP_LINE = 0.95  # cosine of the turn from the way to the ledge to the way off it
DROP_PRICE = 600.0
HOLE_XY, HOLE_DZ = 320.0, 60.0  # from the middle of a hole in the floor to the paths above and below it
GOAL_Z_BELOW = 110.0
GOAL_Z_ABOVE = 60.0
# A thing that hangs this high above a floor is still within arm's reach. It counts only when no floor closer
# to its height is near. The Sigil Stones hang 96 to 121 above their walkway (AI-563).
GOAL_HANGS = 130.0
PIT = 400.0  # a floor this far below a straight walk is no floor of it


@dataclass(slots=True)
class NavGrid:
    pts: list[tuple[float, float, float]] = field(default_factory=list)
    adj: list[list[int]] = field(default_factory=list)
    # Interiors always limit the height of off-grid legs. Exteriors do so during anchored searches.
    z_tol: float | None = None
    interiors: dict[int, NavGrid] = field(default_factory=dict)
    exteriors: dict[int, NavGrid] = field(default_factory=dict)
    primary: int = TAMRIEL
    # Session-local travel costs for a dangerous approach observed on a failed branch.
    # Never persist these in the shared ESM cache or remove a real connection.
    risk: dict[tuple[int, int], float] = field(default_factory=dict)
    gaps: set[tuple[int, int]] = field(default_factory=set)  # links that are only supposed (see _join_gaps)
    drops: dict[int, int] = field(default_factory=dict)  # one way down off a ledge, supposed too (_add_drops)
    gates: tuple[Any, ...] = ()  # that stand across its links (see levers.split)
    told: dict[str, bool | None] = field(default_factory=dict)  # of them all: whether they are open
    _buckets: dict[tuple[int, int], list[int]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._index()

    def for_cell(self, cell_id: int | None) -> NavGrid | None:
        """The pathgrid of interior cell `cell_id`, or None (no pathgrid, or not an interior cell)."""
        return None if cell_id is None else self.interiors.get(int(cell_id))

    def for_world(self, world: int | None) -> NavGrid | None:
        """Exterior coordinates can overlap across worldspaces. Never substitute another graph."""
        if world is None:
            return None
        return self if world == self.primary else self.exteriors.get(world)

    def _index(self) -> None:
        self._buckets = {}
        for i, p in enumerate(self.pts):
            self._buckets.setdefault((math.floor(p[0] / 1024.0), math.floor(p[1] / 1024.0)), []).append(i)

    def mark_risk(self, point: list[float], radius: float = 230.0) -> None:
        """Prefer nearby alternatives, including when the danger is midway along an edge."""
        for _, i in self.near(point[0], point[1], START_RADIUS + radius):
            a = self.pts[i]
            for j in self.adj[i]:
                b = self.pts[j]
                delta = [b[k] - a[k] for k in range(3)]
                size = sum(d * d for d in delta)
                if size == 0:
                    continue
                along = sum((point[k] - a[k]) * delta[k] for k in range(3)) / size
                t = max(0.0, min(1.0, along))
                distance = math.dist(point, [a[k] + t * delta[k] for k in range(3)])
                if distance < radius:
                    cost = 4 * (radius - distance)
                    self.risk[i, j] = self.risk[j, i] = max(cost, self.risk.get((i, j), 0.0))

    def mark_zone(self, zone: Any, price: float) -> None:
        """The same for a trap that waits for somebody in a box: a price on the links through it."""
        for i, j in self.through(zone):
            self.risk[i, j] = max(price, self.risk.get((i, j), 0.0))

    def through(self, zone: Any) -> set[tuple[int, int]]:
        """The links that run through this box, in both directions."""
        near = self.near(zone.pos[0], zone.pos[1], START_RADIUS + max(zone.half[:2]))
        found = {(i, j) for _, i in near for j in self.adj[i] if zone.crossed(self.pts[i], self.pts[j])}
        return found | {(j, i) for i, j in found}

    def block(self, a: list[float], b: list[float]) -> bool:
        """The way from `a` to the node at `b` was barred: routes go round it from now on, where there is a
        way round. `a` is a node, or near one. False when no link joins the two, or it has its full price.

        In Undertow Cavern a plank wall runs across three links of one node. onward_try_023 left the nodes
        behind the wall out of her plans, one after the other, and with them the open way past its end."""
        j = next((n for _, n in self.near(b[0], b[1], 1.0) if abs(self.pts[n][2] - b[2]) <= 1.0), None)
        i = None if j is None else next(
            (n for _, n in self.near(a[0], a[1], INDOOR_ANCHOR)
             if (j in self.adj[n] or self.drops.get(n) == j)
             and abs(self.pts[n][2] - a[2]) <= START_Z_TOL), None)
        if i is None:
            return False
        if self.drops.get(i) == j:
            del self.drops[i]
            return True
        if (i, j) in self.gaps:  # so there is no passage
            self.gaps -= {(i, j), (j, i)}
            self.adj[i].remove(j)
            self.adj[j].remove(i)
            return True
        price = next((p for p in BLOCKED if p > self.risk.get((i, j), 0.0)), None)
        if price is None:
            return False
        self.risk[i, j] = self.risk[j, i] = price
        return True

    def near(self, x: float, y: float, radius: float) -> list[tuple[float, int]]:
        """(xy distance, node) within `radius`, nearest first."""
        r = int(math.ceil(radius / 1024.0))
        bx, by = math.floor(x / 1024.0), math.floor(y / 1024.0)
        out = []
        for gx in range(bx - r, bx + r + 1):
            for gy in range(by - r, by + r + 1):
                for i in self._buckets.get((gx, gy), ()):
                    d = math.hypot(self.pts[i][0] - x, self.pts[i][1] - y)
                    if d <= radius:
                        out.append((d, i))
        out.sort()
        return out

    def descent(self, start: list[float], goal: list[float], avoid: list[list[float]]) -> list[list[float]]:
        """Try short, downward gaps only between disconnected indoor pathgrids.

        NPCs cannot walk off every ledge that a player can. These are hypotheses, never
        stored as map edges. Prefer real paths, never infer an ascent or a long fall.
        """
        if self.z_tol is None or len(start) < 3 or len(goal) < 3 or start[2] <= goal[2]:
            return []

        return self._indoor_path(start, goal, avoid, [])

    def over_pit(self, start: list[float], goal: list[float]) -> bool:
        """Whether this straight walk indoors is long and leads over a floor far below, with none at its own
        height. rt_shara_08 walked at the Sigil Stone from 900 units away and fell 700 (AI-563)."""
        far = math.dist(start[:2], goal[:2])
        if self.z_tol is None or far <= INDOOR_STRAIGHT:
            return False
        for n in range(1, int(far // INDOOR_ANCHOR)):
            x, y, z = (a + (b - a) * n * INDOOR_ANCHOR / far for a, b in zip(start, goal, strict=True))
            floors = [z - self.pts[i][2] for _, i in self.near(x, y, 2 * INDOOR_ANCHOR)]
            if floors and min(floors) > PIT:
                return True
        return False

    def off_ledge(self, start: list[float], goal: list[float], avoid: list[list[float]]) -> list[list[float]]:
        """The way to another part of this place by a drop off the end of a ledge (see _add_drops)."""
        if not self.drops or self.z_tol is None or len(start) < 3 or len(goal) < 3:
            return []
        return self._indoor_path(start, goal, avoid, [], self.drops)

    def drops_here(self, before: list[float], after: list[float]) -> bool:
        """Whether a fall from `before` to `after` is one of these drops, and no deeper than it."""
        for i, j in self.drops.items():
            (x, y, z), (u, v, low) = self.pts[i], self.pts[j]
            if before[2] > z + START_Z_TOL or after[2] < low - START_Z_TOL:
                continue
            size = math.hypot(u - x, v - y) or 1.0
            ahead = ((before[0] - x) * (u - x) + (before[1] - y) * (v - y)) / size
            aside = abs((before[0] - x) * (v - y) - (before[1] - y) * (u - x)) / size
            if -DROP_OUT[0] <= ahead <= size + DROP_OUT[0] and aside <= DROP_OUT[0]:
                return True
        return False

    def detour(self, start, goal, avoid, gates):
        """Route around observed closed gates without mutating the shared graph."""
        if not gates or self.z_tol is None:
            return []
        return self._indoor_path(start, goal, avoid, gates)

    def _indoor_path(self, start, goal, avoid, gates, drops=None):
        from vibqa.play import levers

        made = levers.split(self)
        cut = made.cut if made else frozenset()
        blocked = {
            i
            for point in gates
            for _, i in self.near(*point[:2], 105)
            if abs(self.pts[i][2] - point[2]) <= 150
        }
        if gates and not blocked:
            return []

        def anchor(pos, tolerance):
            beyond = levers.behind(self, pos)
            return min(
                (
                    i
                    for _, i in self.near(*pos[:2], 260 if drops is None else 400)
                    if i not in blocked and i not in beyond and abs(self.pts[i][2] - pos[2]) <= tolerance
                ),
                key=lambda i: math.dist(self.pts[i], pos),
                default=None,
            )

        first = anchor(start, self.z_tol)
        last = anchor(goal, max(self.z_tol, GOAL_Z_BELOW) if gates else self.z_tol)
        if first is None or last is None:
            return []
        component: dict[int, int] = {}
        for i in range(len(self.pts)):
            if i in component or i in blocked:
                continue
            component[i] = i
            stack = [i]
            while stack:
                for j in self.adj[stack.pop()]:
                    if j not in component and j not in blocked:
                        component[j] = i
                        stack.append(j)
        shut_off = drops is not None and made and made.part[first] != made.part[last]
        if not gates and component[first] == component[last] and not shut_off:
            return []
        blocked.update(i for point in avoid for _, i in self.near(*point[:2], AVOID_RADIUS))

        def aligned(i, j):
            # A short break along an existing corridor can be a scripted opening.
            # Require a dead end and continuing edges pointing in the same direction.
            a, b = self.pts[i], self.pts[j]
            v = (b[0] - a[0], b[1] - a[1])
            for k in self.adj[i]:
                if k in blocked:
                    continue
                p = self.pts[k]
                u = (a[0] - p[0], a[1] - p[1])
                if u[0] * v[0] + u[1] * v[1] > 0.9 * math.hypot(*u) * math.hypot(*v):
                    return True
            return False

        def gap(i, j, d):
            if j in blocked or component[i] == component[j] or d < 50:
                return False
            dz = self.pts[i][2] - self.pts[j][2]
            if not gates:
                return drops is None and 100 <= dz <= 210
            return (
                abs(dz) <= 60
                and min(len(self.adj[i]), len(self.adj[j])) == 1
                and aligned(i, j)
                and aligned(j, i)
                and all(math.dist(self.pts[k][:2], g[:2]) > 260 for k in (i, j) for g in gates)
            )

        cost = {first: 0.0}
        prev = {first: -1}
        heap = [(0.0, first)]
        while heap:
            g, i = heapq.heappop(heap)
            if g != cost[i]:
                continue
            if i == last:
                path = []
                while i != -1:
                    path.append(list(self.pts[i]))
                    i = prev[i]
                return path[::-1]
            p = self.pts[i]
            candidates = [(j, 0) for j in self.adj[i] if (i, j) not in cut]
            candidates.extend((j, 600) for d, j in self.near(*p[:2], 260 if gates else 210) if gap(i, j, d))
            if drops and i in drops:
                candidates.append((drops[i], DROP_PRICE))
            for j, penalty in candidates:
                value = g + math.dist(p, self.pts[j]) + penalty
                if j not in blocked and value < cost.get(j, math.inf):
                    cost[j] = value
                    prev[j] = i
                    heapq.heappush(heap, (value, j))
        return []

    def route(
        self,
        start: list[float],
        goal: list[float],
        *,
        avoid: list[list[float]] | None = None,
        max_expand: int = 60000,
        off_factor: float = OFF_GRID_FACTOR,
    ) -> list[list[float]]:
        """Waypoints (x, y, z) from `start` toward `goal`, ending with the goal itself. Just [goal] when no
        node is near the start or the straight line is cheapest. Nodes within AVOID_RADIUS of a point in
        `avoid` (waypoints the walker got stuck on the way to) are left out. `off_factor` prices the legs
        off the graph: high for a goal on land among buildings (a straight leg there meets walls the graph
        goes round), low for open water. With `z_tol` set (an interior), off-graph legs only join nodes
        level with their end, and a straight line to a goal on another floor is no option."""
        if off_factor > OFF_GRID_FACTOR and (
            (self.z_tol is not None and math.dist(start, goal) > INDOOR_ANCHOR)
            or (
                self.z_tol is None and len(start) > 2 and len(goal) > 2
                and abs(start[2] - goal[2]) > START_Z_TOL and math.dist(start[:3], goal[:3]) > LAND_ANCHOR
            )
        ):
            # Off-grid legs can jump across walls and between levels. Prefer
            # the pathgrid when it connects level anchors at both ends.
            path = self.anchored_route(start, goal, avoid=avoid, max_expand=max_expand, off_factor=off_factor)
            if path:
                return path
        return self._search(start, goal, avoid, max_expand, off_factor, False)

    def anchored_route(
        self,
        start: list[float],
        goal: list[float],
        *,
        avoid: list[list[float]] | None = None,
        max_expand: int = EXTRA_EXPANSIONS,
        off_factor: float = OFF_GRID_FACTOR,
    ) -> list[list[float]]:
        """Join nearby level anchors by pathgrid edges. Return an empty path if none is found."""
        return self._search(start, goal, avoid, min(max_expand, EXTRA_EXPANSIONS), off_factor, True)

    def rejoin(self, start, goal, blocked, off_factor) -> list[list[float]]:
        """Leave a blocked approach via a different nearby start on a connected route.

        A failed straight approach says nothing about reaching the same node from
        another side. Restrict just the first leg, leaving all graph edges usable.
        """
        radius = 2 * (LAND_ANCHOR if self.z_tol is None else INDOOR_ANCHOR)
        links = []
        for distance, i in self.near(*start[:2], radius):
            x, y, z = self.pts[i]
            if distance <= INDOOR_ANCHOR or abs(z - start[2]) > START_Z_TOL or not self.adj[i]:
                continue
            # Require at least 75 degrees of separation from each failed heading.
            if any((x - start[0]) * dx + (y - start[1]) * dy > distance * 0.25882 for dx, dy in blocked):
                continue
            links.append((distance, i))
            if len(links) == START_LINKS:
                break
        if not links:
            return []
        return self._search(start, goal, None, EXTRA_EXPANSIONS, off_factor, True, links)

    ISLAND_MAX = 400  # nodes: a pathgrid component this small round a target is an island, not the main grid
    ISLAND_GAP = 1500.0  # how far from the island to look for the main grid

    def island_route(
        self, start: list[float], goal: list[float], *, avoid=None, off_factor: float = OFF_GRID_FACTOR
    ) -> list[list[float]]:
        """AI-329: a route into a small pathgrid island round the goal, through its entry from the rest.

        Fallen Rock Cave's door sits on a 12-node island; its only join to the main grid is about 1,300
        units south-east and 250 lower. A straight line over the rock always priced cheapest, and
        DeepSeek f3d7/145b walked into the same rock face 13 times. Empty when the goal is on the main
        grid or no join is found. Ends with the goal, like `route`."""
        if self.z_tol is not None:
            return []
        near = self.near(goal[0], goal[1], LAND_ANCHOR)
        if not near:
            return []
        home = near[0][1]
        island, queue = {home: -1}, [home]
        while queue:
            i = queue.pop()
            for j in self.adj[i]:
                if j not in island:
                    island[j] = i
                    if len(island) > self.ISLAND_MAX:
                        return []
                    queue.append(j)
        best = None
        for i in island:
            p = self.pts[i]
            for d, j in self.near(p[0], p[1], self.ISLAND_GAP):
                if j not in island and self.adj[j]:
                    if best is None or d < best[0]:
                        best = (d, i, j)
                    break
        if best is None:
            return []
        _, entry, outside = best
        lead = self._search(start, list(self.pts[outside]), avoid, 60000, off_factor, False)
        if not lead:
            return []
        # The island's own edges from its entry up to the node by the goal: a breadth-first tree from entry.
        back, queue = {entry: -1}, [entry]
        while queue:
            i = queue.pop(0)
            for j in self.adj[i]:
                if j in island and j not in back:
                    back[j] = i
                    queue.append(j)
        if home not in back:
            return []
        chain, i = [], home
        while i != -1:
            chain.append(list(self.pts[i]))
            i = back[i]
        return [*lead, *reversed(chain), list(goal)]

    def splits(self, point: list[float], toward: list[float]) -> bool:
        """AI-331: would leaving out the nodes round `point` cut the grid in two? In a cave the pathgrid is
        one chain; avoiding a link Haiku stuck below (a rock lip under node 20 of Sideways Cave) left no
        route at all, so the walker went straight at the exit through the rock, then aimed past the next
        node at the one after. `toward` picks the side the route goes on to."""
        banned = {i for _, i in self.near(point[0], point[1], AVOID_RADIUS)}
        border = {j for i in banned for j in self.adj[i] if j not in banned}
        if len(border) < 2:
            return False
        ahead = min(border, key=lambda j: math.dist(self.pts[j][:2], toward[:2]))
        seen, queue, left = {ahead}, [ahead], border - {ahead}
        while queue and left:
            for j in self.adj[queue.pop()]:
                if j not in seen and j not in banned:
                    seen.add(j)
                    left.discard(j)
                    queue.append(j)
        return bool(left)

    def other_side(self, here: list[float], point: list[float], avoid=None) -> list[list[float]]:
        """The way to the node at `point` by another of its links. The open door upstairs in Arvena Thelas'
        house stands across the link from the west: shara_after_014 pushed at it until the ladder ran out,
        and the link from the south passes it. Empty without one that comes from another side."""
        near = self.near(point[0], point[1], AVOID_RADIUS)
        if not near:
            return []
        node = near[0][1]
        at = self.pts[node]

        def aside(j: int) -> float:
            a, b = (math.atan2(p[1] - at[1], p[0] - at[0]) for p in (here, self.pts[j]))
            return abs(math.remainder(a - b, math.tau))

        links = [j for j in self.adj[node] if aside(j) >= OTHER_SIDE]
        for j in sorted(links, key=lambda j: math.dist(self.pts[j], here[:3])):
            if way := self.anchored_route(here, list(self.pts[j]), avoid=[*(avoid or []), list(point)]):
                return way
        return []

    TAIL_MAX = 900.0  # how far past the pathgrid's end a goal may lie for a tail route

    def tail_route(
        self, start: list[float], goal: list[float], *, avoid=None, off_factor: float = OFF_GRID_FACTOR
    ) -> list[list[float]]:
        """AI-330: walk the grid to the node nearest a goal that lies past the grid's end, then go
        straight. Sideways Cave's exit is 536 units from its last node; the planner could not anchor
        it and took a 1,665-unit straight line through the rock, so Haiku stuck at one boulder slope
        eleven times. Empty when no node is near enough or the grid gives no path there."""
        near = min(
            range(len(self.pts)), key=lambda i: math.dist(self.pts[i][:2], goal[:2]), default=None
        )
        if near is None or math.dist(self.pts[near][:2], goal[:2]) > self.TAIL_MAX:
            return []
        end = list(self.pts[near])
        lead = self._search(start, end, avoid, 60000, off_factor, self.z_tol is not None)
        if not lead or len(lead) < 2:
            return []
        return [*lead, list(goal)]

    def _search(self, start, goal, avoid, max_expand, off_factor, anchored, starts=None) -> list[list[float]]:
        gx, gy = goal[0], goal[1]
        banned: set[int] = set()
        for a in avoid or ():
            banned.update(i for _, i in self.near(a[0], a[1], AVOID_RADIUS))
        zt = self.z_tol
        start_tol = START_Z_TOL if anchored and zt is None else zt
        anchor_radius = LAND_ANCHOR if zt is None else INDOOR_ANCHOR
        gz = float(goal[2]) if len(goal) > 2 else 0.0
        sz = float(start[2]) if len(start) > 2 else 0.0

        above = GOAL_Z_ABOVE
        if zt is not None and not any(
            -above <= gz - self.pts[i][2] <= GOAL_Z_BELOW for _, i in self.near(gx, gy, INDOOR_ANCHOR)
        ):
            above = GOAL_Z_BELOW  # Undertow Cavern puts those who come in 77 under its nearest node
        below = GOAL_Z_BELOW
        if zt is not None and not any(
            -above <= gz - self.pts[i][2] <= below for _, i in self.near(gx, gy, INDOOR_STRAIGHT)
        ):
            below = GOAL_HANGS

        def goal_level(z: float) -> bool:  # a floor at z can step off the graph to the goal
            return (zt is None and not anchored) or -above <= gz - z <= below

        def h(i: int) -> float:
            p = self.pts[i]
            return math.hypot(p[0] - gx, p[1] - gy)

        def climb(z: float, d: float) -> float:
            """The rise or fall of the last leg off the graph, when it is steeper than can be walked. Outdoors
            a node may lie straight above the goal: Fort Wariel's roof is 37 from its door, the ground 167."""
            rise = abs(z - gz)
            steep = zt is None and not anchored and len(goal) > 2 and rise > max(START_Z_TOL, d)
            return rise if steep else 0.0

        straight = math.hypot(start[0] - gx, start[1] - gy)
        best_cost = (
            off_factor * (straight + climb(sz, straight)) if not anchored and goal_level(sz) else math.inf
        )
        best_node = -1
        dist: dict[int, float] = {}
        prev: dict[int, int] = {}
        heap: list[tuple[float, float, int]] = []
        near_start = self.near(start[0], start[1], anchor_radius if anchored else START_RADIUS)
        stacked = zt is None and not anchored and starts is None and len(start) > 2
        if stacked:
            near_start.sort(key=lambda n: math.hypot(n[0], START_RISE_WEIGHT * (self.pts[n[1]][2] - sz)))
        links = starts if starts is not None else [
            n
            for n in near_start
            if n[1] not in banned and (start_tol is None or abs(self.pts[n[1]][2] - sz) <= start_tol)
        ][:START_LINKS]
        if anchored:
            if not links or not any(
                i not in banned and goal_level(self.pts[i][2]) for _, i in self.near(gx, gy, anchor_radius)
            ):
                return []
        # In a walled exterior even a very expensive straight leg can undercut the
        # only path around the wall. Keep the usual partial route as a fallback
        # for islands, disconnected grids, and searches that exhaust their budget.
        # Indoors that leg goes through rock (AI-381: 2,465 units in Undertow Cavern, though the grid had
        # a way of 6,252). It is for grids without a way.
        prefer_connected = (
            not anchored and off_factor > OFF_GRID_FACTOR
            and straight > (START_RADIUS if zt is None else INDOOR_STRAIGHT)
            and links and links[0][0] <= LAND_ANCHOR
            and any(
                goal_level(self.pts[i][2]) and not climb(self.pts[i][2], d)
                for d, i in self.near(gx, gy, LAND_ANCHOR)
            )
        )
        connected_cost, connected_node = math.inf, -1
        # On a switchback a step overhead can be closer in XY than the landing.
        # Prefer the connected climb from a nearby level anchor. Keep the steeper
        # links available for a sparse or disconnected grid.
        level_anchor = start_tol is not None and any(
            d <= START_FREE and abs(self.pts[i][2] - sz) <= 48 for d, i in links
        )
        # Only when a node at our own height is in reach: with none, the old pricing stands.
        stacked = stacked and any(abs(self.pts[i][2] - sz) <= START_Z_TOL for _, i in links)
        for k, (d, i) in enumerate(links):
            # Only the nearest node is a free step; a longer leg off the graph may cross a wall the graph
            # goes round, so it costs like the leg to the goal.
            if k and d > START_FREE:
                d *= off_factor
            if k and links[0][0] <= INDOOR_ANCHOR:  # what bars the link bars the straight way beside it
                d += self.risk.get((links[0][1], i), 0.0)
            if level_anchor and (rise := abs(self.pts[i][2] - sz)) > 48:
                d += rise * off_factor
            elif stacked and (rise := abs(self.pts[i][2] - sz)) > START_Z_TOL:
                d += rise * off_factor
            if d < dist.get(i, math.inf):
                dist[i] = d
                prev[i] = -1
                heapq.heappush(heap, (d + h(i), d, i))
        expanded = 0
        while heap and expanded < max_expand:
            f, g, i = heapq.heappop(heap)
            if g > dist.get(i, math.inf):
                continue
            if f >= best_cost:
                if not prefer_connected or f >= connected_cost:
                    break
                max_expand = min(max_expand, expanded + EXTRA_EXPANSIONS)
            expanded += 1
            pi = self.pts[i]
            leave = g + off_factor * (h(i) + climb(pi[2], h(i)))
            if leave < best_cost and goal_level(pi[2]) and (not anchored or h(i) <= anchor_radius):
                best_cost, best_node = leave, i
            if prefer_connected and h(i) <= LAND_ANCHOR and leave < connected_cost and goal_level(pi[2]):
                connected_cost, connected_node = leave, i
            hop = self.drops.get(i) if zt is None else None  # in a plane of Oblivion (see crossings)
            for j in self.adj[i] if hop is None else (*self.adj[i], hop):
                if j in banned:
                    continue
                pj = self.pts[j]
                ng = g + math.dist(pi, pj) + (DROP_PRICE if j == hop else self.risk.get((i, j), 0.0))
                if ng < dist.get(j, math.inf):
                    dist[j] = ng
                    prev[j] = i
                    heapq.heappush(heap, (ng + h(j), ng, j))
        path: list[list[float]] = []
        i = connected_node if connected_node >= 0 else best_node
        if anchored and i < 0:
            return []
        while i >= 0:
            path.append(list(self.pts[i]))
            i = prev[i]
        path.reverse()
        path.append([float(gx), float(gy), gz])
        return path


def _parse_pgrd(
    rec: bytes,
) -> tuple[list[tuple[float, float, float]], list[list[int]], list[tuple[int, tuple[float, float, float]]]]:
    """Points, PGRR connections (local indexes) and PGRI links (local index, foreign point) of one PGRD."""
    subs: dict[bytes, bytes] = {}
    for k, v in _subrecords(rec):
        subs.setdefault(k, v)
    if b"DATA" not in subs or b"PGRP" not in subs:
        return [], [], []
    n = struct.unpack_from("<H", subs[b"DATA"])[0]
    raw = subs[b"PGRP"]
    n = min(n, len(raw) // 16)
    pts: list[tuple[float, float, float]] = []
    adj: list[list[int]] = []
    counts = []
    for k in range(n):
        x, y, z, c = struct.unpack_from("<fffB", raw, k * 16)
        pts.append((x, y, z))
        adj.append([])
        counts.append(c)
    rr = subs.get(b"PGRR", b"")
    conns = struct.unpack_from(f"<{len(rr) // 2}h", rr) if rr else ()
    at = 0
    for k, c in enumerate(counts):
        for j in conns[at : at + c]:
            if 0 <= j < n and j != k and j not in adj[k]:
                adj[k].append(j)
        at += c
    links = []
    ri = subs.get(b"PGRI", b"")
    for k in range(len(ri) // 16):
        li, fx, fy, fz = struct.unpack_from("<H2xfff", ri, k * 16)
        if li < n:
            links.append((li, (fx, fy, fz)))
    return pts, adj, links


def _two_way(adj: list[list[int]]) -> None:
    """PGRR is per point and may be one-way; walking is two-way."""
    for i, js in enumerate(adj):
        for j in js:
            if i not in adj[j]:
                adj[j].append(i)


def build(esm_path: Path, world: int = TAMRIEL) -> NavGrid:
    """Collect cells by worldspace before resolving any cross-cell links."""
    data = Path(esm_path).read_bytes()
    buf = memoryview(data)
    worlds = {world: NavGrid(primary=world)}
    links: dict[int, list[tuple[int, tuple[float, float, float]]]] = {}
    interiors: dict[int, NavGrid] = {}

    def add_pgrd(space: int, rec: bytes) -> None:
        p, a, lk = _parse_pgrd(rec)
        if space not in worlds:
            worlds[space] = NavGrid(primary=space)
        grid = worlds[space]
        base = len(grid.pts)
        grid.pts.extend(p)
        grid.adj.extend([base + j for j in js] for js in a)
        links.setdefault(space, []).extend((base + i, fp) for i, fp in lk)

    def add_interior(cell: int, rec: bytes) -> None:
        p, a, _ = _parse_pgrd(rec)
        if p and cell not in interiors:  # one PGRD per cell; the first wins
            _two_way(a)
            interiors[cell] = NavGrid(pts=p, adj=a, z_tol=START_Z_TOL)

    def walk(off: int, end: int, space: int | None, cell: int | None) -> None:
        # `cell`: inside the children of this interior cell (top group CELL -> blocks -> cell children).
        while off + 20 <= end:
            if bytes(buf[off : off + 4]) == b"GRUP":
                _, gsize, label, gtype = _GRP.unpack_from(buf, off)
                gend = off + gsize
                lab = struct.unpack("<I", label)[0]
                if gtype == 0 and label == b"WRLD":
                    walk(off + 20, gend, None, None)
                elif gtype == 0 and label == b"CELL":
                    walk(off + 20, gend, None, 0)
                elif gtype == 1:
                    walk(off + 20, gend, lab, None)
                elif space is not None and gtype in (4, 5, 6, 8, 9, 10):
                    walk(off + 20, gend, space, None)
                elif cell is not None and gtype in (2, 3):
                    walk(off + 20, gend, None, 0)
                elif cell is not None and gtype == 6:
                    walk(off + 20, gend, None, lab)
                elif cell and gtype in (8, 9, 10):
                    walk(off + 20, gend, None, cell)
                off = gend
                continue
            rtype, size, flags, _fid = _REC.unpack_from(buf, off)
            body = off + 20
            off = body + size
            if rtype == b"PGRD":
                if space is not None:
                    add_pgrd(space, _record_data(buf, body, size, flags))
                elif cell:
                    add_interior(cell, _record_data(buf, body, size, flags))

    _, hsize, _, _ = _REC.unpack_from(buf, 0)
    walk(20 + hsize, len(data), None, None)
    for space, grid in worlds.items():
        grid._index()
        _join_cells(grid, links.get(space, []))
    root = worlds.pop(world)
    root.interiors = interiors
    root.exteriors = worlds
    return root


def _join_cells(grid: NavGrid, links: list[tuple[int, tuple[float, float, float]]]) -> None:
    pts, adj = grid.pts, grid.adj
    for i, fp in links:
        cand = grid.near(fp[0], fp[1], LINK_SNAP)
        cand = [(d, j) for d, j in cand if abs(pts[j][2] - fp[2]) <= LINK_SNAP * 2]
        if cand:
            j = cand[0][1]
            if j != i:
                if j not in adj[i]:
                    adj[i].append(j)
                if i not in adj[j]:
                    adj[j].append(i)
    _two_way(adj)


def _pts_doc(pts: list[tuple[float, float, float]]) -> list[list[float]]:
    return [[round(c, 1) for c in q] for q in pts]


# Ways the game's own grid leaves out, by cell: points a recorded run walked, joined to the nearest node at
# each end. Without one, a route bridges the gap by its shortest straight line, through whatever is there.
KNOWN_LINKS: dict[int, list[list[tuple[float, float, float]]]] = {
    # Imperial Subterrane: the stairs off the upper platform (NG_nav_full_02). nat_01_c spent 30 model turns
    # at a wall beside them: the platform is an island, and the shortest bridge leads west through that wall.
    0x22288: [[(1725, 4478, -672), (1733, 4550, -670), (1745, 4638, -679), (1762, 4752, -812),
               (1697, 4735, -848), (1635, 4670, -864)]],
}
# The same outdoors, in Tamriel.
KNOWN_WAYS: list[list[tuple[float, float, float]]] = [
    # Fort Grief: its gate is the only way into the courtyard, and no path leads through it (AI-510).
    # onward_try_052 lost 34 decisions at the walls on both sides of the open gate.
    [(100579, -22809, 240), (100622, -22713, 242), (100663, -22618, 256), (100702, -22526, 258),
     (100746, -22427, 273), (100782, -22344, 301), (100821, -22255, 333), (100855, -22178, 374),
     (100944, -22205, 384), (101008, -22276, 369), (101068, -22340, 366), (101136, -22412, 375),
     (101194, -22471, 360)],
]


def _add_way(grid: NavGrid, way: list[tuple[float, float, float]]) -> None:
    """Add a way between two nodes to `grid` in place. Not where the nodes at its ends are missing."""
    ends = []
    for end in (way[0], way[-1]):
        gap, i = min(((math.dist(grid.pts[i], end), i) for _, i in grid.near(end[0], end[1], LINK_SNAP)),
                     default=(math.inf, -1))
        if gap <= LINK_SNAP:
            ends.append(i)
    if len(ends) < 2:
        return  # another version of the place
    new = list(range(len(grid.pts), len(grid.pts) + len(way) - 2))
    grid.pts += [tuple(float(v) for v in p) for p in way[1:-1]]
    grid.adj += [[] for _ in new]
    chain = [ends[0], *new, ends[1]]
    for a, b in zip(chain, chain[1:], strict=False):
        grid.adj[a].append(b)
        grid.adj[b].append(a)
    grid._index()


def _add_known_links(grid: NavGrid) -> NavGrid:
    for cell, ways in KNOWN_LINKS.items():
        old = grid.interiors.get(cell)
        if old is None:
            continue
        new = NavGrid(pts=[tuple(p) for p in old.pts], adj=[list(a) for a in old.adj], z_tol=old.z_tol)
        for way in ways:
            _add_way(new, way)
        grid.interiors[cell] = new
    for way in KNOWN_WAYS:
        _add_way(grid, way)
    return grid


def _join_gaps(grid: NavGrid) -> NavGrid:
    """Join the parts of an interior where one of its ways ends and points straight at another.

    The pit in Fangs of the Serpent leads out through a hall whose graph stops at an open doorway and goes on
    219 units behind it. shara_after_044 fell into the pit, and no plan led out of it: seven walks ended at a
    wall. In the Rending Halls behind the Chorrol gate the one way up has 444 units without a point behind a
    door (AI-586). A link like this is a guess. `block` takes it away when she is stopped on it."""
    for g in grid.interiors.values():
        for i in [i for i, near in enumerate(g.adj) if len(near) == 1]:
            here = _reached(g, i)
            for d, j in g.near(g.pts[i][0], g.pts[i][1], GAP_FACING):
                if j in here or abs(g.pts[i][2] - g.pts[j][2]) > GAP_RISE or d > GAP and (
                        len(g.adj[j]) != 1 or _straight(g, j, i) < GAP_LINE):
                    continue
                if _straight(g, i, j) >= GAP_LINE and _straight(g, j, i) >= GAP_ON:
                    g.adj[i].append(j)
                    g.adj[j].append(i)
                    g.gaps |= {(i, j), (j, i)}
                    g.risk[i, j] = g.risk[j, i] = GAP_PRICE
                break  # the nearest of another part, or none
    return grid


LIFT_XY, LIFT_DZ, LIFT_PRICE = 520.0, 60.0, 1000.0  # from its middle to the path round it
SMASHED = 400.0  # for each link over a plate that goes up into the spikes: a ride costs 65 health


def _add_drops(grid: NavGrid) -> NavGrid:
    """Where a way of an interior ends at a ledge over another part, and points at a way below.

    The commander's rooms under Pale Pass let the player out on a balcony, 221 units over the hall that leads
    outside. No door leads on from there, and shara_after_046 walked at its walls. The path data ends at the
    lip and goes on below, straight ahead. There are 32 such ledges in the game. A drop like this is a guess,
    so any chain of doors comes first (see skills._descent), and `block` takes it away."""
    for g in grid.interiors.values():
        for i in [i for i, near in enumerate(g.adj) if len(near) == 1]:
            here = _reached(g, i)
            for d, j in g.near(g.pts[i][0], g.pts[i][1], DROP_OUT[1]):
                if (d >= DROP_OUT[0] and j not in here and GAP_RISE < g.pts[i][2] - g.pts[j][2] <= DROP_DOWN
                        and _straight(g, i, j) >= DROP_LINE):
                    g.drops[i] = j
                    break
    return grid


def _add_secret_ways(grid: NavGrid, cells: dict[int, Any]) -> NavGrid:
    """The way through each wall that a switch opens (see levers._secret). The path data has none there. It is
    a sure one, and the gate says when it is shut."""
    for cell, gates in cells.items():
        g = grid.interiors.get(cell)
        for gate in gates if g is not None else ():
            ends = [i for p in gate.points if gate.hidden for _, i in g.near(p[0], p[1], 5.0)
                    if abs(g.pts[i][2] - p[2]) <= 5.0]
            if len(ends) != 2:
                continue
            for i, j in (ends, ends[::-1]):
                if j not in g.adj[i]:
                    g.adj[i].append(j)
                g.gaps.discard((i, j))
                g.risk.pop((i, j), None)
    return grid


def _add_holes(grid: NavGrid, holes: dict[int, Any]) -> NavGrid:
    """Where a hole in the floor leads to another part of the place, below (see holes.py). The place under the
    hole becomes a point of the lower part, or the way would run past it."""
    for cell, rows in holes.items():
        if (g := grid.interiors.get(cell)) is None:
            continue
        for hole in rows:
            above, below = (sorted((d, i) for d, i in g.near(end[0], end[1], HOLE_XY)
                                   if abs(g.pts[i][2] - end[2]) <= HOLE_DZ) for end in hole)
            if not above or not below or above[0][1] in g.drops or below[0][1] in _reached(g, above[0][1]):
                continue
            under, low = len(g.pts), below[0][1]
            g.pts.append(tuple(float(v) for v in hole.bottom))
            g.adj.append([low])
            g.adj[low].append(under)
            g.drops[above[0][1]] = under
        g._index()
    return grid


def _add_lifts(grid: NavGrid, lifts: dict[int, Any]) -> NavGrid:
    """Join the ring round a lift to the one above it, by way of its plate (AI-586). Stepping onto that has a
    price, or the way round the shaft would lead across it.

    Two of the 22 have paths on one level only. There the plate itself is the place on the other one: a door
    is a few steps away. rt_shara_43 went round below such a door for seven minutes (AI-668)."""
    for cell, rows in lifts.items():
        if (g := grid.interiors.get(cell)) is None:
            continue
        for lift in rows:
            ends = []
            for end in (lift.low, lift.high):
                ring = [i for _, i in g.near(end[0], end[1], LIFT_XY) if abs(g.pts[i][2] - end[2]) <= LIFT_DZ]
                ends.append((end, ring))
            if not any(ring for _, ring in ends):
                continue
            for end, ring in ends:
                new = len(g.pts)
                g.pts.append(tuple(end))
                g.adj.append(list(ring))
                for i in ring:
                    g.adj[i].append(new)
                    g.risk[i, new] = g.risk[new, i] = LIFT_PRICE
            g.adj[-1].append(len(g.pts) - 2)
            g.adj[-2].append(len(g.pts) - 1)
        g._index()
    return grid


def _reached(grid: NavGrid, start: int) -> set[int]:
    seen, todo = {start}, [start]
    while todo:
        for j in grid.adj[todo.pop()]:
            if j not in seen:
                seen.add(j)
                todo.append(j)
    return seen


def _straight(grid: NavGrid, end: int, on: int) -> float:
    """Cosine of the least turn from a link that comes to `end` to the way from there to `on`."""
    def way(a: int, b: int) -> tuple[float, float]:
        x, y = (grid.pts[b][k] - grid.pts[a][k] for k in (0, 1))
        size = math.hypot(x, y) or 1.0
        return x / size, y / size

    x, y = way(end, on)
    return max((u * x + v * y for u, v in (way(j, end) for j in grid.adj[end])), default=-1.0)


def load(esm_path: Path, cache_dir: Path) -> NavGrid:
    from vibqa.play import levers

    grid = _add_drops(_join_gaps(_add_known_links(_load(esm_path, cache_dir))))
    known = levers.load(Path(esm_path))
    grid = _add_lifts(_add_secret_ways(_add_holes(grid, known.holes), known.cells), known.lifts)
    for cell, gates in known.cells.items():
        if (g := grid.interiors.get(cell)) is not None:
            g.gates, g.told = gates, grid.told
    for cell, plates in known.smashers.items():
        for plate in plates if (g := grid.interiors.get(cell)) is not None else ():
            g.mark_zone(plate.zone, SMASHED)
    return grid


def _load(esm_path: Path, cache_dir: Path) -> NavGrid:
    p = Path(esm_path)
    st = p.stat()
    cache = Path(cache_dir) / f"navgrid_{p.name}_{st.st_size}_{int(st.st_mtime)}_v{NAV_VERSION}.json"
    if cache.is_file():
        doc = json.loads(cache.read_text(encoding="utf-8"))
        interiors = {
            int(k, 16): NavGrid(pts=[tuple(x) for x in v["pts"]], adj=v["adj"], z_tol=START_Z_TOL)
            for k, v in (doc.get("interiors") or {}).items()
        }
        exteriors = {
            int(k, 16): NavGrid(pts=[tuple(x) for x in v["pts"]], adj=v["adj"], primary=int(k, 16))
            for k, v in doc["exteriors"].items()
        }
        return NavGrid(
            pts=[tuple(x) for x in doc["pts"]], adj=doc["adj"], interiors=interiors, exteriors=exteriors
        )
    grid = build(p)
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(f".{uuid.uuid4().hex}.tmp")
    doc = {
        "pts": _pts_doc(grid.pts),
        "adj": grid.adj,
        "interiors": {f"{c:08X}": {"pts": _pts_doc(g.pts), "adj": g.adj} for c, g in grid.interiors.items()},
        "exteriors": {f"{c:08X}": {"pts": _pts_doc(g.pts), "adj": g.adj} for c, g in grid.exteriors.items()},
    }
    try:
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        try:
            tmp.replace(cache)
        except PermissionError:
            if not cache.is_file():
                raise  # A concurrent reader can hold the published file open on Windows.
    finally:
        tmp.unlink(missing_ok=True)
    return grid
