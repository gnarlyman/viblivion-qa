"""Next steps that need no thought (AI-380).

`nat_01` spent 41 percent of its 4,904 decisions on getting somewhere: look it up, walk, open the door, look
it up again. In 774 of 821 arrivals at a door the next decision was to go through it. The rest were locked
doors, doors that stood open, and enemies. An altar, a painting or a tomb she walked up to was always used.
A trapdoor to the floor where the goal is was taken in 7 cases of 7.

So one request now goes the whole way: through the doors, over the map to a far town, and on to what she
asked for. `travel` also takes a name, and looks it up itself. A `survey` for somebody or some place by its
whole name goes there too: that was the next decision in 122 of 130 cases. Arrived at a person, she asks them
what there is to ask, as she did in 57 of 73. `fast_travel` leaves the building first, and so does `gather`
when nothing grows in here. A notice with nothing to choose is acknowledged, and she is given its text. The
level-up screen is filled in by the plan she has followed for the whole level. A round of persuasion is played
out by the sizes of its wedges, and played again while it helps and a topic is still out of reach. A long
story is heard to its end, the only answer there is gets given, and with nothing left to ask she says goodbye.

Each step is an ordinary turn, with every check and save that goes with it. Only the question to the model is
left out. It is asked as soon as anything is not as expected.
"""

from __future__ import annotations

import math
import os
import re
from collections.abc import Iterable
from typing import Any

from vibqa.play import (
    afoot,
    alignment,
    belongings,
    books,
    breath,
    companions,
    creation,
    dialogue_gates,
    errands,
    field_repair,
    free_gear,
    gather,
    guides,
    heels,
    housing,
    hurting,
    lava,
    leveling,
    levers,
    lifts,
    liking,
    locks,
    loot,
    onlookers,
    potions,
    prospects,
    quest_guide,
    quest_log,
    quest_spots,
    quest_things,
    quest_uses,
    revisits,
    skills,
    smashers,
    sought,
    talk,
    told,
    trip,
    truce,
    v3,
    vision,
    welcome,
    whereabouts,
)
from vibqa.play import protocol as P
from vibqa.play.brain import onward_state
from vibqa.play.drivers import PLAYED_BY_MODEL
from vibqa.play.nav import ask, traps
from vibqa.play.quests.memory import quest_memory

ON = os.environ.get("VIBQA_ONWARD", "1") == "1"
STEPS = 24  # steps for one request
ON_THE_WAY = ("walk", "through", "hide", "pick", "unlock", "climb", "climbed")  # not there yet
HURT = 0.1  # share of full health lost since she asked, after which she decides anew
WEAK = 0.5  # of her health or magicka: resting first is her choice
CLICKS = 45  # of one persuasion: Olav took four rounds and two bribes
MEETING = 3  # waits of five seconds among the people of a place that the journal names (see `_linger`)
SCENE_WAITS = 60  # of three seconds each, while the game itself holds the controls
LISTENS = 4  # times she hears someone out by herself, after which something else is going on
THERE = ("arrived", "at_door")
STAY_OUT = "You stand outside before this door, as you meant to. Stay out here and do not go in."
NOTICES = belongings.NOTICES
OK = ("ok", "continue", "done")
RESTS = ("Wait", "Rest", "Sleep")
BED = "like to rest"  # "How long would you like to rest?"
FREE_ROUND = "a free round:"  # of persuasion, which costs nothing
PAID, HELD = "a bribe:", "held back until she is liked better:"
CHARM = "a Charm next:"
MARKER = "make this my active quest"  # only moves the compass arrow, which she never follows (0 of 19 times)
EXITS = "exits"
TOWNS = {*(c.casefold() for c in free_gear.CITIES), "kvatch"}
KEPT = ("ref", "name", "cell", "type")  # what a destination is known by
TAKEN = "take"  # the thing of a quest that lies there
AT_IT = 400.0  # units from there. `loot` goes up to it and looks at it
PEOPLE = ("NPC_", "SPAWN")
PLACES = ("CELL", "PLACE")
NAMESAKES = 3  # more than this with one name, and it is what they are, not who
AT_HAND = 8000.0  # units
AGAIN = 3.0  # hours of the game within which she decides whether to speak to the same person once more
ROUNDS = 2  # doors tried instead of the first
HIDES = 3  # waits at one door: somebody can come round the corner while she turns back to it
MOVED = 100.0  # units from one floor to the next at the least
BEDS = frozenset({"bed", "beds", "bedroll", "bedrolls", "a bed"})
IN_TOWN = 15000.0  # units on foot. The next town is several times as far
MARKER_NEAR = 5000.0  # units from its map marker she is at a place, and the marker is only a point beside it


def open_ways(session: Any, cells: Iterable[str], target: str | None = None) -> dict[str, Any] | None:
    """What is left to try in the region of these cells (`afoot.open_ways`)."""
    return afoot.open_ways(session, cells, target)


def _front_door(session: Any, plan: dict[str, Any]) -> bool:
    """Whether the building she asked for begins behind this door. vanilla_new_knight_048 was to wait outside
    the chapel of Skingrad for somebody who comes there at midnight. It went in and waited 17 hours, and he
    stood in the wall of the chapel when it came out (AI-1177)."""
    world = getattr(session, "world", None)
    return hasattr(world, "leads_into") and world.leads_into(plan["door"], plan["to"].get("cell"))


def asked(session: Any, action: dict[str, Any], obs: dict[str, Any]) -> dict[str, Any]:
    """The model has decided. Keep where it wants to be. Returns what to do now."""
    state = onward_state(session)
    state.plan, state.told = None, {}
    if action["type"] in ("travel", "survey") and action.get("query"):  # "home" is no name to arrive at
        action = {**action, "query": housing.meant(session, action["query"])}
    to: dict[str, Any] = {}
    door, beyond, following, then, whom = None, False, "walk", None, None
    foot = {k: True for k in v3.WALKS if action.get(k)}
    named = session.survey[action["option"]] if action["type"] == "travel" and "option" in action else action
    if action["type"] in ("travel", "go_to") and (away := _unseen(session, obs, named.get("ref"))):
        action = named = away
    if action["type"] in ("travel", "survey") and talk.not_given(session, action.get("query")):
        return {"type": "survey", "query": action["query"]}  # where it begins is hers to read first
    if action["type"] == "follow":
        state.led_by.add(action.get("ref"))
        # Savlian said "Let's move out!" and was through the door before the plan to follow him was there.
        if obs.get("mode") == 1 and all(r["ref"] != action.get("ref") for r in P.nearby_raw(obs)) and (
                name := session.name_of(action.get("ref"), None)):
            action = {"type": "travel", "query": name}
    if action["type"] == "travel" and "query" in action:
        to, beyond, following = {"query": action["query"]}, True, "look"
        action = {"type": "survey", "query": action["query"]}
    elif action["type"] == "survey":
        to, beyond, following = {"query": action["query"], "only_named": True}, True, "look"
    elif (action["type"] == "fast_travel" or action["type"] in ("wait", "wait_hour") and _outstays(
            session, action)) and P.is_interior(obs) and (door := _way_out(session, obs)):
        to, beyond, following, then = _exit(door), True, "look", action
        action = {"type": "survey", "query": EXITS}
    elif action["type"] == "travel":
        hit = session.survey[action["option"]]
        to = {"query": session.survey_query, **_kept(hit)}
        if hit.get("_good"):  # a merchant, for a thing she looked for
            to["query"] = hit["name"]
            errands.seek(session, hit["_good"])
        door, beyond = _door(session, hit), bool(hit.get("getting_there"))
    elif action["type"] == "go_to" and action.get("ref"):
        row = next((r for r in P.nearby_raw(obs) if r["ref"] == action["ref"]), {})
        door = row.get("ref") if row.get("type") in ("DOOR", "ACTI") else None
        if row.get("type") == "NPC_" and not row.get("dead") and row.get("hostile") != 1 and (
                name := session.name_of(row["ref"], row["base"])):
            to = {"query": name, "ref": row["ref"], "name": name, "cell": None, "type": "NPC_"}
    elif action["type"] == "follow" and (whom := next(
            (r for r in P.nearby_raw(obs) if r["ref"] == action["ref"]), None)):
        if name := session.name_of(whom["ref"], whom["base"]):
            to, beyond, following = {"query": name}, True, "follow"
    elif action["type"] == "ask" and obs.get("mode") == 1 and (whom := next(
            (r for r in P.nearby_raw(obs) if r["ref"] == action.get("ref")), None)):
        if name := session.name_of(whom["ref"], whom["base"]):
            to, beyond, following = {"query": name}, True, "ask"
    elif action["type"] == "gather":
        following = "gather"
    if door or to or action["type"] == "gather" or action["type"] in ("go_to", "loot") and action.get("ref"):
        state.plan = {"to": to, "door": door, "beyond": beyond, "next": following, "then": then,
                           "asked": action, "floors": [], "foot": foot,
                           "whom": whom and whom["ref"], "ask": following == "ask",
                           "warned": _warned(session),
                           "steps": 0, "cells": [obs.get("cell_id")], "passed": [], "quest": trip._quest(obs),
                           "hp": obs.get("hp") or 0.0}
    return action


def _warned(session: Any) -> bool:
    """Whether she has been told that she gets nowhere, as `seen["stalled"]` says it to her."""
    progress, gains = getattr(session, "progress", None), getattr(session, "gains", None)
    return bool(getattr(progress, "alert", None) or gains and gains.told())


def _kept(hit: dict[str, Any]) -> dict[str, Any]:
    return {**{k: hit.get(k) for k in KEPT}, **{k: hit[k] for k in (TAKEN, "sleep") if hit.get(k)}}


