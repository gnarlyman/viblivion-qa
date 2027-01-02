"""Drink a potion she carries, by its name or by what it does.

rt_shara_59 caught Porphyric Hemophilia in a mine full of vampires. She carried three potions against it, and
five plans in a row told her to drink one. No action could, so she lay down to sleep with it and woke up a
vampire (AI-743). Healing potions belong to `heal`.

An ingredient she eats, when it is asked for by name. A membrane before Dunroot Burrow opens only for somebody
who has eaten Felldew, and Veyra walked into it four times with two of them in her pack (AI-947)."""

from __future__ import annotations

import re
from typing import Any

from vibqa.play import protocol as P

CURE = "Cure Disease"
UNSEEN = "Invisibility"
BLURRED = "Chameleon"
UNSEEN_ENDS = ("It ends as soon as you open a door, strike, cast, or take or use anything. So walk or run "
               "from here, and do nothing else until you are away from them.")
HEMOPHILIA = 0x3DB3D  # Porphyric Hemophilia
SLEEPLESS = ("You have Porphyric Hemophilia. After three midnights with it, counted together with every "
             "earlier time you had it, the next sleep makes you a vampire. Be cured before you sleep")
_FILL = frozenset("a an any of one some the her my your carried brewed potion potions for against".split())
SETTLES = 8  # quarters of a second until the list of effects has changed
LATE = 20.0  # game hour: another midnight with the disease is near


def _words(text: Any) -> set[str]:
    return set(re.findall(r"[a-z]+", str(text or "").casefold())) - _FILL


def carried(obs: dict[str, Any], catalog: Any) -> list[dict[str, Any]]:
    """Her potions that do no harm."""
    out = []
    for item in ((obs.get("possessions") or {}).get("items") or ()) if catalog is not None else ():
        count = item.get("count")
        if item.get("ft") != 40 or type(count) is not int or count < 1:
            continue
        info = catalog.describe(P.fmt_id(P.parse_hex_id(item.get("id"))) or "") or {}
        effects = info.get("effects") or []
        if info.get("name") and info.get("kind", "potion") == "potion" and effects and not any(
                e.get("hostile") or e.get("detrimental") or e.get("range") != "self" for e in effects):
            out.append({"id": item["id"], "name": info["name"], "count": count,
                        "effects": [str(e.get("effect")) for e in effects]})
    return out


def _by_its_name(obs: dict[str, Any], catalog: Any, want: set[str]) -> dict[str, Any] | None:
    """The potion of this very name whose effects nobody can read: a script does what it does. A quest hands
    one out and waits until it is drunk, and Elara was told that she had no Hist Sap."""
    for item in ((obs.get("possessions") or {}).get("items") or ()) if want and catalog is not None else ():
        count = item.get("count")
        if item.get("ft") != 40 or type(count) is not int or count < 1:
            continue
        info = catalog.describe(P.fmt_id(P.parse_hex_id(item.get("id"))) or "") or {}
        if info.get("kind") == "potion" and not info.get("effects") and _words(info.get("name")) == want:
            return {"id": item["id"], "name": info["name"], "count": count, "effects": []}
    return None


def _to_eat(obs: dict[str, Any], catalog: Any, want: set[str]) -> dict[str, Any] | None:
    """The ingredient of this very name, or one that cures. Whoever eats one gets its first effect and no
    other (`MagicCaster` stops there), whatever harm the rest would do in a potion."""
    cures = {name for name, _ in eaten_cures(catalog)}
    for item in ((obs.get("possessions") or {}).get("items") or ()) if want and catalog is not None else ():
        count = item.get("count")
        if item.get("ft") != 25 or type(count) is not int or count < 1:
            continue
        name = (catalog.describe(P.fmt_id(P.parse_hex_id(item.get("id"))) or "") or {}).get("name")
        if name and (_words(name) == want or name in cures and want == _words(CURE)):
            return {"id": item["id"], "name": name, "count": count, "eaten": True,
                    "effects": [CURE] if name in cures else []}
    return None


def eaten_cures(catalog: Any) -> list[tuple[str, list[str]]]:
    """The ingredients that cure a disease when eaten, each with the plants that bear it."""
    return [(name, plants) for name, effects, plants in (getattr(catalog, "ingredients", None) or {}).values()
            if effects and effects[0].get("effect") == CURE]


