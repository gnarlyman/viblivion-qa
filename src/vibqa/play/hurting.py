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
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P

LOOKS = 2  # in a row with a loss, before it is called the ground
LOSS = 0.4  # health in one look: less is rounding
BLOW = 0.12  # share of full health in one look: more is a blow, from a trap or a fall
EVEN = 3.0  # times the smallest loss a second that the largest may be: two darts are not alike
QUIET = 2500.0  # units without an enemy who could have done it
CLEAR = 150.0  # units she goes back beyond the last place that did not hurt
SAME = 600.0  # units between two edges of the same ground
TRIES = (0.1, 0.25)  # shares of full health that the first and the second way into it may cost
BREATH = 270  # frames she stands still once she is out: within four seconds of a loss no rest is allowed
NAME = "ground_hurts"
WHY = "this ground hurts: back to where it did not"
ONCE = "If it is a narrow strip and you are fit, ask again: you go on into it for a quarter of your health."
TWICE = "You have tried it twice. Going in again only costs health."
HINT = ("The ground ahead hurts whoever stands on it. No enemy does it. You are back where it does not. "
        "A barrier or a trap like this usually stays until something has happened. Read what your journal "
        "says of this place, and rest or wait here, not in there. ")


def _explained(obs: dict[str, Any]) -> bool:
    """Whether something else takes her health: an enemy, the water, or an effect on herself."""
    from vibqa.play import skills

    body = obs.get("body") or {}
    return bool(
        skills._hostiles(obs, QUIET) or body.get("in_water") or body.get("swimming") or body.get("underwater")
        or any(e.get("active") and e.get("harmful")
               for e in (obs.get("possessions") or {}).get("effects") or () if isinstance(e, dict)))


def observe(session: Any, before: dict[str, Any] | None, after: dict[str, Any]) -> None:
    """Called with every new observation."""
    before = before or {}
    was, now = before.get("hp"), after.get("hp")
    if (before.get("mode") != 1 or after.get("mode") != 1 or not isinstance(was, (int, float))
            or not isinstance(now, (int, float)) or not before.get("pos") or not after.get("pos")):
        return  # a menu: the game stands still
    loss, full = was - now, (after.get("possessions") or {}).get("max_hp") or was
    if (before.get("cell_id") != after.get("cell_id") or now <= 0 or not LOSS <= loss <= max(BLOW * full, 5.0)
            or _explained(after)):
        session._burn = None
        return
    frames = int(after.get("frames_run") or 0) + int(after.get("gap_frames") or 0)
    pace = loss / max(1, frames) * P.SHIM_FPS
    burn = session.__dict__.get("_burn")
    if not burn or not max(burn["least"], pace) / EVEN <= min(burn["most"], pace):
        burn = session._burn = {"cell": str(after["cell_id"]), "safe": list(before["pos"][:3]), "looks": 0,
                                "lost": 0.0, "least": pace, "most": pace}
    burn.update(looks=burn["looks"] + 1, lost=burn["lost"] + loss, least=min(burn["least"], pace),
                most=max(burn["most"], pace))


def burning(session: Any) -> dict[str, Any] | None:
    """The ground she stands on, when it is hurting her."""
    burn = session.__dict__.get("_burn")
    return burn if burn and burn["looks"] >= LOOKS and session.cur.get("mode") == 1 else None


def _known(session: Any, burn: dict[str, Any]) -> dict[str, Any] | None:
    return next((g for g in session.__dict__.get("_hurting") or () if g["cell"] == burn["cell"]
                 and math.dist(g["safe"], burn["safe"]) < SAME), None)


def turn_back(session: Any) -> dict[str, Any] | None:
    """The same, when it is time to go back."""
    if not (burn := burning(session)):
        return None
    times, full = (_known(session, burn) or {"times": 0})["times"], (
        session.cur.get("possessions") or {}).get("max_hp")
    return None if times < len(TRIES) and burn["lost"] < TRIES[times] * (full or 0.0) else burn


def _way(session: Any, burn: dict[str, Any]) -> list[list[float]]:
    """Her own way back, the newest point first, to CLEAR beyond the last place that did not hurt."""
    out: list[list[float]] = []
    passed = False
    for cell, point in reversed(session.__dict__.get("_trail") or ()):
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
        session.__dict__.setdefault("_hurting", []).append(known)
    stood = 0
    while (stood < BREATH and session.cur.get("mode") == 1 and not burning(session)
           and not skills._hostiles(session.cur, QUIET)):
        obs = session.step(P.TurnFile(session.seq, BREATH // 3, False), "breather")
        stood += int(obs.get("frames_run") or 0) or BREATH // 3
        out["steps"] += 1
    pos = session.cur.get("pos")
    return {**out, "frames": out["frames"] + stood, NAME: {
        "hp_per_s": round(burn["most"]), "hp_lost": round(burn["lost"]),
        "from_here": round(math.dist(pos[:3], burn["safe"])) if pos else None},
        "hint": HINT + (TWICE if known["times"] > 1 else ONCE)}
