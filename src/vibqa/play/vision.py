"""Developer map queries. Only live references qualify for interaction, never map guesses."""

from __future__ import annotations

import itertools
import math
import re
from collections.abc import Callable, Container, Iterable
from typing import Any

from vibqa.play import (
    floorroute,
    hazards,
    hearsay,
    lava,
    levers,
    quest_log,
    quest_spots,
    quest_things,
    quest_uses,
    shelves,
    skills,
    told,
    whereabouts,
)
from vibqa.play import protocol as P
from vibqa.play.world import is_road_sign, service_info

_LIMIT = 8
SAME_FRAME = 60.0  # units between two doors that hang in one place, only one of them at a time
NO_WAY = "it is on another level, and no way there is known"
NO_WAY_BACK = ("no way back to the gate is known from here. Take the Sigil Stone of this place: that closes "
               "the gate and brings you out")
_BED_NAME = re.compile(r"\b(?:beds?|bedrolls?)\b", re.IGNORECASE)
_GROUPS = {
    "door": {"DOOR"},
    "person": {"NPC_"},
    "npc": {"NPC_"},
    "actor": {"NPC_", "CREA"},
    "creature": {"CREA"},
    "container": {"CONT"},
    "item": set(P.NEARBY_OTHER) - {"CONT", "FLOR", "ACTI"},
    "loot": {"CONT", "NPC_", "CREA"},
    "enemy": {"NPC_", "CREA"},
    "corpse": {"NPC_", "CREA"},
}


def _mark_sign(hit: dict[str, Any]) -> dict[str, Any]:
    """A road sign's activator is named after the town it points to. Haiku v17ak (`20261218_202744_4ef3`
    t46-t52) travelled to the "Chorrol" sign outside the town again and again and arrived with nothing to do.
    onward_try_016 walked to the first "Cheydinhal" of eight, a sign from the master files."""
    name = hit["name"]
    if hit["type"] == "ACTI" and is_road_sign(name):
        hit.update(name=f"Road sign: {name}", signpost=True,
                   note=f"A road sign pointing toward {name}, not {name} itself. Nothing to do here.")
    return hit


SLEEP_QUERIES = frozenset({"sleeping", "asleep", "sleeper", "sleepers"})


def _live(session: Any, query: str) -> list[dict[str, Any]]:
    matches = []
    group = _GROUPS.get(query)
    for obj in P.nearby_raw(session.cur):
        kind = obj["type"]
        if not kind:
            continue
        actor = kind in ("NPC_", "CREA")
        if actor and obj["dead"] not in (0, 1):
            continue
        name = session.name_of(obj["ref"], obj["base"]) or kind
        if kind == "DOOR" and not group:
            # A loaded door may have only its base name. Static search
            # excludes live refs, so match the destination here too.
            dest = door_context(session.world, [], obj["ref"]).get("leads_to")
            if dest and dest.casefold() not in name.casefold():
                name = f"{name} to {dest}"
        if query in SLEEP_QUERIES:
            # AI-294: "who is asleep here" (a vampire feeds on a sleeper), from the process state.
            if not actor or obj["dead"] or not P.rest_state(obj).get("asleep"):
                continue
        elif group:
            if kind not in group:
                continue
            if query in ("loot", "corpse") and actor and not obj["dead"]:
                continue
            if query == "enemy" and (obj["dead"] or not obj["hostile"]):
                continue
        elif (
            query != obj["ref"].lower()
            and not re.search(r"\b" + re.escape(query), name.casefold())
            and query != kind.lower()
        ):
            continue
        hit = dict(ref=obj["ref"], type=kind, name=name, pos=obj["pos"], static=False)
        _mark_sign(hit)
        if actor:
            hit["dead"] = bool(obj["dead"])
            if obj["hostile"] is not None:
                hit["hostile"] = bool(obj["hostile"])
            hit.update(P.rest_state(obj))
        matches.append(hit)
    return sorted(matches, key=lambda hit: math.dist(session.cur["pos"], hit["pos"]))


def enter(history: list[str], cell_id: str) -> None:
    cell = P.fmt_id(P.parse_hex_id(cell_id))
    if cell and (not history or history[-1] != cell):
        history.append(cell)
        del history[:-5]


def door_context(world: Any, history: list[str], ref: str, *, memory=None, came_by=None) -> dict[str, Any]:
    """`came_by`: the door she came through. A tower has several to the room before, on other floors, and the
    one that leads up is not the way back (AI-562)."""
    if not world or not hasattr(world, "door_destination"):
        return {}
    dest = world.door_destination(ref)
    dives = {"into_oblivion": True} if hasattr(world, "into_oblivion") and world.into_oblivion(ref) else {}
    if dives and not dest:  # the game draws which plane when she goes in
        return {"leads_to": "a plane of Oblivion", **dives}
    if not dest:
        return {"passage": "local gate"} if dest == "" else {}
    out = {"leads_to": world.place(dest) or dest, **dives}
    if hasattr(world, "interior_link") and (link := world.interior_link(dest, ref)):
        _, entry, landing = link
        if abs(landing[2] - entry[2]) > skills.PICK_DIST:
            out["floor_change_dz"] = round(landing[2] - entry[2])
    if hasattr(world, "area_kind") and (kind := world.area_kind(dest)):
        out["destination_area"] = kind
        if kind == "open world" and out["leads_to"] == dest:
            out["leads_to"] = "Tamriel"
    if hasattr(world, "dead_end") and world.dead_end(ref):
        out["dead_end"] = True
    if len(history) > 1 and history[-2] == dest and came_by in (None, ref):
        out["back_to_previous"] = True
    elif dest in history or (memory and dest in memory.visited):
        out["visited"] = True
    return out


def _approach_height(origin, door, point):
    """A high door pivot can be well above the floor we walk to."""
    if door and point and abs(door[2] - point[2]) > skills.PICK_DIST:
        return {"approach_dz": round(point[2] - origin[2])}
    return {}


def orient(session: Any, visible: dict[str, Any]) -> None:
    """A return route can be intentional. Describe it without disabling any door."""
    history = session.area_history
    if hasattr(session.world, "area_kind") and (kind := session.world.area_kind(session.cur.get("cell_id"))):
        visible["current_area"] = kind
    if len(history) > 1:
        visible["recent_areas"] = [session.world.place(c) or c for c in history]
        if history[-1] in history[:-1]:
            visible["revisit"] = (
                "You returned to a recent area. Check whether this helps the unfinished objective."
            )
    doors = None
    memory = getattr(getattr(session, "progress", None), "curiosity", None)
    for item in [visible.get("target"), *visible.get("nearby", [])]:
        if item and item.get("type") == "DOOR":
            ref = item.get("ref")
            item.update(door_context(session.world, history, ref, memory=memory,
                                     came_by=getattr(session, "came_by", None)))
            if item.get("passage") == "local gate" and (note := skills.swing_note(session, ref)):
                # v15an t25-29: marked shut 38 units away with its centre 48 above, the gate was
                # no longer under the crosshair and the driver pitched the view until it stalled.
                if (
                    note.startswith("shut") and isinstance(item.get("dist"), (int, float))
                    and item["dist"] < skills.GATE_TARGET_MIN
                    and (visible.get("target") or {}).get("ref") != ref
                ):
                    note += (" You are too close to aim at it: move back about one step, face it, "
                             "then activate.")
                item["swing"] = note
            if getattr(session, "new_game", False) and ref:
                if doors is None:
                    doors = {e["ref"]: e["pos"] for e in P.nearby_raw(session.cur) if e["type"] == "DOOR"}
                if way := skills.doorway(session, session.cur, ref):
                    # What she can walk to is the way through, not the reference beside or above it.
                    here, yaw = session.cur["pos"], P.yaw_deg_of(session.cur) or 0.0
                    item.update({k: v for k, v in (
                        ("dist", round(math.dist(here[:2], way[:2]))), ("dz", round(way[2] - here[2])),
                        ("bearing_deg", round(P.bearing_deg(here, yaw, way), 1))) if k in item})
                elif door := doors.get(ref):
                    approach = skills.interaction_approach(session, ref, "DOOR", door)
                    item.update(_approach_height(session.cur["pos"], door, approach))


def preview(session: Any, point: list[float]) -> dict[str, Any]:
    grid = skills.nav_for(session, session.cur)
    if not grid:
        return {"path": "unknown"}
    hazards.prepare(session, session.cur, grid)
    origin = session.cur["pos"]
    detour = skills.detour(session, grid, session.cur, point, [])
    descent = [] if detour else skills._descent(session, grid, origin, point, [])
    path = detour or descent or skills._route(grid, origin, point, [], off_factor=skills.OFF_GRID_LAND)
    if not path:
        return {"path": "no grid route confirmed"}
    drops = [round(a[2] - b[2]) for a, b in zip(path, path[1:], strict=False) if a[2] - b[2] >= 100]
    sample = [
        path[round(i * (len(path) - 1) / max(1, min(5, len(path)) - 1))] for i in range(min(5, len(path)))
    ]
    return {
        "path": [[round(v) for v in p] for p in sample],
        "route_length": skills.route_length(origin, path, point),
        **({"possible_one_way_drops": drops} if descent else {}),
        **({"possible_detour": True} if detour else {}),
    }


def _choose_exterior_gate(session: Any, hit: dict) -> None:
    """Refine the first suggested gate with actual paths on both sides of the wall."""
    world = session.world
    nav = getattr(session, "nav", None)
    if not hasattr(nav, "for_world") or not hasattr(world, "parallel_gates"):
        return
    gates = world.parallel_gates(hit["getting_there"]["ref"])
    if not 2 <= len(gates) <= _LIMIT:
        return
    origin = session.cur["pos"]
    onward = hit.get("onward") or hit
    dest = onward.get("approach") or onward.get("pos")
    if not dest or not world.same_space(gates[0][1]["cell"], onward["cell"]):
        return
    # When the next destination is a second door, keep the walk from its landing to the target.
    final_leg = hit.get("_walk_after_onward", 0)
    if onward is not hit and "_walk_after_onward" not in hit:
        return
    city = skills.nav_for(session, session.cur)
    outside = nav.for_world(P.parse_hex_id(gates[0][1]["worldspace"]))
    if not city or not outside:
        return

    def walk(grid, start, end):
        start, end = start[:3], end[:3]  # A door approach can include a fourth heading value.
        anchored = getattr(grid, "anchored_route", None)
        path = anchored(start, end, off_factor=skills.OFF_GRID_LAND) if anchored else []
        legs = path or [*skills._route(grid, start, end, [], off_factor=skills.OFF_GRID_LAND), end]
        points = [start[:3], *legs]
        return bool(path), sum(math.dist(a, b) for a, b in zip(points, points[1:], strict=False))

    options = []
    for gate, other in gates:
        point = gate.get("approach") or gate["pos"]
        landing = other.get("approach") or other["pos"]
        # Bound repeated survey work. A distant destination needs a regional
        # estimate, not a separate cross-country path search per city gate.
        if not point or not landing or math.dist(landing[:2], dest[:2]) > 24000:
            return
        outside_connected, outside_walk = walk(outside, landing, dest)
        city_connected, city_walk = walk(city, origin, point)
        remaining = outside_walk + final_leg
        # No city anchor at a shop exit need not invalidate a known bridge beyond a gate.
        options.append((
            not outside_connected, not city_connected if outside_connected else False,
            city_walk + remaining, gate["ref"], gate, remaining,
        ))
    _, _, total, _, hit["getting_there"], remaining = min(options)
    hit["estimated_walk"] = round(total)
    hit["walk_after_gate"] = round(remaining)
    hit["_gate_estimate"] = total - final_leg, remaining - final_leg


def _path_length(start, path) -> float:
    return sum(math.dist(a, b) for a, b in zip([start, *path], path, strict=False))


