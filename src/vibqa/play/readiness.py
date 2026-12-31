"""Is this character ready for Kvatch, and what is missing (AI-364)?

Everything here is read from the live inventory sample or the last save, never from what the model says it
has. A value nobody has read stays unknown (`have` None) and does not count as met.

The targets come from the character that closed the gate in groups 16-23 (level 8: 176 health, Restoration 49,
Blade 46, Heavy Armor 50, full steel, 20 repair hammers), plus the potions and the stronger heal it lacked.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import combat_magic, kit, leveling
from vibqa.play import protocol as P

SKILLS = {"Restoration": 49, "Blade": 46, "Heavy Armor": 50}
HEALTH = 176
HEALTH_STEP = 18  # about a level's worth
POTIONS = 20
POTION_HEALTH = 600
HAMMERS = 10
SPARE_WEIGHT = 100  # a Caitiff's Drain Strength takes 100 carry capacity for 10 s (AI-363 Part J)
HAMMER_PRICE = 18  # about, in gold
LIFE_WEIGHT = 50  # room for a find or two, once the siege is over
# A few hammers do for one cave. onward_try_036 was on its way to the Mythic Dawn's shrine with 96 of 100, all
# but the tenth hammer. It read that it was not ready for a hard fight, and left for a painting (AI-431).
LIFE_HAMMERS = 3
LIFE_POTIONS = 10
LIFE_POTION_HEALTH = 400
PLENTY_POTIONS = 25
PLENTY_POTION_HEALTH = 1000
CONDITION = 85  # percent of a piece's full health
# The least base armor rating a slot's piece needs: steel's. Iron falls short, dwarven and better pass.
ARMOR = {"torso": 11.25, "legs": 6.75, "feet": 4.5, "hands": 4.5, "head": 4.5, "shield": 13.5}
LIGHT = {"torso": 7.5, "legs": 4.0, "feet": 3.0, "hands": 3.0, "head": 3.0, "shield": 7.5}  # chainmail's
BLADE_RATING = 9.3  # a Steel Shortsword's
HEAL_PER_CAST = 25  # Heal Major Wounds 000A9822, Restoration 25. The gate runs healed about 7 a cast
HAMMER = 0x0C

# How much of the score each part is worth. What kept the gate runs alive weighs most.
WEIGHTS = {"health": 15, "skills": 15, "gear": 20, "condition": 5, "potions": 20, "hammers": 5,
           "weight": 5, "heal_spell": 10, "shield_spell": 5}


def skills(session: Any) -> dict[str, int]:
    """The ranks to reach, in the armor and with the weapon that are hers."""
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Restoration")
    done = {"Restoration"} if leveling.heals_enough(session, rank) else set()
    return {{"Blade": kit.weapon(session), "Heavy Armor": kit.armor(session)}.get(n, n): t
            for n, t in SKILLS.items() if n not in done}


def health_needed(session: Any) -> int:
    """The health to reach. More after a part of the story was set aside for killing her (career.settle)."""
    from vibqa.play import prospects

    career = getattr(getattr(session, "opt", None), "career", None) or {}
    bar = career.get("bar") or 0
    base = HEALTH + HEALTH_STEP * bar
    if bar > 0 and (losses := career.get("losses")):
        return max(base, prospects.loss_bar_health(session, losses))
    return base


def _items(obs: dict[str, Any]) -> list[dict[str, Any]] | None:
    source = obs.get("possessions") or {}
    items = source.get("items")
    return items if source.get("items_complete") is True and isinstance(items, list) else None


def items_read(obs: dict[str, Any]) -> bool:
    """Whether a complete live inventory snapshot has been read on `obs`."""
    return _items(obs) is not None


def _fid(item: dict[str, Any]) -> str:
    return P.fmt_id(P.parse_hex_id(item.get("id"))) or ""


def _n(item: dict[str, Any]) -> int:
    return item["count"] if type(item.get("count")) is int and item["count"] > 0 else 0


def gear(session: Any, obs: dict[str, Any]) -> dict[str, dict[str, Any]] | None:
    """The best suited piece worn in each slot: {slot: {name, ok}}. None when the inventory is unread."""
    items, catalog = _items(obs), getattr(session, "apparel", None)
    if items is None or catalog is None:
        return None
    worn: dict[str, dict[str, Any]] = {}
    least = ARMOR if kit.armor(session) == "Heavy Armor" else LIGHT
    for item in items:
        if item.get("equipped") is not True or not _n(item):
            continue
        fid = _fid(item)
        if piece := catalog.by_id.get(fid):
            for slot in piece.slots():
                slot = "head" if slot == "hair" else slot
                if slot in ARMOR:
                    worn[slot] = {"id": fid, "name": piece.name,
                                  "ok": kit.suits(session, piece) and piece.base >= least[slot]}
        elif weapon := catalog.weapons.get(fid):
            worn["weapon"] = {"id": fid, "name": weapon.name, "ok": weapon.skill == kit.weapon(session)
                              and not weapon.two_handed and weapon.rating >= BLADE_RATING}
    return worn


def _condition(session: Any, worn: dict[str, dict[str, Any]]) -> int | None:
    """The worst condition, in percent, of what is worn, from the last save. None when no piece was read."""
    saved = getattr(session, "saved_wear", None) or {}
    durability = getattr(getattr(session, "training", None), "durability", None) or {}
    seen = [int(100 * saved[p["id"]] / durability[p["id"]][2]) for p in worn.values()
            if p["id"] in saved and p["id"] in durability and durability[p["id"]][2]]
    whole = getattr(session, "saved_whole", None) or ()
    seen += [100 for p in worn.values() if p["id"] in whole and p["id"] not in saved
             and (durability.get(p["id"]) or (0, 0, 0))[2]]
    return min(seen, default=None)


def brews(session: Any, obs: dict[str, Any]) -> tuple[int, int]:
    """Home-brewed healing potions carried, and the health they restore in all. A bought or looted potion has
    a master-file ID; one the character made has an FF one."""
    made = [p for p in combat_magic.healing_potions(session, obs)
            if (P.parse_hex_id(p["id"]) or 0) >> 24 == 0xFF]
    return sum(p["count"] for p in made), round(sum(p["count"] * p["total"] for p in made))


def healing_stock(session: Any, obs: dict[str, Any]) -> tuple[int, int]:
    """All self-healing potions carried (brewed, bought or looted), and the total health they restore."""
    bottles = combat_magic.healing_potions(session, obs)
    return sum(p["count"] for p in bottles), round(sum(p["count"] * p["total"] for p in bottles))


def potions_plenty(session: Any, obs: dict[str, Any] | None = None) -> bool:
    """Whether healing-potion reserves are full enough that dedicated foraging is pure waste (AI-1087)."""
    cur = obs if isinstance(obs, dict) else (getattr(session, "cur", None) or {})
    if _items(cur) is None:
        return False
    if own_life(session):
        count, health = healing_stock(session, cur)
        return count >= POTIONS or (count >= LIFE_POTIONS and health >= PLENTY_POTION_HEALTH)
    count, health = brews(session, cur)
    return count >= PLENTY_POTIONS and health >= PLENTY_POTION_HEALTH


def _live_skills(session: Any) -> dict[str, Any]:
    """Saved skill ranks plus live unsaved gains announced since the last save."""
    saved = getattr(session, "saved_stats", None) or {}
    if leveling.readable(saved):
        return (leveling.current(session) or {}).get("skills") or {}
    ranks = dict(saved.get("skills") or {})
    for skill in getattr(session, "_unsaved_gains", None) or ():
        if isinstance(ranks.get(skill), (int, float)):
            ranks[skill] = min(leveling.CAP, ranks[skill] + 1)
    return ranks


def _spells(session: Any, obs: dict[str, Any]) -> tuple[float, bool] | None:
    """The most health one known self heal restores, and whether a shield spell is known. None when unread.
    A spell above the current school rank (including unsaved gains) does not count."""
    source, magic = obs.get("possessions") or {}, getattr(session, "magic", None)
    if source.get("spells_complete") is not True or magic is None:
        return None
    ranks = _live_skills(session)
    needs = getattr(getattr(session, "training", None), "spell_min_skill", None) or {}
    schools = getattr(getattr(session, "training", None), "schools", None) or {}
    heal, shield = 0.0, False
    for row in source.get("spells") or ():
        fid = P.fmt_id(P.parse_hex_id(row.get("id"))) or ""
        info = magic.describe(fid)
        if info.get("kind") != "spell":
            continue
        effects = info.get("effects") or ()
        if any(ranks.get(schools.get(e.get("code")), 100) < needs.get(fid, 0) for e in effects):
            continue  # its school rank is still too low to cast it
        for e in effects:
            if e.get("range") != "self" or e.get("hostile") or e.get("detrimental"):
                continue
            if e.get("effect") == "Restore Health":
                heal = max(heal, e.get("magnitude", 0) * max(1, e.get("duration") or 0))
            elif e.get("code") == "SHLD":
                shield = True
    return heal, shield


def _row(have: Any, target: Any, *, met: bool | None = None, share: float | None = None,
         **extra: Any) -> dict[str, Any]:
    known = have is not None
    if met is None:
        met = known and have >= target
    if share is None:
        share = min(1.0, max(0.0, have / target)) if known and target else 0.0
    share = 1.0 if met else min(share, 0.99)
    return {"have": have, "target": target, "met": bool(met), "share": share, **extra}


def own_life(session: Any) -> bool:
    """The siege is over, and what she prepares for is the quests she has."""
    return getattr(getattr(session, "opt", None), "goal", None) == "own_life"


def spare_weight(session: Any) -> int:
    """How much she should still be able to carry. In her own life the tools stay in the pack: shara_after_018
    crossed the province twice to put away what the next brew needs."""
    return LIFE_WEIGHT if own_life(session) else SPARE_WEIGHT


def report(session: Any, obs: dict[str, Any]) -> dict[str, Any]:
    """Every requirement with what the game shows for it. `ready` needs all of them."""
    source = obs.get("possessions") or {}
    items = _items(obs)
    ranks = (getattr(session, "saved_stats", None) or {}).get("skills") or {}
    out: dict[str, dict[str, Any]] = {"health": _row(source.get("max_hp"), health_needed(session))}

    asked = skills(session)
    have = {name: ranks.get(name) for name in asked}
    short = {n: f"{have[n] if have[n] is not None else '?'}/{t}" for n, t in asked.items()
             if have[n] is None or have[n] < t}
    out["skills"] = _row(have, asked, met=not short, missing=short,
                         share=sum(min(1.0, (have[n] or 0) / t) for n, t in asked.items()) / len(asked))

    worn = gear(session, obs)
    slots = (*ARMOR, "weapon")
    bad = {s: (worn or {}).get(s, {}).get("name", "empty") for s in slots
           if not (worn or {}).get(s, {}).get("ok")}
    out["gear"] = _row(None if worn is None else len(slots) - len(bad), len(slots),
                       missing=bad if worn is not None else {})
    out["condition"] = _row(_condition(session, worn or {}), CONDITION)

    picker = healing_stock if own_life(session) else brews
    count, health = picker(session, obs) if items is not None else (None, None)
    known = count is not None
    out["potions"] = _row(
        {"count": count, "health": health} if known else None, {"count": POTIONS, "health": POTION_HEALTH},
        met=known and count >= POTIONS and health >= POTION_HEALTH,
        share=min(count / POTIONS, health / POTION_HEALTH) if known else 0.0)
    out["hammers"] = _row(
        sum(_n(i) for i in items if P.parse_hex_id(i.get("id")) == HAMMER) if items is not None else None,
        HAMMERS)
    weight, cap = source.get("carry_weight"), source.get("carry_capacity")
    spare = int(cap - weight) if all(isinstance(v, (int, float)) for v in (weight, cap)) else None
    out["weight"] = _row(spare, spare_weight(session))
    spells = _spells(session, obs)
    out["heal_spell"] = _row(spells[0] if spells else None, HEAL_PER_CAST)
    out["shield_spell"] = _row(spells[1] if spells else None, True, met=bool(spells and spells[1]), share=0.0)

    score = sum(WEIGHTS[k] * r["share"] for k, r in out.items()) / sum(WEIGHTS.values())
    # Room for finds is no part of being ready for a fight, and neither is a whole stock of hammers or brews.
    enough = {"weight"} if own_life(session) else set()
    if enough and (out["hammers"]["have"] or 0) >= LIFE_HAMMERS:
        enough.add("hammers")
    if enough and known and count >= LIFE_POTIONS and health >= LIFE_POTION_HEALTH:
        enough.add("potions")
    ready = all(r["met"] for k, r in out.items() if k not in enough)
    return {"ready": ready, "score": 100 if ready else min(99, int(100 * score)), "needs": out}


def gaps(rep: dict[str, Any]) -> list[str]:
    """Unmet requirements, the one worth most to the score first."""
    unmet = {k: WEIGHTS[k] * (1.0 - r["share"]) for k, r in rep["needs"].items() if not r["met"]}
    return sorted(unmet, key=lambda k: -unmet[k])


# --- Leveling: play/leveling.py plans it ---

ENDURANCE_GAINS = leveling.FULL
CAP = leveling.CAP
MAJORS = leveling.MAJORS


def level_plan(saved: dict[str, Any]) -> dict[str, Any]:
    return leveling.plan(saved)


def practice_room(saved: dict[str, Any] | None) -> int | None:
    """Restoration gains that still add to Willpower's bonus this level. None when unread. At 100 none does:
    rt_shara_21 cast a shield spell for five minutes, 149 times, for a Willpower that was full (AI-641)."""
    if (((saved or {}).get("attributes") or {}).get("Willpower") or 0) >= CAP:
        return 0
    rows = (saved or {}).get("attribute_skill_counts")  # the row being filled is the first
    have = rows[0].get("Willpower") if rows and isinstance(rows[0], dict) else None
    return max(0, ENDURANCE_GAINS - have) if type(have) is int else None


def need_signature(session: Any, obs: dict[str, Any] | None = None) -> tuple[Any, ...]:
    """Hashable snapshot of active preparation/supply needs for errand re-entry cooldowns (AI-1087)."""
    from vibqa.play import errands

    cur = obs if isinstance(obs, dict) else (getattr(session, "cur", None) or {})
    rep = report(session, cur)
    raw_saved = getattr(session, "saved_stats", None) or {}
    saved = leveling.current(session) if leveling.readable(raw_saved) else raw_saved
    plan = leveling.plan(saved)
    lvl_need = tuple(sorted(((plan.get("open") or plan).get("need") or {}).keys()))
    broken = tuple(sorted(str(x) for x in (getattr(session, "broken_items", None) or ())))
    sought = tuple(sorted(str(x) for x in errands.things(session)))
    return (tuple(gaps(rep)), lvl_need, potions_plenty(session, cur), broken, sought)
