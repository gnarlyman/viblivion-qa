"""Read-only leads for exploring named wilderness sites from the world atlas."""

import math
import re
from typing import Any

from vibqa.play import protocol, vision
from vibqa.play import world as atlas

_WILDERNESS = (True, atlas._OPEN_WORLDSPACE)
_TRAVEL_LIMIT = 12 * atlas._CELL_SIZE
_ENTRY_RADIUS = 1600
_RECENT_RECORDS = 256
_SITE_KIND = re.compile(r"\b(?:caverns?|caves?|forts?|mines?|ruins?|tombs?)\b")


def _recent_cells(session) -> set[int]:
    history = set(getattr(session, "area_history", ()))
    for turn in getattr(session, "turns", ())[-_RECENT_RECORDS:]:
        history.update((turn.get(key) or {}).get("cell_id") for key in ("before", "after"))
    return {cell for raw in history if (cell := protocol.parse_hex_id(raw)) is not None}


def _wilderness_landings(world, cell, pos, blocked):
    """Where one comes out into the open land from here, and after how long a walk."""
    can = world.atlas.can
    reach = world.atlas.reach(cell, pos, can._replace(shut=can.shut | blocked))
    return [(stand.at, stand.walk) for stand in reach.stands(_WILDERNESS, [_TRAVEL_LIMIT])]


def _landmark(world, door, room, name) -> bool:
    # Tie the entrance to its own nearby landmark, even when many doors load the same room.
    # An otherwise unnamed class of landmark needs connected rooms as evidence of an explorable site.
    key = atlas._words(name)
    if not any(
        marker.kind == "PLACE" and world._space(marker.cell) == _WILDERNESS and marker.pos is not None
        and math.dist(marker.pos[:2], door.pos[:2]) <= 2 * atlas._CELL_SIZE
        for marker in world._map_points.get(key, ())
    ):
        return False
    return bool(_SITE_KIND.search(key)) or any(
        not destination[0] and world._by_ref[passage.link].link == passage.ref
        for destination, passage in world._edges.get((False, room), ())
    )


def query(session: Any) -> dict:
    """Return up to three mapped destinations. The player chooses whether to investigate."""
    world = getattr(session, "world", None)
    obs = getattr(session, "cur", None) or {}
    cell = protocol.parse_hex_id(obs.get("cell_id"))
    pos = obs.get("pos")
    if not isinstance(world, atlas.World) or cell not in world._cells or not pos or len(pos) < 3:
        return {}

    blocked = {
        protocol.parse_hex_id(ref) for ref, kind in vision.access_warnings(session, obs).items()
        if kind == "DOOR"
    }
    target = obs.get("target") or {}
    if target.get("lock_prompt") or protocol.fmt_id(protocol.parse_hex_id(target.get("ref"))) and any(
        str(line).strip().casefold() in protocol.LOCK_PROMPTS for line in obs.get("hud") or ()
    ):
        blocked.add(protocol.parse_hex_id(target.get("ref")))
    landings = _wilderness_landings(world, cell, pos, blocked)
    if not landings:
        return {}

    land = world.atlas.walks(_WILDERNESS)
    visited = _recent_cells(session) | {cell}
    best = {}
    for destination, door in world._edges.get(_WILDERNESS, ()):
        exterior, room = destination
        landing = world._by_ref[door.link]
        if exterior or room in visited or door.ref in blocked or landing.link != door.ref:
            continue
        if door.pos is None or landing.pos is None:
            continue
        point = door.approach or door.pos
        near = [(start, walk) for start, walk in landings
                if walk + math.dist(start[:3], point[:3]) <= _TRAVEL_LIMIT]
        distance = min((walk + land.between(start, point) for start, walk in near), default=math.inf)
        if not math.isfinite(distance) or distance > _TRAVEL_LIMIT:
            continue

        creatures = [
            spawn for kind in ("CREA", "LVLC") for spawn in world._by_type.get(kind, {}).get(room, ())
            if spawn.pos is not None
        ]
        containers = world._by_type.get("CONT", {}).get(room, ())
        name = world._cell_name(room)
        if not creatures or not containers or not _landmark(world, door, room, name):
            continue

        entry = landing.approach or landing.pos
        near = sum(math.dist(entry[:3], spawn.pos) <= _ENTRY_RADIUS for spawn in creatures)
        # Prefer a shorter outing, with a penalty for clustered mapped spawns at the entrance.
        order = (distance + near * atlas._CELL_SIZE, distance, door.ref)
        key = atlas._words(name)
        if key not in best or order < best[key][0]:
            best[key] = order, {
                "place": name,
                "estimated_walk_to_entrance": round(distance),
                "mapped_spawns_near_entry": near,
                "mapped_containers_in_entry_cell": len(containers),
                "survey": f"path to {world._name(door)}",
            }
            if leads := world.lock_leads(room):
                best[key][1].update(mapped_lock_leads=len(leads), survey_inside="locks")

    if not best:
        return {}
    return {
        "outings": [row for _, row in sorted(best.values())[:3]],
        "distance_units": "game units",
        "near_entry_radius": _ENTRY_RADIUS,
        "source": "Mapped doors and placements. Distances follow the mapped paths. "
                  "Verify live access, threats and salvage at the site.",
    }
