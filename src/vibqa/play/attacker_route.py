"""AI-362. After a refused Sigil Stone, route to one unconfirmed attacker at a time."""

from __future__ import annotations

import math
from dataclasses import dataclass
from itertools import pairwise
from typing import Any

from vibqa.play import attackers, floorroute, vision
from vibqa.play import protocol as P

# A seven-door descent plus the exterior walk, bounded even if the player keeps consulting the guide.
SEARCH_TURNS = 64


@dataclass
class Search:
    ref: str
    attempt: int
    deadline: int
    exits: dict[int, int]  # interior door -> exterior door, observed in either direction
    instruction: str = ""


def _crossings(session: Any) -> dict[int, int]:
    """Only reciprocal pairs actually crossed this attempt. Never infer a door from room names."""
    world = session.world
    exits = {}
    for turn in session.turns:
        if turn.get("attempt", 0) != session.attempt or turn.get("seq") is None:
            continue
        before, after = turn.get("before") or {}, turn.get("after") or {}
        a, b = before.get("cell_id"), after.get("cell_id")
        if not a or not b or a == b or not after.get("pos"):
            continue
        used = P.parse_hex_id((before.get("target") or {}).get("ref"))
        door = world._by_ref.get(used)
        if not door or door.kind != "DOOR" or not door.link or door.cell != P.parse_hex_id(a):
            continue
        back = world._by_ref.get(door.link)
        if (not back or back.link != used or back.kind != "DOOR" or back.cell != P.parse_hex_id(b)
                or not door.approach or not back.approach
                or math.dist(back.approach[:3], after["pos"][:3]) > 250):
            continue
        if bool(world.worldspace(a)) != bool(world.worldspace(b)):
            inside, outside = (back, door) if world.worldspace(a) else (door, back)
            exits[inside.ref] = outside.ref
    return exits


def begin(session: Any, turn: int) -> None:
    """Called only for a refused finish. Repeated attempts cannot reset the deadline."""
    if not attackers.objective_enabled(session):
        return
    old = getattr(session, "_attacker_search", None)
    pending = attackers.outstanding(session)
    if not pending or (old and old.attempt == session.attempt and old.ref in pending):
        return
    if not session.nav or not hasattr(session.world, "_by_ref"):
        return
    session._attacker_search = Search(next(iter(pending)), session.attempt, turn + 1 + SEARCH_TURNS,
                                      _crossings(session))
    session.survey_query = session.survey_cell = session.crossing = session.paused_route = None
    session.survey = []
    session._floor_route = None


def _floors(session: Any, cell: int, pos: list, target: int, goal: list) -> list[str] | None:
    part = floorroute.part_at(session.nav.for_cell(cell), pos)
    if part is None:
        return None
    if cell == target and part == floorroute.part_at(session.nav.for_cell(cell), goal):
        return []
    steps = floorroute.chain(session.nav, session.world, cell, pos, target, goal)
    return [s["ref"] for s in steps] if steps else None


def _route(session: Any, search: Search, obs: dict, entry: dict) -> list[str] | None:
    """Return the remaining doors. [] means a local walk. None means no verified route."""
    w = session.world
    here, there = obs.get("cell_id"), entry.get("cell")
    pos, goal = obs.get("pos"), entry.get("pos")
    cell, target = P.parse_hex_id(here), P.parse_hex_id(there)
    if cell is None or target is None or not pos or not goal:
        return None
    source, dest = w.worldspace(here), w.worldspace(there)
    if not source and not dest:
        return _floors(session, cell, pos, target, goal)
    grid = session.nav.for_world(P.parse_hex_id(source or dest))
    if not grid:
        return None
    if source and dest:
        if source == dest and (math.dist(pos, goal) <= 120 or grid.anchored_route(pos, goal)):
            return []
        return None
    # c50: both exits say Plane of Oblivion. The high bridge has no path to the Scamp.
    candidates = []
    for inner, outer in search.exits.items():
        inside, outside = w._by_ref[inner], w._by_ref[outer]
        if w.worldspace(P.fmt_id(outside.cell)) != (source or dest):
            continue
        landing = outside.approach[:3]
        start, end = (pos, landing) if source else (landing, goal)
        path = grid.anchored_route(start, end)
        if not path and math.dist(start, end) > 120:
            continue
        if source:
            steps = _floors(session, inside.cell, inside.approach[:3], target, goal)
            if steps is not None:
                steps.insert(0, P.fmt_id(outer))
        else:
            steps = _floors(session, cell, pos, inside.cell, inside.approach[:3])
            if steps is not None:
                steps.append(P.fmt_id(inner))
        if steps:
            walk = sum(math.dist(a, b) for a, b in pairwise([start, *path]))
            candidates.append((walk + floorroute.DOOR_COST * len(steps), steps))
    return min(candidates)[1] if candidates else None


