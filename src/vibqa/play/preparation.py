"""Getting a naturally played character ready for Kvatch (AI-364).

`view` shows how ready the character is and what it can do about it here. `refusal` holds the firm rules: no
bought healing potions, a good level-up choice, no Kvatch before it is ready. Both act only for a goal whose
success is `{"ready": true}`. Numbers come from `readiness`, which reads the game and the last save.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from typing import Any

from vibqa.play import (
    afoot,
    belongings,
    bonuses,
    disarmed,
    errands,
    foes,
    hazards,
    heels,
    keeper,
    kit,
    leveling,
    potions,
    readiness,
    trip,
    world_map,
)
from vibqa.play import protocol as P
from vibqa.play.combat import combat_memory
from vibqa.play.nav.memory import door_memory
from vibqa.play.state import world_memory
from vibqa.play.ui.memory import ui_memory

SHOWN = 3  # gaps named each turn
LOOT_REACH = 1500.0
LOW_SPARE = 40  # carry weight left at which a trip to storage pays

HOW = {
    "health": "Raise Endurance at every level-up until it is 100: each level adds a tenth of it.",
    "skills": "Skills rise by use: cast your heal at full magicka, fight with the blade, wear heavy armor.",
    "gear": "Search armed enemies you defeat and unowned chests. Buy only what looting has not turned up.",
    "condition": "In town pay a smith. In the field use your hammers on what is below 90 percent. "
                 "From Armorer 75 on they take it above full, to 125: more damage, better armor.",
    "potions": "Gather 10 or more of each ingredient (5 below Alchemy 25), then brew the batch. "
               "Only your own brews count.",
    "hammers": "Look in barrels, crates and on bodies, and in the guild basements once you are a member.",
    "weight": "Put spares in a container you have tested. Drop or sell what you will not use.",
    "heal_spell": "Learn Heal Major Wounds in a Mages Guild. It needs Restoration 25 and heals 25 a cast.",
    "shield_spell": "Learn Protect from a mage. It is a cheap Alteration spell.",
}


def active(goal: dict[str, Any] | None) -> bool:
    return ((goal or {}).get("success") or {}).get("ready") is True


def career(session: Any) -> bool:
    """Whether a character's own career is played, in whichever part. What it may drink, when it saves and
    what it does where the game refuses to wait is no matter of the part (AI-415, AI-417, AI-419)."""
    return active(getattr(session, "goal", None)) or getattr(session, "new_game", False) is True


def potions_allowed(session: Any) -> bool:
    """The user's rule for this campaign: a healing potion only when nearly dead. Magic heals first. In every
    part of it: at Kvatch onward_try opened her pack at 42% health, and left it seven decisions later."""
    return not career(session) or nearly_dead(session)


def nearly_dead(session: Any, coming: float = 0.0) -> bool:
    """`coming`: health that what she has drunk will still restore."""
    obs = getattr(session, "cur", None) or {}
    hp, full = obs.get("hp"), (obs.get("possessions") or {}).get("max_hp")
    if not isinstance(hp, (int, float)) or not full or (hp := hp + coming) <= NEARLY_DEAD * full:
        return True
    # "Or predicted to die": each foe in reach beyond the first is another blow before a cast is done.
    return hp <= full * min(MOST_AT_RISK, NEARLY_DEAD + AT_RISK_EACH * max(0, len(threats(obs)) - 1))


def threats(obs: dict[str, Any], reach: float | None = None) -> list[dict[str, Any]]:
    reach = reach or IN_REACH
    return [r for r in P.nearby_raw(obs) if r["hostile"] and not r["dead"] and r["dist"] <= reach]


def note_foes(session: Any, obs: dict[str, Any]) -> None:
    """When each living enemy was last seen, in game frames."""
    memory, now = ui_memory(session), obs.get("world_frame")
    if type(now) is not int:
        return
    if memory.foes_since is None:
        memory.foes_since = now
    for r in P.nearby_raw(obs):
        if r["dead"]:
            memory.foes_seen.pop(r["ref"], None)
        elif r["hostile"]:
            memory.foes_seen[r["ref"]] = now


def note_doors(session: Any, before: dict[str, Any], after: dict[str, Any]) -> None:
    """Count the doors in a row that the same enemies came through behind the player."""
    now = after.get("world_frame")
    if type(now) is not int:
        return
    book = door_memory(session).followed
    if book and not 0 <= now - book["frame"] <= FOLLOW_FRAMES:
        book.clear()
    if before.get("cell_id") != after.get("cell_id"):
        if not (P.is_interior(before) or P.is_interior(after)):
            return  # ordinary walking over an exterior cell boundary
        # Only a confirmed arrival counts towards the next crossing. Followers can load separately.
        last = book.get("arrived", {})
        pending = {r["ref"]: last.get(r["ref"], 0) + 1 for r in threats(before, 1500.0)}
        book.update(pending=pending, arrived={}, frame=now)
    if not book:
        return
    for r in P.nearby_raw(after):
        ref = r["ref"]
        if r["dead"]:
            book["pending"].pop(ref, None)
            book["arrived"].pop(ref, None)
        elif ref in book["pending"] and r["hostile"] and r["dist"] <= 1500:
            book["arrived"][ref] = book["pending"].pop(ref)
            book["frame"] = now


def stand(session: Any, obs: dict[str, Any]) -> str | None:
    """nat_01_x crossed the same doorway 15 times in 65 decisions without separating two bandits."""
    book = door_memory(session).followed
    now = obs.get("world_frame")
    if not book or type(now) is not int or not 0 <= now - book["frame"] <= FOLLOW_FRAMES:
        return None
    foes = threats(obs, 1500.0)
    count = max((book["arrived"].get(f["ref"], 0) for f in foes), default=0)
    if count < 2:
        return None
    advice = f"A pursuer followed you through {count} doors. Going back may bring it along again."
    if all(type(f["hp"]) in (int, float) and 0 < f["hp"] < float("inf") for f in foes):
        left = sorted(f["hp"] for f in foes)
        health = " and ".join(f"{h:.0f}" for h in left)
        advice += f" Nearby enemies have {health} health left."
        if sum(left) < (obs.get("hp") or 0):
            return advice + " That is less than yours in all. Turn and attack the nearest one, shield up."
    return advice + " Fight with your back to the door and heal when none is in reach."


def followed(session: Any, ref: str) -> bool:
    """Whether another enemy was about in the last minute. nat_01_x fled three bandits through a door, saw
    one of them on the other side, and took its armor off to practice on it. The others came through a second
    later."""
    now, since = (session.cur or {}).get("world_frame"), ui_memory(session).foes_since
    if type(now) is int and type(since) is int and now - since < FOLLOW_FRAMES:
        return True  # just loaded: a save made at a door does not say who was behind it (nat_01_x_t01672)
    return type(now) is int and any(
        r != ref and 0 <= now - at < FOLLOW_FRAMES for r, at in ui_memory(session).foes_seen.items())


def develops(goal: dict[str, Any] | None) -> bool:
    """A goal that develops the character: a level to reach, or readiness."""
    return bool(((goal or {}).get("success") or {}).get("reach_level")) or active(goal)


def _short(name: str, row: dict[str, Any]) -> str:
    """What is there now against what is needed, in a few words."""
    have, target = row["have"], row["target"]
    if name == "skills":
        return ", ".join(f"{k} {v}" for k, v in row["missing"].items())
    if name == "gear":
        return ", ".join(f"{slot}: {held}" for slot, held in row["missing"].items()) or "unread"
    if have is None:
        return "not read yet"
    if name == "potions":
        return f"{have['count']}/{target['count']} brewed, restoring {have['health']}/{target['health']}"
    if name == "shield_spell":
        return "none known"
    unit = "%" if name == "condition" else ""
    return f"{have:.0f}{unit}/{target}{unit}"


GLUT = 20  # of one kind in the pack: no more of it is picked


def glut(session: Any) -> set[str]:
    """Ingredient IDs there is more than enough of. nat_01_zzk passed over an inn's ham to pick mushrooms it
    already had 43 of, in six rounds."""
    ingredients = getattr(getattr(session, "magic", None), "ingredients", None) or {}
    if not active(getattr(session, "goal", None)):
        return set()
    held = belongings._ingredient_counts((getattr(session, "cur", None) or {}).get("possessions") or {})
    return {fid for fid, n in held.items() if fid in ingredients and n >= GLUT}


def _plants(obs: dict[str, Any], session: Any) -> int:
    """Unpicked plants gather would visit. Whether one yields anything is not known."""
    from vibqa.play.gather import GATHER_RADIUS

    tried = set(getattr(getattr(session, "progress", None), "plants", ()) or ())
    tried.update(world_memory(session).gathered_plants)
    harvests = getattr(getattr(session, "magic", None), "harvests", {}) or {}
    enough = glut(session)
    rows = [r for r in P.nearby_raw(obs) if r["type"] == "FLOR" and r["base"] in harvests
            and r["ref"] not in tried and not r["destroyed"] and harvests[r["base"]][0] not in enough
            and math.dist(obs["pos"][:3], r["pos"][:3]) <= GATHER_RADIUS]
    return len(rows) - len(hazards.trapped(session, obs, rows)) if rows else 0
SPAR_HEALTH = 0.7  # share of full health to start with
FULL_BATCH, PRACTICE_BATCH, PRACTICE_BELOW = 10, 5, 25
NEARLY_DEAD = 0.25  # share of full health at which a potion may be drunk outside a duel
AT_RISK_EACH, MOST_AT_RISK, IN_REACH = 0.08, 0.45, 350.0  # added for each enemy in reach but one
FOLLOW_FRAMES = 3600  # a minute
FAR_FOE = 700.0  # an enemy farther off than this has not reached us
BREW_LOOK = 6  # pairs whose plants are looked up
PICK_COST = 1500.0  # game units of walking one more ingredient is worth
UNKNOWN_WALK = 60000.0


def _bodies(obs: dict[str, Any], session: Any) -> list[dict[str, Any]]:
    """Dead foes near enough to search that the player has not opened, nearest first."""
    opened = combat_memory(session).opened_bodies
    return sorted((r for r in P.nearby_raw(obs) if r["type"] in ("NPC_", "CREA") and r["dead"]
                   and r["dist"] <= LOOT_REACH and r["ref"] not in opened), key=lambda r: r["dist"])


def batch_size(session: Any) -> int:
    """How many of each ingredient to have before brewing. The user's rule is ten, and five while a
    preparation campaign only practices, below Alchemy 25 (2026-12-22)."""
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Alchemy")
    if active(getattr(session, "goal", None)) and type(rank) is int and rank < PRACTICE_BELOW:
        return PRACTICE_BATCH
    return FULL_BATCH


MIND_BATCH = 3  # of each, while the level still needs Intelligence


def _altogether(held: dict[str, int], pairs: list[list[str]]) -> int:
    """Potions that all the pairs make together, taking the largest first."""
    left, total = dict(held), 0
    while pairs:
        best = max(pairs, key=lambda p: min(left.get(n, 0) for n in p))
        n = min(left.get(x, 0) for x in best)
        if n <= 0:
            break
        for x in best:
            left[x] -= n
        total += n
    return total


def mind_short(session: Any) -> bool:
    """Whether Intelligence gains are worth brewing, gathering and shopping for."""
    saved = leveling.current(session)
    level = leveling.plan(saved)
    return active(getattr(session, "goal", None)) and "Intelligence" in (
        (level.get("open") or level).get("need") or {}) and "Intelligence" not in _by_the_way(session, saved)


def _by_the_way(session: Any, saved: dict[str, Any]) -> frozenset[str]:
    return leveling.by_the_way(saved, readiness.own_life(session) and readiness.report(
        session, getattr(session, "cur", None) or {})["ready"])


MORTAR = "Novice Mortar & Pestle"


def no_mortar(session: Any) -> str:
    """What comes before any brewing when she has nothing to brew with, or "". onward_try_023 put its mortar
    into a crate before Kvatch and never went back. In the 21 sessions after that it gathered 22 times for
    potions that it could not brew, and died without one (AI-479)."""
    magic, source = getattr(session, "magic", None), (session.cur or {}).get("possessions") or {}
    if getattr(session, "_packing", False) is True:  # she leaves it behind on purpose, for Kvatch
        return ""
    if not getattr(magic, "mortars", None) or source.get("items_complete") is not True or (
            belongings._mortar_held(source, magic)):
        return ""
    boxes = ((getattr(session, "_stash", None) or {}).get("containers") or {}).values()
    at = next((box.get("place") for box in boxes if box.get("state") == "trusted" and any(
        "mortar" in str(i.get("name")).casefold() for i in (box.get("items") or {}).values())), None)
    return ("You have no mortar and pestle, and without one nothing can be brewed. "
            + (f"Yours is in your storage at {at}. " if at else "")
            + f"A survey for \"{MORTAR}\" names the nearest merchant who sells one, for a few gold. ")


MATE_PILES = 10, 5  # of one kind in the pack, before she looks for what goes with it. The large ones first


def mates(session: Any) -> dict[str, str]:
    """What brews with a pile she already carries, and which pile, while the level waits for Intelligence.

    onward_try_016 had 24 Viper's Bugloss Leaves, 23 Bergamot Seeds and 20 Fly Amanita Caps, and nothing to
    brew. It asked three innkeepers for food that restores fatigue, two pieces each, and searched for healing
    plants with 21 potions in the pack. Carrots, garlic and arrowroot were what it needed."""
    ingredients = getattr(getattr(session, "magic", None), "ingredients", None) or {}
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Alchemy")
    if not ingredients or type(rank) is not int or not mind_short(session):
        return {}
    slots = min(4, 1 + rank // 25)
    cache = ui_memory(session).pairs
    if slots not in cache:
        cache[slots] = [p["ingredients"] for p in belongings.carried_pairs(
            ingredients, dict.fromkeys(ingredients, 1), slots, limit=10**6)]
    held: dict[str, int] = {}
    for fid, n in belongings._ingredient_counts((session.cur or {}).get("possessions") or {}).items():
        if fid in ingredients:
            held[ingredients[fid][0]] = held.get(ingredients[fid][0], 0) + n
    found: dict[str, str] = {}
    for least in MATE_PILES:
        for pair in cache[slots]:
            for mate, pile in (pair, pair[::-1]):
                most = held.get(found.get(mate, ""), 0)
                if held.get(mate, 0) < MATE_PILES[-1] and held.get(pile, 0) >= max(least, most + 1):
                    found[mate] = pile
        if found:
            break
    return found


def potions_met(session: Any) -> bool:
    return bool((readiness.report(session, session.cur)["needs"].get("potions") or {}).get("met"))


def mates_note(session: Any) -> str:
    """Three piles in the pack and what goes with each, plants before what only monsters and shops have."""
    grows = {name: bool(plants) for name, _, plants in getattr(
        getattr(session, "magic", None), "ingredients", {}).values()}
    piles: dict[str, list[str]] = {}
    for mate, pile in sorted(mates(session).items(), key=lambda row: (not grows.get(row[0]), row)):
        piles.setdefault(pile, []).append(mate)
    return "; ".join(f"{pile} with {', '.join(names[:4])}" for pile, names in list(piles.items())[:3])


def nearest_batch(session: Any) -> str:
    """The pair in her pack that lacks the least for a batch, or "".

    onward_try_045 had 11 Aloe Vera Leaves and 8 Lady's Mantle Leaves. It was told what else goes with Aloe,
    by the alphabet: Alocasia Fruit, Ambrosia (AI-484)."""
    ingredients = getattr(getattr(session, "magic", None), "ingredients", None) or {}
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Alchemy")
    if not ingredients or type(rank) is not int:
        return ""
    counts = belongings._ingredient_counts((session.cur or {}).get("possessions") or {})
    held: dict[str, int] = {}
    for fid, n in counts.items():
        if fid in ingredients:
            held[ingredients[fid][0]] = held.get(ingredients[fid][0], 0) + n
    held = {n: has - min(has, errands.saved(session).get(n, 0)) for n, has in held.items()}
    stock = batch_size(session)
    pairs = [p for p in belongings.carried_pairs(ingredients, counts, min(4, 1 + rank // 25), limit=10**6)
             if stock <= 2 * min(held.get(n, 0) for n in p["ingredients"]) < 2 * stock]
    if not pairs:
        return ""
    best = min(pairs, key=lambda p: (sum(max(0, stock - held[n]) for n in p["ingredients"]),
                                     "Restore Health" not in p["effects"]))
    lacks = " and ".join(f"{stock - held[n]} more {n}" for n in best["ingredients"] if held[n] < stock)
    have = " and ".join(f"{held[n]} {n}" for n in best["ingredients"])
    return f"Nearest to a batch: {have} ({', '.join(best['effects'])}). It takes {lacks}. "


def wanted_now(session: Any) -> frozenset[str]:
    """Effects that a quest cannot go on without, and no potion in the pack has. The batch of ten is a rule
    for stock. batch1_good_188 was shut in at Vitharn with nine Motherwort Sprigs, needed one potion of
    Invisibility, and was refused it for want of a tenth."""
    from vibqa.play import potions, quest_guide

    if not quest_guide.wants_unseen(session) or any(
            potions.UNSEEN in p["effects"] for p in potions.carried(session.cur or {}, session.magic)):
        return frozenset()
    return frozenset({potions.UNSEEN})


def _batches(session: Any, source: dict[str, Any]) -> list[tuple[int, dict[str, Any]]]:
    """Carried pairs with a full batch of both, as (potions it makes, pair)."""
    magic = getattr(session, "magic", None)
    ingredients = getattr(magic, "ingredients", None)
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Alchemy")
    if not ingredients or type(rank) is not int or not belongings._mortar_held(source, magic):
        return []
    counts = belongings._ingredient_counts(source)
    held: dict[str, int] = {}
    for fid, n in counts.items():
        if fid in ingredients:
            held[ingredients[fid][0]] = held.get(ingredients[fid][0], 0) + n
    keep = errands.saved(session)
    held = {n: has - min(has, keep.get(n, 0)) for n, has in held.items()}
    stock = batch_size(session)
    pairs = belongings.carried_pairs(ingredients, counts, min(4, 1 + rank // 25), limit=10**6)
    made = [(min(held.get(n, 0) for n in p["ingredients"]), p) for p in pairs]
    # Healing first. A plant that will heal at a higher rank is kept for that while anything else will do.
    heals = {name for name, effects, *_ in ingredients.values()
             if any(e.get("effect") == "Restore Health" for e in effects[:2])}

    wanted = wanted_now(session)

    def order(m: tuple[int, dict[str, Any]]) -> tuple[bool, bool, bool, int]:
        healing = "Restore Health" in m[1]["effects"]
        later = not healing and not heals.isdisjoint(m[1]["ingredients"])
        return wanted.isdisjoint(m[1]["effects"]), not healing, later, -m[0]

    # nat_01_zv needed nine more Intelligence gains and could brew 44 potions from three to seven of each.
    # One brew action goes through all of them, so small batches cost nothing. Healing plants wait for ten.
    # Ones and twos count too when they add up to a batch: food_live_02 held forty foods and brewed eight.
    small = stock
    if mind_short(session):
        begun = ui_memory(session).brew_on
        enough_all = _altogether(held, [p["ingredients"] for _, p in made]) >= FULL_BATCH
        small = 1 if begun or enough_all else min(stock, MIND_BATCH)

    # The user's rule is ten for each brewing. One pile may meet several smaller kinds, if together they make
    # ten potions or all that are still missing: 24 Cairn Bolete Caps with ham, venison and a few leaves.
    healing = {n for _, p in made if "Restore Health" in p["effects"] for n in p["ingredients"]}
    piles = sorted(held.get(n, 0) for n in healing)
    potions = readiness.report(session, session.cur)["needs"].get("potions") or {} if healing else {}
    missing = readiness.POTIONS - ((potions.get("have") or {}).get("count") or 0)
    together = min(piles[-1], sum(piles[:-1])) if len(piles) > 1 else 0
    mixed = active(getattr(session, "goal", None)) and together >= min(stock, max(1, missing))

    def enough(m: tuple[int, dict[str, Any]]) -> bool:
        if not wanted.isdisjoint(m[1]["effects"]):
            return m[0] > 0
        if "Restore Health" in m[1]["effects"] and mixed:
            return m[0] > 0
        return m[0] >= (stock if order(m)[1:3] != (True, False) else small)

    return sorted(filter(enough, made), key=order)


def brews_for_mind(session: Any) -> bool:
    """Any brew is still practice worth having: Intelligence is one of the level's three attributes, and each
    Alchemy gain leaves a major gain for Blade or Heavy Armor."""
    level = leveling.plan(leveling.current(session))
    return "Intelligence" in ((level.get("open") or level).get("raise") or ())


TOO_HEAVY = 2.0  # an ingredient above this is not worth what the one potion brings: the game has seven


def useful_ingredients(session: Any) -> set[str]:
    """Ingredient names worth carrying: they brew something good with another known one now, or they heal
    from Alchemy 25. Rat meat and the like do neither. Ten pumpkins weigh as much as a suit of armor."""
    weights = getattr(session, "weights", None) or {}
    ingredients = getattr(getattr(session, "magic", None), "ingredients", None) or {}
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Alchemy")
    slots = min(4, 1 + rank // 25) if type(rank) is int else 1
    cache = ui_memory(session).useful_ingredients
    any_brew = (rank or 0) < 25 or brews_for_mind(session)
    key = slots, len(ingredients), any_brew
    if key not in cache:
        pairs = belongings.carried_pairs(ingredients, dict.fromkeys(ingredients, 1), slots, limit=10**6)
        found = {n for p in pairs for n in p["ingredients"]} if any_brew else {
            n for p in pairs if "Restore Health" in p["effects"] for n in p["ingredients"]}
        found |= {row[0] for row in ingredients.values()
                  if any(e.get("effect") == "Restore Health" for e in row[1][:2])}
        cache[key] = found - {row[0] for fid, row in ingredients.items() if weights.get(fid, 0.0) > TOO_HEAVY}
    named = errands.things(session)
    return cache[key] | {row[0] for row in ingredients.values() if row[0] in named} if named else cache[key]


def brew_targets(session: Any, source: dict[str, Any]) -> list[dict[str, Any]]:
    """The pairs closest to a full batch, with what is still to gather for each. nat_01_g picked plants six
    times and never had ten of any two that match."""
    magic = getattr(session, "magic", None)
    ingredients = getattr(magic, "ingredients", None)
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Alchemy")
    if not ingredients or type(rank) is not int or source.get("items_complete") is not True:
        return []
    counts = belongings._ingredient_counts(source)
    held: dict[str, int] = {}
    for fid, n in counts.items():
        if fid in ingredients:
            held[ingredients[fid][0]] = held.get(ingredients[fid][0], 0) + n
    plants: dict[str, set[str]] = {}
    for fid, plant in (getattr(magic, "harvests", None) or {}).values():
        if fid in ingredients:
            plants.setdefault(ingredients[fid][0], set()).add(plant)
    known = {f: 0 for f, row in ingredients.items() if row[0] in plants} | counts
    stock = batch_size(session)
    rows = []
    for pair in belongings.carried_pairs(ingredients, known, min(4, 1 + rank // 25), limit=10**6):
        short = {n: stock - held.get(n, 0) for n in pair["ingredients"] if held.get(n, 0) < stock}
        heals = "Restore Health" in pair["effects"]
        wanted = heals or rank < 25 or brews_for_mind(session)
        if short and wanted and any(held.get(n) for n in pair["ingredients"]):
            rows.append((sum(short.values()), pair, short))
    rows.sort(key=lambda r: (r[0], r[1]["ingredients"]))
    out = []
    for total, pair, short in rows[:BREW_LOOK]:
        walks = {n: min((w for p in plants.get(n, ())
                         if (w := belongings._nearest_plant_walk(session, p)) is not None), default=None)
                 for n in short}
        far = sum(w if w is not None else UNKNOWN_WALK for w in walks.values())
        out.append((total * PICK_COST + far, {
            "have": {n: held.get(n, 0) for n in pair["ingredients"]}, "makes": pair["effects"],
            "still_need": short, "nearest_plant_walk": {n: w for n, w in walks.items() if w is not None}}))
    return [row for _, row in sorted(out, key=lambda r: r[0])[:2]]


def _spar_offer(session: Any, obs: dict[str, Any], level: dict[str, Any]) -> list[dict[str, Any]]:
    """Beside a live foe only this is offered: train Block on it while it is alone, weak and we are fit."""
    from vibqa.play import chores  # it imports this module

    foe, hp = chores.spar_foe(obs) if chores.shield_ready(session) else None, obs.get("hp")
    full = (obs.get("possessions") or {}).get("max_hp")
    if foe is None or foe["dist"] > 900:
        return []
    if chores.duel_instead(session, foe["ref"]):
        return [{"id": "spar", "action": {"type": "attack", "ref": foe["ref"], "style": "tactical"},
                 "helps": ["level", "skills"], "seconds": 60,
                 "summary": "Fight this one weak enemy with the practice dagger, which is drawn by itself. "
                            "Each blow trains Blade and each block trains Block"}]
    if (level.get("hold") or "Endurance" not in (level.get("need") or {})
            or not isinstance(hp, (int, float)) or not full or hp < SPAR_HEALTH * full):
        return []
    return [{"id": "spar", "action": {"type": "spar", "ref": foe["ref"]}, "helps": ["level"], "seconds": 45,
             "summary": "Train Block on this one weak enemy before you kill it: hold the shield until Block "
                        "rises or you are at half health"}]


SHIELD_GOLD, STEEL_LEVEL = 150, 3
SOUND = 70  # percent: above this no worn piece needs mending yet
TALK_NEAR = 1500.0  # someone nearer than this is worth a walk to ask
BADLY_WORN = 0.5
SMITH_KEEPS = 20  # gold left after paying a smith
SMITH_RATE, SMITH_MOST = 0.9, 45  # his share of an item's value, and the most to pay him for one piece
SPELL_GOLD, HEAL_RANK = 380, 25  # Heal Major Wounds cost 311 gold and Protect 68 (nat_01_zd), and its rank


def mendable_shield(session: Any) -> str | None:
    """A broken shield of her kind in the pack. Mending it costs less than a new one."""
    gear, broken = getattr(session, "apparel", None), getattr(session, "broken_items", None) or ()
    for item in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ():
        fid = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        piece = gear.by_id.get(fid) if gear else None
        if piece and kit.suits(session, piece) and fid in broken and "shield" in piece.slots():
            return piece.name
    return None


FAR = 12000.0  # the map is used when it spares this much of a walk, about half a minute
A_ROAD = 45000.0  # and this much where a plan says to walk: from one town to the next at most


def by_map(session: Any, hit: dict[str, Any], on_foot: Any = False) -> bool:
    """Whether to look at the map before walking there. nat_01_zy walked 63,000 units back to Chorrol to sell
    potions, life_01_006 set out on foot from Chorrol for Leyawiin, and onward_try_004 from Cheydinhal for a
    cave near Leyawiin that it had been in. shara_after_005 walked Martin from Kvatch to Weynon Priory, though
    whoever follows her comes along on the map.

    `on_foot` is asked for where she is a road away. rt_shara_52 had been led off to Bravil since, and set out
    across the whole land for a mine near Skingrad (AI-706)."""
    return ((getattr(session, "new_game", False) or active(getattr(session, "goal", None)))
            and not P.is_interior(session.cur)
            and "oblivion" not in str(session.world.place(session.cur.get("cell_id") or "")).casefold()
            and world_map.spares(session, hit, A_ROAD if on_foot else FAR))


FOE_FIRST = ("The game refuses the map while {} ({}) is after you, and on foot it is a very long way. You "
             "can beat it: attack it now, then ask for the same place again.")


def ride(session: Any, hit: dict[str, Any], walk: Callable[[], dict[str, Any]]) -> dict[str, Any]:
    """Go by the map, and walk what it does not spare.

    The game refuses the map while someone fights her. shara_after_006 was refused it for a bear cub, and then
    walked Martin the 88,000 units to Weynon Priory. Away from them she looks again: see trip.heed. But in the
    wild there is always the next one. A Minotaur followed Mograsha out of a cave, and she walked 66,000 units
    to a farm that the map knew. So one that she can beat comes first.

    From the second refusal on she looks every 8,000 units, which she runs in 40 s. Four looks at most were
    all over in the first minute, near the three who had waylaid vanilla_new_knight_057, and she walked the
    other 170,000 units. Each look after twice the way left Brienne 32,000 units without one, and by then
    the walk was nearly over. The game refuses as long as somebody fights her, however far off. Of 82 looks
    within a minute of a refusal 11 found the map open, of 21 later ones 13. A look takes 2.6 s."""
    parts, took, away = [], {}, trip.AWAY

    def total(out: dict[str, Any]) -> dict[str, Any]:
        out = {**out, **{k: sum(int(p.get(k) or 0) for p in parts) for k in ("steps", "frames")}}
        return {**out, "took_on_the_way": took} if took else out

    while True:
        parts.append(out := world_map.travel(session, str(hit.get("name")), to=hit, saves=FAR))
        if out["outcome"] == "travelled":
            return total({**out, "hint": f"You took the map to {out['place']}. Survey again and go on from "
                                         "here."})
        if out.get("enemies_near") and (foe := heels.keeps_her_here(session)):
            name = session.name_of(foe["ref"], foe["base"]) or "an enemy"
            return total({"outcome": "hostile_near", "hostile": foe["ref"],
                          "hint": FOE_FIRST.format(name, foe["ref"])})
        session._map_refused_at = (list(session.cur["pos"]), away) if out.get("enemies_near") else None
        away = min(2 * away, 2 * trip.AWAY)
        try:
            parts.append(out := walk())
        finally:
            session._map_refused_at = None
        for name, n in (out.get("took_on_the_way") or {}).items():
            took[name] = took.get(name, 0) + n
        if out.get("outcome") != trip.MAP_AGAIN:
            break
    return total(out)


def starts_wait(session: Any, action: dict[str, Any]) -> bool:
    """Wait or Rest chosen in the menu for it. The hours run by themselves. nat_01_zw had earned level 4, saw
    only Cancel while the hour ran, pressed it, and left the bed for another."""
    menu = getattr(session, "_shown_menu", None) or {}
    row = next((o for o in menu.get("options") or () if o.get("i") == action.get("option")), {})
    return active(getattr(session, "goal", None)) and menu.get("kind") == "sleep_wait" and (
        row.get("label") in ("Wait", "Rest", "Sleep"))


def worst_worn(needs: dict[str, Any]) -> float:
    have = (needs.get("condition") or {}).get("have")
    return 100.0 if have is None else float(have)


def asks_smith(session: Any, action: dict[str, Any]) -> bool:
    """Repair chosen in someone's talk, with something worth paying for."""
    menu = getattr(session, "_shown_menu", None) or {}
    row = next((o for o in menu.get("options") or () if o.get("i") == action.get("option")), {})
    return bool(active(getattr(session, "goal", None)) and menu.get("kind") == "dialogue"
                and row.get("label") == "Repair" and mending(session, sound=100)[0])


