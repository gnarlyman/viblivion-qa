"""The goals of a preparation campaign, kept by the harness from game data (AI-364).

Shara wrote her own goals until `nat_01_h`. They went stale (150 decisions after she joined both guilds,
"join both guilds" was still listed), called themselves met from the start, and named healing practice
first while she looted. So the goals are now computed: what is missing, what has been done toward it, and
what cannot be worked on yet. The player says with each decision which one it serves, and that one is shown
first."""

from __future__ import annotations

from functools import cache, partial
from typing import Any

from vibqa.play import afoot, belongings, keeper, kit, leveling, partner, potions, quest_log, readiness
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

STALLED = 25  # decisions on one goal without a step forward, however often it was left and taken up again
RESTED = 60  # decisions such a goal is set aside for
ALCHEMY = 25  # the rank at which common plants show Restore Health
HEAL_RANK = 25  # Restoration that Heal Major Wounds needs
BUY = 5  # hammers bought at a time
HAMMER_PRICE, KEEP_GOLD = readiness.HAMMER_PRICE, 20
SMITH_VISIT = 60  # gold that makes going to the smith worth it
NONE = "none"
NO_BED = ("No bed is behind an Oblivion Gate, and the level waits for you. Take the Sigil Stone first: that "
          "closes the gate and brings you out.")
IDS = ("level_up", "guilds", "practice_weapon", "finish_level",
       "endurance", "strength", "willpower", "attributes", "hammers", "armor",
       "condition", "quests", "alchemy",
       "potions", "restoration", "heal_spell", "shield_spell", "blade", "heavy_armor", "sell",
       "weight", "health", "cure", NONE)
# What an action works on, whatever the player calls it. The first is taken when the named goal does not fit.
SERVES = {
    "brew": ("alchemy", "potions", "attributes"),
    "practice": ("willpower", "restoration", "attributes", "finish_level"),
    "repair": ("endurance", "condition", "armor"), "buy": ("armor", "hammers"),
    "gather": ("alchemy", "potions"), "sell": ("sell", "weight"),
    "stash": ("weight", "practice_weapon"),
    "loot": ("hammers", "armor", "alchemy", "potions", "quests"), "ask": ("quests", "guilds"),
    "spar": ("endurance", "strength", "blade", "finish_level", "attributes"),
    "attack": ("strength", "finish_level", "endurance", "armor", "hammers", "blade", "heavy_armor",
               "quests"),
}


def memory(session: Any) -> dict[str, Any]:
    """Decisions spent on each goal since it moved. Saved with the storage state, so a new session goes on."""
    state = getattr(session, "_stash", None)
    if not isinstance(state, dict):
        return world_memory(session).goals
    return state.setdefault("goals", {"count": 0, "spent": {}, "rest": {}})


def lair(session: Any) -> dict[str, Any] | None:
    """The nearest place with bandits or marauders that was not visited in the last days."""
    from vibqa.play import foes, loot, outings, skills

    world, rooms = getattr(session, "world", None), getattr(session, "lairs", None)
    obs = getattr(session, "cur", None) or {}
    cell, pos = P.parse_hex_id(obs.get("cell_id")), obs.get("pos")
    if not rooms or not hasattr(world, "_edges") or cell is None or not pos:
        return None
    now, been = loot._hours(session), memory(session).setdefault("lairs", {})
    if cell in rooms and P.is_interior(obs):
        been[str(cell)] = now
        return {"place": "here", "foes": dict(rooms[cell]), "here": True}
    if (door := skills.locked_target(obs)) and hasattr(world, "door_destination"):
        # The North Tunnel: the one lair of 43 with a locked door to the open. life_01_018 crossed the map
        # for it, and would have been sent there again.
        shut = P.parse_hex_id(world.door_destination(door))
        if shut in rooms:
            been[str(shut)] = now + SHUT_HOURS
    recent = {int(room) for room, hour in been.items() if now - hour < loot.REFILL_HOURS}
    if not _armored(session, obs):
        recent |= {room for room, kinds in rooms.items() if sum(kinds.values()) >= CROWD}
    starts = [at for at, _ in outings._wilderness_landings(world, cell, pos, set())]
    return next(iter(foes.nearest(world, rooms, starts, skip=recent, limit=1)), None)


def _armored(session: Any, obs: dict[str, Any]) -> bool:
    """Heavy steel in most slots. Before that, no lair with many people in one room."""
    worn = readiness.gear(session, obs)
    return worn is None or sum(1 for piece in worn.values() if piece["ok"]) >= ARMORED


CROWD, ARMORED = 8, 5
SHUT_HOURS = 24 * 30  # her Security will be better, or a key turns up
FEW_HAMMERS = 3
HALF_A_STOCK = readiness.HAMMERS // 2  # every life was asked to buy the tenth hammer (AI-737)
# Trayvond (placed as 00003646) sells both spells: SPLO and AIDT in Oblivion.esm.
SPELL_SHOP = ('Trayvond the Redguard in the Cheydinhal Mages Guild sells both, by day from 8. Use '
              'travel with query "Trayvond". Ask for Spells in the talk. ')
GUILD_IDS = ("0002228F", "00022296")  # Fighters, Mages
# Who takes new members in Chorrol, where the two halls stand side by side.
RECRUITERS = {"0002228F": ("Fighters Guild", "Vilena Donton"), "00022296": ("Mages Guild", "Teekeeus")}


def _guilds(ranks: dict[str, int], hour: Any) -> str:
    """How to join what she is not in yet. nat_01 fought for days in fur with free steel two towns away."""
    who = [RECRUITERS[g] for g in RECRUITERS if ranks.get(g, -1) < 0]
    early = isinstance(hour, (int, float)) and not SHOP_HOURS[0] <= hour < SHOP_HOURS[1]
    return ("Members may take the guild's steel armor, repair hammers and alchemy tools, sleep in its beds "
            "and learn its spells. Both halls are in Chorrol"
            + (f", use wait_hour with until {SHOP_HOURS[0] + 1}, as they are asleep now" if early else "")
            + ". " + " ".join(f"Use travel with query \"{name}\" ({guild}), then ask them: it brings up "
                              "joining, too. Say yes with menu_select." for guild, name in who))


WANT_ARM = "Fetch it"
MORE_BLOWS = "dozens of fights a level"
WEAK_ARM = 0.7  # a stored weapon this much weaker than the one carried is worth fetching for practice