def _travel(session: Any, obs: dict, visible: dict, entry: dict, steps: list[str], label: str) -> str:
    """Publish the exact option that travel will execute. Activating a door is always separate."""
    ref = steps[0] if steps else None
    pos = obs["pos"]
    hit = dict(i=0, name=label, type="location", static=True, can_approach=True, _attacker=True)
    if ref:
        door = session.world._by_ref[P.parse_hex_id(ref)]
        point = (door.approach or door.pos)[:3]
        hit["getting_there"] = dict(ref=ref, type="DOOR", name=f"Door {ref}", approach=point)
        visible["floor_route"] = {"doors": [{"ref": r} for r in steps], "note": "Return to the attacker."}
        if P.fmt_id(P.parse_hex_id((obs.get("target") or {}).get("ref"))) == ref:
            return f"Activate the targeted return door {ref} when safe."
    else:
        point = entry["pos"]
        if math.dist(pos, point) <= 120:
            return "Search nearby. Engage when safe. Reaching the spot does not confirm a kill."
        hit["pos"] = point
    yaw = P.yaw_deg_of(obs)
    hit.update(leg_dist=round(math.dist(pos, point)),
               leg_bearing=round(P.bearing_deg(pos, yaw, point)) if yaw is not None else None)
    session.survey = [hit]
    visible["survey"] = vision.compact(session.survey)
    visible["route_step"] = {"toward": label, "approach": {"type": "travel", "option": 0}}
    if ref:
        visible["route_step"]["via_ref"] = ref
        return f"Use travel option 0 to reach door {ref}, then activate it when targeted."
    return "Use travel option 0 to search the last known position. Engage when safe."


def annotate(session: Any, obs: dict, visible: dict, turn: int) -> None:
    search = getattr(session, "_attacker_search", None)
    if not search:
        return
    if session.survey and session.survey[0].get("_attacker"):
        session.survey = []
    pending = attackers.outstanding(session)
    if search.attempt != session.attempt or not pending:
        session._attacker_search = None
        return
    if search.ref not in pending:
        search.ref = next(iter(pending))
    if turn >= search.deadline:
        search.instruction = ""
        visible["search_expired"] = {"ref": search.ref, "hint": "Search ended. Kill still required."}
        return
    if visible.get("mode") != "game":
        return
    entry = pending[search.ref]
    name = session.name_of(search.ref, P.fmt_id(P.parse_hex_id(entry.get("base")))) or "Attacker"
    label = f"{name} ({search.ref})"
    for key in ("floor_route", "route_step", "guide_check", "next_milestone"):
        visible.pop(key, None)
    steps = _route(session, search, obs, entry)
    if steps is None:
        direction = "No connected route here. Retrace the last safe passage or survey another approach."
    else:
        session.survey_query = session.survey_cell = None
        session.survey = []
        visible.pop("survey_query", None)
        visible.pop("survey", None)
        direction = _travel(session, obs, visible, entry, steps, label)
    search.instruction = f"Find and kill {label} before returning to the Sigil Stone. {direction}"
    visible["attacker_search"] = {"ref": search.ref, "turns_left": search.deadline - turn}
    visible["walkthrough"] = {"instruction": search.instruction}
