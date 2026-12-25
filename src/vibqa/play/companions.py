"""Somebody who goes with her (AI-511).

shara_after_068 let Dar-Ma out of her cell in Hackdirt. Dar-Ma followed her through a trapdoor into the inn,
two of the Brethren behind them, with 95 and 88 health against her 277. An enemy after somebody else did not
count as hers, so she went on to the street door and out. A follower in a fight does not come along: Dar-Ma
was 900 units behind, at 44 percent, and died.

The game keeps a list of who follows the player, and the shim tells it (`follows`). Whoever is after one of
them counts as her enemy, her walk stops once to say so, and no door is taken by itself while they fight.
"""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import protocol as P

ATTACKED = "companion_attacked"
KEPT = 1800  # frames a follower who fights still counts: the game may take them off its list for that long
CONJURED = 0xFF000000  # references made in play. A summoned creature is one, and no loss
LOW = 50  # percent of their health at which she is told once more
STAYS = ("In a fight they do not come along. If you go on or take a door now, they stay behind and can die. "
         "Attack what attacks them.")
COMES = "They follow you, also through doors."


def _ref(row: dict[str, Any]) -> int | None:
    return P.parse_hex_id(row.get("ref"))


def _people(obs: dict[str, Any]) -> list[dict[str, Any]]:
    return [r for r in obs.get("nearby") or ()
            if r.get("ft") in (35, 36) and _ref(r) not in (None, P.PLAYER_REF)]


def observe(session: Any, obs: dict[str, Any]) -> set[int]:
    """Who goes with her now. Called on every game step."""
    known = session.__dict__.setdefault("_companions", {})
    now, here = obs.get("world_frame"), set()
    for row in _people(obs):
        ref = _ref(row)
        if row.get("dead") or row.get("hostile") == 1 or ref >= CONJURED:
            known.pop(ref, None)
        elif row.get("follows"):
            known[ref] = now
        elif ref in known and not ("after" in row and isinstance(now, int) and isinstance(known[ref], int)
                                   and 0 <= now - known[ref] <= KEPT):
            known.pop(ref)
        if ref in known:
            here.add(ref)
    return here


def attackers(session: Any, obs: dict[str, Any]) -> dict[int, list[str]]:
    """For each one who goes with her, those that are after them. The game need not call them her enemies yet:
    two of the four behind Dar-Ma were not."""
    with_her = session.__dict__.get("_companions") or {}
    out: dict[int, list[str]] = {}
    for row in _people(obs) if with_her else ():
        whom = P.parse_hex_id(row.get("after"))
        if whom in with_her and not row.get("dead") and _ref(row) not in with_her:
            out.setdefault(whom, []).append(P.fmt_id(_ref(row)))
    return out


def fighting(session: Any, obs: dict[str, Any]) -> bool:
    """Whether somebody would stay behind if she took a door now."""
    with_her = session.__dict__.get("_companions") or {}
    return bool(with_her) and (bool(attackers(session, obs)) or any(
        _ref(row) in with_her and "after" in row and not row.get("dead") for row in _people(obs)))


def _percent(row: dict[str, Any]) -> int | None:
    hp, full = row.get("hp"), row.get("hp_base")
    return round(100 * max(0.0, hp) / full) if hp is not None and full else None


def heed(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """Asked at each step of a walk: is one of them attacked? Told once for each enemy, and at half health."""
    news = []
    told = session.__dict__.setdefault("_companions_told", set())
    rows = {_ref(r): r for r in _people(obs)}
    for ref, foes in attackers(session, obs).items():
        share = _percent(rows.get(ref) or {})
        facts = {(ref, foe) for foe in foes}
        if share is not None and share < LOW:
            facts.add((ref, "low"))
        if facts - told:
            told |= facts
            news.append({**_brief(session, obs, rows[ref]), "attacked_by": foes} if ref in rows else {
                "ref": P.fmt_id(ref), "attacked_by": foes})
    return {"outcome": ATTACKED, "who": news, "hint": STAYS} if news else None


def _brief(session: Any, obs: dict[str, Any], row: dict[str, Any]) -> dict[str, Any]:
    name = session.name_of(P.fmt_id(_ref(row)), P.fmt_id(P.parse_hex_id(row.get("base"))))
    out = {"ref": P.fmt_id(_ref(row)), "name": name, "health_pct": _percent(row)}
    if obs.get("pos") and row.get("pos"):
        out["dist"] = round(math.dist(obs["pos"][:3], row["pos"][:3]))
    return {k: v for k, v in out.items() if v is not None}


def view(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """What she is told about them at every decision."""
    with_her = session.__dict__.get("_companions") or {}
    rows = [r for r in _people(obs) if _ref(r) in with_her and not r.get("dead")] if with_her else []
    if not rows:
        return None
    foes = attackers(session, obs)
    return {"who": [{**_brief(session, obs, r), **({"attacked_by": foes[_ref(r)]} if _ref(r) in foes else {})}
                    for r in rows],
            "note": STAYS if fighting(session, obs) else COMES}
