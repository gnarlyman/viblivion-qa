"""Display names from the master and active plugins, for the `nearby` list (spec section 14.2, tier P).

The shim reports form IDs only. This module maps them to the names a player sees on the HUD:

* a base form's `FULL` (doors, NPCs, creatures, containers, activators, items);
* a load door's caption, `<door name> to <place>`, as the HUD shows it under the crosshair
  (`HUDInfoMenu.cpp:291-299`): the place is `TESObjectREFR::GetMapNameForLocation` of the linked door
  (`TESObjectREFR.cpp:5641`): the `FULL` of an interior cell, or for an exterior the map name of the
  region at the linked door's position (`TESWorldSpace.cpp:838-880`), falling back to the exterior
  cell's `FULL`. Where several map regions cover a cell, the highest priority one is taken; the engine
  asks the region list for derived data at the exact point, so on region borders the two can differ.

The cached index follows runtime load order. Plugin form IDs are local to their TES4 master lists.
"""

from __future__ import annotations

import hashlib
import json
import math
import mmap
import re
import struct
import zlib
from collections import Counter
from collections.abc import Callable, Container, Iterable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache, partial
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

from vibqa.play.state.catalog import ItemCatalog

# 4: load_doors; 5: door_approach; 6: lock_keys; 7: reciprocal_lock_keys; 8: open_by_default (removed);
# 9: door_rot; 11: load_doors with those that lead somewhere by chance; 12: without the sealed ones;
# 15: with those that a script of an add-on opens
INDEX_VERSION = 15
# Base record types whose FULL a player can see under the crosshair or in a list.
NAMED_TYPES = {
    b"ACTI",
    b"ALCH",
    b"AMMO",
    b"APPA",
    b"ARMO",
    b"BOOK",
    b"CLOT",
    b"CONT",
    b"CREA",
    b"DOOR",
    b"FLOR",
    b"FURN",
    b"INGR",
    b"KEYM",
    b"LIGH",
    b"MISC",
    b"NPC_",
    b"SGST",
    b"SLGM",
    b"WEAP",
}
# The base record of the spot where a released prisoner is put. It is a DOOR and leads into the jail, but it
# cannot be seen or used. shara_after_047 looked for one six times above her at Castle Bruma, and gave the
# quest up. The real door is inside the castle (AI-433). The game has 28 of them.
PRISON_MARKER = 4
NEEDS_KEY = 100  # a lock of this level opens with its key only
CROSSED = 500.0  # units: where one is set down so far from a door is not the spot before it


def lock_state(subs: dict[bytes, bytes]) -> tuple[str, bytes]:
    """Whether a door is "open", has a "lock", or a "dead" one, that wants a key and names none; and the
    name a script would call it by."""
    lock = subs.get(b"XLOC", b"")
    dead = len(lock) >= 8 and lock[0] >= NEEDS_KEY and not any(lock[4:8])
    return "dead" if dead else "lock" if lock else "open", subs.get(b"EDID", b"").strip(b"\0").lower()


def sealed_doors(state: dict[int, tuple[str, bytes]], links: dict[int, int], base_of: Any, scripted: set[int],
                 files: Iterable[Any], folder: Path | None,
                 guild_doors: frozenset[int] | set[int] = frozenset()) -> set[int]:
    """The doors nobody can ever open: the lock is dead, no script speaks of them and no add-on in the folder
    changes them, as the one for the Orrery does. Two doors that lead to each other share one lock. The ghosts
    of Sancre Tor come through such a door, behind a wall of the Catacombs. rt_life_14 aimed at it for five
    minutes: by the map it was the nearest way on (AI-629).

    `guild_doors` belong to a guild that one can join. The game opens such a lock to its members
    (`TESObjectDOOR::Activate`), on both sides of the door: all houses of the Arcane University have one, and
    rt_shara_46, a mage of the Guild, found no way to the Chironasium (AI-687).

    `files`: all active game files. A script of the Knights of the Nine opens the gate of Fort Bulwark."""
    low: list[bytes] = []

    def alone(ref: int) -> bool:
        nonlocal low
        if base_of(ref) in scripted or ref in guild_doors:
            return False
        if name := state[ref][1]:
            low = low or [bytes(data).lower() for data in files]
            own = (b"EDID" + struct.pack("<H", len(name) + 1)).lower() + name + b"\0"
            return all(data.count(name) == data.count(own) for data in low)
        return True

    def pair(ref: int) -> list[int]:
        other = links.get(ref)
        return [ref, other] if other in state and links.get(other) == ref else [ref]

    shut = {ref for ref in state if any(state[r][0] == "dead" for r in pair(ref))
            and state[ref][0] != "lock" and all(map(alone, pair(ref)))}
    for path in folder.glob("*.esp") if shut and folder else ():
        addon = path.read_bytes()
        shut -= {ref for ref in shut
                 if re.search(b"REFR.{8}" + re.escape(struct.pack("<I", ref)), addon, re.S)}
    return shut


