"""Route planning on the game's own pathgrids (`PGRD`), for the senses v3 `go_to {marker}` skill.

Oblivion's exterior cells carry the node graphs its NPCs path on. Each `PGRD` record holds points in
world coordinates (`PGRP`: x, y, z float, connection count, 3 pad bytes), the connections of every point
in order (`PGRR`: int16 point indexes) and the links into the neighbouring cells (`PGRI`: a local point
index, 2 pad bytes and the x, y, z of the point it joins over the cell border).

The graph of one worldspace (Tamriel) is built once from `Oblivion.esm` and cached as JSON. `route` runs
A* from the player's position to a goal that may be off the graph (a creature in the lake): leaving the
graph for the goal costs OFF_GRID_FACTOR times the straight distance, so the route follows paths as far
as they help and then heads straight for it. The skill walks the route's waypoints with the same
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
from dataclasses import dataclass, field
from pathlib import Path

from vibqa.play.esm_names import _GRP, _REC, _record_data, _subrecords

NAV_VERSION = 2  # v2: interior cell pathgrids
TAMRIEL = 0x0000003C
CELL = 4096.0
OFF_GRID_FACTOR = 2.0  # a straight leg off the graph (water, open ground) costs this much per unit
START_LINKS = 6  # nearest nodes the start joins
START_RADIUS = 900.0
START_FREE = 200.0  # start legs up to this long cost their length; longer ones (not the nearest) cost double
AVOID_RADIUS = 60.0  # nodes this close to a point the walker could not reach are skipped on a replan
LINK_SNAP = 48.0  # a PGRI foreign point matches the nearest node within this distance
# Interior floors (WawnetInnTavern: cellar ~800, main floor ~914, entry ~978, upstairs ~1100). A start leg
# joins nodes within START_Z_TOL of the player's feet; the goal leg leaves from nodes at most GOAL_Z_BELOW
# under the goal (a door's or a person's reference point is at or above the floor) or GOAL_Z_ABOVE over it.
START_Z_TOL = 100.0
GOAL_Z_BELOW = 110.0
GOAL_Z_ABOVE = 60.0


@dataclass(slots=True)
class NavGrid:
    pts: list[tuple[float, float, float]] = field(default_factory=list)
    adj: list[list[int]] = field(default_factory=list)
    # Off-graph legs only join nodes about level with their end (interiors); None: any height (exterior).
    z_tol: float | None = None
    interiors: dict[int, NavGrid] = field(default_factory=dict)
    _buckets: dict[tuple[int, int], list[int]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._index()

    def for_cell(self, cell_id: int | None) -> NavGrid | None:
        """The pathgrid of interior cell `cell_id`, or None (no pathgrid, or not an interior cell)."""
        return None if cell_id is None else self.interiors.get(int(cell_id))

    def _index(self) -> None:
        self._buckets = {}
        for i, p in enumerate(self.pts):
            self._buckets.setdefault((math.floor(p[0] / 1024.0), math.floor(p[1] / 1024.0)), []).append(i)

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

    def detour(self, start, goal, avoid, gates):
        """Route around observed closed gates without mutating the shared graph."""
        if not gates or self.z_tol is None:
            return []
        return self._indoor_path(start, goal, avoid, gates)

    def _indoor_path(self, start, goal, avoid, gates):
        blocked = {
            i
            for point in gates
            for _, i in self.near(*point[:2], 105)
            if abs(self.pts[i][2] - point[2]) <= 150
        }
        if gates and not blocked:
            return []

        def anchor(pos, tolerance):
            return min(
                (
                    i
                    for _, i in self.near(*pos[:2], 260)
                    if i not in blocked and abs(self.pts[i][2] - pos[2]) <= tolerance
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
        if not gates and component[first] == component[last]:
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
                return 100 <= dz <= 210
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
            candidates = [(j, 0) for j in self.adj[i]]
            candidates.extend((j, 600) for d, j in self.near(*p[:2], 260 if gates else 210) if gap(i, j, d))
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
        gx, gy = goal[0], goal[1]
        banned: set[int] = set()
        for a in avoid or ():
            banned.update(i for _, i in self.near(a[0], a[1], AVOID_RADIUS))
        zt = self.z_tol
        gz = float(goal[2]) if len(goal) > 2 else 0.0
        sz = float(start[2]) if len(start) > 2 else 0.0

        def goal_level(z: float) -> bool:  # a floor at z can step off the graph to the goal
            return zt is None or -GOAL_Z_ABOVE <= gz - z <= GOAL_Z_BELOW

        def h(i: int) -> float:
            p = self.pts[i]
            return math.hypot(p[0] - gx, p[1] - gy)

        straight = math.hypot(start[0] - gx, start[1] - gy)
        best_cost = off_factor * straight if goal_level(sz) else math.inf
        best_node = -1
        dist: dict[int, float] = {}
        prev: dict[int, int] = {}
        heap: list[tuple[float, float, int]] = []
        links = [
            n
            for n in self.near(start[0], start[1], START_RADIUS)
            if n[1] not in banned and (zt is None or abs(self.pts[n[1]][2] - sz) <= zt)
        ][:START_LINKS]
        # On a switchback a step overhead can be closer in XY than the landing.
        # Prefer the connected climb from a nearby level anchor. Keep the steeper
        # links available for a sparse or disconnected grid.
        level_anchor = zt is not None and any(
            d <= START_FREE and abs(self.pts[i][2] - sz) <= 48 for d, i in links
        )
        for k, (d, i) in enumerate(links):
            # Only the nearest node is a free step; a longer leg off the graph may cross a wall the graph
            # goes round, so it costs like the leg to the goal.
            if k and d > START_FREE:
                d *= off_factor
            if level_anchor and (rise := abs(self.pts[i][2] - sz)) > 48:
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
            if f >= best_cost:  # h never overestimates the cheapest way on to the goal
                break
            expanded += 1
            pi = self.pts[i]
            leave = g + off_factor * h(i)
            if leave < best_cost and goal_level(pi[2]):
                best_cost, best_node = leave, i
            for j in self.adj[i]:
                if j in banned:
                    continue
                pj = self.pts[j]
                ng = g + math.dist(pi, pj)
                if ng < dist.get(j, math.inf):
                    dist[j] = ng
                    prev[j] = i
                    heapq.heappush(heap, (ng + h(j), ng, j))
        path: list[list[float]] = []
        i = best_node
        while i >= 0:
            path.append(list(self.pts[i]))
            i = prev[i]
        path.reverse()
        path.append([float(goal[0]), float(goal[1]), float(goal[2])])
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
    """The pathgrid of worldspace `world`, with every interior cell's own pathgrid in `interiors`."""
    data = Path(esm_path).read_bytes()
    buf = memoryview(data)
    pts: list[tuple[float, float, float]] = []
    adj: list[list[int]] = []
    links: list[tuple[int, tuple[float, float, float]]] = []
    interiors: dict[int, NavGrid] = {}

    def add_pgrd(rec: bytes) -> None:
        p, a, lk = _parse_pgrd(rec)
        base = len(pts)
        pts.extend(p)
        adj.extend([base + j for j in js] for js in a)
        links.extend((base + i, fp) for i, fp in lk)

    def add_interior(cell: int, rec: bytes) -> None:
        p, a, _ = _parse_pgrd(rec)
        if p and cell not in interiors:  # one PGRD per cell; the first wins
            _two_way(a)
            interiors[cell] = NavGrid(pts=p, adj=a, z_tol=START_Z_TOL)

    def walk(off: int, end: int, in_world: bool, cell: int | None) -> None:
        # `cell`: inside the children of this interior cell (top group CELL -> blocks -> cell children).
        while off + 20 <= end:
            if bytes(buf[off : off + 4]) == b"GRUP":
                _, gsize, label, gtype = _GRP.unpack_from(buf, off)
                gend = off + gsize
                lab = struct.unpack("<I", label)[0]
                if gtype == 0 and label == b"WRLD":
                    walk(off + 20, gend, False, None)
                elif gtype == 0 and label == b"CELL":
                    walk(off + 20, gend, False, 0)
                elif gtype == 1 and lab == world:
                    walk(off + 20, gend, True, None)
                elif in_world and gtype in (4, 5, 6, 8, 9, 10):
                    walk(off + 20, gend, True, None)
                elif cell is not None and gtype in (2, 3):
                    walk(off + 20, gend, False, 0)
                elif cell is not None and gtype == 6:
                    walk(off + 20, gend, False, lab)
                elif cell and gtype in (8, 9, 10):
                    walk(off + 20, gend, False, cell)
                off = gend
                continue
            rtype, size, flags, _fid = _REC.unpack_from(buf, off)
            body = off + 20
            off = body + size
            if rtype == b"PGRD":
                if in_world:
                    add_pgrd(_record_data(buf, body, size, flags))
                elif cell:
                    add_interior(cell, _record_data(buf, body, size, flags))

    _, hsize, _, _ = _REC.unpack_from(buf, 0)
    walk(20 + hsize, len(data), False, None)
    grid = NavGrid(pts=pts, adj=adj, interiors=interiors)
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
    return grid


def _pts_doc(pts: list[tuple[float, float, float]]) -> list[list[float]]:
    return [[round(c, 1) for c in q] for q in pts]


def load(esm_path: Path, cache_dir: Path) -> NavGrid:
    p = Path(esm_path)
    st = p.stat()
    cache = Path(cache_dir) / f"navgrid_{p.name}_{st.st_size}_{int(st.st_mtime)}_v{NAV_VERSION}.json"
    if cache.is_file():
        doc = json.loads(cache.read_text(encoding="utf-8"))
        interiors = {
            int(k, 16): NavGrid(pts=[tuple(x) for x in v["pts"]], adj=v["adj"], z_tol=START_Z_TOL)
            for k, v in (doc.get("interiors") or {}).items()
        }
        return NavGrid(pts=[tuple(x) for x in doc["pts"]], adj=doc["adj"], interiors=interiors)
    grid = build(p)
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(".tmp")
    doc = {
        "pts": _pts_doc(grid.pts),
        "adj": grid.adj,
        "interiors": {f"{c:08X}": {"pts": _pts_doc(g.pts), "adj": g.adj} for c, g in grid.interiors.items()},
    }
    tmp.write_text(json.dumps(doc), encoding="utf-8")
    tmp.replace(cache)
    return grid
