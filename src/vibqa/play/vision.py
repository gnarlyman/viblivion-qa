"""Developer map queries. Only live references qualify for interaction, never map guesses."""

from __future__ import annotations

import math
import re
from collections.abc import Callable, Container, Iterable, Sequence
from typing import Any

from vibqa.play import (
    afoot,
    fell,
    haunts,
    hazards,
    hearsay,
    housing,
    lava,
    levers,
    locks,
    quest_log,
    quest_spots,
    quest_things,
    quest_uses,
    shelves,
    skills,
    sunken,
    told,
    turning,
    whereabouts,
)
from vibqa.play import protocol as P
from vibqa.play.nav import NoWay, ask, near
from vibqa.play.state.memory import world_memory
from vibqa.play.world import is_road_sign, service_info

_LIMIT = 8
SAME_FRAME = 60.0  # units between two doors that hang in one place, only one of them at a time
HERE = "You are in that place already."
SEARCHED = "you searched it within the last three days. It has not filled again yet"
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
        if actor and obj["dead"] not in (0, 1) or kind == "FLOR" and obj.get("destroyed"):  # picked bare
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
    door = getattr(world, "_by_ref", {}).get(P.parse_hex_id(ref))
    if by_lot := not dest and bool(getattr(door, "leads", ())):
        beyond = world._by_ref.get(world.fallen.get(door.ref))
        if beyond is None:
            return {"passage": ask.BY_CHANCE}
        dest = P.fmt_id(beyond.cell)  # she has been through it, and it stays so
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
    elif by_lot or dest in history or (memory and dest in memory.visited):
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
            if (getattr(session.world, "files", "")
                    and not item.get("leads_to") and not item.get("passage")
                    and (rid := P.parse_hex_id(ref)) and rid < 0xFF000000
                    and rid not in getattr(session.world, "_by_ref", {})):
                item["unreachable"] = True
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
    way = near.path(session, grid, session.cur, point, shut=skills.shut_gates(session))
    if way is None:
        return {"path": near.UNSAFE}
    if not (path := way.points):
        return {"path": "no grid route confirmed"}
    drops = [round(a[2] - b[2]) for a, b in zip(path, path[1:], strict=False) if a[2] - b[2] >= 100]
    sample = [
        path[round(i * (len(path) - 1) / max(1, min(5, len(path)) - 1))] for i in range(min(5, len(path)))
    ]
    return {
        "path": [[round(v) for v in p] for p in sample],
        "route_length": skills.route_length(origin, path, point),
        **({"possible_one_way_drops": drops} if way.drops else {}),
        **({"possible_detour": True} if way.round else {}),
    }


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
    ask.came_by(session)


def no_go(session: Any, obs: dict[str, Any]) -> set[str]:
    """Doors to leave out of a way: a crime to open, or two walks to them from around here have failed."""
    failed = getattr(session, "stuck_targets", None) or {}
    return {*access_warnings(session, obs),
            *(ref for ref in failed if skills.failed_from_here(session, obs, ref) >= 2),
            *levers.doors_off(session), *ask.gave_out(session)}


def way_out(session: Any, obs: dict[str, Any]) -> str | None:
    """The first door on the best way from here to the open air."""
    ask.atlas(session, obs)
    world = getattr(session, "world", None)
    if not hasattr(world, "way_out") or not obs.get("pos"):
        return None
    return world.way_out(obs["cell_id"], obs["pos"], no_go(session, obs))


def _lay_way(session: Any, obs: dict[str, Any], hit: dict[str, Any], *, remember: bool) -> None:
    """Say how one gets to this thing: by which doors, or that there is no way."""
    world, cell = session.world, P.parse_hex_id(str(hit.get("cell") or obs["cell_id"]))
    at = (hit.get("approach") or hit.get("pos") or ())[:3]
    # The place of a room on the map is one of its doors, and any other will do.
    found = ask.way(session, obs, cell, None if hit.get("type") == "CELL" or not at else at)
    if found is None:
        return
    if isinstance(found, NoWay):
        if world.behind_gate(obs["cell_id"]) and (
                world.atlas.place(P.parse_hex_id(obs["cell_id"]), obs["pos"])[1] is not None):
            home = not world.behind_gate(P.fmt_id(cell)) or any(
                world.leads_home(rec) for rec in [world._by_ref.get(P.parse_hex_id(hit.get("ref")))] if rec)
            hit["no_way"] = NO_WAY_BACK if home else NO_WAY
        elif gate := ask.locked_out(session, obs, cell, at or None):
            hit["shut_off"] = levers.shut_by(session, gate)
            levers.lies_behind(session, gate, hit.get("ref"))
        return
    for old in ("getting_there", "door_chain", "_by_doors"):
        hit.pop(old, None)
    if found.steps:
        hit.update(world.told(found, bool(at) or hit.get("type") == "CELL"))
        if ask.apart(session, obs):
            if remember:
                world.atlas.heading = cell, at or None
            if gate := ask.locked_out(session, obs, cell, at or None, found):
                hit["nearer_way"] = f"shut off {levers.shut_by(session, gate)}"
    elif "estimated_walk" in hit or hit.get("type") == "DOOR":
        hit["route_length"] = round(found.walk)