def _free(session: Any, kind: str) -> str:
    """Armor or hammers the player may simply take, before any fight for them. Empty when no guild hall has
    any."""
    from vibqa.play import free_gear

    row = next((r for r in free_gear.offers(session, limit=None) if r["city"] and any(
        ("Repair Hammer" in t) == (kind == "hammers") for t in r["things"])), None)
    if row is None:
        return ""
    who = " It belongs to the guild, and you are a member." if row["guild"] else ""
    return (f"Free to take in {row['city']}, {row['place']}: {', '.join(row['things'])}.{who} "
            f"Use travel with query \"{row['place']}\" and there loot. Leave anything with a "
            "crime warning. ")


def _practice_arm(session: Any, items: Any, level: dict[str, Any]) -> str:
    """The weapon to practice with, when it is not at hand. nat_01_t stored both of its maces with a gain
    still to make, and two rusty daggers that land four times as many blows on a foe as its longsword."""
    from vibqa.play import loot

    gear, skill = getattr(session, "apparel", None), level.get("weapon") or kit.weapon(session)
    if gear is None or skill not in leveling.trainable(session):
        return ""
    gone = set(getattr(session, "broken_items", None) or ())

    def arm(fid: str | None) -> Any:
        w = gear.weapons.get(fid)
        return w if w and w.skill == skill and not w.two_handed and fid not in gone else None

    held = [w for i in items if (w := arm(P.fmt_id(P.parse_hex_id(i.get("id")))))]
    boxes = ((getattr(session, "_stash", None) or {}).get("containers") or {}).items()
    stored = [(w.rating, w.name, ref, box.get("place")) for ref, box in boxes if box.get("state") == "trusted"
              for fid in box.get("items") or {} if (w := arm(fid)) and w.weight <= loot.PRACTICE_WEIGHT]
    best = min(stored, default=None)
    where = f"{best[1]} is in your storage {best[2]} ({best[3]})" if best else ""
    if not held:
        return f"You carry no {skill} weapon to practice with: {where or 'take one from a body'}. "
    if best and best[0] <= WEAK_ARM * min(w.rating for w in held):
        return (f"{where}. {WANT_ARM}: on a weak foe each blow counts the same, and a weak weapon lands far "
                "more. It is drawn by itself, and your good one goes back in hand after. ")
    return "On a lone weak foe the practice weapon is drawn by itself, and your gear goes back on after. "


def _missed(session: Any, items: Any) -> set[str]:
    """Broken things this build has no replacement for: its only sword, or the only shield or heavy piece for
    a slot. A light boot or a shield already replaced is no reason to spend gold."""
    gear, gone = getattr(session, "apparel", None), getattr(session, "broken_items", None) or ()
    if gear is None:
        return set()
    whole = {P.fmt_id(P.parse_hex_id(i.get("id"))) for i in items} - set(gone)
    mine = kit.weapon(session)
    blade = any((w := gear.weapons.get(f)) and w.skill == mine and not w.two_handed for f in whole)
    covered = 0
    for f in whole:
        if piece := gear.by_id.get(f):
            covered |= piece.mask
    out = set()
    for f in gone:
        weapon, piece = gear.weapons.get(f), gear.by_id.get(f)
        if weapon and weapon.skill == mine and not blade:
            out.add(weapon.name)
        if piece and not piece.mask & covered and (kit.suits(session, piece) or "shield" in piece.slots()):
            out.add(piece.name)
    return out


def _to_brew(session: Any) -> str:
    """Where the next batch for practice comes from. onward_try_016 asked for `brew` four times and read the
    recipes three times, with nothing in the pack that went together."""
    from vibqa.play import market, preparation

    if tool := preparation.no_mortar(session):
        return tool.rstrip()
    if preparation._batches(session, (session.cur or {}).get("possessions") or {}):
        return "You carry a batch: use brew."
    out = "Nothing you carry makes a batch yet, so leave brew and the recipes alone. "
    if note := preparation.mates_note(session):
        out += f"You have piles that wait for a partner: {note}. " + (
            "gather goes where those grow. " if preparation.potions_met(session) else "")
    if market.mind_food(session)[1] and (who := market.food_shop_text(session)):
        out += f"Innkeepers sell food for a gold or two. Next: ask {who}, it buys what brews."
    return out


def _site(session: Any) -> str:
    """Where to go for a fight, a shield and hammers: the nearest lair, else any cave or ruin."""
    from vibqa.play import foes, levers, outings

    if near := lair(session):
        who = " and ".join(f"{n} {k.lower()}s" for k, n in near["foes"].items())
        if near.get("here"):
            text = f"You are in a lair ({who} to begin with). "
            if left := foes.alive(session):
                name = session.name_of(left[0]["ref"], left[0]["base"]) or "enemy"
                text += (f"{len(left)} alive in this part. The nearest is a {name}, {left[0]['ref']}, "
                         f"{round(left[0]['dist'])} units away: go_to that ref, then fight. ")
            return (f"{text}{levers.told(session)}Fight them one at a time and search each body. When a "
                    "room is empty, survey doors and go through one you have not used.")
        return (f"Bandits and marauders carry shields, armor and weapons. Nearest: {near['place']} ({who}). "
                f"Use travel with query \"{near['survey']}\". Fight them one at a time and search each body.")
    sites = outings.query(session).get("outings") or []
    site = next((s for s in sites if s.get("mapped_spawns_near_entry")), sites[0] if sites else None)
    if site is None:
        return "Leave town for a cave or ruin."
    return f"Nearest place: {site['place']}. Use travel with query \"{site['survey']}\"."


# Smiths whose merchant chest can hold a Steel Shield (XMRC and the leveled lists in Oblivion.esm).
SHIELD_SHOPS = (
    ("Agnete the Pickled", "Skingrad", "Hammer and Tongs"),
    ("Viator Accius", "Imperial City Market District", "Stonewall Shields"),
    ("Varnado", "Imperial City Market District", "The Best Defense"),
    ("Olfand", "Bruma", "Nord Winds"),
    ("Varel Morvayn", "Anvil", "Morvayn's Peacemakers"),
    ("Gundalas", "Leyawiin", "Best Goods and Guarantees"),
    ("Tadrose Helas", "Bravil", "Fighters Guild"),
    ("Rasheda", "Chorrol", "Fire and Steel"),
    ("Sabine Laul", "Chorrol", "Fighters Guild basement"),
)
SHIELD_PRICE = 100
SHOP_HOURS = (8, 19)


