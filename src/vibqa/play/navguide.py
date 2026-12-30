"""Pathgrid position/recovery and geometry-derived cover candidates for clean play.

The game does not expose a collision-mesh raycast to this harness. Cover candidates therefore use a
conservative pathgrid heuristic: a reachable node whose walk-graph distance from a nearby hostile is
much longer than its straight-line distance is likely around geometry. They are hints to try, not a
line-of-sight oracle. Actual damage after each move remains the authority.
"""

from __future__ import annotations

import heapq
import math
from typing import Any

from vibqa.play import bestiary, climb, hurting, lava, skills, smashers
from vibqa.play import protocol as P
from vibqa.play.combat.memory import combat_memory
from vibqa.play.combat.movement import WalkResult
from vibqa.play.nav import near, traps
from vibqa.play.state.memory import world_memory

ON_PATH_DISTANCE = 40.0
ON_PATH_DZ = 50.0
FAR_OFF_PATH = 250.0  # Indoors, beyond this a raw move may be walled off; nearer is beside a person.
COVER_LIMIT = 3
COVER_MAX_NODES = 3000
COVER_HOSTILE_RADIUS = 1800.0
COVER_MIN_ROUTE = 90.0
COVER_MAX_ROUTE = 3000.0
COVER_MIN_CLEARANCE = 110.0
TAKEN = 250.0  # units: an enemy this near to a spot makes it no cover
HEAL_DANGER_MARGIN = 60.0
LINK = 4096.0  # units: longer than a link between two nodes, see `_nearest_segment`
FARTHEST = 100000.0


def _nearest_segment(grid: Any, pos: list[float]) -> dict[str, Any] | None:
    """Nearest point on a pathgrid edge (or node) to the player, in world coordinates.

    Asked before and after every move. It went through every link of Tamriel, 900,000 of them, and she stood
    still for that long in the middle of a fight (AI-960). No link is longer than `LINK`, so the search is
    over when every node that a nearer one could begin at has been looked at."""
    pts = getattr(grid, "pts", None)
    adj = getattr(grid, "adj", None)
    if not pts or not adj or len(pos) < 3:
        return None
    best, rank, seen, radius = None, math.inf, set(), LINK / 4
    while True:
        for _, i in grid.near(pos[0], pos[1], radius):
            if i in seen:
                continue
            seen.add(i)
            for j in adj[i]:
                if j not in seen and j < len(pts):
                    score, *found = _on_link(pts[i], pts[j], pos)
                    if score < rank:
                        rank, best = score, found
        enough = math.hypot(rank, LINK / 2) if best else FARTHEST
        if radius >= enough:
            break
        radius = min(4 * radius, enough)
    if best is None and (near := grid.near(pos[0], pos[1], FARTHEST)):
        best = [near[0][0], list(pts[near[0][1]])]
    if best is None:
        return None
    return {"distance": best[0], "dz": abs(float(pos[2]) - best[1][2]), "point": best[1]}