def _best_first(hits: list[dict[str, Any]], indoors: bool = True) -> list[dict[str, Any]]:
    """Of several with one name, those she can get to come first, and indoors of doors to one place the
    nearest on foot. The rest of the list stays as it is."""
    out = list(hits)
    alike: dict[Any, list[int]] = {}
    for i, hit in enumerate(hits):
        alike.setdefault((hit.get("type"), hit.get("name"), hit.get("leads_to")), []).append(i)

    def rank(hit: dict[str, Any]) -> tuple[bool, float]:
        walk = hit.get("route_length", hit.get("estimated_walk", 0.0))
        return bool(hit.get("no_way")), walk if indoors and hit.get("type") == "DOOR" else 0.0

    for places in alike.values():
        for i, hit in zip(places, sorted((hits[i] for i in places), key=rank), strict=True):
            out[i] = hit
    return out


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


def schedule_hint(session: Any, query: str, *most: int) -> dict | None:
    term = query.casefold().strip().removeprefix("path to ").strip()
    if term.startswith("living ") and hasattr(getattr(session, "world", None), "schedule"):
        recent = getattr(session, "saved_journal", None)
        pending = getattr(getattr(session, "quest_updates", None), "pending", None)
        schedule = session.world.schedule(
            term[7:].strip(), session.cur.get("game_hour"), whereabouts.stages(session),
            recent.script_only if recent and not pending else frozenset(), *most,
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


def routine(session: Any, query: str, *most: int) -> list[str] | None:
    """Where someone who is here spends the day. Deetsan would talk once Falcar was gone (onward_try_003), and
    his hours in the basement were only told of a person who could not be found."""
    seen = schedule_hint(session, query, *most)
    return [f"{p['hours']} {p['place']}" + (" (on some days)" if p["conditional"] else "")
            for p in (seen or {}).get("possible_places") or ()] or None


ALL_DAY = 12  # rows of somebody's day, when it is their hours that matter


def day_of(session: Any, name: str) -> dict[str, Any] | None:
    """The same for somebody behind a locked door, and when they come out. shara_after_018 found Velwyn
    Benirus asleep in his room at four, and took three decisions to wait for the morning."""
    seen = schedule_hint(session, f"living {name}", ALL_DAY) or {}
    places = seen.get("possible_places") or ()
    now = [p for p in places if p.get("now")]
    if not now:
        return None
    where = routine(session, f"living {name}", ALL_DAY)
    here, clock = min(now, key=lambda p: bool(p["conditional"])), session.cur.get("game_hour") or 0.0
    until = _leaves(here, [p for p in places if not p["conditional"]], clock)
    if until is None:
        until = _leaves(here, places, clock)
    hint = ("They are there at all hours, so waiting does not bring them out. Find a key, another way in, "
            "or somebody who lets you in.") if until is None else (
        f"They keep to that place until {until}:00 or so. Do something else until then, or use wait_hour "
        f"with until {until}, and look for them again.")
    if open_ := seen.get("doors_unlocked"):
        begins = min((int(span[:2]) for span in open_), key=lambda h: (h - clock) % 24 or 24)
        entry = (f"By the game data they leave their door unlocked {' and '.join(open_)}: use wait_hour with "
                 f"until {begins}, and go in then.")
        hint = entry if until is None else f"{entry} {hint}"
    return {"where": where, "hint": hint}


def _leaves(here: dict[str, Any], places: Sequence[dict[str, Any]], clock: float) -> int | None:
    """The next hour at which these hours have them in another place, or in none. Ranarr-Jo eats and sleeps in
    one house and is out from midnight to four: of a day in parts, the next part can be the same room."""
    def ends(p: dict[str, Any]) -> list[int]:
        return [int(p["hours"][at]) for at in (slice(0, 2), slice(-5, -3)) if p["hours"][at].isdigit()]

    def at(hour: int) -> dict[str, Any] | None:
        spans = [(p, *ends(p)) for p in places if ends(p)]
        return next((p for p, start, end in spans if (hour - start) % 24 < ((end - start) % 24 or 24)),
                    next((p for p in places if not ends(p)), None))

    turns = {hour for p in (here, *places) for hour in ends(p)}
    for hour in sorted(turns, key=lambda h: (h - clock) % 24 or 24):
        then = at(hour)
        if then is None or any(then.get(k) != here.get(k) for k in ("place", "town")):
            return hour
    return None


def who_is_in(session: Any, ref: str) -> str | None:
    """At a locked door: the one she looks for is behind it, and when they come out. Urzara knew the house,
    and waited before it at twelve, at six and at nine for a man who goes out at midnight."""
    row = next(iter(getattr(session, "survey", None) or ()), None) or {}
    if row.get("type") not in ("NPC_", "SPAWN") or row.get("dead") or (
            row.get("getting_there") or {}).get("ref") != ref:
        return None
    day = day_of(session, str(row.get("name") or ""))
    return day and f"{row['name']} is behind it. {'; '.join(day['where'] or ())}. {day['hint']}"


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


def nobody_there(session: Any, query: str) -> str | None:
    """Veyra went from chapel to chapel for two healers whom the war on the chapels had taken from the game.
    The search knew and spoke of scenery. Who is only switched off may still come: a Worm Anchorite was
    called dead, and stood in the cave where the quest had sent Veyra."""
    name = query.strip()
    name = name[7:].strip() if name.casefold().startswith("living ") else name
    if not whereabouts.not_in_world(session, name):
        return None
    if whereabouts.all_dead(session, name):
        return f"{name} is dead. Neither searching nor waiting finds them. Drop what needs them."
    return (f"{name} was not in the world at your last save: not come yet, or gone for good. No search finds "
            "them now. If a step of a quest names them, go to the place it names, at the hour it names, "
            "and look there. If none does, drop what needs them.")


def is_here(session: Any, query: str) -> str:
    """What to say to a search that shows nothing: Mograsha looked for the plane she stood in."""
    here = session.world.place(session.cur["cell_id"]) or ""
    return HERE if here and query.casefold().strip() == here.casefold() else (
        "Nothing by that name is known here.")


def itself(session: Any, query: str) -> bool:
    """Whether she looks for the plane of Oblivion she stands in, and there are doors to try instead. The hits
    by that name are doors of its towers that come out on it again."""
    return P.is_interior(session.cur) is False and is_here(session, query) == HERE and bool(
        ways_instead(session, query))


def ways_instead(session: Any, query: str) -> list[dict[str, Any]]:
    """The exits of a building or cave, for a search there that found nothing.

    Half of 28 such searches were for the way on: "doors deeper into Telepe", "exit to outdoors". In the
    passage under Kvatch shara_after_024 looked for "Castle Gatehouse". Both ladders lead to "Kvatch", and
    she tried to climb the wrong one for thirteen decisions. In a plane of Oblivion the only exit is the gate
    she came by: there it is the doors that she has not been through."""
    term = query.casefold().strip().removeprefix("path to ").strip()
    if not hasattr(session.world, "exits") or term in _GROUPS or (
            term.startswith(("living", "scenery", "spawn", "supplies", "trade goods"))):
        return []
    if not P.is_interior(session.cur):
        from vibqa.play import revisits

        left = afoot.open_ways(session, revisits.region(session)) if ask.apart(session, session.cur) else None
        doors = [name[-8:] for name in (left or {}).get("untried", ())]
        found = [hit for ref in doors for hit in _survey(session, ref) if hit.get("ref") == ref]
        return [{**row, "i": i} for i, row in enumerate(found)]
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
    # A locked door carries the mark with the key in hand as well (`skills.key_held`), and when its lock goes
    # as she uses it.
    return {ref: kind for ref, kind in warned.items()
            if kind != "DOOR" or not (told.opens_by_use(session, ref) or (
                skills.lock_hint(session, obs, ref) or {}).get("carried"))}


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


def _emptied(session: Any) -> set[str]:
    """What she has searched so lately that there is no use in going there again. Urzara looked for a pearl in
    clams, was shown the same eight beds each time, and swam back to one that she had just closed."""
    from vibqa.play import loot, quest_uses

    if not isinstance(book := getattr(session, "_stash", None), dict):
        return set()
    hers = book.get("containers") or {}  # where she keeps her own things
    return {ref for ref in loot.emptied(session) if ref not in hers and not quest_uses.refills(session, ref)}


def _searched_apart(hits: list[dict[str, Any]], emptied: set[str]) -> tuple[list, list]:
    """The rows still worth a walk, and the containers she has just searched, marked as such."""
    known = [hit["type"] == "CONT" and hit.get("ref") in emptied for hit in hits]
    return ([hit for hit, old in zip(hits, known, strict=True) if not old],
            [{**hit, "searched": True, "note": SEARCHED}
             for hit, old in zip(hits, known, strict=True) if old])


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
    if behind := re.search(r"\bdoors? to\s+(.+)", term, re.IGNORECASE):  # wooden or not, by what it leads to
        out.append(behind[1])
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
    ask.atlas(session, session.cur)
    query = housing.meant(session, query)
    if itself(session, query):
        return ways_instead(session, query)
    near = match[1] if (match := _NEAR.search(query)) else ""
    hits = _survey(session, query) or next(
        (hits for other in _rephrased(query) if (hits := _survey(session, other, near))), None) or (
        _by_word(session, query))
    hits = _in_town(session, query, hits)
    hits = shelves.put_away(session, query, hits)
    hits = [{**hit, **_sells_again(session, hit["ref"])} if hit.get("static") and hit.get("ref") else hit
            for hit in hits]
    # The number is the place in the list. shara_after_027 paid for a room, asked for option 5, and was led to
    # two strangers' doors: the beds had been sorted after they were numbered.
    return [{**hit, **turning.note(session, hit.get("ref")), "i": i} for i, hit in enumerate(
        _best_first(_beds(session, hits), P.is_interior(session.cur)))]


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
    "hers": "your own",
    "nobody": "nobody's, free to use",
    "other": "someone else's: a crime",
    "taken": "somebody lies in it or is on the way to it: take another one",
}
TAKEN_HOURS = 8.0  # so long somebody may sleep in it


