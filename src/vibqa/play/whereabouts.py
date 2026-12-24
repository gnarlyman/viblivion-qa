"""Where a person really is, from the last save (AI-383).

The master file only knows where people stand when the game begins. After the siege shara_after_004 looked
for Savlian Matius at his barricade, twice, eight decisions. The save had him in the chapel. A player sees
that on the compass.

The save keeps the place of everybody the game has moved, also far away. A person outdoors whose cell is not
loaded has no cell there, but a note of the world (`ExtraPersistentCell`). Quest people who start switched
off are in the save with their flags once a quest brings them on.
"""

from __future__ import annotations

import struct
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.compare import ess_diff

_PERSON = 50  # ACHR in a save
_CREATED, _MOVED, _OTHER_CELL = 0x2, 0xC, 0x80000000
_OFF = 0x820  # switched off or deleted
_HOME_WORLD = 0x11  # ExtraPersistentCell
_DEAD = (1, 2)
_GROUND = 2000.0  # to the nearest point of the path grid


class Place(NamedTuple):
    cell: int  # a room, or the world outdoors. 0 when the save does not say
    pos: tuple[float, float, float]
    flags: int | None  # of the form, when the save has them
    dead: bool

    @property
    def gone(self) -> bool:
        return bool((self.flags or 0) & _OFF)

    @property
    def brought_on(self) -> bool:
        return self.flags is not None and not self.gone


@lru_cache(maxsize=2)
def _people(path: str, size: int, mtime_ns: int) -> tuple[Any, dict[int, Any]]:
    save = ess_diff.parse_ess(Path(path))
    return save, {rec.form_id: rec for rec in save.change_records if rec.form_type == _PERSON}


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
    """The session has a new save, or begins from this one."""
    session._last_save = (path, _hours(session))


def _hours(session: Any) -> float:
    state = getattr(session, "_stash", None)
    return float(state.get("hours") or 0.0) if isinstance(state, dict) else 0.0


def of(session: Any) -> Callable[[int], Place | None] | None:
    last = getattr(session, "_last_save", None)
    return read(last[0]) if last else None


def label(session: Any, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Say how old the news is, and put people outdoors on the ground: the game keeps no height for them
    while they walk far away from her."""
    last = getattr(session, "_last_save", None)
    for hit in hits:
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