def trades(session: Any, action: dict[str, Any]) -> bool:
    """Barter chosen in someone's talk, with something to sell them or armor of theirs not looked at yet."""
    from vibqa.play import market  # it imports this module

    menu = getattr(session, "_shown_menu", None) or {}
    row = next((o for o in menu.get("options") or () if o.get("i") == action.get("option")), {})
    return bool(active(getattr(session, "goal", None)) and menu.get("kind") == "dialogue"
                and row.get("label") == "Barter"
                and any(market.business(session, str((menu.get("text") or [""])[-1]))))


def enchanted(session: Any) -> set[str]:
    """The names of gear in the pack that no hammer of hers mends."""
    known = getattr(getattr(session, "training", None), "durability", None) or {}
    items = ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ()
    rows = [known.get(i.get("id")) or known.get(P.fmt_id(P.parse_hex_id(i.get("id")))) for i in items]
    return {r[1] for r in rows if r and not belongings.hammers_mend(session, r[3])}


def broken_arm(session: Any) -> str | None:
    """The ID of a weapon in pieces that beats every whole one of its skill. The game takes it out of her
    hand, so nothing worn shows that it is gone."""
    from dataclasses import replace as dc_replace

    from vibqa.play.ui import holdings, value_for_me

    known = getattr(getattr(session, "apparel", None), "weapons", None) or {}
    if not known:
        return None
    gone = getattr(session, "broken_items", None) or ()
    records, ranks = holdings.Records(session), holdings._skills(session)
    dull = ui_memory(session).dull_weapons
    best: dict[str, tuple[float, str]] = {}
    whole: dict[str, float] = {}
    for stack in holdings.stacks(session):
        arm = known.get(stack.form)
        if arm is None or holdings.is_restricted(session, stack.form, arm.name):
            continue
        record = records.resolve(stack)
        if record is None:
            continue
        if stack.form not in gone and stack.health != 0:
            score = value_for_me(stack, record, ranks, dull_weapons=dull)
            whole[arm.skill] = max(score, whole.get(arm.skill, 0.0))
        else:
            repaired = dc_replace(stack, health=None)
            score = value_for_me(repaired, record, ranks, dull_weapons=dull)
            if arm.skill not in best or score > best[arm.skill][0]:
                best[arm.skill] = (score, stack.form)
    return next((fid for skill, (score, fid) in best.items() if skill == kit.weapon(session)
                 and score > whole.get(skill, 0.0)), None)