def _crossing_estimate(hit: dict, total: float, remaining: float) -> None:
    """Share the part up to a common junction, excluding this result's own final walk."""
    if hit.get("onward") and "_walk_after_onward" not in hit:
        hit.pop("_gate_estimate", None)
        return
    final = hit.get("_walk_after_onward", 0)
    hit["_gate_estimate"] = total - final, remaining - final


_STAYS = ("DOOR", "CONT", "ACTI", "FURN", "FLOR")
_SWIMS = 100.0  # so deep she swims


def _water_between(session: Any, start: Any, goal: Any) -> bool:
    """Whether the straight way in the open leads through water in which she swims."""
    land, world, cell = getattr(session, "ground", None), session.world, session.cur.get("cell_id")
    top = world.water(cell) if hasattr(world, "water") else None
    if top is None or not hasattr(land, "height") or not hasattr(world, "worldspace"):
        return False
    space, far = P.parse_hex_id(world.worldspace(cell)), math.dist(start[:2], goal[:2])
    steps = max(1, math.ceil(far / 200.0))
    floors = (land.height(space, *(start[k] + (goal[k] - start[k]) * n / steps for k in (0, 1)))
              for n in range(1, steps))
    return any(floor is not None and floor < top - _SWIMS for floor in floors)


def _crossings_near(world: Any, cell: Any, origin: list[float], locked: Any) -> list:
    """The ways through a building or cave that begin within a walk of here, the nearest doors first.
    batch1_knight_059 swam Lake Rumare to a cliff, and the cave under it was 3,200 units back (AI-852)."""
    doors = sorted((math.dist(origin, door.approach[:3]), door.ref)
                   for _, door in world._edges.get(world._at(P.parse_hex_id(cell), origin), ())
                   if door.approach and P.fmt_id(door.ref) != locked)
    ways = (world.interior_crossings(P.fmt_id(ref), limit=2) for far, ref in doors if far <= ON_FOOT)
    return list(itertools.islice(itertools.chain.from_iterable(ways), 3))


def _interior_detour(session: Any, hit: dict, query: str) -> None:
    """Use a nearby door when an interior has a verified way around an exterior obstruction."""
    # Only for what stays where it is. The game lists the chests of the cells around her too, at 11,000 units,
    # and a chest it lists is not `static` here (AI-852).
    if not hit.get("name") or not hasattr(session.world, "interior_crossings") or (
        not hit.get("static") and hit.get("type") not in _STAYS
    ):
        return
    obs, world = session.cur, session.world
    cell, origin = obs["cell_id"], obs["pos"][:3]
    grid = skills.nav_for(session, obs)
    if not hasattr(grid, "anchored_route"):
        return

    locked = skills.locked_target(obs)
    identity = hit.get("ref") or hit.get("_provider_ref") or query.strip().casefold()
    destination = (identity, hit["name"], None if hit.get("ref") else hit.get("cell"))
    previous = getattr(session, "survey", None)
    saved = previous[0].get("_interior_detour") if previous else None
    if P.is_interior(obs):
        # A side lookup can replace the survey while we're still crossing a building.
        # Keep only the last confirmed crossing for this visit and this destination.
        if not saved:
            saved = getattr(session, "crossing", None)
        if not saved or not world.same_space(cell, saved["exit"]["cell"]):
            return
        exit_door = saved["exit"]
        if exit_door["ref"] == locked or exit_door["ref"] in access_warnings(session, obs):
            session.crossing = None
            return
        # After entering, the next shared door can differ from the junction outside.
        # Measure the common portion here before allowing a more specific query.
        junction = (hit.get("onward") or {}).get("ref")
        final = hit.get("_walk_after_onward")
        if saved["destination"] == destination:
            remaining = saved["remaining"]
        elif junction and junction == saved.get("junction") and final is not None:
            remaining = saved["common_walk"] + final
        else:
            return
        if junction and final is not None and 0 <= final <= remaining:
            saved = dict(saved, junction=junction, common_walk=remaining - final)
        point = exit_door["approach"][:3]
        walk = grid.anchored_route(origin, point, off_factor=skills.OFF_GRID_LAND)
        distance = _path_length(origin, walk) if walk else math.dist(origin, point)
        session.crossing = saved
        _crossing_estimate(hit, distance + remaining, remaining)
        hit.update(getting_there=exit_door, estimated_walk=round(distance + remaining),
                   walk_after_gate=round(remaining), _interior_detour=saved)
        return

    leg = hit.get("getting_there") or hit
    point = leg.get("approach") or leg.get("pos")
    if (
        not point or (leg.get("static") and not leg.get("cell"))
        or (leg.get("cell") and not world.same_space(cell, leg["cell"]))
        or not hasattr(getattr(session, "nav", None), "for_cell")
    ):
        return
    if leg["type"] == "DOOR" and not leg.get("approach"):
        point = skills.door_approach(session, leg.get("ref")) or point
    point = point[:3]
    distance = math.dist(origin, point)
    if not skills.ARRIVE_DIST < distance <= 24000:
        return
    # Check live doors in reach before spending the budget on path searches.
    doors = [
        door["ref"] for door in P.nearby_raw(obs)
        if door["type"] == "DOOR" and door["dist"] <= skills.PICK_DIST and door["ref"] != locked
    ][:3]
    crossings = [
        crossing for ref in doors for crossing in world.interior_crossings(ref, limit=2)
        if math.dist(origin, crossing[0]["approach"][:3]) <= skills.ARRIVE_DIST
    ]
    if not crossings and _water_between(session, origin, point):
        crossings = _crossings_near(world, cell, origin, locked)
    if not crossings or grid.anchored_route(origin, point, off_factor=skills.OFF_GRID_LAND):
        return

    options = []
    warned = access_warnings(session, obs) if crossings else {}
    for entrance, arrival, exit_door, landing in crossings:
        if entrance["ref"] in warned or exit_door["ref"] in warned:
            continue
        to_door = math.dist(origin, entrance["approach"][:3])
        if to_door > skills.ARRIVE_DIST:
            way = grid.anchored_route(origin, entrance["approach"][:3], off_factor=skills.OFF_GRID_LAND)
            if not way:
                continue
            to_door = _path_length(origin, way)
        interior = session.nav.for_cell(P.parse_hex_id(arrival["cell"]))
        if not interior:
            continue
        inside_start, inside_goal = arrival["approach"][:3], exit_door["approach"][:3]
        inside = interior.anchored_route(inside_start, inside_goal, off_factor=skills.OFF_GRID_LAND)
        if not inside:
            continue
        outside_start = landing["approach"][:3]
        if math.dist(outside_start, point) > 24000:
            continue
        outside = grid.anchored_route(outside_start, point, off_factor=skills.OFF_GRID_LAND)
        if not outside:
            continue
        remaining = _path_length(outside_start, outside) + hit.get("walk_after_gate", 0)
        through_interior = _path_length(inside_start, inside) + remaining
        total = to_door + through_interior
        options.append((
            total, entrance["ref"], exit_door["ref"], entrance, exit_door, through_interior, remaining,
        ))
    if options:
        total, _, _, entrance, exit_door, through_interior, remaining = min(options)
        _crossing_estimate(hit, total, through_interior)
        hit.update(
            getting_there=entrance, estimated_walk=round(total), walk_after_gate=round(through_interior),
            doors=hit.get("doors", 0) + 2,
            _interior_detour={"destination": destination, "exit": exit_door, "remaining": remaining},
        )


def _floor_route(
    session: Any, obs: dict[str, Any], cell: str, hit: dict[str, Any], *, remember: bool
) -> None:
    """Route through the interior's floors: the cell-level door search does not know which pathgrid part
    each door stands on (sig_p11: from the Corridors of Dark Salvation it never offered 00085FA4, the one
    door back into the upper Blood Feast)."""
    world = session.world
    here = P.parse_hex_id(cell)
    goal_cell = P.parse_hex_id(str(hit.get("cell") or ""))
    if goal_cell is None and not hit.get("static"):
        goal_cell = here  # a thing in sight names no cell
    rec = world._by_ref.get(P.parse_hex_id(hit.get("ref"))) if hit.get("ref") else None
    goal = (floorroute._front(rec) if rec and rec.approach is not None else None) or hit.get("pos")
    if goal_cell is None or here is None or not goal or not obs.get("pos"):
        return
    room = hit.get("type") == "CELL"  # its place on the map is one of its doors, and any other will do
    nav, plane = getattr(session, "nav", None), _came_by_plane(session)
    # From a cave behind a gate any door to the Wastes looked like the way home, the one she came by first.
    # Urzara went through the same pairs of doors for 190 decisions (AI-864).
    gate = world.gate_out(here, goal_cell, plane) if hasattr(world, "gate_out") else None
    if gate is not None:
        goal_cell, goal, room = gate.cell, floorroute._front(gate), False
    steps = floorroute.chain(
        nav, world, here, obs["pos"], goal_cell, None if room else goal, plane, levers.doors_off(session),
        levers.drops(session).values(), levers.stand_open(session))
    home = gate is not None or hasattr(world, "leads_home") and rec is not None and world.leads_home(rec)
    if steps is None and (home or hit.get("getting_there")) and hasattr(world, "behind_gate") and (
            world.behind_gate(cell) and world.behind_gate(P.fmt_id(goal_cell))) and (
            floorroute.no_way(nav, world, here, obs["pos"], goal_cell, goal)):
        hit["no_way"] = NO_WAY_BACK if home else NO_WAY
        return
    if steps is None and hit.get("getting_there") and not hit.get("_interior_detour"):  # confirmed already
        steps = _outward(session, obs, hit, goal_cell, goal)
    if not steps:
        return
    door = world._by_ref.get(P.parse_hex_id(steps[0]["ref"]))
    first = world._describe(door) if door else floorroute.worked(session, steps[0]["ref"])
    if first is None:
        return
    hit["getting_there"] = first
    hit["door_chain"] = [s["ref"] for s in steps]
    if not remember:
        return
    session._floor_route = {"steps": steps, "at": 0, "goal": floorroute.stand(
        session.nav, world, goal_cell, None if room else goal)}


def cut_off_from_home(session: Any, obs: dict[str, Any]) -> bool:
    """Whether she is behind an Oblivion Gate and no way back to it is known."""
    world, nav, pos = getattr(session, "world", None), getattr(session, "nav", None), obs.get("pos")
    if nav is None or not pos or not hasattr(world, "gate_of") or not world.behind_gate(obs.get("cell_id")):
        return False
    here, plane = P.parse_hex_id(obs["cell_id"]), _came_by_plane(session)
    gate = world.gate_of(plane)
    if gate is None or (at := floorroute._front(gate)) is None:
        return False
    spot = floorroute.stand(nav, world, here, pos)
    shut, opened = levers.doors_off(session), levers.stand_open(session)
    key = spot, tuple(world.fallen.items()), opened, *sorted(shut)
    known = session.__dict__.setdefault("_cut_off_home", {})
    if spot[1] is None:  # in the air, or off the paths: as it was in this place
        return known.get(spot[0], False)
    if key not in known:
        known[key] = floorroute.chain(
            nav, world, here, pos, gate.cell, at, plane, shut, levers.drops(session).values(), opened
        ) is None and floorroute.no_way(nav, world, here, pos, gate.cell, at)
    known[spot[0]] = known[key]
    return known[key]


def _came_by_plane(session: Any) -> int | None:
    """The plane of Oblivion she was in last: its caves and towers lead back to it."""
    world = getattr(session, "world", None)
    if world is None:
        return None
    plane = getattr(world, "plane", lambda _: None)
    lands = (plane(P.parse_hex_id(cell)) for cell in reversed(getattr(session, "area_history", None) or ()))
    session._plane = next((land for land in lands if land is not None), getattr(session, "_plane", None))
    if hasattr(world, "came_by"):
        world.came_by = session._plane
        state = getattr(session, "_stash", None) or {}
        world.gate_in = state.get("gate_in")
        lots = state.get("lots", {})
        world.fallen = {P.parse_hex_id(door): P.parse_hex_id(to) for door, to in lots.items()}
    return session._plane


