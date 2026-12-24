"""Where armed people wait: bandits and marauders by room, from the master file (AI-364).

They are placed as leveled lists, which the world index leaves out. So "the nearest place with enemies" was a
troll cave and a locked ruin while Shara needed a shield, which bandits carry."""

from __future__ import annotations

import math
import mmap
import struct
from collections import Counter
from functools import cache, lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play import world as atlas

KINDS = ("Marauder", "Bandit")  # marauders wear heavy armor, bandits mostly light
_ACTORS = {b"NPC_", b"CREA", b"LVLC"}
RUTHLESS = 50  # aggression in the master file: 100 for people from a spawn list, 5 for townspeople and guards
_PIT = "SpikePit"  # nat_01_r spent 40 decisions falling into the one in Hrotanda Vale


def load(master: Path) -> dict[int, Counter]:
    """Cell to how many placed spawns can be each of KINDS. A place with a spike pit is left out."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[int, Counter]:
    names: dict[int, str] = {}
    lists: dict[int, list[int]] = {}
    placed: list[tuple[int, int]] = []
    pits: set[int] = set()
    deadly: set[int] = set()
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records(_ACTORS | {b"ACTI"}, buf, 0, len(buf)):
                pairs = list(E._subrecords(data))
                subs = dict(pairs)
                if kind == b"ACTI":
                    if _PIT in E._zstr(subs.get(b"EDID", b"")):
                        pits.add(fid)
                    continue
                names[fid] = f"{E._zstr(subs.get(b'EDID', b''))} {E._zstr(subs.get(b'FULL', b''))}"
                if kind == b"LVLC":
                    lists[fid] = [struct.unpack_from("<I", raw, 4)[0]
                                  for tag, raw in pairs if tag == b"LVLO" and len(raw) == 12]
            for kind, flags, _, _, cell, body, length in atlas._records(buf, 0, len(buf)):
                # A leveled spawn is an ordinary reference (REFR) to its list, a named one an ACHR.
                if kind in atlas._PLACED_TYPES and not flags & (atlas._DISABLED | 0x20):
                    base = dict(E._subrecords(E._record_data(buf, body, length, flags))).get(b"NAME", b"")
                    fid = struct.unpack("<I", base)[0] if len(base) == 4 else 0
                    if fid in names:
                        placed.append((cell, fid))
                    elif fid in pits:
                        deadly.add(cell)

    @cache
    def kinds(ref: int) -> frozenset[str]:
        found = {k for k in KINDS if k in names.get(ref, "") and "Dead" not in names.get(ref, "")}
        seen, queue = {ref}, list(lists.get(ref, ()))
        while queue:
            child = queue.pop()
            if child not in seen:
                seen.add(child)
                found |= {k for k in KINDS if k in names.get(child, "")}
                queue += lists.get(child, ())
        return frozenset(found)

    out: dict[int, Counter] = {}
    for cell, base in placed:
        if cell not in deadly and (found := kinds(base)):
            out.setdefault(cell, Counter()).update(found)
    return out


def enemies(master: Path) -> frozenset[str]:
    """People who attack on sight: those the game spawns from its lists of bandits, necromancers and such."""
    stat = master.stat()
    return _enemies(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _enemies(master: Path, size: int, mtime_ns: int) -> frozenset[str]:
    listed: set[int] = set()
    fierce: set[int] = set()
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records({b"NPC_", b"LVLC"}, buf, 0, len(buf)):
                for tag, raw in E._subrecords(data):
                    if kind == b"LVLC" and tag == b"LVLO" and len(raw) == 12:
                        listed.add(struct.unpack_from("<I", raw, 4)[0])
                    elif kind == b"NPC_" and tag == b"AIDT" and raw and raw[0] >= RUTHLESS:
                        fierce.add(fid)
    return frozenset(P.fmt_id(fid) for fid in listed & fierce)


def mark(session: Any, obs: dict[str, Any] | None) -> None:
    """The game calls someone hostile only once they have noticed the player. Two characters walked into
    Telepe, read "hostile: false" beside its two bandits, or nothing at 2,500 units, and left again."""
    known = getattr(session, "enemies", None)
    for row in (obs or {}).get("nearby") or () if known else ():
        if (not row.get("dead") and not row.get("hostile") and not row.get("away")
                and P.fmt_id(P.parse_hex_id(row.get("base"))) in known):
            row["unaware"] = 1


def alive(session: Any) -> list[dict[str, Any]]:
    """The living enemies of this place, the nearest first."""
    return [r for r in P.nearby_raw(session.cur) if r["type"] == "NPC_" and not r["dead"]
            and (r["unaware"] or r["hostile"])]


def nearest(world: Any, rooms: dict[int, Counter], pos: list[float], *, skip: set[int] = frozenset(),
            limit: int = 3) -> list[dict[str, Any]]:
    """The closest lairs with a door to the open world, from a point in it. `skip` leaves rooms out."""
    from vibqa.play.outings import _WILDERNESS

    best: dict[str, tuple[float, dict[str, Any]]] = {}
    for (exterior, room), door in world._edges.get(_WILDERNESS, ()):
        if exterior or room in skip or room not in rooms or door.pos is None:
            continue
        name, far = world._cell_name(room), math.dist(pos[:2], door.pos[:2])
        if name and (name not in best or far < best[name][0]):
            best[name] = far, {"place": name, "room": room, "distance": round(far),
                               "foes": dict(rooms[room]), "survey": f"path to {world._name(door)}"}
    return [row for _, row in sorted(best.values(), key=lambda b: b[0])[:limit]]
