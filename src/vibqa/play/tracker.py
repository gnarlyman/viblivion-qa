"""The goals of a preparation campaign, kept by the harness from game data (AI-364).

Shara wrote her own goals until `nat_01_h`. They went stale (150 decisions after she joined both guilds,
"join both guilds" was still listed), called themselves met from the start, and named healing practice
first while she looted. So the goals are now computed: what is missing, what has been done toward it, and
what cannot be worked on yet. The player says with each decision which one it serves, and that one is shown
first."""

from __future__ import annotations

from typing import Any

from vibqa.play import belongings, leveling, readiness
from vibqa.play import protocol as P
from vibqa.play.stash import TEST_HOURS

STALLED = 25  # decisions on one goal without a step forward, however often it was left and taken up again
RESTED = 60  # decisions such a goal is set aside for
ALCHEMY = 25  # the rank at which common plants show Restore Health
HEAL_RANK = 25  # Restoration that Heal Major Wounds needs
LAST_RESORT_GOLD = 40
LAIRS_TRIED = 2
CLOSE_LAIR = 40000  # game units: a few minutes' walk
BUY = 3  # hammers bought at a time, about 18 gold each
NONE = "none"
IDS = ("level_up", "practice_weapon", "finish_level",
       "endurance", "strength", "willpower", "attributes", "hammers", "armor",
       "condition", "alchemy",
       "potions", "restoration", "heal_spell", "shield_spell", "blade", "heavy_armor", "storage", "sell",
       "weight", "health", NONE)
# What an action works on, whatever the player calls it. The first is taken when the named goal does not fit.
SERVES = {
    "brew": ("alchemy", "potions"), "practice": ("willpower", "restoration"),
    "repair": ("endurance", "condition"), "gather": ("alchemy", "potions"), "sell": ("sell", "weight"),
    "stash": ("storage", "weight", "practice_weapon"),
    "loot": ("hammers", "armor", "alchemy", "potions"),
    "spar": ("endurance",),
    "attack": ("strength", "finish_level", "endurance", "armor", "hammers", "blade", "heavy_armor"),
}


def memory(session: Any) -> dict[str, Any]:
    """Decisions spent on each goal since it moved. Saved with the storage state, so a new session goes on."""
    state = getattr(session, "_stash", None)
    home = state if isinstance(state, dict) else session.__dict__
    return home.setdefault("goals", {"count": 0, "spent": {}, "rest": {}})


def lair(session: Any) -> dict[str, Any] | None:
    """The nearest place with bandits or marauders that was not visited in the last days."""
    from vibqa.play import foes, loot, outings

    world, rooms = getattr(session, "world", None), getattr(session, "lairs", None)
    obs = getattr(session, "cur", None) or {}
    cell, pos = P.parse_hex_id(obs.get("cell_id")), obs.get("pos")
    if not rooms or not hasattr(world, "_edges") or cell is None or not pos:
        return None
    now, been = loot._hours(session), memory(session).setdefault("lairs", {})
    if cell in rooms and P.is_interior(obs):
        been[str(cell)] = now
        return {"place": "here", "foes": dict(rooms[cell]), "here": True}
    recent = {int(room) for room, hour in been.items() if now - hour < loot.REFILL_HOURS}
    starts = [at for at, _ in outings._wilderness_landings(world, cell, pos, set())]
    found = [row for at in starts for row in foes.nearest(world, rooms, list(at), skip=recent, limit=1)]
    return min(found, key=lambda r: r["distance"], default=None)


FEW_HAMMERS = 3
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
    return (f"Free to take in {row['city']}, {row['place']}: {', '.join(row['things'])}.{who} fast_travel "
            f"\"{row['city']}\", survey \"{row['place']}\", go there and use loot. Leave anything with a "
            "crime warning. ")


