"""Enemies that are no part of a fight: after someone else, or with no way between them and us (AI-364).

The user, on `shara_kv_01`: "it's now concerned with an enemy that it cannot reach and cannot reach it". A
Scamp on a ledge 700 to 900 units up threw a fireball now and then. She attacked it five times without a blow,
was sent back to it by the attacker list, and the run stalled at full health.

The game knows both facts. `after` is the target of the enemy's combat controller, `can_reach` its own path
test (CombatController::CanReachTarget: a straight way, a drop it dares, or a path). They need a shim from
2026-12-23. With an older one nothing here applies.

The game renews `can_reach` only now and then: rt_door_b1 was bitten by a Clannfear that "could not reach" her
all the while. So an enemy that comes closer by its own steps has a way, whatever the flag says, and so has
one that stood beside us a moment ago.

Such an enemy is marked `away` and its `hostile` is cleared, so travel, fights and choices all pass it by.
`hostile_game` keeps what the game said. It counts again as soon as it has a way to us or comes close.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P

NO_WAY, OTHER = "no_way", "after_someone_else"
SETTLE = 120  # frames without a way: a controller starts with False before its first test
COMING = 150.0  # units nearer to us within SETTLE by its own steps: it is on its way
LATELY, SETS_OUT = 30, 50.0  # or this much nearer in the last half second: it has just set out
LEVEL, PROVEN = 100.0, 600  # near us and this level with us: it had a way, and we believe it for 10 s
CLOSE = 300.0  # units in 3D: this near it matters whatever its path test says


def _nearer(then: Any, now: Any, us: Any) -> float:
    """How much nearer to where we stand now an enemy came between two of its places."""
    return math.dist(then[:3], us[:3]) - math.dist(now[:3], us[:3]) if then and now and us else 0.0


def observe(session: Any, obs: dict[str, Any] | None) -> None:
    """Mark this observation in place. Called on every game step, before the attacker list reads it."""
    if not isinstance(obs, dict):
        return
    since = session.__dict__.setdefault("_no_way_since", {})
    now, pos = obs.get("world_frame"), obs.get("pos")
    doors = {row["ref"]: row.get("open_state") for row in obs.get("nearby") or () if row.get("ft") == 24}
    shut = session.__dict__.setdefault("_shut_doors", set())
    if any(doors.get(ref) in (1, 2) for ref in shut):  # opened, whoever did it: there may be a way now
        since.clear()
    session.__dict__["_shut_doors"] = {ref for ref, state in doors.items() if state == 3}
    beside = session.__dict__.setdefault("_was_beside", {})
    seen = set()
    for actor in obs.get("nearby") or ():
        ref = P.fmt_id(P.parse_hex_id(actor.get("ref")))
        if actor.get("hostile") != 1 or actor.get("dead") or "can_reach" not in actor or not ref:
            continue
        seen.add(ref)
        spot = actor.get("pos")
        if pos and spot and math.dist(pos[:3], spot[:3]) <= CLOSE and abs(pos[2] - spot[2]) <= LEVEL:
            beside[ref] = now
        if actor["can_reach"] or isinstance(now, int) and 0 <= now - beside.get(ref, -PROVEN) < PROVEN:
            since.pop(ref, None)
        elif isinstance(now, int):
            began = since.get(ref)
            if began is None or now < began["at"]:
                began = since[ref] = {"at": now, "pos": spot, "no_way": False, "track": []}
            track = began["track"] = [t for t in began["track"] if now - t[0] <= LATELY] + [(now, spot)]
            if now - began["at"] >= SETTLE:
                coming = (_nearer(began["pos"], spot, pos) >= COMING
                          or _nearer(track[0][1], spot, pos) >= SETS_OUT)
                since[ref] = {"at": now, "pos": spot, "no_way": not coming, "track": track}
        if not pos or not actor.get("pos") or math.dist(pos[:3], actor["pos"][:3]) <= CLOSE:
            continue
        target = P.parse_hex_id(actor.get("after"))
        if target and target != P.PLAYER_REF:
            why = OTHER
        elif ref in since and since[ref]["no_way"]:
            why = NO_WAY
        else:
            continue
        actor.update(hostile=0, hostile_game=1, away=why)
    for ref in [r for r in since if r not in seen]:
        since.pop(ref)


def away(obs: dict[str, Any] | None, ref: str) -> str | None:
    """Why this enemy is no part of a fight now, or None."""
    want = P.parse_hex_id(ref)
    return next((a.get("away") for a in (obs or {}).get("nearby") or ()
                 if P.parse_hex_id(a.get("ref")) == want), None)


HINTS = {
    NO_WAY: "There is no way between you: it cannot come to you, and you cannot get to it. Leave it and go "
            "on with your route. If it shoots, keep moving. It counts again when it finds a way down.",
    OTHER: "It is after someone else, not you. Leave it unless it turns on you.",
}


def refusal(obs: dict[str, Any] | None, ref: str) -> dict[str, Any] | None:
    why = away(obs, ref)
    return why and {"outcome": "refused", "steps": 0, "frames": 0, "away": why, "hint": HINTS[why]}
