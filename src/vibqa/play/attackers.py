"""AI-352: every actor that has tried to hit us, across cells, until it is seen dead.

The rule mirrors `tools/duel_audit.py` (`must_die`), so the live session and the audit agree. The goal
"Any enemy that attacks you must die" is checked before a goal's finishing activation: sig_p37 left
FF0020B2 attacking in the Blood Feast and walked on through door 0001D581 (the situation tracker
forgets a foe once its cell is left).
"""

from __future__ import annotations

import math
import os
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import reach

ACTOR_TYPES = (35, 36)  # NPC_, CREA
WATCH = 1200.0
HIT_REACH = 175.0  # the shim cannot name the source of damage: a hit taken with a foe this close


def bearing_deg(origin: list[float], yaw_deg: float, target: list[float]) -> float:
    want = math.degrees(math.atan2(target[0] - origin[0], target[1] - origin[1]))
    return (want - yaw_deg + 180.0) % 360.0 - 180.0


def evidence(actor: dict, prev: dict, pos: list, gap: float, hurt: bool) -> str | None:
    """A hostile flag alone need not mean the actor has tried to hit us."""
    act = actor.get("act")
    if actor.get("los") == 1 and gap <= 600 and act in (2, 3, 5):
        return "attack_in_sight"
    # Aiming and releasing count even when cover prevents a hit (c14, FF002056).
    yaw = actor.get("yaw")
    if isinstance(yaw, (int, float)) and abs(bearing_deg(actor["pos"], math.degrees(yaw), pos)) < 35:
        if prev.get("act") == 5 and act == 3:
            return "aimed_arrow"
        mp, old = actor.get("mp"), prev.get("mp")
        if (
            (act in (2, 3) or prev.get("act") == 2)
            and isinstance(mp, (int, float)) and isinstance(old, (int, float)) and old - mp > 3
        ):
            return "aimed_cast"
    if hurt and gap <= HIT_REACH:
        return "inferred_hit_in_reach"
    return None


def observe(session: Any, obs: dict | None) -> None:
    """Called on every game step."""
    if not isinstance(obs, dict):
        return  # an empty `nearby` is still a valid observation: it resets the HP and aim baselines
    state = session.__dict__
    ledger = state.setdefault("_attackers", {})
    previous = state.get("_attackers_prev") or {}
    hp, last_hp = obs.get("hp"), state.get("_attackers_hp")
    hurt = isinstance(hp, (int, float)) and isinstance(last_hp, (int, float)) and last_hp - hp > 0.5
    state["_attackers_hp"] = hp
    pos = obs.get("pos")
    seen: dict[str, dict] = {}
    for actor in obs.get("nearby") or []:
        if actor.get("ft") not in ACTOR_TYPES or actor.get("dead") not in (0, 1):
            continue
        ref = P.fmt_id(P.parse_hex_id(actor.get("ref")))
        if not ref or ref == "00000014":
            continue
        if actor["dead"]:
            if ref in ledger:
                ledger[ref].update(dead=True, death_cell=obs.get("cell_id"))
            continue
        if actor.get("hostile") == 1 and pos and actor.get("pos"):
            seen[ref] = actor
            gap = math.dist(pos[:3], actor["pos"][:3])
            if ref not in ledger and (why := evidence(actor, previous.get(ref, {}), pos, gap, hurt)):
                ledger[ref] = {"reason": why, "base": actor.get("base"), "first_cell": obs.get("cell_id")}
        if ref in ledger:
            entry = ledger[ref]
            entry["dead"] = False
            entry["let_go"] = actor.get("away") == reach.NO_WAY  # until it has a way to us again
            point = actor.get("pos")
            if point and len(point) >= 3 and obs.get("cell_id"):
                entry.update(cell=obs["cell_id"], pos=[round(v) for v in point[:3]],
                             hp=actor.get("hp"), world_frame=obs.get("world_frame"))
    state["_attackers_prev"] = seen


