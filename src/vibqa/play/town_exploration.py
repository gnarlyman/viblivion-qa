"""Conservative, static public-venue leads for curiosity, never live access claims."""

from __future__ import annotations

import math
import re
from collections import defaultdict
from weakref import WeakKeyDictionary

from vibqa.play import protocol as P
from vibqa.play import skills
from vibqa.play.vision import access_warnings

_INDEX = WeakKeyDictionary()
_SEARCH = WeakKeyDictionary()
_LOCAL_WALK = 6000
_DAY_HOURS = (8, 20)
_CIVIC = re.compile(
    r"(?:\bcastle\b.*\bgreat hall\b|\bchapel of\b|\bgreat chapel\b|\b(?:inn|tavern|lodge|arms|bowl|mare)\b"
    r"|\b(?:fighters|mages)['’]?\s+guild\b|\barena bloodworks\b)", re.I,
)
_PRIVATE = re.compile(
    r"\b(house|home|bedroom|quarters|basement|sanctuary|cave|lair|hideout|prison|test)\b", re.I,
)


def _index(world):
    """Build once per immutable World; subsequent queries inspect only local doors."""
    if world in _INDEX:
        return _INDEX[world]
    public = set()
    for actor in world._providers:
        offers = world.providers.get(P.fmt_id(actor.ref), {}).get("offers", [])
        if any("merchant" in offer.casefold() or offer == "Repair service" for offer in offers):
            public.add(actor.cell)
    dangerous = set(world._by_type.get("CREA", {})) | set(world._by_type.get("LVLC", {}))
    for records in world._by_type.values():
        for cell, rows in records.items():
            if any(P.fmt_id(r.ref) in world.hazards for r in rows):
                dangerous.add(cell)
    venues = defaultdict(list)
    for door in world._by_ref.values():
        arrival = world._by_ref.get(door.link)
        if not arrival or arrival.link != door.ref or door.pos is None or door.approach is None:
            continue
        source, dest = world._cells.get(door.cell), world._cells.get(arrival.cell)
        if not source or source.world is None or not dest or dest.world is not None or not dest.name:
            continue
        is_shop = arrival.cell in public
        is_civic = bool(_CIVIC.search(dest.name))
        if (not is_shop and not is_civic) or arrival.cell in dangerous or _PRIVATE.search(dest.name):
            continue
        # Interior ownership also marks public shops and their contents. Restrict
        # ownership vetoes to the outside entrance, where it suggests an entry restriction.
        if P.fmt_id(door.ref) in world._owners:
            continue
        if door.mapped_lock or arrival.mapped_lock:
            continue
        venues[source.world].append((door, arrival, dest.name, is_shop, is_civic))
    _INDEX[world] = venues
    return venues


def interiors(session, visited: set[str], limit: int = 3, *, offset: int = 0) -> list[dict]:
    """Suggest nearby unvisited venues with reciprocal street doors and mapped commerce.

    Provider placements establish a venue lead only: no NPC target, opening hours,
    current lock state or permission is inferred. Named private rooms and owned
    street entrances are omitted. Interiors need a direct reciprocal street exit.
    """
    world = getattr(session, "world", None)
    obs = getattr(session, "cur", None) or {}
    cell = P.parse_hex_id(obs.get("cell_id"))
    position = obs.get("pos")
    if world is None or limit <= 0 or cell not in world._cells or not position or len(position) < 3:
        return []
    anchors = []
    where = world._cells[cell]
    if where.world is not None:
        anchors.append((where.world, position))
    else:
        for _, door in world._edges.get((False, cell), ()):
            arrival = world._by_ref.get(door.link)
            if arrival and arrival.link == door.ref and arrival.pos is not None:
                outside = world._cells[arrival.cell].world
                if outside is not None:
                    anchors.append((outside, arrival.pos))
    warned = access_warnings(session, obs)
    blocked = set(warned)
    if locked := skills.locked_target(obs):
        blocked.add(locked)
    blocked_cells = {world.door_destination(ref) for ref in blocked}
    hour = obs.get("game_hour")
    daytime = (isinstance(hour, (int, float)) and not isinstance(hour, bool)
               and _DAY_HOURS[0] <= hour < _DAY_HOURS[1])
    choices = {}
    for space, origin in anchors:
        for door, arrival, name, is_shop, _is_civic in _index(world).get(space, ()):
            if not is_shop and not daytime:
                continue
            destination = P.fmt_id(arrival.cell)
            if destination in visited or arrival.cell == cell or destination in blocked_cells:
                continue
            if P.fmt_id(door.ref) in blocked or P.fmt_id(arrival.ref) in blocked:
                continue
            distance = math.dist(origin[:3], door.pos[:3])
            if distance > _LOCAL_WALK:
                continue
            basis = ("mapped commerce and reciprocal street entrance" if is_shop
                     else "mapped daytime civic venue and reciprocal street entrance")
            candidate = (distance, door.ref, name, basis)
            if destination not in choices or candidate < choices[destination]:
                choices[destination] = candidate
    result = []
    for destination, (distance, _, name, basis) in sorted(choices.items(), key=lambda row: (row[1], row[0])):
        # Confirm the exact label is useful in the existing survey/world search.
        queries = _SEARCH.setdefault(world, {})
        key = (cell, name)
        if key not in queries:
            hits = world.search(name, P.fmt_id(cell), position, limit=6)
            queries[key] = {h.get("cell") for h in hits} | {h.get("destination") for h in hits}
        if destination not in queries[key]:
            continue
        if offset:
            offset -= 1
            continue
        result.append({"name": name, "cell": destination, "survey": name,
                       "basis": basis,
                       "access": "unverified", "street_distance": round(distance)})
        if len(result) >= min(limit, 3):
            break
    return result