def grid_of(coordinates: bytes | None, flags: int) -> tuple[int, int] | None:
    """The square of an outdoor cell. The middle one of 27 worlds is stored without its coordinates. None for
    the cell that holds what is always loaded in the whole land (AI-634)."""
    if coordinates and len(coordinates) >= 8:
        return struct.unpack_from("<ii", coordinates)
    return None if flags & _PERSISTENT else (0, 0)


_PERSISTENT = 0x400
_REC = struct.Struct("<4sIII4x")  # type, data size, flags, form ID, (vc info)
_GRP = struct.Struct("<4sI4sI4x")  # "GRUP", size incl. header, label, group type, (stamp)
_COMPRESSED = 0x00040000
DELETED = 0x20
# Group types (TES4 format): 0 top, 1 world children, 2/3 interior blocks, 4/5 exterior blocks,
# 6 cell children, 8/9/10 persistent / temporary / visible-distant children, 7 topic children.
_CELL_CHILD_GROUPS = (6, 8, 9, 10)
_TOPIC_CHILDREN = 7


@dataclass(slots=True)
class NameIndex:
    """Form ID (uppercase 8-hex) -> name, and load-door ref -> `Door to <place>`."""

    names: dict[str, str] = field(default_factory=dict)
    door_names: dict[str, str] = field(default_factory=dict)
    source: str = ""
    # Quest ID -> {"name": FULL, "logs": {stage: journal text}} (senses v3 journal).
    quests: dict[str, dict] = field(default_factory=dict)
    # Every door reference with a teleport (XTEL), named or not: activating one changes place. A DOOR
    # reference not in here (a gate, a cupboard door) only swings open.
    load_doors: set[str] = field(default_factory=set)
    # Load door -> [x, y, z, rot_z] where the game sets the player down when coming out through the paired
    # door (the pair's XTEL destination): a walkable spot just in front of this door, facing away from it.
    door_approach: dict[str, list[float]] = field(default_factory=dict)
    lock_keys: dict[str, str] = field(default_factory=dict)
    reciprocal_lock_keys: dict[str, str] = field(default_factory=dict)
    # Door reference -> z rotation (radians). A tall door's model can stand well off its pivot
    # along its own axes: the Citadel Hall Door (base 000182E8) is used 60-400 units out on local +x.
    door_rot: dict[str, float] = field(default_factory=dict)

    def name_of(self, ref: str | None, base: str | None) -> str | None:
        for key in (ref, base):
            if key and key in self.door_names:
                return self.door_names[key]
        for key in (ref, base):
            if key and key in self.names:
                return self.names[key]
        return None


def reciprocal_key(index: NameIndex | None, ref: str) -> str | None:
    """Prefer a direct lock key, with a reciprocal-door key as advisory evidence."""
    if index is None:
        return None
    return index.lock_keys.get(ref) or index.reciprocal_lock_keys.get(ref)


def _subrecords(data: bytes) -> Iterator[tuple[bytes, bytes]]:
    for tag, start, end in _fields(data):
        yield tag, data[start:end]


def _fields(data: bytes) -> Iterator[tuple[bytes, int, int]]:
    i, n, big = 0, len(data), None
    while i + 6 <= n:
        typ = data[i : i + 4]
        size = struct.unpack_from("<H", data, i + 4)[0]
        i += 6
        if big is not None:
            size, big = big, None
        if typ == b"XXXX":
            big = struct.unpack_from("<I", data, i)[0]
            i += size
            continue
        yield typ, i, i + size
        i += size


def _zstr(raw: bytes) -> str:
    return raw.split(b"\0", 1)[0].decode("cp1252", errors="replace").strip()


def _record_data(buf: memoryview, off: int, size: int, flags: int) -> bytes:
    body = bytes(buf[off : off + size])
    if flags & _COMPRESSED:
        return zlib.decompress(body[4:])
    return body


def group_records(
    kinds: set[bytes], buf: memoryview, start: int, end: int, flag: int = 0
) -> Iterator[tuple[bytes, int, bytes]]:
    """Read selected top-level TES4 groups, ignoring deleted records. `flag`: only those that have it."""
    for kind, flags, form_id, body, size in _top(kinds, buf, start, end):
        if not flags & DELETED and flags & flag == flag:
            yield kind, form_id, _record_data(buf, body, size, flags)