def opening_hour(hour: Any) -> int | None:
    """The hour to wait for when shops are shut now, or None by day."""
    shut = isinstance(hour, (int, float)) and not SHOP_HOURS[0] <= hour < SHOP_HOURS[1]
    return SHOP_HOURS[0] + 1 if shut else None


def shield_shop(session: Any, missing: Any, gold: float | None) -> tuple[str, str, str, bool] | None:
    """(smith, town, shop, whether shops are shut) to try next when only the shield is missing. Five levels of
    bodies had none."""
    from vibqa.play import chores, loot, market

    if (set(missing or ()) != {"shield"}
            or market.afford(session, gold or 0) < market._prices(session).get("shield", SHIELD_PRICE)
            or any("shield" in n.casefold() for n in chores.better_carried(session))):  # bought, not on yet
        return None
    seen, now = market._looked(session), loot._hours(session)
    hour = (getattr(session, "cur", None) or {}).get("game_hour")
    # nat_01_zzs came to Skingrad at midnight and went off to a mine at one, past the only errand it had.
    shut = isinstance(hour, (int, float)) and not SHOP_HOURS[0] <= hour < SHOP_HOURS[1]
    return next(((name, town, shop, shut) for name, town, shop in SHIELD_SHOPS
                 if now - seen.get(name, -loot.REFILL_HOURS) >= loot.REFILL_HOURS), None)


def _shield_shop(session: Any, missing: Any, gold: float | None) -> str:
    if not (found := shield_shop(session, missing, gold)):
        return ""
    name, town, shop, shut = found
    return ("You have the gold for a Steel Shield. "
            + (f"Shops are shut now. Go outside, fast_travel \"{town}\", use wait_hour with until "
               f"{SHOP_HOURS[0] + 1}, then " if shut else
               f"Go outside, fast_travel \"{town}\" if you are not there, ")
            + f"use travel with query \"{name}\" ({shop}) and ask them: it buys one if they have it. ")


def _storage(stash: dict[str, Any] | None) -> str:
    """Where to put things: where some are already, or a hall that is open to every member."""
    mine = [(ref, box) for ref, box in ((stash or {}).get("containers") or {}).items()
            if box.get("state") == "trusted" and box.get("permitted", True) and box.get("place")]
    if not mine:
        return ("Go to a sack or barrel in a hall of your guild, such as the Chorrol Fighters Guild Tower, "
                "aim at it")
    ref, box = max(mine, key=lambda pair: len(pair[1].get("items") or ()))
    return f"Go to your storage {ref} ({box['place']}), aim at it"


IN_FULL = 4  # quests in the goal with everything about them
GUILD = "Join the Mages Guild"
HALLS = {"Anvil": "Anvil Recommendation", "Bravil": "Bravil Recommendation", "Bruma": "Bruma Recommendation",
         "Cheydinhal": "Cheydinhal Recommendation", "Chorrol": "Fingers of the Mountain",
         "Leyawiin": "Leyawiin Recommendation", "Skingrad": "Skingrad Recommendation"}


def _halls(session: Any) -> str:
    """Which recommendations she has. The journal only says that she needs all of them."""
    master = getattr(session, "quest_catalog", None) or {}
    done = {master[form].title for form in quest_log.over(session) if form in master}
    have = [town for town, title in HALLS.items() if title in done]
    left = [town for town in HALLS if town not in have]
    return ((f"You have those of {', '.join(have)}. " if have else "")
            + (f"Still to get: {', '.join(left)}." if left else ""))


def _external_target_hint(session: Any, title: str, targets_note: str | None) -> str | None:
    """When inside a dungeon/interior and every live ESM target of `title` lies outside it, say so plainly."""
    if not targets_note or not targets_note.startswith("It points at "):
        return targets_note
    obs = getattr(session, "cur", None) or {}
    if not P.is_interior(obs):
        return targets_note
    from vibqa.play import quest_spots, quest_targets

    if any(str(r.get("name") or "").casefold() == title.casefold() for r in quest_spots.in_here(session)):
        return targets_note
    who = quest_targets.people(session, title)
    if not who:
        return targets_note
    here_names = {
        str(session.name_of(r.get("ref"), r.get("base")) or "").casefold()
        for r in P.nearby_raw(obs)
        if r.get("type") == "NPC_" and not r.get("dead")
    } if hasattr(session, "name_of") else set()
    world = getattr(session, "world", None)
    place = str(world.place(obs.get("cell_id")) if hasattr(world, "place") else "").casefold()
    if any(name.casefold() in here_names or (town and place and town.casefold() in place)
           for name, town in who):
        return targets_note
    return (targets_note.rstrip(".")
            + " — nothing more for this quest is inside this place; leave here and go to them.")


def _told(session: Any, quest: dict[str, Any]) -> str:
    """One quest: what the journal says, what she lacks for it, what it costs and what it risks.

    The list cut an entry at 160 characters, or gave only the risk, and sent her to the journal for the next
    step. In six sessions she opened it 44 times. "Blood of the Daedra" was read nine times and said the same
    86 characters every time (AI-478)."""
    from vibqa.play import (
        errands,
        hearsay,
        quest_news,
        quest_spots,
        quest_targets,
        quest_things,
        quest_uses,
        sought,
    )

    title, text = quest["title"], quest.get("text") or quest["entry"]
    pack = errands.in_the_pack(session, text)
    lacks = pack["not_in_your_pack"] if pack else ()
    parts = [text, quest_news.how(session, title, text), _halls(session) if title == GUILD else "",
             sought.terms(session, title),
             f"You carry {', '.join(pack['you_carry'])}." if pack and pack["you_carry"] else "",
             f"Not in your pack: {', '.join(lacks)}. A survey for it by name says where to get it." if lacks
             else "", f"Risk: {quest['risk']}" if quest.get("risk") else ""]
    ahead = (quest_spots.how(session, title)
             or quest_uses.how(session, title)
             or quest_things.how(session, title)
             or hearsay.how(session, title)
             or quest_spots.aim(session, title)
             or quest_spots.mark(session, title)
             or _external_target_hint(session, title, quest_targets.how(session, title)))
    return f"{title} ({' '.join(filter(None, parts))})" + (f" {ahead}" if ahead else "")


