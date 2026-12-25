"""Air under water (AI-493).

The Test of Courage is a flooded shaft 4,700 deep, with a potion of water breathing in a chest at its top.
onward_try_054 took the potion and dived. At a third of its air the walk ended, 870 from the hatch at the
bottom and 3,800 below the surface. It opened its pack, closed it again and swam up. The air was gone after
480 of them, and from there every walk was broken off after a few steps, because drowning takes health.

So before a walk ends for want of air, she uses what lets her breathe: a potion first, for the pack stops the
game, else a spell she knows. A walk that is nearly there goes on. And the loss of health to drowning ends no
walk: standing still costs more.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import protocol as P

EFFECT, CODE = "Water Breathing", "WABR"
PACE = 60.0  # units a second that a swimmer covers, upwards (onward_try_054: 480 in 8 s)
SPARE = 3.0  # seconds of air to have left at the goal
CASTS = 2


def drowning(obs: dict[str, Any]) -> bool:
    body = obs.get("body")
    air = body.get("breath") if isinstance(body, dict) and body.get("underwater") == 1 else None
    return isinstance(air, (int, float)) and 0 <= air <= 0.05


def _gives(info: dict[str, Any] | None, kind: str) -> bool:
    effects = (info or {}).get("effects") or []
    return bool((info or {}).get("name")) and info.get("kind", kind) == kind and any(
        e.get("effect") == EFFECT for e in effects) and all(
        e.get("range") == "self" and e.get("hostile") is False for e in effects)


def _working(obs: dict[str, Any]) -> bool:
    return any(isinstance(e, dict) and e.get("active") and e.get("code") == CODE
               for e in (obs.get("possessions") or {}).get("effects") or ())


def _rows(session: Any, field: str, kind: str) -> list[tuple[str, int]]:
    """(name, count) of the potions or spells she has for it."""
    magic, book = getattr(session, "magic", None), (session.cur.get("possessions") or {})
    out = []
    for row in (book.get(field) or ()) if magic is not None else ():
        info = magic.describe(P.fmt_id(P.parse_hex_id(row.get("id"))) or "")
        if _gives(info, kind) and (kind == "spell" or row.get("ft") == 40 and (row.get("count") or 0) > 0):
            out.append((info["name"], row.get("count") or 1))
    return out


def fetch(session: Any) -> bool:
    """Drink or cast what lets her breathe under water. Whether it works now."""
    from vibqa.play import combat_magic
    from vibqa.play.magic import _key

    if _working(session.cur):
        return True
    if names := {_key(name) for name, _ in _rows(session, "items", "potion")}:
        combat_magic.drink(
            session, EFFECT, stock=lambda: sum(n for _, n in _rows(session, "items", "potion")),
            fits=lambda r: r.get("category") == "Potions" and _key(r["label"]) in names)
        if _working(session.cur):
            return True
    for name, _ in _rows(session, "spells", "spell")[:1]:
        if session.cur.get("mode") != 1 or not combat_magic.select(session, name)[0]:
            return False
        for _ in range(CASTS):
            session.step(P.compile_action({"type": "press", "key": "cast"}, session.seq), "breath_cast")
            session.step(P.TurnFile(session.seq, P.SHIM_FPS, False), "breath_cast_end")
            if session.cur.get("mode") != 1 or _working(session.cur):
                break
    return _working(session.cur)


def ends(session: Any, obs: dict[str, Any], share: float | None = None, *, left: float | None = None) -> bool:
    """Whether a walk has to end because less than `share` percent of her air is left. `left`: how far she
    still has to go."""
    from vibqa.play import skills

    now = skills._breath_pct(obs)
    if now is None or now >= (skills.LOW_BREATH_PCT if share is None else share):
        return False
    if getattr(session, "new_game", False) and fetch(session):
        return False
    air = (obs.get("body") or {}).get("breath") or 0.0
    return left is None or left / PACE + SPARE > air
