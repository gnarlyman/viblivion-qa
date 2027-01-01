"""Ground that hurts whoever stands on it (AI-501).

A barrier closes the Shrine of Tiber Septim until the ghosts have dispelled it. It takes 20 to 35 health a
second. shara_after_066 walked 400 units into it and knew at once that she had to go back out. Every walk of
hers was broken off after a quarter of a second, because she was losing health, and she lost 160 of 267.

The game does not tell that the ground hurts. It shows: health goes down evenly with every look, there is no
enemy, nothing burns in her and she is not in the water. The last place before that is safe. In 150
recordings this fits eleven times. Ten were strips that she ran through for 1 to 23 health, and one was the
barrier. So a walk ends when it has cost a tenth of her health, and the next step leads back along her own way
to that place, through the hurt. Asked again, she goes on into it for a quarter of her health. The third time
she turns at the edge.

What she has crossed once is no barrier (AI-517). Two dart traps guard a landing in The Hunter's Abyss.
onward_try_053 ran down over it for 23 health. On its way back a knee-high step held it up for a second in the
darts, every walk was broken off there, and it was led back down four times, 40 health each.

Nor is the area of a trap that `nav.traps` knows. The only way down through Fort Bulwark leads 1,700 units
through one. batch1_neutral_183 was led back out of its middle three times, for 270 health each, when the way
out ahead was the shorter one.

The last place that did not hurt is where a look cost nothing, whatever else took health since.
batch1_good_219 fought a crab in the gas of Vindasel. The gas was told from the crab only after the fight,
so the place to go back to lay in the gas, and she was led to and fro in it until the session was given up.
Who finds herself in it with no such place known, as after a load, has nowhere to go back to: she goes on.

How much one look may cost depends on how long it is. In the gas of Fort Farragut vanilla_new_evil_066 lost 46
health a second, in looks of 68 and 213 frames. Both passed for blows, and it waited there for somebody, from
229 health down to 3.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P
from vibqa.play.combat.memory import combat_memory
from vibqa.play.nav import traps

LOOKS = 2  # in a row with a loss, before it is called the ground
LOSS = 0.4  # health in one look: less is rounding
BLOW = 0.12  # share of full health in one look: more is a blow, from a trap or a fall
LOOK = 30  # frames that such a look has. A longer one may cost more in the same measure
EVEN = 3.0  # times the smallest loss a second that the largest may be: two darts are not alike
QUIET = 2500.0  # units without an enemy who could have done it
CLEAR = 150.0  # units she goes back beyond the last place that did not hurt
SAME = 600.0  # units between two edges of the same ground
TRIES = (0.1, 0.25)  # shares of full health that the first and the second way into it may cost
CROSSED = (0.25, 0.25, 0.25, 0.25)  # the same for ground that she has crossed before
BURNS = {"FIDG", "FRDG", "SHDG", "DGHE", "ABHE", "SUDG"}  # effects that take health for some seconds
BREATH = 270  # frames she stands still once she is out: within four seconds of a loss no rest is allowed
NAME = "ground_hurts"
WHY = "this ground hurts: back to where it did not"
ONCE = "If it is a narrow strip and you are fit, ask again: you go on into it for a quarter of your health."
TWICE = "You have tried it twice. Going in again only costs health."
OVER = "But you have crossed this ground before, for {} health: rest first, then ask for the same way again."
HINT = ("The ground ahead hurts whoever stands on it. No enemy does it. You are back where it does not. "
        "A barrier or a trap like this usually stays until something has happened. Read what your journal "
        "says of this place, and rest or wait here, not in there. ")


def _explained(before: dict[str, Any], obs: dict[str, Any], pace: float) -> bool:
    """Whether something else takes her health: an enemy, the water, or what an enemy left burning in her.
    Kathutet's flames took one a second for 15 seconds after rt_life_43 had killed him, and three times it was
    led back off that ground (AI-702)."""
    from vibqa.play import skills

    body = obs.get("body") or {}
    burns = max(sum(abs(e.get("magnitude") or 0.0) for e in (o.get("possessions") or {}).get("effects") or ()
                    if isinstance(e, dict) and e.get("active") and e.get("code") in BURNS)
                for o in (before, obs))  # it may have ended in between
    return bool(
        skills._hostiles(obs, QUIET) or body.get("in_water") or body.get("swimming") or body.get("underwater")
        or pace <= EVEN * burns)


def observe(session: Any, before: dict[str, Any] | None, after: dict[str, Any]) -> None:
    """Called with every new observation."""
    before = before or {}
    was, now = before.get("hp"), after.get("hp")
    if (before.get("mode") != 1 or after.get("mode") != 1 or not isinstance(was, (int, float))
            or not isinstance(now, (int, float)) or not before.get("pos") or not after.get("pos")
            or before.get("world_frame") == after.get("world_frame")):
        return  # a menu, or a second look at the same moment: the game stood still
    memory = combat_memory(session)
    if was == now:
        memory.unhurt = (str(after["cell_id"]), list(after["pos"][:3]))
    loss, full = was - now, (after.get("possessions") or {}).get("max_hp") or was
    frames = int(after.get("frames_run") or 0)  # those of the gap are among them
    pace = loss / max(1, frames) * P.SHIM_FPS
    blow = max(BLOW * full, 5.0) * max(1.0, frames / LOOK)
    if (before.get("cell_id") != after.get("cell_id") or now <= 0 or not LOSS <= loss <= blow
            or _explained(before, after, pace) or traps.within(session)):
        if (burn := memory.burn) and before.get("cell_id") == after.get("cell_id") and (
                loss < LOSS and now > 0):
            _crossed(session, burn, before["pos"], after["pos"])
        memory.burn = None
        return
    burn = memory.burn
    if not burn or not max(burn["least"], pace) / EVEN <= min(burn["most"], pace):
        cell, safe = memory.unhurt or (None, None)
        here = str(after["cell_id"])
        burn = memory.burn = {"cell": here, "safe": safe if cell == here else None, "looks": 0, "lost": 0.0,
                              "least": pace, "most": pace}
    burn.update(looks=burn["looks"] + 1, lost=burn["lost"] + loss, least=min(burn["least"], pace),
                most=max(burn["most"], pace))


def _crossed(session: Any, burn: dict[str, Any], last: list[float], out: list[float]) -> None:
    """She is out of it. Beyond the last place that hurt, seen from where she came in, she has crossed it."""
    if not burn["safe"]:
        return
    into, on = ([b - a for a, b in zip(burn["safe"], p[:3], strict=True)] for p in (last, out))
    if burn["looks"] < LOOKS or sum(a * b for a, b in zip(into, on, strict=True)) <= sum(a * a for a in into):
        return
    if not (known := _known(session, burn)):
        known = {"cell": burn["cell"], "safe": burn["safe"], "times": 0}
        combat_memory(session).hurting.append(known)
    known.update(times=0, crossed=round(burn["lost"]))


def passing(session: Any) -> bool:
    """Whether she is losing health to ground that she knows and may still cross. Standing still in it, which
    every end of a walk is, only costs more. The same goes for the area of a trap that fires at her."""
    burn = combat_memory(session).burn
    return traps.within(session) or bool(
        burn and (not burn["safe"] or _known(session, burn)) and not turn_back(session))


def burning(session: Any) -> dict[str, Any] | None:
    """The ground she stands on, when it is hurting her and she knows a place where it does not."""
    burn = combat_memory(session).burn
    return burn if burn and burn["safe"] and burn["looks"] >= LOOKS and session.cur.get("mode") == 1 else None


def _known(session: Any, burn: dict[str, Any]) -> dict[str, Any] | None:
    return next((g for g in combat_memory(session).hurting if g["cell"] == burn["cell"]
                 and math.dist(g["safe"], burn["safe"]) < SAME), None)


def turn_back(session: Any) -> dict[str, Any] | None:
    """The same, when it is time to go back."""
    if not (burn := burning(session)):
        return None
    known, full = _known(session, burn) or {"times": 0}, (session.cur.get("possessions") or {}).get("max_hp")
    times, tries = known["times"], CROSSED if "crossed" in known else TRIES
    return None if times < len(tries) and burn["lost"] < tries[times] * (full or 0.0) else burn


def _way(session: Any, burn: dict[str, Any]) -> list[list[float]]:
    """Her own way back, the newest point first, to CLEAR beyond the last place that did not hurt."""
    out: list[list[float]] = []
    passed = False
    for cell, point in reversed(combat_memory(session).trail):
        if cell != burn["cell"] or out and math.dist(point, out[-1]) > 400.0:
            break  # another place, or a jump that no walk makes
        out.append(point)
        passed = passed or math.dist(point, burn["safe"]) < 60.0
        if passed and math.dist(point, burn["safe"]) >= CLEAR:
            break
    return (out if passed else [*out, burn["safe"]])[1:] or [burn["safe"]]


def back(session: Any, burn: dict[str, Any]) -> dict[str, Any]:
    """Walk back out of it, whatever it costs on the way, and catch her breath there."""
    from vibqa.play import navguide, skills

    out = navguide._walk_points(session, None, _way(session, burn), through=True)
    if known := _known(session, burn):
        known["times"] += 1
    else:
        known = {"cell": burn["cell"], "safe": burn["safe"], "times": 1}
        combat_memory(session).hurting.append(known)
    stood = 0
    while (stood < BREATH and session.cur.get("mode") == 1 and not burning(session)
           and not skills._hostiles(session.cur, QUIET)):
        obs = session.step(P.TurnFile(session.seq, BREATH // 3, False), "breather")
        stood += int(obs.get("frames_run") or 0) or BREATH // 3
        out["steps"] += 1
    pos = session.cur.get("pos")
    over = known["times"] < len(CROSSED) and known.get("crossed")
    return {**out, "frames": out["frames"] + stood, NAME: {
        "hp_per_s": round(burn["most"]), "hp_lost": round(burn["lost"]),
        "from_here": round(math.dist(pos[:3], burn["safe"])) if pos else None},
        "hint": HINT + (OVER.format(over) if over else TWICE if known["times"] > 1 else ONCE)}
