"""Floor plates of Ayleid ruins that carry whoever steps on them into the spikes of the ceiling (AI-909).

A trigger zone over the plate works it, again and again, every ten seconds for as long as somebody is in it.
A ride goes 660 units up and costs 65 health. batch1_good_110 was carried up on its way through Arpenia.
The walk ended, because no way led down, and there it waited, was talked to, healed itself and thought: four
rides. batch1_good_101 took eight.

The plate then lies on the floor for two seconds. That is time enough for the whole way across. So a walk that
is carried up waits until the plate is down, and goes on. Nothing else is done on it: she steps off first.
There are 16 of them. Round half of those there is a way, and `navgrid.load` puts a price on the plate.

Other floors sink into spikes, 530 units deep, and come up again after seven seconds. In Lindai the middle of
one is a path node. Eleven walks of batch1_knight_215 fell in there, for 48 health each, and took it for a
cliff. Plates can lie in a row: off one is not off them all."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import levers
from vibqa.play import protocol as P

HALF = 256.0  # from its middle to its edge
UP = 60.0  # units above where it lies: she is being carried. On it she stands at 25
TOP = 900.0  # the ceiling, or the spikes below
STEP = P.SHIM_FPS // 8
RIDE = 15 * P.SHIM_FPS  # it takes eight seconds
SPARE, FAR, LEVEL = 40.0, 700.0, 90.0  # units beyond the edge to the next point of the path
TRIES = 3
STAYS = frozenset({"wait", "wait_hour", "heal", "listen", "loot", "repair", "ask", "drink", "wear", "drop",
                   "survey", "gather", "brew", "read", "press"})
WHY = "this plate goes up into the spikes again and again: off it"


def on(session: Any) -> Any | None:
    """The plate she stands on, wherever it is just now."""
    obs, data = getattr(session, "cur", None) or {}, getattr(session, "levers", None)
    pos = obs.get("pos")
    if not pos or obs.get("mode", 1) != 1 or not isinstance(data, levers.Levers) or not data.smashers:
        return None
    return next((s for s in data.smashers.get(P.parse_hex_id(obs.get("cell_id")), ())
                 if _over(s, pos) < HALF and -LEVEL < _away(s, pos) < TOP), None)


def _away(plate: Any, pos: Any) -> float:
    """How far it has carried her, up or down. Negative is the other way."""
    return plate.pos[2] - pos[2] if plate.sinks else pos[2] - plate.pos[2]


def _riding(plate: Any, pos: Any) -> bool:
    return _away(plate, pos) >= (0.0 if plate.sinks else UP)  # a wall is round her until it is up


def _over(plate: Any, pos: Any) -> float:
    return max(abs(pos[0] - plate.pos[0]), abs(pos[1] - plate.pos[1]))


def ride(session: Any) -> dict[str, Any] | None:
    """Carried off: stand still until it is back. None when it lies level with the floor."""
    if not (plate := on(session)) or not _riding(plate, session.cur["pos"]):
        return None
    out = {"steps": 0, "frames": 0}
    while out["frames"] < RIDE and on(session) and _riding(plate, session.cur["pos"]) and (
            session.cur.get("hp") or 0) > 0:
        obs = session.step(P.TurnFile(session.seq, STEP, False), "ride")
        out["steps"] += 1
        out["frames"] += int(obs.get("frames_run") or 0) or STEP
    return out


def _beside(session: Any, plate: Any) -> list[float]:
    """The nearest point of the path that is on no plate, best one that a link joins to this one."""
    from vibqa.play import skills

    pos = session.cur["pos"]
    grid = skills.nav_for(session, session.cur)
    near = [i for _, i in grid.near(plate.pos[0], plate.pos[1], FAR)
            if abs(grid.pts[i][2] - plate.pos[2]) < LEVEL] if hasattr(grid, "near") else []
    row = [s for s in session.levers.smashers.get(P.parse_hex_id(session.cur.get("cell_id")), ())
           if abs(s.pos[2] - plate.pos[2]) < LEVEL]

    def free(at: Any) -> bool:
        return all(_over(s, at) >= HALF + SPARE for s in row)

    off = [i for i in near if free(grid.pts[i])]
    linked = [i for i in off if any(_over(plate, grid.pts[j]) < HALF for j in grid.adj[i])]
    if found := linked or off:
        return [float(v) for v in min((grid.pts[i] for i in found), key=lambda p: math.dist(p, pos))]
    edges = []
    for side, way in ((0, 1), (0, -1), (1, 1), (1, -1)):
        aim = [pos[0], pos[1], plate.pos[2]]
        aim[side] = plate.pos[side] + way * (HALF + 2 * SPARE)
        edges.append(aim)
    return min(edges, key=lambda aim: (not free(aim), math.dist(aim[:2], pos[:2])))


def aside(session: Any) -> dict[str, Any] | None:
    """Get off it. None when she is on none."""
    from vibqa.play import navguide

    if not (plate := on(session)):
        return None
    out = {"outcome": "stuck", "steps": 0, "frames": 0}
    for _ in range(TRIES):
        for leg in (ride(session) or {}, navguide._walk_points(
                session, None, [_beside(session, plate)], through=True) if on(session) else {}):
            out["steps"] += int(leg.get("steps") or 0)
            out["frames"] += int(leg.get("frames") or 0)
            out["outcome"] = leg.get("outcome") or out["outcome"]
        if on(session) is None:
            break
        if out["outcome"] not in ("arrived", "stuck", "timeout"):
            return out  # an enemy, a menu, another place
    if on(session) is None and out["outcome"] in ("arrived", "stuck", "timeout"):
        out["outcome"] = "arrived"
    return {**out, "off_plate": on(session) is None}
