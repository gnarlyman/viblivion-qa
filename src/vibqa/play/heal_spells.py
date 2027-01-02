"""Which better self-heal she could learn, and from whom.

All six careers healed 25 points a cast at levels 22 to 40, with Restoration 65 to 100 and 12,000 gold and
more: one spell of the Cheydinhal Mages Guild was the only one that any rule knew. batch1_good_238 died with
full magicka, and each blow took what a cast gave. The game's own lists say what the mages teach."""

from __future__ import annotations

from typing import Any, NamedTuple

from vibqa.play import belongings, care, market, readiness
from vibqa.play.combat.healing import base_cost, ease
from vibqa.play.ui.memory import ui_memory

WORTH = 1.5  # times what she gives herself now, or it is not worth the gold
POOL = 0.7  # of her magicka, the most for one cast
GOLD = 5.1  # for each point of magicka at no skill: Heal Major Wounds, 61.6 of them, cost 311
PURSE = 0.4  # of her gold, the most for a spell that is planned
MOST = 0.6  # and the most when the shop has named its price


class Lesson(NamedTuple):
    gain: float  # health a cast
    name: str
    price: float  # about so much
    teachers: frozenset[str]


def plain(name: str) -> str:
    """The game writes "Heal Legen~dary Wounds": a place where the word may be broken."""
    return name.replace("~", "")


def lessons(session: Any) -> list[Lesson]:
    """The self-heals that somebody teaches, that she can cast and pay, and that are well above hers. The best
    comes first. Empty while her own spells are not read."""
    obs, magic = getattr(session, "cur", None) or {}, getattr(session, "magic", None)
    pack = obs.get("possessions") or {}
    now = readiness._spells(session, obs)
    providers = getattr(getattr(session, "world", None), "providers", None) or {}
    pool, gold = pack.get("max_mp"), belongings.gold_count(pack)
    if now is None or not providers or not isinstance(pool, (int, float)) or not gold:
        return []
    skill = readiness._live_skills(session).get("Restoration") or 0
    who: dict[str, set[str]] = {}
    for ref, row in providers.items():
        for spell in row.get("spells") or ():
            if spell.get("effects") == ["Restore Health"] and spell.get("base_min_skill", 101) <= skill:
                who.setdefault(spell["name"], set()).add(ref)
    out = []
    for name, refs in who.items():
        effects = magic.spell(name)
        gain, cost = care.heals_for({"effects": effects}), base_cost(effects)
        if (care.restores_health(effects) and gain >= WORTH * now[0] and cost * ease(skill) <= POOL * pool
                and cost * GOLD <= PURSE * gold):
            out.append(Lesson(gain, name, cost * GOLD, frozenset(refs)))
    return sorted(out, key=lambda row: (-row.gain, row.price))


def from_them(session: Any, ref: str | None) -> list[str]:
    """What to buy from the person she talks to: the best that they teach."""
    return [row.name for row in lessons(session) if ref in row.teachers][:1]


def _way(session: Any) -> tuple[Lesson, tuple[str, str, str]] | None:
    """The best one that somebody within reach teaches, and the nearest of them as `market._open_shop` tells.
    Kept for an hour of the game."""
    if not (rows := lessons(session)):
        return None
    key = int((session.cur or {}).get("game_hour") or 0), *(row.name for row in rows)
    kept = ui_memory(session).heal_shop
    if kept is None or kept[0] != key:
        found = next(((row.name, shop) for row in rows
                      if (shop := market._open_shop(session, set(row.teachers)))), None)
        kept = ui_memory(session).heal_shop = key, found
    return next(((row, kept[1][1]) for row in rows if kept[1] and row.name == kept[1][0]), None)


def nearest(session: Any) -> str | None:
    """Who to go to for it."""
    return way[1][0] if (way := _way(session)) else None


def advice(session: Any) -> str:
    """What it gives and who teaches it, for the plan."""
    if not (way := _way(session)):
        return ""
    best, shop = way
    return (f"Learn {plain(best.name)}: {best.gain:.0f} health a cast, for about {best.price:.0f} gold. "
            f"Ask {market._shop_text(*shop)}: one talk buys it. It pays in every fight after it, so do it "
            "before the next hard one.")
