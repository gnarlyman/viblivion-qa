"""AI-352: who has tried to hit us, across cells, for as long as it is after us.

This tells a fight from a quiet place. It is no list of duties: the quest comes first, and an enemy that no
longer bars the way is left alone (AI-377). `tools/duel_audit.py` applies the same evidence after a run.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P

ACTOR_TYPES = (35, 36)  # NPC_, CREA
WATCH = 1200.0
HIT_REACH = 175.0  # the shim cannot name the source of damage: a hit taken with a foe this close


def bearing_deg(origin: list[float], yaw_deg: float, target: list[float]) -> float:
    want = math.degrees(math.atan2(target[0] - origin[0], target[1] - origin[1]))
    return (want - yaw_deg + 180.0) % 360.0 - 180.0


def evidence(actor: dict, prev: dict, pos: list, gap: float, hurt: bool) -> str | None:
    """A hostile flag alone need not mean the actor has tried to hit us."""
    act = actor.get("act")
    if actor.get("los") == 1 and gap <= 600 and act in (2, 3, 5):
        return "attack_in_sight"
    # Aiming and releasing count even when cover prevents a hit (c14, FF002056).
    yaw = actor.get("yaw")
    if isinstance(yaw, (int, float)) and abs(bearing_deg(actor["pos"], math.degrees(yaw), pos)) < 35:
        if prev.get("act") == 5 and act == 3:
            return "aimed_arrow"
        mp, old = actor.get("mp"), prev.get("mp")
        if (
            (act in (2, 3) or prev.get("act") == 2)
            and isinstance(mp, (int, float)) and isinstance(old, (int, float)) and old - mp > 3
        ):
            return "aimed_cast"
    if hurt and gap <= HIT_REACH:
        return "inferred_hit_in_reach"
    return None


def observe(session: Any, obs: dict | None) -> None:
    """Called on every game step."""
    if not isinstance(obs, dict):
        return  # an empty `nearby` is still a valid observation: it resets the HP and aim baselines
    state = session.__dict__
    ledger = state.setdefault("_attackers", {})
    previous = state.get("_attackers_prev") or {}
    hp, last_hp = obs.get("hp"), state.get("_attackers_hp")
    hurt = isinstance(hp, (int, float)) and isinstance(last_hp, (int, float)) and last_hp - hp > 0.5
    state["_attackers_hp"] = hp
    pos = obs.get("pos")
    seen: dict[str, dict] = {}
    for actor in obs.get("nearby") or []:
        if actor.get("ft") not in ACTOR_TYPES or actor.get("dead") not in (0, 1):
            continue
        ref = P.fmt_id(P.parse_hex_id(actor.get("ref")))
        if not ref or ref == "00000014":
            continue
        if actor["dead"]:
            if ref in ledger:
                ledger[ref].update(dead=True, death_cell=obs.get("cell_id"))
            continue
        if actor.get("hostile") == 1 and pos and actor.get("pos"):
            seen[ref] = actor
            gap = math.dist(pos[:3], actor["pos"][:3])
            if ref not in ledger and (why := evidence(actor, previous.get(ref, {}), pos, gap, hurt)):
                ledger[ref] = {"reason": why, "base": actor.get("base"), "first_cell": obs.get("cell_id")}
        if ref in ledger:
            entry = ledger[ref]
            entry["dead"] = False
            # It counts while it is after us and has a way to us. One that calmed down, turned on someone else
            # or cannot come is let go, until it does come. shara_kv_rt2 went through two doors 46 times for a
            # Scamp far below that had long forgotten her.
            entry["let_go"] = actor.get("hostile") != 1
            point = actor.get("pos")
            if point and len(point) >= 3 and obs.get("cell_id"):
                entry.update(cell=obs["cell_id"], pos=[round(v) for v in point[:3]],
                             hp=actor.get("hp"), world_frame=obs.get("world_frame"))
    state["_attackers_prev"] = seen


def outstanding(session: Any) -> dict[str, dict]:
    return {ref: e for ref, e in (session.__dict__.get("_attackers") or {}).items()
            if not e.get("dead") and not e.get("let_go")}


def preferred_refs(session: Any, obs: dict) -> set[str] | None:
    """Keep active threats selectable when other floors fill the twelve nearby slots."""
    if not (getattr(session, "goal", None) or {}).get("finish_targets"):
        return None
    pending = outstanding(session)
    return {
        ref for a in obs.get("nearby") or ()
        if a.get("ft") in ACTOR_TYPES and a.get("dead") == 0
        and (ref := P.fmt_id(P.parse_hex_id(a.get("ref"))))
        and (a.get("hostile") == 1 or ref in pending)
    }
