"""Next steps that need no thought (AI-380).

`nat_01` spent 41 percent of its 4,904 decisions on getting somewhere: look it up, walk, open the door, look
it up again. In 774 of 821 arrivals at a door the next decision was to go through it. The rest were locked
doors, doors that stood open, and enemies.

So one request now goes the whole way: through the doors, and on to what she asked for. A notice with nothing
to choose is acknowledged, and she is given its text. Each step is an ordinary turn, with every check and save
that goes with it. Only the question to the model is left out. It is asked as soon as anything is not as
expected.
"""

from __future__ import annotations

import os
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import skills, trip, vision
from vibqa.play.drivers import MODEL_DRIVERS

ON = os.environ.get("VIBQA_ONWARD", "1") == "1"
STEPS = 24  # steps for one request
HURT = 0.1  # share of full health lost since she asked, after which she decides anew
WEAK = 0.5  # of her health or magicka: resting first is her choice
THERE = ("arrived", "at_door")
NOTICES = ("message", "generic")
OK = ("ok", "continue", "done")


def asked(session: Any, action: dict[str, Any], obs: dict[str, Any]) -> None:
    """The model has decided. Keep what it asked for, if doors may lie on the way."""
    session._onward, session._onward_told = None, {}
    hit, door = {}, None
    if action["type"] == "travel" and action.get("option") is not None:
        hit = session.survey[action["option"]]
        door = _door(session, hit)
    elif action["type"] == "go_to" and action.get("ref"):
        door = next((r["ref"] for r in P.nearby_raw(obs) if r["ref"] == action["ref"]
                     and r.get("type") == "DOOR" and skills.is_load_door(session, r["ref"])), None)
    if door:
        beyond = {"query": session.survey_query, **{k: hit.get(k) for k in ("ref", "name", "cell")}}
        session._onward = {"door": door, "to": beyond if hit.get("getting_there") else None, "next": "door",
                           "cells": [obs.get("cell_id")], "steps": 0, "quest": trip._quest(obs),
                           "hp": obs.get("hp") or 0.0}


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
        session._onward_told.setdefault("just_read", []).append(notice)
        return {"action": {"type": "menu_select", "option": 0}, "why": f"A notice: {notice}"}
    plan = session._onward
    if not plan:
        return None
    out = _goes_on(session, session.cur, plan, seen)
    if out is None or plan["steps"] >= STEPS:
        session._onward = None
        return None
    plan["steps"] += 1
    session._onward_told.setdefault("went_on", []).append(out["why"])
    return out


def _notice(seen: dict[str, Any]) -> str | None:
    menu = seen.get("menu") or {}
    rows = menu.get("options") or ()
    if menu.get("kind") not in NOTICES or len(rows) != 1 or not menu.get("text"):
        return None
    text = menu["text"] if isinstance(menu["text"], str) else menu["text"][0]
    return text if str(rows[0].get("label")).strip().casefold() in OK else None


def _goes_on(session: Any, obs: dict[str, Any], plan: dict[str, Any],
             seen: dict[str, Any]) -> dict[str, Any] | None:
    held = obs.get("possessions") or {}
    hp, full = obs.get("hp") or 0.0, held.get("max_hp") or 0.0
    if (seen.get("mode") != "game" or seen.get("stalled") or seen.get("pursuit")
            or trip._quest(obs) != plan["quest"] or hp < WEAK * full or hp < plan["hp"] - HURT * full
            or (obs.get("mp") or 0.0) < WEAK * (held.get("max_mp") or 0.0) or trip.coming(session, obs)):
        return None
    cell, last = obs.get("cell_id"), (seen.get("last") or {}).get("result") or {}
    if plan["next"] == "door":
        ref = plan["door"]
        if (last.get("outcome") not in THERE or skills._target_ref(obs) != ref or obs.get("crime_warning")
                or skills.locked_target(obs) == ref or ref in vision.access_warnings(session, obs)):
            return None
        plan["next"] = "through"
        name = (seen.get("target") or {}).get("name") or "the door"
        return {"action": {"type": "activate"}, "why": f"through {name}"}
    if plan["next"] == "through":
        if cell in plan["cells"] or not plan["to"]:
            return None  # it did not open, the way leads in a ring, or this was all she asked for
        plan["cells"].append(cell)
        plan["next"] = "look"
        return {"action": {"type": "survey", "query": plan["to"]["query"]},
                "why": f"looking for {plan['to']['name']} from here"}
    if plan["next"] == "look":
        i = next((i for i, hit in enumerate(session.survey) if _same(hit, plan["to"])), None)
        if i is None or not session.survey[i].get("can_approach"):
            return None
        hit = session.survey[i]
        door = _door(session, hit)
        if not hit.get("getting_there"):
            plan["to"] = None
        plan.update(door=door, next="door" if door else "end")
        return {"action": {"type": "travel", "option": i}, "why": f"on to {hit.get('name') or 'it'}"}
    return None


def _same(hit: dict[str, Any], to: dict[str, Any]) -> bool:
    if to["ref"] and hit.get("ref"):
        return hit["ref"] == to["ref"]
    return (hit.get("name"), hit.get("cell")) == (to["name"], to["cell"])