def _on_link(a: Any, b: Any, pos: list[float]) -> tuple[float, float, list[float]]:
    """(how far in all, how far on the map, where) for the point of this link that is nearest to `pos`."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    length2 = dx * dx + dy * dy
    t = 0.0 if length2 == 0 else max(
        0.0, min(1.0, ((pos[0] - a[0]) * dx + (pos[1] - a[1]) * dy) / length2))
    point = [a[0] + t * dx, a[1] + t * dy, a[2] + t * (b[2] - a[2])]
    dxy = math.hypot(pos[0] - point[0], pos[1] - point[1])
    # Rank in 3D: on an upper floor the edge straight below is nearer in plan view
    # than the floor's own edge (AI-251 v11: dz 436 read as off-grid, 18 rejoins).
    return math.hypot(dxy, float(pos[2]) - point[2]), dxy, point


def _nearest_node(grid: Any, pos: list[float]) -> int | None:
    pts = getattr(grid, "pts", None)
    if not pts:
        return None
    z_tol = getattr(grid, "z_tol", None)
    near = grid.near(pos[0], pos[1], 900.0) if hasattr(grid, "near") else []
    choices = [i for _, i in near]
    if not choices:
        choices = list(range(len(pts)))
    if z_tol is not None:
        same = [i for i in choices if abs(pts[i][2] - pos[2]) <= z_tol]
        if same:
            choices = same
    return min(choices, key=lambda i: math.dist(pts[i], pos[:3]))


def _on_path(point: dict[str, Any] | None) -> bool:
    return bool(
        point is not None
        and point["distance"] <= ON_PATH_DISTANCE
        and point["dz"] <= ON_PATH_DZ
    )


def path_status(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """Whether the player is on the pathgrid, and how to find the nearest node if not."""
    pos = obs.get("pos")
    if not isinstance(pos, list) or len(pos) < 3:
        return None
    grid = skills.nav_for(session, obs)
    if grid is None or not getattr(grid, "pts", None):
        return None
    point = _nearest_segment(grid, pos)
    if point is None:
        return None
    info: dict[str, Any] = {
        "on_pathgrid": _on_path(point),
        "distance_to_path": round(point["distance"], 1),
        "dz_to_path": round(point["dz"], 1),
    }
    if info["on_pathgrid"]:
        return info
    idx = _nearest_node(grid, pos)
    if idx is not None:
        node = grid.pts[idx]
        yaw = P.yaw_deg_of(obs) or 0.0
        info.update(
            nearest_node=[round(float(v), 1) for v in node],
            nearest_node_distance=round(math.dist(pos[:3], node), 1),
            nearest_node_bearing_deg=round(P.bearing_deg(pos, yaw, node), 1),
            nearest_node_dz=round(node[2] - pos[2], 1),
        )
    far = point["distance"] > FAR_OFF_PATH or point["dz"] > ON_PATH_DZ
    if P.is_interior(obs) is not False and far:
        info["warning"] = (
            "You are off the pathgrid. Raw move and retreat can be blocked by the terrain here. "
            "Use rejoin_path to follow the pathgrid back to the nearest node before other movement; "
            "travel and go_to also follow pathgrid routes."
        )
    elif P.is_interior(obs) is not False:
        # Standing beside a person or a counter is a little off the grid. Snapping back after
        # every conversation wasted many turns (AI-251 v7).
        info["note"] = (
            "Slightly off the pathgrid, which is normal beside people and furniture. go_to and travel "
            "find their own route. Use rejoin_path only if a raw move or retreat was blocked here."
        )
    else:
        # Outdoors, standing beside a plant or a body is normal. Snapping back after each one wastes turns.
        info["note"] = (
            "Off the pathgrid, which is normal in open country. go_to and travel find their own route. "
            "Use rejoin_path only if a raw move or retreat was blocked here."
        )
    return info


def _dijkstra(grid: Any, start: int) -> dict[int, float]:
    pts = grid.pts
    dist: dict[int, float] = {start: 0.0}
    heap: list[tuple[float, int]] = [(0.0, start)]
    while heap:
        cur, i = heapq.heappop(heap)
        if cur != dist.get(i):
            continue
        for j in grid.adj[i]:
            nd = cur + math.dist(pts[i], pts[j])
            if nd < dist.get(j, math.inf):
                dist[j] = nd
                heapq.heappush(heap, (nd, j))
    return dist


def nearest_where(grid: Any, pos: list[float], fits: Any, most: float) -> list[float] | None:
    """The first node along the paths from `pos`, up to `most` units of walking, that `fits` accepts."""
    start = _nearest_node(grid, pos)
    if start is None:
        return None
    pts, best, heap = grid.pts, {start: 0.0}, [(0.0, start)]
    while heap:
        walked, i = heapq.heappop(heap)
        if walked != best[i]:
            continue
        if fits(pts[i]):
            return [float(v) for v in pts[i]]
        for j in grid.adj[i]:
            far = walked + math.dist(pts[i], pts[j])
            if far <= most and far < best.get(j, math.inf):
                best[j] = far
                heapq.heappush(heap, (far, j))
    return None


def _path_points(grid: Any, start: list[float], goal: list[float]) -> list[list[float]]:
    try:
        path = grid.route(list(start), list(goal), off_factor=near.OFF_GRID_LAND)
    except Exception:
        return []
    if not path:
        return []
    return [list(p) for p in path]


def cover_candidates(
    session: Any, obs: dict[str, Any], *, limit: int = COVER_LIMIT
) -> list[dict[str, Any]]:
    """Reachable pathgrid nodes likely to be around geometry from an aware nearby hostile."""
    pos = obs.get("pos")
    if int(obs.get("mode", 0) or 0) != 1 or not isinstance(pos, list) or len(pos) < 3:
        return []
    grid = skills.nav_for(session, obs)
    pts = getattr(grid, "pts", None) if grid is not None else None
    if (
        grid is None or not pts or not getattr(grid, "adj", None)
        or len(pts) > COVER_MAX_NODES or getattr(grid, "z_tol", None) is None
    ):
        return []
    hostiles = [
        row for row in P.nearby_raw(obs)
        if row.get("type") in ("NPC_", "CREA")
        and row.get("hostile") == 1 and not row.get("dead")
        and isinstance(row.get("pos"), list)
        and row.get("dist", math.inf) <= COVER_HOSTILE_RADIUS
    ]
    if not hostiles:
        return []
    hostiles.sort(key=lambda row: row.get("dist", math.inf))
    start = _nearest_node(grid, pos)
    if start is None or start not in range(len(pts)):
        return []
    from_player = _dijkstra(grid, start)
    threats = []
    for row in hostiles[:2]:
        idx = _nearest_node(grid, row["pos"])
        if idx is None:
            continue
        threats.append((row, row["pos"], _dijkstra(grid, idx)))
    if not threats:
        return []

    heal_safe_distance = skills.HOSTILE_NEAR + HEAL_DANGER_MARGIN
    scored: list[tuple[bool, float, float, int]] = []
    for i, pt in enumerate(pts):
        if i == start or i not in from_player:
            continue
        if abs(pt[2] - pos[2]) > 180:
            continue
        if not COVER_MIN_ROUTE <= from_player[i] <= COVER_MAX_ROUTE:
            continue
        ratios = []
        hidden = False
        for _, enemy_pos, enemy_dist in threats:
            if abs(pt[2] - enemy_pos[2]) > 220:
                continue
            direct = max(1.0, math.hypot(pt[0] - enemy_pos[0], pt[1] - enemy_pos[1]))
            graph = enemy_dist.get(i)
            # A node in a disconnected part of the pathgrid has no evidence for a
            # detour; do not turn a missing graph distance into detour_ratio=inf.
            if graph is None or not math.isfinite(graph):
                continue
            ratio = graph / direct
            ratios.append(ratio)
            if graph > direct * 1.25 + 80:
                hidden = True
        if not hidden or not ratios:
            continue
        safe = all(math.dist(pt[:3], enemy_pos[:3]) >= heal_safe_distance for _, enemy_pos, _ in threats)
        scored.append((safe, from_player[i], -max(ratios), i))
    if not scored:
        return []
    scored.sort(key=lambda row: (not row[0], row[1], row[2]))

    out: list[dict[str, Any]] = []
    for safe, _, neg_ratio, i in scored[: max(limit * 10, 30)]:
        goal = [float(v) for v in pts[i]]
        path = _path_points(grid, pos, goal)
        points = [[float(v) for v in pos[:3]], *path, goal]
        if any(
            math.dist(point[:3], enemy_pos[:3]) < COVER_MIN_CLEARANCE
            for point in points
            for _, enemy_pos, _ in threats
        ):
            continue
        if any(math.dist(goal[:3], enemy_pos[:3]) < TAKEN for _, enemy_pos, _ in threats):
            continue
        route_length = round(
            sum(math.dist(a[:3], b[:3]) for a, b in zip(points, points[1:], strict=False))
        )
        yaw = P.yaw_deg_of(obs) or 0.0
        out.append({
            "i": len(out),
            "bearing_deg": round(P.bearing_deg(pos, yaw, goal), 1),
            "dist": round(math.hypot(goal[0] - pos[0], goal[1] - pos[1])),
            "dz": round(goal[2] - pos[2]),
            "route_length": route_length,
            "node": [round(v, 1) for v in goal],
            "likely_from": [row["ref"] for row, _, _ in threats],
            "detour_ratio": round(-neg_ratio, 2),
            "outside_heal_danger_range": safe,
            "confidence": "likely_from_pathgrid_detour",
        })
        if len(out) >= limit:
            break
    return out


def _is_on_path(session: Any, obs: dict[str, Any]) -> bool:
    info = path_status(session, obs)
    return bool(info and info.get("on_pathgrid"))


REJOIN_MAX_DZ = 100.0  # a nearest node further above or below than this is another floor or ledge

# AI-352 sig_p32: off the grid between a ramp and a walkway 400 above, every node within 750 was on another
# level, so rejoin_path refused 7 times and the run stalled at full health. The hint said "go back the way you
# came", which the model had no way to do. The harness keeps the way it came: one point per TRAIL_STEP walked,
# in this cell, and rejoin_path first walks it back to the last point that was on the grid.
TRAIL_STEP = 40.0
TRAIL_MAX = 300
RETRACE_ARRIVE = 45.0
RETRACE_MAX_FRAMES = 1500
RETRACE_HP_DROP = 10.0
OWN_REACH = 260.0  # units from her trail to what she can get at from there
OWN_FLOOR = 170.0  # and in height
OWN_LEAST = 400.0  # a shorter way back is no stretch without paths, she only stepped off them
# AI-360 sig_c47 seq 9142: the Runed Portal 000C529F lifted us 1268 within Blood Feast. The trail only shows a
# jump, so the kite never knew the door behind us was a way back out. Remember each same-cell door hop: the
# door on this side (the pair's other half) and where it set us down.
DOOR_HOP_JUMP = 500.0
DOOR_HOPS_MAX = 20


def note_door_hop(session: Any, before: dict[str, Any] | None, after: dict[str, Any]) -> None:
    """Record a same-cell door teleport: called with every new observation and the one before it."""
    if not isinstance(before, dict):
        return
    p0, p1, cell = before.get("pos"), after.get("pos"), after.get("cell_id")
    target = before.get("target") or {}
    if (
        not isinstance(p0, list) or not isinstance(p1, list) or len(p0) < 3 or len(p1) < 3 or cell is None
        or str(before.get("cell_id")) != str(cell) or target.get("form_type") != 24
        or math.dist(p0[:3], p1[:3]) <= DOOR_HOP_JUMP
    ):
        return
    used = P.fmt_id(P.parse_hex_id(target.get("ref")))
    world = getattr(session, "world", None)
    back = world.door_link(used) if world is not None and hasattr(world, "door_link") and used else None
    if not back:
        return
    hops: list[dict[str, Any]] = world_memory(session).door_hops
    hops.append({"cell": str(cell), "door": back, "used": used,
                 "landing": [float(v) for v in p1[:3]], "from": [float(v) for v in p0[:3]]})
    if isinstance(after.get("world_frame"), int):
        hops[-1]["world_frame"] = after["world_frame"]
    del hops[:-DOOR_HOPS_MAX]


def door_hop_at(session: Any, cell: str, pos: list[float], radius: float = 200.0) -> dict[str, Any] | None:
    """The newest same-cell door hop in `cell` that set us down within `radius` of `pos`."""
    for hop in reversed(world_memory(session).door_hops):
        if hop["cell"] == str(cell) and math.dist(hop["landing"], pos[:3]) <= radius:
            return hop
    return None


# AI-361 sig_c49/sig_c31: a Dremora Caitiff's summoned Clannfear (180 HP) killed both runs that met one,
# 31.7 and 36.5 s after it appeared. It would have vanished at 45 s. How long each stays: bestiary.lasts.
SUMMONS_MAX = 64


def _form(raw: Any) -> str | None:
    n = P.parse_hex_id(raw)
    return None if n is None else f"{n:08X}"


def note_summons(session: Any, obs: dict[str, Any]) -> None:
    """Remember the world frame each summoned creature was first seen: called with every new observation."""
    wf = obs.get("world_frame")
    if not isinstance(wf, (int, float)):
        return
    seen: dict[str, float] = world_memory(session).summon_seen
    for a in obs.get("nearby") or ():
        if isinstance(a, dict) and bestiary.lasts(a.get("base")) and a.get("dead") in (0, False):
            ref = _form(a.get("ref"))
            if ref and ref not in seen:
                seen[ref] = float(wf)
    if len(seen) > SUMMONS_MAX:
        for ref in list(seen)[: len(seen) - SUMMONS_MAX]:
            del seen[ref]


def summon_left(session: Any, obs: dict[str, Any], actor: dict[str, Any]) -> float | None:
    """Seconds before `actor`, a summon, expires; None for anything that is not a summon. A summon never seen
    before counts as just cast."""
    dur = bestiary.lasts(actor.get("base"))
    if dur is None:
        return None
    first = world_memory(session).summon_seen.get(_form(actor.get("ref")) or "")
    wf = obs.get("world_frame")
    if first is None or not isinstance(wf, (int, float)):
        return dur
    return max(0.0, dur - (float(wf) - first) / P.SHIM_FPS)


class _WalkInterruptions:
    """Membership adapter for levers, which still passes only the outcome word."""

    def __contains__(self, outcome: str) -> bool:
        return WalkResult.read(outcome).cut_short


CUT = _WalkInterruptions()


def note_trail(session: Any, obs: dict[str, Any]) -> None:
    """Remember where the player walked: called with every new observation."""
    pos = obs.get("pos")
    cell = obs.get("cell_id")
    if int(obs.get("mode", 1) or 0) != 1 or not isinstance(pos, list) or len(pos) < 3 or cell is None:
        return
    trail = combat_memory(session).trail
    here = [float(v) for v in pos[:3]]
    # c29 t4475. Jumping against a closed gate left midair points
    # that looked like a cliff on the way back. Only trim a short arc
    # after landing within one trail step of its takeoff on the same floor.
    if trail and trail[-1][1][2] > here[2] + 30:
        for back, (prior_cell, point) in enumerate(reversed(trail[-4:]), 1):
            if prior_cell != str(cell) or math.dist(here[:2], point[:2]) > TRAIL_STEP:
                break
            rise = point[2] - here[2]
            if abs(rise) <= 10:
                del trail[1 - back:]
                break
            if not 30 < rise <= 100:
                break
    if trail and trail[-1][0] == str(cell) and math.dist(trail[-1][1], here) < TRAIL_STEP:
        return
    trail.append((str(cell), here))
    if len(trail) > TRAIL_MAX:
        del trail[: len(trail) - TRAIL_MAX]


def crosses_shaft(obs: dict, start: list[float], end: list[float]) -> bool:
    """A visible target can be across the open center of the upper Blood Feast ring.

    On the walk above the Runed Portal, grid nodes 75–119 have radii
    655–778. In c41 we left the inner lip at radius 600. Test the whole
    segment before taking a step. Allow a move back out from the edge.
    """
    if start[2] < 4100 or P.parse_hex_id(obs.get("cell_id")) != 0x1D0C8:
        return False
    x, y = start[:2]
    dx, dy = end[0] - x, end[1] - y
    toward = -(x * dx + y * dy)
    if toward <= 0:
        return False
    t = min(1.0, toward / (dx * dx + dy * dy))
    return math.hypot(x + t * dx, y + t * dy) < 620


def _on_grid_near(grid: Any, pos: list[float]) -> bool:
    """On the grid, judged by the edges of nodes within 400 only (cheap enough for every trail point)."""
    pts = getattr(grid, "pts", None)
    adj = getattr(grid, "adj", None)
    if not pts or not adj or not hasattr(grid, "near"):
        return False
    for _, i in grid.near(pos[0], pos[1], 400.0):
        a = pts[i]
        for j in (adj[i] if i < len(adj) else ()):
            if not (isinstance(j, int) and 0 <= j < len(pts)):
                continue
            b = pts[j]
            dx, dy = b[0] - a[0], b[1] - a[1]
            length2 = dx * dx + dy * dy
            t = 0.0 if length2 == 0 else max(
                0.0, min(1.0, ((pos[0] - a[0]) * dx + (pos[1] - a[1]) * dy) / length2)
            )
            q = [a[0] + t * dx, a[1] + t * dy, a[2] + t * (b[2] - a[2])]
            near_xy = math.hypot(pos[0] - q[0], pos[1] - q[1]) <= ON_PATH_DISTANCE
            if near_xy and abs(pos[2] - q[2]) <= ON_PATH_DZ:
                return True
    return False


def retrace_points(session: Any, grid: Any, obs: dict[str, Any]) -> list[list[float]]:
    """The trail back, newest first, up to the last point in this cell that was on the grid; [] if none."""
    cell = str(obs.get("cell_id"))
    back: list[list[float]] = []
    for c, p in reversed(combat_memory(session).trail):
        if c != cell:
            break
        if back and p[2] - back[-1][2] > math.dist(p[:2], back[-1][:2]) + 30.0:
            return []  # we dropped down here (sig_p32 fell 430 off the tower ramp): no walking back up
        back.append(p)
        if len(back) > 1 and _on_grid_near(grid, p):
            return back[1:]  # back[0] is where we stand
    return []


def retrace(session: Any, grid: Any) -> dict[str, Any] | None:
    """Walk the trail back to the grid. None when the trail has no on-grid point in this cell."""
    wps = retrace_points(session, grid, session.cur)
    return _walk_points(session, grid, wps) if wps else None


def own_way(session: Any, goal: Any) -> list[list[float]] | None:
    """The way back to `goal` along her own trail, when she stands in a stretch of this place that the path
    grid leaves out, and came by `goal` in it. [] when she is there or nearly so, None when there is none.

    The grid knows nothing of such a stretch: every route of its leads to its nearest point, through the
    rock. The passage behind the Shrine of Dagon is 1,900 units of it (AI-603)."""
    obs = session.cur
    pos, cell = obs.get("pos"), str(obs.get("cell_id"))
    if not pos or not goal or not P.is_interior(obs):
        return None

    def off(p: Any) -> float:
        return math.dist(p[:2], goal[:2]) if abs(p[2] - goal[2]) <= OWN_FLOOR else math.inf

    grid = skills.nav_for(session, obs)
    way, best = [[float(v) for v in pos[:3]]], None
    if _on_grid_near(grid, way[0]):
        return None
    if off(pos) <= OWN_REACH:
        return []
    for c, p in reversed(combat_memory(session).trail):
        if c != cell or _on_grid_near(grid, p) or p[2] - way[-1][2] > math.dist(p[:2], way[-1][:2]) + 30.0:
            break  # another place, the paths, or a ledge she dropped down
        way.append(p)
        if (d := off(p)) <= OWN_REACH:
            if best is None or d < best[0]:
                best = d, len(way)
        elif best:
            break
    if best is None:
        return None
    way, out, i = way[:best[1]], [], 0
    while i < len(way) - 1:  # leave out where she went to and fro
        i = max(k for k in range(i + 1, len(way)) if k == i + 1 or math.dist(way[k], way[i]) <= TRAIL_STEP)
        out.append(way[i])
    return out if sum(math.dist(a, b) for a, b in zip([way[0], *out], out, strict=False)) >= OWN_LEAST else []


def back(session: Any, goal: Any) -> dict[str, Any]:
    """Walk `own_way` to `goal`, if there is one."""
    way = own_way(session, goal)
    if not way:
        return {"outcome": "no_trail", "steps": 0, "frames": 0}
    return _walk_points(session, skills.nav_for(session, session.cur), way)


def _walk_points(session: Any, grid: Any, wps: list[list[float]], *, through: bool = False) -> dict[str, Any]:
    """Walk straight through `wps` in order, stopping as soon as the player is on the grid. With `through` to
    the last of them, whatever it costs."""
    obs = session.cur
    start_cell = obs.get("cell_id")
    start_interior = P.is_interior(obs)
    hp0 = obs.get("hp")
    near0 = skills._hostiles(obs, skills.HOSTILE_NEAR)
    frames = steps = 0
    k = 0
    best = math.inf
    stall = 0
    outcome = "timeout"
    while frames < RETRACE_MAX_FRAMES:
        pos = obs.get("pos")
        if not pos:
            outcome = "invalid_sample"
            break
        # Skip points already passed: the furthest one back within reach.
        while k + 1 < len(wps) and math.hypot(wps[k][0] - pos[0], wps[k][1] - pos[1]) < RETRACE_ARRIVE:
            k += 1
            best, stall = math.inf, 0
        aim = wps[k]
        d = math.hypot(aim[0] - pos[0], aim[1] - pos[1])
        if k == len(wps) - 1 and d < RETRACE_ARRIVE:
            outcome = "arrived"
            break
        if d < best - 5.0:
            best, stall = d, 0
        else:
            stall += 1
            if stall >= 6:
                outcome = "stuck"
                break
        yaw = P.yaw_deg_of(obs) or 0.0
        turn = skills.walk_step(session.seq, P.bearing_deg(pos, yaw, aim), skills.level_pitch(obs))
        obs = session.step(turn, "walk")
        frames += int(obs.get("frames_run", 0)) or skills.STEP_FRAMES
        steps += 1
        if why := skills.interrupted(obs):
            outcome = why
            break
        if skills._entered_other_space(obs, start_cell, start_interior):
            outcome = "cell_changed"
            break
        hp = obs.get("hp")
        if not through and isinstance(hp0, (int, float)) and isinstance(hp, (int, float)) and (
                hp0 - hp >= RETRACE_HP_DROP):
            outcome = "hp_drop"
            break
        if skills._hostiles(obs, skills.HOSTILE_NEAR) - near0:
            outcome = "hostile_near"
            break
        if not through and _on_grid_near(grid, obs.get("pos") or [0.0, 0.0, 0.0]):
            outcome = "arrived"
            break
    return {"outcome": outcome, "steps": steps, "frames": frames, "retraced": k + 1, "of": len(wps)}


def _best_rejoin_node(grid: Any, pos: list[float], skip: frozenset[int] = frozenset()) -> int | None:
    """Pick the most walkable nearby pathgrid node, strongly avoiding upward cliff walls (dz > +24u).
    Nodes in `skip` failed from here before."""
    pts = getattr(grid, "pts", None) or []
    adj = getattr(grid, "adj", None) or []
    if not pts:
        return None
    px, py, pz = float(pos[0]), float(pos[1]), float(pos[2])
    best_i: int | None = None
    best_cost = float("inf")
    cands = (
        grid.near(px, py, 750.0)
        if hasattr(grid, "near")
        else [(math.hypot(float(pt[0]) - px, float(pt[1]) - py), i) for i, pt in enumerate(pts)]
    )
    for d_xy, i in cands:
        if (i < len(adj) and not adj[i]) or i in skip:
            continue
        dz = float(pts[i][2]) - pz
        if abs(dz) > REJOIN_MAX_DZ:
            continue
        # Penalize climbing steep upward cliffs/ledges (+8x cost above +24u) so we pick a flat/ramp node!
        cost = float(d_xy) + 8.0 * max(0.0, dz - 24.0) + 1.5 * max(0.0, -dz - 40.0)
        if cost < best_cost:
            best_cost = cost
            best_i = i
    return best_i if best_i is not None else (None if skip else _nearest_node(grid, pos))


def rejoin_path(session: Any) -> dict[str, Any]:
    """Follow the pathgrid route from off-grid terrain back to its nearest node, or her own way back out of
    ground that hurts."""
    obs = session.cur
    if int(obs.get("mode", 1) or 0) != 1:
        return {"outcome": "menu_opened", "steps": 0, "frames": 0}
    if lava.inside(session, obs):
        return lava.leave(session)
    if off := smashers.aside(session):
        return off
    if out := traps.leave(session):
        return out
    if burn := hurting.burning(session):
        return hurting.back(session, burn)
    info = path_status(session, obs)
    if info is None:
        return {"outcome": "no_pathgrid", "steps": 0, "frames": 0}
    if info.get("on_pathgrid"):
        return {"outcome": "already_on_path", "steps": 0, "frames": 0}
    if (hop := climb.up(session)) is not None:
        if hop["outcome"] == "climbed":
            return {**hop, "outcome": "arrived", "rejoined": True, "via": "jump"}
        obs = session.cur
    grid = skills.nav_for(session, obs)
    sit_v1 = P.situational(session)
    if sit_v1 and grid is not None and (back := retrace(session, grid)) is not None:
        after = path_status(session, session.cur) or {}
        back["rejoined"] = bool(after.get("on_pathgrid"))
        back["via"] = "trail"
        if back["rejoined"] or WalkResult.read(back).cut_short:
            return back
        obs = session.cur  # part of the way back: try the nodes from here
    # Nodes a rejoin from about here already failed to reach (sig_p27: three calls in a row picked the node
    # 100 east and 50 up behind a rock lip, and each ended stuck).
    failed: dict[tuple[str, int], list[float]] = world_memory(session).rejoin_failed
    cell = str(obs.get("cell_id"))
    skip = frozenset(
        i for (c, i), at in failed.items() if c == cell and math.dist(at[:2], obs["pos"][:2]) < 300.0
    )
    idx = (
        (_best_rejoin_node(grid, obs["pos"], skip) if sit_v1 else _nearest_node(grid, obs["pos"]))
        if grid is not None
        else None
    )
    if grid is None or idx is None:
        return {"outcome": "no_pathgrid", "steps": 0, "frames": 0}
    nearest = [float(v) for v in grid.pts[idx]]
    dz = nearest[2] - float(obs["pos"][2])
    # In the open country a slope is no floor: 363 up and 476 away is a hillside (life_01_018 m21). Oblivion's
    # worlds have walkways.
    country = grid is session.nav and not P.is_interior(obs)
    slope = math.dist(nearest[:2], obs["pos"][:2]) if country else 0.0
    if abs(dz) > max(REJOIN_MAX_DZ, slope):
        # DeepSeek v15bd (`20261218_192133_9c65` t225) was off-grid on an Oblivion walkway with
        # the nearest node 170 above it. Walking straight at it went 351 units sideways off the
        # edge, dropped about 1500 units over the next turns, and the fall killed it.
        return {
            "outcome": "node_on_other_floor", "steps": 0, "frames": 0, "dz": round(dz),
            "via_node": [round(v, 1) for v in nearest],
            "hint": "The nearest path node is on another level: walking straight to it can take you "
                    "off a ledge. Go back the way you came, or travel to a mapped door or target.",
        }
    # travel() stops within ARRIVE_DIST (110) of its goal, while a position is off-grid
    # beyond 40. Routing only to the nearest node can therefore return "arrived" with
    # zero frames and still be off-grid. Aim at an adjacent node beyond that radius so
    # the pathgrid route actually walks through the nearest node and lands on an edge.
    neighbours = [
        j for j in getattr(grid, "adj", [[]])[idx]
        if isinstance(j, int) and 0 <= j < len(grid.pts)
    ]
    # The farthest neighbour on the node's own level: sig_p27 aimed past a node at z 50 for its neighbour at
    # z 600 up the tower ramp, a climb it could not make.
    level = [j for j in neighbours if abs(float(grid.pts[j][2]) - nearest[2]) < 100.0]
    if sit_v1 and neighbours and not level:
        # sig_p32 t919: the level node was 96 away, its neighbours 486-550 above. Aiming past it walked
        # up the wrong slope off the grid. Walk to the node itself.
        result = _walk_points(session, grid, [nearest])
        after = path_status(session, session.cur) or {}
        result.update(via_node=[round(v, 1) for v in nearest], rejoined=bool(after.get("on_pathgrid")))
        if not result["rejoined"] and result["outcome"] in ("stuck", "timeout"):
            failed[(cell, idx)] = [float(v) for v in obs["pos"][:3]]
        return result
    target_idx = (
        max(level or neighbours, key=lambda j: math.dist(obs["pos"][:3], grid.pts[j]))
        if neighbours else idx
    )
    target = [float(v) for v in grid.pts[target_idx]]
    result = _away(session, target)
    after = path_status(session, session.cur) or {}
    result.update(
        via_node=[round(v, 1) for v in nearest],
        target=[round(v, 1) for v in target],
        rejoined=bool(after.get("on_pathgrid")),
    )
    if not result["rejoined"] and result.get("outcome") in ("stuck", "blocked", "timeout"):
        failed[(cell, idx)] = [float(v) for v in obs["pos"][:3]]
        if skip:
            result["skipped_nodes"] = len(skip)
        result["note"] = "That node is marked unreachable from here: the next rejoin_path tries another."
    return result


def snap_pathgrid(session: Any) -> dict[str, Any]:
    """Recover from off-grid terrain by placing the player on the nearest node.

    This is deliberately narrower than a movement command: it is only valid
    when the live observation says the player is off the pathgrid, and the
    destination is the game's own nearest node from that observation. It is
    never a way to reach a door, NPC or arbitrary coordinate.
    """
    obs = session.cur
    if int(obs.get("mode", 1) or 0) != 1:
        return {"outcome": "menu_opened", "steps": 0, "frames": 0}
    info = path_status(session, obs)
    if info is None:
        return {"outcome": "no_pathgrid", "steps": 0, "frames": 0}
    if info.get("on_pathgrid"):
        return {"outcome": "already_on_path", "steps": 0, "frames": 0}
    node = info.get("nearest_node")
    if not isinstance(node, list) or len(node) < 3:
        return {"outcome": "no_pathgrid", "steps": 0, "frames": 0}
    result = skills.console_set_pos(session, [float(v) for v in node[:3]])
    after = path_status(session, session.cur) or {}
    on_grid = bool(after.get("on_pathgrid"))
    result.update(
        from_pos=[round(float(v), 4) for v in obs.get("pos", [])[:3]],
        on_pathgrid=on_grid,
        distance_to_path=after.get("distance_to_path"),
        observed_pos=[round(float(v), 4) for v in session.cur.get("pos", [])[:3]],
    )
    if result.get("outcome") == "snapped" and not on_grid:
        # Closing the console proves only that input was sent, not that the
        # game accepted the position commands. A silent no-op has happened in
        # live play; never present it as a successful snap or encourage a
        # blind retry of the same coordinates.
        result["outcome"] = "no_effect"
        result["warning"] = (
            "The console closed but the player did not reach the pathgrid. "
            "Do not repeat this snap blindly; re-read the observation and try "
            "rejoin_path, a mapped go_to/travel, or a different approach."
        )
    return result


def _away(session: Any, goal: list[float]) -> dict[str, Any]:
    """A walk that only an enemy ends that was not after her when she set out. batch1_good_049 ran for cover
    from four soldiers. The nearest came within 450 units on the first step, passed for a new one, and the
    walk was over, twice. The one time it went on, she gained 200 units on them (AI-826)."""
    session._running_from = {
        r["ref"] for r in P.nearby_raw(session.cur) if r.get("hostile") and not r.get("dead")}
    try:
        return skills.travel(session, goal)
    finally:
        session._running_from = set()


def evade(session: Any, option: int) -> dict[str, Any]:
    """Walk the pathgrid route to one of the cover candidates that she was shown.

    That very one. They were worked out anew here, by where the enemies had come to meanwhile, and only the
    number was the same. Of 32 such moves 7 went to another spot, one of them to the other end of the hall.
    In 6 there was none left, twice with six enemies around batch1_knight_051 (AI-827)."""
    obs = session.cur
    if int(obs.get("mode", 1) or 0) != 1:
        return {"outcome": "menu_opened", "steps": 0, "frames": 0}
    cell, candidates = world_memory(session).cover_shown or (None, [])
    if not candidates or cell != obs.get("cell_id"):
        candidates = cover_candidates(session, obs)
    if not 0 <= option < len(candidates):
        return {"outcome": "no_option", "steps": 0, "frames": 0, "options": len(candidates)}
    spot = candidates[option]["node"]
    if any(r.get("hostile") and not r.get("dead") and math.dist(r["pos"][:3], spot) < TAKEN
           for r in P.nearby_raw(obs)):
        return {"outcome": "no_option", "steps": 0, "frames": 0, "hint": "An enemy stands there by now."}
    goal = [float(v) for v in candidates[option]["node"]]
    result = _away(session, goal)
    result.update(candidate=option, cover_goal=candidates[option]["node"])
    return result


def annotate(session: Any, visible: dict[str, Any], obs: dict[str, Any]) -> None:
    """Add pathgrid status and geometry-derived cover hints to a clean game observation."""
    if int(obs.get("mode", 0) or 0) != 1:
        return
    status = path_status(session, obs)
    if status is not None:
        visible["pathgrid"] = status
    candidates = cover_candidates(session, obs)
    world_memory(session).cover_shown = (obs.get("cell_id"), candidates)
    if candidates:
        visible["cover_candidates"] = candidates