def _quest_score(session: Any, obs: dict[str, Any], saved_log: Any) -> int:
    """Live quest progress score so dungeon turns without a checkpoint save never falsely park `quests`."""
    score = len(saved_log)
    updates = getattr(session, "quest_updates", None)
    if updates is not None:
        score += len(getattr(updates, "pending", None) or ())
        score += int(getattr(updates, "moves", 0) or 0)
        live_quests = getattr(updates, "quests", None)
        if isinstance(live_quests, dict):
            score += sum(len(getattr(row, "done_stages", None) or ()) for row in live_quests.values())
    book = memory(session)
    cur_cell = P.fmt_id(P.parse_hex_id(obs.get("cell_id")))
    if cur_cell:
        seen_cells = book.setdefault("quest_cells", [])
        if cur_cell not in seen_cells:
            qspots = getattr(session, "quest_spots", None) or {}
            qaims = getattr(session, "quest_aims", None) or {}
            cell_int = P.parse_hex_id(cur_cell)
            open_forms = set(quest_log.stages_now(session)) - quest_log.over(session)
            in_quest_cell = any(
                s.cell == cell_int
                for form in open_forms
                for s in qspots.get(form, ())
            ) or (cur_cell in {P.fmt_id(c) for form in open_forms for c, _ in qaims.get(form, ())})
            if in_quest_cell:
                seen_cells.append(cur_cell)
        score += len(seen_cells)
    qitems = getattr(session, "quest_items", None) or ()
    items = (obs.get("possessions") or {}).get("items") or ()
    if qitems and items:
        seen_items = book.setdefault("quest_items_seen", [])
        for item in items:
            fid = P.fmt_id(P.parse_hex_id(item.get("id")))
            if fid and fid in qitems and fid not in seen_items:
                seen_items.append(fid)
        score += len(seen_items)
    elif seen_items := book.get("quest_items_seen"):
        score += len(seen_items)
    return score


def _balanced_leads(new: list[dict[str, Any]], limit: int = 6) -> list[dict[str, Any]]:
    """Round-robin unstarted leads by questline so one guild doesn't crowd out Daedric/Arena/DB/TG."""
    buckets: dict[str, list[dict[str, Any]]] = {}
    for card in new:
        buckets.setdefault(str(card.get("line") or "Jobs"), []).append(card)
    out: list[dict[str, Any]] = []
    while len(out) < limit and any(buckets.values()):
        for key in list(buckets):
            if buckets[key]:
                out.append(buckets[key].pop(0))
                if len(out) >= limit:
                    break
            else:
                del buckets[key]
    return out


def _quests(session: Any) -> str:
    """What is in the log and what could be. The user: seek quests out, pile them up, do one when ready."""
    from vibqa.play import alignment, quest_spots, quest_things, sought, talk

    mine, new, hers = talk.open_quests(session), talk.leads(session), alignment.of(session)
    barred = {q["title"]: why for q in mine if (
        why := alignment.refuses(session, q["title"]) or quest_things.theft(session, q["title"])
        or quest_spots.silent(session, q["title"]))}
    mine.sort(key=lambda q: (q["title"] in barred or sought.too_dear(session, q["title"]),
                             hers.prefers(alignment.quest_side(session, q["title"]))))
    text = sought.says(session)
    full = [q for q in mine if q["title"] not in barred][:IN_FULL]
    if mine:
        text += (("In your log: " + "; ".join(_told(session, q) for q in full)
                  + ". This is all the journal says about them. " if full else "") + (
                     ("Also in it" if full else "In your log")
                     + ", consult journal by title for those: " + ", ".join(
                         q["title"] + (f" ({more.rstrip('. ')})" if (
                             more := barred.get(q["title"]) or sought.terms(session, q["title"]) or (
                                 _halls(session) if q["title"] == GUILD else "")) else "")
                         for q in mine[len(full):])
                     + ". " if mine[len(full):] else "")
                 + "Do one only when you feel ready for it: weigh what it risks against your health, gear "
                 "and magicka. The rest can wait in the log. ")
    if new:
        picked = _balanced_leads(new, limit=6)
        text += "Known to start: " + "; ".join(
            f"{c['title']} in {c['area']} ({c['start'].split('. ')[0].rstrip('.')}. "
            f"{c['risk'].split('. ')[0]})"
            for c in picked) + ". "
    tail = ("On the way fight, loot, open chests and pick locks."
            if readiness.potions_plenty(session)
            else "On the way fight, loot, open chests, pick locks and pick herbs you pass.")
    return text + ("Use ask on people you meet: it asks them everything in one action. Accept what they "
                   "offer. " + tail)