def _top(kinds: Container[bytes], buf: memoryview, start: int, end: int
         ) -> Iterator[tuple[bytes, int, int, int, int]]:
    """(kind, flags, form, where its data begins, how long it is) of all records in these groups."""
    off = start
    while off + _REC.size <= end:
        if buf[off : off + 4] == b"GRUP":
            _, size, label, group = _GRP.unpack_from(buf, off)
            body, next_off = off + _GRP.size, off + size
            if not body <= next_off <= end:
                raise ValueError("Invalid TES4 group size")
            if group == 0 and label in kinds:
                yield from _top(kinds, buf, body, next_off)
        else:
            kind, size, flags, form_id = _REC.unpack_from(buf, off)
            body = off + _REC.size
            next_off = body + size
            if next_off > end:
                raise ValueError("Invalid TES4 record size")
            if kind in kinds:
                yield kind, flags, form_id, body, size
        off = next_off


_PLACED = {b"REFR", b"ACHR", b"ACRE"}


def sandbox_plugins(data_dir: Path, plugins_file: Path) -> list[Path] | None:
    """Plugins.txt selects files. Match the sandbox's timestamp order and tie break."""
    if not plugins_file.is_file():
        return None
    names = {line.strip().lstrip("*").casefold()
             for line in plugins_file.read_text(encoding="utf-8-sig", errors="replace").splitlines()}
    active = sorted((p for p in data_dir.iterdir() if p.name.casefold() in names
                     and p.suffix.lower() in (".esm", ".esp") and p.is_file()),
                    key=lambda p: p.name.casefold(), reverse=True)
    active.sort(key=lambda p: (p.suffix.lower() != ".esm", p.stat().st_mtime_ns))
    return active


def load_order(master: Path, plugins: Iterable[str | Path] | None) -> tuple[Path, ...]:
    if master.name.casefold() != "oblivion.esm" and plugins is None:
        return (master,)
    return (master, *ItemCatalog.load_order(master.parent, plugins)[1:])


def source(master: Path, plugins: Iterable[str | Path] | None) -> str:
    """What a table made from these active files is kept under."""
    return signature(load_order(Path(master), plugins))


def signature(paths: tuple[Path, ...]) -> str:
    digest = hashlib.sha256()
    for path in paths:
        st = path.stat()
        digest.update(f"{path.resolve()}\0{st.st_size}\0{st.st_mtime_ns}\0".encode())
    return digest.hexdigest()[:24]


def record_offsets(
    buf: memoryview, off: int, end: int, groups: set[bytes],
    world: int | None = None, cell: int | None = None
) -> Iterator:
    """Walk TES4 record groups while retaining the world and cell context of placed records. For an answer
    the last one is its topic."""
    while off + _REC.size <= end:
        if buf[off : off + 4] == b"GRUP":
            _, size, label, group = _GRP.unpack_from(buf, off)
            start, stop = off + _GRP.size, off + size
            if not start <= stop <= end:
                raise ValueError("Invalid ESM group size")
            lab = struct.unpack("<I", label)[0]
            if group == 0 and label in groups:
                yield from record_offsets(buf, start, stop, groups)
            elif group == 1:
                yield from record_offsets(buf, start, stop, groups, world=lab)
            elif group in _CELL_CHILD_GROUPS:
                yield from record_offsets(buf, start, stop, groups, world, lab)
            elif group == _TOPIC_CHILDREN:
                yield from record_offsets(buf, start, stop, groups, cell=lab)
            elif group in (2, 3, 4, 5):
                yield from record_offsets(buf, start, stop, groups, world)
            off = stop
            continue
        kind, size, flags, ref = _REC.unpack_from(buf, off)
        body = off + _REC.size
        off = body + size
        if off > end:
            raise ValueError("Invalid ESM record size")
        if kind in groups or (kind in _PLACED and cell is not None):
            yield kind, flags, ref, world, cell, body, size


def _runtime_id(fid: int, slots: tuple[int, ...]) -> int:
    if not fid:
        return 0
    if fid >> 24 >= len(slots):
        raise ValueError(f"Invalid local TES4 form ID {fid:08X}")
    return slots[fid >> 24] << 24 | (fid & 0xFFFFFF)


_ENCHANTED = {b"ARMO", b"CLOT", b"WEAP", b"BOOK", b"AMMO"}  # ENAM is something else in other kinds
_WITH_EFFECTS = {b"SPEL", b"ENCH", b"ALCH", b"INGR", b"SGST"}  # SCIT begins with the script of an effect


_CONDITIONS = (b"CTDA", b"CTDT")
# The functions of conditions whose first parameter is a form, by the engine's own table of them, and those
# whose second one is. The rest take a number, or four letters as `HasMagicEffect` (214) does.
_ASKS_FORM = frozenset({
    1, 27, 32, 42, 43, 44, 45, 47, 53, 56, 58, 59, 60, 66, 67, 68, 69, 71, 72, 73, 74, 76, 79, 84, 99, 122,
    129, 130, 132, 136, 149, 161, 162, 163, 172, 180, 182, 193, 195, 197, 199, 201, 223, 224, 228, 230, 246,
    278, 280, 288, 310})
