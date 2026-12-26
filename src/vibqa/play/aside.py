"""Out of a corner, and past what makes it (AI-624).

`rt_shara_21` stood in a corner beside the ramp of a Sigillum Sanguis. The steps aside of a walk took her 15
units along, and the next plan led back into the same corner: seven walks, 45 seconds. Forty units more to
the right the floor was free.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P

SIDES = ((1, 110.0), (-1, 110.0), (1, 260.0), (-1, 260.0))  # right or left, and how far
BACK = 40.0  # units she steps back from the corner on the way
STRIDE = 45.0  # units in a step of a run
PAST = 70.0  # this far beyond the corner she is past it
AHEAD = 4  # steps
STILL = 10.0  # less than this in a step is none
DROP = 60.0  # down this far is off an edge
SAME = 150.0
SERIES = 2  # at one place
KIND = "aside"


def _step(session: Any, to: list[float], out: dict[str, Any]) -> bool:
    """One step to that point. False when she cannot, or must not, go on."""
    from vibqa.play import duel, skills

    obs = session.cur
    pos, turn = obs["pos"], P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, to)
    if "forward" in duel._ledges(skills.nav_for(session, obs), pos, (P.yaw_deg_of(obs) or 0.0) + turn):
        return False
    after = session.step(skills.walk_step(session.seq, turn, -(P.pitch_deg_of(obs) or 0.0)), KIND)
    out["steps"] += 1
    out["frames"] += int(after.get("frames_run") or 0)
    if after.get("mode") != 1 or not after.get("pos") or after.get("cell_id") != obs.get("cell_id") or (
            pos[2] - after["pos"][2] > DROP) or skills._hostiles(after, skills.HOSTILE_NEAR):
        out["over"] = True
        return False
    return abs(turn) > skills.WALK_MAX_BEARING or math.dist(after["pos"][:2], pos[:2]) >= STILL


def past(session: Any, aim: list[float]) -> dict[str, Any] | None:
    """Go aside until the way towards `aim` is free. None when it has been tried here."""
    from vibqa.play import skills

    obs = session.cur
    if obs.get("mode") != 1 or not obs.get("pos") or skills._submerged(obs) or (
            skills._hostiles(obs, skills.HOSTILE_NEAR)):
        return None
    at = [float(v) for v in obs["pos"][:3]]
    far = math.dist(at[:2], aim[:2])
    tried = session.__dict__.setdefault("_asides", [])
    if far < 2 * PAST or sum(
            cell == obs.get("cell_id") and math.dist(p, at) < SAME for cell, p in tried) >= SERIES:
        return None
    tried.append((obs.get("cell_id"), at))
    fx, fy = (aim[0] - at[0]) / far, (aim[1] - at[1]) / far
    out: dict[str, Any] = {"outcome": "no_way", "steps": 0, "frames": 0}

    def beyond() -> float:
        x, y = session.cur["pos"][:2]
        return (x - at[0]) * fx + (y - at[1]) * fy

    for n, (side, wide) in enumerate(SIDES):
        if n == 2 and math.dist(session.cur["pos"][:2], at[:2]) < STILL:
            break  # held on both sides: she would get no farther out
        spot = [at[0] - fx * BACK + fy * side * wide, at[1] - fy * BACK - fx * side * wide, at[2]]
        for _ in range(int(math.dist(session.cur["pos"][:2], spot[:2]) / STRIDE) + 2):
            if math.dist(session.cur["pos"][:2], spot[:2]) < STRIDE or not _step(session, spot, out):
                break
        for _ in range(AHEAD):
            here = session.cur["pos"]
            if out.get("over") or not _step(session, [here[0] + 500 * fx, here[1] + 500 * fy, here[2]], out):
                break
            if beyond() >= PAST:
                return {**out, "outcome": "past"}
        if out.get("over"):
            break
    return out
