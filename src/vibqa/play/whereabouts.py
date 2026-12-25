"""Where a person really is, from the last save (AI-383).

The master file only knows where people stand when the game begins. After the siege shara_after_004 looked
for Savlian Matius at his barricade, twice, eight decisions. The save had him in the chapel. A player sees
that on the compass.

The save keeps the place of everybody the game has moved, also far away. A person outdoors whose cell is not
loaded has no cell there, but a note of the world (`ExtraPersistentCell`). Quest people and creatures that
start switched off are in the save with their flags once a quest brings them on.

Newer than any save is what she sees herself. shara_after_006 watched Jauffre leave the chapel by its door,
and was led back to where the save had him, 14 decisions. In 60 sessions 66 people vanished beside a door and
were seen again: 49 came back into the room, 16 were behind that door, and one was somewhere else.
"""

from __future__ import annotations

import math
import struct
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.compare import ess_diff
from vibqa.play import protocol as P

_ACTORS = (50, 51)  # people and creatures in a save
_CREATED, _MOVED, _OTHER_CELL = 0x2, 0xC, 0x80000000
_OFF = 0x820  # switched off or deleted
_HOME_WORLD = 0x11  # ExtraPersistentCell
_DEAD = (1, 2)
_GROUND = 2000.0  # to the nearest point of the path grid
_AT_DOOR = 300.0  # units from a door at which one who vanishes has gone through it
_IN_SIGHT = 3000.0  # outdoors people farther off than this may only have left the loaded area
_JUMP = 600.0  # units in one step: she was moved herself


class Place(NamedTuple):
    cell: int  # a room, or the world outdoors. 0 when the save does not say
    pos: tuple[float, float, float]
    flags: int | None  # of the form, when the save has them
    dead: bool
    door: str = ""  # she saw them go through this one

    @property
    def gone(self) -> bool:
        return bool((self.flags or 0) & _OFF)

    @property
    def brought_on(self) -> bool:
        return self.flags is not None and not self.gone


@lru_cache(maxsize=2)
def _people(path: str, size: int, mtime_ns: int) -> tuple[Any, dict[int, Any]]:
    save = ess_diff.parse_ess(Path(path))
    return save, {rec.form_id: rec for rec in save.change_records if rec.form_type in _ACTORS}


def _place(save: Any, rec: Any) -> Place | None:
    at = 16 if rec.flags & _OTHER_CELL else 0
    if rec.flags & _CREATED or not rec.flags & _MOVED or len(rec.data) < at + 16:
        return None
    raw, *pos = struct.unpack_from("<I3f", rec.data, at)
    cell = ess_diff.resolve_iref(raw, save.form_ids) if raw else 0
    more = ess_diff._parse_world_actor_or_refr(rec, save) or {}
    tail = more.get("actor_tail")
    if not cell:
        cell = next((row[1] for row in more.get("extras") or () if row[0] == _HOME_WORLD), 0)
    return Place(cell, tuple(pos), more.get("form_flags"),
                 isinstance(tail, dict) and tail.get("life_state") in _DEAD)


def read(path: Path | None) -> Callable[[int], Place | None] | None:
    """Asks the save about one reference. None when there is no readable save."""
    try:
        stat = path.stat()
        save, people = _people(str(path), stat.st_size, stat.st_mtime_ns)
    except (AttributeError, OSError, ValueError, IndexError, struct.error):
        return None

    def ask(ref: int) -> Place | None:
        rec = people.get(ref)
        return _place(save, rec) if rec is not None else None

    return ask


def saved(session: Any, path: Path) -> None:
    """The session has a new save, or begins from this one. It knows better than an older sight."""
    session._last_save = (path, _hours(session))
    if left := getattr(session, "_left", None):
        ask = read(path)
        session._left = {ref: at for ref, at in left.items() if not ask or ask(P.parse_hex_id(ref)) is None}


def observe(session: Any, before: dict[str, Any], after: dict[str, Any]) -> None:
    """After each step: who has gone through a door in her sight, and who is back."""
    behind = getattr(getattr(session, "world", None), "behind", None)
    if not behind or any(o.get("mode") != 1 or not o.get("nearby_ok") or not o.get("pos")
                         for o in (before, after)):
        return
    was, now = ({e.get("ref") for e in o.get("nearby") or () if P.FORM_TYPES.get(e.get("ft")) == "NPC_"}
                for o in (before, after))
    left = session.__dict__.setdefault("_left", {})
    for ref in now if left else ():
        left.pop(P.fmt_id(P.parse_hex_id(ref)), None)
    if not was - now or math.dist(before["pos"][:2], after["pos"][:2]) > _JUMP or not (
            session.world.same_space(before.get("cell_id"), after.get("cell_id"))):
        return
    missing = {P.fmt_id(P.parse_hex_id(ref)) for ref in was - now}
    rows = P.nearby_raw(before)
    for person in rows:
        if person["ref"] not in missing or person["dead"] or (
                person["dist"] > _IN_SIGHT and not P.is_interior(before)):
            continue
        near = sorted((gap, r["ref"]) for r in rows if r["type"] == "DOOR"
                      and (gap := math.dist(r["pos"], person["pos"])) <= _AT_DOOR and behind(r["ref"]))
        if near:
            cell, pos = behind(near[0][1])
            left[person["ref"]] = Place(cell, tuple(pos), 0, False, near[0][1])


def left(session: Any, ref: str) -> Place | None:
    """Where this person went before her eyes."""
    return (getattr(session, "_left", None) or {}).get(ref)


def not_here(session: Any, hit: dict[str, Any]) -> bool:
    """Whether the news has someone here whom she would see if they still were."""
    obs = session.cur
    return bool(hit.get("at_save") and obs.get("nearby_ok") and obs.get("pos")
                and session.world.same_space(hit.get("cell"), obs.get("cell_id"))
                and (P.is_interior(obs) or math.dist(obs["pos"][:2], hit["pos"][:2]) <= _IN_SIGHT))


def _hours(session: Any) -> float:
    state = getattr(session, "_stash", None)
    return float(state.get("hours") or 0.0) if isinstance(state, dict) else 0.0


def of(session: Any) -> Callable[[int], Place | None] | None:
    last, seen = getattr(session, "_last_save", None), getattr(session, "_left", None)
    ask = read(last[0]) if last else None
    if not seen:
        return ask
    return lambda ref: seen.get(P.fmt_id(ref)) or (ask(ref) if ask else None)


def label(session: Any, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Say how old the news is, and put people outdoors on the ground: the game keeps no height for them
    while they walk far away from her."""
    last = getattr(session, "_last_save", None)
    for hit in hits:
        if door := hit.pop("left_by", None):
            hit["seen"] = f"you saw them leave through {session.name_of(door, None) or 'a door'}"
            continue
        if not hit.get("at_save") or not last:
            continue
        ago = _hours(session) - last[1]
        hit["seen"] = f"{'dead ' if hit.get('dead') else ''}here at the last save, " + (
            f"{ago:.0f} game hours ago" if ago >= 1.5 else "within the last hour or so")
        if hit.get("worldspace") and hit["pos"][2] == 0:
            world = int(hit["worldspace"], 16)
            grid = getattr(getattr(session, "nav", None), "for_world", lambda _: None)(world)
            near = grid.near(*hit["pos"][:2], _GROUND) if grid else []
            if near:
                hit["pos"] = [*hit["pos"][:2], grid.pts[min(near)[1]][2]]
    return hits
