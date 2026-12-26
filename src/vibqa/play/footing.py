"""The way out of a place where the mapped path does not go on under her feet (AI-648).

`rt_shara_36` followed a path in Oblivion to the foot of a rock that rises 106 units there, steeper than
anybody can walk. `rt_life_22` ran for minutes against a block of stone, 88 high, that lies across a path,
and before that at a rock face with the path 700 above it: a fight had taken it off the edge. The walks' ways
out of a corner were tried blindly. Here the surfaces around her are looked at (`solid`), and she walks, jumps
and drops to where the path goes on, or to another path when there is no way back up to hers.
"""

from __future__ import annotations

import math
import time
from typing import Any

from vibqa.play import climb, floorroute, lava, solid, trip
from vibqa.play import protocol as P

REACH = (1000.0, 2000.0)  # units to each side: first the near surroundings
CLOSE = 20.0  # she stands at a point
LEVEL = 60.0  # and at its height
PACE = 5.0  # units a frame at a run
STILL = 6.0  # less than this in a step is none
SPARE = 3  # such steps before a point is given up
HOP = 34.0  # higher than this she jumps
ON_PATH = 150.0, 100.0  # so near to a path, over the ground and in height, she is on it
BEYOND = 80.0  # to go down an edge she walks on past it
ON_GROUND, LANDING = 12.0, 24  # units, and frames until she is down again
MAPPED = 0.7  # what a unit along her path counts: people walk there
OTHER_PART = 3000.0  # as if this much farther: a path that does not lead to where she wants to go
LOST_UP, LOST_STEEP = 150.0, 1.0
SAME, SERIES = 120.0, 2  # so often at one place
LOOKS = 3  # and each time so many ways, when she does not get through
AHEAD = 24.0  # what holds her up is this far in front of her
FAR = 160.0  # over the ground: with a run she is still 75 up there
FIRST_LEG = 150.0  # a shorter one to the path is left to the walk
KIND = "footing"


def lost(obs: dict[str, Any], to: list[float]) -> bool:
    """The next point of her path lies far above or below, and nearly straight: she is off the path."""
    pos = obs["pos"]
    up = abs(to[2] - pos[2])
    return up > LOST_UP and up > LOST_STEEP * math.dist(pos[:2], to[:2])


def _placed(session: Any) -> solid.Placed | None:
    """Read when it is needed first: most walks never ask."""
    if "_solid" not in session.__dict__:
        master, cache = session.__dict__.get("master"), session.__dict__.get("cache")
        try:
            session._solid = solid.load(master, cache) if master and cache else None
        except (OSError, ValueError, KeyError):
            session._solid = None
    return session._solid


def _surfaces(session: Any, obs: dict[str, Any], reach: float) -> solid.Surfaces | None:
    """The map of what is around her. One is kept while she is near its middle."""
    placed, world = _placed(session), getattr(session, "world", None)
    if placed is None:
        return None
    space = None if P.is_interior(obs) else P.parse_hex_id(
        world.worldspace(P.fmt_id(P.parse_hex_id(obs["cell_id"]))))
    hot = lava.level(session, obs)
    place, pos = (space or obs["cell_id"], reach, hot), obs["pos"]
    kept = session.__dict__.get("_ground_map")
    if kept and kept[0] == place and math.dist(kept[1][:2], pos[:2]) < reach / 4 and abs(
            kept[1][2] - pos[2]) < 500.0:
        return kept[2]
    ground = solid.surfaces(placed, getattr(session, "ground", None), space, P.parse_hex_id(obs["cell_id"]),
                            pos, reach, -math.inf if hot is None else hot + 10.0)
    session._ground_map = place, [float(v) for v in pos[:3]], ground
    return ground


def _on_path(grid: Any, pos: list[float]) -> bool:
    return any(abs(p[2] - pos[2]) <= ON_PATH[1] for _, p in climb.spots(grid, pos, ON_PATH[0]))