def went_in(session: Any, before: dict[str, Any], after: dict[str, Any]) -> None:
    """Remember the gate by which she goes into Oblivion, and where the doors in there lead that are drawn by
    lot, also for the next session."""
    world, state = getattr(session, "world", None), getattr(session, "_stash", None)
    if not isinstance(state, dict) or not hasattr(world, "gate_before") or not before.get("pos"):
        return
    if world.plane(P.parse_hex_id(after.get("cell_id"))) and (
            gate := world.gate_before(before["cell_id"], before["pos"])):
        if gate != state.get("gate_in"):
            state.pop("lots", None)  # another plane, or the same one drawn anew
        state["gate_in"] = world.gate_in = gate
    elif after.get("pos") and (pair := world.drawn(before["cell_id"], before["pos"], after.get("cell_id"),
                                                   after["pos"])):
        door, to = map(P.fmt_id, pair)
        state["lots"] = {**state.get("lots", {}), door: to, to: door}
    _came_by_plane(session)


ON_FOOT = 6000.0  # so much of the ground outside counts. For anything farther she takes the map


def no_go(session: Any, obs: dict[str, Any]) -> set[str]:
    """Doors to leave out of a way: a crime to open, or two walks to them have failed."""
    failed = getattr(session, "stuck_targets", None) or {}
    return {*access_warnings(session, obs), *(ref for ref, times in failed.items() if times >= 2),
            *levers.doors_off(session)}


def ways_out(session: Any, obs: dict[str, Any]) -> list[tuple[float, list[dict[str, Any]], Any]]:
    nav, world = getattr(session, "nav", None), getattr(session, "world", None)
    if nav is None or not hasattr(world, "_cells") or not obs.get("pos"):
        return []
    cell = P.parse_hex_id(obs.get("cell_id"))
    return floorroute.ways_out(nav, world, cell, obs["pos"], no_go(session, obs))


def _leads_in(session: Any, door: Any, goal_cell: int, goal: Any) -> bool:
    """Whether one gets to the goal behind this door of the open air. rt_life_25 went out of Miscarcand and in
    again by the same door, five times: from one place to the next there are doors, but not from where she
    comes in (AI-661)."""
    nav, world = session.nav, session.world
    inside = world._by_ref.get(door.link)
    if inside is None or world._cells[inside.cell].world is not None:
        return True
    at = floorroute.landing(inside)
    here, there = floorroute.stand(nav, world, inside.cell, at), floorroute.stand(nav, world, goal_cell, goal)
    if here[1] is None or there[1] is None or here == there:
        return True  # no paths to judge by, or she is there
    shut = levers.doors_off(session) if inside.cell == P.parse_hex_id(session.cur.get("cell_id")) else ()
    return floorroute.chain(nav, world, inside.cell, at, goal_cell, goal, shut=shut) is not None


def _cut_off_outside(session: Any, ways: list, space: Any, goal: Any) -> set[int]:
    """The doors out from which no path leads to the goal, when another door has one and is near it.

    Wellspring Cave has a door on each side of Lake Rumare. The chest is 2,300 units from the far one.
    batch1_knight_059 went out by the one she stood at, and into the water: of its 11,300 units only `ON_FOOT`
    counted, and no map leads nearer to that chest than the cave itself (AI-852)."""
    world, nav = session.world, getattr(session, "nav", None)
    outside = nav.for_world(space[1]) if space[0] and hasattr(nav, "for_world") else None
    if not hasattr(outside, "anchored_route"):
        return set()
    ends = {door.ref: floorroute.landing(world._by_ref[door.link]) for _, _, door in ways
            if world._space(world._by_ref[door.link].cell) == space}
    ends = {ref: at for ref, at in ends.items() if at}
    near = {ref for ref, at in ends.items() if math.dist(at, goal) <= ON_FOOT}
    if len(ends) < 2 or not near:
        return set()

    def path(ref: int) -> float | None:
        way = outside.anchored_route(list(ends[ref]), list(goal[:3]), off_factor=skills.OFF_GRID_LAND)
        return _path_length(ends[ref], way) if way else None

    lengths = {ref: path(ref) for ref in list(ends)[:_LIMIT]}
    if not any(lengths.get(ref) is not None and lengths[ref] <= ON_FOOT for ref in near):
        return set()
    return {ref for ref, length in lengths.items() if length is None}


BROKEN = "no path is known to it from here, though there is one to another door"
_BY_IT = 600.0  # units: this near, a path that ends short of the door says nothing


def _no_path(session: Any, obs: dict[str, Any], point: Any) -> bool:
    """Whether no path of this plane of Oblivion leads to a door, when one leads to another door. That one
    says that she stands on the map at all. Of the recorded walks to such a door one in eight arrived, of
    those with a path 138 in 163. batch1_good_065 took a broken bridge to a tower, and fell into the lava
    (AI-854)."""
    world, nav, pos = getattr(session, "world", None), getattr(session, "nav", None), obs.get("pos")
    cell = P.parse_hex_id(obs.get("cell_id"))
    if not pos or not hasattr(nav, "for_world") or not hasattr(world, "_edges") or not world.plane(cell) or (
            math.dist(pos[:2], point[:2]) <= _BY_IT):
        return False
    space = world._space(cell)
    ground = nav.for_world(space[1])
    if not hasattr(ground, "anchored_route"):
        return False

    def path(goal: Any) -> bool:
        return bool(ground.anchored_route(list(pos[:3]), list(goal[:3]), off_factor=skills.OFF_GRID_LAND))

    return not path(point) and any(
        path(at) for _, door in world._edges.get(space, ()) if (at := floorroute.landing(door) or door.pos))