def build(session: Any, obs: dict[str, Any], stash: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every goal as {id, goal, have, target, state, how}. `state` is open, later (with `why`) or done."""
    from vibqa.play import care, field_repair, market, preparation  # they lead back to this module

    rep = readiness.report(session, obs)
    saved = leveling.current(session)  # with the gains since the last save
    level, needs = leveling.plan(saved), rep["needs"]
    ranks = saved.get("skills") or {}
    counts = (saved.get("attribute_skill_counts") or [{}])[0]
    hammers = needs["hammers"]["have"] or 0
    alchemy, resto = ranks.get("Alchemy") or 0, ranks.get("Restoration") or 0
    gold = belongings.gold_count(obs.get("possessions") or {})
    items = (obs.get("possessions") or {}).get("items") or ()
    carried = {P.fmt_id(P.parse_hex_id(i.get("id"))) for i in items}
    broken = [session.name_of(None, f) or f for f in sorted(getattr(session, "broken_items", None) or ())
              if f in carried]
    missed = [n for n in broken if n in _missed(session, items)]
    worst = needs["condition"]["have"]
    to_smith, to_hammers = preparation.mending(session)
    whole = not to_hammers and (
        bool(to_smith) or not missed and (worst is None or worst >= preparation.SOUND))
    count = min(BUY, readiness.HAMMERS - hammers, int(((gold or 0) - KEEP_GOLD) // HAMMER_PRICE))
    buy = count > 0 and (not hammers and not whole
                         or bool(needs["health"]["met"]) and not needs["hammers"]["met"])
    building = level.get("state") == "building"
    raising = level.get("raise") or []
    short = level.get("need") or {}
    site, gift = cache(partial(_site, session)), cache(partial(_free, session))  # several goals ask for them
    rows: list[dict[str, Any]] = []

    def add(gid: str, goal: str, have: Any, target: Any, how: str, *, done: bool = False,
            later: str | None = None) -> None:
        rows.append({"id": gid, "goal": goal, "have": have, "target": target, "how": how,
                     "state": "done" if done else "later" if later else "open",
                     **({"why": later} if later and not done else {})})

    sparring = partner.how(session)
    if whose := keeper.advice(session, obs):
        add("own_things", "Get your own things back", None, None, whose)
    if level.get("state") == "waiting":
        # nat_01_zb took 25 decisions: bandits at one bedroll, a tent in the way of the next, then the hall.
        ranks_ = saved.get("faction_ranks") or {}
        hall = "Survey bed. "
        if any(ranks_.get(f, -1) >= 0 for f in GUILD_IDS):
            hall = ("In a guild hall, survey bed here. If no safe bed is near, finish what you came for "
                    "here, then fast_travel to a city with your guild. ")
        behind = getattr(getattr(session, "world", None), "behind_gate", None)
        gate = bool(behind and behind(obs.get("cell_id")))
        add("level_up", "Level up: sleep once this gate is closed" if gate else "Level up: sleep now",
            None, None, later=NO_BED if gate else None, how=
            "Use a near bed or bedroll without a crime warning and with no enemy about, in a cleared cave "
            "too. "
            + hall + "Choose " + ", ".join(f"{n} +{level['bonuses'][n]}" for n in raising) + ".")
    joined = saved.get("faction_ranks")
    if joined is not None:
        have = sum(1 for g in RECRUITERS if joined.get(g, -1) >= 0)
        add("guilds", "Join the Fighters Guild and the Mages Guild", have, len(RECRUITERS),
            _guilds(joined, obs.get("game_hour")), done=have == len(RECRUITERS))
    spell = None
    if building:
        left = level["majors_left"]
        if not short:
            spell = leveling.finisher(session)
            add("finish_level", "All bonuses are ready: finish the level and sleep", leveling.MAJORS - left,
                leveling.MAJORS,
                sparring + "Each rank of Blade counts. Then sleep." if sparring else
                f"Use practice now, anywhere without enemies: it casts {spell[0]} until {spell[1]} earns "
                "the level. Then sleep. Other skill gains before that are lost." if spell else
                "Fight with the sword in heavy armor. The tenth major gain earns the level.")
            rows.insert(0, rows.pop())
        worst_now = field_repair.worst(session, needs["condition"]["have"])
        worn_down = worst_now is not None and worst_now < field_repair.worn_down(session)
        how = {
            "Endurance": "Repair worn gear: it trains Armorer." if hammers and worn_down else
            sparring + "Any single weak enemy (rat, crab, wolf) serves too: spar with its ref. " if sparring
            and not any("shield" in b.casefold() for b in missed) else
            "Find a single weak enemy (rat, crab, wolf) and use spar on it before you kill it. "
            + site() + (" Your shield is broken: mend or replace it before you spar."
                                if any("shield" in b.casefold() for b in missed) else ""),
            "Strength": (sparring or leveling.strength_training(level) + " "
                         + _practice_arm(session, items, level) + site()),
            "Willpower": (f"Use practice anywhere without enemies: it casts {change[0]}, which raises "
                          f"{change[1]} fast." if (change := leveling.will_spell(session)) else
                          "Use practice in a guild hall."),
            # With the level almost over a Mysticism spell would end it. life_01_024 was told to cast one,
            # and looked for single plants on a hill, with 1,633 gold for what an innkeeper sells.
            "Intelligence": "Brew: any pair will do, and it uses up no major gain. "
            + ("Those are for Blade now. " if leveling.blade_short(saved) else "Too few of those are left. ")
            + _to_brew(session)
            if leveling.blade_short(saved) or level.get("hold") else
                            "Use practice anywhere without enemies: with Willpower full it casts a Mysticism "
                            "spell, a major skill you never fight with. Brewing counts too and uses up "
                            "no major gain: brew first.",
        }
        chance = leveling.by_the_way(saved, readiness.own_life(session) and rep["ready"])
        for name in raising:
            have = counts.get(name, 0)
            points = level["target_bonus"][name]
            add(name.casefold() if name in leveling.TARGETS else "attributes", f"{name} +{points} this level",
                have, level["target_gains"][name], how.get(name) or f"Train a skill of {name}.",
                done=name not in short,
                later="It comes by the way. You are fit for any quest: no trip and no brewing for it."
                if name in chance else None)
    saved_log = getattr(getattr(session, "saved_journal", None), "entries", None) or ()
    add("quests", "Collect quests, and do those you are ready for",
        _quest_score(session, obs, saved_log), None, _quests(session))
    gear = needs["gear"]
    shieldless = preparation.wants_shield(session, needs, gold)
    last_buy = preparation.only_hammers(session, rep)
    add("hammers", "Repair hammers", hammers, readiness.HAMMERS,
        ("The last thing to buy before Kvatch. " if last_buy else "")
        + f"Buy {count} hammers, about {HAMMER_PRICE} gold each, from {market.hammer_shop_text(session)}. "
        "Travel with their name as the query, open Barter, Miscellaneous tab. Then use repair: "
        + (", ".join(n for _, n in to_hammers) or "what is worn most") + "." if buy else
        gift("hammers")
        or "Search bodies, barrels and crates in caves, mines and ruins, not only in town. " + site(),
        done=needs["hammers"]["met"],
        # With a broken shield, a new one first: nat_01_zh stood at an armorer and only asked for hammers.
        # Four sessions crossed the province for single hammers, with a level to fight for (nat_01_zb to ze).
        later="Buy a shield first. It is worth more than mending the old one." if shieldless else
        "Have the smith mend the cheap pieces first." if to_smith and (gold or 0) >= SMITH_VISIT else
        # nat_01_zzx crossed half the map for the tenth. The fights for Blade use them up again.
        None if last_buy or hammers < HALF_A_STOCK and needs["health"]["met"] and needs["skills"]["met"]
        or hammers < FEW_HAMMERS and not whole else
        "Buy the healing spell first. A few hammers are enough for now."
        if preparation.can_learn_heal(session, rep, gold) else
        "Enough for now, as your gear is sound. Fight for this level, and take the ones you find on the way.")
    from vibqa.play import chores

    shop = _shield_shop(session, gear.get("missing"), gold)
    spare = chores.better_carried(session)
    add("armor", f"Put on what you carry: {', '.join(spare)}" if spare else
        "Buy a steel or iron shield" if shieldless else
        "Steel or better in every slot, with shield and sword", gear["have"], gear["target"],
        "Needed: " + ", ".join(f"{slot} (now {worn})" for slot, worn in (gear.get("missing") or {}).items())
        + (f". Broken: {', '.join(broken)}" if broken else "")
        + ". " + ("Use repair or loot: either puts it on. " if spare else "")
        + ("Buy a heavy shield first, Steel or Iron: travel with query "
                  "\"Rasheda\", open Barter, use buy to see the whole "
                  "stock. Searching has found none, and blocking is half of this build. "
                  if shieldless else "")
        + (gift("armor") or shop or site()),
        done=gear["met"])
    worst = needs["condition"]["have"]
    paid = [(c, n) for c, n in to_smith if c <= (gold or 0) - KEEP_GOLD]
    add("condition", "Have your worn-out gear repaired before the next trip" if paid else
        "Worn gear in good repair", worst, readiness.CONDITION,
        ("Have a smith mend " + ", ".join(f"{n} (about {c} gold)" for c, n in paid)
         + ". " + " in ".join(filter(None, market.smith_to_go_to(session)))
         + ": Repair in the talk, and all of these "
         "are mended at once. "
         if paid else "") + ("Use repair." if hammers or not paid else ""),
        done=needs["condition"]["met"] and not paid,
        later="Good enough for now. The last three hammers are for the field." if (
            not paid and 0 < hammers <= chores.KEEP_HAMMERS and (worst or 0) >= chores.WORN_DOWN)
        else None if hammers or paid else "No repair hammers yet.")
    add("alchemy", "Alchemy 25", alchemy, ALCHEMY,
        preparation.no_mortar(session)
        + "Brew any matching pair, five of each: about 5 points a potion. See next_batch.",
        done=alchemy >= ALCHEMY)
    brewed = needs["potions"]
    pot_done = bool(
        brewed["met"] or (readiness.potions_plenty(session, obs) and not preparation.mind_short(session)))
    add("potions", "Home-brewed healing potions", (brewed["have"] or {}).get("count", 0),
        readiness.POTIONS, preparation.no_mortar(session) + (
            f"{food} more healing ingredients pair with what you carry. Innkeepers sell ham and venison "
            f"cheaply: ask {who}, and it buys them. Then brew. "
            if (food := market.healing_food(session)[1]) and (who := market.food_shop_text(session, True))
            else "Gather ten Aloe Vera and ten Lady's Mantle, then brew. Use gather, more than once: with "
                 "none left around you it goes to where they grow."), done=pot_done,
        later=None if alchemy >= ALCHEMY else "The common healing plants need Alchemy 25.")
    room = readiness.practice_room(saved)
    add("restoration", "Restoration", resto, readiness.SKILLS["Restoration"],
        "Use practice in a guild hall.",
        done=leveling.heals_enough(session, resto),
        later="Willpower has its full bonus this level. Go on next level." if room == 0 else None)
    add("heal_spell", "Learn Heal Major Wounds", needs["heal_spell"]["have"] or 0, readiness.HEAL_PER_CAST,
        SPELL_SHOP + "Buy Heal Major Wounds (about 310 gold), and Protect too, if you know no shield spell. "
        f"You have {gold if gold is not None else '?'} gold.",
        done=needs["heal_spell"]["met"],
        later=None if resto >= HEAL_RANK else f"It needs Restoration {HEAL_RANK}.")
    add("shield_spell", "Learn a shield spell", None, None,
        SPELL_SHOP + "Buy Protect (about 70 gold). You can cast it now.",
        done=needs["shield_spell"]["met"], later=None if (gold or 0) >= 50 else "No gold for it yet.")
    held = (f"{level['majors_left']} major gains end this level. {level['minors']} minor gains come first."
            if building and level["hold"] else None)
    asked = readiness.skills(session)
    seen = leveling.forecast(saved, asked, needs["health"]["have"],
                             finish_with_spell=spell is not None)
    at = seen.get("reached_at_level") or {}
    mine = kit.weapon(session)
    for gid, name in (("blade", mine), ("heavy_armor", kit.armor(session))):
        have, target = ranks.get(name) or 0, asked[name]
        when = f" On course for level {at[name]}." if name in at else ""
        how = f"Take blows in {name.casefold()}."
        if gid == "blade":
            advice = (f"Practice {level['weapon']} first. Return to {mine} when the plan switches back."
                      if building and level["weapon"] != mine and "Strength" in short else
                      f"Fight with your {'sword' if mine == 'Blade' else 'mace'}.")
            how = sparring or advice + " " + _practice_arm(session, items, {"weapon": mine}).strip()
        add(gid, name, have, target, how + when, done=have >= target,
            later=held)

    if market.pile(session):
        add("sell", "Sell what you will never use", None, None, market.advice(session))
    # nat_01_v went through its pack at the sack for twelve decisions. All of the load was steel it wore.
    spare = market.spare(session)
    last = preparation.only_weight(rep)
    if sick := preparation.diseases(session, obs):
        carried = potions.find(obs, getattr(session, "magic", None), potions.CURE)
        away = care.turned_away(session)
        rest = 0 if carried or away else care.next_blessing(session)
        add("cure", f"Cure {' and '.join(sick)}", None, None,
            f"Use drink with query \"{potions.CURE}\": you carry {carried['count']} {carried['name']}."
            if carried else care.other_cure(session) if away else
            "Pray at the main altar of a town chapel: use travel with query \"Great Chapel of Stendarr\", in "
            "Chorrol, and inside with query \"Altar of the Nine\". Activate it. It gives "
            "one blessing a day: if it refuses, wait until after midnight and pray again.",
            later=f"You prayed today. The altar blesses again after midnight, in {rest} hours. Go on with "
                  "something else until then, or use wait_hour with until 1 if nothing else is left."
            if rest else None)
    packing = preparation.packs(session, obs, rep)
    store = market.to_pack(session) or sum(w for w, *_ in market.to_store(session)) >= market.WORTH_STORING
    heaviest = ", ".join(f"{n} ({w:g})" for w, n in spare[:6])
    if store:
        lighten = (f"{_storage(stash)} and use stash with direction deposit and no item. That stores "
                   + ("ingredients, alchemy tools and practice gear until there is room." if packing else
                      f"the gear you do not need: {heaviest}."))
    else:
        lighten = market.advice(session) or (
            f"Store or sell: {heaviest}." if spare else
            "Nothing spare is left. Each point of Strength carries five more.")
    add("weight", "Spare carry weight", needs["weight"]["have"], readiness.spare_weight(session),
        ("The last thing before Kvatch. " if packing else "") + lighten,
        done=needs["weight"]["met"],
        later="Cure yourself first. After this Kvatch begins." if last and sick else
        None if store or packing or sum(w for w, _ in spare) >= market.WORTH_STORING else
        "Nothing spare to store: the load is worn gear and tools. Each point of Strength carries five more.")
    tall = readiness.health_needed(session)
    add("health", "Health", needs["health"]["have"], tall, "It grows with Endurance each level.",
        done=needs["health"]["met"], later="It comes with the levels" + (
            f": {tall} at level {then['level']}." if (then := next(
                (r for r in seen.get("levels") or () if r["health"] >= tall), None)) else "."))
    now = level.get("open") or level
    # One trip for both: a mace gain now, and the sword gains after it.
    fetch = "".join(text for skill in dict.fromkeys((now.get("weapon") or mine, mine))
                    if WANT_ARM in (text := _practice_arm(session, items, {"weapon": skill})))
    if fetch:
        # A side note was not enough: nat_01_x went past its sack to a cave with the mace that kills in two.
        add("practice_weapon", "Fetch a weak weapon to practice with", None, None, fetch
            + f"Fast_travel to that town, go to the storage and use stash withdraw. It saves {MORE_BLOWS}.")
        rows.sort(key=lambda r: {"level_up": 0, "practice_weapon": 1}.get(r["id"], 2))
    if free := [g for g in ("armor", "hammers") if gift(g)]:
        # Gear for the taking in a town costs one fast travel and no risk. nat_01_t went into a fort with a
        # broken shield first, and had to leave after one fight.
        # A ninth hammer from across the province can wait for the weapon that saves dozens of fights.
        first = 1 if free[0] == "armor" or hammers < FEW_HAMMERS else 4
        rows.sort(key=lambda r: {"level_up": 0, free[0]: first, "practice_weapon": 2}.get(r["id"], 4))
    # nat_01_zo left Chorrol to pick flowers with 438 gold and a cuirass at 37 percent: this was sixth.
    ragged = worst is not None and worst < 100 * preparation.BADLY_WORN
    if paid and (ragged or preparation.mendable_shield(session)):
        rows.sort(key=lambda r: {"level_up": 0, "finish_level": 0, "condition": 1}.get(r["id"], 2))
    if shieldless:
        # The user: "needs to find a better shield soon". Inside the armor goal nat_01_zg passed it over.
        rows.sort(key=lambda r: {"level_up": 0, "finish_level": 0, "armor": 1}.get(r["id"], 2))
    if (gold or 0) >= preparation.SPELL_GOLD:
        # A heal of 25 a cast makes every fight after it cheaper. nat_01_zb had 532 gold and Restoration 29,
        # and crossed the province for one hammer instead.
        spells = [r for r in rows if r["id"] == "heal_spell" and r["state"] == "open"]
        ahead = ("level_up", "finish_level")
        rows.sort(key=lambda r: 0 if r["id"] in ahead else 1 if r in spells else 2)
    if last and sick:
        rows.sort(key=lambda r: {"level_up": 0, "cure": 1}.get(r["id"], 2))
    book = memory(session)
    if shop and not shieldless:
        rows.sort(key=lambda r: {"level_up": 0, "finish_level": 0, "armor": 1}.get(r["id"], 2))
    if (getattr(session, "goal", None) or {}).get("id") == "own_life":
        # Prepared for Kvatch once already. From here on the gear is there for the quests.
        first = {"level_up": 0, "finish_level": 0, "cure": 1, "condition": 2, "quests": 3}
        rows.sort(key=lambda r: first.get(r["id"], 4))
    # Whatever else is urgent, the free steel, hammers, beds and spells behind it are worth more.
    rows.sort(key=lambda r: {"level_up": 0, "finish_level": 1, "guilds": 2}.get(r["id"], 3))
    if shop and book.get("shield_shop") != shop:
        # The goal had been parked for searching bodies. Another smith is a new errand (nat_01_zzr).
        book["shield_shop"] = shop
        book["rest"].pop("armor", None)
        book["spent"].pop("armor", None)
    if chores.restless(session, obs):
        for r in rows:
            if r["state"] == "open" and r["id"] in ("willpower", "restoration") or (
                    r["id"] == "finish_level" and spell):
                r.update(state="later", why=chores.RESTLESS)
    casts = {"willpower": change[1] if (change := leveling.will_spell(session)) else "Restoration",
             "restoration": "Restoration", "finish_level": spell[1] if spell else None,
             "intelligence": (leveling.finisher(session, "Intelligence") or (None, None))[1]}
    for r in rows:
        if r["state"] == "open" and "Use practice" in str(r.get("how")) and (
                skill := casts.get(r["id"])) in chores.slow(session):
            r.update(state="later", why=chores.TOO_SLOW.format(skill, chores.SLOW))
    resting = {g for g, until in book["rest"].items() if until > book["count"]}
    if not any(r["state"] == "open" and r["id"] not in resting for r in rows):
        book["rest"].clear()
        resting = set()
    for r in rows:
        if r["state"] == "open" and r["id"] in resting:
            r.update(state="later", why=f"{STALLED} decisions on this without progress. Do something else, "
                                        "somewhere else, and it opens again.")
    helpless = shieldless or missed and not hammers
    if (step := afoot.quest(session, obs)) and (
            step.get("only") or "quests" not in resting and not helpless):
        detail = step["entry"] if step.get("only") else _told(
            session, {"title": step["title"], "entry": step["entry"]})
        for r in rows:
            if r["id"] == "quests":
                r.update(state="open", goal=f"Under way: {step['title']}", how=(
                    f"{detail} You are in the middle of it, so see this through before anything else. "
                    "Heal and repair on the way."), afoot=True)
            elif r["state"] == "open" and r["id"] not in ("own_things", *afoot.HERE) and not (
                    r["id"] == "condition" and hammers):
                r.update(state="later", why=afoot.AFTER)
        rows.sort(key=lambda r: r["id"] != "quests")
    return rows


def serve(session: Any, action: dict[str, Any], named: str | None) -> str:
    """The goal this decision works on. An action that cannot serve the named goal counts where it can."""
    fits = SERVES.get(str(action.get("type")))
    focus = world_memory(session).goal_focus
    # One accepted reply. The journal, the next prompt and consult can all read the same result.
    memory(session)["count"] += 1
    focus["pending"] = True
    gid = named if named in IDS and named != NONE else None
    if fits and gid not in fits:
        gid = focus["id"] if focus["id"] in fits else fits[0]
    if gid is None:
        return focus["id"] or NONE  # a look round or a menu step goes on with the same goal
    focus["id"] = gid
    return gid


# A level that is earned waits for a bed and for nothing else. onward_try_021 fought two attackers beside a
# bedroll, found it blocked and took the map to her guild hall. There it was set aside as twelve decisions
# without progress, and at the bed she pressed Cancel five times: "no bonuses are confirmed ready".
NEVER_PARKED = ("level_up",)


def note_progress(session: Any, rows: list[dict[str, Any]]) -> None:
    """Count the decisions spent on the current goal since it last moved. Turning to another goal and back
    does not reset it: Shara went between one shop and one cellar for 60 decisions (`nat_01_i`)."""
    focus = world_memory(session).goal_focus
    book = memory(session)
    for r in rows:
        old = book["spent"].get(r["id"])
        if old and old["value"] != r["have"]:
            old.update(n=0, value=r["have"])
            book["rest"].clear()  # something moved, so the others are worth another try
    if not focus.pop("pending", False):
        return
    row = next((r for r in rows if r["id"] == focus["id"]), None)
    if row is not None and row["state"] == "done":
        quests_row = next((r for r in rows if r["id"] == "quests" and r["state"] == "open"), None)
        if quests_row is not None:
            row = quests_row
            focus["id"] = "quests"
    if row is None or row["state"] != "open":
        focus["id"] = None
        return
    if row["id"] in NEVER_PARKED:
        return
    spent = book["spent"].setdefault(row["id"], {"n": 0, "value": row["have"]})
    spent["n"] += 1
    if spent["n"] > STALLED * (2 if row.get("afoot") else 1):  # a battle is long, and its journal waits
        spent["n"] = 0
        book["rest"][row["id"]] = book["count"] + RESTED
        focus["id"] = None
        row.update(state="later", why=f"{STALLED} decisions on this without progress. Do something else, "
                                      "somewhere else, and it opens again.")


def ordered(session: Any, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The goal being worked on, then open ones, then later ones, then what is done."""
    focus = world_memory(session).goal_focus.get("id")
    rank = {"open": 0, "later": 1, "done": 2}
    return sorted(rows, key=lambda r: (r["id"] != focus, rank[r["state"]]))


def _way_out(session: Any, obs: dict[str, Any]) -> str | None:
    """Name the first door out. In nat_01_zf the only exit was outside the nearby list."""
    from vibqa.play import outings, vision

    world, pos = getattr(session, "world", None), obs.get("pos")
    cell = P.parse_hex_id(obs.get("cell_id"))
    if (obs.get("mode") != 1 or not P.is_interior(obs) or not pos
            or cell not in getattr(world, "_cells", {}) or world.worldspace(P.fmt_id(cell))):
        return None
    history = getattr(session, "area_history", ())
    previous = history[-2] if len(history) >= 2 else None
    # A live exit survey can disclose a door beyond 2,000 units. A static hit alone cannot.
    live = {r["ref"] for r in P.nearby_raw(obs) if r["type"] == "DOOR" and not r["destroyed"]}
    live.difference_update(vision.access_warnings(session, obs))
    if not live:
        return None
    doors = world.exits(P.fmt_id(cell), pos, previous, vision._LIMIT)
    # The game draws by lot where some doors of the gate towers lead: they have no destination.
    outside = [d for d in doors if d.get("destination") and world.worldspace(d["destination"])]
    if outside:
        doors = outside
    else:
        # Going back and forth can evict the entrance from the five most recent cells.
        space = next((world._space(P.parse_hex_id(c)) for c in reversed(history) if world.worldspace(c)),
                     outings._WILDERNESS)
        way = world.atlas.reach(cell, pos).out(lambda there: there == space)
        doors = [d for d in doors if way and d["ref"] == P.fmt_id(way.steps[0][0].ref)]
    for door in doors:
        ref = door["ref"]
        if ref not in live or not door.get("approach"):
            continue
        dest = vision.door_context(world, history, ref).get("leads_to") or door.get("destination")
        if not dest:
            continue
        if P.parse_hex_id((obs.get("target") or {}).get("ref")) == P.parse_hex_id(ref):
            return f"If leaving, activate the targeted door {ref} to {dest} if safe."
        if getattr(session, "survey_query", None) == "exits":
            row = next((h for h in session.survey if h.get("ref") == ref and not h.get("static")), None)
            if not row or not row.get("can_approach") or row.get("i") is None:
                continue
            return f'If leaving, travel option {row["i"]} to {dest}. Activate only when targeting {ref}.'
        return f'If leaving, survey "exits" and travel via the option for {ref} to {dest}.'
    return None


def view(session: Any, obs: dict[str, Any], stash: dict[str, Any] | None = None) -> dict[str, Any]:
    """The goals for the player's observation."""
    rows = build(session, obs, stash)
    resting = len(memory(session)["rest"])
    note_progress(session, rows)
    if len(memory(session)["rest"]) < resting:
        rows = build(session, obs, stash)  # a step forward opened the others again
    focus = world_memory(session).goal_focus or {}
    rows = ordered(session, rows)

    def brief(r: dict[str, Any]) -> dict[str, Any]:
        return {"id": r["id"], "goal": r["goal"],
                **({"progress": f"{_n(r['have'])}/{r['target']}"} if r["target"] is not None else {}),
                "how": r["how"]}

    out: dict[str, Any] = {}
    if focus.get("id") and rows and rows[0]["id"] == focus["id"]:
        out["working_on"] = brief(rows[0])
    out["open"] = [brief(r) for r in rows if r["state"] == "open" and r["id"] != focus.get("id")]
    if any(r["state"] == "open" and "fast_travel" in r["how"] for r in rows):
        if hint := _way_out(session, obs):
            out["way_out"] = hint
    out["later"] = {r["id"]: r["why"] for r in rows if r["state"] == "later"}
    out["done"] = [r["id"] for r in rows if r["state"] == "done"]
    return out


def _n(value: Any) -> str:
    return "?" if value is None else f"{value:g}" if isinstance(value, float) else str(value)


def need_key(session: Any, obs: dict[str, Any] | None = None) -> tuple[Any, ...]:
    """Hashable snapshot of active preparation/supply/errand needs for rt-play 2-visit cooldowns (AI-1087)."""
    return readiness.need_signature(session, obs)


def status(session: Any, model_turn: int | None) -> dict[str, Any]:
    """The same goals for the web page."""
    rows = ordered(session, build(session, session.cur or {}, getattr(session, "_goal_stash", None)))
    focus = world_memory(session).goal_focus.get("id")
    return {"tracked": True, "source_session": session.id, "model_turn": model_turn, "goals": [
        {**{k: r[k] for k in ("id", "goal", "have", "target", "how", "state")},
         **({"why": r["why"]} if "why" in r else {}),
         "horizon": "now" if r["id"] == focus else r["state"]} for r in rows]}
