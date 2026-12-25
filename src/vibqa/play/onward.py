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
from typing import Any

from vibqa.play import (
    belongings,
    companions,
    dialogue_gates,
    errands,
    free_gear,
    gather,
    hurting,
    leveling,
    loot,
    quest_log,
    skills,
    sought,
    talk,
    told,
    trip,
    vision,
    whereabouts,
)
from vibqa.play import protocol as P
from vibqa.play.drivers import MODEL_DRIVERS

ON = os.environ.get("VIBQA_ONWARD", "1") == "1"
STEPS = 24  # steps for one request
HURT = 0.1  # share of full health lost since she asked, after which she decides anew
WEAK = 0.5  # of her health or magicka: resting first is her choice
CLICKS = 45  # of one persuasion: Olav took four rounds and two bribes
MEETING = 3  # waits of five seconds among the people of a place that the journal names (see `_linger`)
SCENE_WAITS = 20  # of three seconds each, while the game itself holds the controls
LISTENS = 4  # times she hears someone out by herself, after which something else is going on
THERE = ("arrived", "at_door")
NOTICES = belongings.NOTICES
OK = ("ok", "continue", "done")
RESTS = ("Wait", "Rest", "Sleep")
BED = "like to rest"  # "How long would you like to rest?"
FREE_ROUND = "a free round:"  # of persuasion, which costs nothing
PAID, HELD = "a bribe:", "held back until she is liked better:"
MARKER = "make this my active quest"  # only moves the compass arrow, which she never follows (0 of 19 times)
EXITS = "exits"
TOWNS = {*(c.casefold() for c in free_gear.CITIES), "kvatch"}
KEPT = ("ref", "name", "cell", "type")  # what a destination is known by
PEOPLE = ("NPC_", "SPAWN")
PLACES = ("CELL", "PLACE")
AGAIN = 3.0  # hours of the game within which she decides whether to speak to the same person once more
MOVED = 100.0  # units from one floor to the next at the least
MARKER_NEAR = 5000.0  # units from its map marker she is at a place, and the marker is only a point beside it


def asked(session: Any, action: dict[str, Any], obs: dict[str, Any]) -> dict[str, Any]:
    """The model has decided. Keep where it wants to be. Returns what to do now."""
    session._onward, session._onward_told = None, {}
    to: dict[str, Any] = {}
    door, beyond, following, then, whom = None, False, "walk", None, None
    foot = {"on_foot": True} if action.get("on_foot") else {}
    if action["type"] in ("travel", "survey") and talk.not_given(session, action.get("query")):
        return {"type": "survey", "query": action["query"]}  # where it begins is hers to read first
    if action["type"] == "follow":
        session.__dict__.setdefault("_led_by", set()).add(action.get("ref"))
    if action["type"] == "travel" and "query" in action:
        to, beyond, following = {"query": action["query"]}, True, "look"
        action = {"type": "survey", "query": action["query"]}
    elif action["type"] == "survey":
        to, beyond, following = {"query": action["query"], "only_named": True}, True, "look"
    elif action["type"] == "fast_travel" and P.is_interior(obs) and (door := _way_out(session, obs)):
        to, beyond, following, then = _exit(door), True, "look", action
        action = {"type": "survey", "query": EXITS}
    elif action["type"] == "travel":
        hit = session.survey[action["option"]]
        to = {"query": session.survey_query, **{k: hit.get(k) for k in KEPT}}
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
    if door or to or action["type"] == "gather" or action["type"] == "go_to" and action.get("ref"):
        session._onward = {"to": to, "door": door, "beyond": beyond, "next": following, "then": then,
                           "asked": action, "floors": [], "foot": foot,
                           "whom": whom and whom["ref"], "ask": following == "ask",
                           "steps": 0, "cells": [obs.get("cell_id")], "quest": trip._quest(obs),
                           "hp": obs.get("hp") or 0.0}
    return action


def _door(session: Any, hit: dict[str, Any]) -> str | None:
    leg = hit.get("getting_there") or hit
    return leg["ref"] if leg.get("type") == "DOOR" and leg.get("ref") and skills.is_load_door(
        session, leg["ref"]) else None