def find(obs: dict[str, Any], catalog: Any, query: Any) -> dict[str, Any] | None:
    """The potion somebody means by "Cure Disease", "water-breathing potion" or "Weak Potion of the Sea", or
    the ingredient of that name."""
    want = _words(query)
    fits = [p for p in carried(obs, catalog) if want and want <= _words(p["name"]).union(
        *(_words(e) for e in p["effects"]))]
    return min(fits, key=lambda p: (_words(p["name"]) != want, len(p["effects"]), -p["count"]),
               default=None) or _by_its_name(obs, catalog, want) or _to_eat(obs, catalog, want)


def infected(obs: dict[str, Any]) -> bool:
    """Whether she has the disease that ends in vampirism."""
    return any(isinstance(e, dict) and e.get("active") and P.parse_hex_id(e.get("spell_id")) == HEMOPHILIA
               for e in (obs.get("possessions") or {}).get("effects") or ())


def cure_due(session: Any, obs: dict[str, Any]) -> bool:
    """Ill, with a cure in her pack, and out of the place where she would catch it again at once."""
    from vibqa.play import care, loot, preparation, skills

    hour = obs.get("game_hour")
    if (obs.get("mode") != 1 or not preparation.diseases(session, obs) or skills._hostiles(
            obs, skills.HOSTILE_NEAR) or not find(obs, getattr(session, "magic", None), CURE)):
        return False
    if P.is_interior(obs) is False:
        return True
    if infected(obs) and isinstance(hour, (int, float)) and hour >= LATE:
        return True
    where = getattr(getattr(session, "world", None), "location_label", None)
    here = str(where(obs.get("cell_id"), obs.get("pos"))) if where else ""
    if "Chapel" in here and not care.next_blessing(session) and not care.turned_away(session):
        return False  # the altar does it for nothing
    return bool(loot._indoors_in_town(session))


def drink(session: Any, query: str) -> dict[str, Any]:
    from vibqa.play import care, combat_magic, preparation
    from vibqa.play.magic import _key

    out: dict[str, Any] = {"steps": 0, "frames": 0}
    magic = getattr(session, "magic", None)
    chosen = find(session.cur, magic, query)
    if chosen is None:
        names = sorted({p["name"] for p in carried(session.cur, magic)})
        return {**out, "outcome": "not_carried", "hint": (
            f"You carry no potion for \"{query}\" and no ingredient of that name. ") + (
            f"Yours: {', '.join(names[:12])}." if names else "You carry none at all.")}
    if chosen["effects"] == [CURE] and not preparation.diseases(session, session.cur):
        return {**out, "outcome": "not_needed", "hint": "You have no disease. Keep the potion."}
    if set(chosen["effects"]) == {"Restore Health"} and not care.health_potion_allowed(session):
        return {**out, "outcome": "not_needed", "hint": care.MUTE if combat_magic.silenced(session.cur) else (
            "Healing potions are a last resort. Use heal: it casts first and drinks if it must.")}
    name, eaten = _key(chosen["name"]), chosen.get("eaten")
    alike = any(_key(p["name"]) == name and p["id"] != chosen["id"] for p in carried(session.cur, magic))

    def fits(row: dict[str, Any]) -> bool:
        kind = "Ingredients" if eaten else "Potions"
        return row.get("category") == kind and _key(row["label"]) == name and (
            not alike or ((row.get("stats") or {}).get("count") or 1) == chosen["count"])

    def stock() -> int:
        return next((item["count"] for item in session.cur["possessions"]["items"]
                     if item["id"] == chosen["id"]), 0)

    drunk, out["steps"], out["frames"] = combat_magic.drink(
        session, query, fits=fits, stock=stock, names={name})
    if not drunk:
        return {**out, "outcome": "not_drunk", "potion": chosen["name"]}
    out.update(outcome="drunk", potion=chosen["name"], left=stock(), effects=chosen["effects"])
    if UNSEEN in chosen["effects"]:
        out["hint"] = UNSEEN_ENDS
    if CURE in chosen["effects"]:
        for _ in range(SETTLES):
            if not preparation.diseases(session, session.cur):
                break
            sample = session.step(P.compile_action({"type": "wait", "ms": 250}, session.seq), "drink_works")
            out["steps"] += 1
            out["frames"] += sample.get("frames_run", 0)
        out["diseases"] = preparation.diseases(session, session.cur)
    return out