def _practice_arm(session: Any, items: Any, level: dict[str, Any]) -> str:
    """The weapon to practice with, when it is not at hand. nat_01_t stored both of its maces with a gain
    still to make, and two rusty daggers that land four times as many blows on a foe as its longsword."""
    gear, skill = getattr(session, "apparel", None), level.get("weapon") or "Blade"
    if gear is None:
        return ""
    gone = set(getattr(session, "broken_items", None) or ())

    def arm(fid: str | None) -> Any:
        w = gear.weapons.get(fid)
        return w if w and w.skill == skill and not w.two_handed and fid not in gone else None

    held = [w for i in items if (w := arm(P.fmt_id(P.parse_hex_id(i.get("id")))))]
    boxes = ((getattr(session, "_stash", None) or {}).get("containers") or {}).items()
    stored = [(w.rating, w.name, ref, box.get("place")) for ref, box in boxes if box.get("state") == "trusted"
              for fid in box.get("items") or {} if (w := arm(fid))]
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
    blade = any((w := gear.weapons.get(f)) and w.skill == "Blade" and not w.two_handed for f in whole)
    covered = 0
    for f in whole:
        if piece := gear.by_id.get(f):
            covered |= piece.mask
    out = set()
    for f in gone:
        weapon, piece = gear.weapons.get(f), gear.by_id.get(f)
        if weapon and weapon.skill == "Blade" and not blade:
            out.add(weapon.name)
        if piece and not piece.mask & covered and (piece.heavy or "shield" in piece.slots()):
            out.add(piece.name)
    return out


def _site(session: Any) -> str:
    """Where to go for a fight, a shield and hammers: the nearest lair, else any cave or ruin."""
    from vibqa.play import outings

    if near := lair(session):
        who = " and ".join(f"{n} {k.lower()}s" for k, n in near["foes"].items())
        if near.get("here"):
            return (f"You are in a lair ({who} to begin with). Fight them one at a time and search each "
                    "body. When a room is empty, survey doors and go through one you have not used.")
        return (f"Bandits and marauders carry shields, armor and weapons. Nearest: {near['place']} ({who}). "
                f"Survey \"{near['survey']}\", then travel. Fight them one at a time and search each body.")
    sites = outings.query(session).get("outings") or []
    site = next((s for s in sites if s.get("mapped_spawns_near_entry")), sites[0] if sites else None)
    if site is None:
        return "Leave town for a cave or ruin."
    return f"Nearest place: {site['place']}. Survey \"{site['survey']}\", then travel."