_ASKS_TWO = frozenset({60, 230, 280})


def _level_form_offset(entry: bytes) -> int:
    """LVLO normally has a padded level then the form. Short entries can instead pack level, form,
    count without padding. The master also has eight-byte entries with padding and no count."""
    return 2 if len(entry) == 8 and entry[2:4] != b"\0\0" else 4


def level_form(entry: bytes) -> int:
    """The form selected by this leveled-list entry."""
    return struct.unpack_from("<I", entry, _level_form_offset(entry))[0]


def _remap_body(kind: bytes, raw: bytes, slots: tuple[int, ...]) -> bytes:
    """Translate the form-valued fields that are read anywhere, never coordinates or flags."""
    body = bytearray(raw)
    for tag, start, end in _fields(raw):
        size = end - start
        if tag == b"XCLR" and kind == b"CELL":
            offsets = range(start, end - 3, 4)
        elif (kind == b"MGEF" and tag == b"DATA" and size >= 12
              and any(t == b"EDID" and v.startswith(b"Z") for t, v in _subrecords(raw))):
            # Only summon effects use the associated value as the creature to summon.
            offsets = (start + 8,)
        elif tag == b"XLOC" and size >= 8:
            offsets = (start + 4,)
        elif (tag in (b"PLDT", b"PTDT") and size >= 8
              and struct.unpack_from("<i", raw, start)[0] in (0, 1)):
            offsets = (start + 4,)
        elif tag in _CONDITIONS and size >= 20:
            asks = struct.unpack_from("<H", raw, start + 8)[0]
            offsets = (*((start + 12,) if asks in _ASKS_FORM else ()),
                       *((start + 16,) if asks in _ASKS_TWO else ()))
        elif tag == b"LVLO" and size in (8, 12):
            offsets = (start + _level_form_offset(raw[start:end]),)
        elif size >= 4 and (
            tag in (b"XOWN", b"XESP", b"XTEL", b"XCWT", b"PKID", b"SPLO", b"SCRI", b"CNTO",
                    b"XMRC", b"XGLB")
            or (tag == b"NAME" and kind in _PLACED)
            or (tag, kind) in ((b"NAM2", b"WRLD"), (b"WNAM", b"WRLD"), (b"TNAM", b"DOOR"), (b"QSTA", b"QUST"),
                            (b"PGRL", b"PGRD"), (b"PFIG", b"FLOR"))
            or (kind in (b"NPC_", b"CREA") and tag in (b"SNAM", b"INAM"))
            or (kind, tag) in ((b"FACT", b"XNAM"), (b"NPC_", b"RNAM"), (b"CREA", b"ZNAM"))
            or (tag == b"ENAM" and kind in _ENCHANTED)
            or (tag == b"SCIT" and kind in _WITH_EFFECTS)
            or (kind == b"INFO" and tag in (b"QSTI", b"TCLT", b"PNAM"))
        ):
            offsets = (start,)
        else:
            continue
        for offset in offsets:
            fid = struct.unpack_from("<I", raw, offset)[0]
            struct.pack_into("<I", body, offset, _runtime_id(fid, slots))
    return bytes(body)


def _plugins(paths: tuple[Path, ...], groups: Container[bytes]) -> tuple[list[memoryview], dict[int, Any]]:
    """What the files behind the master hold, and the last definition of each form in them."""
    files, found = [], {}
    loaded = {paths[0].name.casefold(): 0}
    for index, path in enumerate(paths[1:], 1):
        buf = memoryview(path.read_bytes())
        files.append(buf)
        kind, size, _, _ = _REC.unpack_from(buf)
        start = _REC.size + size
        if kind != b"TES4" or start > len(buf):
            raise ValueError(f"Invalid TES4 header in {path.name}")
        masters = [_zstr(v).casefold() for tag, v in _subrecords(bytes(buf[_REC.size:start]))
                   if tag == b"MAST"]
        if any(m not in loaded for m in masters):
            raise ValueError(f"Missing or out-of-order master in {path.name}")
        slots = tuple(loaded[m] for m in masters) + (index,)
        for kind, flags, fid, world, cell, off, size in record_offsets(buf, start, len(buf), groups):
            ref = _runtime_id(fid, slots)
            world = _runtime_id(world, slots) if world is not None else None
            cell = _runtime_id(cell, slots) if cell is not None else None
            found[ref] = kind, flags, ref, world, cell, _remap_body(
                kind, _record_data(buf, off, size, flags), slots)
        loaded[path.name.casefold()] = index
    return files, found


# --- The game's data as the active files leave it, for the tables that ask one thing of it ---