def _door(session: Any, hit: dict[str, Any]) -> str | None:
    """What to use at the end of this leg: a door, or a switch with something left to open. rt_shara_13 went
    up a tower to its gate control, and back down to the shut gate (AI-588)."""
    leg = hit.get("getting_there") or hit
    if leg.get("type") == "ACTI" and (leg is not hit or levers.opens(session, leg.get("ref"))):
        return leg["ref"]
    return leg["ref"] if leg.get("type") == "DOOR" and leg.get("ref") and skills.is_load_door(
        session, leg["ref"]) else None


def decide(session: Any, seen: dict[str, Any], note: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The next step as a decision, or None when the model has to be asked. `seen` is what it would get."""
    # A person or a script takes every step alone.
    if (not ON or not getattr(session, "new_game", False) or session.driver.name not in PLAYED_BY_MODEL
            or not (out := step(session, seen))):
        return None
    goal = (getattr(session, "_goal_focus", None) or {}).get("id")
    return {**out, "note": note}, {"why": out["why"], "note": note, "source": "onward", "calls": [],
                                   **({"goal": goal} if goal else {})}


def step(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """What goes without saying, or None: the next move is hers. She does not begin that crouched."""
    return _step(session, seen) or _up(session, getattr(session, "cur", None) or {})


def _step(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    state = onward_state(session)
    if (last := seen.get("last") or {}).get("action") in ("ask", "sit"):  # see `seats._talk`
        talk.spoken(session, ((last.get("result") or {}).get("speaker") or {}).get("ref"))
    if made := creation.step(session, seen):
        return made
    if notice := _notice(seen):
        lacks = told.note(session, notice)  # a door that says what it wants
        read = state.told.setdefault("just_read", [])
        read.append(f"{notice} {lacks}" if lacks else notice)
        if state.plan:
            state.plan["read"] = notice
        return {"action": {"type": "menu_select", "option": 0}, "why": f"A notice: {notice}"}
    if out := (_scene(session, seen) or creation.first_room(session, seen) or _air(session, seen)
               or _make_peace(session, seen) or _sent_away(session, seen)
               or _off_it(session, seen) or _arm(session, seen) or _rest(session, seen)
               or _guided(session, seen) or _mend(session, seen) or _leave_it(session, seen)
               or _read(session, seen)
               or _level_up(session, seen)
               or _persuade(session, seen) or _hear_out(session, seen) or _only_answer(session, seen)
               or _charm_them(session, seen) or _win_over(seen) or _trusted(session, seen)
               or _ask_on(session, seen) or _goodbye(session, seen)
               or _take_along(seen) or sought.step(session, seen) or _wait(seen) or _pick(session, seen)
               or _seen_in(session, seen)):
        state.told.setdefault("went_on", []).append(out["why"])
        return out
    plan = state.plan
    out = _goes_on(session, session.cur, plan, seen) if plan else None
    if out is None or plan["steps"] >= STEPS:
        if plan and (goal := _short_of(session, session.cur, plan, seen)):
            state.told["not_there_yet"] = seen["not_there_yet"] = goal
        state.plan = None
        return _locked(session, seen) or _linger(session, seen)
    plan["steps"] += 1
    state.told.setdefault("went_on", []).append(out["why"])
    return out


def _scene(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The game takes the controls while a scene plays, for 23 seconds after the talk in Haskill's chair. Two
    models tried nine ways to get up there, and each cost a decision (AI-512)."""
    why = "a scene plays, and no key works until it is over"
    if seen.get("mode") != "game" or not (getattr(session, "cur", None) or {}).get("controls_off") or (
            onward_state(session).told.get("went_on", ()).count(why) >= SCENE_WAITS):
        return None
    return {"action": {"type": "wait", "ms": 3000}, "why": why}


def _air(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """She is about to drown. rt_shara_26 hung before a hatch with five seconds of air, and spent them on
    waiting for an answer (AI-637)."""
    obs = getattr(session, "cur", None) or {}
    return breath.rescue(session, obs) if seen.get("mode") == "game" and not seen.get("busy") else None


def _outstays(session: Any, action: dict[str, Any]) -> bool:
    """Whether to wait here would be to stay where she is not wanted. Homes are locked for the night. A quest
    that goes on in this room is reason enough to stay."""
    if not (welcome.told(session) or action["type"] == "wait_hour" and welcome.guest(session)):
        return False
    here = P.parse_hex_id(session.cur.get("cell_id"))
    return not any(P.parse_hex_id(row.get("cell")) == here for _, title, _ in quest_spots.open_stages(session)
                   for row in quest_spots.rows(session, title))


def _sent_away(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """Somebody told her to leave: out, before they call the guards. Once a visit."""
    state, obs = onward_state(session), getattr(session, "cur", None) or {}
    if not welcome.told(session):
        state.sent_away = None
        return None
    if seen.get("mode") != "game" or seen.get("busy") or state.sent_away == obs.get("cell_id") or (
            skills._hostiles(obs, skills.HOSTILE_NEAR)) or (state.plan or {}).get("door"):
        return None
    state.sent_away = obs.get("cell_id")
    out = asked(session, {"type": "wait", "ms": 500}, obs)
    return None if out["type"] == "wait" else {"action": out, "why": "told to leave: out of here"}


def _make_peace(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """No enemy, but they fight her: a blow of hers hit them (AI-614), or she stayed in their home."""
    obs = getattr(session, "cur", None) or {}
    if seen.get("mode") != "game" or seen.get("busy") or not (ref := truce.due(session, obs)) or (
            alignment.of(session).moral == "evil"):
        return None
    onward_state(session).plan = None
    why = "she stayed in their home" if welcome.told(session) else "her blow hit a friend"
    return {"action": {"type": "yield", "ref": ref}, "why": f"{why}: she yields"}


def _off_it(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The walk is over, and she stands where the ground hurts. If this is where she wanted to be, she says
    what for."""
    state = onward_state(session)
    ended = ((seen.get("last") or {}).get("result") or {}).get("outcome")
    if getattr(session, "cur", None) and lava.inside(session, session.cur) and (
            tries := state.lava_tries) < lava.TRIES:
        state.plan, state.lava_tries = None, tries + 1
        return {"action": lava.way_off(session, session.cur, ended), "why": "she is in lava: out of it"}
    if traps.firing(session):
        return {"action": {"type": "rejoin_path"}, "why": traps.WHY}
    if smashers.on(session) and state.off_plate < smashers.TRIES and not (
            seen.get("mode") != "game" or skills._hostiles(session.cur, skills.HOSTILE_NEAR)):
        state.off_plate += 1
        return {"action": {"type": "rejoin_path"}, "why": smashers.WHY}
    if not smashers.on(session):
        state.off_plate = 0
    if not getattr(session, "cur", None) or not (
            hurting.turn_back(session) or ended not in THERE and hurting.burning(session)):
        return None
    state.plan = None  # what she asked for lies beyond it
    return {"action": {"type": "rejoin_path"}, "why": hurting.WHY}


def _guided(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """Somebody leads her for a quest (see `guides`). Out of sight, `_goes_on` looks for them."""
    state = onward_state(session)
    if out := guides.step(session, seen):
        said = state.told
        asked(session, out["action"], session.cur)
        state.told = said
    return out


def _mend(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """What she wears is falling apart, she has hammers, and nobody is near. batch1_neutral_044 was told of a
    helmet at 0 percent, went on with the plan and met the next troll (AI-818)."""
    obs = getattr(session, "cur", None) or {}
    if (seen.get("mode") != "game" or any(seen.get(k) for k in ("busy", "stalled", "pursuit"))
            or skills._submerged(obs) or skills._hostiles(obs, skills.HOSTILE_NEAR)
            or not (why := field_repair.due(session))):
        return None
    onward_state(session).plan = None
    session._mend_goes = getattr(session, "_mend_goes", 0) + 1  # `field_repair.tried` clears it
    return {"action": {"type": "repair"}, "why": why}


def _leave_it(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """She stands where a quest waits for a thing to leave her pack (AI-796). Once in each such place: when it
    stays in the pack, whoever plays decides."""
    obs = getattr(session, "cur", None) or {}
    if seen.get("mode") != "game" or seen.get("busy") or not getattr(session, "world", None) or (
            skills._hostiles(obs, skills.HOSTILE_NEAR)) or not (due := quest_spots.to_leave(session, obs)):
        return None
    tried = onward_state(session).left_here
    if due in tried:
        return None
    tried.add(due)
    title, thing = due
    return {"action": {"type": "drop", "item": thing}, "why": f"{title} waits for {thing} to be left here"}


def _read(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """A book in her pack does something once it is opened there. Somebody handed vanilla_new_evil_062 her
    orders. She put them on, cast them and dropped them, and only a search would have opened them."""
    obs = getattr(session, "cur", None) or {}
    if (seen.get("mode") != "game" or any(seen.get(k) for k in ("busy", "stalled", "pursuit"))
            or skills._submerged(obs) or skills._hostiles(obs, skills.HOSTILE_NEAR)):
        return None
    tried = onward_state(session).opened
    book = next((b for b in books.unread(session) if b.form not in tried), None)
    if book is None:
        return None
    tried.add(book.form)
    return {"action": {"type": "wear", "item": book.name}, "why": f"{book.name}: {books.says(book)}"}


def _locked(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The controls are locked while a talk ends. She was asked, and told to wait half a second."""
    why = "the controls are still locked"
    if not seen.get("busy") or seen.get("stalled") or (
            onward_state(session).told.get("went_on", ()).count(why) >= LISTENS):
        return None
    onward_state(session).told.setdefault("went_on", []).append(why)
    return {"action": {"type": "wait", "ms": 500}, "why": why}


def _linger(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The game stands still while she thinks, and 39 quests count seconds, most of them 5 to 15. Two women
    were to walk into The Flowing Bowl ten seconds after her. life_01_037 had asked four people there and
    waited 28 hours before those ten seconds were over (AI-476)."""
    from vibqa.play import curiosity

    obs, world = getattr(session, "cur", None), getattr(session, "world", None)
    if (seen.get("mode") != "game" or any(seen.get(k) for k in ("stalled", "busy", "pursuit")) or not world
            or not P.is_interior(obs) or skills._hostiles(obs, skills.HOSTILE_NEAR)):
        return None
    if not (name := " ".join(world.place(obs["cell_id"]).casefold().split())):
        return None
    waited = ((seen.get("last") or {}).get("result") or {}).get("outcome") == "waited"
    flows = getattr(session, "flows", None)
    # In rt-play the game does not stand still while she thinks: three times took rt_shara_06 52 seconds.
    most = 1 if flows and flows() else MEETING
    done = onward_state(session).lingered
    for title, text in quest_log.current(session).items():
        if not re.search(rf"\b{re.escape(name)}\b", text.casefold()):
            continue
        times = done.get(key := (title, text, name), 0)
        if (times < most or waited) and curiosity.unasked(session, ()):
            done[key] = times + 1
            why = f"{title} names this place: somebody may come"
            onward_state(session).told.setdefault("went_on", []).append(why)
            return {"action": {"type": "wait", "ms": 5000}, "why": why}
    return None


def _notice(seen: dict[str, Any]) -> str | None:
    menu = seen.get("menu") or {}
    rows = menu.get("options") or ()
    if menu.get("kind") not in NOTICES or not rows or not menu.get("text") or any(
            str(r.get("label")).strip().casefold() != MARKER for r in rows[1:]):
        return None
    text = menu["text"] if isinstance(menu["text"], str) else menu["text"][0]
    return text if str(rows[0].get("label")).strip().casefold() in OK else None


def _level_up(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The next click on the level-up screen. Her plan settled it with the first gain of the level: in all
    eight level-ups of the careers she chose what `leveling.rank` puts first, at four decisions each."""
    menu, base = seen.get("menu") or {}, leveling.current(session).get("attributes") or {}
    if menu.get("kind") != "level_up" or seen.get("stalled"):
        return None
    every = menu.get("options") or ()
    rows = [r for r in every if r.get("attribute")]
    if not rows or any("selected" not in r or r["attribute"] not in base for r in rows):
        return None  # what is chosen, or what it adds to, was not read
    best, chosen = leveling.on_screen(rows, base), [r["attribute"] for r in rows if r["selected"]]
    if any(n not in best for n in chosen):
        return None
    if left := [n for n in best if n not in chosen]:
        row = next(r for r in rows if r["attribute"] == left[0])
        why = f"{left[0]} {row['label'] if row['label'].startswith('+') else '+1'} for this level"
    elif row := next((r for r in every if r.get("label") == "Exit"), None):
        why = f"the level is taken: {', '.join(best)}"
    else:
        return None
    return {"action": {"type": "menu_select", "option": row["i"]}, "why": why}


def _arm(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """She has no weapon, and one lies free, or the one who took hers is dead (AI-401). There is nothing to
    think about."""
    from vibqa.play import preparation  # it imports the walk, and the walk this module

    obs = getattr(session, "cur", None) or {}
    if seen.get("mode") != "game" or obs.get("mode") != 1 or seen.get("busy"):
        return None
    offers = preparation.arm_offers(session, obs)
    return {"action": offers[0]["action"], "why": offers[0]["why"]} if offers else None


def at_bed(menu: dict[str, Any]) -> bool:
    """The menu asks how long to rest, not how long to wait."""
    return menu.get("kind") == "sleep_wait" and any(BED in str(t).casefold() for t in menu.get("text") or ())


def _rest(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """She is at a bed with a level earned. One hour of sleep brings the level-up screen."""
    menu = seen.get("menu") or {}
    row = next((r for r in menu.get("options") or () if r.get("label") in RESTS), None)
    if (not at_bed(menu) or not row or seen.get("stalled") or potions.infected(session.cur)
            or leveling.plan(leveling.current(session)).get("state") != "waiting"):
        return None
    return {"action": {"type": "menu_select", "option": row["i"]}, "why": "the level is earned: sleep"}


def _take_along(seen: dict[str, Any]) -> dict[str, Any] | None:
    """The open book is one a quest is after, and nobody owns it."""
    menu = seen.get("menu") or {}
    row = next((r for r in menu.get("options") or () if r.get("label") == "Take"), None)
    if not menu.get("for_a_quest") or not row or seen.get("stalled"):
        return None
    return {"action": {"type": "menu_select", "option": row["i"]}, "why": "a quest is after this book: taken"}


def _hear_out(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """Someone with a long story is still telling it. She was asked 20 times what to do meanwhile."""
    menu, why = seen.get("menu") or {}, "they are still talking"
    if menu.get("kind") != "dialogue" or menu.get("options") or seen.get("stalled") or (
            onward_state(session).told.get("went_on", ()).count(why) >= LISTENS):
        return None
    return {"action": {"type": "listen"}, "why": why}


def _only_answer(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """One thing to say, and Tab does not close a conversation. She said it 57 times out of 60, and pressed
    Tab in vain the other three."""
    menu = seen.get("menu") or {}
    rows = menu.get("options") or ()
    if menu.get("kind") != "dialogue" or len(rows) != 1 or seen.get("stalled"):
        return None
    why = f"the only answer: {rows[0].get('label')}"
    if onward_state(session).told.get("went_on", ()).count(why) >= LISTENS:
        return None
    return {"action": {"type": "menu_select", "option": rows[0]["i"]}, "why": why}


def _trusted(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """What this person held back, once she is liked well enough for it."""
    menu = seen.get("menu") or {}
    if menu.get("kind") != "dialogue" or seen.get("stalled"):
        return None
    ref = getattr(talk._memory(session), "_speaker", None)
    free, why = talk.opened(session, menu, ref), "liked well enough now to be greeted like a friend"
    if talk.warmer(session, menu, ref) and why not in onward_state(session).told.get("went_on", ()):
        return {"action": {"type": "ask"}, "why": why}
    if not talk._is_list(menu):  # what she answers to a question of theirs is a decision
        free -= {topic for who, topic in quest_memory(session).put_off if who == ref}
    row = next((r for r in menu.get("options") or () if str(r.get("label")).casefold() in free), None)
    why = row and f"liked well enough now to hear about {row['label']}"
    if not row or why in onward_state(session).told.get("went_on", ()):
        return None
    quest_memory(session).put_off.discard((ref, str(row["label"]).casefold()))
    return {"action": {"type": "menu_select", "option": row["i"]}, "why": why}


def _ask_on(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """On with the asking that a question of theirs broke off."""
    menu, why = seen.get("menu") or {}, "answered: on with what she came to ask"
    if (menu.get("kind") != "dialogue" or seen.get("stalled")
            or why in onward_state(session).told.get("went_on", ())
            or not talk.on_with_it(session, menu, getattr(talk._memory(session), "_speaker", None))):
        return None
    return {"action": {"type": "ask"}, "why": why}


def _goodbye(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """She has had her answer, and there is nothing else to ask here and nothing to buy. She left 17 times out
    of 22 then. The other times she asked about what she had heard from somebody else, which counts as new."""
    menu, last = seen.get("menu") or {}, seen.get("last") or {}
    rows = menu.get("options") or ()
    bye = next((r for r in rows if r.get("label") == "Goodbye"), None)
    if menu.get("kind") != "dialogue" or not bye or seen.get("stalled") or (
            last.get("clicked_label") in (None, "Goodbye")):
        return None
    if last["clicked_label"] == "Done" and not any(w.startswith(HELD) for w in _won(session)):
        return None  # she persuaded them for something: onward_try_037 won Chanel over to accuse her
    if (menu.get("persuasion") or {}).get("opens_at_higher_disposition") or any(
            r is not bye and r["label"] != "Persuasion" and talk.is_service(r["label"]) for r in rows):
        return None
    speaker = getattr(talk._memory(session), "_speaker", None)
    if any(not r.get("answered") for r in talk.topics(session, menu, speaker, set())):
        return None
    return {"action": {"type": "menu_select", "option": bye["i"]}, "why": "nothing left to ask here"}


def _wait(seen: dict[str, Any]) -> dict[str, Any] | None:
    """The hours are set. She began to wait or to rest all 29 times."""
    menu, last = seen.get("menu") or {}, (seen.get("last") or {}).get("result") or {}
    row = next((r for r in menu.get("options") or () if r.get("label") in RESTS), None)
    if menu.get("kind") != "sleep_wait" or not row or last.get("outcome") != "set" or "hours" not in last:
        return None
    return {"action": {"type": "menu_select", "option": row["i"]}, "why": f"for {last['hours']} hours"}


def _won(session: Any) -> list[str]:
    """What the harness itself did here to be liked better."""
    steps = onward_state(session).told.get("went_on", ())
    return [w for w in steps if w.startswith((FREE_ROUND, PAID, HELD))]


def _charm_them(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The free rounds did not get her there, and she has a Charm. That takes a goodbye, the spell and the
    same question again: `ask` does all of it (AI-791)."""
    menu, ref = seen.get("menu") or {}, onward_state(session).charm_next
    if menu.get("kind") != "dialogue" or not ref or seen.get("stalled") or (
            ref != getattr(talk._memory(session), "_speaker", None)):
        return None
    return {"action": {"type": "ask"}, "why": "a Charm, and the question again"}


def _win_over(seen: dict[str, Any]) -> dict[str, Any] | None:
    """Someone who would tell more if they liked her better. She always tried to be, and needed three
    decisions for it: a Charm she does not have, the conversation once more, and "Persuasion" (AI-442)."""
    menu, held = seen.get("menu") or {}, ((seen.get("last") or {}).get("result") or {}).get("held_back")
    row = next((r for r in menu.get("options") or () if r.get("label") == "Persuasion"), None)
    if menu.get("kind") != "dialogue" or not held or not row or seen.get("stalled"):
        return None
    return {"action": {"type": "menu_select", "option": row["i"]},
            "why": f"{HELD} {held[0]['needs_disposition']} for {talk._wanted(held[0])}"}


def _persuade(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The next click of a free round. shara_after_014 spent 20 decisions on two people. Every wedge she chose
    was the one the wheel's sizes had put first, and before paying she always tried what costs nothing."""
    menu, last = seen.get("menu") or {}, seen.get("last") or {}
    if menu.get("kind") != "persuasion" or len(onward_state(session).told.get("went_on", ())) >= CLICKS:
        return None
    rows = menu.get("options") or ()
    if wedges := [r for r in rows if "reaction" in r]:  # all four have to be played before she can leave
        best = (menu.get("wheel") or {}).get("best_next_by_rotation") or [r["label"] for r in wedges]
        row = next((r for r in wedges if r["label"] in best), None)
        why = row and f"{row['label']} ({row['reaction']}, {row['size_pct']} percent)"
    elif seen.get("stalled"):
        return None
    else:
        offer, result, won = menu.get("persuasion") or {}, last.get("result") or {}, _won(session)
        out_of_reach = (offer.get("opens_at_higher_disposition") or {}).get("topics") or ()
        done = next((r for r in rows if r.get("label") == "Done"), None)
        if done and won and not any(won[-1].endswith(f" for {t['topic']}") for t in out_of_reach):
            return {"action": {"type": "menu_select", "option": done["i"]}, "why": "that is high enough"}
        ref = getattr(talk._memory(session), "_speaker", None)
        put_off = {topic for who, topic in quest_memory(session).put_off if who == ref}
        heard = talk._heard(session, ref) | put_off
        held = [t for t in out_of_reach if t["topic"].casefold() in heard]  # she asked for these
        to = next(iter(held or out_of_reach), None)
        helps = last.get("clicked_label") == "Persuasion" or (
            (result.get("persuasion_round") or {}).get("net") or 0) > 0
        if not to:
            return None
        if offer.get("free_round") and (helps or not held):
            row, how = next((r for r in rows if helps and r.get("label") == "Start"), None), FREE_ROUND
        else:
            terms, spell = offer.get("bribe") or {}, liking.charm(session, ref)
            purse = (terms.get("gold_if_paid") or 0) + (terms.get("gold") or 0)
            left = held and liking.way(session, menu, to["topic"], terms, offer["disposition"],
                                       to["needs_disposition"], spell, purse)
            row, how = None, f"{PAID} {terms.get('gold')} gold,"
            if left == "charm" and done:
                onward_state(session).charm_next = ref
                row, how = done, f"{CHARM} {spell['name']},"
            elif left == "gold" and sum(w.startswith(PAID) for w in won) < dialogue_gates.MOST_BRIBES:
                row = next((r for r in rows if r.get("label") == "Bribe"), None)
        why = f"{how} {offer['disposition']} now, {to['needs_disposition']} for {to['topic']}"
    return {"action": {"type": "menu_select", "option": row["i"]}, "why": why} if row else None


def _short_of(session: Any, obs: dict[str, Any], plan: dict[str, Any], seen: dict[str, Any]) -> str | None:
    """What she set out for, when she stops on the way there, behind a door or before one. The last leg said
    "arrived", and "travel to the Sigil Stone" passed for done with half of the tower to go (AI-731)."""
    query, cell = plan["to"].get("query"), plan["to"].get("cell")
    end = ((seen.get("last") or {}).get("result") or {}).get("outcome")
    if not query or query == EXITS or not plan["beyond"] or plan["next"] not in ON_THE_WAY or (
            end == "travelled" or _leads_back(session, plan) or is_here(session, query, obs, seen)):
        return None
    there = plan["to"].get("type") == "CELL" and P.parse_hex_id(cell) == P.parse_hex_id(obs["cell_id"])
    return None if there else query


def _both_sides(session: Any, door: str) -> list[str]:
    """A door has a number on each side of it."""
    record = getattr(getattr(session, "world", None), "_by_ref", {}).get(int(door, 16))
    link = getattr(record, "link", None)
    return [door, f"{link:08X}"] if link else [door]


def _goes_on(session: Any, obs: dict[str, Any], plan: dict[str, Any],
             seen: dict[str, Any]) -> dict[str, Any] | None:
    held = obs.get("possessions") or {}
    hp, full = obs.get("hp") or 0.0, held.get("max_hp") or 0.0
    if seen.get("mode") != "game" or trip._quest(obs) != plan["quest"]:
        return None
    # A warning that comes up on the way ends it. One that was there before is what she decided with: "take
    # another way" was heard, and then each way ended with the look for it, 54 times out of 56.
    if seen.get("stalled") and not plan["warned"]:
        return None
    if use := _press(session, obs, plan, seen) or _examine(session, obs, plan, seen):
        return use
    if plan["next"] == "through" and obs.get("cell_id") != plan["cells"][-1]:
        # She ran past those on that side. batch1_good_059 lost 124 health to four outside a mine, and ran on
        # past the Goblin Warlords in it, with all her magicka and no other decision (AI-848).
        plan["foot"].pop("past_enemies", None)
    # At the door there is nothing left to run: one key, and she is out (AI-855).
    there = plan["next"] == "walk" and plan["door"] and skills._target_ref(obs) == plan["door"] and (
        (seen.get("last") or {}).get("result") or {}).get("outcome") in THERE
    if (not there and (hp < trip.PRESSED * full or heels.no_run(session))) if (
            plan["foot"].get("past_enemies")) else (
            seen.get("pursuit") or hp < WEAK * full or hp < plan["hp"] - HURT * full
            or (obs.get("mp") or 0.0) < WEAK * (held.get("max_mp") or 0.0) or trip.coming(session, obs)):
        return None
    cell, last = obs.get("cell_id"), (seen.get("last") or {}).get("result") or {}
    if (read := plan.pop("read", "")) and plan["next"] == "walk" and plan["to"]:
        # A notice stopped her on the way. "I have found the Shrine of Tiber Septim. Its entrance is blocked
        # by some kind of enchantment" is about where she is going, and she has to think again (AI-501).
        said = " ".join(read.casefold().split())
        names = (str(plan["to"].get(k) or "").casefold() for k in ("query", "name"))
        return None if any(name and name in said for name in names) else _look(plan)
    if plan["next"] == "walk" and last.get("outcome") == "travelled":  # the map took her to the town
        if str(last.get("place")).casefold() == str(plan["to"].get("name")).casefold():
            return None  # that was all she asked for
        plan["cells"].append(cell)
        return _look(plan)
    if plan["next"] == "unlock" or (plan["next"], last.get("outcome")) in (("follow", "lost"), ("ask", "left")
            ) and whereabouts.left(session, plan["whom"]):  # through a door, before her eyes
        return _look(plan)
    if plan["next"] == "ask" and last.get("via_ref"):
        plan["next"] = "walk"  # they stand on another floor or a deck: first through that door
    if plan["next"] in ("follow", "ask"):
        # shara_after_068 asked for Earana at seven in the evening, and three times stood at her locked room.
        if last.get("outcome") == "locked_door" and plan["to"] and (
                day := vision.day_of(session, plan["to"]["query"])):
            seen["their_day"] = day
        return None
    if plan["next"] == "gather":
        if last.get("outcome") != gather.OUTSIDE or not (door := _way_out(session, obs, land=True)):
            return None
        plan.update(to=_exit(door), then=plan["asked"], beyond=True)
        return _look(plan)
    # Shara stood before Jeanne's desk three times, with nothing under the crosshair, and left again (AI-575).
    if plan["next"] in ("walk", "take") and last.get("outcome") == "locked_door" and not plan.get("lid") and (
            lid := quest_things.lid(session, thing := plan["to"].get("ref") or plan["asked"].get("ref"))):
        plan.update(next="walk", door=lid, lid=thing)  # its lock is seen to like that of any door
        return {"action": {"type": "go_to", "ref": lid}, "why": "it lies under this lid"}
    if plan.get("lid") and (plan["next"] == "through" or plan["next"] == "pick" and _free(
            session, obs, plan["door"])):
        plan["next"] = "take"
        return {"action": {"type": "loot", "ref": plan["lid"]}, "why": "the lid is no longer locked"}
    if plan["next"] == "walk" and last.get("outcome") == "arrived" and plan["to"].get(TAKEN) and not (
            plan.get("lid")) and any(
            r["ref"] == plan["to"]["ref"] and r["dist"] <= AT_IT for r in P.nearby_raw(obs)):
        plan["next"] = "take"  # what the whole way was for
        return {"action": {"type": "loot", "ref": plan["to"]["ref"]}, "why": f"for the {plan['to'][TAKEN]}"}
    if plan["next"] == "take" and last.get("via_ref"):
        plan["next"] = "walk"  # near it, but behind the wall of its room
    if plan["next"] == "take":
        if (back := plan.get("back")) and last.get("took"):
            return {"action": asked(session, back, obs), "why": "with the key, on to where she was going"}
        return None  # she has it, or cannot get it. She went there six times for a locked one (AI-589)
    if (plan["next"], last.get("outcome")) in (("walk", "arrived"), ("cure", "drunk")) and plan["to"].get(
            "sleep") and _free(session, obs, plan["to"]["ref"]) and (
            leveling.plan(leveling.current(session)).get("state") == "waiting"):
        if potions.infected(obs):
            if plan["next"] == "cure" or not potions.find(obs, getattr(session, "magic", None), potions.CURE):
                return None
            plan["next"] = "cure"
            return {"action": {"type": "drink", "query": potions.CURE}, "why": "not to bed with this disease"}
        plan["next"] = "lie down"  # `_rest` says for how long
        return {"action": {"type": "activate"}, "why": "the level is earned: to bed"}
    if plan["next"] == "lie down":  # and no menu came
        vision.bed_taken(session, plan["to"]["ref"])
        if plan["to"]["query"].casefold().strip() not in BEDS:
            return None
        plan["to"] = {"query": plan["to"]["query"]}
        return _look(plan)
    if plan["next"] == "walk" and last.get("outcome") == "arrived" and (whom := _to_ask(session, obs, plan)):
        plan.update(next="ask", whom=whom)
        return {"action": {"type": "ask", "ref": whom}, "why": f"asking {plan['to']['name']}"}
    if plan["next"] == "walk" and last.get("outcome") == "locked_door" and not plan.get("back") and (
            goal := plan["to"].get("query") or _name_of(session, obs, plan["asked"].get("ref"))) and (
            key := locks.to_fetch(session, last.get("blocked_by"))):
        # By its name: from where the key lies, its reference is too far off for `go_to`.
        plan.update(to={"query": key}, back={"type": "travel", "query": goal, **plan["foot"]}, floors=[],
                    passed=[], cells=[cell])
        return _look(plan)
    if plan["next"] == "walk" and last.get("outcome") == "locked_door" and plan["to"]:
        ref = last.get("blocked_by")
        key = skills.key_held(session, obs, ref)
        if ref == plan.get("tried") or not key and not _may_pick(session, obs, seen, ref):
            if plan["to"].get("type") in PEOPLE and (day := vision.day_of(session, plan["to"]["name"])):
                seen["their_day"] = day
            return None
        plan.update(next="unlock", tried=ref)
        return {"action": {"type": "activate"} if key else _open_lock_action(session, seen),
                "why": f"she has the key: {key}" if key else "only a lock is in the way, and nobody minds"}
    if plan["next"] == "walk" and last.get("outcome") == "wrong_floor" and not last.get("via_ref") and (
            plan["to"] and plan["door"] and plan["door"] not in plan["floors"]):
        plan["floors"].append(plan["door"])
        return _look(plan)  # a balcony door. The next look leads to another one of the same place
    if plan["next"] == "walk" and (via := last.get("via_ref")) and via not in plan["floors"]:
        plan["floors"].append(via)
        plan.update(next="climb", bound=ask.bound_for(session, obs, plan["whom"] or plan["asked"].get("ref")))
        return {"action": {"type": "go_to", "ref": via}, "why": "this door leads to its floor"}
    if plan["next"] == "walk" and last.get("outcome") == "stuck" and _round_about(session, obs, plan):
        return {**_look(plan), "why": "no walk got to that door: another one leads there too"}
    if plan["next"] == "climb":
        if last.get("outcome") not in THERE or not _free(session, obs, plan["floors"][-1]):
            return None
        plan.update(next="climbed", at=obs["pos"])
        return {"action": {"type": "activate"}, "why": "to the other floor"}
    if plan["next"] == "climbed":
        if levers.needless(session, plan["floors"][-1]):  # a gate far away stands open now
            plan["next"] = "walk"
            return _look(plan) if plan["to"] else {"action": plan["asked"], "why": "on: the gate is open"}
        if cell == plan["cells"][-1] and math.dist(plan["at"], obs["pos"]) < MOVED:
            if plan["floors"][-1] in levers.drops(session) and plan.setdefault("falls", 0) < 2:
                plan["falls"] += 1  # it takes a second or two
                return {"action": {"type": "wait", "ms": 1500}, "why": "the floor gives way"}
            if (
                plan.get("unlocked") != plan["floors"][-1]
                and seen.get("last", {}).get("clicked_label")
                and plan["floors"][-1] not in told.refused_doors(session)
            ):
                plan["unlocked"] = plan["floors"][-1]  # "Door opened with Ulrich Leland's Key." It opens now
                return {"action": {"type": "wait", "ms": 1500}, "why": "the door opens"}
            return None  # it did not open
        if plan.get("bound"):
            ask.head_for(session, plan["bound"])
        if (plan.get("bound") or not plan["to"]) and (doors := ask.pending(session, obs)) and (
                doors[0]["ref"] not in plan["floors"]):
            # Two or three doors can lie between two floors. rt_shara_39 took the first one and then looked in
            # the Rending Halls for a door of the Flesh Spire. Urzara went into a lighthouse for a man on its
            # deck, and had forgotten him behind the door.
            plan["floors"].append(doors[0]["ref"])
            plan["next"] = "climb"
            return {"action": {"type": "go_to", "ref": doors[0]["ref"]}, "why": "the next door to its floor"}
        plan["next"] = "walk"
        _drawn(session, plan, plan["floors"][-1])
        return _look(plan) if plan["to"] else {"action": plan["asked"], "why": "on, from the other floor"}
    if plan["next"] == "walk":
        ref = plan["door"]
        if plan["foot"].get("outside") and not P.is_interior(obs) and last.get("outcome") in THERE and (
                not plan["beyond"] or _front_door(session, plan)):
            if last.get("next"):
                seen["last"] = {**seen["last"], "result": {**last, "next": STAY_OUT}}
            return None  # she wanted to stand before it. A gate on the way there is no such door
        if ref and last.get("outcome") in THERE and (other := vision.stand_in(session, obs, ref)):
            if skills._target_ref(obs) == other and _free(session, obs, other):
                plan.update(next="through", at=obs["pos"])
                return {"action": {"type": "activate"}, "why": "through the door that is there now"}
            if plan.get("other") == other:
                return None
            plan["other"] = other
            return {"action": {"type": "go_to", "ref": other}, "why": "another door stands there now"}
        if not ref or last.get("outcome") not in THERE or skills._target_ref(obs) != ref:
            return None
        if says := told.refusal(session):  # no use to crouch there or to spend picks on it once more
            seen["it_said"] = {k: says[k] for k in ("said", "hint")}
            return None
        if ref != plan.get("tried") and (key := skills.key_held(session, obs, ref)):
            plan.update(next="through", tried=ref, at=obs["pos"])
            return {"action": {"type": "activate"}, "why": f"she has the key: {key}"}
        if ref != plan.get("tried") and _only_watched(session, obs, seen, ref):
            plan.update(next="hide", tried=ref, hid=0)
            return _hide(session, obs, seen, plan)
        if not _free(session, obs, ref):
            if ref == plan.get("tried") or not _may_pick(session, obs, seen, ref):
                return None
            plan.update(next="pick", tried=ref)
            return {"action": _open_lock_action(session, seen),
                    "why": "only a lock is in the way, and nobody minds"}
        kind = P.FORM_TYPES.get((obs.get("target") or {}).get("form_type"))
        plan.update(next="through", at=obs["pos"])
        name = (seen.get("target") or {}).get("name") or "the door"
        if kind == "ACTI":
            if lifts.at_hand(session, ref):
                return None  # a lift that is there leaves by itself. To use it sends it away
            return {"action": {"type": "activate"}, "why": f"using {name}"}
        if not skills.is_load_door(session, ref) and skills.gate_state(session, ref) != "shut":
            return None  # activating it would shut it
        return {"action": {"type": "activate"}, "why": f"through {name}"}
    if plan["next"] == "hide":
        return _hide(session, obs, seen, plan)
    if plan["next"] in ("pick", "through") and (cell != plan["cells"][-1]) and (
            up := _up(session, obs)):
        return up
    if plan["next"] == "pick":
        if cell != plan["cells"][-1]:
            plan["cells"].append(cell)
            return _look(plan) if plan["to"] else None
        if read or skills._target_ref(obs) != plan["door"] or not _free(session, obs, plan["door"]):
            return None  # it did not open, or it spoke: then its lock is not drawn again at once
        plan.update(next="through", at=obs["pos"])
        return {"action": {"type": "activate"}, "why": "the lock is open"}
    if plan["next"] == "through":
        if plan["to"] and plan["beyond"] and levers.needless(session, plan["door"]):
            plan["floors"].append(plan["door"])
            plan["passed"], plan["cells"] = [], [cell]  # the way back from there is no ring
            return _look(plan)  # that was the switch of a gate on the way
        if cell == plan["cells"][-1] and plan["to"] and plan["beyond"] and (
                math.dist(plan["at"], obs["pos"]) >= MOVED):
            # A trap door from one floor to another of the same house. rt_shara_09 went up to Modryn Oreyn's
            # floor, and nothing went on from there (AI-565).
            plan["floors"].append(plan["door"])
            return _look(plan)
        if (
            read
            and cell in plan["cells"]
            and not plan.get("opens")
            and plan["door"] not in told.refused_doors(session)
        ):
            # "Door opened with Mages Guild Key." The door leads on as soon as she has read it.
            plan["opens"] = True
            return {"action": {"type": "wait", "ms": 500}, "why": "the door opens"}
        if cell == plan["cells"][-1] or not plan["beyond"] or plan["door"] in plan["passed"]:
            return None  # it did not open, the way leads in a ring, or this was all she asked for
        # The way up a tower can lead through one hall twice, on two floors of it. That is no ring, and
        # rt_shara_56 stopped there, with half of the way to the Sigil Stone to go (AI-731).
        plan["passed"] += _both_sides(session, plan["door"])
        if plan["then"]:
            herbs = plan["then"]["type"] == "gather"  # the plants grow outside the town wall too
            door = _way_out(session, obs, land=herbs) if herbs or P.is_interior(obs) else None
            if not (door or P.is_interior(obs)):
                onward_state(session).plan = None
                what = plan["then"].get("query") or ("the herbs" if herbs else "it")
                return {"action": plan["then"], "why": f"outside now, on to {what}"}
            if not door:
                return None
            plan["to"] = _exit(door)
        if plan["to"].get("type") == "CELL" and P.parse_hex_id(plan["to"]["cell"]) == P.parse_hex_id(cell):
            return None  # she asked for a place and is in it
        if plan["to"].get("query") and is_here(session, plan["to"]["query"], obs, seen):
            return None
        plan["cells"].append(cell)
        _drawn(session, plan, plan["door"])
        # Reuse the survey refreshed right after the door only when cell, query, and options match.
        q_want = str(plan["to"].get("query") or "").strip().casefold()
        q_have = str(getattr(session, "survey_query", "") or "").strip().casefold()
        if (
            not plan["foot"].get("outside")
            and q_want
            and q_want == q_have
            and P.parse_hex_id(getattr(session, "survey_cell", None)) == P.parse_hex_id(cell)
            and bool(seen.get("survey"))
            and bool(getattr(session, "survey", None))
        ):
            reused = _pick_from_current_survey(session, obs, plan, cell)
            if reused is not None:
                return reused
        return _look(plan)
    return _pick_from_current_survey(session, obs, plan, cell)


def _pick_from_current_survey(session: Any, obs: dict[str, Any], plan: dict[str, Any],
                              cell: Any) -> dict[str, Any] | None:
    here, same_space = cell, getattr(getattr(session, "world", None), "same_space", None)
    if plan["to"].get("type") in PEOPLE and plan["to"].get("cell") and same_space and same_space(
            plan["to"]["cell"], cell):
        # Out of doors each cell is one square of the map. rt_shara_06 came out of Llevana's house, saw her
        # down the street, two squares off, and took her for somebody else (AI-542).
        here = plan["to"]["cell"]
    # The ways out, shown when a reference is known to nobody, are not what she looked for.
    lost = _one(plan["to"]["query"]) and getattr(session, "survey_query", None) == "exits"
    i = None if lost else _found(session.survey, plan["to"], here, _is_in(session, plan["to"]["query"]))
    if i is None:
        return None
    hit = session.survey[i]
    if plan["to"].get("only_named") and (hit.get("failed_approaches") or hit.get("no_route") or not (
            _by_name(hit, plan["to"]["query"])) or _some_other(session, hit, obs)):
        return None  # she was looking round
    if plan["to"].get("only_named") and hit.get("danger"):
        return None  # to go where she died is for her to decide
    if plan["to"].get("only_named") and hit.get("name") in prospects.hopeless(session).values():
        return None  # she looked whether it is still after her. vanilla_new_evil walked back to it
    if revisits.in_vain(session, hit, plan["to"]["query"]):
        return None  # her last visits there brought nothing: whoever plans has to know
    plan["to"] = {"query": plan["to"]["query"], **_kept(hit)}
    if _leads_back(session, plan) or _door(session, hit) in (*plan["floors"], *plan["passed"]):
        return None  # from inside she asked for the street side of a door: she wanted to be outside
    if away := _unseen(session, obs, hit.get("ref")):
        plan["next"] = "take"
        return {"action": away, "why": f"unseen, for the {hit.get('name') or 'thing'}"}
    plan.update(door=_door(session, hit), beyond=bool(hit.get("getting_there") or plan["then"]), next="walk")
    return {"action": {"type": "travel", "option": i, **plan["foot"]},
            "why": f"on to {hit.get('name') or 'it'}"}


def _round_about(session: Any, obs: dict[str, Any], plan: dict[str, Any]) -> bool:
    """The walk to a door got stuck. Whether another door leads to the same place: she looks again without the
    first. On a plane of Oblivion a tower with six doors was given up twice for the one across the water."""
    door, to, world = plan["door"], plan["to"], getattr(session, "world", None)
    hit = next((h for h in session.survey if _same(h, to, None)), None) if "name" in to else None
    if not door or hit is None or door in plan["floors"] or not hasattr(world, "behind") or (
            plan.setdefault("rounds", 0) >= ROUNDS):
        return False
    itself = hit.get("ref") == door
    goal = world.behind(door) if itself else (
        P.parse_hex_id(str(hit.get("cell") or obs["cell_id"])),
        None if hit.get("type") == "CELL" else hit.get("approach") or hit.get("pos"))
    if goal is None or not ask.round_about(session, obs, door, goal):
        return False
    plan["rounds"] += 1
    plan["floors"].append(door)
    if itself:  # not that door, then, but the place behind it
        plan.update(to={"query": world.place(P.fmt_id(goal[0]))}, beyond=True)
    return True


def _press(session: Any, obs: dict[str, Any], plan: dict[str, Any],
           seen: dict[str, Any]) -> dict[str, Any] | None:
    """What she went up to is before her and works at a press: use it, whoever is about. Mazgra walked up to
    the Great Sigil Stone twice with two enemies coming, had no word of using it, and left again (AI-693).

    So is a door to another place, when she went to that door or runs past enemies. In 56 of 120 cases she
    stood at it with enemies near and then did something else. batch1_knight_033 went to a ladder to get away
    from three, and looked up where Blackwood lies, with the way out before it (AI-804)."""
    last, ref = (seen.get("last") or {}).get("result") or {}, plan["door"]
    if (plan["next"] != "walk" or not ref or last.get("outcome") not in THERE
            or not _free(session, obs, ref) or skills.key_held(session, obs, ref) or lifts.at_hand(
                session, ref)):
        return None
    name, bound = (seen.get("target") or {}).get("name"), plan["asked"]["type"] == "go_to"
    if P.FORM_TYPES.get((obs.get("target") or {}).get("form_type")) == "ACTI":
        why = f"using {name or 'it'}"
    elif (bound or plan["foot"].get("past_enemies")) and skills.refuge(session, ref):
        why = f"through {name or 'the door'}"
    else:
        return None
    plan.update(next="through", at=obs["pos"])
    return {"action": {"type": "activate"}, "why": why}


def _examine(session: Any, obs: dict[str, Any], plan: dict[str, Any],
             seen: dict[str, Any]) -> dict[str, Any] | None:
    """She went up to this very thing, and it does something when it is used. Nobody goes there for less.
    canvas_1 stood before each of the clues of its quest, and examined none (AI-793)."""
    last, ref = (seen.get("last") or {}).get("result") or {}, plan["to"].get("ref")
    if (plan["next"] == "walk" and ref and last.get("outcome") in THERE
            and (use := quest_uses.due(session, ref)) and use.blows):
        plan.update(next="through", door=ref, beyond=False, at=obs["pos"], look_in=False)
        return {"action": {"type": "cast", "item": use.name}, "why": "casting at it what the quest wants"}
    if (plan["next"] != "walk" or not ref or last.get("outcome") not in THERE
            or skills._target_ref(obs) != ref or skills.locked_target(obs) == ref):
        return None
    if use := quest_uses.due(session, ref):
        if use.kind != "CONT" and not _free(session, obs, ref):  # to look into a chest is no theft
            return None
        quest_uses.used(session, ref)
    else:
        base = next((r["base"] for r in P.nearby_raw(obs) if r["ref"] == ref), None)
        did = onward_state(session).did_use
        # A gate and its switch have rules of their own. What asks for an offering is for her to decide.
        if (not quest_uses.reacts(session, base, ref) or (ref, plan["quest"]) in did
                or not _free(session, obs, ref) or levers.known(session, ref)
                or skills.gate_state(session, ref)
                or base in (getattr(session, "door_asks", None) or {})):
            return None
        did.add((ref, plan["quest"]))
    plan.update(next="through", door=ref, beyond=False, at=obs["pos"],
                look_in=bool(use and use.kind == "CONT"))
    name = (seen.get("target") or {}).get("name") or (use and use.name) or "it"
    return {"action": {"type": "activate"}, "why": f"examining {name}" + (
        ": the quest goes on with it" if use else "")}


def _seen_in(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """She has looked into the chest that her quest is about, and that was all it wanted."""
    plan = onward_state(session).plan
    if not (plan and plan.get("look_in")) or (seen.get("menu") or {}).get("kind") != "container":
        return None
    plan["look_in"] = False
    return {"action": {"type": "press", "key": "tab"}, "why": "she has seen what is in it"}


def _drawn(session: Any, plan: dict[str, Any], door: str) -> None:
    """She came through a door that leads wherever the lot falls. "The Tower Portal" has five citadels behind
    it, each with a Sigil Stone, and the one she had in mind is most likely in another of them (AI-568)."""
    world, to = getattr(session, "world", None), plan["to"]
    if to.get("ref") and to.get("cell") and hasattr(world, "drawn_by_lot") and world.drawn_by_lot(door) and (
            world.area_kind(to["cell"]) == "interior"):
        plan["to"] = {"query": to["query"]}


def _free(session: Any, obs: dict[str, Any], ref: str) -> bool:
    """It is at the crosshair, neither a lock nor a law keeps her from it, and nobody would stay behind."""
    return skills._target_ref(obs) == ref and not (
        skills.locked_target(obs) == ref or _forbidden(session, obs, ref)
        or skills.is_load_door(session, ref) and companions.fighting(session, obs) and not (
            ((onward_state(session).plan or {}).get("foot") or {}).get("past_enemies")))


def _forbidden(session: Any, obs: dict[str, Any], ref: str) -> bool:
    """Whether the law keeps her from it: she has no reason to break it that suits her, or somebody looks on.
    Only a door can be worth it here. What to steal is for `loot` to say."""
    if told.opens_by_use(session, ref) or not (
            obs.get("crime_warning") or ref in vision.access_warnings(session, obs)):
        return False
    kind = P.FORM_TYPES.get((obs.get("target") or {}).get("form_type"))
    return (kind != "DOOR" or not alignment.may_enter_or_pick(session, ref)
            or not alignment.in_sight(session, ref) and bool(
                vision.shop_shut(session, ref) or alignment.watcher(session)))


def _only_watched(session: Any, obs: dict[str, Any], seen: dict[str, Any], ref: str) -> bool:
    """Whether she would open this door against the law, and only somebody who looks on keeps her from it."""
    return (skills._target_ref(obs) == ref and _forbidden(session, obs, ref)
            and P.FORM_TYPES.get((obs.get("target") or {}).get("form_type")) == "DOOR"
            and bool(alignment.may_enter_or_pick(session, ref)) and not vision.shop_shut(session, ref)
            and not onlookers.in_vain(session, ref)
            and not companions.fighting(session, obs)
            and (skills.locked_target(obs) != ref or _can_pick(session, seen)))


def _hide(session: Any, obs: dict[str, Any], seen: dict[str, Any],
          plan: dict[str, Any]) -> dict[str, Any] | None:
    """Crouched before the door until nobody looks on, and then through it. The house of Roland Jenseric
    stands in a street that the Watch walks day and night, and his quest goes on inside."""
    ref, ended = plan["door"], ((seen.get("last") or {}).get("result") or {}).get("outcome")
    if plan["hid"] and ((obs.get("body") or {}).get("sneaking") != 1
                        or ended in (onlookers.WATCHED, onlookers.BROKEN)):
        return None  # in vain, or something made her stand up
    if not plan["hid"] or alignment.watcher(session):
        plan["hid"], onward_state(session).crouched = plan["hid"] + 1, True
        return None if plan["hid"] > HIDES else {
            "action": {"type": "wait", "ms": 500}, "why": onlookers.WHY}
    if skills._target_ref(obs) != ref:  # to crouch lowers the view
        if plan.get("aimed"):
            return None
        plan["aimed"] = True
        return {"action": {"type": "go_to", "ref": ref}, "why": "back to the door, still crouched"}
    if skills.locked_target(obs) == ref:
        plan["next"] = "pick"
        return {"action": _open_lock_action(session, seen), "why": "nobody looks on"}
    plan.update(next="through", at=obs["pos"])
    return {"action": {"type": "activate"}, "why": "nobody looks on"}


def _up(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """She had crouched for a door, and that is over, whether it opened or not. vanilla_new_evil_021 crept
    away from a bear, and fought it crouched until it had killed her."""
    state = onward_state(session)
    if not state.crouched or obs.get("mode") != 1:
        return None
    state.crouched = False
    return {"action": {"type": "press", "key": "sneak"}, "why": "standing up again"} if (
        obs.get("body") or {}).get("sneaking") == 1 else None


def _may_pick(session: Any, obs: dict[str, Any], seen: dict[str, Any], ref: str) -> bool:
    """Only a lock keeps her out: no law that counts for her, and enough picks for it. Burd had allowed
    the search of Jearl's house. rt_life_11 came to its door three times, with 72 picks, and went to
    report that there was nothing to report (AI-609)."""
    if skills.locked_target(obs) != ref:
        return False
    if _forbidden(session, obs, ref) or companions.fighting(session, obs):
        return False
    return _can_pick(session, seen)


def _open_lock_action(session: Any, seen: dict[str, Any]) -> dict[str, Any]:
    level = (seen.get("target") or {}).get("lock_prompt")
    if locks.picks_carried(session) == 0 and (spell := locks.opener(session, level)) is not None:
        return {"type": "cast", "item": spell.name}
    return {"type": "activate"}


def _can_pick(session: Any, seen: dict[str, Any]) -> bool:
    target = seen.get("target") or {}
    return locks.door_worth(session, target.get("ref"), target.get("lock_prompt"), locks.security(session),
                             locks.picks_carried(session))


def _pick(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The lock of the door on her way is before her."""
    plan, menu = onward_state(session).plan, seen.get("menu") or {}
    if not plan or plan["next"] not in ("pick", "unlock") or menu.get("kind") != "lockpick":
        return None
    row = next((o for o in menu.get("options") or () if o.get("label") == "Auto Attempt"), None)
    if row is None or ((seen.get("last") or {}).get("result") or {}).get("tries"):
        return None  # she has tried as often as it is worth
    return {"action": {"type": "menu_select", "option": row["i"]}, "why": "picking the lock on her way"}


def _some_other(session: Any, hit: dict[str, Any], obs: dict[str, Any]) -> bool:
    """One of many with this name, somewhere else. rt_shara_52 looked round for the necromancers who lay in
    wait near Skingrad. The nearest one known sat in a cave near Bravil, and she took the map there, twice
    (AI-707)."""
    world, cell = getattr(session, "world", None), hit.get("cell")
    return hit.get("type") in PEOPLE and hasattr(world, "how_many") and world.how_many(
        str(hit.get("name") or "")) > NAMESAKES and not (
        cell and world.same_space(obs["cell_id"], cell) and hit.get("pos")
        and math.dist(obs["pos"], hit["pos"]) <= AT_HAND)


def _one(query: Any) -> str | None:
    """The reference, when she looks for one certain person among several with that name (AI-839)."""
    return str(query).strip().upper() if re.fullmatch("[0-9a-fA-F]{8}", str(query).strip()) else None


def _by_name(hit: dict[str, Any], query: str) -> bool:
    want = query.casefold().strip()
    return want.startswith("path to ") or (
        hit.get("type") in PEOPLE + PLACES and _called(hit) == want)


def _to_ask(session: Any, obs: dict[str, Any], plan: dict[str, Any]) -> str | None:
    """The person she has come to, unless they lead her somewhere or were asked a moment ago. Someone asleep
    wakes up (AI-443). rt_shara_09 stood at Jauffre's bed with the news of the gate, and left (AI-565)."""
    ref = skills._target_ref(obs)
    who = next((r for r in P.nearby_raw(obs) if r["ref"] == ref), None) if ref else None
    if who and who.get("dead"):
        return None  # batch1_neutral_044 asked a dead thief eight times, with a troll on her (AI-810)
    if plan.get("ask") and ref == plan["whom"]:
        return ref
    if ref and (one := _one(plan["to"].get("query"))) and ref != one:
        return None
    if who is None or plan["to"].get("type") not in PEOPLE or who.get("type") != "NPC_" or (
            session.name_of(ref, who.get("base")) != plan["to"]["name"]) or ref in onward_state(
            session).led_by:
        return None
    if talk.has_news(session, ref):
        return ref
    asked = [at for (whom, _), at in quest_memory(session).asked_at.items() if whom == ref]
    return None if any(loot._hours(session) - at < AGAIN for at in asked) else ref


def _leads_back(session: Any, plan: dict[str, Any]) -> bool:
    """Whether the door she asked for leads to where she was. Two of the girls asked for the door to Arvena
    Thelas' house to leave it, and were taken in again."""
    ref, world = plan["to"].get("ref"), getattr(session, "world", None)
    if plan["to"].get("type") != "DOOR" or not ref or not hasattr(world, "door_destination"):
        return False
    dest = world.door_destination(ref)
    return bool(dest) and P.parse_hex_id(dest) in {P.parse_hex_id(c) for c in plan["cells"]}


def _way_out(session: Any, obs: dict[str, Any], land: bool = False) -> str | None:
    """The next door towards the open air, or with `land` towards the open land beyond a town wall."""
    world = getattr(session, "world", None)
    if not hasattr(world, "way_out") or not obs.get("pos"):
        return None
    if land and not P.is_interior(obs):
        out = world.open_land(obs["cell_id"], obs["pos"], vision.no_go(session, obs))
        return out[0] if out else None
    return vision.way_out(session, obs)


def _unseen(session: Any, obs: dict[str, Any], ref: str | None) -> dict[str, Any] | None:
    """Not a step nearer to what only an unseen hand can take: `loot` goes there invisible. While a door is
    shut the walk goes as far as that door, where its key is used."""
    row = next((r for r in P.nearby_raw(obs) if r["ref"] == ref), None) if quest_guide.unseen(ref) else None
    if not row or skills.shut_door_on_the_way(session, obs, list(row["pos"])):
        return None
    return {"type": "loot", "ref": ref}


def _name_of(session: Any, obs: dict[str, Any], ref: str | None) -> str | None:
    base = next((r["base"] for r in P.nearby_raw(obs) if r["ref"] == ref), None) if ref else None
    return session.name_of(ref, base) if base else None


def _exit(door: str) -> dict[str, Any]:
    return {"query": EXITS, "ref": door, "name": None, "cell": None}


def _look(plan: dict[str, Any]) -> dict[str, Any]:
    plan["next"] = "look"
    query = plan["to"]["query"]
    return {"action": {"type": "survey", "query": query},
            "why": f"looking for {_one(query) and plan['to'].get('name') or query} from here"}


def _is_in(session: Any, name: str) -> bool:
    """Whether she is in the town of this name."""
    world, cell = getattr(session, "world", None), (session.cur or {}).get("cell_id")
    if not hasattr(world, "region") or not cell:
        return False
    return name.casefold().strip() in world.region(cell).casefold()


def is_here(session: Any, name: str, obs: dict[str, Any], seen: dict[str, Any]) -> bool:
    """Whether the room or the land that she is in bears this name. rt_life_23 went back out of a tower to the
    "Realm of Oblivion", looked for it from there, and walked 9,000 units to the gate out of it."""
    want, look = name.casefold().strip(), getattr(getattr(session, "world", None), "region", None)
    if want in TOWNS or not obs.get("cell_id"):
        return False
    here = seen.get("place") if P.is_interior(obs) else look(obs["cell_id"]) if look else None
    if want and want == str(here or "").casefold().strip():
        return True
    # A village has no room and no land of its own, only its marker. The search made on this spot knows it.
    hits = getattr(session, "survey", None) or []
    return (str(getattr(session, "survey_query", None) or "").casefold().strip() == want
            and P.parse_hex_id(getattr(session, "survey_cell", None)) == P.parse_hex_id(obs["cell_id"])
            and _at_its_marker(hits, want) and _found(hits, {"query": name}, obs["cell_id"]) is None)


def _at_its_marker(hits: list[dict[str, Any]], want: str) -> bool:
    """Whether the place of this name is the one she stands in."""
    return any(hit.get("type") == "PLACE" and _called(hit) == want and not hit.get("getting_there")
               and (hit.get("dist") or 0.0) <= MARKER_NEAR for hit in hits)


def _found(hits: list[dict[str, Any]], to: dict[str, Any], here: Any = None,
           there: bool = False) -> int | None:
    """The same thing as before. The first time, the only thing with that name: with two of them (or a kind
    of thing, like a bed) she chose the second 53 times out of 300. A room and the door to it are one. The
    only one here is meant, not those elsewhere: onward_try_007 asked for the altar of the chapel it stood in,
    and there are seven more in other towns. And its Great Chapel of Stendarr is the Chapel of Stendarr.
    Of several with exactly that name the person or the room is meant, not one of the doors to it. A town has
    no such name of its own, and any gate to it will do: onward_try_038 asked for Kvatch and was sent into a
    tent, to a shield called Kvatch Shield (AI-453). `there`: she is in it already."""
    if "name" in to:
        fits = [i for i, hit in enumerate(hits) if _same(hit, to, here)][:1]
    elif _one(to["query"]):
        fits = list(range(len(hits)))[:1]  # there is only one with this reference
    elif to["query"].casefold().strip() in BEDS:
        fits = _to_sleep_in(hits)
    elif shut_in(hits, to["query"]):
        return None
    else:
        want = to["query"].casefold().removeprefix("path to ").strip()
        # shara_after_006 stood at the gate of Cloud Ruler Temple, asked for it, and went down to its marker.
        fits = [i for i, hit in enumerate(hits)
                if want in f"{_called(hit)} {hit.get('leads_to')}".casefold() and not (
                    vision.other_person(hit, want)) and not (
                    hit.get("type") == "PLACE" and (hit.get("dist") or 0.0) <= MARKER_NEAR
                    and not hit.get("getting_there"))]
        if _at_its_marker(hits, want):
            # What is left is a way into it, or a thing that only bears its name: Brienne stood in Fellmoor,
            # asked for it, and left for a Fellmoor Red Wine in another land.
            fits = [i for i in fits if hits[i].get("type") in ("DOOR", *PLACES) or _called(hits[i]) == want]
        # There are two houses called Weatherleah. No way leads to the one a quest will bring later.
        fits = [i for i in fits if hits[i].get("can_approach")] or fits
        fits = [i for i in fits if not hits[i].get("no_way")] or fits  # (AI-573)
        fits = [i for i in fits if not hits[i].get("searched")] or fits
        # What is in this land, before its namesakes behind an Oblivion Gate (AI-561).
        fits = [i for i in fits if not hits[i].get("beyond_gate")] or fits
        # Of two shamans the one still alive. The other lay dead behind her (AI-572).
        fits = [i for i in fits if not hits[i].get("dead")] or fits
        # "Jauffre" is the person, not Jauffre's Chest. And a gate that is closed for good leads nowhere.
        fits = [i for i in fits if not hits[i].get("signpost") and not hits[i].get("over")]
        town = not there and want.split(",")[0] in TOWNS  # "Imperial City, Market District" is one too
        gates = [] if not town else [i for i in fits if hits[i].get("type") == "DOOR" and str(
            hits[i].get("name")).casefold().endswith(f" to {want}")][:1]
        fits = _straight_in(hits, fits, want, here) or [
            i for i in fits if _called(hits[i]) == want] or gates or fits or [
            i for i, hit in enumerate(hits) if _names_it(want, str(hit.get("name") or "").casefold())]
        # Of eight gates around Chorrol the one that a quest in her log is about (AI-567).
        fits = [i for i in fits if hits[i].get("for_quest") and hits[i].get("type") == "DOOR"][:1] or fits
        for kinds in (PEOPLE, *((p,) for p in PLACES)):
            named = [i for i in fits if hits[i].get("type") in kinds
                     and _called(hits[i]) == want]
            if named:
                fits = named
                break
        # Two towns have a "Mages Guild Basement". The one in this town is meant (AI-594).
        if fits and all(hits[i].get("type") in PLACES for i in fits):
            fits = _in_town(hits, fits) or fits
        elif not fits:  # the one chest or the one person that has the thing
            has = [i for i, hit in enumerate(hits) if str(hit.get("has")).casefold() == want]
            fits = has if len(has) == 1 else _in_town(hits, has)
            if not fits and len(hits) == 1 and hits[0].get("type") == quest_spots.KIND:
                fits = [0]  # a quest goes on there. It bears the name of the quest, whatever she called it
        if not town:
            local_has = [
                i for i, hit in enumerate(hits)
                if str(hit.get("has") or "").casefold() == want
                and not hit.get("searched")
                and hit.get("can_approach")
                and hit.get("ref")
                and _in_here(hit, here)
            ]
            if len(local_has) == 1 and not any(
                _in_here(hits[i], here) and not hits[i].get("searched") for i in fits
            ):
                fits = local_has
        first = {(hits[i].get("getting_there") or hits[i]).get("ref") for i in fits}
        if len(first) == 1 and None not in first:
            fits = sorted(fits, key=lambda i: hits[i].get("type") == "DOOR")[:1]
        elif fits and all(hits[i].get("type") in PEOPLE and _called(hits[i]) == want for i in fits):
            # Five necromancers bear one name, and any will do: the nearest that somebody saw. rt_life_12
            # looked twice, went to none, and walked back to the shrine to report them dead (AI-611).
            fits = [min(fits, key=lambda i: (bool(hits[i].get("static")) and not hits[i].get("seen"),
                                             hits[i].get("estimated_walk") or hits[i].get("dist") or 0.0))]
        elif len(near := [i for i in fits if hits[i].get("ref") and _in_here(hits[i], here)]) == 1 and (
                hits[near[0]].get("type") != "DOOR"):
            fits = near
    return fits[0] if len(fits) == 1 and hits[fits[0]].get("can_approach") else None


def _straight_in(hits: list[dict[str, Any]], those: list[int], want: str, here: Any) -> list[int]:
    """The door of this very room into the place she asks for, when the place itself was found by a longer
    way. From the living quarters of the Dagon Shrine rt_life_10 went back into the shrine and stood before
    the gate that had shut behind her. The way out was across the room (AI-599)."""
    round_about = [hit["estimated_walk"] for hit in (hits[i] for i in those) if hit.get("estimated_walk")
                   and hit.get("type") in PLACES and _called(hit) == want and hit.get("getting_there")]
    doors = [i for i in those if hits[i].get("type") == "DOOR" and _in_here(hits[i], here)
             and str(hits[i].get("leads_to")).casefold() == want and hits[i].get("can_approach")
             and not (hits[i].get("locked") or hits[i].get("mapped_lock"))]
    best = min(doors, key=lambda i: hits[i].get("dist") or 0.0, default=None)
    return [best] if best is not None and round_about and (
        (hits[best].get("dist") or 0.0) <= min(round_about)) else []


def _in_town(hits: list[dict[str, Any]], those: list[int]) -> list[int]:
    """The only one of them that she can walk to without leaving town."""
    close = [i for i in those
             if (hits[i].get("estimated_walk") or hits[i].get("dist") or math.inf) <= IN_TOWN]
    return close if len(close) == 1 else []


def shut_in(hits: Iterable[dict[str, Any]], query: Any) -> str | None:
    """What keeps her from the one she asked for by name, when a shut gate does. Nothing else will do then:
    rt_life_05 asked for Sheogorath, and was sent to the book Myths of Sheogorath six times (AI-584). Another
    way in that nobody knows how to get to is none either (AI-697)."""
    want = str(query).casefold().removeprefix("path to ").strip().removeprefix("the ")
    named = [hit for hit in hits if _called(hit).removeprefix("the ") == want]
    if not all(hit.get("shut_off") or hit.get("no_way") for hit in named):
        return None
    return next((hit["shut_off"] for hit in named if hit.get("shut_off")), None)


def _in_here(hit: dict[str, Any], here: Any) -> bool:
    """In sight, or known to lie in the room she is in."""
    return not hit.get("cell") or not hit.get("getting_there") and (
        P.parse_hex_id(hit["cell"]) == P.parse_hex_id(here) is not None)


def _to_sleep_in(hits: list[dict[str, Any]]) -> list[int]:
    """Any bed will do that she may lie in: here before one behind a door, free before rented, near before
    far. rt_shara_09 stood in the guild hall, whose bedrolls are free for members, and was sent to somebody
    else's bed, because that one alone was called "Bed" (AI-565)."""
    right = vision.BED_RIGHTS
    fits = [i for i, hit in enumerate(hits)
            if hit.get("can_approach") and hit.get("sleep") not in (None, right["other"], right["taken"])]

    def order(i: int) -> tuple[bool, bool, float]:
        hit = hits[i]
        return bool(hit.get("getting_there")), hit["sleep"] == right["rented"], hit.get("dist") or 0.0

    return sorted(fits, key=order)[:1]


def _called(hit: dict[str, Any]) -> str:
    """Its name, or the one she asked for when the game has another for the same place."""
    return str(hit.get("called") or hit.get("name")).casefold()


def _names_it(asked: str, name: str) -> bool:
    """Whether she said this name and more. One word is too little for that."""
    return " " in name and bool(re.search(rf"\b{re.escape(name)}(?!\w)", asked))


def _same(hit: dict[str, Any], to: dict[str, Any], here: Any) -> bool:
    if to["ref"] and hit.get("ref"):
        return hit["ref"] == to["ref"]
    # From afar a person is a place in a room. In that room they have a ref, and no cell of their own.
    # The last save has them where they are by now, so a newer save may name another room.
    return hit.get("name") == to["name"] and (
        hit.get("cell") == to["cell"] or bool(hit.get("at_save"))
        or not hit.get("cell") and P.parse_hex_id(to["cell"]) == P.parse_hex_id(here) is not None)