def build(session: Any, obs: dict[str, Any], stash: dict[str, Any] | None = None) -> list[dict[str, Any]]:
    """Every goal as {id, goal, have, target, state, how}. `state` is open, later (with `why`) or done."""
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
    # The goal's rule: loot first and buy only as a last resort. A lair close by comes before the shop, until
    # a few have been searched for nothing.
    close, been = lair(session), len(memory(session).get("lairs") or ())
    missed = [n for n in broken if n in _missed(session, items)]
    buy = bool(missed) and not hammers and (gold or 0) >= LAST_RESORT_GOLD and (
        been >= LAIRS_TRIED or not close or close.get("distance", 0) > CLOSE_LAIR)
    building = level.get("state") == "building"
    raising = level.get("raise") or []
    short = level.get("need") or {}
    rows: list[dict[str, Any]] = []

    def add(gid: str, goal: str, have: Any, target: Any, how: str, *, done: bool = False,
            later: str | None = None) -> None:
        rows.append({"id": gid, "goal": goal, "have": have, "target": target, "how": how,
                     "state": "done" if done else "later" if later else "open",
                     **({"why": later} if later and not done else {})})

    if level.get("state") == "waiting":
        add("level_up", "Level up: sleep now", None, None,
            "The nearest bed or bedroll without a crime warning will do, in a cleared cave too. Survey bed. "
            "Choose " + ", ".join(f"{n} +{level['bonuses'][n]}" for n in raising) + ".")
    if building:
        full, left = leveling.FULL, level["majors_left"]
        if not short:
            add("finish_level", "All bonuses are +5: finish the level and sleep", leveling.MAJORS - left,
                leveling.MAJORS, "Fight with the sword in heavy armor. The tenth major gain earns the level, "
                "and every fight after this one is easier with it.")
        worn_down = (needs["condition"]["have"] or 100) < 100
        how = {
            "Endurance": "Repair worn gear: it trains Armorer." if hammers and worn_down else
            "Find a single weak enemy (rat, crab, wolf) and use spar on it before you kill it. "
            + _site(session) + (" Your shield is broken: until it is mended, spar blocks with the sword."
                                if any("shield" in b.casefold() for b in missed) else ""),
            "Strength": (f"Fight. The {left} major gains left can come from the sword (Blade). "
                         + _practice_arm(session, items, level) + _site(session)),
            "Willpower": "Use practice in a guild hall.",
        }
        for name in raising:
            have = counts.get(name, 0)
            add(name.casefold() if name in leveling.TARGETS else "attributes", f"{name} +5 this level", have,
                full, how.get(name) or f"Train a skill of {name}.", done=name not in short)
    add("hammers", "Repair hammers", hammers, readiness.HAMMERS,
        f"{', '.join(missed)} broken and no hammer left: this is the last resort, so buy {BUY} hammers. "
        "Survey \"general merchant\", open Barter, buy, then use repair at once." if buy else
        _free(session, "hammers")
        or "Search bodies, barrels and crates in caves, mines and ruins, not only in town. " + _site(session),
        done=needs["hammers"]["met"])
    gear = needs["gear"]
    add("armor", "Steel or better in every slot, with shield and sword", gear["have"], gear["target"],
        "Needed: " + ", ".join(f"{slot} (now {worn})" for slot, worn in (gear.get("missing") or {}).items())
        + (f". Broken: {', '.join(broken)}" if broken else "")
        + ". " + (_free(session, "armor") or _site(session)), done=gear["met"])
    worst = needs["condition"]["have"]
    add("condition", "Worn gear in good repair", worst, readiness.CONDITION, "Use repair.",
        done=needs["condition"]["met"], later=None if hammers else "No repair hammers yet.")
    add("alchemy", "Alchemy 25", alchemy, ALCHEMY,
        "Brew any matching pair, five of each: about 5 points a potion. See next_batch.",
        done=alchemy >= ALCHEMY)
    potions = needs["potions"]
    add("potions", "Home-brewed healing potions", (potions["have"] or {}).get("count", 0),
        readiness.POTIONS, "Gather ten Aloe Vera and ten Lady's Mantle, then brew.", done=potions["met"],
        later=None if alchemy >= ALCHEMY else "The common healing plants need Alchemy 25.")
    room = readiness.practice_room(saved)
    add("restoration", "Restoration", resto, readiness.SKILLS["Restoration"],
        "Use practice in a guild hall.", done=resto >= readiness.SKILLS["Restoration"],
        later="Willpower has its full bonus this level. Go on next level." if room == 0 else None)
    add("heal_spell", "Learn Heal Major Wounds", needs["heal_spell"]["have"] or 0, readiness.HEAL_PER_CAST,
        f"Buy it at a Mages Guild. You have {gold if gold is not None else '?'} gold.",
        done=needs["heal_spell"]["met"],
        later=None if resto >= HEAL_RANK else f"It needs Restoration {HEAL_RANK}.")
    add("shield_spell", "Learn a shield spell", None, None, "Buy one you can cast at a Mages Guild.",
        done=needs["shield_spell"]["met"], later=None if (gold or 0) >= 50 else "No gold for it yet.")
    held = (f"{level['majors_left']} major gains end this level. {level['minors']} minor gains come first."
            if building and level["hold"] else None)
    seen = leveling.forecast(saved, readiness.SKILLS, needs["health"]["have"])
    at = seen.get("reached_at_level") or {}
    for gid, name in (("blade", "Blade"), ("heavy_armor", "Heavy Armor")):
        have, target = ranks.get(name) or 0, readiness.SKILLS[name]
        when = f" On course for level {at[name]}." if name in at else ""
        how = "Take blows in heavy armor."
        if gid == "blade":
            how = "Fight with the sword. " + _practice_arm(session, items, {"weapon": "Blade"}).strip()
        add(gid, name, have, target, how + when, done=have >= target, later=held)
    boxes = (stash or {}).get("containers") or {}
    testing = {ref: b for ref, b in boxes.items() if b.get("state") == "testing" and b.get("permitted", True)}
    # Re-entry stops the absence clock. Only the ledger knows whether the interval qualified.
    due = min((ref for ref, b in testing.items() if b.get("due")),
              key=lambda ref: "hours_away" in testing[ref], default=None)
    away = max((b.get("hours_away", 0) for b in testing.values()), default=0)
    trusted = any(b.get("state") == "trusted" and b.get("permitted", True) for b in boxes.values())
    wait = f"Stay away for over {TEST_HOURS} hours in total ({away:g} so far)."
    add("storage", "A tested storage container", TEST_HOURS if due or trusted else int(away), TEST_HOURS,
        f"Use stash test on {due} to check the item." if due else "Use stash test on a permitted container.",
        done=trusted, later=wait if testing and not due else None)

    from vibqa.play import market  # market imports preparation

    if heap := market.pile(session):
        add("sell", "Sell what you will never use", None, None,
            f"Worth about {heap['base_value']} gold, weighs {heap['weight']}: {', '.join(heap['things'])}. "
            f"Survey \"{heap['buyer']}\", open Barter, then use sell."
            + (f" Do not go back to {', '.join(heap['refused_by'])}: refused already."
               if heap.get("refused_by") else ""))
    # nat_01_v went through its pack at the sack for twelve decisions. All of the load was steel it wore.
    spare = market.spare(session)
    add("weight", "Spare carry weight", needs["weight"]["have"], readiness.SPARE_WEIGHT,
        "Store or sell: " + ", ".join(f"{n} ({w:g})" for w, n in spare[:6]) + ".",
        done=needs["weight"]["met"],
        later=None if sum(w for w, _ in spare) >= market.WORTH_STORING else
        "Nothing spare to store: the load is worn gear and tools. Each point of Strength carries five more.")
    add("health", "Health", needs["health"]["have"], readiness.HEALTH, "It grows with Endurance each level.",
        done=needs["health"]["met"], later="It comes with the levels" + (
            f": {readiness.HEALTH} at level {tall['level']}." if (tall := next(
                (r for r in seen.get("levels") or () if r["health"] >= readiness.HEALTH), None)) else "."))
    fetch = _practice_arm(session, items, level.get("open") or level)
    if WANT_ARM in fetch:
        # A side note was not enough: nat_01_x went past its sack to a cave with the mace that kills in two.
        add("practice_weapon", "Fetch a weak weapon to practice with", None, None, fetch
            + f"Fast_travel to its town, go to it and use stash withdraw. It saves {MORE_BLOWS}.")
        rows.sort(key=lambda r: {"level_up": 0, "practice_weapon": 1}.get(r["id"], 2))
    if free := [g for g in ("armor", "hammers") if _free(session, g)]:
        # Gear for the taking in a town costs one fast travel and no risk. nat_01_t went into a fort with a
        # broken shield first, and had to leave after one fight.
        # A ninth hammer from across the province can wait for the weapon that saves dozens of fights.
        first = 1 if free[0] == "armor" or hammers < FEW_HAMMERS else 3
        rows.sort(key=lambda r: {"level_up": 0, free[0]: first, "practice_weapon": 2}.get(r["id"], 4))
    book = memory(session)
    resting = {g for g, until in book["rest"].items() if until > book["count"]}
    if not any(r["state"] == "open" and r["id"] not in resting for r in rows):
        book["rest"].clear()
        resting = set()
    for r in rows:
        if r["state"] == "open" and r["id"] in resting:
            r.update(state="later", why=f"{STALLED} decisions on this without progress. Do something else, "
                                        "somewhere else, and it opens again.")
    return rows