def bed_taken(session: Any, ref: str) -> None:
    """She used it and no menu came. The game says nothing when a bed has no free place left. In the Anvil
    Fighters Guild batch1_knight_022 went back to such a bed ten times, with five others there (AI-798)."""
    from vibqa.play import loot

    world_memory(session).beds_taken[ref] = loot._hours(session)


def _taken(session: Any, ref: str) -> bool:
    from vibqa.play import loot

    since = world_memory(session).beds_taken.get(ref)
    return since is not None and loot._hours(session) - since < TAKEN_HOURS


def _beds(session: Any, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Whose each bed is, and those of other people last. onward_try_010 rented a room at the Brina Cross Inn,
    stood before its bed, and 17 decisions later had tried every other bed of the house and given up."""
    ask = getattr(getattr(session, "world", None), "bed_rights", None)
    saved = getattr(session, "saved_stats", None)
    if not ask or not saved:
        return hits
    ranks, here = saved.get("faction_ranks") or {}, session.cur.get("cell_id")
    hers = housing.active_beds(session) if any(map(_is_bed, hits)) else ()
    marked = [
        {**hit, "sleep": BED_RIGHTS["taken" if _taken(session, hit["ref"]) else "hers" if (
            hit["ref"] in hers) else ask(hit["ref"], hit.get("cell") or here, ranks)]}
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


def _aimed(hit: dict[str, Any], aims: dict[int, str], shut: Container[int],
           to_come: Container[int] = ()) -> dict[str, Any]:
    """With the quest it belongs to, or with the word that this gate is closed for good or not there yet.

    rt_shara_55 stood 100 m from the gate of Skingrad. The four of other towns were marked as what the quest
    is about, and this one was not, as it was in sight. She took the map to Bruma, to a gate she had closed
    (AI-728)."""
    ref = P.parse_hex_id(hit.get("ref"))
    if ref in shut:
        return {**hit, "over": True, "note": GATE_OVER}
    if title := aims.get(ref):  # its quest may have brought it since the last save
        return {**{k: v for k, v in hit.items() if k != "there"}, "for_quest": title}
    if ref in to_come:
        return {**hit, "over": True, "no_way": quest_spots.TO_COME}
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


def where_it_goes_on(session: Any, term: str) -> list[dict[str, Any]]:
    """Where the quest with this title goes on, or the one that waits for a thing of this name."""
    return (quest_things.bodies(session, term) or quest_spots.rows(session, term)
            or quest_uses.rows(session, term)
            or quest_things.rows(session, term)
            or quest_things.rows(session, quest_things.named(session, term)) or hearsay.rows(session, term)
            or locks.rows(session, term)
            or quest_spots.rows(session, term, quest_spots.aiming) or quest_spots.marks(session, term))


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
    if not living and term and (spots := where_it_goes_on(session, term)):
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
        if len(hits) > 1 and P.is_interior(obs) and (first := way_out(session, obs)):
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
            to_come = quest_spots.doors_to_come(session)
            world.barred = levers.doors_behind(session) | quest_spots.closed_gates(session) | to_come
        hits = _live(session, term)
        # A room can have more corpses than fit on the page. Prioritize surviving
        # matches before truncation and path preview. Hostility is independent.
        if term not in ("loot", "corpse") and (path_query or len(hits) > _LIMIT or term not in _GROUPS):
            hits.sort(key=lambda hit: hit.get("dead") is True)
        if path_query:
            hits = [h for h in hits if not _named_item(h, term)]
        emptied = set() if re.fullmatch("[0-9a-f]{8}", term) else _emptied(session)
        hits, before = _searched_apart(hits, emptied)
        # Nor do the dead keep it from looking: eight bodies here, and not a word of the two alive next door.
        if world and sum(hit.get("dead") is not True for hit in hits) < _LIMIT and term not in (
                "enemy", "corpse", "loot"):
            live = {obj["ref"] for obj in P.nearby_raw(obs)}
            actors = {h["name"].casefold() for h in hits if "dead" in h}
            alive = any(h.get("dead") is False for h in hits)
            # AI-313: a path to a town wants its doors; books and smithing anvils nearer by filled the page.
            town = path_query and hasattr(world, "known_town") and world.known_town(term)
            # nat_01_zh: the Chorrol hammer had already been taken in nat_01_g. Keep live reappearances.
            taken = _taken_refs(session)
            bare = set() if re.fullmatch("[0-9a-f]{8}", term) else whereabouts.picked(session)

            def gone(hit: dict[str, Any]) -> bool:
                return (hit["type"] in _ITEM_TYPES and hit.get("ref") in taken
                        or hit["type"] == "FLOR" and P.parse_hex_id(hit.get("ref")) in bare)

            people = {"where": where} if (where := whereabouts.of(session)) else {}
            aims = quest_spots.aimed_at(session)
            shut = quest_spots.closed_gates(session)
            hits = [_aimed(hit, aims, shut) for hit in hits]
            if aims:
                people["quests"] = aims
            if closed := {*shut, *bare, *getattr(world, "barred", ()), *(
                    ref for ref in map(P.parse_hex_id, emptied) if ref)}:
                people["over"] = closed
            if near:
                people["near"] = near
            # The dead before her take no place from the living: the search finds them once more.
            room = _LIMIT + sum(hit.get("dead") is True for hit in hits)
            mapped = world.search(term, cell, pos, limit=_LIMIT * 40 if town else room, **people)
            if not town and len(mapped) == room and all(gone(hit) for hit in mapped):
                mapped = world.search(term, cell, pos, limit=_LIMIT + len(taken), **people)
            mapped = whereabouts.label(session, mapped)
            if whereabouts.missed(session, mapped):  # then where else? (AI-615)
                people["where"] = whereabouts.of(session)
                mapped = whereabouts.label(session, world.search(
                    term, cell, pos, limit=max(len(mapped), _LIMIT), **people))
            for hit in mapped:
                if gone(hit) or whereabouts.not_here(session, hit) or (
                        hit["type"] == "DOOR" and ask.only_back(session, obs, hit.get("ref"))):
                    continue
                if live & {hit.get("ref"), hit.get("at_save")} or (  # of ten fighters with one name three lay
                        hit["type"] == "SPAWN" and not hit.get("at_save")  # dead near her: where is the next?
                        and hit["name"].casefold() in actors
                        and (alive or world.same_space(cell, hit["cell"]))):
                    continue
                if path_query and _named_item(hit, term) or town and hit["type"] not in ("DOOR", "CELL"):
                    continue
                if len(hits) >= room:
                    break
                if not re.fullmatch("[0-9a-f]{8}", term) and (  # a reference is no name (AI-839)
                    term not in _GROUPS
                    and term not in ("spawn", "place")
                    and not re.search(r"\b" + re.escape(term), hit["name"].casefold())
                    and term != hit["type"].lower()
                    or other_person(hit, term)
                ):
                    continue
                hits.append(_mark_sign(_aimed(hit, aims, shut, to_come)))
            hits.sort(key=lambda hit: hit.get("dead") is True)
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
        hits, again = _searched_apart(hits, emptied)
        hits += before + again
        if not hits and hasattr(world, "spelled") and (other := world.spelled(term)):
            return _survey(session, f"path to {other}" if path_query else other)
        if not hits and not path_query and (title := quest_log.telling_of(session, term)):
            hits = where_it_goes_on(session, title.casefold())
    # Real places and doors before signs, and whoever has that very name before all that is called after them.
    # What a quest has yet to bring comes last: Elara went to an inn for notes that lay in a cave.
    hits.sort(key=lambda hit: (
        hit.get("signpost") is True, "over" in hit,
        not (hit["type"] in ("NPC_", "SPAWN") and str(hit.get("name")).casefold() == term),
        "for_quest" not in hit, not near and "there" in hit))
    if not living:
        hits = shelves.rows(session, term, hits, _LIMIT)
        if world and term not in _GROUPS and not re.fullmatch("[0-9a-f]{8}", term):
            hits = _with_haunts(session, world, cell, term, hits)
    results = laid_out(session, hits[:_LIMIT], path_query)
    if other := _not_back(obs, results):
        results.remove(other)
        results.insert(0, other)
    for i, row in enumerate(results):
        row["i"] = i
    return results


def _with_haunts(session: Any, world: Any, cell: str, term: str,
                 hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """With no living one of this kind in sight: the places where the game puts them, before the dead and
    before what is only called after them. One that stands in this land by its own name comes first."""
    beings = [hit for hit in hits if hit["type"] in ("CREA", "NPC_", "SPAWN") and hit.get("dead") is not True]
    alive = any(not hit["static"] for hit in beings)
    wild = haunts.rows(session, term, _LIMIT // 2, alive)
    if alive or not wild:
        return hits
    first = [hit for hit in beings if world.same_space(cell, hit["cell"])]
    return [*first, *wild, *(hit for hit in hits if hit not in first)]


def laid_out(session: Any, hits: list[dict[str, Any]], path_query: bool = False) -> list[dict[str, Any]]:
    """What was found as options to choose from: numbered, each with the way there or why there is none."""
    obs, world = session.cur, getattr(session, "world", None)
    cell, pos = P.fmt_id(P.parse_hex_id(obs.get("cell_id"))), obs.get("pos")
    results = []
    fell.mark(session, hits)
    for i, hit in enumerate(hits):
        if hit["type"] == "ACTI" and (before := levers.before(session, hit.get("ref"))):
            hit.update(approach=before, note=levers.at_gate(session, hit["ref"]))
        if hit["type"] != "SCENERY":
            _lay_way(session, obs, hit, remember=i == 0)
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
        elif local and (high := skills.no_walk(session, obs, leg.get("ref"), leg.get("pos"))):
            row.update(can_approach=False, no_way=high["hint"])
        if row["can_approach"] and (gate := levers.barred(session, point[:3])):
            row.update(can_approach=False, shut_off=levers.shut_by(session, gate))
            levers.lies_behind(session, gate, hit.get("ref"))
        elif seal := levers.lost(session, hit.get("ref")):
            row.update(can_approach=False, shut_off=seal)
        elif seal := told.on_the_way(session, hit):
            row.update(can_approach=False, shut_off=seal)
        elif row["can_approach"] and lava.sunk(session, obs, point):
            row.update(can_approach=False, no_way=lava.SUNK)
        elif row["can_approach"] and sunken.gone(session, leg.get("ref")):
            row.update(can_approach=False, no_way=sunken.WHY)
        elif row["can_approach"] and ask.cut_off(session, obs, point):
            row["no_way"] = NO_WAY
        if leg["type"] == "DOOR":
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
            row["leg_dist"] = round(math.dist(pos[:2], point[:2]))
            row["leg_bearing"] = round(P.bearing_deg(pos, P.yaw_deg_of(obs) or 0, point))
        results.append(row)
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


def forget_survey(session: Any) -> None:
    """What was looked up is of no more use. The next look asks for nothing."""
    session.survey_query, session.survey, session.survey_cache_key = None, [], None


def refresh_survey(session: Any, visible: dict) -> None:
    """Carry the query across an exterior boundary or a route leg, never its old options."""
    cell = session.cur.get("cell_id")
    cached = getattr(session, "survey", None)
    moved = cell != session.survey_cell
    if moved:
        first = cached[0] if cached else {}
        via = first.get("getting_there") or {}
        world = session.world
        if not (cell and hasattr(world, "same_space") and (
            world.same_space(session.survey_cell, cell)
            or (via.get("destination") and world.same_space(via["destination"], cell))
        )):
            forget_survey(session)
            return
        session.survey_cell = cell
    world = getattr(session, "world", None)
    pos = tuple(int(v // 128) for v in (session.cur.get("pos") or ())[:3])
    revision = getattr(world, "barred_rev", None)
    if revision is None:
        revision = frozenset(getattr(world, "barred", ()) or ())
    # People go their ways by the clock. After a wait the row still had Pyke behind the door he had left.
    key = session.survey_query, cell, pos, revision, int(session.cur.get("game_hour") or 0)
    previous = getattr(session, "survey_cache_key", None)
    # An explicit survey already populated the hits before the first combat tick.
    fresh_hits = (previous is None and cached and not moved
                  and skills._hostiles(session.cur, skills.HOSTILE_NEAR))
    if not fresh_hits and (cached is None or moved or key != previous):
        session.survey = survey(session, session.survey_query)
    session.survey_cache_key = key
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
                "place",
                "danger",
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
                "floor_change_dz",
                "there",
                "shut_off",
                "nearer_way",
                "no_way",
                "searched",
                "note",
                "pulls_left",
                "stands_right",
                "turned_by",
            )
            if k in hit
        }
        if hit.get("ref") and (not hit["static"] or "pulls_left" in hit):  # four handles have one name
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
        why = f"The way is shut off {shut}." if (shut := hit.get("shut_off")) else levers.locked_in(session)
        return {"outcome": "no_route", "frames": 0, "steps": 0, **({"hint": why} if why else {})}
    leg = hit.get("getting_there") or hit
    ref = leg.get("ref")
    if ref and leg["type"] == "DOOR" and not escape and (
            chain := ask.by_doors(session, session.cur, leg)):
        # She has left the floor she looked round on. shara_after_044 fell into a pit, and the door that the
        # survey had named was up above: three walks ended at the wall under it (AI-424).
        return {"outcome": "wrong_floor", "frames": 0, "steps": 0, **chain}
    # Both walking paths must yield for the same escape, even when the door is already loaded.
    kwargs = {"escape_from": skills.escape_pursuers(session.cur)} if escape else {}
    if leg["type"] == "DOOR":
        ref = stand_in(session, session.cur, ref) or ref
    used = leg["type"] == "ACTI" if leg is not hit else bool(hit.get("examine"))  # she has to face it
    if ref and (not hit["static"] or leg["type"] == "DOOR" or used):
        if any(r["ref"] == ref for r in P.nearby_raw(session.cur)):
            return skills.go_to(session, ref, open_gates=bool(getattr(session, "navigation", None)), **kwargs)
    door = ref if leg["type"] == "DOOR" else None
    point = leg.get("approach") or leg["pos"]
    if leg is hit and hit["type"] == quest_spots.KIND and (near := quest_spots.within(session, ref)):
        kwargs["within"] = min(skills.ARRIVE_DIST, near)
    result = skills.travel(session, point[:3], door=door, **kwargs)
    if leg is hit and hit["type"] == quest_spots.KIND and result["outcome"] == "arrived":
        quest_spots.again(session, hit.get("name"))
    if (used or door) and any(r["ref"] == ref for r in P.nearby_raw(session.cur)) and (
            result["outcome"] == "arrived" if used else
            result["outcome"] == "at_door" and skills._target_ref(session.cur) != ref):
        # It was too far away to be there when she set out, and is so by now. Mograsha crossed a plane to a
        # door, stood beside it looking past it, and turned back.
        last = skills.go_to(session, ref, **kwargs)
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
