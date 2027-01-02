"""Use the character's own resources through normal menus. Check health after each use."""

from __future__ import annotations

import math
import os
from typing import Any

from vibqa.play import (
    approach,
    combat_magic,
    danger,
    engagement,
    foes,
    getaway,
    potions,
    reach,
    skills,
    trip,
    v3,
)
from vibqa.play import protocol as P
from vibqa.play.combat import combat_memory
from vibqa.play.state.memory import world_memory
from vibqa.play.ui import menus
from vibqa.play.ui.memory import ui_memory

SURVIVAL_LAB = os.environ.get("VIBQA_DUEL_SURVIVAL") == "1"
MAX_CASTS = 20  # at 8, life_01_029 needed two decisions for 84 health. Each cast looks for enemies first
MAX_WAIT_S = 6
AIMS = 4  # so often at somebody who walks about, a second each
CAST_SHARE = 0.4  # of what a Charm costs: gone a moment later, for magicka comes back at once
MAX_REGEN_STEPS = 24  # One second of ordinary gameplay per step, shared across one heal.


def _number(value: Any) -> bool:
    return type(value) in (int, float) and math.isfinite(value)


SUN_UP = (6.0, 20.0)  # game hours when the sun burns a vampire outdoors (with a margin each side below)


def daylight(hour: Any, margin: float = 0.5) -> bool:
    return _number(hour) and SUN_UP[0] - margin <= hour % 24 < SUN_UP[1] + margin


def vampirism(obs: dict[str, Any]) -> dict[str, Any] | None:
    """The player is a vampire: say so, with the sun rule, every turn.

    AI-285: DeepSeek v15cg and v15ch (Vampirism 75, Sun Damage 4) waited 12 hours outside an Anvil
    smithy for it to open. The sun killed it both times, and nothing in its view said it was a vampire.
    """
    effects = (obs.get("possessions") or {}).get("effects") or []
    active = {e.get("code"): e for e in effects if isinstance(e, dict) and e.get("active")}
    vamp, sun = active.get("VAMP"), active.get("SUDG")
    if not vamp:
        return None
    hour = obs.get("game_hour")
    outdoors = P.is_interior(obs) is False
    out = {
        "stage_percent": vamp.get("magnitude"),
        "rule": "You are a vampire. Sunlight burns you outdoors from about 6:00 to 20:00 and can kill you. "
                "By day stay indoors; never wait, sleep or stand outside then. Any interior shelters you: "
                "a house, inn, shop, cave, mine, fort or ruin. A dungeon you meant to clear is shelter "
                "too: go in and fight there by day. Travel outdoors at night. Fire hurts you more.",
        # AI-294: at full stage people will not talk; feeding lowers the stage.
        # AI-301: say why feeding matters and that the stage climbs on its own.
        "feeding": "Vampires feed on people. Every day without feeding raises the stage. At the highest "
                   "stage most people refuse to talk and guards may attack you on sight. Feeding on a "
                   "sleeping person lowers the stage. Nearby people marked asleep are sleeping (survey "
                   "\"sleeping\"): go to one, sneak, activate them and choose Feed. People sleep at home "
                   "or in an inn at night. Feeding is a crime if someone sees it.",
        "cure": "Vampirism can be cured through a quest if you choose to stop being one. Ask a Mages "
                "Guild member about a cure for vampirism; it leads to Raminus Polus at the Arcane "
                "University in the Imperial City. Being a vampire is allowed; curing it is your choice.",
    }
    if sun and outdoors and daylight(hour, 0.0):
        out["now"] = "You are outdoors in daylight and burning. Go inside now: any door to an interior."
    elif outdoors and _number(hour) and DAWN_WARN <= hour % 24 < SUN_UP[0]:
        left = SUN_UP[0] - hour % 24
        out["dawn"] = (f"Sunrise in about {left:.1f} game hours. Get inside before then, through the nearest "
                       "interior door (nearest_shelter), not a distant town. If a dungeon you meant to clear "
                       "is that door, go in: inside, the sun cannot reach you.")
    return out


DAWN_WARN = 3.5  # game hour from which an outdoor vampire is told where the nearest interior is


DISEASE_CURE = (
    "Diseases do not wear off. Cure one with a Cure Disease spell (survey \"spell merchant cure disease\" "
    "finds who sells one; it is Restoration), a Cure Disease potion, or by praying at a town "
    "chapel's main altar (activate it; the side altars of single gods bless only after a pilgrimage to "
    "their wayshrine). The town chapels are inside the city walls, for example the Great Chapel of "
    "Julianos in Skingrad or the Great Chapel of Stendarr in Chorrol. A ruin out in the wilds with "
    "Chapel in its name, like Cadlew Chapel, is a dungeon held by foes, not a place to be cured. An "
    "altar marked destroyed, like those of the desecrated Anvil chapel, cannot be used."
)
# AI-335: Haiku d1f9 went for "a chapel's main altar" to cure Blood Lung, chose Cadlew Chapel, a ruin
# west of Kvatch, entered with 106 of 154 HP and died to its foes (t38-t52).
SIDE_ALTAR_TEXT = "make a pilgrimage to a wayshrine of"
SIDE_ALTAR_NOTE = (
    "This is the side altar of one god: it blesses only after a pilgrimage to that god's wayshrine and does "
    "not cure diseases. The cure is the chapel's main altar, the Altar of the Nine, usually at the far end "
    "of the nave beyond the side altars: survey \"Altar of the Nine\", go to it and activate it."
)


def annotate_altar(menu: dict | None) -> None:
    """AI-310: Haiku v17cm (`20261219_123331_f72d` t508-t606) activated the Altars of Julianos, Akatosh and
    Arkay in Skingrad's chapel ten times for a cure; the Altar of the Nine (base 00064DAD) was beyond its
    `nearby` list at the end of the nave."""
    if menu and menu.get("kind") == "message" and any(
        SIDE_ALTAR_TEXT in str(t).casefold() for t in menu.get("text") or ()
    ):
        menu["note"] = SIDE_ALTAR_NOTE


BLESSED = ("your afflictions are banished", "already received your blessing this day")
WICKED = "repent your crimes"
SINS = ("The Altar of the Nine turned you away: you have a bounty, or more infamy than fame. To wait and "
        "pray again changes nothing, and every chapel answers the same. A paid bounty or a finished good "
        "quest can change it. What cures you now is a Cure Disease potion, which an alchemist may sell")
STUNTED = ("Your magicka is stunted: it does not come back, not even while you wait or sleep. Do not wait "
           "for it. It returns when what stunts it is gone.")


def note_blessing(session: Any, menu: dict | None, hour: float | None) -> None:
    """The altar has blessed today, or says that it did. Its script (`AltaroftheNine`) compares the day of the
    week, so it blesses again after midnight. Saved with the storage state, in hours played. It turns away
    whoever has a bounty or more infamy than fame, on any day."""
    state = getattr(session, "_stash", None)
    if not menu or not isinstance(state, dict):
        return
    text = " ".join(str(t) for t in menu.get("text") or ()).casefold()
    if WICKED in text:
        state["wicked"] = _finished(session)
    if hour is not None and any(words in text for words in BLESSED):
        state.pop("wicked", None)
        state["blessing"] = float(state.get("hours") or 0.0) + 24.0 - float(hour)


def next_blessing(session: Any) -> int:
    """Whole hours until the altar blesses again. life_01_011 was cured, caught the next disease within the
    hour, crossed half the country for another blessing and got "already received your blessing this day"."""
    state = getattr(session, "_stash", None)
    if not isinstance(state, dict):
        return 0
    return max(0, math.ceil(float(state.get("blessing") or 0.0) - float(state.get("hours") or 0.0)))


def _finished(session: Any) -> int:
    return len(getattr(session, "completed_quests", None) or ())


def turned_away(session: Any) -> bool:
    """Whether the altar will not bless her at all. Only deeds change its mind, so it is worth another
    try once she has finished a quest."""
    return (getattr(session, "_stash", None) or {}).get("wicked") == _finished(session)


def other_cure(session: Any) -> str:
    """What cures a disease when the altar does not."""
    cures = potions.eaten_cures(getattr(session, "magic", None))
    grows = next((name for name, plants in cures if plants), "")
    return SINS + (f", or a {grows}: gather with query \"{grows}\", then drink with query "
                   f"\"{potions.CURE}\" eats one." if grows else ".")


def stunted(obs: dict[str, Any]) -> bool:
    """Whether magicka does not come back by itself (Astral Vapors, or the sign of the Atronach)."""
    return any(isinstance(e, dict) and e.get("active") and e.get("code") == "STMA"
               for e in (obs.get("possessions") or {}).get("effects") or ())


PORPHYRIC_HEMOPHILIA = "0003DB3D"
_SOURCE_KINDS = {"disease": "disease", "poison": "poison", "ability": "ability", "potion": "potion",
                 "food": "food", "spell": "spell", "power": "power", "lesser_power": "power"}


def conditions(obs: dict[str, Any], catalog: Any, cure: str = "") -> dict[str, Any] | None:
    """What is on the player now, grouped by source, with diseases called out.

    AI-301: DeepSeek caught Porphyric Hemophilia (a disease that turns into Vampirism) and became a
    vampire without knowing. The effect was in possessions.effects, but only consult effects showed
    it, with no word that it was a disease.
    """
    source = obs.get("possessions") or {}
    if not source.get("effects_valid"):
        return None
    groups: dict[str, dict[str, Any]] = {}
    for effect in source.get("effects") or []:
        if not isinstance(effect, dict) or not effect.get("active") or not effect.get("code"):
            continue
        fid = effect.get("spell_id") or effect.get("source_id") or ""
        row = groups.get(fid)
        if row is None:
            doc = catalog.describe(fid) if catalog and fid else {}
            kind = _SOURCE_KINDS.get(str(doc.get("kind") or ""), "effect")
            row = groups[fid] = {"source": doc.get("name") or "a potion, spell or enchantment",
                                 "kind": kind, "effects": []}
        name = catalog.effect_name(effect["code"]) if catalog else effect["code"]
        label = f"{name} {abs(effect['magnitude'])}" if effect.get("magnitude") else name
        if effect.get("remaining_s"):
            label += f" ({int(effect['remaining_s'])}s left)"
        if label not in row["effects"]:
            row["effects"].append(label)
    if not groups:
        return None
    rows = sorted(groups.items(), key=lambda kv: (kv[1]["kind"] != "disease", kv[1]["kind"] == "ability"))
    out: dict[str, Any] = {"on_you": [row for _, row in rows]}
    diseases = [row["source"] for _, row in rows if row["kind"] == "disease"]
    if diseases:
        out["diseases"] = diseases
        carried = potions.find(obs, catalog, potions.CURE)
        out["cure"] = cure or DISEASE_CURE if not carried else (
            f"You carry {carried['count']} {carried['name']}: `drink` with query \"{potions.CURE}\".")
        if carried:
            out["cure_carried"] = carried["count"]
    if stunted(obs):
        out["magicka"] = STUNTED
    if PORPHYRIC_HEMOPHILIA in groups:
        out["warning"] = potions.SLEEPLESS + ", or you become a vampire (Vampirism)."
    return out


def arrow_reserve(session: Any, obs: dict[str, Any], *, preview: bool = False) -> dict[str, Any] | None:
    """AI-363. A Caitiff can take 100 carry capacity away during a duel."""
    if (os.environ.get("VIBQA_DUEL_ARROW_RESERVE") != "1" or session.opt.goal != "kvatch_sigil"
            or obs.get("mode") != 1 or obs.get("fade_lock") or not obs.get("nearby_ok")
            or not _number(obs.get("hp")) or obs["hp"] <= 0):
        return None
    source = obs.get("possessions") or {}
    weight, cap = source.get("carry_weight"), source.get("carry_capacity")
    if (not source.get("items_complete") or not _number(weight) or not _number(cap)
            or not 0 <= cap - weight < 100):
        return None
    catalog = getattr(session, "apparel", None)
    if (not catalog or not isinstance(obs.get("nearby"), list)
            or any(a.get("hostile") and not a.get("dead") for a in obs["nearby"])):
        return None
    count = 0
    for item in source.get("items") or ():
        if not isinstance(item, dict) or not isinstance(item.get("ft"), int):
            return None
        if item.get("ft") == 33:
            weapon = catalog.weapons.get(item.get("id"))
            if not weapon or weapon.skill == "Marksman":
                return None
        if item.get("ft") == 34 and item.get("id") == "000872A5" and item.get("equipped") is False:
            count = item.get("count")
    # Each field arrow weighs one. Only suggest a drop that restores the full reserve.
    if (type(count) is not int or count <= 0 or cap - weight + count < 100
            or count == getattr(session, "_arrow_notice", None)
            or session.pursuit.pending(obs) or danger.assess(obs, session.turns)["in_danger"]):
        return None
    # The WebUI asks for the next observation before the driver sees it.
    if not preview:
        session._arrow_notice = count
    return {
        "item": "000872A5", "count": count, "weight_after": weight - count,
        "hint": f"A Strength drain could stop you moving. You carry no bow. When safe, open inventory, "
                f"select Weapons and drop only the {count} Dremora Field Arrows. Confirm the full stack.",
    }