def smith_most(session: Any, gold: float | None, magic: bool = False) -> float:
    """The most to pay a smith for one badly worn piece: a third of the purse without hammers at hand.

    The user, of a Steel Cuirass at 38 percent and 100 gold with 388 in the purse: have him mend it. She had
    no hammer, and went on to fight in it. And no hammer mends a `magic` piece: rt_shara_07 stood before the
    smith with 4,203 gold and Northwind at 13 percent, and he was not to touch it for 140 (AI-551)."""
    hammers = not magic and any(P.parse_hex_id(i.get("id")) == 0xC and (i.get("count") or 0) > 0 for i in (
        ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ()))
    return SMITH_MOST if hammers else max(SMITH_MOST, (gold or 0) / 3)


def worth_paying(cost: float, left: float, most: float) -> bool:
    return cost <= SMITH_MOST or left < BADLY_WORN and cost <= most


def mending(session: Any, sound: int = SOUND) -> tuple[list[tuple[int, str]], list[tuple[int, str]]]:
    """(what to have a smith repair, what to keep for hammers), each as (smith's price, name), cheapest first.
    Pieces in better condition than `sound` percent are left out: they are not worth a trip, but with the
    smith's list open (100) they are.

    The user: a smith is usually cheaper than buying hammers, but some things are very expensive to repair.
    He takes 0.9 of the item's value for the part that is gone (fRepairCostMult): 40 gold for a broken Iron
    Shield, 162 for a Steel Cuirass. A hammer costs 18 and gave back some 53 percent of an item."""
    prices = getattr(session, "commerce", None) or {}
    known = getattr(getattr(session, "training", None), "durability", None) or {}
    saved = getattr(session, "saved_wear", None) or {}
    broken = getattr(session, "broken_items", None) or ()
    shield = mendable_shield(session)
    source = (getattr(session, "cur", None) or {}).get("possessions") or {}
    gold, arm = belongings.gold_count(source), broken_arm(session)
    smith, own = [], []
    for item in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ():
        fid = P.fmt_id(P.parse_hex_id(item.get("id"))) or ""
        price = prices.get(fid) or {}
        name, row = price.get("name"), known.get(item.get("id")) or known.get(fid)
        if name and fid in broken and (name == shield or fid == arm):
            left = 0.0
        elif shield and "shield" in name.casefold() if name else False:
            continue  # the light one worn meanwhile
        elif item.get("equipped") is True and row and row[2] and item.get("id") in saved:
            left = saved[item["id"]] / row[2]
        else:
            continue
        if not name:
            continue  # no smith's price is known: the Bands of the Chosen on her wrists ended rt_life_43
        cost = round((price.get("base_value") or 0) * SMITH_RATE * (1.0 - left))
        magic = bool(row and not belongings.hammers_mend(session, row[3]))
        if left < sound / 100:
            if worth_paying(cost, left, smith_most(session, gold, magic)):
                smith.append((cost, name))
            elif not magic:
                own.append((cost, name))
    return sorted(smith), sorted(own)