def _with_a_way_first(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Of several with one name, those she can get to come first. The rest of the list stays as it is."""
    out = list(hits)
    alike: dict[Any, list[int]] = {}
    for i, hit in enumerate(hits):
        alike.setdefault((hit.get("type"), hit.get("name")), []).append(i)
    for places in alike.values():
        for i, hit in zip(places, sorted((hits[i] for i in places), key=lambda h: bool(h.get("no_way"))),
                          strict=True):
            out[i] = hit
    return out


def _outward(session: Any, obs: dict[str, Any], hit: dict[str, Any], goal_cell: int, goal: Any
             ) -> list[dict[str, Any]] | None:
    """The doors out of this building on the best way to a goal beyond the open air (AI-385)."""
    world, best = session.world, None
    ways = ways_out(session, obs)
    if not ways:
        return None
    space = world._space(goal_cell)
    tried: dict[Any, int] = {}
    no_path = _cut_off_outside(session, ways, space, goal)
    for cost, steps, door in ways:
        landing = world._by_ref[door.link]
        outside = world._space(landing.cell)
        tried[outside] = tried.get(outside, 0) + 1
        if tried[outside] > 3 or landing.pos is None:
            continue
        rest, more = math.dist(landing.pos, goal), 0
        if outside != space:
            routes = [a for a in world._routes(landing.cell, list(landing.pos), {space}).get(space) or ()
                      if _leads_in(session, a.first, goal_cell, goal)]
            if not routes:
                continue
            rest = min(a.walk + math.dist(a.landing.pos or goal, goal) for a in routes)
            more = routes[0].transitions
        far = rest + ON_FOOT if door.ref in no_path else min(rest, ON_FOOT)
        score = cost + floorroute.DOOR_COST * more + far
        if best is None or score < best[0]:
            best = score, steps, cost - floorroute.DOOR_COST * len(steps), rest, more
    if best is None:
        return None
    _, steps, inside, rest, more = best
    hit.update(doors=len(steps) + more, estimated_walk=round(inside + rest),
               walk_after_gate=round(max(0.0, inside + rest - steps[0].get("dist", 0))))
    return steps


def _rank_door_routes(session: Any, hits: list[dict[str, Any]]) -> None:
    """Compare only matching live load doors in an interior path search."""
    if not P.is_interior(session.cur) or len(hits) < 2 or hits[0]["type"] != "DOOR":
        return
    if not hasattr(session.world, "door_destination"):
        return
    dest = session.world.door_destination(hits[0]["ref"])
    if not dest:
        return
    slots = []
    for i, hit in enumerate(hits[:_LIMIT]):
        if hit["type"] != "DOOR" or hit["name"] != hits[0]["name"]:
            continue
        other = session.world.door_destination(hit["ref"])
        # Different exterior cells can share a single named worldspace.
        if other and (other == dest or session.world.same_space(dest, other)):
            slots.append(i)
    if len(slots) < 2 or not (grid := skills.nav_for(session, session.cur)):
        return
    start = session.cur["pos"]
    for i in slots:
        hit = hits[i]
        point = skills.door_approach(session, hit["ref"])
        if not point:
            continue
        path = skills._route(grid, start, point, [], off_factor=skills.OFF_GRID_LAND)
        if path or abs(start[2] - point[2]) <= skills.TRAVEL_Z_TOL:
            hit["route_length"] = skills.route_length(start, path, point)
    ranked = sorted((hits[i] for i in slots), key=lambda h: h.get("route_length", math.inf))
    for i, hit in zip(slots, ranked, strict=True):
        hits[i] = hit


def remote_item_matches(hits: list[dict]) -> bool:
    """Similar names beyond a door are weak evidence for an item expected here."""
    return bool(hits) and all(
        hit.get("static") and hit.get("type") in _GROUPS["item"]
        and not hit.get("skill") and not hit.get("mapped_supply") and hit.get("getting_there")
        for hit in hits
    )


def only_a_title(hits: Iterable[dict[str, Any]], query: Any) -> str | None:
    """The book or letter far from here that has the words she looked for in its title, when nothing else has.
    batch1_knight_039 looked for the landmark The Sentinel, and crossed the country for Night Falls on
    Sentinel (AI-812)."""
    def plain(text: Any) -> str:
        return str(text).casefold().strip().removeprefix("path to ").strip().removeprefix("the ")

    # In her view of the list the way there is told as `via`.
    hits = [{**hit, "getting_there": hit.get("getting_there") or hit.get("via")} for hit in hits]
    if not remote_item_matches(hits) or any(
            hit["type"] != "BOOK" or plain(hit.get("name")) == plain(query) for hit in hits):
        return None
    return str(hits[0].get("name"))


def other_person(hit: dict[str, Any], term: str) -> bool:
    """Martina Floria is not Martin (AI-615)."""
    name = str(hit.get("name")).casefold()
    start = rf"\b{re.escape(term)}"
    return hit.get("type") in ("NPC_", "CREA", "SPAWN") and bool(re.search(start, name)) and not (
        re.search(rf"{start}(?:e?s)?(?!\w)", name))


def schedule_hint(session: Any, query: str) -> dict | None:
    term = query.casefold().strip().removeprefix("path to ").strip()
    if term.startswith("living ") and hasattr(getattr(session, "world", None), "schedule"):
        recent = getattr(session, "saved_journal", None)
        pending = getattr(getattr(session, "quest_updates", None), "pending", None)
        schedule = session.world.schedule(
            term[7:].strip(), session.cur.get("game_hour"), whereabouts.stages(session),
            recent.script_only if recent and not pending else frozenset(),
        )
        memory = getattr(getattr(session, "progress", None), "curiosity", None)
        if schedule and memory and (hours := memory.hours_about(schedule.get("name", ""))):
            schedule = dict(
                schedule, reported_hours=hours,
                check="Compare the spoken hours with your clock. A routine may be private. "
                      "If safe, use wait_hour with until to try another time and check for a live sighting.",
            )
        return _in_another_town(session, schedule)
    return None


def routine(session: Any, query: str) -> list[str] | None:
    """Where someone who is here spends the day. Deetsan would talk once Falcar was gone (onward_try_003), and
    his hours in the basement were only told of a person who could not be found."""
    seen = schedule_hint(session, query)
    return [f"{p['hours']} {p['place']}" + (" (on some days)" if p["conditional"] else "")
            for p in (seen or {}).get("possible_places") or ()] or None


def day_of(session: Any, name: str) -> dict[str, Any] | None:
    """The same for somebody behind a locked door, and when they come out. shara_after_018 found Velwyn
    Benirus asleep in his room at four, and took three decisions to wait for the morning."""
    seen = schedule_hint(session, f"living {name}") or {}
    now = [p for p in seen.get("possible_places") or () if p.get("now")]
    if not now:
        return None
    where, hours = routine(session, f"living {name}"), min(now, key=lambda p: bool(p["conditional"]))["hours"]
    if hours[-5:-3].isdigit():
        until = int(hours[-5:-3])
    else:  # "all other hours", till they go elsewhere. It ended batch1_good_005 (AI-773)
        clock = session.cur.get("game_hour") or 0.0
        begins = [int(p["hours"][:2]) for p in seen["possible_places"] if p["hours"][:2].isdigit()]
        if not begins:
            return {"where": where,
                    "hint": "They are there at all hours, so waiting does not bring them out. Find a key, "
                            "another way in, or somebody who lets you in."}
        until = min(begins, key=lambda h: (h - clock) % 24)
    return {"where": where,
            "hint": f"They keep to that place until {until}:00 or so. Do something else until then, or use "
                    f"wait_hour with until {until}, and look for them again."}


def _in_another_town(session: Any, schedule: dict | None) -> dict | None:
    # AI-299: Haiku v17bx read "town: Chorrol" for Modryn Oreyn, but the hint still said to wait,
    # so it waited in Skingrad's guild until the stall detector ended the run.
    if not schedule:
        return schedule
    towns = {p.get("town") for p in schedule.get("possible_places") or ()}
    here = ""
    if (region := getattr(session.world, "region", None)) and session.cur.get("cell_id"):
        here = region(session.cur["cell_id"])
    if len(towns) != 1 or None in towns or not here or here.casefold() == next(iter(towns)).casefold():
        return schedule
    town = next(iter(towns))
    out = {k: v for k, v in schedule.items() if k not in ("if_not_seen_now", "not_scheduled_now")}
    out["elsewhere"] = {
        "town": town, "you_are_in": here,
        "hint": f"{schedule.get('name', 'They')} keeps to {town}, not {here}. Waiting or searching here will "
                f"not find them. Travel to {town} (fast_travel if it is eligible), then survey again.",
    }
    return out


def empty_survey_hint(query: str) -> str:
    term = query.strip().casefold().removeprefix("path to ").strip()
    if term == "trade goods":
        return "No matching faction goods in this search. Check trade for spares you already carry."
    if term in ("supplies healing", "supplies magicka", "supplies repair"):
        return "No matches in the loaded sample or nearby mapped loose items. Try another area."
    if term == "living" or term.startswith("living "):
        return (
            "No matching living actor in the current sample. This does not establish death. "
            "Check adjacent rooms or other places, or look at game_clock and use wait_hour with until. "
            "People follow schedules. Try again during working hours."
        )
    return (
        "Scenery may be part of a larger surface. Step back and inspect the likely "
        "surface, including above or below eye level."
    )


def not_a_place(session: Any, query: str) -> str | None:
    """She looked for the title of a quest. rt_life_01 "followed the quest marker" of A Better Mousetrap three
    times that way, and the journal said what to look for: the Focus Crystals (AI-570)."""
    want = " ".join(query.casefold().split())
    text = next((text for title, text in quest_log.current(session).items()
                 if " ".join(title.casefold().split()) == want), None)
    return text and (f"\"{query}\" is a quest, not a place. Its journal says: {text} Look for the person, "
                     "thing or place that is about, by its own name.")


def ways_instead(session: Any, query: str) -> list[dict[str, Any]]:
    """The exits of a building or cave, for a search there that found nothing.

    Half of 28 such searches were for the way on: "doors deeper into Telepe", "exit to outdoors". In the
    passage under Kvatch shara_after_024 looked for "Castle Gatehouse". Both ladders lead to "Kvatch", and
    she tried to climb the wrong one for thirteen decisions."""
    term = query.casefold().strip().removeprefix("path to ").strip()
    if not P.is_interior(session.cur) or not hasattr(session.world, "exits") or term in _GROUPS or (
            term.startswith(("living", "scenery", "spawn", "supplies", "trade goods"))):
        return []
    # The way she came by is the last one to offer, whether or not it is the shortest way outside.
    rows = sorted(survey(session, "exits"), key=lambda row: bool(row.get("back_to_previous")))
    return [{**{k: v for k, v in row.items() if k != "note"}, "i": i} for i, row in enumerate(rows)]


def last_seen_by_door(session: Any, query: str) -> dict | None:
    """Give an empty actor search a lead from recent observations in the same space."""
    term = query.casefold().strip().removeprefix("path to ").removeprefix("living ").strip()
    current = session.cur
    world = session.world
    if (
        not term or term in _GROUPS or not hasattr(world, "same_space")
        or not current.get("nearby_ok") or current.get("mode") != 1
    ):
        return None
    loaded = {obj["ref"] for obj in P.nearby_raw(current)}
    for turn in reversed(session.turns[-96:]):
        if type(turn.get("seq")) is not int:
            continue
        before = turn.get("before") or {}
        if not world.same_space(current.get("cell_id"), before.get("cell_id")):
            break
        if before.get("mode") != 1 or not before.get("nearby_ok"):
            continue
        group = P.nearby_raw(before)
        for actor in group:
            if actor["type"] not in ("NPC_", "CREA"):
                continue
            name = session.name_of(actor["ref"], actor["base"]) or ""
            if not (name.casefold() == term or name.casefold().startswith(term + " ")):
                continue
            if actor["ref"] in loaded or actor["dead"] != 0:
                return None
            doors = []
            for obj in group:
                if obj["type"] != "DOOR" or not world.door_destination(obj["ref"]):
                    continue
                point = skills.door_approach(session, obj["ref"]) or obj["pos"]
                if math.dist(point, actor["pos"]) <= 250:
                    doors.append(obj)
            if len(doors) != 1:
                return None
            door = doors[0]
            return {
                "name": name, "dead": False, "turn": turn.get("turn"),
                "near_door": door["ref"], **door_context(world, [], door["ref"]),
                "hint": "Last seen by this door. Check the other side. Passage is unconfirmed.",
            }
    return None


def access_warnings(session: Any, obs: dict) -> dict[str, str]:
    """The latest live check supersedes a previous warning even before saving this turn."""
    warned = dict(getattr(getattr(session, "progress", None), "access_warnings", {}))
    target = obs.get("target") or {}
    ref = P.fmt_id(P.parse_hex_id(target.get("ref")))
    kind = P.FORM_TYPES.get(target.get("form_type"))
    if ref and kind in P.ACCESS_WARNING_TYPES:
        if obs.get("crime_warning") is True:
            warned[ref] = kind
        elif obs.get("crime_warning") is False:
            warned.pop(ref, None)
    # A locked door carries the mark with the key in hand as well (`skills.key_held`).
    return {ref: kind for ref, kind in warned.items()
            if kind != "DOOR" or not (skills.lock_hint(session, obs, ref) or {}).get("carried")}


def _mark_access(session: Any, obs: dict, hits: list[dict]) -> list[dict]:
    warned = access_warnings(session, obs)
    if not warned:
        return hits
    rooms = {
        dest for ref, kind in warned.items() if kind == "DOOR"
        and hasattr(session.world, "door_destination") and (dest := session.world.door_destination(ref))
    }
    marked = [dict(hit) for hit in hits]
    for hit in marked:
        route = hit.get("getting_there") or {}
        if (hit.get("type") != "BOOK" and hit.get("ref") in warned) or route.get("ref") in warned:
            hit["prior_crime_warning"] = "Target or route door. Recheck permission."
        elif route and hit.get("cell") in rooms and route.get("destination") != hit.get("cell"):
            hit["prior_crime_warning"] = "An entrance to this area. Check for legal access."
    return marked


def last_service(session: Any, ref: str, label: str) -> bool | None:
    """A previous offer is evidence about the visit, never a guarantee of service now."""
    menus = getattr(getattr(session, "progress", None), "service_menus", {})
    return label in menus[ref] if ref in menus else None


def _discouraged(hit: dict) -> bool:
    return (
        "prior_crime_warning" in hit or (hit.get("last_dialogue") or {}).get("shown") is False
        or (hit.get("type") != "BOOK" and hit.get("mapped_owner") == "no confirmed match")
        or hit.get("healing_seen") is False
    )


def book_owner(session: Any, obs: dict, ref: str, cell: str | None = None) -> str | None:
    target = P.fmt_id(P.parse_hex_id((obs.get("target") or {}).get("ref")))
    if ref == target and obs.get("crime_warning") is False:
        return None
    lookup = getattr(session.world, "owner_match", None)
    if lookup:
        ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks", {})
        if (match := lookup(ref, cell or obs.get("cell_id"), ranks)) is not None:
            return "saved faction rank matches" if match else "no confirmed match"
    return None


def _access_order(
    session: Any, obs: dict, live: list[dict], limit: int,
    fetch: Callable[[int], list[dict]] | None = None,
) -> list[dict]:
    """Fill the capped survey with unwarned leads before offering warned fallbacks."""
    if limit <= 0:
        return []

    local = _mark_access(session, obs, live)
    needed = limit - sum(not _discouraged(hit) for hit in local)
    remote = []
    if fetch is not None and needed > 0:
        requested = needed
        while True:
            remote = _mark_access(session, obs, fetch(requested))
            if len(remote) < requested or sum(not _discouraged(hit) for hit in remote) >= needed:
                break
            # The world queries return ranked prefixes. A page of warned entries can
            # hide eligible leads farther down, so widen only when that happens.
            requested *= 2
    # When every placement has a caveat, try unchecked access before revisiting a
    # route that actually displayed a crime warning. Neither grants permission.
    return sorted(local + remote, key=lambda h: (_discouraged(h), "prior_crime_warning" in h))[:limit]


def book_access(hits: list[dict]) -> dict:
    """Report the limits of a skill-book search without treating a placement as permission."""
    if not hits or not all(
        hit.get("type") == "BOOK" and hit.get("skill")
        and hit.get("prior_crime_warning")
        for hit in hits
    ):
        return {}
    return {
        "prior_warnings": sum(bool(hit.get("prior_crime_warning")) for hit in hits),
        "check": "Every route has an entrance warning. Find legal access. "
                 "Once inside you can read owned books without taking them.",
    }


def skill_books(session: Any, obs: dict, skills: set[str], limit: int = _LIMIT) -> list[dict]:
    """Rank copies by access to the room. Ownership restricts taking, not reading."""
    titles = getattr(getattr(session, "training", None), "books", {})
    if not titles or not skills:
        return []
    opened = getattr(getattr(session, "progress", None), "opened_books", set())
    live = {obj["ref"]: obj["base"] for obj in P.nearby_raw(obs)}
    hits = []
    for book in _live(session, "book"):
        base = live[book["ref"]]
        if book["type"] != "BOOK" or base in opened or titles.get(base) not in skills:
            continue
        if owner := book_owner(session, obs, book["ref"]):
            book["mapped_owner"] = owner
        hits.append(dict(book, skill=titles[base], book_base=base))
    def static_books(count: int) -> list[dict]:
        if not hasattr(session.world, "skill_book_locations") or not obs.get("cell_id"):
            return []
        mapped = session.world.skill_book_locations(
            skills, obs["cell_id"], obs["pos"], live.keys(), opened, count,
        )
        for hit in mapped:
            if owner := book_owner(session, obs, hit["ref"], hit.get("cell")):
                hit["mapped_owner"] = owner
        return mapped

    results = _access_order(session, obs, hits, limit, static_books)
    return [dict(h, check="Read in place even if owned. Exit without taking.") for h in results]


def _container_locks(session: Any, cell: str, pos) -> list[dict]:
    """Same-cell leads only. A loaded object confirms position, never its lock or permission."""
    if not hasattr(session.world, "lock_leads"):
        return []
    live = {hit["ref"]: hit for hit in _live(session, "container")}
    opened = getattr(getattr(session, "progress", None), "opened", ())
    losses = getattr(getattr(session, "progress", None), "lock_losses", {})
    warned = access_warnings(session, session.cur)
    hits = []
    for row in session.world.lock_leads(P.parse_hex_id(cell)):
        ref = P.fmt_id(row.ref)
        if ref in warned or (cell, ref) in opened:
            continue
        hit = live.get(ref) or dict(ref=ref, type="CONT", name=row.name, pos=row.pos, static=True, cell=cell)
        hits.append(dict(hit, mapped_lock="Possible. Verify live lock and ownership before use."))
        if spent := losses.get((cell, ref)):
            hits[-1]["lockpicks_spent"] = spent
    return sorted(hits, key=lambda h: (h.get("lockpicks_spent", 0), math.dist(pos[:3], h["pos"][:3])))


def trade_goods(session: Any) -> list[dict]:
    """Compare loose valuables against earned membership. Never grant pickup rights from the map."""
    goods = getattr(session, "commerce", None)
    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks")
    world = getattr(session, "world", None)
    if not goods or not ranks or not hasattr(world, "loose_locations"):
        return []
    obs = session.cur
    cell = P.fmt_id(P.parse_hex_id(obs.get("cell_id")))
    if not cell or not obs.get("pos"):
        return []
    # Keep low-value clutter out of an income search. Prices still require a live offer.
    values = {
        fid: info["base_value"] for fid, info in goods.items()
        if info.get("type") == "MISC" and info.get("scripted") is False
        and info.get("enchanted") is False and (info.get("base_value") or 0) >= 20
    }
    exclude = set(access_warnings(session, obs))
    exclude.update(getattr(getattr(session, "progress", None), "tried_loose", ()))
    live, loaded = [], set()
    for obj in P.nearby_raw(obs):
        ref, base = obj["ref"], obj["base"]
        loaded.add(ref)
        if (
            obj["type"] == "MISC" and base in values and ref not in exclude
            and world.owner_match(ref, cell, ranks) is True
        ):
            live.append(dict(ref=ref, type="MISC", name=goods[base]["name"], pos=obj["pos"],
                             static=False, base_value=values[base]))
    mapped = world.loose_locations(
        set(values), cell, obs["pos"], exclude | loaded, ranks, _LIMIT, trade_values=values,
    )
    hits = live + [r for r in _mark_access(session, obs, mapped) if "prior_crime_warning" not in r]
    hits.sort(key=lambda r: (r["static"], -r["base_value"]))
    for hit in hits[:3]:
        hit["mapped_owner"] = "saved faction rank matches"
        hit["check"] = "Verify access and live permission before taking. Check the buyer's actual price."
    return hits[:3]


def _taken_refs(session: Any) -> set[str]:
    """Manual and batch pickups on the current save branch. Apply only to mapped portable items."""
    picked = getattr(getattr(session, "progress", None), "picked_loose", ())
    searched = (getattr(session, "_stash", None) or {}).get("searched", ())
    return {*(ref for ref, _ in picked), *searched}


def supply_leads(session: Any, kind: str, *, mapped: bool = False) -> list[dict]:
    """Prefer observed loose supplies over possible contents of unchecked containers."""
    index = getattr(session, "supply_lists", None)
    level = (getattr(session, "saved_stats", None) or {}).get("level")
    if not index or type(level) is not int:
        return []
    obs = session.cur
    cell = P.fmt_id(P.parse_hex_id(obs.get("cell_id")))
    if not cell:
        return []
    opened = getattr(getattr(session, "progress", None), "opened", ())
    warned = access_warnings(session, obs)
    hits = []
    for obj in P.nearby_raw(obs):
        ref = obj["ref"]
        form = obj["type"]
        if ref in warned or form not in ("CONT", "ALCH", "MISC"):
            continue
        hit = dict(ref=ref, type=form, pos=obj["pos"], static=False)
        if form == "CONT":
            if (cell, ref) in opened or not (stock := index.query(obj["base"], level, kind)):
                continue
            hit.update(
                name=session.name_of(ref, obj["base"]) or "Container",
                possible_stock=[dict(name=r["name"], source=r["source"]) for r in stock["potential"][:2]],
            )
        elif name := index.loose(obj["base"], form, kind):
            hit["name"] = name
        else:
            continue
        owner = book_owner(session, obs, ref, cell)
        if owner == "no confirmed match":
            continue
        if owner:
            hit["mapped_owner"] = owner
        hits.append(hit)
    hits.sort(key=lambda h: (
        "possible_stock" in h,
        not any(item["source"] == "fixed" for item in h.get("possible_stock", ())),
        math.dist(obs["pos"][:3], h["pos"][:3]),
    ))
    if hits:
        hits[0]["check"] = (
            "Check live permission before taking. Container stock is unverified and rolls may yield nothing."
        )
    if mapped and len(hits) < 3 and hasattr(session.world, "loose_locations"):
        excluded = {o["ref"] for o in P.nearby_raw(obs)} | set(warned) | _taken_refs(session)
        excluded.update(getattr(getattr(session, "progress", None), "tried_loose", ()))
        ranks = session.saved_stats.get("faction_ranks", {})
        placements = session.world.loose_locations(
            index.loose_bases(kind), cell, obs["pos"], excluded, ranks, _LIMIT,
        )
        for hit in _mark_access(session, obs, placements):
            if "prior_crime_warning" in hit:
                continue
            hit["check"] = "Mapped only. Presence, route and permission unverified. Check live before taking."
            hits.append(hit)
            if len(hits) == 3:
                break
    return hits[:3]


def _floor_crossing(session, cell, goal):
    """A nearby door may join floors that share a cell but no pathgrid edge."""
    origin = session.cur["pos"]
    if (
        not hasattr(session.world, "interior_link")
        or abs(goal[2] - origin[2]) <= skills.PICK_DIST + skills.EYE_HEIGHT
    ):
        return None
    choices = []
    for door in P.nearby_raw(session.cur):
        if door["type"] != "DOOR":
            continue
        link = session.world.interior_link(cell, door["ref"])
        if not link:
            continue
        name, start, end = link
        remaining = math.dist(end[:2], goal[:2])
        if (
            abs(start[2] - origin[2]) > skills.TRAVEL_Z_TOL
            or abs(end[2] - goal[2]) > skills.PICK_DIST
            or remaining > 3 * skills.PICK_DIST
        ):
            continue
        choices.append((math.dist(start[:2], origin[:2]) + remaining, {
            "ref": door["ref"], "name": name, "landing_dz": round(end[2] - origin[2]),
            "remaining_xy": round(remaining),
        }))
    return min(choices, key=lambda option: option[0])[1] if choices else None


# Portable things a player carries: a "path to Anvil" survey is never after a book titled "Guide to Anvil".
_ITEM_TYPES = frozenset(
    {"BOOK", "ALCH", "INGR", "MISC", "WEAP", "ARMO", "CLOT", "KEYM", "SGST", "SLGM", "AMMO", "APPA"}
)


def _named_item(hit: dict[str, Any], term: str) -> bool:
    """AI-313: Haiku v17cr surveyed "path to Anvil" in Chorrol and got five "Guide to Anvil" books; it
    walked back into the Fighters Guild and read one twice. An item matches a path query only by its
    exact name."""
    return hit.get("type") in _ITEM_TYPES and str(hit.get("name") or "").casefold() != term


_NEAR = re.compile(
    r"\b(?:near|outside|at|by)\s+(?:the\s+|town\s+of\s+|city\s+of\s+)*(.+?)\s*$", re.IGNORECASE)


def _rephrased(query: str) -> list[str]:
    """Plainer wordings of a search that found nothing, the closest first."""
    out, term = [], query.strip()
    article = r"^(?:the|main|great|nearest|nearby|near|lone|weak|hidden|unvisited|unexplored)\s+"
    for pattern in (r"^path to\s+", article, article, r"\s+(?:and|or|&)\s+.*$",
                    # "Painting in Castle Chorrol West Tower", "doors deeper into Telepe"
                    r"\s+(?:in|inside|at|near|outside|from|here|deeper|for|with|to)\b.*$", article, article):
        plain = re.sub(pattern, "", term, flags=re.IGNORECASE).strip()
        if plain and plain != term:
            out.append(plain)
            term = plain
    return out


def survey(session: Any, query: str) -> list[dict[str, Any]]:
    """The search as asked, then plainer. "path to Cloud Top" found nothing in nat_01_zzi and "Cloud Top" is a
    place on the map. "Great Chapel of Stendarr" cost nat_01_zn six searches."""
    _came_by_plane(session)  # which of the lands a tower's portal can lead to
    near = match[1] if (match := _NEAR.search(query)) else ""
    hits = _survey(session, query) or next(
        (hits for other in _rephrased(query) if (hits := _survey(session, other, near))), None) or (
        _by_word(session, query))
    hits = _in_town(session, query, hits)
    hits = shelves.on_somebody(session, query, hits)
    hits = [{**hit, **_sells_again(session, hit["ref"])} if hit.get("static") and hit.get("ref") else hit
            for hit in hits]
    # The number is the place in the list. shara_after_027 paid for a room, asked for option 5, and was led to
    # two strangers' doors: the beds had been sorted after they were numbered.
    return [{**hit, "i": i} for i, hit in enumerate(_with_a_way_first(_beds(session, hits)))]


def _in_town(session: Any, query: str, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The hall of a town and the doors to it, where the game's own name for it leaves the town out."""
    world = getattr(session, "world", None)
    term = re.sub(r"^path to\s+", "", query.strip(), flags=re.IGNORECASE)
    if not hasattr(world, "in_town") or any(
            str(hit.get("name")).casefold() == term.casefold() for hit in hits) or not (
            hall := world.in_town(term)):
        return hits
    name, cell = hall

    def leads_there(hit: dict[str, Any]) -> bool:
        if hit["type"] == "DOOR" and hit.get("ref"):
            return P.parse_hex_id(world.door_destination(hit["ref"])) == P.parse_hex_id(cell)
        return hit["type"] == "CELL" and P.parse_hex_id(hit.get("cell")) == P.parse_hex_id(cell)

    found = [{**hit, "called": term.casefold()} for hit in _survey(session, name) if leads_there(hit)]
    return found or hits


CLOSE_BY = 15000.0  # units, about twice as far as the game keeps loaded

_NO_NAME = frozenset(
    "path the a an of and or in inside at near from to into deeper here with for main great room rooms place "
    "house area object objects thing things clue clues exit door doors any some nearby nearest".split())


# Words that ask for a kind of thing. Without them the search would mean something else.
_KINDS = frozenset(
    "living dead hostile enemy enemies foe foes supplies scenery trade merchant trainer service services "
    "lock locks locked skill cure disease spell unowned owned".split())


_DEAD_ONES = frozenset(("dead", "corpse", "body", "remains"))


def _by_word(session: Any, query: str) -> list[dict[str, Any]]:
    """What is here and has one of these words in its name, those with more of them first. shara_after_015
    asked for "paint stains" and "Chanel's room", beside the Paint Stained Carpet and Chanel's Quarters.
    onward_try_041 asked for the "Painted Thief" nine times. While the Bosmer Thief's body was near, it stood
    in the list behind six Painted Trolls. Once it was out of the loaded area, only trolls did (AI-470)."""
    asked = [w[:-2] if w.endswith(("'s", "’s")) and w[:-2] else w for w in re.findall(
        r"[^\W\d_][\w'’]+", query.casefold())]
    dead = not _DEAD_ONES.isdisjoint(asked)
    asked = [w for w in asked if w != "dead"]
    words = [w for w in asked if w not in _NO_NAME | _DEAD_ONES and len(w) > 2]
    if len(asked) + dead < 2 or not words or not _KINDS.isdisjoint(asked):
        return []
    found: dict[Any, tuple[int, int, dict[str, Any]]] = {}
    for word in dict.fromkeys(words):
        hits = _survey(session, word) or word.endswith("s") and _survey(session, word[:-1]) or ()
        here = [hit for hit in hits if hit.get("ref") and not hit.get("static") or _close_by(hit)]
        if dead:
            here = [hit for hit in here if hit.get("dead") is not False]
        for hit in here:
            key = hit.get("ref") or (hit["name"], *hit["pos"])  # who is not loaded has no reference to aim at
            count, fits, _ = found.get(key, (0, len(here), hit))
            found[key] = (count + 1, min(fits, len(here)), hit)
    # The word that fits fewer things says more about what she means.
    return [hit for *_, hit in sorted(found.values(), key=lambda row: (-row[0], row[1]))][:_LIMIT]


def _close_by(hit: dict[str, Any]) -> bool:
    """Not loaded, but in this place. One word is too little to go to another one for."""
    return bool(hit.get("name") and hit.get("pos") and hit.get("can_approach")
                and not hit.get("getting_there") and hit.get("leg_dist", math.inf) <= CLOSE_BY)


BED_RIGHTS = {
    "rented": "the one the innkeeper rents out: yours for a day once you have paid",
    "member": "free for members of your guild",
    "nobody": "nobody's, free to use",
    "other": "someone else's: a crime",
    "taken": "somebody lies in it or is on the way to it: take another one",
}
TAKEN_HOURS = 8.0  # so long somebody may sleep in it


def bed_taken(session: Any, ref: str) -> None:
    """She used it and no menu came. The game says nothing when a bed has no free place left. In the Anvil
    Fighters Guild batch1_knight_022 went back to such a bed ten times, with five others there (AI-798)."""
    from vibqa.play import loot

    session.__dict__.setdefault("_beds_taken", {})[ref] = loot._hours(session)


def _taken(session: Any, ref: str) -> bool:
    from vibqa.play import loot

    since = (getattr(session, "_beds_taken", None) or {}).get(ref)
    return since is not None and loot._hours(session) - since < TAKEN_HOURS


def _beds(session: Any, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Whose each bed is, and those of other people last. onward_try_010 rented a room at the Brina Cross Inn,
    stood before its bed, and 17 decisions later had tried every other bed of the house and given up."""
    ask = getattr(getattr(session, "world", None), "bed_rights", None)
    saved = getattr(session, "saved_stats", None)
    if not ask or not saved:
        return hits
    ranks, here = saved.get("faction_ranks") or {}, session.cur.get("cell_id")
    marked = [
        {**hit, "sleep": BED_RIGHTS["taken" if _taken(session, hit["ref"]) else ask(
            hit["ref"], hit.get("cell") or here, ranks)]}
        if hit.get("ref") and _is_bed(hit) else hit for hit in hits]
    return sorted(marked, key=lambda hit: hit.get("sleep") in (BED_RIGHTS["other"], BED_RIGHTS["taken"]))


def _sells_again(session: Any, ref: str) -> dict[str, str]:
    """shara_after_013 went from one locked shop to the next at ten in the evening."""
    ask = getattr(session.world, "sells_again", None)
    hour = ask(ref, session.cur.get("game_hour")) if ask else None
    return {} if hour is None else {"sells_again": f"{hour:02d}:00"}


def shut_note(hits: list[dict[str, Any]]) -> str | None:
    """What to do when nobody the search found sells now."""
    if not hits or not all(hit.get("sells_again") for hit in hits):
        return None
    first = min(int(hit["sells_again"][:2]) for hit in hits)
    return (f"By their schedules nobody here sells now, and shops are locked: see sells_again. Do something "
            f"else first, sleep, or use wait_hour with until {first + 1}.")


def shop_shut(session: Any, ref: str) -> str | None:
    """A locked shop door out of hours, or None."""
    world, hour = session.world, session.cur.get("game_hour")
    if not hasattr(world, "shop_opens") or not (cell := world.door_destination(ref)):
        return None
    opens = world.shop_opens(cell, hour)
    return None if opens is None else (
        f"This shop is shut for the night. It opens at {opens:02d}:00: wait_hour with until {opens + 1} "
        "waits for that in one action.")


GATE_OVER = "closed for good: it leads nowhere"


def _aimed(hit: dict[str, Any], aims: dict[int, str], shut: Container[int]) -> dict[str, Any]:
    """With the quest it belongs to, or with the word that this gate is closed for good.

    rt_shara_55 stood 100 m from the gate of Skingrad. The four of other towns were marked as what the quest
    is about, and this one was not, as it was in sight. She took the map to Bruma, to a gate she had closed
    (AI-728)."""
    ref = P.parse_hex_id(hit.get("ref"))
    if ref in shut:
        return {**hit, "over": True, "note": GATE_OVER}
    if title := aims.get(ref):
        return {**{k: v for k, v in hit.items() if k != "there"}, "for_quest": title}
    return hit


def _nearest_first(world: Any, hits: list[dict[str, Any]], town: tuple[float, float], cell: str) -> None:
    """Of those a quest is about, else of all, the one nearest to the town she named, in sight or not."""
    placed = [h for h in hits if h.get("pos") and "over" not in h
              and world.area_kind(h.get("cell") or cell) != "interior"]
    among = [h for h in placed if "for_quest" in h] or placed
    if among:
        best = min(among, key=lambda h: math.dist(h["pos"][:2], town))
        hits.remove(best)
        hits.insert(0, best)


def _survey(session: Any, query: str, near: str = "") -> list[dict[str, Any]]:
    """Live hits first, then master-file destinations. A path query samples nearby graph branches."""
    obs, world = session.cur, session.world
    cell = P.fmt_id(P.parse_hex_id(obs.get("cell_id")))
    pos = obs.get("pos")
    if not cell or not pos:
        return []
    term = query.strip().casefold()
    path_query = term.startswith("path to ")
    if path_query:
        term = term.removeprefix("path to ").strip()
        if not term:
            return []
    living = term == "living" or term.startswith("living ")
    if living:
        term = term[6:].strip() or "actor"
    if not living and hasattr(world, "whole_name") and (whole := world.whole_name(term)):
        return _survey(session, f"path to {whole}" if path_query else whole)
    if term.endswith("s") and term[:-1] in _GROUPS:
        term = term[:-1]
    if term == "enemies":
        term = "enemy"
    if "cure disease" in term and not term.startswith("spell merchant"):
        # AI-310: Haiku v17ck surveyed "potion merchant Cure Disease" (no hits) for 100 turns; the spell
        # lists of spell merchants are searchable by effect.
        term = "spell merchant cure disease"
    hits: list[dict[str, Any]] = []
    services = (
        "trainer", "potion merchant", "armor merchant", "repair service", "spell merchant",
        "weapon merchant", "clothing merchant", "book merchant", "general merchant",
    )
    service = term[:-1] if term.endswith("s") and term[:-1] in services else term
    if not living and term and (spots := quest_spots.rows(session, term) or quest_uses.rows(
            session, term) or quest_things.rows(session, term) or quest_things.rows(
                session, quest_things.named(session, term))
            or hearsay.rows(session, term) or quest_spots.rows(session, term, quest_spots.aiming)):
        # AI-391, AI-495: she named a quest that waits for her to come somewhere, for a thing, or the thing.
        hits = spots
    elif not living and term == "trade goods":
        hits = trade_goods(session)
    elif not living and term in ("supplies healing", "supplies magicka", "supplies repair"):
        hits = supply_leads(session, term.split()[1], mapped=True)
    elif not living and term in ("lock", "locks", "locked container", "locked containers"):
        hits = _container_locks(session, cell, pos)
    elif not living and (match := re.fullmatch(r"skill books?(?: (.+))?", term)):
        subject = match[1]
        titles = getattr(getattr(session, "training", None), "books", {})
        subjects = {s for s in titles.values() if not subject or subject == s.casefold()}
        hits = skill_books(session, obs, subjects)
    elif service in services or service.startswith(("trainer ", "spell merchant ")):
        bases = {obj["ref"]: obj["base"] for obj in P.nearby_raw(obs)}
        for person in _live(session, "npc"):
            data = getattr(world, "providers", {}).get(person["ref"])
            if (
                data and data["base"] == bases.get(person["ref"])
                and person["dead"] is False and person.get("hostile") is False
                and (info := service_info(data, service))
            ):
                hits.append(dict(person, **info))

        def past_offers(results: list[dict]) -> list[dict]:
            label = {"trainer": "Training", "spell": "Buy spells", "repair": "Repair"}.get(
                service.split()[0], "Barter",
            )
            marked = []
            for result in results:
                hit = dict(result)
                # Never expose an unloaded actor as a target.
                ref = hit.pop("_provider_ref", None) or hit.get("ref")
                if ref and not result.get("ref"):
                    hit.update(_sells_again(session, ref))
                if ref and (offered := last_service(session, ref, label)) is not None:
                    hit["last_dialogue"] = {"service": label, "shown": offered}
                seen = getattr(getattr(session, "progress", None), "healing_seen", None)
                if service == "potion merchant" and ref and seen and (healing := seen(ref)) is not None:
                    hit["healing_seen"] = healing
                marked.append(hit)
            return marked

        def static_services(count: int) -> list[dict]:
            if living or not hasattr(world, "service_locations"):
                return []
            return past_offers(world.service_locations(service, cell, pos, bases.keys(), count))

        hits = _access_order(session, obs, past_offers(hits), _LIMIT, static_services)
        if service == "potion merchant":
            hits.sort(key=lambda hit: (_discouraged(hit), hit.get("healing_seen") is not True))
    elif living:
        hits = [h for h in _live(session, term) if h.get("dead") is False]
    elif term.startswith("scenery "):
        if hasattr(world, "scenery"):
            hits = world.scenery(term[8:], cell, pos, _LIMIT)
    elif term in ("trap", "traps", "hazard", "hazards"):
        hits = [dict(hit, static=False) for hit in hazards.nearby(session, obs)]
    elif term in ("restorative", "restoratives"):
        hits = [dict(hit, static=False) for hit in hazards.nearby(session, obs, restorative=True)]
    elif world and term in ("exit", "exits", "exit door", "exit doors", "city exit", "city gate"):
        history = getattr(session, "area_history", [])
        previous = history[-2] if len(history) > 1 else None
        live_doors = {hit["ref"]: hit for hit in _live(session, "door")}
        hits = [
            live_doors.get(door["ref"], door)
            for door in world.exits(cell, pos, previous, _LIMIT * 8)
        ]
        # shara_after_013 stood in the Waterworks before two doors to the same sewer. One of them led out.
        # Castle Skingrad has eight doors nearer than the one that does, and rt_shara_52 was not shown it: she
        # looked for it three times and stayed in there (AI-708).
        if len(hits) > 1 and P.is_interior(obs) and (ways := ways_out(session, obs)):
            first = ways[0][1][0]["ref"]
            hits = [{**hit, "note": "The way outside starts here."} if hit.get("ref") == first else hit
                    for hit in hits]
            hits.sort(key=lambda hit: hit.get("ref") != first)
        hits = hits[:_LIMIT]
    elif term in ("path", "paths"):
        grid = skills.nav_for(session, obs)
        if grid:
            # Prefer junctions and endpoints beyond the immediate arrival radius.
            nodes = [(d, i) for d, i in grid.near(*pos[:2], 2000) if d > skills.ARRIVE_DIST]
            nodes.sort(key=lambda x: (len(grid.adj[x[1]]) == 2, x[0]))
            for _, i in nodes[:_LIMIT]:
                hits.append(
                    dict(
                        type="PATH",
                        pos=list(grid.pts[i]),
                        cell=cell,
                        static=True,
                        connections=len(grid.adj[i]),
                    )
                )
    else:
        if world:
            # No way leads through a closed gate either. The stones behind it were still offered, by way of
            # it, and two characters took the map to a gate they had closed (AI-886).
            world.barred = levers.doors_behind(session) | quest_spots.closed_gates(session)
        hits = _live(session, term)
        # A room can have more corpses than fit on the page. Prioritize surviving
        # matches before truncation and path preview. Hostility is independent.
        if term not in ("loot", "corpse") and (path_query or len(hits) > _LIMIT or term not in _GROUPS):
            hits.sort(key=lambda hit: hit.get("dead") is True)
        if path_query:
            hits = [h for h in hits if not _named_item(h, term)]
            _rank_door_routes(session, hits)
        if world and len(hits) < _LIMIT and term not in ("enemy", "corpse", "loot"):
            live = {obj["ref"] for obj in P.nearby_raw(obs)}
            actors = {h["name"].casefold() for h in hits if "dead" in h}
            # AI-313: a path to a town wants its doors; books and smithing anvils nearer by filled the page.
            town = path_query and hasattr(world, "known_town") and world.known_town(term)
            # nat_01_zh: the Chorrol hammer had already been taken in nat_01_g. Keep live reappearances.
            taken = _taken_refs(session)

            def gone(hit: dict[str, Any]) -> bool:
                return hit["type"] in _ITEM_TYPES and hit.get("ref") in taken

            people = {"where": where} if (where := whereabouts.of(session)) else {}
            aims = quest_spots.aimed_at(session)
            shut = quest_spots.closed_gates(session)
            hits = [_aimed(hit, aims, shut) for hit in hits]
            if aims:
                people["quests"] = aims
            if closed := {*shut, *getattr(world, "barred", ())}:
                people["over"] = closed
            if near:
                people["near"] = near
            mapped = world.search(term, cell, pos, limit=_LIMIT * 40 if town else _LIMIT, **people)
            if not town and len(mapped) == _LIMIT and all(gone(hit) for hit in mapped):
                mapped = world.search(term, cell, pos, limit=_LIMIT + len(taken), **people)
            mapped = whereabouts.label(session, mapped)
            if whereabouts.missed(session, mapped):  # then where else? (AI-615)
                people["where"] = whereabouts.of(session)
                mapped = whereabouts.label(session, world.search(
                    term, cell, pos, limit=max(len(mapped), _LIMIT), **people))
            for hit in mapped:
                if gone(hit) or whereabouts.not_here(session, hit):
                    continue
                if hit.get("ref") in live or (hit["type"] == "SPAWN" and hit["name"].casefold() in actors):
                    continue
                if path_query and _named_item(hit, term) or town and hit["type"] not in ("DOOR", "CELL"):
                    continue
                if len(hits) >= _LIMIT:
                    break
                if not re.fullmatch("[0-9a-f]{8}", term) and (  # a reference is no name (AI-839)
                    term not in _GROUPS
                    and term not in ("spawn", "place")
                    and not re.search(r"\b" + re.escape(term), hit["name"].casefold())
                    and term != hit["type"].lower()
                    or other_person(hit, term)
                ):
                    continue
                hits.append(_mark_sign(_aimed(hit, aims, shut)))
            if near and (town := world._town_at(near) if hasattr(world, "_town_at") else None):
                _nearest_first(world, hits, town, cell)
            # In an interior, a distant namesake can hide a local fixture that
            # has no interaction name. Keep both choices and prefer live evidence.
            if (
                term not in _GROUPS and term not in ("spawn", "place")
                and hasattr(world, "scenery") and world.area_kind(cell) == "interior"
                and all(h["static"] and h.get("cell") != cell for h in hits)
            ):
                hits[:0] = world.scenery(term, cell, pos, 1)
        if not hits and hasattr(world, "spelled") and (other := world.spelled(term)):
            return _survey(session, f"path to {other}" if path_query else other)
    # Real places and doors before signs, and whoever has that very name before all that is called after them.
    hits.sort(key=lambda hit: (
        hit.get("signpost") is True, "over" in hit,
        not (hit["type"] in ("NPC_", "SPAWN") and str(hit.get("name")).casefold() == term),
        "for_quest" not in hit))
    if not living:
        hits = shelves.rows(session, term, hits, _LIMIT)
    results = []
    for i, hit in enumerate(hits[:_LIMIT]):
        if i == 0:
            if hit.get("getting_there"):
                _choose_exterior_gate(session, hit)
            if hit["type"] != "SCENERY":
                _interior_detour(session, hit, query)
        elif i and hit.get("getting_there") and "_gate_estimate" in hits[0]:
            # Reuse the bounded graph search for other doors and deeper destinations
            # reached through the same crossing. Keep their individual final walks.
            first = hits[0]
            onward = hit.get("onward") or hit
            if (
                onward.get("ref") and onward["ref"] == (first.get("onward") or first).get("ref")
                and (onward is hit or "_walk_after_onward" in hit)
                and world.same_space(hit["getting_there"]["cell"], first["getting_there"]["cell"])
            ):
                total, remaining = first["_gate_estimate"]
                final_leg = hit.get("_walk_after_onward", 0)
                if first.get("_interior_detour") and not P.is_interior(obs):
                    hit["doors"] = hit.get("doors", 0) + 2
                hit.update(getting_there=first["getting_there"], estimated_walk=round(total + final_leg),
                           walk_after_gate=round(remaining + final_leg))
        if (
            hasattr(world, "_by_ref")
            and getattr(session, "nav", None) is not None
            and (hit.get("static") or hit["type"] == "DOOR") and floorroute.apart(session, obs)
        ):
            _floor_route(session, obs, cell, hit, remember=i == 0)
        leg = hit.get("getting_there") or hit
        local = not hit["static"] or leg["cell"] == cell or (world and world.same_space(cell, leg["cell"]))
        point = (
            leg.get("approach")
            or (
                skills.interaction_approach(session, leg.get("ref"), leg["type"], leg.get("pos"))
                if local
                else None
            )
            or leg.get("pos")
        )
        row = {**hit, "i": i, "can_approach": bool(local and point) and not hit.get("no_way")}
        if hasattr(world, "hangs") and world.hangs(leg.get("ref")):
            row["no_way"] = NO_WAY
        elif local and leg["type"] == "DOOR" and (high := skills.overhead(session, obs, leg.get("ref"))):
            row.update(can_approach=False, no_way=high["hint"])
        if row["can_approach"] and (gate := levers.barred(session, point[:3])):
            row.update(can_approach=False, shut_off=f"by the {gate.name}, and no switch for it is known")
        elif seal := told.on_the_way(session, hit):
            row.update(can_approach=False, shut_off=seal)
        elif row["can_approach"] and lava.sunk(session, obs, point):
            row.update(can_approach=False, no_way=lava.SUNK)
        elif row["can_approach"] and floorroute.cut_off(session, obs, point):
            row["no_way"] = NO_WAY
        elif row["can_approach"] and leg["type"] == "DOOR" and _no_path(session, obs, point):
            row["no_way"] = BROKEN
        if leg["type"] == "DOOR":
            if row["can_approach"] and skills.steep_route(session, obs, point[:3]) == []:
                row["can_approach"] = False
                row["_unsafe_descent"] = True
            memory = getattr(getattr(session, "progress", None), "curiosity", None)
            history = getattr(session, "area_history", [])
            row.update(door_context(world, history, leg.get("ref"), memory=memory,
                                    came_by=getattr(session, "came_by", None)))
            if local:
                row.update(_approach_height(pos, leg.get("pos"), point))
        if row["can_approach"]:
            if path_query and i == 0:
                if leg["type"] == "DOOR" and math.dist(pos[:3], point[:3]) <= skills.ARRIVE_DIST:
                    row["path"] = "Door approach within reach. Check the target."
                else:
                    row.update(preview(session, point[:3]))
            if (
                i == 0 and not hit["static"]
                and "route_length" not in row and (crossing := _floor_crossing(session, cell, point))
            ):
                row["possible_crossing"] = crossing
            row["leg_dist"] = round(math.dist(pos[:2], point[:2]))
            row["leg_bearing"] = round(P.bearing_deg(pos, P.yaw_deg_of(obs) or 0, point))
        results.append(row)
    if any(r.get("_unsafe_descent") for r in results):
        results.sort(key=lambda r: bool(r.get("_unsafe_descent")))
    if other := _not_back(obs, results):
        results.remove(other)
        results.insert(0, other)
    for i, row in enumerate(results):
        row["i"] = i
    return results


SAME_PLACE, MUCH_FARTHER = 1500.0, 1.1


def _not_back(obs: dict[str, Any], rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Another way to the same place, about as long, that does not lead back through the door she came by,
    with enemies on her. batch1_knight_043 was sent back to where they came from on the way to Bruma, for a
    way 96 units shorter (AI-819)."""
    first = rows[0] if rows else {}
    walk, goal = first.get("estimated_walk"), first.get("pos")
    if (not first.get("back_to_previous") or not walk or not goal or first["type"] not in ("DOOR", "PLACE")
            or not skills._hostiles(obs, skills.HOSTILE_NEAR)):
        return None
    return next((r for r in rows[1:] if r["type"] in ("DOOR", "PLACE") and not r.get("back_to_previous")
                 and r["can_approach"] and r.get("pos") and math.dist(r["pos"][:2], goal[:2]) <= SAME_PLACE
                 and (r.get("estimated_walk") or math.inf) <= MUCH_FARTHER * walk), None)


def refresh_survey(session: Any, visible: dict) -> None:
    """Carry the query across an exterior boundary or a route leg, never its old options."""
    cell = session.cur.get("cell_id")
    if cell != session.survey_cell:
        first = session.survey[0] if session.survey else {}
        via = first.get("getting_there") or {}
        world = session.world
        if not (cell and hasattr(world, "same_space") and (
            world.same_space(session.survey_cell, cell)
            or (via.get("destination") and world.same_space(via["destination"], cell))
        )):
            session.survey_query = None
            session.survey = []
            return
        session.survey_cell = cell
    session.survey = survey(session, session.survey_query)
    visible["survey_query"] = session.survey_query
    visible["survey"] = compact(session.survey)
    if not session.survey:
        return
    first = session.survey[0]
    gate = first.get("getting_there") or {}
    if not gate.get("ref") or not first["can_approach"] or _discouraged(first):
        return
    # A nearby door can have the same name and destination as a distant exit.
    # Keep this advisory. The driver can take a different route at any point.
    target = visible.get("target") or {}
    step = {"toward": first["name"], "via_ref": gate["ref"]}
    if first.get("_interior_detour"):
        step["crossing"] = (
            "Use the other exit to continue toward the destination." if P.is_interior(session.cur)
            else "Enter, then use a different exit toward the destination."
        )
    if "walk_after_gate" in first:
        step.update(
            estimated_walk=first["estimated_walk"],
            walk_after_gate=first["walk_after_gate"],
            route_distance_units="game units",
        )
    if target.get("ref") == gate["ref"]:
        step["at_gate"] = gate["ref"]
    else:
        step.update(approach={"type": "travel", "option": 0}, distance=first["leg_dist"])
        if target.get("type") == "DOOR" and target.get("ref"):
            step["different_door_targeted"] = target["ref"]
    visible["route_step"] = step


def compact(hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One short destination per option. Keep exact geometry and route data on the harness."""
    out = []
    for hit in hits:
        row = {
            k: hit[k]
            for k in (
                "i",
                "name",
                "type",
                "static",
                "dead",
                "seen",
                "hostile",
                "possible_services",
                "sells",
                "sells_again",
                "has",
                "sleep",
                "last_dialogue",
                "healing_seen",
                "possible_spells",
                "possible_stock",
                "base_value",
                "check",
                "skill",
                "region",
                "prior_crime_warning",
                "mapped_owner",
                "mapped_lock",
                "lockpicks_spent",
                "estimated_walk",
                "doors",
                "effect",
                "restores",
                "proximity_check",
                "linked_trap",
                "distance",
                "cell",
                "connections",
                "leads_to",
                "destination_area",
                "back_to_previous",
                "dead_end",
                "visited",
                "passage",
                "approach_dz",
                "route_length",
                "walk_after_gate",
                "path",
                "possible_one_way_drops",
                "possible_detour",
                "possible_crossing",
                "floor_change_dz",
                "there",
                "shut_off",
                "no_way",
                "note",
            )
            if k in hit
        }
        if hit.get("ref") and not hit["static"]:
            row["ref"] = hit["ref"]
        if hit.get("cell_name") and (
            hit.get("possible_services") or hit.get("skill") or hit.get("mapped_supply") or hit.get("seen")
        ):
            row["cell_name"] = hit["cell_name"]
        if hit["static"] and _is_bed(hit):
            row.pop("path", None)
        elif hit.get("pos"):
            row["pos"] = [round(v) for v in hit["pos"]]
        if hit.get("getting_there"):
            row["via"] = hit["getting_there"]["name"]
            if via_ref := hit["getting_there"].get("ref"):
                row["via_ref"] = via_ref
        if "estimated_walk" in row:
            row["route_distance_units"] = "game units"
        if hit["can_approach"]:
            row.update(dist=hit["leg_dist"], bearing_deg=hit["leg_bearing"])
        else:
            row["no_route"] = True
        out.append(row)
    return out


def _is_bed(hit: dict[str, Any]) -> bool:
    return hit.get("type") == "FURN" and bool(_BED_NAME.search(hit.get("name") or ""))


def _aim_at_bed(session: Any, bed: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """A placement suggests where to look. Only the game can confirm the actual pick."""
    ref = P.fmt_id(P.parse_hex_id(bed.get("ref")))
    obs = session.cur
    start_cell = obs.get("cell_id")
    start_hp = obs.get("hp")
    frames, steps = result["frames"], result["steps"]
    outcome = "arrived_no_target"
    # Furniture origins sit low. Sample a few nearby aim points for the mattress and its edges.
    for offset in (*skills.AIM_OFFSETS, None):
        if obs.get("cell_id") != start_cell:
            outcome = "cell_changed"
            break
        if obs.get("mode") != 1:
            outcome = "menu_opened"
            break
        if str(obs.get("stop_reason", "")).startswith("invalid_sample"):
            outcome = "invalid_sample"
            break
        hp = obs.get("hp")
        if isinstance(hp, (int, float)) and (hp <= 0 or isinstance(start_hp, (int, float)) and hp < start_hp):
            outcome = "hp_drop"
            break
        if skills._hostiles(obs, skills.HOSTILE_NEAR):
            outcome = "hostile_near"
            break
        pos = obs.get("pos")
        yaw, pitch = P.yaw_deg_of(obs), P.pitch_deg_of(obs)
        if not ref or not pos or len(pos) != 3 or yaw is None or pitch is None or skills.swimming(obs):
            break
        if not math.dist(pos, bed["pos"]) <= skills.PICK_DIST:
            break
        target = P.target_of(obs, {})
        if target and target["ref"] == ref and target["type"] == "FURN":
            outcome = "arrived"
            break
        if offset is None:
            break
        yaw_offset, pitch_offset = offset
        distance = math.dist(pos[:2], bed["pos"][:2])
        bearing = P.bearing_deg(pos, yaw, bed["pos"])
        dpitch = skills.aim_pitch_deg(obs, bed, distance) + pitch_offset
        turn = P.compile_action(
            {
                "type": "look",
                "yaw_deg": P.wrap180(bearing + yaw_offset),
                "pitch_deg": max(-60.0, min(60.0, dpitch)),
                "stop_on_target": False,
            },
            session.seq,
        )
        obs = session.step(turn, "aim_bed")
        steps += 1
        frames += int(obs.get("frames_run", 0))
    return {**result, "outcome": outcome, "steps": steps, "frames": frames}


BED_SIDE_RADIUS = 90.0  # AI-341: stand this far from a bed on each side to find an unblocked view
BED_SIDES = 4
BED_BLOCKERS = ("STAT", "TREE", "ACTI", "DOOR")  # solid scenery that can hide a bed from one side


def _bed_blocker(target: dict[str, Any] | None) -> bool:
    """Scenery, or a body lying on the bed, that took the pick meant for the bed."""
    if not target:
        return False
    kind = target.get("type")
    return kind in BED_BLOCKERS or (kind in ("NPC_", "CREA") and target.get("dead") is True)


def _bed_from_sides(session: Any, bed: dict[str, Any], result: dict[str, Any]) -> dict[str, Any]:
    """AI-341: a bedroll inside a tent (or behind a wall) can't be picked from the blocked side. The
    crosshair lands on the tent. Walk to the bed's other sides and aim again from each."""
    blocker = P.target_of(session.cur, {})
    if result.get("outcome") != "arrived_no_target" or not _bed_blocker(blocker):
        return result
    frames, steps = result["frames"], result["steps"]
    centre = bed["pos"]
    tried = 0
    pos = session.cur.get("pos") or centre
    sides = [
        [centre[0] + BED_SIDE_RADIUS * math.cos(2 * math.pi * k / BED_SIDES),
         centre[1] + BED_SIDE_RADIUS * math.sin(2 * math.pi * k / BED_SIDES), centre[2]]
        for k in range(BED_SIDES)
    ]
    # Nearest unvisited sides first; skip the one the player already stands on.
    sides = sorted((s for s in sides if math.dist(s[:2], pos[:2]) > 40.0),
                   key=lambda s: math.dist(s[:2], pos[:2]))
    for side in sides:
        tried += 1
        moved = skills.travel(session, side)
        frames += moved["frames"]
        steps += moved["steps"]
        here = session.cur.get("pos") or side
        if moved["outcome"] != "arrived" and math.dist(here[:2], side[:2]) > 60.0:
            if moved["outcome"] in ("hostile_near", "hp_drop", "danger", "interrupted", "menu_changed"):
                return {**moved, "frames": frames, "steps": steps}
            continue
        aimed = _aim_at_bed(session, bed, {**moved, "frames": 0, "steps": 0})
        frames += aimed["frames"]
        steps += aimed["steps"]
        if aimed["outcome"] != "arrived_no_target":
            return {**aimed, "frames": frames, "steps": steps}
    out = {**result, "frames": frames, "steps": steps, "sides_tried": tried}
    if _bed_blocker(now := P.target_of(session.cur, {})):
        blocker = now
    out["hint"] = (
        f"The {bed.get('name') or 'bed'} is within reach, but something solid ({blocker.get('type')} "
        f"{blocker.get('ref')}: a tent, a wall or a body lying on it) blocks it from every side tried. "
        "Walking to it again will not work. Choose another bed or sleep elsewhere."
    )
    return out


def stand_in(session: Any, obs: dict[str, Any], ref: str | None) -> str | None:
    """The door that stands where this one does in the game data, when this one is not there. A quest can put
    another one in the same frame. While the Imperial City burns, the palace has a second front door, and
    rt_life_45 walked up to the first one eight times, with Martin at its side (AI-710)."""
    rec = getattr(getattr(session, "world", None), "_by_ref", {}).get(P.parse_hex_id(ref)) if ref else None
    near = P.nearby_raw(obs)
    if rec is None or rec.pos is None or not near or any(r["ref"] == ref for r in near) or not (
            session.world.same_space(obs["cell_id"], P.fmt_id(rec.cell))):
        return None
    doors = [(math.dist(r["pos"], rec.pos), r["ref"]) for r in near
             if r.get("type") == "DOOR" and r.get("pos")]
    return min(doors)[1] if doors and min(doors)[0] <= SAME_FRAME else None


def approach(session: Any, hit: dict[str, Any], *, escape: bool = False) -> dict[str, Any]:
    """Only the first leg is actionable. Load doors require a separate activate turn."""
    if not hit["can_approach"]:
        return {"outcome": "no_route", "frames": 0, "steps": 0}
    leg = hit.get("getting_there") or hit
    ref = leg.get("ref")
    if ref and leg["type"] == "DOOR" and not escape and floorroute.apart(session, session.cur) and (
            chain := floorroute.for_target(session, session.cur, leg)):
        # She has left the floor she looked round on. shara_after_044 fell into a pit, and the door that the
        # survey had named was up above: three walks ended at the wall under it (AI-424).
        return {"outcome": "wrong_floor", "frames": 0, "steps": 0, **chain}
    # Both walking paths must yield for the same escape, even when the door is already loaded.
    kwargs = {"escape_from": skills.escape_pursuers(session.cur)} if escape else {}
    if leg["type"] == "DOOR":
        ref = stand_in(session, session.cur, ref) or ref
    if ref and (not hit["static"] or leg["type"] == "DOOR" or leg is not hit and leg["type"] == "ACTI"):
        if any(r["ref"] == ref for r in P.nearby_raw(session.cur)):
            return skills.go_to(session, ref, open_gates=bool(getattr(session, "navigation", None)), **kwargs)
    door = ref if leg["type"] == "DOOR" else None
    point = leg.get("approach") or leg["pos"]
    if leg is hit and hit["type"] == quest_spots.KIND and (near := quest_spots.within(session, ref)):
        kwargs["within"] = min(skills.ARRIVE_DIST, near)
    result = skills.travel(session, point[:3], door=door, **kwargs)
    if leg is not hit and leg["type"] == "ACTI" and result["outcome"] == "arrived" and any(
            r["ref"] == ref for r in P.nearby_raw(session.cur)):  # a switch on the way: face it
        last = skills.go_to(session, ref)
        return {**last, **{k: result[k] + last[k] for k in ("frames", "steps")}}
    if hit["static"] and leg is hit and hit.get("type") == "FURN" and result["outcome"] == "arrived":
        # A stool too: Baurus says to sit down, and shara_after_009 looked for the one beside her nine times.
        aimed = _bed_from_sides(session, hit, _aim_at_bed(session, hit, result))
        if aimed["outcome"] == "arrived_no_target" and "hint" not in aimed and (
                (P.target_of(session.cur, {}) or {}).get("type") == "NPC_"):
            aimed["hint"] = "Somebody is on it. Take another one."
        return aimed
    if (
        leg is hit
        and ref
        and hit.get("type") in P.ITEM_TYPES
        and result["outcome"] == "arrived"
        and not any(r["ref"] == ref for r in P.nearby_raw(session.cur))
    ):
        # AI-255: travel stops by straight-line distance. A loose item (live, or a world-data placement)
        # the game does not list as nearby from here is behind a wall or already gone: not reached.
        return {
            **result,
            "outcome": "not_reachable_here",
            "hint": (
                f"{hit.get('name') or 'The item'} is close in a straight line but the game does not show it "
                "from here: it is behind a wall or in another room, or someone already took it. Walking "
                "closer here will not reach it. Find the doorway into its room, or choose another source."
            ),
        }
    return result