def encumbrance(obs: dict[str, Any]) -> dict[str, Any] | None:
    """AI-343: over the carry limit the player cannot move at all. Haiku `20261219_211839_69b6` (Charcoal
    Cave, t59-t70) was 0.65 over its 275 limit after a Weak Poison of Burden and a Burden spell; it chased a
    wolf it could not reach and died without a swing. Dropping any item heavier than the excess frees it."""
    source = obs.get("possessions") or {}
    weight, cap = source.get("carry_weight"), source.get("carry_capacity")
    if not all(isinstance(v, (int, float)) for v in (weight, cap)) or weight < cap:
        return None
    # At 500.000 of 500 the game said so too: it adds up finer than we read it. She made none of 92 steps.
    burden = [e for e in source.get("effects") or ()
              if isinstance(e, dict) and e.get("active") and e.get("code") == "BRDN"]
    over = round(weight - cap + 0.05, 1)
    out: dict[str, Any] = {
        "over_by": over,
        "alert": f"You are over-encumbered by {over}: you cannot walk, run, chase or flee until you carry "
                 "less. Use drop without an option: it leaves the spare things worth least, in one action, "
                 "and the pack stops the clock, so it works in a fight too. "
                 f"Or open the inventory and drop things (not worn gear) of {over} or more in all.",
    }
    if burden:
        out["burden"] = sum(abs(int(e.get("magnitude") or 0)) for e in burden)
        ends = [e["remaining_s"] for e in burden if isinstance(e.get("remaining_s"), (int, float))]
        if ends:
            out["burden_ends_s"] = round(max(ends))
        out["alert"] += (f" {out['burden']} of that weight is a Burden effect that wears off"
                         + (f" in about {out['burden_ends_s']}s." if "burden_ends_s" in out else "."))
    return out


def annotate(menu: dict[str, Any] | None, catalog: Any) -> None:
    """The menu proves availability and cost. The master file only supplies effect descriptions."""
    if not menu or not catalog:
        return
    for row in menu["options"]:
        potion = row.get("category") == "Potions"
        if potion or (menu["kind"] == "magic" and "magicka_cost" in row.get("stats", {})):
            effects = catalog.lookup(row["label"], potion=potion)
            if effects:
                row["effects"] = effects


def annotate_charm(view: dict, book: dict, catalog: Any, saved: dict | None = None) -> None:
    """Surface one known temporary alternative when a social exchange has stalled."""
    menu = view.get("menu") or {}
    offer = menu.get("persuasion") or {}
    target = view.get("target") or {}
    repeat = (
        view.get("mode") == "game" and target.get("type") == "NPC_"
        and target.get("dead") is False and target.get("hostile") is False
        and target.get("repeated_topic")
    )
    if not (
        menu.get("persuasion_option") or offer.get("same_reply_after_gain")
        or offer.get("free_round") is False or repeat
    ):
        return
    if option := _known_charm(book, catalog, saved):
        view["known_charm"] = option
        if option.get("recharging_at_last_save"):
            option["check"] = "Daily power spent at last save. Try another approach or return later."
            return
        option["check"] = "Temporary disposition boost. Availability unknown. Speak promptly if used."
        if option["kind"] == "scroll":
            option["check"] = "Uses up one scroll for a temporary disposition boost. Speak promptly if used."
        if repeat and target.get("ref"):
            option["action"] = {"type": "charm", "ref": target["ref"]}


def _known_charm(book: dict, catalog: Any, saved: dict | None = None) -> dict | None:
    if not catalog or book.get("spells_complete") is not True:
        return None
    spent, known = None, []
    for row in book.get("spells") or ():
        fid = P.fmt_id(P.parse_hex_id(row.get("id")))
        spell = catalog.describe(fid) if fid else {}
        effects = spell.get("effects") or []
        if (
            spell.get("kind") not in {"spell", "power", "lesser_power"}
            or not spell.get("name") or len(effects) != 1
        ):
            continue
        if _charms(effects[0]):
            option = _charm_option(fid, spell)
            if type(row.get("selected")) is bool and row["selected"] == (book.get("selected_spell") == fid):
                option["selected"] = row["selected"]
            if spell["kind"] == "power" and fid in (saved or {}).get("recharging_powers", ()):
                spent = dict(option, recharging_at_last_save=True)
                continue
            known.append(option)
    # The strongest one. She can cast what she has bought, and a power costs nothing.
    return max(known, key=lambda o: o["magnitude"], default=None) or _charm_scroll(book, catalog) or spent


def _charms(effect: dict) -> bool:
    return (effect.get("code") == "CHRM" and effect.get("range") in ("target", "touch")
            and effect.get("area") == 0 and effect.get("hostile") is False
            and effect.get("detrimental") is False
            and all(_number(effect.get(key)) and effect[key] > 0 for key in ("duration", "magnitude")))


def _charm_option(fid: str, spell: dict) -> dict:
    effect = spell["effects"][0]
    return {"id": fid, "name": spell["name"], "kind": spell["kind"], "range": effect["range"],
            "magnitude": effect["magnitude"], "seconds": effect["duration"]}


def _charm_scroll(book: dict, catalog: Any) -> dict | None:
    """The strongest charm among her scrolls. Kud-Ei gave life_01_038 four of them for Soris Arenim. It tried
    `charm` three times, heard "unavailable", and paid him instead (AI-486)."""
    found = []
    for row in book.get("items") or () if book.get("items_complete") is True else ():
        if row.get("ft") != P.BOOK_FORM or not (fid := P.fmt_id(P.parse_hex_id(row.get("id")))):
            continue
        spell = catalog.describe(fid) or {}
        effects = spell.get("effects") or []
        if spell.get("kind") == "scroll" and spell.get("name") and len(effects) == 1 and _charms(effects[0]):
            found.append({**_charm_option(fid, spell), "count": row.get("count")})
    return max(found, key=lambda o: (o["magnitude"], o["id"]), default=None)


def _remedy(row: dict[str, Any], potion: bool) -> bool:
    # A list of spells that has scrolled past its heading names no kind. Scrolls and powers always do.
    if row.get("category") not in (("Potions",) if potion else ("Spells", None)):
        return False
    if not potion:
        cost = row.get("stats", {}).get("magicka_cost")
        if not _number(cost) or cost < 0:
            return False
    return restores_health(row.get("effects"))


def restores_health(effects: Any) -> bool:
    return self_restoration(effects, "Restore Health")


def heals_for(row: dict[str, Any]) -> float:
    """Health one use of this gives."""
    return float(sum(e["magnitude"] * max(1, e.get("duration") or 0) for e in row.get("effects") or ()))


def magicka_back(session: Any, obs: dict[str, Any]) -> float:
    """Magicka that returns in a second: 0.75 percent of all of it, and 0.02 for each point of Willpower."""
    will = ((getattr(session, "saved_stats", None) or {}).get("attributes") or {}).get("Willpower")
    most = (obs.get("possessions") or {}).get("max_mp")
    return (most if _number(most) else 0.0) * (0.75 + 0.02 * (will if _number(will) else 30.0)) / 100


def soonest(rows: list[dict[str, Any]], need: float, mp: float, back: float, *, one: bool = False) -> dict:
    """The heal to cast now, of the rows of the menu, so that `need` health is back soonest.

    The small one gives most for its magicka, the strong one three times as much with each cast. So the strong
    one comes first, as often as the magicka allows, and the small one does the rest. For months the cheapest
    was always taken: rt_life_28 and rt_shara_43 healed 8 at a time with full magicka, and knew one for 25
    (AI-666). `one`: there is time for a single cast."""
    def cost(row: dict[str, Any]) -> float:
        return float(row["stats"]["magicka_cost"])

    small = min(rows, key=cost)
    payable = [r for r in rows if cost(r) <= mp]
    if one or len(rows) < 2:
        return max(payable, key=heals_for) if payable else small
    best, choice = None, small
    for row in sorted(rows, key=cost):  # the same time for less magicka goes first
        if row is not small and heals_for(row) <= heals_for(small):
            continue
        for first in range(1, math.ceil(need / heals_for(row)) + 1) if row is not small else (0,):
            rest = max(0, math.ceil((need - first * heals_for(row)) / heals_for(small)))
            busy = (first + rest) * CAST_S + (SWAP_S if first and rest else 0.0)
            short = first * cost(row) + rest * cost(small) - mp - back * busy
            time = busy + (short / back if back > 0 else math.inf) if short > 0 else busy
            if best is None or time < best:
                best, choice = time, row
    return choice if cost(choice) <= mp else small


def self_restoration(effects: Any, effect: str) -> bool:
    """Verify a profile contains only the requested beneficial self effect."""
    if not isinstance(effects, list) or not effects:
        return False
    return all(
        isinstance(e, dict)
        and e.get("effect") == effect
        and e.get("range") == "self"
        and e.get("hostile") is False
        and e.get("detrimental") is False
        and _number(e.get("magnitude"))
        and e["magnitude"] > 0
        for e in effects
    )


def target_hp(obs: dict[str, Any], peak: float) -> float:
    maximum = (obs.get("possessions") or {}).get("max_hp")
    return maximum if isinstance(maximum, (int, float)) and maximum > 0 else peak


def risk(obs: dict[str, Any], radius: float | None = None) -> str | None:
    if obs.get("mode") != 1 or not _number(obs.get("hp")) or obs["hp"] <= 0:
        return "interrupted"
    if skills.swims(obs) or skills._hostiles(obs, skills.HOSTILE_NEAR if radius is None else radius):
        return "unsafe"
    return None


EMERGENCY_HP_FRAC = 0.35  # at or below this share of full health, a heal may start with a foe in view
# ... but never with one close enough to strike. A lunging wolf bit from 141-197 units during
# emergency casts in Haiku v17w (`20261218_165156_0854` t1101-t1112), so allow twice melee reach.
EMERGENCY_RADIUS = 2 * skills.ATTACK_REACH
# At or below this share, one heal is tried even with the foe in striking reach. DeepSeek v15bb
# (`20261218_185342_52e7` t92-t96) was refused at 19.6 of 148 HP while a Timber Wolf chased it
# down the Anvil road, and died: a wolf cannot be outrun, so a bitten cast beats none.
LAST_STAND_HP_FRAC = 0.15


def health_potion_allowed(session: Any) -> bool:
    """Require a measured emergency for automatic recovery in a character's own career. onward_try_031 drank a
    potion at 181 of 200 health, with the fight over, because Kvatch was another part (AI-419)."""
    from vibqa.play import preparation

    if not preparation.career(session):
        return True
    # AI-364, nat_01_k t1451. A blocked wait after a kill says nothing about
    # survival odds. Only duel.py has a live forecast. Care needs near-death HP.
    hp = session.cur.get("hp")
    maximum = (session.cur.get("possessions") or {}).get("max_hp")
    if not (_number(hp) and _number(maximum) and hp > 0 and maximum > 0):
        return False
    return preparation.potions_allowed(session)


SEEPS = 2.0  # health a lingering effect may take while the Wait menu opens
# What takes health bit by bit: fire, frost, shock, poison, and health that is absorbed.
BURNS = frozenset({"FIDG", "FRDG", "SHDG", "DGHE", "ABHE"})
MOST_DRINKS = 6  # healing potions in one go, with a foe near
UNDER_FIRE = 1200.0  # units: an enemy this near is upon her before a cast or two have helped
AT_ONCE = 4  # potions that work in her at the same time: the game refuses a fifth
FULL = ("Four potions work in you already, and the game allows no fifth. They heal you over the next "
        "seconds: keep out of reach until then.")