# Every kind that a table reads. The form IDs in their fields are translated in `_remap_body`.
_READ = frozenset({
    b"ACTI", b"ALCH", b"AMMO", b"APPA", b"ARMO", b"BOOK", b"CELL", b"CLAS", b"CLOT", b"CONT", b"CREA",
    b"DIAL", b"DOOR", b"ENCH", b"FACT", b"FLOR", b"GMST", b"INFO", b"INGR", b"KEYM", b"LIGH", b"LVLC",
    b"LVLI", b"LVSP", b"MGEF", b"MISC", b"NPC_", b"PACK", b"QUST", b"RACE", b"SCPT", b"SGST", b"SKIL",
    b"SLGM", b"SPEL", b"WEAP", b"WRLD"})
Files = tuple[Path, ...]
Plugins = Iterable[str | Path] | None


def active(master: Path, plugins: Plugins = None) -> tuple[Files, str]:
    """The files to read and what tells them from others: what a table is kept under. Without `plugins` it
    is the master alone, whatever is active on this machine."""
    paths = (Path(master),) if plugins is None else load_order(Path(master), plugins)
    return paths, signature(paths)


@lru_cache(maxsize=2)
def _overlay(paths: Files, signature: str) -> dict[bytes, dict[int, Any]]:
    """What the plugins add and change, by kind. Read once for all tables."""
    out: dict[bytes, dict[int, Any]] = {}
    for ref, row in _plugins(paths, _READ)[1].items():
        out.setdefault(row[0], {})[ref] = row
    return out


@contextmanager
def _mapped(master: Path) -> Iterator[memoryview]:
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            if len(buf) < _REC.size or _REC.unpack_from(buf)[0] != b"TES4":
                raise ValueError("Expected a TES4 master file")
            yield buf


def _changed(paths: Files, kinds: set[bytes]) -> dict[int, Any]:
    if unknown := kinds - _READ - _PLACED:
        raise ValueError(f"form IDs of these kinds are not translated: {sorted(unknown)}")
    rows = _overlay(paths, signature(paths)) if len(paths) > 1 else {}
    return {ref: row for kind in kinds for ref, row in rows.get(kind, {}).items()}


def records(paths: Files, kinds: set[bytes], flag: int = 0) -> Iterator[tuple[bytes, int, bytes]]:
    """(kind, form, data) of the forms of these kinds, each as the last active file has it. The IDs are those
    of the running game. `flag`: only those that have it."""
    changed = _changed(paths, kinds)
    with _mapped(paths[0]) as buf:
        for kind, flags, form, body, size in _top(kinds, buf, 0, len(buf)):
            row = changed.pop(form, None)
            flags = row[1] if row else flags
            if not flags & DELETED and flags & flag == flag:
                yield kind, form, row[5] if row else _record_data(buf, body, size, flags)
    for kind, flags, form, _, _, data in changed.values():
        if not flags & DELETED and flags & flag == flag:
            yield kind, form, data


def placed(paths: Files, kinds: set[bytes]
           ) -> Iterator[tuple[bytes, int, int, int | None, int | None, Callable[[], bytes]]]:
    """(kind, flags, reference, worldspace, cell, how to read it) of the cells and of what stands in them."""
    changed = _changed(paths, kinds)
    with _mapped(paths[0]) as buf:
        for kind, flags, ref, world, cell, body, size in record_offsets(buf, 0, len(buf), {b"CELL", b"WRLD"}):
            if kind not in kinds:
                continue
            if row := changed.pop(ref, None):
                yield *row[:5], partial(bytes, row[5])
            else:
                yield kind, flags, ref, world, cell, partial(_record_data, buf, body, size, flags)
    for row in changed.values():
        yield *row[:5], partial(bytes, row[5])


def standing(paths: Files, bases: Container[int]) -> Iterator[tuple[int, int, int | None, bytes]]:
    """(base, reference, cell, data) of what stands in the world of these things. Only those are read: a
    million others stand there too."""
    changed = _changed(paths, {b"REFR"})
    with _mapped(paths[0]) as buf:
        for kind, flags, ref, _, cell, body, size in record_offsets(buf, 0, len(buf), {b"CELL", b"WRLD"}):
            if kind != b"REFR":
                continue
            if row := changed.pop(ref, None):
                _, flags, _, _, cell, data = row
                base = _base(data, 0)
            else:
                data = _record_data(buf, body, size, flags) if flags & _COMPRESSED else None
                base = _base(buf, body) if data is None else _base(data, 0)
            if base in bases and not flags & DELETED:
                yield base, ref, cell, bytes(buf[body:body + size]) if data is None else data
    for _, flags, ref, _, cell, data in changed.values():
        if (base := _base(data, 0)) in bases and not flags & DELETED:
            yield base, ref, cell, data


def _base(buf: Any, at: int) -> int | None:
    """What a placed thing is one of. Nothing but its own name comes before that."""
    if buf[at:at + 4] == b"EDID":
        at += 6 + struct.unpack_from("<H", buf, at + 4)[0]
    return struct.unpack_from("<I", buf, at + 6)[0] if buf[at:at + 4] == b"NAME" else None