def decide(session: Any, seen: dict[str, Any], note: str) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """The next step as a decision, or None when the model has to be asked. `seen` is what it would get."""
    # A person or a script takes every step alone.
    if (not ON or not getattr(session, "new_game", False) or session.driver.name not in MODEL_DRIVERS
            or not (out := step(session, seen))):
        return None
    goal = (getattr(session, "_goal_focus", None) or {}).get("id")
    return {**out, "note": note}, {"why": out["why"], "note": note, "source": "onward", "calls": [],
                                   **({"goal": goal} if goal else {})}


def step(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    if notice := _notice(seen):
        lacks = told.note(session, notice)  # a door that says what it wants
        session._onward_told.setdefault("just_read", []).append(f"{notice} {lacks}" if lacks else notice)
        if session._onward:
            session._onward["read"] = notice
        return {"action": {"type": "menu_select", "option": 0}, "why": f"A notice: {notice}"}
    if out := (_scene(session, seen) or _off_it(session, seen) or _arm(session, seen) or _rest(session, seen)
               or _level_up(session, seen) or _persuade(session, seen) or _hear_out(session, seen)
               or _only_answer(session, seen) or _win_over(seen) or _trusted(session, seen)
               or _goodbye(session, seen) or _take_along(seen) or sought.step(session, seen)
               or _wait(seen)):
        session._onward_told.setdefault("went_on", []).append(out["why"])
        return out
    plan = session._onward
    out = _goes_on(session, session.cur, plan, seen) if plan else None
    if out is None or plan["steps"] >= STEPS:
        session._onward = None
        return _locked(session, seen) or _linger(session, seen)
    plan["steps"] += 1
    session._onward_told.setdefault("went_on", []).append(out["why"])
    return out


def _scene(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The game takes the controls while a scene plays, for 23 seconds after the talk in Haskill's chair. Two
    models tried nine ways to get up there, and each cost a decision (AI-512)."""
    why = "a scene plays, and no key works until it is over"
    if seen.get("mode") != "game" or not (getattr(session, "cur", None) or {}).get("controls_off") or (
            session._onward_told.get("went_on", ()).count(why) >= SCENE_WAITS):
        return None
    return {"action": {"type": "wait", "ms": 3000}, "why": why}


def _off_it(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The walk is over, and she stands where the ground hurts. If this is where she wanted to be, she says
    what for."""
    ended = ((seen.get("last") or {}).get("result") or {}).get("outcome")
    if not getattr(session, "cur", None) or not (
            hurting.turn_back(session) or ended not in THERE and hurting.burning(session)):
        return None
    session._onward = None  # what she asked for lies beyond it
    return {"action": {"type": "rejoin_path"}, "why": hurting.WHY}


def _locked(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The controls are locked while a talk ends. She was asked, and told to wait half a second."""
    why = "the controls are still locked"
    if not seen.get("busy") or seen.get("stalled") or (
            session._onward_told.get("went_on", ()).count(why) >= LISTENS):
        return None
    session._onward_told.setdefault("went_on", []).append(why)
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
    done = session.__dict__.setdefault("_lingered", {})
    for title, text in quest_log.current(session).items():
        if not re.search(rf"\b{re.escape(name)}\b", text.casefold()):
            continue
        times = done.get(key := (title, text, name), 0)
        if (times < MEETING or waited) and curiosity.unasked(session, ()):
            done[key] = times + 1
            why = f"{title} names this place: somebody may come"
            session._onward_told.setdefault("went_on", []).append(why)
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
    if (not at_bed(menu) or not row or seen.get("stalled")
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
            session._onward_told.get("went_on", ()).count(why) >= LISTENS):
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
    if session._onward_told.get("went_on", ()).count(why) >= LISTENS:
        return None
    return {"action": {"type": "menu_select", "option": rows[0]["i"]}, "why": why}


def _trusted(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """What this person held back, once she is liked well enough for it."""
    menu = seen.get("menu") or {}
    if menu.get("kind") != "dialogue" or seen.get("stalled"):
        return None
    free = talk.opened(session, menu, getattr(talk._memory(session), "_speaker", None))
    row = next((r for r in menu.get("options") or () if str(r.get("label")).casefold() in free), None)
    why = row and f"liked well enough now to hear about {row['label']}"
    if not row or why in session._onward_told.get("went_on", ()):
        return None
    return {"action": {"type": "menu_select", "option": row["i"]}, "why": why}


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
    return [w for w in session._onward_told.get("went_on", ()) if w.startswith((FREE_ROUND, PAID, HELD))]


def _win_over(seen: dict[str, Any]) -> dict[str, Any] | None:
    """Someone who would tell more if they liked her better. She always tried to be, and needed three
    decisions for it: a Charm she does not have, the conversation once more, and "Persuasion" (AI-442)."""
    menu, held = seen.get("menu") or {}, ((seen.get("last") or {}).get("result") or {}).get("held_back")
    row = next((r for r in menu.get("options") or () if r.get("label") == "Persuasion"), None)
    if menu.get("kind") != "dialogue" or not held or not row or seen.get("stalled"):
        return None
    return {"action": {"type": "menu_select", "option": row["i"]},
            "why": f"{HELD} {held[0]['needs_disposition']} for {held[0]['topic']}"}


def _persuade(session: Any, seen: dict[str, Any]) -> dict[str, Any] | None:
    """The next click of a free round. shara_after_014 spent 20 decisions on two people. Every wedge she chose
    was the one the wheel's sizes had put first, and before paying she always tried what costs nothing."""
    menu, last = seen.get("menu") or {}, seen.get("last") or {}
    if menu.get("kind") != "persuasion" or len(session._onward_told.get("went_on", ())) >= CLICKS:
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
        heard = talk._heard(session, getattr(talk._memory(session), "_speaker", None))
        held = [t for t in out_of_reach if t["topic"].casefold() in heard]  # she asked for these
        to = next(iter(held or out_of_reach), None)
        helps = last.get("clicked_label") == "Persuasion" or (
            (result.get("persuasion_round") or {}).get("net") or 0) > 0
        if not to:
            return None
        if offer.get("free_round"):
            row, how = next((r for r in rows if helps and r.get("label") == "Start"), None), FREE_ROUND
        else:
            terms = offer.get("bribe") or {}
            due = held and dialogue_gates.bribes(terms, offer["disposition"], to["needs_disposition"])
            purse = (terms.get("gold_if_paid") or 0) + (terms.get("gold") or 0)
            cheap = due and due[1] <= dialogue_gates.SMALL_CHANGE * purse and (
                sum(w.startswith(PAID) for w in won) < dialogue_gates.MOST_BRIBES)
            row = next((r for r in rows if r.get("label") == "Bribe"), None) if cheap else None
            how = f"{PAID} {terms.get('gold')} gold,"
        why = f"{how} {offer['disposition']} now, {to['needs_disposition']} for {to['topic']}"
    return {"action": {"type": "menu_select", "option": row["i"]}, "why": why} if row else None


def _goes_on(session: Any, obs: dict[str, Any], plan: dict[str, Any],
             seen: dict[str, Any]) -> dict[str, Any] | None:
    held = obs.get("possessions") or {}
    hp, full = obs.get("hp") or 0.0, held.get("max_hp") or 0.0
    if (seen.get("mode") != "game" or seen.get("stalled") or seen.get("pursuit")
            or trip._quest(obs) != plan["quest"] or hp < WEAK * full or hp < plan["hp"] - HURT * full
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
    if plan["next"] == "walk" and last.get("outcome") == "arrived" and (whom := _to_ask(session, obs, plan)):
        plan.update(next="ask", whom=whom)
        return {"action": {"type": "ask", "ref": whom}, "why": f"asking {plan['to']['name']}"}
    if plan["next"] == "walk" and last.get("outcome") == "locked_door" and plan["to"]:
        ref = last.get("blocked_by")
        if ref == plan.get("tried") or not (key := skills.key_held(session, obs, ref)):
            if plan["to"].get("type") in PEOPLE and (day := vision.day_of(session, plan["to"]["name"])):
                seen["their_day"] = day
            return None
        plan.update(next="unlock", tried=ref)
        return {"action": {"type": "activate"}, "why": f"she has the key: {key}"}
    if plan["next"] == "walk" and last.get("outcome") == "wrong_floor" and not last.get("via_ref") and (
            plan["to"] and plan["door"] and plan["door"] not in plan["floors"]):
        plan["floors"].append(plan["door"])
        return _look(plan)  # a balcony door. The next look leads to another one of the same place
    if plan["next"] == "walk" and (via := last.get("via_ref")) and via not in plan["floors"]:
        plan["floors"].append(via)
        plan["next"] = "climb"
        return {"action": {"type": "go_to", "ref": via}, "why": "this door leads to its floor"}
    if plan["next"] == "climb":
        if last.get("outcome") not in THERE or not _free(session, obs, plan["floors"][-1]):
            return None
        plan.update(next="climbed", at=obs["pos"])
        return {"action": {"type": "activate"}, "why": "to the other floor"}
    if plan["next"] == "climbed":
        if cell == plan["cells"][-1] and math.dist(plan["at"], obs["pos"]) < MOVED:
            return None  # it did not open
        plan["next"] = "walk"
        return _look(plan) if plan["to"] else {"action": plan["asked"], "why": "on, from the other floor"}
    if plan["next"] == "walk":
        ref = plan["door"]
        if not ref or last.get("outcome") not in THERE or skills._target_ref(obs) != ref:
            return None
        if ref != plan.get("tried") and (key := skills.key_held(session, obs, ref)):
            plan.update(next="through", tried=ref)
            return {"action": {"type": "activate"}, "why": f"she has the key: {key}"}
        if not _free(session, obs, ref):
            return None
        plan["next"], kind = "through", P.FORM_TYPES.get((obs.get("target") or {}).get("form_type"))
        name = (seen.get("target") or {}).get("name") or "the door"
        if kind == "ACTI":
            return {"action": {"type": "activate"}, "why": f"using {name}"}
        if not skills.is_load_door(session, ref) and skills.gate_state(session, ref) != "shut":
            return None  # activating it would shut it
        return {"action": {"type": "activate"}, "why": f"through {name}"}
    if plan["next"] == "through":
        if cell in plan["cells"] or not plan["beyond"]:
            return None  # it did not open, the way leads in a ring, or this was all she asked for
        if plan["then"]:
            herbs = plan["then"]["type"] == "gather"  # the plants grow outside the town wall too
            door = _way_out(session, obs, land=herbs) if herbs or P.is_interior(obs) else None
            if not (door or P.is_interior(obs)):
                session._onward = None
                what = plan["then"].get("query") or ("the herbs" if herbs else "it")
                return {"action": plan["then"], "why": f"outside now, on to {what}"}
            if not door:
                return None
            plan["to"] = _exit(door)
        if plan["to"].get("type") == "CELL" and P.parse_hex_id(plan["to"]["cell"]) == P.parse_hex_id(cell):
            return None  # she asked for a place and is in it
        plan["cells"].append(cell)
        return _look(plan)
    i = _found(session.survey, plan["to"], cell, _is_in(session, plan["to"]["query"]))
    if i is None:
        return None
    hit = session.survey[i]
    if plan["to"].get("only_named") and (hit.get("failed_approaches") or hit.get("no_route") or not (
            _by_name(hit, plan["to"]["query"]))):
        return None  # she was looking round
    plan["to"] = {"query": plan["to"]["query"], **{k: hit.get(k) for k in KEPT}}
    if _leads_back(session, plan) or _door(session, hit) in plan["floors"]:
        return None  # from inside she asked for the street side of a door: she wanted to be outside
    plan.update(door=_door(session, hit), beyond=bool(hit.get("getting_there") or plan["then"]), next="walk")
    return {"action": {"type": "travel", "option": i, **plan["foot"]},
            "why": f"on to {hit.get('name') or 'it'}"}


def _free(session: Any, obs: dict[str, Any], ref: str) -> bool:
    """It is at the crosshair, neither a lock nor a law keeps her from it, and nobody would stay behind."""
    return skills._target_ref(obs) == ref and not (
        obs.get("crime_warning") or skills.locked_target(obs) == ref
        or ref in vision.access_warnings(session, obs)
        or skills.is_load_door(session, ref) and companions.fighting(session, obs))


def _by_name(hit: dict[str, Any], query: str) -> bool:
    want = query.casefold().strip()
    return want.startswith("path to ") or (
        hit.get("type") in PEOPLE + PLACES and str(hit.get("name")).casefold() == want)


def _to_ask(session: Any, obs: dict[str, Any], plan: dict[str, Any]) -> str | None:
    """The person she has come to, unless they lead her somewhere, sleep, or were asked a moment ago."""
    ref = skills._target_ref(obs)
    who = next((r for r in P.nearby_raw(obs) if r["ref"] == ref), None) if ref else None
    if plan.get("ask") and ref == plan["whom"]:
        return ref
    if who is None or plan["to"].get("type") not in PEOPLE or who.get("type") != "NPC_" or (
            session.name_of(ref, who.get("base")) != plan["to"]["name"]) or ref in getattr(
            session, "_led_by", ()) or P.rest_state(who).get("asleep"):
        return None
    asked = [at for (whom, _), at in session.__dict__.get("_asked_at", {}).items() if whom == ref]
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
    if ways := vision.ways_out(session, obs):
        return ways[0][1][0]["ref"]
    return world.way_out(obs["cell_id"], obs["pos"], vision.no_go(session, obs))


def _exit(door: str) -> dict[str, Any]:
    return {"query": EXITS, "ref": door, "name": None, "cell": None}


def _look(plan: dict[str, Any]) -> dict[str, Any]:
    plan["next"] = "look"
    query = plan["to"]["query"]
    return {"action": {"type": "survey", "query": query}, "why": f"looking for {query} from here"}


def _is_in(session: Any, name: str) -> bool:
    """Whether she is in the town of this name."""
    world, cell = getattr(session, "world", None), (session.cur or {}).get("cell_id")
    if not hasattr(world, "region") or not cell:
        return False
    return name.casefold().strip() in world.region(cell).casefold()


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
    else:
        want = to["query"].casefold().removeprefix("path to ").strip()
        # shara_after_006 stood at the gate of Cloud Ruler Temple, asked for it, and went down to its marker.
        fits = [i for i, hit in enumerate(hits)
                if want in f"{hit.get('name')} {hit.get('leads_to')}".casefold() and not (
                    hit.get("type") == "PLACE" and (hit.get("dist") or 0.0) <= MARKER_NEAR
                    and not hit.get("getting_there"))]
        # There are two houses called Weatherleah. No way leads to the one a quest will bring later.
        fits = [i for i in fits if not hits[i].get("no_route")] or fits
        # "Jauffre" is the person, not Jauffre's Chest.
        fits = [i for i in fits if not hits[i].get("signpost")]
        town = not there and want.split(",")[0] in TOWNS  # "Imperial City, Market District" is one too
        gates = [] if not town else [i for i in fits if hits[i].get("type") == "DOOR" and str(
            hits[i].get("name")).casefold().endswith(f" to {want}")][:1]
        fits = [i for i in fits if str(hits[i].get("name")).casefold() == want] or gates or fits or [
            i for i, hit in enumerate(hits) if _names_it(want, str(hit.get("name") or "").casefold())]
        for kinds in (PEOPLE, *((p,) for p in PLACES)):
            named = [i for i in fits if hits[i].get("type") in kinds
                     and str(hits[i].get("name")).casefold() == want]
            if named:
                fits = named
                break
        first = {(hits[i].get("getting_there") or hits[i]).get("ref") for i in fits}
        if len(first) == 1 and None not in first:
            fits = sorted(fits, key=lambda i: hits[i].get("type") == "DOOR")[:1]
        elif len(near := [i for i in fits if hits[i].get("ref") and not hits[i].get("cell")]) == 1 and (
                hits[near[0]].get("type") != "DOOR"):
            fits = near
    return fits[0] if len(fits) == 1 and hits[fits[0]].get("can_approach") else None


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