def outstanding(session: Any) -> dict[str, dict]:
    return {ref: e for ref, e in (session.__dict__.get("_attackers") or {}).items()
            if not e.get("dead") and not e.get("let_go")}


def objective_enabled(session: Any) -> bool:
    return (os.environ.get("VIBQA_DUEL_RETURN_ATTACKER") == "1"
            and getattr(getattr(session, "opt", None), "goal", None) == "kvatch_sigil")


def _last_seen(entry: dict, obs: dict) -> dict:
    """One physical sighting. Never mix a new position with an older health reading."""
    last = {"cell": P.fmt_id(P.parse_hex_id(entry.get("cell"))), "pos": entry.get("pos")}
    hp = entry.get("hp")
    if isinstance(hp, (int, float)) and math.isfinite(hp):
        last["hp"] = round(hp, 1)
    seen, now = entry.get("world_frame"), obs.get("world_frame")
    if isinstance(seen, int) and isinstance(now, int) and now >= seen:
        last["seconds_ago"] = round((now - seen) / P.SHIM_FPS, 1)
    return last


def preferred_refs(session: Any, obs: dict) -> set[str] | None:
    """Keep active threats selectable when other floors fill the twelve nearby slots."""
    if not (getattr(session, "goal", None) or {}).get("finish_targets"):
        return None
    pending = outstanding(session)
    return {
        ref for a in obs.get("nearby") or ()
        if a.get("ft") in ACTOR_TYPES and a.get("dead") == 0
        and (ref := P.fmt_id(P.parse_hex_id(a.get("ref"))))
        and (a.get("hostile") == 1 or ref in pending)
    }


