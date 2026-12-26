"""How tall and how long each creature is, from the game's own skeletons (AI-364).

The duel aimed 45 above every creature's feet. An imp hovers: its middle is far above that, and the user saw
the crosshair rest below its toes. The body box (BSBound "BBX") in the creature's skeleton is what the engine
uses: its middle for sight lines, its length for how near a blow must be
(`CombatController::GetDistanceBetweenFacingActors`).
"""

from __future__ import annotations

import mmap
import struct
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import protocol as P

ARCHIVE = "Oblivion - Meshes.bsa"
_BOX = b"\x03\x00\x00\x00BBX"
_PACKED = 0x40000000


PERSON = 17.6  # half the length of a person's box (characters\_male skeleton)
LOOK_UP, LOOK_DOWN = -35.0, 60.0  # an Imp 80 below on a slope and 73 away needs 56 (imp_live_07)
REACH = 128.0  # fCombatDistance, for a weapon of reach 1.0


def of(session: Any, base: Any) -> tuple[float, float] | None:
    """(height of its middle, half its length) for a creature base ID, None for people and the unknown."""
    known = getattr(session, "bodies", None)
    return known.get(P.fmt_id(P.parse_hex_id(base))) if known and base else None


def middle(session: Any, ent: dict[str, Any], default: float) -> float:
    """How far above its reference point to aim at this one."""
    body = of(session, ent.get("base"))
    return body[0] if body else default


def strike(session: Any, arm: float, base: Any) -> float:
    """Feet-to-feet distance at which a blow lands: the weapon's reach and half of both bodies. Measured on
    people: 112 for a dagger (11 hits up to 115, 8 misses from 120), 163 for a longsword (hits up to 168,
    misses from 175)."""
    body = of(session, base)
    return REACH * arm + PERSON + (body[1] if body else PERSON)


CAMERA = 114.6  # units above the feet of a person of height 1. Fitted to 1,512 crosshair hits of an Orc, 1.06


@lru_cache(maxsize=2)
def _heights(master: Path, size: int, mtime_ns: int) -> dict[str, tuple[float, float]]:
    out = {}
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for _, fid, data in E.group_records({b"RACE"}, buf, 0, len(buf)):
                raw = next((raw for tag, raw in E._subrecords(data) if tag == b"DATA"), b"")
                if len(raw) >= 24:
                    out[f"{fid:08X}"] = struct.unpack_from("<2f", raw, 16)
    return out


def eyes(master: Path, race: str | None, sex: str | None) -> float | None:
    """How high above her feet the camera of this character is, or None when that is not known.

    The game looks for what is under the crosshair along a line from there. All aim was taken from 110.
    Shara's eyes are at 121.5. At a strawberry an arm's length away that is 6 degrees: 44 of 1,512 hits
    lay on the line she thought she looked along, and 372 on the real one (AI-550)."""
    try:
        stat = master.stat()
        heights = _heights(master, stat.st_size, stat.st_mtime_ns).get(race or "")
    except (OSError, ValueError, IndexError, struct.error, zlib.error):
        return None
    height = heights[sex == "female"] if heights and sex else 0.0
    return round(CAMERA * height, 1) if 0.5 < height < 2.0 else None


def boxes(archive: Path) -> dict[str, tuple[float, float]]:
    """Mesh folder of each creature skeleton to (height of its middle, half its length)."""
    out: dict[str, tuple[float, float]] = {}
    with archive.open("rb") as f:
        head = struct.unpack("<4s8I", f.read(36))
        if head[0] != b"BSA\x00" or head[1] != 103:
            raise ValueError("expected an Oblivion archive")
        offset, flags, folders, _, _, names_size = head[2:8]
        f.seek(offset)
        counts = [struct.unpack("<QII", f.read(16))[1] for _ in range(folders)]
        files = []
        for count in counts:
            folder = f.read(f.read(1)[0])[:-1].decode("latin1").casefold()
            files += [(folder, *struct.unpack("<QII", f.read(16))[1:]) for _ in range(count)]
        names = f.read(names_size).split(b"\0")
        for (folder, size, at), name in zip(files, names, strict=False):
            if name.lower() != b"skeleton.nif" or "creatures" not in folder:
                continue
            f.seek(at)
            data = f.read(size & (_PACKED - 1))
            if bool(flags & 4) != bool(size & _PACKED):
                data = zlib.decompress(data[4:])
            i = data.find(_BOX)
            if i >= 0:
                box = struct.unpack_from("<6f", data, i + len(_BOX))
                out[folder] = box[2], abs(box[1]) + box[4]
    return out


def load(master: Path) -> dict[str, tuple[float, float]]:
    """Creature base ID to (height of its middle above its feet, half its length), both scaled. Empty without
    a readable mesh archive beside the master: the duel then aims at fixed heights."""
    stat = master.stat()
    try:
        return _load(master, stat.st_size, stat.st_mtime_ns)
    except (OSError, ValueError, IndexError, struct.error, zlib.error):
        return {}


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[str, tuple[float, float]]:
    known = boxes(master.with_name(ARCHIVE))
    out = {}
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for _, fid, data in E.group_records({b"CREA"}, buf, 0, len(buf)):
                folder, scale = None, 1.0
                for tag, raw in E._subrecords(data):
                    if tag == b"MODL":
                        folder = "meshes\\" + E._zstr(raw).casefold().rpartition("\\")[0]
                    elif tag == b"BNAM" and len(raw) == 4:
                        scale = struct.unpack("<f", raw)[0]
                if folder in known and 0.05 < scale < 20.0:
                    middle, length = known[folder]
                    out[f"{fid:08X}"] = round(middle * scale, 1), round(length * scale, 1)
    return out
