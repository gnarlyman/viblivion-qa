"""What the game has switched off is not in the way any more.

The map of a place (`solid`) shows it as it was made. Over the stairs below the pillar of Vahtacen lie three
boxes that nobody sees, so that nobody jumps in there, and the script of the pillar takes them away once it is
open. The stairs lay open before Brienne, and every walk to the door at their foot went off to a hidden one at
the other end of the ruin.

A save marks each such thing. So the map leaves out what the last one has as switched off, and a place with a
door that no path leads to has its floors looked at again without those things. Did one of them lie on the way
there, then the script that took it off has opened the rest of it too: the stairs themselves are a part of the
pillar that moves, and the map has them shut.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

import numpy as np

from vibqa.play import floorroute, solid
from vibqa.play.nav import rooms
from vibqa.play.state.memory import UNREAD, world_memory

NOTHING: frozenset[int] = frozenset()


@dataclass(slots=True)
class Cleared:
    whole: solid.Placed
    refs: np.ndarray  # which thing each row of it is
    off: frozenset[int] = NOTHING  # by the last save
    out: np.ndarray | None = None  # the rows of those
    now: solid.Placed | None = None
    looked: dict[int, frozenset[int]] = field(default_factory=dict)  # room: by which save
    laid: dict[int, frozenset[int]] = field(default_factory=dict)  # and without which things


def _known(session: Any) -> Cleared | None:
    """None without the files of the game, or as long as nothing is switched off."""
    memory = world_memory(session)
    off = getattr(getattr(session, "saved_journal", None), "off", None) or NOTHING
    if not (off or memory.cleared) or (whole := _whole(session)) is None:
        return None
    kept: Cleared | None = memory.cleared
    if kept is None:
        kept = memory.cleared = Cleared(whole, solid.refs(session.master, session.cache, session.plugins))
    if kept.off is not off:
        kept.off = off
        out = np.flatnonzero(np.isin(kept.refs, np.fromiter(off, np.int64, len(off))))
        if kept.out is None or not np.array_equal(out, kept.out):
            kept.out, kept.now = out, solid.without(whole, out)
            memory.ground_map = memory.lava_map = None
            memory.edge_looks.clear()
    return kept


def _whole(session: Any) -> solid.Placed | None:
    """Read when it is needed first: most walks never ask."""
    memory = world_memory(session)
    if memory.solid is UNREAD:
        master, cache = getattr(session, "master", None), getattr(session, "cache", None)
        try:
            memory.solid = solid.load(master, cache, session.plugins) if master and cache else None
        except (OSError, ValueError, KeyError):
            memory.solid = None
    return memory.solid


def body(session: Any, ref: int) -> np.ndarray | None:
    """The solid faces of this thing where the game has placed it. None when nothing is known of them."""
    if (whole := _whole(session)) is None:
        return None
    memory = world_memory(session)
    if memory.solid_refs is None:
        memory.solid_refs = memory.cleared.refs if memory.cleared else solid.refs(
            session.master, session.cache, session.plugins)
    rows = np.flatnonzero(memory.solid_refs == ref)
    faces = solid.body(whole, int(rows[0])) if len(rows) else ()
    return faces if len(faces) else None


def standing(session: Any) -> solid.Placed | None:
    """What stands where, as it is now."""
    known = _known(session)
    return known.now if known else _whole(session)


def lay(session: Any, cell: int) -> None:
    """Look for ways in this room that what has gone from it left free. Once for each such change."""
    if (known := _known(session)) is None or known.looked.get(cell) is known.off:
        return
    known.looked[cell] = known.off
    first, last = np.searchsorted(known.whole.keys[:, 0], [cell, cell + 1])
    gone = known.off.intersection(known.refs[first:last].tolist())
    if (grid := session.nav.for_cell(cell)) is None or not grid.pts or gone == known.laid.get(cell, NOTHING):
        return
    known.laid[cell] = gone
    doors = floorroute._doors_by_cell(session.world).get(cell, ())
    fronts = list(dict.fromkeys(p for p in map(floorroute._front, doors) if p))
    if all((part := floorroute.part_at(grid, p)) is not None and part >= 0 for p in fronts):
        return
    room = rooms.lay_out(known.now, cell, [tuple(p) for p in grid.pts], floorroute._whole(grid), fronts)
    if room is None or not room.ways:
        return
    found = [[*row[:4], row[4] and rooms.leads(known.whole, cell, row)] for row in room.ways]
    session.levers = rooms.add(session.nav, session.levers, {cell: room._replace(ways=found)})
    if atlas := getattr(session.world, "atlas", None):
        atlas.walk_on(session.nav, atlas.tables)