def serve(session: Any, action: dict[str, Any], named: str | None) -> str:
    """The goal this decision works on. An action that cannot serve the named goal counts where it can."""
    fits = SERVES.get(str(action.get("type")))
    focus = session.__dict__.setdefault("_goal_focus", {"id": None})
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


def note_progress(session: Any, rows: list[dict[str, Any]]) -> None:
    """Count the decisions spent on the current goal since it last moved. Turning to another goal and back
    does not reset it: Shara went between one shop and one cellar for 60 decisions (`nat_01_i`)."""
    focus = session.__dict__.setdefault("_goal_focus", {"id": None})
    book = memory(session)
    for r in rows:
        old = book["spent"].get(r["id"])
        if old and old["value"] != r["have"]:
            old.update(n=0, value=r["have"])
            book["rest"].clear()  # something moved, so the others are worth another try
    if not focus.pop("pending", False):
        return
    row = next((r for r in rows if r["id"] == focus["id"]), None)
    if row is None or row["state"] != "open":
        focus["id"] = None
        return
    spent = book["spent"].setdefault(row["id"], {"n": 0, "value": row["have"]})
    spent["n"] += 1
    if spent["n"] > STALLED:
        spent["n"] = 0
        book["rest"][row["id"]] = book["count"] + RESTED
        focus["id"] = None
        row.update(state="later", why=f"{STALLED} decisions on this without progress. Do something else, "
                                      "somewhere else, and it opens again.")


