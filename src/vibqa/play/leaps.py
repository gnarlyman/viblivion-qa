"""She jumps along on the open road while the level needs Speed (AI-641).

The user, on Mazgra's level 13: three bonuses of +2. "The enemy gains will be greater, if this keeps up." With
Endurance and Willpower at 100, half of the gains of a level counted for nothing, and nothing raised the
others. Acrobatics counts for Speed, and every jump trains it, 0.3 points each. At rank 14 that is 45 jumps a
gain. Hands and time are free on the road, and a jump on the run costs no way. All it takes is stamina, so she
jumps while she has plenty.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import leveling, swings
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

APART = 100  # frames from one jump to the next: in the air for half of that
FRESH = 0.75  # share of full stamina. One jump costs 30, and a fight may come
SOUND = 0.6  # share of full health
CLEAR = 300.0  # units of straight and even way before her
TURN, SLOPE = 12.0, 0.3  # degrees, and rise by distance
FOES, FOLK = 2500.0, 400.0  # nobody hostile, and nobody to run into, within this


def wanted(session: Any) -> bool:
    """Whether Speed is one of the attributes this level is built for, and short of gains."""
    level = leveling.plan(leveling.current(session))
    return "Speed" in ((level.get("open") or level).get("need") or {})


def _free(session: Any, obs: dict[str, Any], way: list[list[float]]) -> bool:
    body, pos, full = obs.get("body") or {}, obs.get("pos"), (obs.get("possessions") or {}).get("max_hp")
    base = (getattr(session, "saved_stats", None) or {}).get("attributes") or {}
    stamina = sum(base.get(n) or 0 for n in ("Strength", "Willpower", "Agility", "Endurance"))
    if (obs.get("mode") != 1 or P.is_interior(obs) or not pos or not way or not stamina
            or any(body.get(k) for k in ("in_water", "swimming", "underwater", "sneaking", "sit"))
            or (obs.get("fatigue") or 0) < FRESH * stamina or (obs.get("hp") or 0) < SOUND * (full or 0)):
        return False
    path = [list(pos[:3]), *([*p[:2], p[2] if len(p) > 2 else pos[2]] for p in way)]
    yaw = P.yaw_deg_of(obs) or 0.0
    for far in (CLEAR / 3, 2 * CLEAR / 3, CLEAR):
        at = swings._along(path, far)
        if (math.dist(at[:2], pos[:2]) < 0.95 * far or abs(at[2] - pos[2]) > SLOPE * far
                or abs(P.bearing_deg(pos, yaw, at)) > TURN):
            return False
    for e in obs.get("nearby") or ():
        if (e.get("ft") in (35, 36) and not e.get("dead") and e.get("pos")
                and P.parse_hex_id(e.get("ref")) != P.PLAYER_REF
                and math.dist(e["pos"][:3], pos[:3]) < (FOES if e.get("hostile") == 1 else FOLK)):
            return False
    return True


def along(session: Any, obs: dict[str, Any], turn: P.TurnFile, way: list[list[float]]) -> P.TurnFile:
    """This pace of a walk, with a jump in it where one does no harm."""
    now, last = obs.get("world_frame"), world_memory(session).leapt
    if (not isinstance(now, int) or last is not None and 0 <= now - last < APART
            or not _free(session, obs, way) or not wanted(session)):
        return turn
    world_memory(session).leapt = now
    key = P.KEY_DIK["jump"]
    lines = [*turn.lines, f"0 key_down 0x{key:02X}", f"{min(4, turn.frames - 1)} key_up 0x{key:02X}"]
    lines.sort(key=lambda text: int(text.split()[0]))
    return P.TurnFile(turn.seq, turn.frames, turn.stop_on_target, lines)