def reminder(session: Any, obs: dict) -> dict | None:
    """Keep confirmed attackers in the decision context after they leave the local tracker."""
    if not (getattr(session, "goal", None) or {}).get("finish_targets") or not (left := outstanding(session)):
        return None
    world = getattr(session, "world", None)
    here = P.fmt_id(P.parse_hex_id(obs.get("cell_id")))
    at, yaw = obs.get("pos"), P.yaw_deg_of(obs)
    nearby = {P.fmt_id(P.parse_hex_id(a.get("ref"))): a for a in obs.get("nearby") or []}
    rows = []
    objective = None
    if objective_enabled(session):
        # Keep the same target across cells and local threats. Match AI-362's return route.
        search = getattr(session, "_attacker_search", None)
        objective = search.ref if search and search.ref in left else next(iter(left))
    order = sorted(left, key=lambda ref: (ref != objective, ref not in nearby))
    for ref in order[:6]:
        entry = left[ref]
        cell = P.fmt_id(P.parse_hex_id(entry.get("cell")))
        row: dict[str, Any] = {"ref": ref, "nearby": ref in nearby}
        if objective:
            row["last_seen"] = _last_seen(entry, obs)
        if hasattr(session, "name_of"):
            row["name"] = session.name_of(ref, P.fmt_id(P.parse_hex_id(entry.get("base")))) or ref
        if cell and hasattr(world, "place") and (place := world.place(cell)):
            row["last_area"] = place
        # In c18 the Scamp and its summoner disappeared 72 and 60 units
        # from the same load door. This is a search lead, never a death.
        if (not row["nearby"] and cell and cell == here and entry.get("pos")
                and hasattr(world, "exits")):
            for door in world.exits(cell, entry["pos"], None, 64):
                front = door.get("approach")
                if (front and door.get("destination") and door["destination"] != cell
                        and door["ref"] in nearby and math.dist(front[:3], entry["pos"]) <= 120):
                    row["check_exit"] = {"ref": door["ref"], "to": door.get("destination_name")}
                    break
        # Exterior cells share coordinates. Never point across a loading door.
        if here and cell and at and (pos := entry.get("pos")) and (
            here == cell or (hasattr(world, "same_space") and world.same_space(here, cell))
        ):
            row["last_distance"] = round(math.dist(at[:3], pos))
            row["last_dz"] = round(pos[2] - at[2])
            if yaw is not None:
                row["last_bearing_deg"] = round(P.bearing_deg(at, yaw, pos))
        # c25: the lower Scamp fired up the shaft. The door back to its
        # floor and the door to the upper floor share the same room name.
        # Guide the next step from the observed location, never aim through
        # a floor or infer a kill from a disappeared actor.
        if (here and cell and at and entry.get("pos") and P.is_interior(obs)
                and "check_exit" not in row and hasattr(world, "_by_ref")
                and (here != cell or abs(entry["pos"][2] - at[2]) > 150)):
            from vibqa.play import floorroute

            steps = floorroute.chain(
                getattr(session, "nav", None), world, P.parse_hex_id(here), at,
                P.parse_hex_id(cell), entry["pos"],
            )
            if steps and steps[0]["ref"] in nearby:
                row["return_door"] = steps[0]
                # c35/c36: the Caitiff still occupied a nearby slot 919 above
                # the player. The path to its floor went through Rending Halls.
                if (here == cell and ref in nearby and nearby[ref].get("los") == 0
                        and abs(row.get("last_dz", 0)) > 150):
                    row["separate_floor"] = True
        rows.append(row)
    hint = "These attackers have no confirmed death. Finish reachable threats first. "
    if any(r.get("separate_floor") for r in rows):
        hint += ("A separate_floor attacker is out of sight on another floor. Take the mapped route "
                 "through its return_door when safe. Engage once it can reach you. ")
    if any("check_exit" in r for r in rows):
        hint += ("A missing attacker vanished at a door. When safe, use go_to on check_exit.ref "
                 "and activate it to search the other side before ascending.")
    elif any("return_door" in r for r in rows):
        hint += ("When safe, go_to return_door.ref and activate it to reach the attacker's last "
                 "known floor. Draw it back onto cleared ground before advancing.")
    else:
        hint += "Revisit missing foes at their last known location when safe."
    reminder = {"count": len(left), "foes": rows, "hint": hint}
    if objective:
        reminder["objective"] = objective
        if not rows[0]["nearby"]:
            reminder["hint"] += (f" Once safe, return to {objective}'s last_seen location before advancing. "
                                 "It may have moved. Confirm its death.")
    return reminder


def finish_refusal(session: Any, action: dict, before: dict | None) -> dict | None:
    """Refuse a goal's finishing activation while an attacker is still alive somewhere."""
    names = [str(n).casefold() for n in ((getattr(session, "goal", None) or {}).get("finish_targets") or [])]
    if not names or action.get("type") != "activate" or not isinstance(before, dict):
        return None
    target = before.get("target") or {}
    ref = P.fmt_id(P.parse_hex_id(target.get("ref")))
    base = P.fmt_id(P.parse_hex_id(target.get("base")))
    name = session.name_of(ref, base) if hasattr(session, "name_of") else None
    if not name or name.casefold() not in names or not (left := outstanding(session)):
        return None
    world = session.__dict__.get("world")
    rows = []
    for foe_ref, entry in list(left.items())[:6]:
        foe = session.name_of(foe_ref, P.fmt_id(P.parse_hex_id(entry.get("base")))) or foe_ref
        cell = P.fmt_id(P.parse_hex_id(entry.get("cell")))
        place = (world.place(cell) if world is not None and hasattr(world, "place") else None) or cell
        rows.append(f"{foe} ({foe_ref}) last seen in {place}")
    return {
        "outcome": "refused", "steps": 0, "frames": 0, "attackers_alive": sorted(left),
        "hint": f"Not yet: {len(left)} enem{'y' if len(left) == 1 else 'ies'} that attacked you "
                f"{'is' if len(left) == 1 else 'are'} still alive: " + "; ".join(rows)
                + ". Every enemy that attacks you must die before you take this. Go back and kill "
                  "them, then return here.",
    }
