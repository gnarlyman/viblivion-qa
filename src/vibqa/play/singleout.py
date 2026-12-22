"""AI-360. Read-only separation advice from current senses and completed steps.

A PULL names a place to aim for. Neither it nor CROSS authorizes movement,
activation or an attack. The executor must recheck hazards, locks and followers.
"""

from __future__ import annotations

import math
from itertools import combinations
from typing import Any

from vibqa.play import engagement, floorroute, navguide, skills
from vibqa.play import protocol as P

GROUP_R = 1200
SEP_R = 1500
CROSS_D = 500
FIGHT_R = 300
WALK_LIMIT = 5000
HISTORY = 4
PURSUIT_R = 2500  # same observation radius as KITE


def _actors(obs: dict) -> dict[str, dict]:
    return {
        ref: a for a in obs.get("nearby") or ()
        if a.get("ft") in (35, 36) and a.get("pos")
        and (ref := engagement._id(a.get("ref"))) and ref != "00000014"
    }


def roster(session: Any, obs: dict, reaches: dict[str, float] | None = None) -> dict[str, dict]:
    """Classify current actors. Retain briefly omitted foes as uncertain, never as new pursuers."""
    pos = obs["pos"]
    current = _actors(obs)
    past = []
    for step in reversed(getattr(session, "turns", ())[-2 * HISTORY:]):
        if (step.get("result") or {}).get("skill_turns"):
            continue
        prev = step.get("before") or {}
        if (step.get("attempt", 0) != getattr(session, "attempt", 0)
                or prev.get("cell_id") != obs.get("cell_id") or not prev.get("pos")
                or math.dist(prev["pos"], pos) > navguide.DOOR_HOP_JUMP):
            break
        past.append((prev, _actors(prev)))
        if len(past) == HISTORY:
            break
    actors = current.copy()
    for _, snapshot in past:
        for ref, a in snapshot.items():
            actors.setdefault(ref, a)
    foes = {}
    for ref, a in actors.items():
        if a.get("dead") != 0:
            continue
        alert = a.get("hostile") == 1
        if not alert:
            name_of = getattr(session, "name_of", None)
            if not name_of or not engagement._daedra(name_of(ref, engagement._id(a.get("base"))) or ""):
                continue
        p, act = a["pos"], a.get("act")
        gap = math.dist(p, pos)
        seen = ref in current
        # Keep the player's position fixed for each comparison. Walking into a
        # stationary guard's range should stop a probe but is not pursuit.
        gain = 0.0
        if alert and seen:
            for prev, snapshot in past:
                old = snapshot.get(ref)
                if not old or old.get("dead") != 0 or old.get("hostile") != 1:
                    break
                if prev.get("world_frame") is not None and prev["world_frame"] == obs.get("world_frame"):
                    continue
                gain = math.dist(old["pos"], prev["pos"]) - math.dist(p, prev["pos"])
        closing = gain >= 12
        state = "idle"
        if alert:
            state = "noticed"
            if seen and (closing or act in (2, 3)):
                state = "pursuing"
            if seen and gap <= (reaches or {}).get(ref, 175):
                state = "engaged"
        foes[ref] = {
            "pos": p, "gap": gap, "hp": a.get("hp"), "act": act, "los": a.get("los"),
            "alert": alert, "seen": seen, "closing": closing, "state": state,
            "ranged": alert and a.get("los") == 1 and (a.get("strat") in (2, 4) or act in (4, 5)),
        }
    return foes