def astray(session: Any, grid: Any, obs: dict[str, Any], wps: list[list[float]], goal: list[float]) -> bool:
    """She is off the paths, and cannot walk straight to where they begin for her. Asked at every pace, looked
    at once in a place.

    The way on starts at the node nearest over the ground, which may be behind a rock or on a ledge overhead.
    After a fight `rt_life_22` stood 30 units from such a one, 700 below it."""
    from vibqa.play import skills

    pos, to = obs.get("pos"), wps[0] if wps else goal
    if not pos or not obs.get("cell_id") or len(to) < 3 or grid is None or not hasattr(grid, "near"):
        return False
    seen = session.__dict__.setdefault("_strayed", [])
    if any(cell == obs["cell_id"] and math.dist(p, pos[:3]) < SAME for cell, p in seen):
        return False
    if math.dist(pos[:2], to[:2]) < FIRST_LEG or _on_path(grid, pos) or skills.swimming(obs):
        return False
    seen.append((obs["cell_id"], [float(v) for v in pos[:3]]))
    if _over(session, obs, obs) or (ground := _surfaces(session, obs, REACH[0])) is None:
        return False
    if max(abs(to[k] - pos[k]) for k in (0, 1)) >= REACH[0] - 50.0:
        return False
    return ground.clear(pos, to) is False


def _ends(grid: Any, pos: list[float], wps: list[list[float]], goal: list[float], reach: float
          ) -> list[tuple[list[float], float]]:
    """Where she would like to come out, each with what is left to go from there: on along her path. When she
    is not on one, any will do."""
    left, out, after = 0.0, [], None
    for p in [goal, *reversed(wps)]:
        left += MAPPED * math.dist(p[:3], after[:3]) if after else 0.0
        after = p
        if max(abs(p[0] - pos[0]), abs(p[1] - pos[1])) < reach:
            out.append(([float(v) for v in p[:3]], left))
    if grid is None or not hasattr(grid, "near") or _on_path(grid, pos):
        return out
    part = floorroute._parts(grid)
    near = grid.near(wps[-1][0], wps[-1][1], 200.0) if wps else grid.near(goal[0], goal[1], 600.0)
    mine = part[near[0][1]] if near else None
    out += [([float(v) for v in grid.pts[i][:3]], 600.0 + 1.4 * math.dist(grid.pts[i][:3], goal[:3])
             + (0.0 if part[i] == mine else OTHER_PART)) for _, i in grid.near(pos[0], pos[1], reach)]
    return out


def _over(session: Any, obs: dict[str, Any], begin: dict[str, Any]) -> bool:
    from vibqa.play import skills

    return obs.get("mode") != 1 or not obs.get("pos") or skills._submerged(obs) or bool(
        skills._entered_other_space(obs, begin.get("cell_id"), P.is_interior(begin))
        or skills._hostiles(obs, skills.HOSTILE_NEAR))


def _reach(session: Any, to: list[float], last: list[float], out: dict[str, Any]) -> bool:
    """Walk to that point from the last one, over an edge too. False when she does not get there."""
    from vibqa.play import skills

    begin, still = session.cur, 0
    for _ in range(int(math.dist(session.cur["pos"][:2], to[:2]) / 30.0) + 8):
        obs = session.cur
        pos = obs["pos"]
        far, down = math.dist(pos[:2], to[:2]), last[2] - to[2] > HOP
        if far <= (BEYOND if down else CLOSE) and pos[2] - to[2] <= (HOP if down else LEVEL):
            return to[2] - pos[2] <= LEVEL
        aim = to
        if down and pos[2] - to[2] > HOP:
            wide = math.dist(last[:2], to[:2]) or 1.0
            aim = [to[k] + (to[k] - last[k]) / wide * BEYOND for k in (0, 1)]
            far += BEYOND
        turn = P.bearing_deg(pos, P.yaw_deg_of(obs) or 0.0, aim)
        frames = max(3, min(skills.STEP_FRAMES, round(far / PACE)))
        level = -(P.pitch_deg_of(obs) or 0.0)
        after = session.step(skills.walk_step(session.seq, turn, level, frames=frames), KIND)
        out["steps"] += 1
        out["frames"] += int(after.get("frames_run") or 0)
        if _over(session, after, begin):
            out["over"] = True
            return False
        if abs(turn) <= skills.WALK_MAX_BEARING and math.dist(after["pos"][:3], pos[:3]) < STILL:
            still += 1
            if still >= SPARE:
                return False
        else:
            still = 0
    return False