STILL = "What you drank is still at work: about {:.0f} health to come. Keep out of reach until then."
WAITS = 30  # seconds she gives what she drank to work
HALF = 0.5  # share of health from which she goes on meanwhile
SILENCED = "You are silenced: no spell works. Only a potion heals you until that is over."
MUTE = ("You are silenced: no spell works, and no healing potion is due: they are for when you are nearly "
        "dead. With no enemy near, wait_hour heals you.")
LOST_KEYS = 2  # casts to repeat because the key came while the sword was still swinging
LOOKS, LOOK = 9, 10  # looks at her health after a cast, and the frames between two
ENDING, ENDS = 3, 24  # the arm is still in the last cast or blow (duel.ACT_FOLLOW), and the most looks at it
CAST_S, SWAP_S = 1.8, 1.0  # seconds from one cast to the next, and to take another spell from the menu
WELL = 0.8  # of full health: from here on she heals on the way
AWAKE = 0.9  # of full magicka: with less, a heal on the way would take what the next fight needs


def heals_on_the_go(session: Any, obs: dict[str, Any], *, now: bool = False) -> bool:
    """Whether the spell she has ready heals her, with nobody about. `now`: and with magicka to spare.

    On a run past enemies somebody is always about, and a cast does not slow her down. vanilla_new_good_019
    ran for four minutes with 162 magicka and this spell ready, went from 203 health to 78, and died."""
    run = trip.rushing(session)
    book, magic = obs.get("possessions") or {}, getattr(session, "magic", None)
    hp, full, mp, most = obs.get("hp"), book.get("max_hp"), obs.get("mp"), book.get("max_mp")
    if not all(map(_number, (hp, full, mp, most))) or not magic or not 0 < hp < full - 1:
        return False
    if now and not run and mp < AWAKE * most:
        return False
    if obs.get("fade_lock") or (obs.get("body") or {}).get("sneaking") or (
            risk(obs, 0.0 if run else UNDER_FIRE) or combat_magic.silenced(obs)):
        return False
    spell = magic.describe(book.get("selected_spell") or "")
    return spell.get("kind") == "spell" and restores_health(spell.get("effects")) and (
        mp >= ((spell.get("stats") or {}).get("magicka_cost") or 0.0))


def on_the_go(session: Any, turn: P.TurnFile) -> P.TurnFile:
    """Hold the cast key through this step of a walk or a wait, if that heals her. The game casts on the run,
    and takes a key that is held for a new press as soon as the last cast is over. rt_shara_14 stood still for
    43 seconds after a fight, for 113 health (AI-591)."""
    if heals_on_the_go(session, session.cur, now=True):
        key = P.KEY_DIK["cast"]
        turn.lines += [f"0 key_down 0x{key:02X}", f"{turn.frames - 1} key_up 0x{key:02X}"]
    return turn


def burning(obs: dict[str, Any]) -> float:
    """Health a second that running effects take from her."""
    return sum(abs(e.get("magnitude") or 0) for e in (obs.get("possessions") or {}).get("effects") or ()
               if e.get("code") in BURNS and _number(e.get("remaining_s")) and e["remaining_s"] > 0)