def talk(paths: Files) -> Iterator[tuple[bytes, int, int, bytes]]:
    """(kind, form, topic, data) of every topic, each followed by the answers to it, in the order in which
    the game tries them. A plugin adds answers to a topic of the master, or changes some. The others stay."""
    changed = _changed(paths, {b"DIAL", b"INFO"})
    heads = {ref: row for ref, row in changed.items() if row[0] == b"DIAL"}
    more: dict[int, list[Any]] = {}
    for row in changed.values():
        if row[0] == b"INFO":
            more.setdefault(row[4] or 0, []).append(row)

    def answers(topic: int, said: list[Any]) -> Iterator[tuple[bytes, int, int, bytes]]:
        kept = [row for row in said if row[0] not in changed or changed[row[0]][4] == topic]
        for form, flags, read in _in_order(kept, more.pop(topic, ())):
            if not flags & DELETED:
                yield b"INFO", form, topic, read()

    with _mapped(paths[0]) as buf:
        topic, said = 0, []
        for kind, flags, form, _, about, body, size in record_offsets(
                buf, 0, len(buf), {b"DIAL", b"INFO"}):
            read = partial(_record_data, buf, body, size, flags)
            if kind == b"INFO":
                said.append((form, flags, read))
                topic = about or 0
                continue
            yield from answers(topic, said)
            topic, said = form, []
            if row := heads.pop(form, None):
                flags, read = row[1], partial(bytes, row[5])
            if not flags & DELETED:
                yield kind, form, form, read()
        yield from answers(topic, said)
    for form, row in heads.items():
        if not row[1] & DELETED:
            yield b"DIAL", form, form, row[5]
        yield from answers(form, [])
    for topic in list(more):  # of a topic that no active file has
        yield from answers(topic, [])


def _in_order(rows: list[Any], new: Iterable[Any]) -> list[Any]:
    """Where the game puts the answers of a plugin: after the one that they name, first of their quest when
    they name none, and last or in their old place when they do not say (`TESTopic::InsertInfo`)."""
    for _, flags, form, _, _, data in new:
        row, fields = (form, flags, partial(bytes, data)), dict(_subrecords(data))
        at = next((i for i, other in enumerate(rows) if other[0] == form), None)
        if b"PNAM" not in fields or flags & DELETED:
            rows[slice(at, at + 1) if at is not None else slice(len(rows), None)] = [row]
            continue
        if at is not None:
            del rows[at]
        before = struct.unpack("<I", fields[b"PNAM"])[0]
        after = next((i + 1 for i, other in enumerate(rows) if other[0] == before), None)
        if after is None:
            quest = fields.get(b"QSTI")
            after = next((i for i, other in enumerate(rows)
                          if dict(_subrecords(other[2]())).get(b"QSTI") == quest), len(rows))
        rows.insert(after, row)
    return rows


class IndexRecords:
    """Keep the master as bytes and overlay the last active definition of each form."""

    def __init__(self, paths: tuple[Path, ...], groups: set[bytes]):
        self.master = paths[0].read_bytes()
        self.files: list[Any] = [self.master]
        kind, size, _, _ = _REC.unpack_from(self.master)
        if kind != b"TES4" or _REC.size + size > len(self.master):
            raise ValueError("Expected a TES4 master file")
        self.start = _REC.size + size
        files, self.overrides = _plugins(paths, groups)
        self.files += files

    def select(self, groups: set[bytes]) -> Iterator:
        buf = memoryview(self.master)
        remaining = self.overrides.copy()
        for kind, flags, ref, world, cell, off, size in record_offsets(buf, self.start, len(buf), groups):
            if ref in self.overrides:
                if ref in remaining:
                    yield remaining.pop(ref)
            else:
                yield kind, flags, ref, world, cell, _record_data(buf, off, size, flags)
        for row in remaining.values():
            if row[0] in groups or row[0] in _PLACED and b"CELL" in groups:
                yield row


def build_index(esm_path: Path, plugins: Iterable[str | Path] | None = None) -> NameIndex:
    return _build_index(load_order(Path(esm_path), plugins))


