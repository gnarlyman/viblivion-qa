"""The power she can use once a day, in the fight that is worth it (AI-480).

All three characters are Orcs, and none of them ever used Berserk. onward_try_044 died to an Ogre Chieftain
who had 31 of 220 health left. Her Strength was 57, and the game counts it up to 100 for damage: Berserk would
have made each blow 40 percent harder.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import protocol as P

DAY = 24.0  # game hours until it can be used again
LASTS = 20  # seconds an effect has to last to help through a fight
HELPS = {"Fortify Health", "Fortify Fatigue", "Shield", "Resist Normal Weapons", "Reflect Damage"}
WORTH = 150.0  # health of all enemies about: one ogre chieftain has 220, a wolf 30
NEAR = 1500.0
LOAD = 5.0  # carry weight for a point of Strength (fActorStrengthEncumbranceMult)


def _id(value: Any) -> str | None:
    return P.fmt_id(P.parse_hex_id(value))


def _strength(effect: dict[str, Any]) -> bool:
    return effect.get("effect") == "Fortify Attribute" and effect.get("attribute") == "Strength"


def _gives(spell: dict[str, Any]) -> list[dict[str, Any]]:
    return [e for e in spell.get("effects") or () if e.get("range") == "self"
            and (e.get("duration") or 0) >= LASTS and (e.get("effect") in HELPS or _strength(e))]


def ready(session: Any, sid: str) -> bool:
    """Whether a day has passed since she used it. Counted in hours played and saved with the storage state.
    What the save says is for a use from before that was counted."""
    state = getattr(session, "_stash", None)
    last = (state.get("powers") or {}).get(sid) if isinstance(state, dict) else None
    if last is not None:
        return float(state.get("hours") or 0.0) - float(last) >= DAY
    return sid not in ((getattr(session, "saved_stats", None) or {}).get("recharging_powers") or ())


def used(session: Any, sid: str) -> None:
    state = getattr(session, "_stash", None)
    if isinstance(state, dict):
        state.setdefault("powers", {})[sid] = float(state.get("hours") or 0.0)


def for_a_fight(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """The power that makes her stronger for a while and is ready, as {id, name}."""
    magic, found = getattr(session, "magic", None), []
    for item in (obs.get("possessions") or {}).get("spells") or ():
        sid = _id(item.get("id"))
        spell = magic.describe(sid) if sid and magic else {}
        if spell.get("kind") == "power" and spell.get("name") and (gives := _gives(spell)) and (
                ready(session, sid)):
            found.append((len(gives), sid, spell["name"]))
    if not found:
        return None
    _, sid, name = max(found)
    return {"id": sid, "name": name}


def worth_it(foes: list[tuple[float | None, float]], margin: float | None) -> bool:
    """`foes` as (health, distance). Enough of them to matter, or a fight that is being lost."""
    total = sum(hp for hp, dist in foes if hp is not None and dist < NEAR)
    return total >= WORTH or margin is not None and margin < 0 and total >= WORTH / 3


def on(obs: dict[str, Any], sid: str) -> bool:
    return any(isinstance(e, dict) and e.get("active") and _id(e.get("spell_id")) == sid
               for e in (obs.get("possessions") or {}).get("effects") or ())


def steady(session: Any, obs: dict[str, Any]) -> None:
    """Take the Strength of a minute out of what she can carry. She would fill the pack after the fight, and
    then stand there with more than she can move. And full health is what she can get to in what she wears:
    the Aegis of the Apocalypse takes 20 as long as it is on, and Elara healed again and again for them. A
    curse or an addiction has no source and is in the game's own number already."""
    source, magic = obs.get("possessions") or {}, getattr(session, "magic", None)
    worn = sum(abs(e.get("magnitude") or 0) for e in source.get("effects") or () if isinstance(e, dict)
               and e.get("code") == "DRHE" and e.get("active") and e.get("source_id")
               and not e.get("remaining_s"))
    if worn and isinstance(full := source.get("max_hp"), (int, float)) and full > worn:
        source["max_hp"] = full - worn
    cap = source.get("carry_capacity")
    if not magic or not isinstance(cap, (int, float)):
        return
    seen: set[str] = set()
    for effect in source.get("effects") or ():
        if not isinstance(effect, dict) or effect.get("code") != "FOAT" or not effect.get("active"):
            continue
        sid = _id(effect.get("spell_id") or effect.get("source_id"))
        if not effect.get("remaining_s") or not sid or sid in seen:
            continue
        seen.add(sid)
        cap -= LOAD * sum(e.get("magnitude") or 0 for e in (magic.describe(sid) or {}).get("effects") or ()
                          if _strength(e) and e.get("duration"))
    source["carry_capacity"] = cap
