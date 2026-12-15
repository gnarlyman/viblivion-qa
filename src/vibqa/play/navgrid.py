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
"""

from __future__ import annotations

import heapq
import json
import math
import struct
from dataclasses import dataclass, field
from pathlib import Path

from vibqa.play.esm_names import _GRP, _REC, _record_data, _subrecords

NAV_VERSION = 1
TAMRIEL = 0x0000003C
CELL = 4096.0
OFF_GRID_FACTOR = 2.0  # a straight leg off the graph (water, open ground) costs this much per unit
START_LINKS = 6  # nearest nodes the start joins
START_RADIUS = 900.0
START_FREE = 200.0  # start legs up to this long cost their length; longer ones (not the nearest) cost double
AVOID_RADIUS = 60.0  # nodes this close to a point the walker could not reach are skipped on a replan
LINK_SNAP = 48.0  # a PGRI foreign point matches the nearest node within this distance


@dataclass(slots=True)
class NavGrid:
    pts: list[tuple[float, float, float]] = field(default_factory=list)
    adj: list[list[int]] = field(default_factory=list)
    _buckets: dict[tuple[int, int], list[int]] = field(default_factory=dict)

    def __post_init__(self) -> None:
        self._index()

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
        goes round), low for open water."""
        gx, gy = goal[0], goal[1]
        banned: set[int] = set()
        for a in avoid or ():
            banned.update(i for _, i in self.near(a[0], a[1], AVOID_RADIUS))

        def h(i: int) -> float:
            p = self.pts[i]
            return math.hypot(p[0] - gx, p[1] - gy)

        straight = math.hypot(start[0] - gx, start[1] - gy)
        best_cost, best_node = off_factor * straight, -1
        dist: dict[int, float] = {}
        prev: dict[int, int] = {}
        heap: list[tuple[float, float, int]] = []
        links = [n for n in self.near(start[0], start[1], START_RADIUS) if n[1] not in banned][:START_LINKS]
        for k, (d, i) in enumerate(links):
            # Only the nearest node is a free step; a longer leg off the graph may cross a wall the graph
            # goes round, so it costs like the leg to the goal.
            if k and d > START_FREE:
                d *= off_factor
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
            leave = g + off_factor * h(i)
            if leave < best_cost:
                best_cost, best_node = leave, i
            pi = self.pts[i]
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


def build(esm_path: Path, world: int = TAMRIEL) -> NavGrid:
    data = Path(esm_path).read_bytes()
    buf = memoryview(data)
    pts: list[tuple[float, float, float]] = []
    adj: list[list[int]] = []
    links: list[tuple[int, tuple[float, float, float]]] = []

    def add_pgrd(rec: bytes) -> None:
        subs: dict[bytes, bytes] = {}
        for k, v in _subrecords(rec):
            subs.setdefault(k, v)
        if b"DATA" not in subs or b"PGRP" not in subs:
            return
        n = struct.unpack_from("<H", subs[b"DATA"])[0]
        raw = subs[b"PGRP"]
        n = min(n, len(raw) // 16)
        base = len(pts)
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
                if 0 <= j < n and j != k:
                    adj[base + k].append(base + j)
            at += c
        ri = subs.get(b"PGRI", b"")
        for k in range(len(ri) // 16):
            li, fx, fy, fz = struct.unpack_from("<H2xfff", ri, k * 16)
            if li < n:
                links.append((base + li, (fx, fy, fz)))

    def walk(off: int, end: int, in_world: bool) -> None:
        while off + 20 <= end:
            if bytes(buf[off : off + 4]) == b"GRUP":
                _, gsize, label, gtype = _GRP.unpack_from(buf, off)
                gend = off + gsize
                lab = struct.unpack("<I", label)[0]
                if gtype == 0 and label == b"WRLD":
                    walk(off + 20, gend, False)
                elif gtype == 1 and lab == world:
                    walk(off + 20, gend, True)
                elif in_world and gtype in (4, 5, 6, 8, 9, 10):
                    walk(off + 20, gend, True)
                off = gend
                continue
            rtype, size, flags, _fid = _REC.unpack_from(buf, off)
            body = off + 20
            off = body + size
            if in_world and rtype == b"PGRD":
                add_pgrd(_record_data(buf, body, size, flags))

    _, hsize, _, _ = _REC.unpack_from(buf, 0)
    walk(20 + hsize, len(data), False)
    grid = NavGrid(pts=pts, adj=adj)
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
    # PGRR is per point and may be one-way; walking is two-way.
    for i, js in enumerate(adj):
        for j in js:
            if i not in adj[j]:
                adj[j].append(i)
    return grid


def load(esm_path: Path, cache_dir: Path) -> NavGrid:
    p = Path(esm_path)
    st = p.stat()
    cache = Path(cache_dir) / f"navgrid_{p.name}_{st.st_size}_{int(st.st_mtime)}_v{NAV_VERSION}.json"
    if cache.is_file():
        doc = json.loads(cache.read_text(encoding="utf-8"))
        return NavGrid(pts=[tuple(x) for x in doc["pts"]], adj=doc["adj"])
    grid = build(p)
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(
        json.dumps({"pts": [[round(c, 1) for c in q] for q in grid.pts], "adj": grid.adj}), encoding="utf-8"
    )
    tmp.replace(cache)
    return grid