def ordered(session: Any, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The goal being worked on, then open ones, then later ones, then what is done."""
    focus = (getattr(session, "_goal_focus", None) or {}).get("id")
    rank = {"open": 0, "later": 1, "done": 2}
    return sorted(rows, key=lambda r: (r["id"] != focus, rank[r["state"]]))


def view(session: Any, obs: dict[str, Any], stash: dict[str, Any] | None = None) -> dict[str, Any]:
    """The goals for the player's observation."""
    rows = build(session, obs, stash)
    resting = len(memory(session)["rest"])
    note_progress(session, rows)
    if len(memory(session)["rest"]) < resting:
        rows = build(session, obs, stash)  # a step forward opened the others again
    focus = getattr(session, "_goal_focus", None) or {}
    rows = ordered(session, rows)

    def brief(r: dict[str, Any]) -> dict[str, Any]:
        return {"id": r["id"], "goal": r["goal"],
                **({"progress": f"{_n(r['have'])}/{r['target']}"} if r["target"] is not None else {}),
                "how": r["how"]}

    out: dict[str, Any] = {}
    if focus.get("id") and rows and rows[0]["id"] == focus["id"]:
        out["working_on"] = brief(rows[0])
    out["open"] = [brief(r) for r in rows if r["state"] == "open" and r["id"] != focus.get("id")]
    out["later"] = {r["id"]: r["why"] for r in rows if r["state"] == "later"}
    out["done"] = [r["id"] for r in rows if r["state"] == "done"]
    return out


def _n(value: Any) -> str:
    return "?" if value is None else f"{value:g}" if isinstance(value, float) else str(value)


def status(session: Any, model_turn: int | None) -> dict[str, Any]:
    """The same goals for the web page."""
    rows = ordered(session, build(session, session.cur or {}, getattr(session, "_goal_stash", None)))
    focus = (getattr(session, "_goal_focus", None) or {}).get("id")
    return {"tracked": True, "source_session": session.id, "model_turn": model_turn, "goals": [
        {**{k: r[k] for k in ("id", "goal", "have", "target", "how", "state")},
         **({"why": r["why"]} if "why" in r else {}),
         "horizon": "now" if r["id"] == focus else r["state"]} for r in rows]}