def wants_shield(session: Any, needs: dict[str, Any], gold: float | None) -> bool:
    """Whether to buy a heavy shield now: with none that works, or from level 3, when shops first have Steel
    ones (VendorArmorHeavyShield 000CBD0C, Codex). Below that a whole Fur Shield will do. An Iron one is good
    enough to wait for a find."""
    from vibqa.play import chores

    worn = ((needs.get("gear") or {}).get("missing") or {}).get("shield")
    if worn is None or (gold or 0) < SHIELD_GOLD or mendable_shield(session) or any(
            "shield" in n.casefold() for n in chores.better_carried(session)):
        return False
    if "iron" in str(worn).casefold() and chores.shield_ready(session):
        return False
    return (leveling.current(session).get("level") or 1) >= STEEL_LEVEL or not chores.shield_ready(session)


def can_learn_heal(session: Any, rep: dict[str, Any], gold: float | None) -> bool:
    rank = (leveling.current(session).get("skills") or {}).get("Restoration") or 0
    need = rep["needs"].get("heal_spell") or {}
    return need.get("met") is False and rank >= HEAL_RANK and (gold or 0) >= SPELL_GOLD


def _shield_errand(session: Any, obs: dict[str, Any], needs: dict[str, Any], gold: float | None
                   ) -> tuple[str, dict[str, Any]] | None:
    """The next step toward a smith who can have a steel shield. As advice among the goals nat_01_zzt walked
    out of Skingrad past the shop, twice."""
    from vibqa.play import curiosity, tracker

    if not (found := tracker.shield_shop(session, (needs.get("gear") or {}).get("missing"), gold)):
        return None
    name, town, shop, shut = found
    here = next((p for p in curiosity.unasked(session, ()) if p["name"] == name), None)
    if here:
        return (f"Ask {name}: one action looks through their armor and buys a Steel Shield if they have one",
                {"type": "ask", "ref": here["ref"]})
    world, cell = getattr(session, "world", None), obs.get("cell_id")
    if shut and not P.is_interior(obs) and hasattr(world, "region") and world.region(cell) == town:
        opens = tracker.SHOP_HOURS[0] + 1
        return (f"Wait for {name} ({shop}) to open. You came to {town} for a Steel Shield",
                {"type": "wait_hour", "until": opens})
    return (f"Go to {name} in {town} ({shop}) for a Steel Shield, the last piece you need. You have "
            f"{gold:.0f} gold. This takes you there", {"type": "travel", "query": name})