def _group(grid: Any, pos: list, foes: dict[str, dict], interior: bool) -> None:
    """Direct neighbours only. A long spiral can share a component but not be a short walk."""
    # An exterior grid covers the whole worldspace. Use a local walk there,
    # not a scan of every node for a floor label.
    here = floorroute.part_at(grid, pos) if interior else None
    for a in foes.values():
        part = floorroute.part_at(grid, a["pos"]) if interior else None
        a["floor"] = part
        a["connected"] = (part == here if part is not None and here is not None
                          else abs(a["pos"][2] - pos[2]) < engagement.LEVEL)
        if not interior and not a["connected"] and a["gap"] <= SEP_R:
            path = engagement._path(grid, pos, a["pos"])
            a["connected"] = path is not None and path <= SEP_R
        a["mates"] = []
    for (ra, a), (rb, b) in combinations(foes.items(), 2):
        p, q = a["pos"], b["pos"]
        if math.dist(p, q) > GROUP_R:
            continue
        if a["floor"] is not None and b["floor"] is not None and a["floor"] != b["floor"]:
            continue
        if abs(p[2] - q[2]) >= engagement.LEVEL:
            path = engagement._path(grid, p, q)
            if path is None or path > GROUP_R:
                continue
        a["mates"].append(rb)
        b["mates"].append(ra)


def _door(session: Any, index: int, obs: dict) -> dict | None:
    """Only the activation ending the actual walk. Never reuse a door from an older visit."""
    step = session.turns[index]
    before, after = step["before"], step["after"]
    if (step.get("action") or {}).get("type") != "activate":
        before = engagement._delayed_activation(session, index, step)
    world = getattr(session, "world", None)
    if not before or not world or not P.is_interior(obs):
        return None
    target = before.get("target") or {}
    used = engagement._id(target.get("ref"))
    if target.get("form_type") != 24 or not used:
        return None
    cell = engagement._id(obs["cell_id"])
    landing = after["pos"]
    same = before["cell_id"] == after["cell_id"]
    if same:
        link = world.interior_link(cell, used)
        if not link or math.dist(landing, link[2]) > 200 or math.dist(before["pos"], link[1]) > 300:
            return None
        door = world.door_link(used)
    else:
        door = next((d["ref"] for d in world.exits(cell, landing, None, 64)
                     if d.get("destination_ref") == used and d.get("approach")
                     and math.dist(d["approach"][:3], landing) <= 300), None)
    if not door:
        return None
    key = skills.lock_key(session, obs, door)
    return {"kind": "portal" if same else "door", "door": door, "used": used, "pos": landing,
            "locked": skills.locked_target(obs) == door or bool(key and not key["carried"]),
            "from": before["pos"], "from_cell": before["cell_id"]}


def _narrow(grid: Any, p: list) -> bool:
    """Grid hint only. Two opposing exits and no nearby branch do not prove wall width."""
    if not hasattr(grid, "near"):
        return False
    lane = False
    for _, i in grid.near(p[0], p[1], 140):
        q = grid.pts[i]
        if abs(q[2] - p[2]) > 85:
            continue
        if len(grid.adj[i]) > 2:
            return False
        if len(grid.adj[i]) == 2:
            a, b = (grid.pts[j] for j in grid.adj[i])
            lane |= (a[0] - q[0]) * (b[0] - q[0]) + (a[1] - q[1]) * (b[1] - q[1]) < 0
    return lane


def _arrival(session: Any, obs: dict) -> dict | None:
    """Find the current visit's entry, including a landing revisited after a previous fight."""
    turns = getattr(session, "turns", ())
    for i in reversed(range(len(turns))):
        step = turns[i]
        if step.get("attempt", 0) != getattr(session, "attempt", 0):
            break
        if (step.get("result") or {}).get("skill_turns"):
            continue
        b, a = step.get("before") or {}, step.get("after") or {}
        if a.get("cell_id") != obs["cell_id"] or not b.get("pos") or not a.get("pos"):
            break
        if b.get("cell_id") != a.get("cell_id") or math.dist(b["pos"], a["pos"]) > navguide.DOOR_HOP_JUMP:
            return _door(session, i, obs)
    return None


