"""Where the creatures of a kind live. The game places most of them by a levelled list, "something of the
shore, by her level", and such a place has no name. So no search by name could find it. batch1_good_244 wanted
a living Baliwog, was shown smoked legs in kitchens and the dead round about her 21 times, and gave up. 554
places of the Shivering Isles can bring one.

Of the levelled lists the game takes the entries up to her level: all of them where the list says so, and else
those of the highest level alone. In six sessions 196 of 198 such places had somebody when she came by."""

from __future__ import annotations

import math
import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import bestiary, loot
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

_OFF = 0x800 | E.DELETED  # switched off until a quest wants it
_ALL_LEVELS = 1
SELDOM = 0.1  # a smaller chance than this of the right one is no place to go
NEAR = 1500.0  # units: so near to the place she would see the one that lives there
EMPTY_FOR = 72.0  # hours after which the game puts a new one there
WIDE = 60  # so many of the nearest places are measured on foot
CHOICE = 3  # times as many as are shown: a sure place is worth a longer walk


class Haunts(NamedTuple):
    # the place, its cell, where it is, its list
    spots: tuple[tuple[int, int, tuple[float, float, float], int], ...]
    # whether it takes all levels, the chance that it brings any, and its entries: from which level, and what
    lists: dict[int, tuple[bool, float, tuple[tuple[int, int], ...]]]
    names: dict[int, str]

    def brings(self, which: int, level: int) -> dict[str, float]:
        return _brings(self.names, self.lists, which, level, ())


def _brings(names: dict[int, str], lists: dict, which: int, level: int,
            above: tuple[int, ...]) -> dict[str, float]:
    """By name, how likely this list brings one at this level."""
    if which in names:
        return {names[which]: 1.0} if names[which] else {}
    if which not in lists or which in above:
        return {}
    every, some, entries = lists[which]
    fit = [(at, form) for at, form in entries if at <= level]
    if not every:
        top = max((at for at, _ in fit), default=0)
        fit = [(at, form) for at, form in fit if at == top]
    out: dict[str, float] = {}
    for _, form in fit:
        for name, share in _brings(names, lists, form, level, (*above, which)).items():
            out[name] = out.get(name, 0.0) + some * share / len(fit)
    return out


def load(master: Path, plugins: E.Plugins = None) -> Haunts:
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, _: str) -> Haunts:
    names: dict[int, str] = {}
    lists: dict[int, tuple[bool, float, tuple[tuple[int, int], ...]]] = {}
    for kind, fid, data in E.records(paths, {b"NPC_", b"CREA", b"LVLC"}):
        pairs = list(E._subrecords(data))
        subs = dict(pairs)
        if kind != b"LVLC":
            # A body that was laid there is none of the living.
            laid_out = "Dead" in E._zstr(subs.get(b"EDID", b""))
            names[fid] = "" if laid_out else E._zstr(subs.get(b"FULL", b""))
            continue
        none = (subs.get(b"LVLD") or b"\0")[0]
        every = bool((subs.get(b"LVLF") or b"\0")[0] & _ALL_LEVELS or none & 0x80)  # older lists say it there
        lists[fid] = every, 1.0 - min(none & 0x7F, 100) / 100.0, tuple(
            (struct.unpack_from("<h", raw)[0], E.level_form(raw))
            for tag, raw in pairs if tag == b"LVLO" and len(raw) in (8, 12))
    spots = []
    for _, flags, ref, _, cell, read in E.placed(paths, {b"REFR"}):
        if cell is None or flags & _OFF:
            continue
        subs = dict(E._subrecords(read()))
        base, at = subs.get(b"NAME", b""), subs.get(b"DATA", b"")
        which = struct.unpack("<I", base)[0] if len(base) == 4 else 0
        # With XESP it comes and goes with another thing.
        if which in lists and len(at) >= 12 and b"XESP" not in subs:
            spots.append((ref, cell, struct.unpack_from("<3f", at), which))
    return Haunts(tuple(spots), lists, names)


def _mark(session: Any, haunts: Haunts, alive: bool) -> dict[int, float]:
    """The places that she stood at with none there. They stay empty for some days."""
    empty, obs, world = world_memory(session).empty_haunts, session.cur, session.world
    now, pos = loot._hours(session), obs.get("pos")
    cell = P.fmt_id(P.parse_hex_id(obs.get("cell_id")))
    for ref in [ref for ref, since in empty.items() if not 0 <= now - since < EMPTY_FOR]:
        del empty[ref]
    if not alive and pos:
        empty.update((ref, now) for ref, there, at, _ in haunts.spots
                     if math.dist(at, pos[:3]) <= NEAR and world.same_space(cell, P.fmt_id(there)))
    return empty


def rows(session: Any, term: str, limit: int, alive: bool = False) -> list[dict[str, Any]]:
    """The places nearest to her where one of this kind may live, as results of a search. `alive`: one is in
    sight already."""
    haunts, world, obs = getattr(session, "haunts", None), getattr(session, "world", None), session.cur
    level = bestiary.level_of(session)
    asked = re.compile(rf"\b{re.escape(term.removesuffix('s'))}(?:e?s)?(?!\w)", re.IGNORECASE)
    if not haunts or not hasattr(world, "nearest_spots") or not level or not obs.get("pos"):
        return []
    if not any(asked.search(name) for name in haunts.names.values()):
        return []
    empty = _mark(session, haunts, alive)
    kinds: dict[int, tuple[str, float]] = {}
    for which in {which for *_, which in haunts.spots}:
        found = {name: share for name, share in haunts.brings(which, level).items() if asked.search(name)}
        if (share := sum(found.values())) >= SELDOM:
            kinds[which] = max(found, key=found.get), min(share, 1.0)
    spots = {ref: (ref, cell, at, kinds[which][0]) for ref, cell, at, which in haunts.spots
             if which in kinds and ref not in empty}
    share = {ref: kinds[which][1] for ref, _, _, which in haunts.spots if ref in spots}
    pos = obs["pos"]
    found = world.nearest_spots(
        spots.values(), P.fmt_id(P.parse_hex_id(obs.get("cell_id"))), pos, limit * CHOICE, WIDE)

    def tries(row: tuple[int, dict[str, Any]]) -> float:
        """The walk until she has found one, if every place were as far and as likely as this."""
        ref, hit = row
        return (hit.get("estimated_walk") or math.dist(hit["pos"], pos[:3])) / share[ref]

    return [{**hit, "note": f"One may live here: the game puts a living one there about "
                            f"{round(100 * share[ref])} times in 100."}
            for ref, hit in sorted(found, key=tries)[:limit]]