def arm_offers(session: Any, obs: dict[str, Any]) -> list[dict[str, Any]]:
    """With nothing to fight with: her own things on a body, else a weapon that lies free. Also in a fight."""
    from vibqa.play import loot  # it imports this module

    if (body := keeper.body(session, obs)) and loot.fetches(session, body["ref"]) < loot.ARM_TRIES:
        who = keeper.of(session)["name"]
        return [{"id": "own_things", "why": f"{who} is dead and has all her things",
                 "summary": f"Take all your things back from {who}'s body, and put your gear on, in one "
                 "action. The game stands still while you do",
                 "action": {"type": "loot", "ref": body["ref"]}, "helps": ["gear"], "seconds": 10}]
    if own := disarmed.lying(session, obs):
        name = session.name_of(own["ref"], own["base"]) or "weapon"
        return [{"id": "arm_yourself", "why": f"her {name} was struck out of her hand and lies on the floor",
                 "summary": f"Your {name} was struck out of your hand. It lies {own['dist']:.0f} units away. "
                 "Take it and put it back in your hand, in one action",
                 "action": {"type": "loot", "ref": own["ref"]}, "helps": ["gear"], "seconds": 8}]
    if not (lying := loot.arms(session, obs)):
        return []
    row = lying[0]
    name = session.name_of(row["ref"], row["base"]) or "weapon"
    return [{"id": "arm_yourself", "why": f"no weapon at all, and a {name} lies free",
             "summary": f"You have no weapon. A {name} lies {row['dist']:.0f} units away and nobody owns it. "
             "Take it and put it in your hand, in one action, before anything else",
             "action": {"type": "loot", "ref": row["ref"]}, "helps": ["gear"], "seconds": 8}]


