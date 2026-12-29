"""Armor and repair hammers lying about that the player may take, from the master file (AI-364).

The user guessed that a Fighters Guild has free steel. The hall in Leyawiin does: cuirass, greaves, boots
and helmet, owned by the guild with no rank asked for, so any member may take them. Shara had fought bandits
in fur for days. Ownership is read from the reference, then from its cell. The live crime warning still
decides."""

from __future__ import annotations

import mmap
import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import kit
from vibqa.play import world as atlas
from vibqa.play.state import StackView

HAMMER = 0x0C
LEAST_ARMOR = 3.0
CITIES = ("Anvil", "Bravil", "Bruma", "Cheydinhal", "Chorrol", "Leyawiin", "Skingrad", "Imperial City")
_TEST = re.compile(r"warehouse|test|clutter|xxx", re.IGNORECASE)  # rooms no door leads to


class Spot(NamedTuple):
    ref: str
    base: str
    cell: int
    room: str  # the cell's name
    city: str | None
    owner: str | None
    rank: int


def load(master: Path) -> list[Spot]:
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


def _word(subs: dict[bytes, bytes], tag: bytes, fmt: str = "<I") -> int | None:
    raw = subs.get(tag, b"")
    return struct.unpack(fmt, raw)[0] if len(raw) == 4 else None


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> list[Spot]:
    armor: set[int] = {HAMMER}
    cells: dict[int, tuple[str, str, int | None, int | None]] = {}
    found: list[tuple[int, int, int, int | None, int | None]] = []
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for _, fid, _ in E.group_records({b"ARMO"}, buf, 0, len(buf)):
                armor.add(fid)
            for kind, flags, ref, world, cell, body, length in atlas._records(buf, 0, len(buf)):
                if kind not in (b"CELL", b"REFR") or flags & 0x20 or world is not None:
                    continue
                subs = dict(E._subrecords(E._record_data(buf, body, length, flags)))
                owner = None if b"XGLB" in subs else _word(subs, b"XOWN")
                rank = _word(subs, b"XRNK", "<i")
                if kind == b"CELL":
                    cells[ref] = (E._zstr(subs.get(b"EDID", b"")), E._zstr(subs.get(b"FULL", b"")),
                                  owner, rank)
                elif not flags & atlas._DISABLED and (base := _word(subs, b"NAME")) in armor:
                    found.append((ref, base, cell, owner, rank))
    out = []
    for ref, base, cell, owner, rank in found:
        if cell not in cells or _TEST.search(cells[cell][0]):
            continue
        edid, name, cell_owner, cell_rank = cells[cell]
        if owner is None:
            owner, rank = cell_owner, cell_rank
        city = next((c for c in CITIES if edid.startswith(c.replace(" ", ""))), None)
        out.append(Spot(f"{ref:08X}", f"{base:08X}", cell, name, city,
                        f"{owner:08X}" if owner else None, rank or 0))
    return out


def allowed(spot: Spot, ranks: dict[str, int]) -> bool:
    """Unowned, or of a guild the player has the rank for. A person's things are never taken."""
    return spot.owner is None or ranks.get(spot.owner, -1) >= spot.rank


def offers(session: Any, limit: int | None = 3) -> list[dict[str, Any]]:
    """Places with heavy armor better than what is worn, or hammers while they are short, best place first."""
    from vibqa.play import loot

    gear, spots = getattr(session, "apparel", None), getattr(session, "free_gear", None)
    if gear is None or not spots:
        return []
    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks") or {}
    pack = loot._Pack(session)
    held = pack.held
    # Nor what was tried and not reached, for good: a thing lying under a shelf stays there. The Bruma hammer
    # does, and nat_01_zj went back to it once its three days were over.
    seen = {*loot.searched(session), *loot.unreached(session)}
    places: dict[tuple[str, str | None], dict[str, Any]] = {}
    # Manual pickups are outside loot.searched. Replay only as far as the chosen save (nat_01_g m129).
    picked = getattr(getattr(session, "progress", None), "picked_loose", ())
    for spot in spots:
        if (spot.ref, spot.base) in picked or spot.ref in seen or not allowed(spot, ranks) or not spot.room:
            continue
        piece = gear.by_id.get(spot.base)
        if piece is None:
            short = pack.hammers < loot.HAMMERS_ENOUGH
            worth, name, mask = (0.5 if short else 0.0), "Repair Hammer", 0
        elif piece.base < LEAST_ARMOR:
            continue  # "Ebony Ceremonial Gauntlets" and the like are for show: armor 1
        else:
            gain = 0.0
            if kit.suits(session, piece) and (record := held.records.resolve(StackView(
                    spot.base, 0, None, 1, False))):
                have = held.best(record)
                gain = held.worth(record) - (have.value if have else 0.0)
            worth, name, mask = (1.0 + gain / 10 if gain > 0 else 0.0), piece.name, piece.mask
        if not worth:
            continue
        # Only a guild hall is a safe pick-up. The unowned "Bravil Wizard's Grotto" is a lair behind the
        # castle: nat_01_u was sent there for a shield at level 1, and met traps on the way.
        where = spot.room, spot.city if spot.owner else None
        row = places.setdefault(where, {"things": {}, "worth": 0.0, "masks": set(),
                                                         "guild": spot.owner is not None})
        if mask and mask in row["masks"]:
            continue
        row["masks"].add(mask) if mask else None
        row["things"][name] = row["things"].get(name, 0) + 1
        row["worth"] += worth
    # A town can be reached at once by fast travel. A ruin has to be fought through, so it needs more to win.
    best = sorted(places.items(), key=lambda kv: -(kv[1]["worth"] * (3.0 if kv[0][1] else 1.0)))
    return [{"place": room, "city": city, "guild": row["guild"],
             "things": [f"{n} {t}" if n > 1 else t for t, n in row["things"].items()]}
            for (room, city), row in best[:limit]]