def anchors(session: Any, obs: dict, grid: Any, others: list[dict]) -> list[dict]:
    """Nearest first, along the unbroken recorded walk. Never charge teleport distance.

    Keep a blocked door as evidence, not a fallback. Nothing beyond a door
    is a current movement target. Reassess the far side after crossing.
    """
    turns = getattr(session, "turns", ())
    prev = obs["pos"]
    out = []
    walked = sampled = 0.0
    blocked = None
    found = set()
    interior = P.is_interior(obs)
    door = _arrival(session, obs) if interior else None
    # c51 approached a Scamp with a Clannfear coming up the trail behind us.
    # Ground can still be 1500 clear while the proposed retreat closes that gap.
    behind = [o for o in others if not interior and o["state"] == "pursuing"
              and o["los"] == 1 and o["gap"] <= PURSUIT_R]
    for i in reversed(range(len(turns))):
        if door and math.dist(prev, door["pos"]) <= 100:
            out.append({**door, "walk": round(walked), "past_door": False,
                        "blocked": blocked or ("locked" if door["locked"] else None)})
            out.append({"kind": "landing", "pos": door["from"], "cell": door["from_cell"],
                        "walk": round(walked), "past_door": True, "blocked": "recheck_after_cross"})
            break
        step = turns[i]
        if step.get("attempt", 0) != getattr(session, "attempt", 0):
            break
        if (step.get("result") or {}).get("skill_turns"):
            continue
        b, a = step.get("before") or {}, step.get("after") or {}
        if (a.get("cell_id") != obs["cell_id"] or not b.get("pos") or not a.get("pos")
                or math.dist(prev, a["pos"]) > 5):
            break
        p = b["pos"]
        length = math.dist(p, prev)
        if b.get("cell_id") != a["cell_id"]:
            break
        walked += length
        if walked > WALK_LIMIT or length > 250 or abs(p[2] - prev[2]) >= engagement.LEVEL:
            break
        if navguide.crosses_shaft(obs, prev, p):
            blocked = blocked or "shaft"
        if any(engagement._segment_distance(o["pos"], prev, p) < o["gap"] - 50 for o in behind):
            break
        if any(engagement._segment_distance(o["pos"], prev, p) < min(o["gap"] - 50, FIGHT_R)
               for o in others):
            blocked = blocked or "cut_off"
        prev = p
        if blocked or walked - sampled < 100 or math.dist(p, obs["pos"]) < 100:
            continue
        sampled = walked
        if not navguide._on_grid_near(grid, p):
            continue
        clear = bool(others) and all(math.dist(p, o["pos"]) >= SEP_R for o in others)
        for kind, ok in (("narrow", _narrow(grid, p)), ("clear", clear)):
            if ok and kind not in found:
                out.append({"kind": kind, "pos": p, "walk": round(walked),
                            "blocked": None, "past_door": False})
                found.add(kind)
    return out


def assess(session: Any, obs: dict, lead: str, foes: dict[str, dict] | None = None) -> dict:
    """Snapshot recommendation, with no persistent controller state or live side effects."""
    lead = engagement._id(lead)
    grid = skills.nav_for(session, obs)
    foes = roster(session, obs) if foes is None else {r: dict(a) for r, a in foes.items()}
    _group(grid, obs["pos"], foes, bool(P.is_interior(obs)))
    target = foes.get(lead)
    others = [a for ref, a in foes.items() if ref != lead]
    options = anchors(session, obs, grid, others)
    usable = [p for p in options if not p["blocked"]]
    anchor = next((p for p in usable if p.get("door")), usable[0] if usable else None)
    risk = [r for r, a in foes.items() if r != lead and (
        a["ranged"] or (a["connected"] and (a["gap"] < SEP_R or a["state"] == "pursuing"))
        or (a["alert"] and a["gap"] <= FIGHT_R)
    )]
    if not target or not target["seen"]:
        state = "UNKNOWN"
    elif not target["alert"] and not any(foes[r]["alert"] for r in risk):
        state = "PROBE" if target["mates"] or risk else "SOLO"
    elif not risk and (not target["mates"] or target["gap"] <= FIGHT_R):
        state = "FIGHT" if target["gap"] <= FIGHT_R else "SOLO"
    elif not anchor:
        state = "HOLD"
    elif (anchor.get("door") and math.dist(obs["pos"], anchor["pos"]) <= 100
          and target["alert"] and target["gap"] <= CROSS_D):
        state = "CROSS"
    else:
        state = "PULL"
    return {"state": state, "lead": lead, "risk": risk, "foes": foes, "anchor": anchor, "anchors": options}