def do_now(session: Any, obs: dict[str, Any], rep: dict[str, Any], level: dict[str, Any],
           stash: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Preparation that is possible from here, each a real action: {id, summary, action, helps, seconds}.

    Nothing is offered with a live hostile listed: the fight comes first."""
    nearby = P.nearby_raw(obs)
    if obs.get("mode") != 1:
        return []
    first = [{k: v for k, v in o.items() if k != "why"} for o in arm_offers(session, obs)]
    if any(r["hostile"] and not r["dead"] for r in nearby):
        return first + _spar_offer(session, obs, level)
    source, needs = obs.get("possessions") or {}, rep["needs"]
    unmet = {k for k, r in needs.items() if not r["met"]}
    short = level.get("need") or {}
    out = first
    if row := keeper.alone(session, obs):
        name = keeper.of(session)["name"]
        out.append({"id": "own_things",
                    "summary": f"{name} has all your things, and no friend of theirs is near. To attack "
                    f"them is no crime. {name} is {row['dist']:.0f} units away. Then loot the body",
                    "action": {"type": "attack", "ref": row["ref"], "style": "tactical"}, "helps": ["gear"],
                    "seconds": 30})

    from vibqa.play import care, heal_spells, market  # they import this module

    def offer(oid: str, summary: str, action: dict[str, Any], helps: list[str], seconds: float) -> None:
        out.append({"id": oid, "summary": summary, "action": action, "helps": helps, "seconds": seconds})

    from vibqa.play import loot, talk  # these import this module

    if can_learn_heal(session, rep, belongings.gold_count(source)):
        # Listed first among the goals, and nat_01_zc still tried for a hammer under a shelf 20 times.
        offer("learn_heal", "Buy Heal Major Wounds (25 health a cast, yours gives 8) from Trayvond in the "
              "Cheydinhal Mages Guild. This takes you there",
              {"type": "travel", "query": "Trayvond"}, ["heal_spell", "shield_spell"], 120)
    elif (needs.get("heal_spell") or {}).get("met") and (found := heal_spells.nearest(session)):
        offer("learn_heal", heal_spells.advice(session) + " This takes you there",
              {"type": "travel", "query": found}, ["heal_spell"], 120)
    if wants_shield(session, needs, belongings.gold_count(source)):
        offer("buy_shield", "Buy a steel or iron shield from Rasheda in Chorrol, before the next fight. "
              "This takes you there. Then open Barter and look under armor",
              {"type": "travel", "query": "Rasheda"}, ["gear"], 90)
    if errand := _shield_errand(session, obs, needs, belongings.gold_count(source)):
        offer("steel_shield", *errand, ["gear"], 60)
    sick = diseases(session, obs)
    if sick and (mine := potions.find(obs, getattr(session, "magic", None), potions.CURE)):
        offer("cure", f"Cure {' and '.join(sick)}: {'eat' if mine.get('eaten') else 'drink'} one of "
              f"the {mine['count']} {mine['name']} you carry",
              {"type": "drink", "query": potions.CURE}, ["health"], 5)
    elif sick and care.turned_away(session):
        if grows := next((name for name, plants in potions.eaten_cures(session.magic) if plants), ""):
            offer("cure", f"Cure {' and '.join(sick)}: the altars turn you away, but a {grows} cures whoever "
                  "eats it. This goes to where it grows and picks it",
                  {"type": "gather", "query": grows}, ["health"], 120)
    elif sick and not care.next_blessing(session):
        where = getattr(getattr(session, "world", None), "location_label", None)
        inside = bool(where) and "Chapel" in str(where(obs.get("cell_id"), obs.get("pos")))
        offer("cure", f"Cure {' and '.join(sick)}: they drain you in every fight. Pray at the Altar of the "
              "Nine in a town chapel, once a day. This takes you " + (
                  "to it. Then activate it" if inside else "to the chapel in Chorrol"),
              {"type": "travel", "query": "Altar of the Nine" if inside else "Great Chapel of Stendarr"},
              ["health"], 60)
    cheap = mending(session)[0]
    if cheap and worst_worn(needs) < 100 * BADLY_WORN:
        total, (whom, town) = sum(c for c, _ in cheap), market.smith_to_go_to(session)
        offer("smith", f"Have {', '.join(n for _, n in cheap)} mended for about {total} gold, before the "
              f"next fight. You have the gold. This takes you to {whom}{f' in {town}' * bool(town)}. Talk to "
              "them and choose Repair", {"type": "travel", "query": whom}, ["condition", "gear"], 60)
    room = loot._indoors_in_town(session)
    done_here = loot.finished(session)
    if room and "gear" not in unmet and market.rich(session):
        done_here = True  # only hammers are missing, at 18 gold each
    if not done_here and (spots := loot.places(session, obs=obs)):
        n = min(len(spots), loot.MOST)
        offer("loot", f"Search the {n} places here that can hold something you need, in one action",
              {"type": "loot"}, sorted(unmet & {"gear", "hammers"}) or ["supplies"],
              n * 6 + spots[n - 1]["dist"] / 300)
    if met := talk.people(session):
        who = met[0]
        if who["dist"] <= TALK_NEAR:
            offer("ask", f"Ask {who['name']} about everything in one action. It may bring a quest, and "
                  "those bring gold and gear", {"type": "ask", "ref": who["ref"]}, ["quests"], 25)
    if heap := market.pile(session):
        offer("sell", f"You carry {heap['weight']} weight of things you will never use, worth about "
              f"{heap['base_value']} gold. Find a {heap['buyer']}, open Barter and use sell",
              {"type": "survey", "query": heap["buyer"]}, ["weight", "gold"], 120)
    if level.get("state") == "waiting" and not getattr(
            getattr(session, "world", None), "behind_gate", lambda cell: False)(obs.get("cell_id")):
        offer("rest", "A level is earned and its bonuses are fixed. Sleep now, in any bed or bedroll without "
              "a crime warning, in a cleared cave too. Endurance first",
              {"type": "survey", "query": "bed"}, ["health"], 60)
    from vibqa.play import field_repair

    refused = bool(foes.blockers(session, obs))  # AI-409: the game allows no brewing and no repairs then
    found = [] if refused else _batches(session, source)
    for makes, pair in found[:1]:
        heals = "Restore Health" in pair["effects"]
        what = f"{' and '.join(pair['effects'])} from {' + '.join(pair['ingredients'])}"
        alike = [p["ingredients"] for _, p in found if heals == ("Restore Health" in p["effects"])]
        if len(alike) > 1 and (heals or mind_short(session)):
            held: dict[str, int] = {}
            for fid, n in belongings._ingredient_counts(source).items():
                if fid in session.magic.ingredients:
                    name = session.magic.ingredients[fid][0]
                    held[name] = held.get(name, 0) + n
            makes = _altogether(held, alike)
            what += " and every other pair you carry"
        needed = not wanted_now(session).isdisjoint(pair["effects"])
        offer("brew", f"Brew {makes} potions of {what} in one action" + ", which a quest needs" * needed,
              {"type": "brew"}, ["quests" if needed else "potions" if heals else "alchemy practice"],
              makes * 2)
    worst, hammers = field_repair.worst(session, needs["condition"]["have"]), needs["hammers"]["have"] or 0
    from vibqa.play import chores

    if refused:
        hammers = 0
    if (tool := chores.blade_to_mend(session)) and hammers > 1 and kit.weapon(session) in (
            needs["skills"].get("missing") or {}):
        offer("mend_practice_blade", f"Mend the {tool[1]} with a hammer. Your practice weapon lands ten "
              f"times the blows of your good one on a weak foe. Each trains {kit.weapon(session)} as much",
              {"type": "repair"},
              ["skills", *(["level"] if "Endurance" in short else [])], 10)
    if worst is not None and hammers and worst < field_repair.worn_down(session):
        beyond = ". Your hammers take it to 125%: more damage, better armor, and it lasts longer" if (
            field_repair.full(session) > 100) else ""
        offer("repair", f"Repair worn gear in one action, the worst at {worst}%{beyond}", {"type": "repair"},
              ["condition", *(["level"] if "Endurance" in short else [])], 10)
    from vibqa.play import sigil

    if not refused and (use := sigil.uses(session)):
        gives = "; ".join(f"{u.name}: {', '.join(u.does)}" for u in use[:4])
        offer("enchant", f"Put your sigil stones on your gear in one action, for good. {gives}",
              {"type": "enchant"}, ["armor"], 15)
    if ("potions" in unmet or mind_short(session) or not readiness.own_life(session)) and not (
            readiness.potions_plenty(session, obs)) and (n := _plants(obs, session)):
        offer("forage", f"Gather the {n} unpicked plants around you", {"type": "gather"}, ["potions"], n * 6)
    weight, cap = source.get("carry_weight"), source.get("carry_capacity")
    # nat_01_v went back to its sack from Skingrad to store Wrist Irons that weigh nothing.
    empty = not market.to_pack(session) and (
        sum(row[0] for row in market.to_store(session)) < market.WORTH_STORING)
    if stash and stash.get("visit") and not empty:
        spare = f"{cap - weight:.0f} carry weight left" if weight is not None and cap is not None else ""
        offer("store", f"{stash['visit']}. {spare}".strip(". "), stash.get("action") or
              {"type": "consult", "topic": "goals"}, ["weight"], 120)
    if chores.restless(session, obs):
        return out
    room = readiness.practice_room(leveling.current(session))
    from vibqa.play import partner

    if fight := partner.offer(session, obs):  # Blade is the skill she lacks, so a level ends with it too
        out.append(fight)
    elif leveling.finishing(session) and (spell := leveling.finisher(session)) and (
            spell[1] not in chores.slow(session)):
        offer("finish_level", f"All bonuses of this level are ready. End it now: cast {spell[0]} until the "
              "level is earned, in one action. Then sleep", {"type": "practice"}, ["level", "health"], 90)
    elif room == 0 and leveling.casting(session) and (
            spell := leveling.finisher(session, "Intelligence")) and spell[1] not in chores.slow(session):
        offer("practice_mind", f"Cast {spell[0]} until {spell[1]} rises, in one action. It counts toward "
              "this level's Intelligence, which means more magicka", {"type": "practice"}, ["level"], 60)
    elif room and "Willpower" in short and (spell := leveling.will_spell(session)) and (
            spell[1] not in chores.slow(session)):
        offer("practice_will", f"Cast {spell[0]} until Willpower has its {room} more gains, in one action. "
              f"{spell[1]} rises many times faster than your healing", {"type": "practice"}, ["level"], 60)
    elif (
        ("Restoration" in (needs["skills"].get("missing") or {}) or "Willpower" in short)
        and room and P.is_interior(obs) and _knows_heal(session, source)
        and "Restoration" not in chores.slow(session)
    ):
        offer("practice_healing", f"Practice healing here until Restoration rises, in one action. {room} "
              "more gains count toward this level's Willpower", {"type": "practice"},
              ["skills", *(["level"] if "Willpower" in short else [])], 60)
    return out


def _knows_heal(session: Any, source: dict[str, Any]) -> bool:
    return any(_is_heal(session, row.get("id")) for row in source.get("spells") or ())


def _heal_selected(session: Any, source: dict[str, Any]) -> bool:
    """Whether the selected spell is a self heal, so the cast key trains Restoration."""
    return _is_heal(session, source.get("selected_spell"))


def _is_heal(session: Any, spell: Any) -> bool:
    fid = P.fmt_id(P.parse_hex_id(spell)) if spell else None
    info = session.magic.describe(fid) if fid and getattr(session, "magic", None) else {}
    return info.get("kind") == "spell" and any(
        e.get("effect") == "Restore Health" and e.get("range") == "self" for e in info.get("effects") or ())


TRAIN = {  # what adds to each attribute without a major gain, for this build
    "Endurance": "block blows (Block), repair your own gear once it is below 90 percent (Armorer)",
    "Willpower": "practice (your heal, and a shield spell once that rises no more), or cast an attack spell",
    "Intelligence": "practice (with Willpower full it casts a Mysticism spell), and brew (Alchemy)",
    "Speed": "nothing to decide: on the open road you run, and jump, by yourself (Athletics, Acrobatics)",
}
NO_HAMMERS = "block blows (Block). You have no hammers, so repair does nothing yet: loot cellars for some"
GUILDS = {"0002228F": "Fighters Guild", "00022296": "Mages Guild"}


def _capped(saved: dict[str, Any]) -> str | None:
    """nat_01_g asked for `practice` four times after Willpower had its ten."""
    if readiness.practice_room(saved) == 0:
        return "Willpower has its full +5. More practice adds nothing to it this level."
    return None


BEST_ARM = "your best one: no weapon skill has anything left to gain, so a fight with it costs no gain"


def _level_card(level: dict[str, Any], quests: bool = False, arm: str | None = None,
                by_the_way: frozenset[str] = frozenset()) -> dict[str, Any] | None:
    """`quests`: the siege is over, and her quests come before a perfect level.
    `arm`: `leveling.arm_to_train`. batch1_knight_117 read "Blunt" here with Strength and Blade at 100, and
    its planner had it carry an axe to spare the gains of a skill that can gain nothing."""
    if level["state"] == "waiting":
        return {"earned": "Sleep in a safe bed or bedroll without a crime warning. Choose these bonuses "
                          "first. Nothing is lost until then: further gains count toward the next level.",
                "choose": level["raise"], "bonuses": level["bonuses"], "queued": level["queued"],
                "open": _level_card(level["open"], quests, arm, by_the_way)}
    if level["state"] != "building" or by_the_way.issuperset(level["need"]):
        return None if level["state"] != "building" else {"on_track": level["raise"],
                                                          "major_gains_left": level["majors_left"]}
    card = {"major_gains_left": level["majors_left"], "gains_so_far": level["counts"],
            "gains_needed": level["need"], "train": {a: TRAIN[a] for a in level["need"] if a in TRAIN},
            "weapon": arm or BEST_ARM}
    if "Strength" in level["need"]:
        card["train"]["Strength"] = leveling.strength_training(level)
    if level["hold"]:
        card["note"] = (f"This level is almost over: {level['majors_left']} major gains left, and a fight "
                        f"can make two. {level['minors']} minor gains are missing. "
                        + ("Look for no fight just to train or to earn before that. A quest does not wait "
                           "for it: go on with yours, and fight what stands in its way. " if quests else
                           "Look for no fight with the sword or in heavy armor before that. ")
                        + "One who is after you is fought all the same: running costs more than a gain.")
    elif level["tight"]:
        card["note"] = (f"{level['minors']} of these gains have to come from minor skills before the last of "
                        f"the {level['majors_left']} major gains. Do those first.")
    return card


def _arms(session: Any, obs: dict[str, Any]) -> list[str]:
    """One-handed weapons carried that are not broken at the last save, strongest charged first."""
    from vibqa.play.ui import MELEE, hits_ghosts, holdings, value_for_me

    gear, gone = getattr(session, "apparel", None), getattr(session, "broken_items", None) or ()
    if not gear:
        return []
    records, ranks = holdings.Records(session), holdings._skills(session)
    dull = ui_memory(session).dull_weapons
    rows = []
    for stack in holdings.stacks(session, obs):
        w = gear.weapons.get(stack.form)
        if w is None or w.two_handed or w.skill not in MELEE or stack.form in gone or stack.health == 0:
            continue
        if holdings.is_restricted(session, stack.form, w.name):
            continue
        record = records.resolve(stack)
        if record is None:
            continue
        rows.append((value_for_me(stack, record, ranks, dull_weapons=dull), w, stack, record))
    rows.sort(key=lambda item: (-item[0], item[1].name))
    return [f"{w.name} ({w.skill}{', hurts ghosts and wisps too' if hits_ghosts(stack, rec, dull) else ''})"
            for _, w, stack, rec in rows]


BUY_HAMMERS = ("You have the gold: buy them from {}, when the skills "
               "are done. Fights before that use them up. Do not search for them.")
# rt_shara_56 went into an Oblivion Gate with 6,900 gold, three hammers and the text above. Its greaves were
# at 1% before the tower, and it had to leave again (AI-729).
STOCK_UP = "You have the gold: buy them from {} before you go into a gate, a cave or a ruin, not in there."


def diseases(session: Any, obs: dict[str, Any]) -> list[str]:
    from vibqa.play import care

    magic = getattr(session, "magic", None)
    return (care.conditions(obs, magic) or {}).get("diseases") or [] if magic else []


def only_weight(rep: dict[str, Any]) -> bool:
    return {k for k, r in rep["needs"].items() if not r["met"]} == {"weight"}


def only_hammers(session: Any, rep: dict[str, Any]) -> bool:
    """Whether a full stock of hammers is what still keeps her from Kvatch. The room she makes comes after it.

    From five on they counted as enough for now, and readiness asked for ten. Urzara lacked one hammer and
    nothing else, with 1,137 gold and a shop in the same town, and went on picking flowers (AI-792)."""
    unmet = {k for k, r in rep["needs"].items() if not r["met"]}
    return "hammers" in unmet and unmet <= {"hammers", "weight"} and not readiness.own_life(session)


def packs(session: Any, obs: dict[str, Any], rep: dict[str, Any]) -> bool:
    """Whether brewing is over and its tools go to the storage: for Kvatch, never in a life after it."""
    session._packing = (only_weight(rep) and readiness.spare_weight(session) == readiness.SPARE_WEIGHT
                        and not diseases(session, obs))
    return session._packing


def _can_lighten(session: Any) -> bool:
    """Whether she carries anything worth a walk to a merchant or to her storage."""
    from vibqa.play import market  # it imports this module

    return bool(market.pile(session)) or (
        sum(row[0] for row in market.to_store(session)) >= market.WORTH_STORING)


def view(session: Any, obs: dict[str, Any], stash: dict[str, Any] | None = None) -> dict[str, Any]:
    """The compact readiness card for the model."""
    rep = readiness.report(session, obs)
    saved = leveling.current(session)
    level = leveling.plan(saved)
    order = readiness.gaps(rep)
    # With the gate closed the same measures say whether a hard fight is wise.
    later = readiness.own_life(session)
    packs(session, obs, rep)
    step = afoot.quest(session, obs)
    if step and step.get("only"):
        order = []  # nobody sells hammers in there (AI-864)
    if later:
        order = [k for k in order if k != "weight"]  # room for finds is no part of being ready for a fight
    elif "weight" in order and len(order) > 1 and not _can_lighten(session):
        # onward_try_021 read here that weight was missing most, and on the goals that nothing was spare. It
        # looked through its pack twelve times and turned round at a lair. The tools go last (`packs`).
        order = [k for k in order if k != "weight"]
    card: dict[str, Any] = {"ready_for_a_hard_fight" if later else "ready_for_kvatch": rep["ready"],
                            "score": rep["score"]}
    if order:
        from vibqa.play import market  # it imports this module

        buy = STOCK_UP if later else BUY_HAMMERS
        how = HOW if not market.rich(session) else {
            **HOW, "hammers": buy.format(market.hammer_shop_text(session))}
        if tool := no_mortar(session):
            how = {**how, "potions": tool.rstrip()}
        card["missing"] = [{"need": k, "now": _short(k, rep["needs"][k]), "how": how[k]}
                           for k in order[:SHOWN]]
        if len(order) > SHOWN:
            card["also_missing"] = order[SHOWN:]
    if this_level := _level_card(level, quests=later, arm=leveling.arm_to_train(session),
                                     by_the_way=_by_the_way(session, saved)):
        card["this_level"] = this_level
        # While a level waits, practice and equipment advice apply to the row still being filled.
        building = this_level.get("open") or this_level
        if capped := _capped(saved):
            building["capped"] = capped
        if "Endurance" in building.get("train", {}) and rep["needs"]["hammers"]["have"] == 0:
            building["train"]["Endurance"] = NO_HAMMERS
        if step and building.pop("train", None):
            building.pop("weapon", None)
            building["note"] = afoot.LEVEL
    if obs.get("mode") == 1 and (turn := stand(session, obs)):
        card["fight_now"] = turn
    if arms := _arms(session, obs):
        card["weapons_that_work"] = arms  # nat_01_n called two whole swords broken for 100 decisions
        if not any("ghosts" in a for a in arms):
            card["against_ghosts"] = (
                "Nothing you carry hurts ghosts, wraiths and wisps. Keep out of haunted places until you "
                "have a silver or enchanted one-handed weapon.")
    if extra := bonuses.view(session):
        card["bonus_gear"] = extra
    from vibqa.play import heal_spells  # it imports this module

    if (rep["needs"].get("heal_spell") or {}).get("met") and (better := heal_spells.advice(session)):
        card["better_heal"] = better
    # nat_01_g asked Teekeeus four times whether it had joined.
    if joined := [n for f, n in GUILDS.items() if (saved.get("faction_ranks") or {}).get(f, -1) >= 0]:
        card["member_of"] = joined
    if "potions" in order and obs.get("mode") == 1 and (pairs := brew_targets(
            session, obs.get("possessions") or {})):
        card["next_batch"] = pairs
    now = [o for o in do_now(session, obs, rep, level, stash) if not step or o["id"] in afoot.AT_ONCE]
    if now:
        card["do_now"] = now
    return card


def _no(hint: str) -> dict[str, Any]:
    return {"outcome": "refused", "frames": 0, "steps": 0, "hint": hint}


def _level_choice(
    menu: dict[str, Any], choice: dict[str, Any], saved: dict[str, Any],
) -> dict[str, Any] | None:
    """Leave the level-up screen only with Endurance chosen, and no poor bonus while a better one is open."""
    if menu.get("kind") != "level_up" or choice.get("label") != "Exit":
        return None
    rows = {r["attribute"]: r for r in menu.get("options") or () if r.get("attribute")}
    base = saved.get("attributes") or {}
    if any("selected" not in r or a not in base for a, r in rows.items()):
        return None  # what is chosen, or what it adds to, was not read: never lock the player in this screen
    picked = [a for a, r in rows.items() if r["selected"]]
    if "Endurance" in rows and base.get("Endurance", 0) < readiness.CAP and "Endurance" not in picked:
        return _no("Choose Endurance before you exit: it sets the health this level gives, and that is never "
                   "paid back later.")

    # The same order as the plan. A bonus the screen shows counts, not the one planned.
    def order(name: str) -> tuple[bool, bool, float]:
        room = readiness.CAP - base.get(name, 0)
        return leveling.rank(name, min(rows[name].get("bonus", 0), room), room)

    worst = max((a for a in picked if a != "Endurance"), key=order, default=None)
    free = [a for a in rows if a not in picked and base.get(a, 0) < readiness.CAP]
    best = min(free, key=order, default=None)
    if worst and best and order(best) < order(worst):
        return _no(f"{worst} is worth less here. Choose {best} instead: "
                   f"+{min(rows[best].get('bonus', 0), readiness.CAP - base.get(best, 0))}.")
    return None


def _buys_healing(session: Any, menu: dict[str, Any], choice: dict[str, Any]) -> dict[str, Any] | None:
    item = (menu.get("purchase") or {}).get("item")
    if not item or str(choice.get("label", "")).casefold() not in ("yes", "ok"):
        return None
    effects = session.magic.lookup(item, potion=True) if getattr(session, "magic", None) else []
    if not any(e.get("effect") == "Restore Health" for e in effects):
        return None
    return _no(f"Never buy healing potions: {item} is one. Brew your own from what you gather. Answer No.")


def refusal(session: Any, action: dict[str, Any]) -> dict[str, Any] | None:
    """A firm rule this action breaks, for a preparation goal only."""
    if not active(getattr(session, "goal", None)):
        return None
    typ = action.get("type")
    if typ == "fast_travel" and "kvatch" in str(action.get("query", "")).casefold():
        rep = readiness.report(session, session.cur)
        if not rep["ready"]:
            return _no(f"Kvatch comes last, and you are {rep['score']}% ready. Still missing: "
                       f"{', '.join(readiness.gaps(rep))}.")
    if typ == "activate":
        target = (session.cur or {}).get("target") or {}
        name = str(session.name_of(target.get("ref"), target.get("base")) or "").casefold()
        if "oblivion gate" in name and not readiness.report(session, session.cur)["ready"]:
            return _no("This is an Oblivion gate and you are not ready for it. Turn back and keep preparing.")
    if refused := _ends_the_level(session, action):
        return refused
    if typ == "menu_select":
        menu = getattr(session, "_shown_menu", None) or {}
        choice = next((o for o in menu.get("options") or () if o.get("i") == action.get("option")), {})
        return (_level_choice(menu, choice, leveling.current(session))
                or _buys_healing(session, menu, choice))
    return None


def _ends_the_level(session: Any, action: dict[str, Any]) -> dict[str, Any] | None:
    """Optional work that could make the last major gains while this level still misses something. Defense,
    flight, healing and sleep are never refused."""
    from vibqa.play import chores, locks

    level = leveling.plan(leveling.current(session))
    row = level.get("open") or level
    if action.get("type") == "attack" and set(row.get("need") or ()) == {"Strength"} and (
            row["majors_left"] <= leveling.RESERVE):
        # One gain in reserve is enough only when the heavy armor comes off, and that takes one weak foe.
        row = {**row, "hold": row["hold"] or not chores.practice_fight(session, action.get("ref"))}
    if not row.get("hold"):
        return None
    typ, missing = action.get("type"), ", ".join((level.get("open") or level)["need"])
    why = f"This level is almost over and {missing} still needs gains. "
    if typ == "spar" and action.get("ref"):  # without one, `partner` looks at the gains itself
        return _no(why + "A blow that gets through trains Heavy Armor. Repair gear or use practice instead.")
    if typ == "attack" and not readiness.own_life(session):  # there it may be what a quest is about
        foe = next((r for r in P.nearby_raw(session.cur) if r["ref"] == action.get("ref")), None)
        # One that is after her comes anyway: shara_after_024 m8 was refused a scamp that had just stopped her
        # walk. And in a battle the others on her side need her.
        if foe and foe["dist"] > FAR_FOE and not foe["hostile"] and not chores.in_battle(
                session.cur, foe["ref"]):
            return _no(why + "Leave this enemy alone: it is far off and has not noticed you. Repair gear or "
                             "use practice instead.")
    if typ == "menu_select":
        menu = getattr(session, "_shown_menu", None) or {}
        if locks.auto(menu, action.get("option")) and not locks.is_door(session):  # a door is on her way
            return _no(why + "Picking locks trains Security, a major skill. Close this menu.")
    return None


def note_opened(session: Any, before: dict[str, Any], after: dict[str, Any]) -> None:
    """Remember a body whose container opened, so it is offered for looting once."""
    note_foes(session, after)
    note_doors(session, before, after)
    target = before.get("target") or {}
    ref = P.fmt_id(P.parse_hex_id(target.get("ref")))
    # Its container, not the Wait menu over a body (nat_01_w t1263).
    container = after.get("mode") == 2 and after.get("top_menu") in (None, 1008)
    if ref and before.get("mode") == 1 and container and any(
            r["ref"] == ref and r["dead"] for r in P.nearby_raw(before)):
        combat_memory(session).opened_bodies.add(ref)
    elif ref and before.get("mode") == after.get("mode") == 1:
        # A thing picked up by hand is gone, like one that `loot` took. Else its place is advised again.
        from vibqa.play import loot

        row = next((r for r in P.nearby_raw(before) if r["ref"] == ref and r["type"] in loot.LOOSE), None)
        base = P.parse_hex_id(row["base"]) if row else None
        if base and _held(after, base) > _held(before, base):
            loot.searched(session)[ref] = loot._hours(session)


def _held(obs: dict[str, Any], base: int) -> int:
    return sum(i.get("count") or 0 for i in (obs.get("possessions") or {}).get("items") or ()
               if P.parse_hex_id(i.get("id")) == base)


def unsafe_deposit(session: Any, action: dict[str, Any]) -> dict[str, Any] | None:
    """The storage rule at dispatch: what validation found with the whole menu in view, or a fresh check."""
    if not active(getattr(session, "goal", None)):
        return None
    if found := getattr(session, "_deposit_refused", None):
        session._deposit_refused = None
        return _no(found)
    from vibqa.play import stash

    try:
        stash.check_action(session, session.cur, {}, action)
    except P.ActionError as exc:
        return _no(str(exc))
    return None