def _build_index(paths: tuple[Path, ...]) -> NameIndex:
    esm_path = paths[0]
    groups = NAMED_TYPES | {b"CELL", b"WRLD", b"REGN", b"QUST"}
    records = IndexRecords(paths, groups)
    actors = {}
    names: dict[str, str] = {}
    cell_names: dict[int, str] = {}
    cell_world: dict[int, int] = {}
    ref_cell: dict[int, int] = {}
    ref_xtel: dict[int, int] = {}
    lock_keys: dict[str, str] = {}
    key_forms: set[str] = set()
    door_bases: set[int] = set()
    scripted: set[int] = set()  # door bases with a script
    lock_states: dict[int, str] = {}
    by_chance: set[int] = set()  # door bases that name several places (TNAM): the game draws one
    ambiguous_refs: set[int] = set()
    xtel_counts: Counter[int] = Counter()
    lock_counts: Counter[int] = Counter()
    ref_xtel_pos: dict[int, tuple[float, float, float, float]] = {}
    ref_base: dict[int, int] = {}
    ref_pos: dict[int, tuple[float, float]] = {}
    ref_rot: dict[int, float] = {}
    cell_grid: dict[tuple[int, int, int], int] = {}  # (world, x, y) -> cell
    cell_regions: dict[int, list[int]] = {}
    region_map: dict[int, tuple[int, str]] = {}  # region -> (priority, map name)
    quests: dict[str, dict] = {}

    for rtype, flags, fid, world, cell, rec in records.select(groups):
        if flags & 0x20:
            continue
        if rtype in (b"ACHR", b"ACRE"):
            base = dict(_subrecords(rec)).get(b"NAME", b"")
            if len(base) == 4:
                actors[fid] = struct.unpack("<I", base)[0]
        elif rtype == b"QUST":
            qname, logs, stage = "", {}, None
            for k, v in _subrecords(rec):
                if k == b"FULL":
                    qname = _zstr(v)
                elif k == b"INDX" and len(v) >= 2:
                    stage = struct.unpack_from("<h", v)[0]
                elif k == b"CNAM" and stage is not None and stage not in logs:
                    logs[stage] = _zstr(v)
            if qname:
                quests[f"{fid:08X}"] = {"name": qname, "logs": {str(k): t for k, t in logs.items()}}
        elif rtype == b"REGN":
            cur_type, cur_prio = -1, 0
            for k, v in _subrecords(rec):
                if k == b"RDAT" and len(v) >= 6:
                    cur_type, cur_prio = struct.unpack_from("<I", v)[0], v[5]
                elif k == b"RDMP" and cur_type == 4:
                    name = _zstr(v)
                    if name and (fid not in region_map or cur_prio > region_map[fid][0]):
                        region_map[fid] = (cur_prio, name)
        elif rtype in NAMED_TYPES or rtype in (b"CELL", b"WRLD"):
            subs = list(_subrecords(rec))
            full = next((_zstr(v) for k, v in subs if k == b"FULL"), "")
            if full:
                names[f"{fid:08X}"] = full
            if rtype == b"DOOR":
                door_bases.add(fid)
                if any(k == b"SCRI" for k, _ in subs):
                    scripted.add(fid)
                if any(k == b"TNAM" for k, _ in subs):
                    by_chance.add(fid)
            elif rtype == b"KEYM":
                key_forms.add(f"{fid:08X}")
            if rtype == b"CELL":
                if full:
                    cell_names[fid] = full
                if world is not None:
                    cell_world[fid] = world
                    at = next((v for k, v in subs if k == b"XCLC"), None)
                    if square := grid_of(at, flags):
                        if at or (world, *square) not in cell_grid:
                            cell_grid[(world, *square)] = fid
                    for k, v in subs:
                        if k == b"XCLR":
                            cell_regions[fid] = list(struct.unpack_from(f"<{len(v) // 4}I", v))
        elif rtype == b"REFR" and cell is not None:
            if fid in ref_cell:
                ambiguous_refs.add(fid)
            ref_cell[fid] = cell
            fields = list(_subrecords(rec))
            lock_states[fid] = lock_state(dict(fields))
            for k, v in fields:
                if k == b"NAME":
                    if fid in ref_base or len(v) < 4:
                        ambiguous_refs.add(fid)
                    if len(v) >= 4:
                        ref_base[fid] = struct.unpack_from("<I", v)[0]
                elif k == b"FULL" and (label := _zstr(v)):
                    names[f"{fid:08X}"] = label
                elif k == b"XLOC":
                    lock_counts[fid] += 1
                    if len(v) >= 8:
                        key_id = struct.unpack_from("<I", v, 4)[0]
                        if key_id:
                            lock_keys[f"{fid:08X}"] = f"{key_id:08X}"
                elif k == b"XTEL":
                    xtel_counts[fid] += 1
                    if len(v) >= 4:
                        ref_xtel[fid] = struct.unpack_from("<I", v)[0]
                    if len(v) >= 28:  # destination ref, x y z, rotation x y z
                        x, y, z, _rx, _ry, rz = struct.unpack_from("<6f", v, 4)
                        ref_xtel_pos[fid] = (x, y, z, rz)
                elif k == b"DATA" and len(v) >= 8:
                    ref_pos[fid] = struct.unpack_from("<ff", v)
                    if len(v) >= 24:
                        ref_rot[fid] = struct.unpack_from("<f", v, 20)[0]

    for ref, base in actors.items():
        if label := names.get(f"{base:08X}"):
            names[f"{ref:08X}"] = label

    def map_name(dest: int) -> str:
        dcell = ref_cell.get(dest)
        if dcell is None:
            return ""
        w = cell_world.get(dcell)
        if w is None:  # interior: the cell's own name
            return cell_names.get(dcell, "")
        pos = ref_pos.get(dest)
        if pos is None:
            return ""
        ext = cell_grid.get((w, math.floor(pos[0] / 4096.0), math.floor(pos[1] / 4096.0)))
        if ext is None:
            return ""
        best = max((region_map[r] for r in cell_regions.get(ext, []) if r in region_map), default=None)
        return best[1] if best else cell_names.get(ext, "")

    sealed = sealed_doors({ref: lock_states[ref] for ref in ref_xtel}, ref_xtel, ref_base.get, scripted,
                          records.files, None)
    ref_xtel = {ref: dest for ref, dest in ref_xtel.items()
                if ref_base.get(ref) != PRISON_MARKER and ref not in sealed}
    door_names: dict[str, str] = {}
    for ref, dest in ref_xtel.items():
        base_name = names.get(f"{ref_base.get(ref, 0):08X}")
        place = map_name(dest)
        if base_name and place:
            door_names[f"{ref:08X}"] = f"{base_name} to {place}"
    approach: dict[str, list[float]] = {}
    for ref, dest in ref_xtel.items():
        back = ref_xtel_pos.get(dest) if ref_xtel.get(dest) == ref else None
        if back is not None:
            approach[f"{ref:08X}"] = [round(v, 3) for v in back]
    # Store only corroborated hints for the unkeyed side. A local XLOC, including a
    # keyless or unreadable one, rules out borrowing the other side's key.
    reciprocal_lock_keys = {}
    for ref, dest in ref_xtel.items():
        if (
            not ref or not dest or ref == dest or ref_xtel.get(dest) != ref
            or ref in ambiguous_refs or dest in ambiguous_refs
            or xtel_counts[ref] != 1 or xtel_counts[dest] != 1
            or ref not in ref_xtel_pos or dest not in ref_xtel_pos
            or ref_base.get(ref) not in door_bases or ref_base.get(dest) not in door_bases
            or lock_counts[ref] or lock_counts[dest] != 1
        ):
            continue
        if (key := lock_keys.get(f"{dest:08X}")) in key_forms:
            reciprocal_lock_keys[f"{ref:08X}"] = key
    return NameIndex(
        names=names,
        door_names=door_names,
        source=str(esm_path),
        quests=quests,
        load_doors={f"{ref:08X}" for ref in ref_xtel} | {
            f"{ref:08X}" for ref, base in ref_base.items() if base in by_chance},
        door_approach=approach,
        lock_keys=lock_keys,
        reciprocal_lock_keys=reciprocal_lock_keys,
        door_rot={
            f"{fid:08X}": round(rz, 4)
            for fid, rz in ref_rot.items()
            if ref_base.get(fid) in door_bases and fid not in ambiguous_refs and math.isfinite(rz)
        },
    )