class _Recovery(menus.Clicks):
    def __init__(self, session: Any, purpose: str = "heal"):
        super().__init__(session, purpose)
        self.purpose = purpose
        self.goal = target_hp(session.cur, session.peak_hp)
        self.hp = session.cur.get("hp")
        self.regen_steps = 0
        self.fought = False  # right after a kill, within the same action
        self.uses: list[dict[str, Any]] = []
        self.heals: list[dict[str, Any]] = []  # her healing spells, as the menu showed them
        self.one = False  # time for a single cast
        self.small = False  # only the one that costs least
        self.hint: str | None = None
        self.drank = False  # from the pack, with a foe near
        self.reserve: dict[str, Any] | None = None
        self.radius: float | None = None  # hostile radius that makes healing unsafe; None is the default

    def step(self, key: str, frames: int = 0) -> None:
        turn = (
            P.TurnFile(self.s.seq, frames, False)
            if frames
            else P.compile_action({"type": "press", "key": key}, self.s.seq)
        )
        obs = self.s.step(turn, self.purpose + "_" + key)
        self.frames += int(obs.get("frames_run", 0))
        self.steps += 1

    def hold_cast(self) -> None:
        key = P.KEY_DIK["cast"]
        obs = self.s.step(P.TurnFile(self.s.seq, P.PRESS_FRAMES, False, [
            f"0 key_down 0x{key:02X}", f"{P.PRESS_FRAMES - 1} key_up 0x{key:02X}"]), self.purpose + "_cast")
        self.frames += int(obs.get("frames_run", 0))
        self.steps += 1

    def struck(self, before: dict[str, Any]) -> bool:
        """Whether she lost more health since `before` than a curse or poison takes by itself.

        batch1_knight_062 had 136 of 354 health, and the frost of a dead wraith took 1 a second. That passed
        for a blow, six times, and no heal was cast until it was over (AI-853)."""
        now = self.s.cur
        was, hp = before.get("hp"), now.get("hp")
        if not _number(was) or not _number(hp) or hp >= was:
            return False
        rate = max(burning(before), burning(now))
        frames = [obs.get("world_frame") for obs in (before, now)]
        passed = frames[1] - frames[0] if all(map(_number, frames)) else now.get("frames_run") or 0
        # Twice the rate: she may be weak to it, and a second one may have run out meanwhile.
        return was - hp > (2 * rate * max(passed, 0) / P.SHIM_FPS + 0.1 if rate else 0.0)

    def arm_free(self, *, afloat: bool = False) -> bool:
        """Wait until the last cast or blow is over. The game drops a cast key that comes before that: 151 of
        162 casts in 51 sessions, and 11 of 353 from rest (AI-665). False: something came up meanwhile."""
        before = self.s.cur
        for _ in range(ENDS):
            now = self.s.cur
            if now.get("mode") != 1 or now.get("cell_id") != before.get("cell_id") or self.struck(before):
                return False
            if (now.get("body") or {}).get("act") != ENDING or (  # to be in the water is itself a reason
                    self.purpose == "heal" and not afloat and self.stop()):
                break
            self.step("arm", LOOK)
        return True

    def unhurt(self, start: dict[str, Any]) -> bool:
        """No blow since. A burn that still smolders takes 0.03 health in the two frames before the menu. The
        wait was given up for it, and the menu left open: two decisions more (onward_try_027, 029)."""
        hp = self.s.cur.get("hp")
        if self.s.cur.get("cell_id") != start["cell_id"] or not _number(hp) or hp < self.hp - SEEPS:
            return False
        self.hp = min(self.hp, hp)
        return True

    def cancel(self, prompt: dict[str, Any]) -> str:
        if row := next((r for r in prompt["options"] if r["label"] == "Cancel"), None):
            self.click(row)
        return "interrupted"

    def wait_hour(self, maximum: float) -> str:
        """Advance the clock only when explicitly requested and Wait offers one hour."""
        start = self.s.cur
        if reason := self.regen_status(after_heal=True):
            return reason
        if self.s.pursuit.pending(start):
            self.hint = "Check for pursuit through the door. Retrying wait_hour passes no time."
            return "unsafe"
        if danger.assess(start, self.s.turns)["in_danger"]:
            return "unsafe"
        self.step("wait_menu")

        def menu():
            return v3.menu_of(self.s.cur, width=self.s.opt.width, height=self.s.opt.height, clean=True)

        prompt = menu()
        if not prompt or prompt["kind"] != "sleep_wait":
            return "wait_blocked"
        buttons = [r for r in prompt["options"] if r["label"] == "Wait"]
        if len(buttons) == 1 and "1 hour" not in prompt["text"]:
            # The slider remembers a previous wait. Never accept that duration.
            if not self.unhurt(start):
                return self.cancel(prompt)
            reset = skills.set_hours(self.s, 1)
            self.frames += reset["frames"]
            self.steps += reset["steps"]
            prompt = menu()
            if reset["outcome"] != "set" or not prompt or prompt["kind"] != "sleep_wait":
                return "wait_unconfirmed"
            buttons = [r for r in prompt["options"] if r["label"] == "Wait"]
        if len(buttons) != 1 or "1 hour" not in prompt["text"]:
            return "wait_unconfirmed"
        if not self.unhurt(start):
            return self.cancel(prompt)
        self.click(buttons[0])
        if self.s.cur.get("mode") == 2:
            countdown = menu()
            if not countdown or countdown["kind"] != "sleep_wait" or [
                r["label"] for r in countdown["options"]
            ] != ["Cancel"]:
                return "wait_unconfirmed"
            with P.hurried(self.s):
                self.step("countdown", 4 * P.SHIM_FPS)
        for _ in range(10):
            obs = self.s.cur
            if obs.get("mode") != 1 or obs.get("cell_id") != start["cell_id"]:
                return "interrupted"
            if risk(obs) or obs["hp"] < self.hp:
                return "unsafe"
            if not obs.get("fade_lock"):
                break
            self.step("menu_fade", P.SHIM_FPS // 10)
        if reason := self.regen_status(after_heal=True):
            return reason
        after = self.s.cur.get("mp")
        if not _number(after) or self.s.cur.get("cell_id") != start["cell_id"]:
            return "interrupted"
        if self.s.cur["hp"] < self.hp:
            return "unsafe"
        if after >= maximum:
            return "restored"
        return "partial" if after > start["mp"] else "no_gain"

    def click(self, row: dict[str, Any]) -> None:
        self.pick(row["i"])

    def options(self, kind: str) -> list[dict[str, Any]]:
        menu = self.menu()
        return menu["options"] if menu.get("kind") == kind else []

    def choose(self, potion: bool, *, learned: set[str] | None = None) -> dict[str, Any] | None:
        kind = "inventory" if potion else "magic"
        self.step(kind)
        rows = self.options(kind)
        tab = "Alchemy tab" if potion else "Self magic tab"

        def eligible(row: dict[str, Any]) -> bool:
            return (learned is None or row["label"].casefold() in learned) and _remedy(row, potion)

        if not any(eligible(row) for row in rows):
            if button := next((row for row in rows if row["label"] == tab), None):
                self.click(button)
                rows = self.options(kind)
        candidates = [r for r in rows if eligible(r)]
        if not potion:
            # The game tells of the rows in view only. She may know a heal that stands farther down (AI-669).
            known = self.known_heals() if learned is None else learned
            for page in menus.pages(self, kind):
                seen = {r["label"] for r in candidates}
                candidates += [r for r in page["options"] if eligible(r) and r["label"] not in seen]
                if not known - {r["label"].casefold() for r in candidates}:
                    break
            self.heals = [{k: r[k] for k in ("label", "stats", "effects")} for r in candidates]
        choice = candidates[0] if candidates else None
        if choice and not potion:
            best = self.best_heal()["label"]
            choice = next(r for r in candidates if r["label"] == best)
        if choice and potion:
            self.click(choice)
        elif choice and not menus.choose(self, choice["label"], lambda r: _remedy(r, False)).goal_met:
            choice = None
        # Never dismiss an intervening question, conversation or other unexpected menu.
        if self.s.cur.get("mode") == 2 and self.options(kind):
            self.step("tab")
        return choice

    def best_heal(self) -> dict[str, Any]:
        if self.small:
            return min(self.heals, key=lambda r: r["stats"]["magicka_cost"])
        obs, need = self.s.cur, self.goal - self.s.cur["hp"]
        if self.radius is not None or self.hp <= self.goal * 0.3:
            self.one = True
        mp = obs.get("mp")
        return soonest(self.heals, need, mp if _number(mp) else 0.0, magicka_back(self.s, obs), one=self.one)

    def stop(self) -> str | None:
        if reason := risk(self.s.cur, self.radius):
            return reason
        if self.s.cur["hp"] >= self.goal - 0.5:
            return "restored"
        return None

    def measure(self, row: dict[str, Any], before: dict[str, Any]) -> str | None:
        # Both casting and timed effects can land well after the key is released.
        seconds = max(e["duration"] for e in row["effects"])
        for _ in range(min(MAX_WAIT_S, seconds + 2) if seconds else LOOKS):
            if self.stop() or self.struck(before):
                break
            self.step("settle", P.SHIM_FPS if seconds else LOOK)
            if not seconds and (self.s.cur.get("hp") or 0) > before["hp"]:
                break
        after = self.s.cur
        self.uses.append(
            {
                "name": row["label"],
                "hp": [before["hp"], after.get("hp")],
                "mp": [before.get("mp"), after.get("mp")],
            }
        )
        reason = self.stop()
        gained = after["hp"] > before["hp"]
        if gained and after["hp"] >= self.goal - 0.5:
            return "restored"
        # A cast that landed is still useful when a pursuer re-enters the danger radius
        # right after it. Reporting unsafe here made the model abandon a working heal;
        # keep the gain explicit so it can recast or move before the next threat.
        if gained and reason == "unsafe":
            return "partial"
        if reason:
            return reason
        if self.struck(before):
            return "unsafe"
        if not gained:
            return "no_gain"
        if seconds > MAX_WAIT_S:
            return "effect_active"
        return None

    def regen_status(self, *, after_heal: bool) -> str | None:
        obs = self.s.cur
        valid = obs.get("valid") or {}
        pos = obs.get("pos")
        if (
            obs.get("top_menu")
            or obs.get("fade_lock")
            or not all(valid.get(key) for key in ("player", "cell", "im"))
            or not P.parse_hex_id(obs.get("cell_id"))
            or not isinstance(pos, (tuple, list))
            or len(pos) != 3
            or not all(_number(value) for value in pos)
            or not obs.get("nearby_ok")
            or not isinstance(obs.get("nearby"), list)
        ):
            return "interrupted"
        return risk(obs, self.radius) if after_heal else self.stop()

    def settle_controls(self, *, afloat: bool = False) -> str | None:
        """A menu may leave gameplay visible for a few frames before it accepts keys."""
        for _ in range(10):
            before = self.s.cur
            if not before.get("fade_lock"):
                return None
            if not afloat and (reason := self.stop()):
                return reason
            self.step("menu_fade", P.SHIM_FPS // 10)
            if not afloat and (reason := self.stop()):
                return reason
            if self.s.cur.get("cell_id") != before.get("cell_id"):
                return "interrupted"
            if self.struck(before):
                return "unsafe"
        return "interrupted" if self.s.cur.get("fade_lock") else None

    def recover_magicka(self, target: float, selected: str | None, *, after_heal: bool = False) -> str | None:
        cast_cooldown = after_heal
        while True:
            before = self.s.cur
            mp = before.get("mp")
            if not _number(mp):
                return "low_magicka"
            if selected and (before.get("possessions") or {}).get("selected_spell") != selected:
                return "no_confirmed_spell"
            if mp >= target:
                return None
            if reason := self.regen_status(after_heal=after_heal):
                return reason
            maximum = (before.get("possessions") or {}).get("max_mp")
            if (_number(maximum) and maximum < target) or self.regen_steps >= MAX_REGEN_STEPS:
                return "low_magicka"
            cell = before.get("cell_id")
            self.step("regen", P.SHIM_FPS)
            self.regen_steps += 1
            if self.s.cur.get("cell_id") != cell:
                return "interrupted"
            if reason := self.regen_status(after_heal=after_heal):
                return reason
            if self.struck(before):
                return "unsafe"
            now = self.s.cur.get("mp")
            if not _number(now) or now < mp or (now == mp and not cast_cooldown):
                return "low_magicka"
            cast_cooldown = False

    def has_damage_touch_spell(self, possessions: dict[str, Any]) -> bool:
        for row in possessions.get("spells") or []:
            fid = P.fmt_id(P.parse_hex_id(row.get("id")))
            if fid is None:
                continue
            spell = self.s.magic.describe(fid)
            if spell.get("kind") == "spell" and any(
                effect.get("code") in {"DGHE", "FIDG", "FRDG", "SHDG"}
                and effect.get("range") == "touch"
                and effect.get("hostile") is True
                and effect.get("detrimental") is True
                and effect.get("magnitude", 0) > 0
                for effect in spell.get("effects") or []
            ):
                return True
        return False

    def restore_reserve(self, heal_cost: float, selected: str | None) -> str:
        if not getattr(self.s, "new_game", False) or self.regen_steps >= MAX_REGEN_STEPS:
            return "restored"
        possessions = self.s.cur.get("possessions") or {}
        maximum = possessions.get("max_mp")
        before = self.s.cur.get("mp")
        if not _number(maximum) or not _number(before):
            return "restored"
        target = min(2 * heal_cost, maximum / 2)
        if before >= target or not self.has_damage_touch_spell(possessions):
            return "restored"

        reason = self.recover_magicka(target, selected, after_heal=True)
        after = self.s.cur.get("mp")
        if _number(after) and after > before:
            self.reserve = {"target_mp": target, "mp": [before, after], "gained_mp": round(after - before, 3)}
        hp = self.s.cur.get("hp")
        if _number(hp) and hp < self.goal - 0.5:
            return reason or "unsafe"
        return "restored"

    def may_have_potion(self) -> bool:
        """Check the reserve before either inventory path, including a failed spell fallback."""
        if not health_potion_allowed(self.s):
            return False
        source = self.s.cur.get("possessions") or {}
        if not source.get("items_complete") or "items" not in source:
            return True
        for item in source["items"]:
            if item.get("ft") != 40:
                continue
            info = self.s.magic.describe(item["id"])
            if not info.get("effects") or _remedy({**info, "category": "Potions"}, True):
                return True
        return False

    def renewable_heals(self) -> set[str]:
        source = self.s.cur.get("possessions") or {}
        maximum = source.get("max_hp")
        spells = source.get("spells")
        if (
            not getattr(self.s, "new_game", False)
            or not _number(maximum)
            or maximum <= 0
            or self.s.cur["hp"] <= maximum / 2
            or source.get("spells_complete") is not True
            or not isinstance(spells, list)
            or self.regen_status(after_heal=True)
        ):
            return set()
        return self.known_heals()

    def known_heals(self) -> set[str]:
        names = set()
        for row in (self.s.cur.get("possessions") or {}).get("spells") or ():
            fid = P.fmt_id(P.parse_hex_id(row.get("id")))
            if fid is None:
                continue
            known = self.s.magic.describe(fid)
            name = known.get("name")
            if known.get("kind") == "spell" and name and restores_health(known.get("effects")):
                names.add(name.casefold())
        return names

    def selected_heal(self) -> str | None:
        """The name of the spell that the cast key would send now, if it heals."""
        book = self.s.cur.get("possessions") or {}
        fid = book.get("selected_spell")
        if not fid or all(row.get("id") != fid for row in book.get("spells") or ()):
            return None
        spell = self.s.magic.describe(fid)
        return spell.get("name") if spell.get("kind") == "spell" and restores_health(
            spell.get("effects")) else None

    def mute(self) -> bool:
        """No spell works, and no potion is due. In Henantier's dream batch1_good_069 heard from `heal`
        that only a potion helps, and from `drink` that `heal` does, eight times in turn (AI-853)."""
        return combat_magic.silenced(self.s.cur) and bool(self.s.magic) and not self.may_have_potion()

    def drink_potion(self) -> str | None:
        if reason := self.stop():
            return reason
        before = self.s.cur
        if self.may_have_potion():
            if potion := self.choose(True):
                return self.measure(potion, before)
            # Not on the first screen of her pack. life_01_050 cast for 7 health at 27 of 277, with fourteen
            # brewed potions further down (AI-519).
            drunk, steps, frames = combat_magic.drink_health(self.s)
            self.steps, self.frames = self.steps + steps, self.frames + frames
            if drunk:
                row = {"label": drunk["name"], "effects": [{"duration": drunk["seconds"]}]}
                return self.measure(row, before)
        return self.stop()

    def potion_under_fire(self) -> str:
        """AI-323: drink with a foe near. The inventory pauses the game, so a potion is safe where
        a cast is not. Haiku 269e (t58-t66) had heal refused as unsafe five times with a Weak Potion
        of Healing in its pack, the Ringleader 200 units off, and gave up at 32 of 164 HP.

        As many as it takes to be out of mortal danger. onward_try_037 needed seven decisions in her pack to
        drink three, at 42 of 219 with two guards at her back (AI-448). A brewed one takes its time, so what
        is still to come counts, and several work at once: life_01_050 needed ten decisions for four."""
        from vibqa.play import preparation

        while len(self.uses) < MOST_DRINKS:
            before = self.s.cur
            coming, working = combat_magic.healing_to_come(before)
            if working >= AT_ONCE and not self.uses:
                self.hint = FULL
                return "effect_active"
            if working >= AT_ONCE or (self.uses or working) and not preparation.nearly_dead(self.s, coming):
                break
            drunk, steps, frames = combat_magic.drink_health(self.s, quick=True)
            self.steps, self.frames = self.steps + steps, self.frames + frames
            if not drunk:
                break
            after = self.s.cur
            self.uses.append({"name": drunk["name"], "hp": [before["hp"], after.get("hp")],
                              "mp": [before.get("mp"), after.get("mp")]})
            if self.s.cur.get("mode") != 1:
                break
        if self.uses:
            self.drank = True
            return "partial"
        if working:
            self.hint = STILL.format(coming)
            return "effect_active"
        if combat_magic.full(self.s):
            self.hint = FULL
            return "effect_active"  # four of other kinds (AI-840)
        saved, self.radius = self.radius, -1.0  # no foe distance stops the drink
        drunk = len(self.uses)
        try:
            outcome = self.drink_potion()
        finally:
            self.radius = saved
        if len(self.uses) > drunk:
            return outcome or "partial"
        return "unsafe"

    def cast_heal(self, spell: dict[str, Any]) -> str:
        if reason := self.settle_controls():
            return reason
        self.spell = {k: spell[k] for k in ("label", "effects", "stats")}
        cost = spell["stats"]["magicka_cost"]
        selected = (self.s.cur.get("possessions") or {}).get("selected_spell")
        least = min((r["stats"]["magicka_cost"] for r in self.heals), default=cost)
        lost, again = 0, False
        for attempt in range(MAX_CASTS):
            if not self.arm_free():
                return self.stop() or "unsafe"
            if reason := self.stop():
                return self.restore_reserve(least, selected) if reason == "restored" else reason
            if attempt and cost > least and self.best_heal()["label"] != spell["label"]:
                # The strong one has done its part, or its magicka is spent. The small one stays from here on.
                self.small = True
                if not (spell := self.choose(False)):
                    return "partial" if self.helped() else "no_confirmed_spell"
                if reason := self.settle_controls() or self.stop():
                    return reason
                cost, selected = least, (self.s.cur.get("possessions") or {}).get("selected_spell")
            # One that was lost, or no magicka, takes a pause.
            if attempt and (again or not _number(mp := self.s.cur.get("mp")) or mp < cost):
                paused = self.s.cur
                self.step("recover", P.SHIM_FPS)
                if reason := self.stop():
                    return reason
                if self.struck(paused):
                    return "unsafe"
            if reason := self.recover_magicka(cost, selected):
                return reason
            before, again = self.s.cur, False
            self.hold_cast()
            sent_at = self.steps
            if reason := self.measure(spell, before):
                if reason == "no_gain" and lost < LOST_KEYS and self.not_cast(before):
                    lost, again = lost + 1, True
                    self.uses.pop()
                    continue
                if reason == "no_gain" and self.helped():
                    return "partial"  # the last cast is not the whole of it
                # AI-363 c61. A pursuer can arrive on the cast input itself, before the
                # first settle step. Hand back control without waiting for the effect.
                if reason == "unsafe" and self.steps == sent_at and self.s.cur["hp"] == before["hp"]:
                    self.hint = "Cast input sent. The heal may still land. Get clear and check HP."
                return self.restore_reserve(least, selected) if reason == "restored" else reason
            if self.hp <= self.goal * 0.3 or self.radius is not None:
                # A critical-health cast that landed must not spend the next second
                # waiting through a recovery tick while pursuers close again.
                return "partial"
        return "cast_limit"

    def helped(self) -> bool:
        return any(use["hp"][1] > use["hp"][0] for use in self.uses)

    def not_cast(self, before: dict[str, Any]) -> bool:
        """The key did nothing: no magicka went. In 30 of 121 heals after a kill the first one was lost, and
        she went on wounded. shara_after_043 entered a ruin at 100 of 255 health, magicka full (AI-421)."""
        was, now = before.get("mp"), self.s.cur.get("mp")
        return _number(was) and _number(now) and now >= was

    def head_out(self) -> bool:
        """Swim up if she is under water. A heal was refused there, in words that no spell works while she
        swims. So the plan of batch1_neutral_077 looked for ground "where Restoration works" (AI-860)."""
        if (self.s.cur.get("body") or {}).get("underwater") == 1:
            up = skills.surface(self.s)
            self.steps, self.frames = self.steps + up["steps"], self.frames + up["frames"]
            self.hp = min(self.hp, self.s.cur.get("hp") or 0)
            return up["outcome"] == "surfaced"
        return True

    def surface_casts(self) -> str:
        """Cast after cast, for as long as each one lands, the magicka lasts and nobody comes. batch1_good_071
        swam among slaughterfish and needed seven decisions for 140 health, with one cast in each (AI-859)."""
        first, lost = self.hp, 0
        try:
            for _ in range(MAX_CASTS):
                before = self.s.cur
                reason = self.surface_cast()
                if reason == "no_gain" and lost < LOST_KEYS and self.not_cast(before):
                    lost += 1  # as on land: the key came too early
                    self.uses.pop()
                    continue
                if reason != "partial":
                    break
                was, left = self.uses[-1]["mp"]
                if not _number(left) or left < was - left or skills._hostiles(self.s.cur, UNDER_FIRE):
                    break
                self.hp = self.s.cur["hp"]  # the next one has to add to this
        finally:
            self.hp = first
        return "partial" if reason in ("unsafe", "no_gain") and self.s.cur.get("mode") == 1 and (
            self.helped() and self.s.cur["hp"] > first) else reason

    def at_last(self, obs: dict[str, Any]) -> bool:
        """Whether a cast beside a foe is better than none, by the shares that count on land. Veyrala had
        46 of 319 health in the lake, then 8, and five seconds between two bites. All five heals were refused
        (AI-1198)."""
        return self.hp <= self.goal * LAST_STAND_HP_FRAC or self.hp <= self.goal * EMERGENCY_HP_FRAC and (
            not skills._hostiles(obs, EMERGENCY_RADIUS))

    def surface_cast(self) -> str:
        """One confirmed self spell at full breath. Never spend a potion or wait for MP. If another spell is
        selected, the heal is looked up in the menu, where the game stands still. batch1_neutral_234 had its
        head out of the water, was told eight times to come up for air, and the session ended over it."""
        if not self.arm_free(afloat=True):
            return "unsafe"
        before = self.s.cur

        def clear(obs: dict) -> bool:
            body = obs.get("body") or {}
            air, full = body.get("breath"), body.get("breath_max")
            return bool(
                obs.get("mode") == 1 and not obs.get("fade_lock") and obs.get("nearby_ok")
                and isinstance(obs.get("nearby"), list) and obs.get("cell_id") == before.get("cell_id")
                and body.get("underwater") == 0 and _number(air) and _number(full) and full > 0
                and air >= full - 0.05 and _number(obs.get("hp")) and obs["hp"] >= self.hp
                and (not danger.assess(obs, getattr(self.s, "turns", []))["in_danger"] or self.at_last(obs))
            )

        if not clear(before):
            return "unsafe"
        if (before.get("possessions") or {}).get("spells_complete") is not True or not (
                known := self.known_heals()):
            return "no_confirmed_spell"
        if not _number(before.get("mp")) or before["mp"] <= 0:
            return "low_magicka"
        if (name := self.selected_heal()) is None:
            if self.choose(False, learned=known) is None:
                return "no_confirmed_spell"
            if (reason := self.settle_controls(afloat=True)) or not clear(self.s.cur):
                return reason or "unsafe"
            if (name := self.selected_heal()) is None:
                return "no_confirmed_spell"
            before = self.s.cur
        self.step("cast")
        for _ in range(4):
            if not clear(self.s.cur) or self.s.cur["hp"] > self.hp:
                break
            self.step("settle", P.SHIM_FPS // 4)
        after = self.s.cur
        self.uses.append({
            "name": name, "hp": [self.hp, after.get("hp")], "mp": [before["mp"], after.get("mp")],
        })
        if not clear(after):
            return "unsafe"
        if after["hp"] <= self.hp:
            return "no_gain"
        return "restored" if after["hp"] >= self.goal - 0.5 else "partial"

    def afloat(self) -> bool:
        return bool(getattr(self.s, "new_game", False) and skills.swims(self.s.cur) and self.s.cur.get(
            "mode") == 1 and _number(self.hp) and 0 < self.hp < self.goal - 0.5)

    def under_fire(self) -> bool:
        """Whether a potion is what helps now."""
        return bool(getattr(self.s, "new_game", False) and "unsafe" in (
            self.stop(), risk(self.s.cur, UNDER_FIRE)) and not skills.swims(self.s.cur) and (
                self.s.magic) and self.may_have_potion())

    def at_once(self) -> str | None:
        """What `run` would answer without doing a thing, by the same checks. None: it would do something."""
        from vibqa.play import preparation

        coming, working = combat_magic.healing_to_come(self.s.cur)
        if self.afloat():
            return "effect_active" if working and self.s.magic and not self.going_under() else None
        if self.under_fire():
            return "effect_active" if working and (
                working >= AT_ONCE or not preparation.nearly_dead(self.s, coming)) else None
        if reason := self.stop():
            return reason
        if working and not self.waits():
            return "effect_active"
        return "silenced" if not working and self.mute() else None

    def waits(self) -> bool:
        """Badly hurt, with nobody about: worth standing still until what she drank has worked."""
        return bool(getattr(self.s, "new_game", False) and self.s.cur["hp"] < HALF * self.goal and not (
            risk(self.s.cur, UNDER_FIRE)))

    def let_it_work(self) -> str | None:
        """rt_life_29 drank its last potion at 28 of 307 health, heard three times that it was still at work,
        and walked on through the ruin with 46 (AI-679). None when it is over and more is needed."""
        for _ in range(WAITS):
            if not combat_magic.healing_to_come(self.s.cur)[1]:
                self.hp = self.s.cur["hp"]  # no longer as near to death as when she began
                return None
            if not self.waits():
                break
            before = self.s.cur
            self.step("settle", P.SHIM_FPS)
            if reason := self.stop():
                return reason
            if self.struck(before):
                return "unsafe"
        return "partial" if self.s.cur["hp"] > self.hp else "effect_active"

    def going_under(self) -> bool:
        """Swimming, nearly dead, and with a potion. The pack stops the game in the water as well.

        batch1_neutral_059 chose its potion with 26 health left and fourteen of them in its pack. It heard
        that nobody can cast while swimming, and died. So it went six times out of six (AI-838)."""
        from vibqa.play import preparation

        return self.afloat() and bool(self.s.magic) and bool(
            combat_magic.healing_potions(self.s, self.s.cur)) and preparation.nearly_dead(
            self.s, combat_magic.healing_to_come(self.s.cur)[0])

    def run(self) -> str:
        surface = self.afloat()
        if surface and self.going_under() or not surface and self.under_fire():
            return self.potion_under_fire()
        if not surface and (reason := self.stop()):
            return reason
        if not self.s.magic:
            return "effects_unknown"
        if combat_magic.healing_to_come(self.s.cur)[1]:
            if surface or not self.waits():
                return "effect_active"
            if reason := self.let_it_work():
                return reason
        if combat_magic.silenced(self.s.cur):
            self.hint = MUTE if self.mute() else SILENCED
            return self.drink_potion() or "no_confirmed_spell"
        if surface:
            reason = self.surface_casts() if self.head_out() else "unsafe"
            self.hint = self.hint or (AT_THE_TOP if reason == "unsafe" else None)
            return reason
        # Allow a previous swing to finish. A key tap during the animation can be lost,
        # but a full-second wind-down after an evade/travel lets pursuers cross the safety
        # radius before the cast starts. At critical health always start responding promptly.
        before, hp = self.s.cur, self.s.cur["hp"]
        start = before.get("pos")
        critical = _number(self.goal) and self.goal > 0 and hp <= self.goal * 0.3
        last_type = next(
            (
                (row.get("action") or {}).get("type")
                for row in reversed(getattr(self.s, "turns", []) or [])
                if row.get("actor") == "model"
            ),
            None,
        )
        self.step(
            "settle",
            P.SHIM_FPS // 10 if critical or not self.fought and last_type not in ("attack", "retreat")
            else P.SHIM_FPS,
        )
        if reason := self.stop():
            return reason
        if self.struck(before):
            return "unsafe"
        if start and self.s.cur.get("pos") and math.dist(start, self.s.cur["pos"]) > skills.ARRIVE_DIST:
            return "displaced"  # e.g. a hit knocked the player off a path while controls were idle
        learned = self.renewable_heals()
        if learned:
            spell = self.choose(False, learned=learned)
            if reason := self.stop():
                return reason
            if spell:
                outcome = self.cast_heal(spell)
                if outcome not in ("low_magicka", "no_confirmed_spell", "no_gain") or self.helped():
                    return outcome
                # A spell that never helped leaves the ordinary consumable fallback available.
                return self.drink_potion() or outcome
        if reason := self.drink_potion():
            return reason
        spell = self.choose(False)
        if reason := self.stop():
            return reason
        return self.cast_heal(spell) if spell else "no_confirmed_spell"


AFLOAT = "You are swimming, and nobody can rest like that. Go to where you can stand first."
AT_THE_TOP = ("In the water a spell works only with your head out, and not while something hurts you. Come "
              "up for air, get away from what bites, and heal again.")


def _refill(session: Any, *, advance_hour: bool) -> dict[str, Any]:
    worker = _Recovery(session)
    before = session.cur.get("mp")
    maximum = (session.cur.get("possessions") or {}).get("max_mp")
    reason = "unavailable"
    hp, max_hp = session.cur.get("hp"), (session.cur.get("possessions") or {}).get("max_hp")
    # An hour of waiting restores health too: a wounded player with full magicka still waits (kvatch sig_p1).
    hurt = _number(hp) and _number(max_hp) and hp < max_hp - 1.0
    if _number(maximum) and maximum > 0 and _number(before):
        if advance_hour and (before < maximum or hurt):
            reason = worker.wait_hour(maximum)
        else:
            reason = worker.recover_magicka(maximum, None, after_heal=True) or "restored"
    if reason == "unsafe" and not worker.hint and skills.swims(session.cur):
        worker.hint = AFLOAT  # onward_try_053 looked for an enemy, twice
    if reason in ("low_magicka", "no_gain") and stunted(session.cur):
        worker.hint = STUNTED
    return dict(
        outcome=reason,
        steps=worker.steps,
        frames=worker.frames,
        mp_before=before,
        mp_after=session.cur.get("mp"),
        target_mp=maximum,
        hp_before=hp,
        hp_after=session.cur.get("hp"),
        **({"hint": worker.hint} if worker.hint else {}),
    )


def recover_magicka(session: Any) -> dict[str, Any]:
    """Wait in ordinary gameplay for the observed magicka pool, with no casts or menu inputs."""
    return _refill(session, advance_hour=False)


def wait_hour(session: Any) -> dict[str, Any]:
    """Use the game's Wait menu to recover magicka. Never activate a bed or retry a refusal."""
    if why := foes.hint(session):  # in combat: the game never allowed it
        return {"outcome": "wait_blocked", "steps": 0, "frames": 0, "hint": why}
    out = _refill(session, advance_hour=True)
    if out["outcome"] == "wait_blocked" and (steps := _close_message(session)):
        # The game's "You cannot wait with enemies nearby" box used to stay open for the next turn.
        out["steps"] += steps
        out["hint"] = foes.no_wait(session)
    if out["outcome"] == "restored" and not out["steps"]:
        # Full magicka passes no time. "restored" here led Haiku to believe an hour had passed while
        # it waited for an NPC's schedule (AI-251 v16e).
        out["outcome"] = "mp_full"
        out["hint"] = (
            "No time passed: wait_hour is only for low magicka. To pass hours for a schedule, "
            "go to a safe place and give wait_hour an \"until\", the hour of the day you want, such as 8."
        )
    return out


def _magic_row(worker: Any, name: str, reach: str) -> dict:
    """The row of a spell, power or scroll in the open magic menu, or {}. The tab of its range shows a list
    that has scrolled past it from the top."""
    rows = menus.rows(worker, "magic", name, tab=f"{reach.capitalize()} magic tab")
    return rows[0] if len(rows) == 1 else {}


def _choose_again(worker: Any, fid: str) -> None:
    """Select the spell she had before a scroll took its place."""
    session = worker.s
    spell = session.magic.describe(fid) or {}
    effects = spell.get("effects") or []
    if not spell.get("name") or not effects:
        return
    if session.cur.get("mode") == 1:
        worker.step("magic")
    if not worker.options("magic"):
        return
    row = _magic_row(worker, spell["name"], effects[0].get("range") or "self")
    if row and not row.get("equipped"):
        worker.click(row)
    if session.cur.get("mode") == 2:
        worker.step("tab")


def charm(session: Any, ref: str) -> dict:
    """Attempt one temporary Charm. Never talk or assume that the effect landed."""
    start = session.cur
    saved = getattr(session, "saved_stats", None)
    offer = _known_charm(start.get("possessions") or {}, session.magic, saved)

    def willing(obs):
        npc = skills._find(obs, ref)
        return (
            obs.get("nearby_ok") and npc and npc["type"] == "NPC_"
            and npc["dead"] == 0 and npc["hostile"] == 0
            and all((obs.get("valid") or {}).get(k) is True for k in ("player", "cell", "target", "im"))
            and not risk(obs) and obs.get("cell_id") and obs["cell_id"] == start.get("cell_id")
            and obs["hp"] >= start["hp"] and _number(obs.get("mp"))
        )

    def aligned(obs):
        return willing(obs) and skills._target_ref(obs) == ref and obs["target"].get("form_type") == 35

    if not offer or not aligned(start):
        return dict(outcome="unavailable", steps=0, frames=0)
    worker = _Recovery(session, "charm")

    before = P.fmt_id(P.parse_hex_id((start.get("possessions") or {}).get("selected_spell")))
    scroll = offer["kind"] == "scroll"
    chosen = False

    def finish(outcome, **more):
        # A chosen scroll takes the place of the spell. Healing and fighting count on the spell being there.
        if chosen and scroll and before and not risk(session.cur):
            _choose_again(worker, before)
        return dict(spell=offer["name"], outcome=outcome, **more, steps=worker.steps, frames=worker.frames)

    worker.step("magic")
    if not worker.options("magic"):
        return finish("interrupted")
    # AI-251 v16i: the full list was scrolled past the powers at its top, so the
    # charm row was never visible and every attempt ended before the cast.
    row = _magic_row(worker, offer["name"], offer["range"])
    cost = (row.get("stats") or {}).get("magicka_cost")
    if cost is None and row and offer["kind"] in ("power", "lesser_power", "scroll"):
        cost = 0
    if not _number(cost) or cost < 0 or cost > start["mp"]:
        worker.step("tab")
        return finish("low_magicka" if _number(cost) and cost > start["mp"] else "unconfirmed_spell")
    if not row.get("equipped"):
        worker.click(row)
        chosen = True
    if not worker.options("magic"):
        return finish("interrupted")
    worker.step("tab")
    for _ in range(10):
        now = session.cur
        if now.get("mode") != 1 or now.get("cell_id") != start["cell_id"] or risk(now):
            return finish("interrupted")
        if not now.get("fade_lock"):
            break
        worker.step("menu_fade", P.SHIM_FPS // 10)
    else:
        return finish("interrupted")
    if not willing(now):
        return finish("target_changed")
    # A close speaker can still be the activation pick while off to one side.
    # Center the view and get a second position sample before spending the power.
    for _ in range(AIMS):  # they walk about: Nanette Don took three steps in that second (AI-915)
        npc = skills._find(now, ref)
        yaw = P.yaw_deg_of(now)
        if yaw is None or P.pitch_deg_of(now) is None:
            return finish("unconfirmed_aim")
        turn = P.compile_action({
            "type": "look", "yaw_deg": P.bearing_deg(now["pos"], yaw, npc["pos"]),
            "pitch_deg": skills.aim_pitch_deg(now, npc, npc["dist"]), "stop_on_target": False,
        }, session.seq)
        now = session.step(turn, "charm_aim")
        worker.steps += 1
        worker.frames += int(now.get("frames_run", 0))
        # A screen fade may begin some frames after the menu closed. It says nothing about the person, and is
        # over by the next sample.
        if not willing(now) or not now.get("frames_run"):
            return finish("target_changed")
        # Schedules resume after the menu closes. A moving speaker can cross
        # the reticle during the cast animation even after a correct initial turn.
        worker.step("speaker_check", P.SHIM_FPS)
        now = session.cur
        if not willing(now) or now.get("fade_lock") or not now.get("frames_run"):
            return finish("target_changed")
        updated = skills._find(now, ref)
        yaw = P.yaw_deg_of(now)
        if (
            aligned(now) and yaw is not None and P.pitch_deg_of(now) is not None
            and math.dist(npc["pos"], updated["pos"]) <= 12
            and abs(P.bearing_deg(now["pos"], yaw, updated["pos"])) <= 10
            and abs(skills.aim_pitch_deg(now, updated, updated["dist"])) <= 12
        ):
            break
    else:
        return finish("unconfirmed_aim")
    book = now.get("possessions") or {}
    if scroll:
        # With a scroll in the hand the game has no selected spell, and the list of spells is incomplete.
        current = _charm_scroll(book, session.magic) if book.get("selected_spell") is None else None
    else:
        current = _known_charm(book, session.magic, saved)
        current = current if current and current.get("selected") else None
    if not current or current["id"] != offer["id"] or now["mp"] < cost:
        return finish("selection_changed")
    before_it = now["mp"]
    worker.step("cast")
    left = session.cur.get("mp")
    if not risk(session.cur) and session.cur.get("cell_id") == start["cell_id"]:
        worker.step("settle", P.SHIM_FPS)
        left = min((v for v in (left, session.cur.get("mp")) if _number(v)), default=None)
    if scroll:
        left = next((row.get("count") for row in (session.cur.get("possessions") or {}).get("items") or ()
                     if P.fmt_id(P.parse_hex_id(row.get("id"))) == offer["id"]), 0)
        return finish("cast_unconfirmed" if left == offer["count"] else "cast", scrolls_left=left)
    # What it cost is gone: it was cast. Each such Charm had counted as a step that failed. So
    # batch1_neutral_120 charmed Nanette Don and went away without the question that it was for (AI-915).
    spent = cost > 0 and _number(left) and before_it - left >= CAST_SHARE * cost
    return finish("cast" if spent else "cast_unconfirmed")


def protect(session: Any) -> dict:
    """Try one offered self shield. Return control on a hit or a change of threat or selection."""
    start = session.cur
    choice = combat_magic.protection(session, start)
    if choice.get("action") != "protect":
        return dict(outcome="already_active" if choice.get("active") else "unavailable", steps=0, frames=0)
    worker = _Recovery(session, "protect")
    fid, name = choice["id"], choice["spell"]
    code = session.magic.describe(fid)["effects"][0]["code"]
    result = dict(spell=name)

    def finish(outcome):
        return dict(**result, outcome=outcome, steps=worker.steps, frames=worker.frames)

    def matches():
        return [r for r in worker.options("magic") if r.get("category") == "Spells" and r["label"] == name]

    worker.step("magic")
    if not matches():
        tabs = [r for r in worker.options("magic") if r["label"] == "Self magic tab"]
        if len(tabs) == 1:
            worker.click(tabs[0])
    rows = matches()
    if not worker.options("magic"):
        return finish("interrupted")
    row = rows[0] if len(rows) == 1 else {}
    cost = (row.get("stats") or {}).get("magicka_cost")
    if not _number(cost) or cost <= 0:
        worker.step("tab")
        return finish("unconfirmed_spell")
    result.update(cost=cost)
    if cost > start["mp"] / 2:
        worker.step("tab")
        return finish("low_magicka")
    if not row.get("equipped"):
        worker.click(row)
    selected = matches()
    if not worker.options("magic"):
        return finish("interrupted")
    worker.step("tab")
    if len(selected) != 1 or not selected[0].get("equipped"):
        return finish("unconfirmed_spell")
    for _ in range(10):
        now = session.cur
        if (
            now.get("mode") != 1 or now.get("cell_id") != start.get("cell_id")
            or not _number(now.get("hp")) or now["hp"] < start["hp"]
        ):
            return finish("interrupted")
        if not now.get("fade_lock"):
            break
        worker.step("menu_fade", P.SHIM_FPS // 10)
    else:
        return finish("interrupted")
    offer = combat_magic.protection(session, now)
    if (
        offer.get("action") != "protect" or offer["id"] != fid or not offer["selected"]
        or cost > now["mp"] / 2
    ):
        return finish("selection_changed")
    worker.step("cast")
    # A cast can land after key release. Never take a second shot or idle through damage.
    for sample in range(5):
        now = session.cur
        result["mp"] = [start["mp"], now.get("mp")]
        if now.get("mode") != 1 or now.get("cell_id") != start["cell_id"]:
            break
        if active := combat_magic.active_shield(now.get("possessions") or {}, fid, code):
            result.update(active)
            return finish("protected")
        if sample == 4 or not _number(now.get("hp")) or now["hp"] < start["hp"]:
            break
        worker.step("settle", P.SHIM_FPS // 4)
    return finish("cast_unconfirmed")


def retreat_spells(obs: dict, magic: Any) -> dict[str, str]:
    """Known, strictly restorative self spells. Only the live menu can confirm a price."""
    book = obs.get("possessions") or {}
    hp, maximum, mp = obs.get("hp"), book.get("max_hp"), obs.get("mp")
    if (
        not magic or book.get("spells_complete") is not True or obs.get("mode") != 1
        or not (_number(hp) and _number(maximum) and 0 < hp < maximum - 0.5)
        or not _number(mp) or mp <= 0 or skills.swims(obs)
    ):
        return {}
    choices = {}
    for row in book.get("spells") or ():
        if not (fid := P.fmt_id(P.parse_hex_id(row.get("id")))):
            continue
        spell = magic.describe(fid)
        if spell.get("kind") == "spell" and spell.get("name") and restores_health(spell.get("effects")):
            choices[fid] = spell["name"].casefold()
    return choices


def advise_heal_spell(visible: dict, obs: dict, magic: Any) -> None:
    """Keep known healing available in the gap before a pursuer comes through."""
    injury = visible["injury"]
    if visible.get("mode") != "game" or not (injury.get("in_danger") or visible.get("pursuit")):
        return
    if not retreat_spells(obs, magic):
        return
    if injury.get("in_danger"):
        injury["moving_heal"] = (
            "retreat with hostile ref and heal=true can attempt one self-heal while "
            "backing away. Allow time for the cast before HP becomes critical."
        )
    else:
        injury["heal_spell"] = "You know a self-heal. Try heal before a pursuer arrives."


def retreat_healing(session: Any, ref: str) -> dict:
    """Try one self-heal during a requested retreat. Never wait for a cast or consume a potion."""
    start = session.cur
    actor = skills._find(start, ref)
    if not (
        actor and actor.get("hostile") == 1 and actor.get("dead") == 0
        and (known := retreat_spells(start, session.magic))
    ):
        return getaway.away(session, ref)
    worker = _Recovery(session)
    worker.one = True
    row = worker.choose(False, learned=set(known.values()))
    prepared = None
    now = session.cur
    selected = (now.get("possessions") or {}).get("selected_spell")
    if (
        row and known.get(selected) == row["label"].casefold()
        and selected in retreat_spells(now, session.magic)
    ):
        prepared = (selected, row["stats"]["magicka_cost"])
        session.heal_cost = float(row["stats"]["magicka_cost"])  # AI-292 attack reserve
    if now.get("cell_id") != start.get("cell_id") or now.get("mode") != 1:
        return {"outcome": "interrupted", "steps": worker.steps, "frames": worker.frames}
    result = skills.retreat(session, ref, healing_spell=prepared)
    result["steps"] += worker.steps
    result["frames"] += worker.frames
    if "healing_attempt" not in result:
        result["healing_skipped"] = True
    elif not result["healing_attempt"].get("cast_landed"):
        # AI-303: say so when the heal never left the hand; the HP change alone hid it.
        result["healing_attempt"]["note"] = (
            "Your heal did not go off: magicka was not spent. Hits can interrupt a cast. Get out of "
            "reach first, or drink a healing potion."
        )
    return result


def emergency(obs: dict[str, Any], goal: float) -> bool:
    """Critical health, foes in view but none in striking reach.

    Haiku v17v (`20261218_164412_ec8a` t19-t30) and DeepSeek v15aq (`20261218_160217_8aed`) both died
    after `heal` was refused as unsafe five to ten times in a row, at 10-25% health with no potion,
    while the foe was 150-230 units away. Never healing is worse than one cast with a foe in view.
    """
    hp = obs.get("hp")
    return bool(
        _number(hp) and _number(goal) and goal > 0 and 0 < hp <= goal * EMERGENCY_HP_FRAC
        and risk(obs) == "unsafe" and not skills.swims(obs) and risk(obs, EMERGENCY_RADIUS) is None
    )


def last_stand(obs: dict[str, Any], goal: float) -> bool:
    """Near death with a foe in striking reach: one heal is still better than none."""
    hp = obs.get("hp")
    return bool(
        _number(hp) and _number(goal) and goal > 0 and 0 < hp <= goal * LAST_STAND_HP_FRAC
        and risk(obs) == "unsafe" and not skills.swims(obs)
    )


STANDOFF_CLOSER = 25.0  # the foe came at least this much closer since the refused heal


def _nearest_hostile(obs: dict[str, Any]) -> float | None:
    dists = [r["dist"] for r in P.nearby_raw(obs) if r.get("hostile") == 1 and r.get("dead") == 0]
    return min(dists) if dists else None


def _standoff(session: Any) -> bool:
    """A refused heal, then no health lost and the foe no closer: it is not coming.

    Haiku v17av (`20261218_230515_f8ca` t4-t8) asked to heal five times at 42 of 144 HP while a
    Boar stood still 274 units away and lower down; every heal was refused and the run stalled.
    """
    before = ui_memory(session).heal_refused
    if not before:
        return False
    hp0, dist0 = before
    hp, dist = session.cur.get("hp"), _nearest_hostile(session.cur)
    return bool(
        _number(hp) and _number(hp0) and hp >= hp0 - 0.5
        and dist is not None and dist0 is not None and dist >= dist0 - STANDOFF_CLOSER
        and not skills.swims(session.cur)
    )


def _recovery(session: Any, enough: float = 1.0) -> tuple[_Recovery, bool, bool, bool]:
    recovery = _Recovery(session)
    recovery.goal *= enough
    new_game = getattr(session, "new_game", False)
    urgent = new_game and emergency(session.cur, recovery.goal)
    desperate = not urgent and new_game and last_stand(session.cur, recovery.goal)
    standoff = not urgent and not desperate and new_game and _standoff(session)
    if urgent:
        recovery.radius = EMERGENCY_RADIUS
    elif desperate:
        recovery.radius = -1.0  # no foe distance stops this one cast
    elif standoff:
        recovery.radius = skills.ATTACK_REACH  # it is not coming: heal unless it is in striking reach
    return recovery, urgent, desperate, standoff


def no_heal_now(session: Any) -> str | None:
    """Why `heal` would do nothing at this moment. rt_shara_45 stood among eight enemies and chose it 24 times
    in a row: refused each time, as they were too close (AI-679)."""
    if not getattr(session, "new_game", False) or not _number((session.cur or {}).get("hp")):
        return None
    if _in_vain_here(session):
        return "under_fire"
    return "low_magicka" if _still_dry(session) else _recovery(session)[0].at_once()


def _still_dry(session: Any) -> bool:
    """The last heal failed for want of magicka, none comes back by itself, and nothing has changed since.
    vanilla_new_good_062 had Astral Vapors, -18 magicka and 542 of 566 health, and chose it 14 times."""
    dry, obs = world_memory(session).dry, session.cur
    return dry is not None and stunted(obs) and _number(obs.get("mp")) and (
        obs["hp"] >= dry[0] - 1.0 and obs["mp"] <= dry[1] + 1.0)


ELSEWHERE = 300.0  # units from where a heal came to nothing


def _in_vain_here(session: Any) -> bool:
    """She healed on this spot, had less health afterwards, and still loses some. batch1_good_041 did so five
    times on a ledge that nobody could walk to, and somebody shot at (AI-809)."""
    cell, at = getattr(session, "_healed_in_vain", None) or (None, None)
    obs = session.cur
    return bool(at and obs.get("pos")) and cell == obs.get("cell_id") and (
        math.dist(at, obs["pos"]) <= ELSEWHERE) and (
        danger.assess(obs, getattr(session, "turns", None) or [])["recent_damage_hp"] > 0)


def drink_under_fire(session: Any) -> dict[str, Any]:
    recovery = _Recovery(session)
    return {"outcome": recovery.potion_under_fire(), "steps": recovery.steps, "frames": recovery.frames,
            "uses": recovery.uses}


def heal(session: Any, *, fought: bool = False, enough: float = 1.0) -> dict[str, Any]:
    new_game = getattr(session, "new_game", False)
    recovery, urgent, desperate, standoff = _recovery(session, enough)
    recovery.fought, before = fought, recovery.hp
    outcome = recovery.run()
    ui_memory(session).heal_refused = (
        (session.cur.get("hp"), _nearest_hostile(session.cur)) if new_game and outcome == "unsafe" else None
    )
    after = session.cur.get("hp")
    world_memory(session).dry = (after, session.cur["mp"]) if outcome == "low_magicka" and _number(
        after) and _number(session.cur.get("mp")) else None
    if outcome != "unsafe" or recovery.uses:  # else she was refused, and nothing is known about the spot
        session._healed_in_vain = (session.cur.get("cell_id"), list(session.cur["pos"])) if (
            outcome == "unsafe" and not recovery.drank and session.cur.get("pos")
            and _number(before) and _number(after) and after <= before) else None
    if recovery.hint:
        extra = {"hint": recovery.hint}
    elif recovery.drank:
        extra = {}  # no cast that failed: she may ask again (see session._heal_spam)
    elif standoff and outcome == "unsafe":
        # AI-283: Haiku v17be (`20261219_012106_c8ca` t182-t188) healed seven times with two Ogres
        # 123 units away. Each heal was refused, but the old text said "Healed", so it stalled.
        dist = _nearest_hostile(session.cur)
        near = f" {dist:.0f} units away" if _number(dist) else ""
        extra = {"refused": (
            f"Heal refused: a foe is{near}, within striking reach. Healing stays refused while it is "
            "this close. Fight it (attack), or move away first (retreat, or leave by a door), then heal."
        )}
    elif standoff:
        extra = {"standoff": (
            "Healed although a foe is in view: your last heal was refused, and since then it has "
            "not come closer and you have lost no health. Watch it; fight or leave if it moves in."
        )}
    elif urgent:
        extra = {"emergency": (
            "Healed with a foe in view because your health was critical. One cast or potion only: "
            "it may close in again. Keep moving toward help or deep water, or fight if it is weak."
        )}
    elif desperate:
        extra = {"emergency": (
            "Last stand: healed with the foe in striking reach because you were nearly dead. "
            "One cast or potion only. Now fight it with your damage spells, or reach guards or water."
        )}
    else:
        extra = {}
    return dict(**extra,
        outcome=outcome,
        steps=recovery.steps,
        frames=recovery.frames,
        hp_before=before,
        hp_after=session.cur.get("hp"),
        target_hp=recovery.goal,
        uses=recovery.uses,
        **({"spell": recovery.spell} if hasattr(recovery, "spell") else {}),
        **({"reserve": recovery.reserve} if recovery.reserve is not None else {}),
    )


KILL_WAIT = os.environ.get("VIBQA_KILL_WAIT", "1") == "1"


LESSON = 1011  # the menu with a lesson of the tutorial, or a notice of its own kind: a text and "Continue"


def _close_message(session: Any) -> int:
    """Dismiss a lone message box (the game's "You cannot wait with enemies nearby"), or a lesson of the
    tutorial. Returns steps."""
    if session.cur.get("mode") != 2:
        return 0
    view = v3.menu_of(session.cur, width=session.opt.width, height=session.opt.height, clean=True)
    lesson = view and session.cur.get("top_menu") == LESSON
    if not view or view["kind"] != "message" and not lesson or len(view["options"]) != 1:
        return 0
    return skills.menu_select(session, view["options"][0]["i"])["steps"]


def restore_after_kill(session: Any) -> dict[str, Any] | None:
    """AI-352: after a kill with no threat in view, wait an hour, which restores health and magicka in full
    (sig_p16 t4011: 74.8 -> 176 HP in one wait inside the gate). A kill used to be followed only by heal
    casts, so the next fight began part-healed (sig_p16: the fatal Scamp fight started at 92 of 176)."""
    obs = session.cur
    book = obs.get("possessions") or {}
    hp, mp, max_hp, max_mp = obs.get("hp"), obs.get("mp"), book.get("max_hp"), book.get("max_mp")
    if not all(_number(v) for v in (hp, mp, max_hp, max_mp)):
        return None
    if (hp >= max_hp - 1.0 and mp >= max_mp - 1.0) or risk(obs) or obs.get("mode") != 1:
        return None
    out = wait_hour(session)
    if out["outcome"] in ("wait_blocked", "wait_unconfirmed"):
        steps = _close_message(session)
        out["steps"] += steps
        out["message_closed"] = bool(steps)
    return out


def _recovery_window(session: Any) -> bool:
    """Retry a missed heal behind cover, or between shots from a distant lone archer."""
    obs = session.cur
    pos = obs.get("pos")
    if (not pos or not obs.get("nearby_ok") or obs.get("fade_lock") or risk(obs)
            or session.pursuit.pending(obs)):
        return False
    archers = 0
    for foe in obs.get("nearby") or ():
        if not foe.get("hostile") or foe.get("dead") or not foe.get("pos"):
            continue
        distance = math.dist(pos, foe["pos"])
        if distance < 650:
            return False
        if distance < 1500 and foe.get("los") != 0:
            if distance < 1000 or foe.get("strat") != 2:
                return False
            archers += 1
    return not archers or (archers == 1 and (obs.get("mp") or 0) >= 22)


def _finish_recovery(session: Any, result: dict) -> None:
    """An attack's follow-through can swallow the first heal key (sig_c06 t4629)."""
    first = result["care"]
    cell = session.cur.get("cell_id")
    prior = first
    for _ in range(8):
        # A heal may stop at its cast limit or after one critical-health cast.
        # Allow one missed attempt but never let consecutive misses pin the player.
        if (prior.get("outcome") not in ("partial", "cast_limit", "low_magicka", "no_gain", "unsafe")
                or session.cur.get("cell_id") != cell or not _recovery_window(session)):
            break
        hp = session.cur["hp"]
        if hp >= target_hp(session.cur, session.peak_hp) - 0.5:
            break
        if hp <= prior["hp_before"] and (prior is not first or hp < prior["hp_before"] - 5):
            break
        recovered = heal(session)
        result.setdefault("followup_heals", []).append(recovered)
        for key in ("steps", "frames"):
            result[key] += recovered[key]
        prior = recovered


HELP_FIRST = 0.5  # with this share of her health a friend in a fight comes before her own wounds


def friend_needs_her(session: Any) -> bool:
    """Somebody near is attacked, and she is well enough to help. At Odiil Farm onward_try_039 healed twice,
    at 233 and 228 of 236, ten seconds in all, while goblins were at Rallus and Antus. Both died (AI-460)."""
    hp = session.cur.get("hp")
    return _number(hp) and hp >= HELP_FIRST * target_hp(session.cur, session.peak_hp) and any(
        (a.get("away") == reach.FRIEND or a.get("at_companion")) and not a.get("dead")
        for a in session.cur.get("nearby") or ())


def _after_kill(session: Any, result: dict[str, Any]) -> None:
    if result["outcome"] != "killed" or risk(session.cur) or friend_needs_her(session):
        return
    if KILL_WAIT and getattr(session, "new_game", False):
        waited = restore_after_kill(session)
        if waited is not None:
            result["wait"] = waited
            for key in ("steps", "frames"):
                result[key] += waited[key]
            if waited["outcome"] == "restored" or session.cur.get("mode") != 1:
                return
    enough = WELL if heals_on_the_go(session, session.cur) else 1.0
    if session.cur["hp"] < enough * target_hp(session.cur, session.peak_hp) - 0.5 and not risk(session.cur):
        recovery = heal(session, fought=True, enough=enough)
        result["care"] = recovery
        for key in ("steps", "frames"):
            result[key] += recovery[key]
        if os.environ.get("VIBQA_DUEL_RECOVER") == "1" and engagement.enabled(session):
            _finish_recovery(session, result)


def _check_equipment(session: Any, result: dict, cell: str | None) -> None:
    """Inspect wear periodically, after healing. Never open the repair menu under fire."""
    if (os.environ.get("VIBQA_DUEL_REPAIR") != "1" or result.get("outcome") != "killed"
            or (getattr(session, "goal", None) or {}).get("id") != "kvatch_sigil"):
        return
    memory = ui_memory(session)
    memory.kills_since_inspection += 1
    if memory.kills_since_inspection < 5:
        return
    from vibqa.play import belongings

    obs = session.cur
    book = obs.get("possessions") or {}
    if (not cell or obs.get("cell_id") != cell or not _recovery_window(session)
            or not _number(book.get("max_hp")) or obs["hp"] < book["max_hp"] - 1
            or not book.get("items_complete") or not belongings.item_count(book, 0xC)
            or danger.assess(obs, session.turns)["in_danger"]):
        return
    for actor in obs.get("nearby") or ():
        if actor.get("hostile") and not actor.get("dead") and (
            actor.get("los") or not actor.get("pos") or math.dist(actor["pos"], obs["pos"]) <= 2000
        ):
            return
    from vibqa.play import chores

    # The same rule as the repair action: every worn piece below WORN_DOWN, in one visit. This check had
    # limits of its own (75 for the sword, 60 for armor) and stopped after one piece (shara_kv_full2).
    result["maintenance"] = done = chores.mend_worn(session)
    if done["outcome"] not in ("hammer_unavailable", "interrupted"):
        memory.kills_since_inspection = 0  # refused with an enemy about: ask again after the next kill
    for key in ("steps", "frames"):
        result[key] += result["maintenance"][key]


def _duel_mode(session: Any) -> bool:
    import os

    opt = getattr(session, "opt", None)
    return (
        getattr(opt, "decision_mode", "") in P.SITUATIONAL
        and os.environ.get("VIBQA_OBS_EXT") == "1"
        and os.environ.get("VIBQA_DUEL", "1") == "1"
    )


def no_fight(session: Any, ref: str) -> dict[str, Any] | None:
    from vibqa.play import duel

    return duel.refusal(session, ref)


def attack(session: Any, ref: str, style: str = "auto") -> dict[str, Any]:
    """The fight, and how it ended for the one she was sent against. One that got too much for her goes on
    with whoever follows, and "killed" was said of that one: the Dremora Elara had been sent against stood
    there with two thirds of its health (AI-888)."""
    result = _attack(session, ref, style)
    fought = P.parse_hex_id(result.pop("fought", None) or ref)
    if result.get("outcome") != "killed" or fought == P.parse_hex_id(ref):
        return result
    from vibqa.play import duel

    asked = duel._raw(session.cur, ref)
    if asked is not None and asked.get("dead") == 1:
        return result
    result["outcome"] = "other_killed"
    also = result.setdefault("also_killed", [])
    if P.fmt_id(fought) not in also:
        also.append(P.fmt_id(fought))
    name_of = getattr(session, "name_of", lambda *_: None)
    died, left = duel._raw(session.cur, P.fmt_id(fought)) or {}, asked or {}
    share = round(100 * left["hp"] / left["hp_base"]) if left.get("hp_base") and "hp" in left else None
    result["hint"] = (
        f"{name_of(P.fmt_id(fought), died.get('base')) or 'Another one'} is dead. "
        f"{name_of(ref, left.get('base')) or 'The one you attacked'}, whom you attacked, is alive"
        + (f" with {share} % of its health." if share is not None else " and out of sight."))
    return result


def _attack(session: Any, ref: str, style: str) -> dict[str, Any]:
    """From a distance while there is a staff with a shot left in it (ranged.py), and then with the blade."""
    if style not in ("tactical", "guarded", "backpedal", "auto", "duel") or not _duel_mode(session):
        return _strike(session, ref, style)
    from vibqa.play import duel, ranged

    shot = ranged.fight(session, ref)
    if shot is None:
        return _strike(session, ref, style)
    left = duel.hostiles(session.cur, ranged.ALL) if shot["outcome"] in ranged.TO_BLADE else []
    if not left:
        if shot["outcome"] == "killed":
            _after_kill(session, shot)
        return shot
    if (duel._raw(session.cur, ref) or {}).get("dead") == 1 or duel._raw(session.cur, ref) is None:
        ref = min(left, key=lambda e: math.dist(e["pos"], session.cur["pos"]))["ref"]
    result = _strike(session, ref, style)
    result.setdefault("fought", ref)
    result["before_that"] = {k: shot[k] for k in ("outcome", "with", "shots", "shots_left", "dealt", "kills")}
    for key in ("steps", "frames"):
        result[key] = result.get(key, 0) + shot[key]
    return result


def _strike(session: Any, ref: str, style: str) -> dict[str, Any]:
    # Guarded casts damage spells too, with the shield up between casts. DeepSeek v15bb
    # (`20261218_185342_52e7` t69) trained Block with a 4-damage sword swing against a 60-health
    # Timber Wolf while carrying Cold Touch (15), lost 52 HP for 18% of the wolf and fled.
    if style in ("tactical", "guarded", "backpedal", "auto") and _duel_mode(session):
        style = "duel"  # AI-352: situation-v1 with the combat sensors fights with the duel controller
    if style == "duel":
        # AI-352: the reactive melee controller (foe action, facing and reach read every few frames).
        from vibqa.play import duel as _duel

        pulled = _duel.pull(session, ref)  # AI-352: take it through a door, away from its sleeping kin
        if pulled is not None and pulled["outcome"] != "pulled":
            return pulled
        walked = None if pulled else approach.to(session, ref)
        if walked and (session.cur.get("mode") != 1 or approach.lost(session, _duel._raw(session.cur, ref))):
            return {**walked, "approach": walked["outcome"]}  # no way there either, or something came up
        result = _duel.duel(session, (pulled or {}).get("first") or ref)
        if walked:
            result["approach"] = walked["outcome"]
            for key in ("steps", "frames"):
                result[key] += walked[key]
        result["fought"] = (pulled or {}).get("first") or ref
        if pulled is not None:
            result["pull"] = dict(pulled["pull"])
            if pulled.get("abort"):
                result["pull"]["abort"] = pulled["abort"]  # crossing vetoed at the door: the audit sees why
            for key in ("steps", "frames"):
                result[key] += pulled[key]
        if _number(session.cur.get("hp")) and session.cur["hp"] <= 0:
            return result  # The death animation can leave the game in play mode for several steps.
        if result["outcome"] == "outnumbered" or (result["outcome"] == "hp_low" and result.get("door")):
            # AI-352: under the engagement planner an hp_low exit carries the verified way back to cleared
            # ground; take it here instead of handing a live fight to the model.
            cell0, here = session.cur.get("cell_id"), _duel.space(session.cur)
            # AI-352: two or more on us and losing. Through the door, fight whoever follows alone; with
            # nobody following, wait there to full health before the model comes back for them.
            esc = _duel.escape(session, result["door"])
            result["escape"] = {k: v for k, v in esc.items() if k not in ("steps", "frames")}
            for key in ("steps", "frames"):
                result[key] += esc[key]
            if esc["outcome"] == "pulled":
                # sig_p44 t5282-t5559: both Blood Feast beasts followed through the door three times in a
                # row; each follow-up duel left "outnumbered" again and the ping-pong took 166 HP to 0 with
                # nothing dealt. A foe that follows through doors is not shaken off by another: fight it.
                combat_memory(session).door_followers.add(esc["first"])
                _duel.leave_behind(session, result.get("engaged") or [], here)  # the others may come yet
                second = _duel.duel(session, esc["first"])
                second["fought"] = esc["first"]
                if second["outcome"] == "killed":  # one less: this is no running to and fro
                    combat_memory(session).escapes.pop(str(cell0), None)
                second["escape"] = result["escape"]
                second["before"] = {k: result.get(k) for k in ("outcome", "engaged", "projected_left")}
                for key in ("steps", "frames"):
                    second[key] += result[key]
                result = second
            elif (esc["outcome"] not in ("escaped", "menu_opened")
                  and str(session.cur.get("cell_id")) == str(cell0) and session.cur.get("mode") == 1
                  and (near := _duel.hostiles(session.cur, 1500.0))):
                # sig_p47 t3114-t3144: the walk to the door failed (escape_timeout) with both foes on us;
                # control went back to the model, which walked through a door with them anyway. Still in
                # the same cell with them close: fight on, and do not run from these two again.
                followers = combat_memory(session).door_followers
                followers.update(result.get("engaged") or [])
                ppos = session.cur.get("pos") or [0, 0, 0]
                nearest = min(near, key=lambda e: _duel._d3(ppos, e["pos"]))
                second = _duel.duel(session, P.fmt_id(P.parse_hex_id(nearest["ref"])))
                second["fought"] = nearest["ref"]
                second["escape"] = result["escape"]
                second["before"] = {k: result.get(k) for k in ("outcome", "engaged", "projected_left")}
                for key in ("steps", "frames"):
                    second[key] += result[key]
                result = second
            elif esc["outcome"] == "escaped":
                if (waited := restore_after_kill(session)) is not None:
                    result["wait"] = waited
                    for key in ("steps", "frames"):
                        result[key] += waited[key]
        if not (SURVIVAL_LAB and getattr(getattr(session, "opt", None), "lab", False)):
            cell = session.cur.get("cell_id")
            _after_kill(session, result)
            _check_equipment(session, result, cell)
        return result
    use_magic = style in ("auto", "guarded", "backpedal", "tactical")
    spell, steps, frames = combat_magic.prepare(session, ref) if use_magic else (None, 0, 0)
    if session.cur.get("mode") != 1:
        return dict(outcome="menu_opened", steps=steps, frames=frames)
    # Fight lab (AI-276), Clannfear Runt from Haiku v17as's save, 4 trials per style: melee lost every
    # time (21 of 144 HP left), guarded won with 117 left, backpedal won with 130-131 left and
    # fastest. So "auto" fights a creature with backpedal; people and other targets keep the old way.
    foe = skills._find(session.cur, ref) or {}
    if (
        style == "auto" and getattr(session, "new_game", False) and foe.get("type") == "CREA"
        and foe.get("hostile") == 1 and foe.get("dead") == 0 and not skills.swims(session.cur)
    ):  # backpedal refuses a target that is not hostile (fish, a grazing deer)
        style_used = "backpedal"
    else:
        style_used = style
    if style_used == "tactical":
        result = skills.attack(session, ref, spell, tactical=True)
    elif style_used == "guarded":
        result = skills.attack(session, ref, spell, guarded=True)
    elif style_used == "backpedal":
        result = skills.attack(session, ref, spell, backpedal=True)
        if style == "auto":
            result["style"] = "backpedal (auto against a creature)"
    else:
        result = skills.attack(session, ref, spell) if spell else skills.attack(session, ref)
    if style != "auto":
        result["style"] = style
    result["steps"] += steps
    result["frames"] += frames
    if (
        result["outcome"] == "killed"
        and not risk(session.cur)
        and not friend_needs_her(session)
        and session.cur["hp"] < target_hp(session.cur, session.peak_hp) - 0.5
    ):
        recovery = heal(session, fought=True)
        result["care"] = recovery
        for key in ("steps", "frames"):
            result[key] += recovery[key]
    return result