def _follow(session: Any, at: list[float], way: list[list[float]], out: dict[str, Any],
            begin: dict[str, Any]) -> list[float] | None:
    """Go that way. None when she is there, else the spot she did not get past."""
    for last, to in zip([at, *way], way, strict=False):
        pos = session.cur["pos"]
        if to[2] - pos[2] > HOP and math.dist(pos[:2], to[:2]) <= FAR:
            hop = climb.onto(session, to)
            out["steps"] += hop["steps"] if hop else 0
            out["frames"] += hop["frames"] if hop else 0
            if _over(session, session.cur, begin):
                out["over"] = True
            if hop is None or hop["outcome"] != "climbed" or out.get("over"):
                return to
        elif not _reach(session, to, last, out):
            now, far = session.cur.get("pos") or pos, math.dist(pos[:2], to[:2]) or 1.0
            return [now[k] + (to[k] - now[k]) / far * min(far, AHEAD) for k in (0, 1)] + [now[2]]
    return None


def past(session: Any, grid: Any, wps: list[list[float]], goal: list[float], ref: str | None = None
         ) -> dict[str, Any] | None:
    """Over, round or down from what stops her. None when nothing is known of this place, no way was found, or
    it has been tried here."""
    begin = obs = session.cur
    if not obs.get("pos") or not obs.get("cell_id") or _over(session, obs, obs):
        return None
    first = at = [float(v) for v in obs["pos"][:3]]
    tried = session.__dict__.setdefault("_footings", [])
    if sum(cell == obs["cell_id"] and math.dist(p, at) < SAME for cell, p in tried) >= SERIES:
        return None
    out: dict[str, Any] = {"outcome": "no_way", "steps": 0, "frames": 0}
    held: list[list[float]] = []
    for look in range(LOOKS):
        clock, found = time.perf_counter(), None
        for reach in REACH:
            if (ground := _surfaces(session, obs, reach)) is None:
                return None
            if not out["steps"] and all(abs(h - at[2]) > ON_GROUND for h in ground.heights(at[0], at[1])):
                # In the middle of a jump, or sliding down: she has to stand first.
                obs = session.step(P.TurnFile(session.seq, LANDING, False), KIND)
                out["steps"], out["frames"] = 1, int(obs.get("frames_run") or 0)
                if _over(session, obs, begin):
                    return {**out, "over": True}
                at = [float(v) for v in obs["pos"][:3]]
            if found := ground.way(at, _ends(grid, at, wps, goal, reach), avoid=held):
                break
        if not look:
            tried.append((begin["cell_id"], first))
        took = round(time.perf_counter() - clock, 2)
        stood = [round(float(h)) for h in ground.heights(at[0], at[1])]
        stop = None
        if found:
            out["by"] = [[round(v) for v in p] for p in found[1]]
            trip.because(session, "looks at the ground: goes over or round what is in the way", ref)
            stop = _follow(session, at, found[1], out, begin)
        obs = session.cur
        _note(session, begin, at=at, floors=stood, to=wps[0] if wps else goal, goal=goal, look=look,
              took_s=took, by=out.get("by") if found else None, held=stop, over=out.get("over"),
              pos=obs.get("pos"))
        if found and stop is None:
            out["outcome"] = "past"
        if not found or stop is None or out.get("over") or not obs.get("pos"):
            break
        held.append(stop)
        at = [float(v) for v in obs["pos"][:3]]
    if "by" not in out:
        return None
    if out["outcome"] != "past" and session.cur.get("pos") and math.dist(
            session.cur["pos"][:3], first) > 2 * SAME:
        out["outcome"] = "past"  # not all the way, but well away from where she was held
    return out


def _note(session: Any, begin: dict[str, Any], **row: Any) -> None:
    """What was seen and done goes into a log of its own: `rt_shara_37` missed a jump, and nothing told where
    it was meant to go."""
    if write := getattr(session, "_append", None):
        spots = {k: [round(v) for v in row[k][:3]] for k in ("at", "to", "goal", "held", "pos") if row.get(k)}
        write("footings.jsonl", {"seq": session.seq, "cell": begin.get("cell_id"), **{
            k: v for k, v in {**row, **spots}.items() if v is not None}})