def load_index(esm_path: Path, cache_dir: Path, plugins: Iterable[str | Path] | None = None) -> NameIndex:
    """Cache separately for each ordered set of active files."""
    paths = load_order(Path(esm_path), plugins)
    key = f"{signature(paths)}_v{INDEX_VERSION}"
    cache = Path(cache_dir) / f"esm_names_{key}.json"
    if cache.is_file():
        doc = json.loads(cache.read_text(encoding="utf-8"))
        return NameIndex(
            names=doc["names"],
            door_names=doc["door_names"],
            source=doc.get("source", ""),
            quests=doc.get("quests", {}),
            load_doors=set(doc.get("load_doors", [])),
            door_approach=doc.get("door_approach", {}),
            lock_keys=doc.get("lock_keys", {}),
            reciprocal_lock_keys=doc.get("reciprocal_lock_keys", {}),
            door_rot=doc.get("door_rot", {}),
        )
    idx = _build_index(paths)
    cache.parent.mkdir(parents=True, exist_ok=True)
    doc = {
        "names": idx.names,
        "door_names": idx.door_names,
        "source": idx.source,
        "quests": idx.quests,
        "load_doors": sorted(idx.load_doors),
        "door_approach": idx.door_approach,
        "lock_keys": idx.lock_keys,
        "reciprocal_lock_keys": idx.reciprocal_lock_keys,
        "door_rot": idx.door_rot,
    }
    # Concurrent sessions may build the same index. Only publish a complete file.
    with TemporaryDirectory(dir=cache.parent) as staging:
        tmp = Path(staging) / cache.name
        tmp.write_text(json.dumps(doc), encoding="utf-8")
        try:
            tmp.replace(cache)
        except PermissionError:
            if not cache.is_file():
                raise
    return idx
