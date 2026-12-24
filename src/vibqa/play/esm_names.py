"""Display names from the master file (`Oblivion.esm`), for the `nearby` list (spec section 14.2, tier P).

The shim reports form IDs only. This module maps them to the names a player sees on the HUD:

* a base form's `FULL` (doors, NPCs, creatures, containers, activators, items);
* a load door's caption, `<door name> to <place>`, as the HUD shows it under the crosshair
  (`HUDInfoMenu.cpp:291-299`): the place is `TESObjectREFR::GetMapNameForLocation` of the linked door
  (`TESObjectREFR.cpp:5641`): the `FULL` of an interior cell, or for an exterior the map name of the
  region at the linked door's position (`TESWorldSpace.cpp:838-880`), falling back to the exterior
  cell's `FULL`. Where several map regions cover a cell, the highest priority one is taken; the engine
  asks the region list for derived data at the exact point, so on region borders the two can differ.

Only `Oblivion.esm` (load index 00) is indexed. Forms from plugins (index 01 and up) get no name: the
plugin load order is decided by file times at run time and is not read here. The index is built once
(about 270 MB read, under a minute) and cached as JSON next to the session artifacts.
"""

from __future__ import annotations

import json
import math
import struct
import zlib
from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path

# 4: load_doors; 5: door_approach; 6: lock_keys; 7: reciprocal_lock_keys; 8: open_by_default (removed);
# 9: door_rot
INDEX_VERSION = 10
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
_REC = struct.Struct("<4sIII4x")  # type, data size, flags, form ID, (vc info)
_GRP = struct.Struct("<4sI4sI4x")  # "GRUP", size incl. header, label, group type, (stamp)
_COMPRESSED = 0x00040000
# Group types (TES4 format): 0 top, 1 world children, 2/3 interior blocks, 4/5 exterior blocks,
# 6 cell children, 8/9/10 persistent / temporary / visible-distant children, 7 topic children.
_CELL_CHILD_GROUPS = (6, 8, 9, 10)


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
        yield typ, data[i : i + size]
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
    off = start
    while off + _REC.size <= end:
        if buf[off : off + 4] == b"GRUP":
            _, size, label, group = _GRP.unpack_from(buf, off)
            body, next_off = off + _GRP.size, off + size
            if not body <= next_off <= end:
                raise ValueError("Invalid TES4 group size")
            if group == 0 and label in kinds:
                yield from group_records(kinds, buf, body, next_off, flag)
        else:
            kind, size, flags, form_id = _REC.unpack_from(buf, off)
            body = off + _REC.size
            next_off = body + size
            if next_off > end:
                raise ValueError("Invalid TES4 record size")
            if kind in kinds and not flags & 0x20 and flags & flag == flag:  # 0x20: deleted
                yield kind, form_id, _record_data(buf, body, size, flags)
        off = next_off


def build_index(esm_path: Path) -> NameIndex:
    """Walk the master file once. Reads FULL of named base forms, cells and worldspaces, and the XTEL of
    every reference so that load doors can be captioned by their destination."""
    data = Path(esm_path).read_bytes()
    buf = memoryview(data)
    names: dict[str, str] = {}
    cell_names: dict[int, str] = {}
    cell_world: dict[int, int] = {}
    world_names: dict[int, str] = {}
    ref_cell: dict[int, int] = {}
    ref_xtel: dict[int, int] = {}
    lock_keys: dict[str, str] = {}
    key_forms: set[str] = set()
    door_bases: set[int] = set()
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

    def walk(off: int, end: int, world: int | None, cell: int | None) -> None:
        while off + 20 <= end:
            typ = bytes(buf[off : off + 4])
            if typ == b"GRUP":
                _, gsize, label, gtype = _GRP.unpack_from(buf, off)
                gend = off + gsize
                lab = struct.unpack("<I", label)[0]
                if gtype == 0:
                    if label in (b"CELL", b"WRLD", b"REGN", b"QUST") or label in NAMED_TYPES:
                        walk(off + 20, gend, None, None)
                elif gtype == 1:
                    walk(off + 20, gend, lab, None)
                elif gtype in _CELL_CHILD_GROUPS:
                    walk(off + 20, gend, world, lab)
                elif gtype in (2, 3, 4, 5):
                    walk(off + 20, gend, world, None)
                off = gend
                continue
            rtype, size, flags, fid = _REC.unpack_from(buf, off)
            body_off = off + 20
            off = body_off + size
            if rtype == b"QUST":
                rec = _record_data(buf, body_off, size, flags)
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
                rec = _record_data(buf, body_off, size, flags)
                cur_type, cur_prio = -1, 0
                for k, v in _subrecords(rec):
                    if k == b"RDAT" and len(v) >= 6:
                        cur_type, cur_prio = struct.unpack_from("<I", v)[0], v[5]
                    elif k == b"RDMP" and cur_type == 4:
                        name = _zstr(v)
                        if name and (fid not in region_map or cur_prio > region_map[fid][0]):
                            region_map[fid] = (cur_prio, name)
            elif rtype in NAMED_TYPES or rtype in (b"CELL", b"WRLD"):
                rec = _record_data(buf, body_off, size, flags)
                subs = list(_subrecords(rec))
                full = next((_zstr(v) for k, v in subs if k == b"FULL"), "")
                if not flags & 0x20:  # Deleted forms give no advisory evidence.
                    if rtype == b"DOOR":
                        door_bases.add(fid)
                    elif rtype == b"KEYM":
                        key_forms.add(f"{fid:08X}")
                if rtype == b"CELL":
                    if full:
                        cell_names[fid] = full
                    if world is not None:
                        cell_world[fid] = world
                        for k, v in subs:
                            if k == b"XCLC" and len(v) >= 8:
                                gx, gy = struct.unpack_from("<ii", v)
                                cell_grid[(world, gx, gy)] = fid
                            elif k == b"XCLR":
                                cell_regions[fid] = list(struct.unpack_from(f"<{len(v) // 4}I", v))
                elif rtype == b"WRLD":
                    if full:
                        world_names[fid] = full
                elif full:
                    names[f"{fid:08X}"] = full
            elif rtype == b"REFR" and cell is not None:
                rec = _record_data(buf, body_off, size, flags)
                if fid in ref_cell or flags & 0x20:
                    ambiguous_refs.add(fid)
                ref_cell[fid] = cell
                for k, v in _subrecords(rec):
                    if k == b"NAME":
                        if fid in ref_base or len(v) < 4:
                            ambiguous_refs.add(fid)
                        if len(v) >= 4:
                            ref_base[fid] = struct.unpack_from("<I", v)[0]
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

    # Skip the TES4 header record, then walk the top-level groups.
    _, hsize, _, _ = _REC.unpack_from(buf, 0)
    walk(20 + hsize, len(data), None, None)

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

    ref_xtel = {ref: dest for ref, dest in ref_xtel.items() if ref_base.get(ref) != PRISON_MARKER}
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
        load_doors={f"{ref:08X}" for ref in ref_xtel},
        door_approach=approach,
        lock_keys=lock_keys,
        reciprocal_lock_keys=reciprocal_lock_keys,
        door_rot={
            f"{fid:08X}": round(rz, 4)
            for fid, rz in ref_rot.items()
            if ref_base.get(fid) in door_bases and fid not in ambiguous_refs and math.isfinite(rz)
        },
    )


def load_index(esm_path: Path, cache_dir: Path) -> NameIndex:
    """The cached index for this master file (rebuilt when the file's size or time changes)."""
    p = Path(esm_path)
    st = p.stat()
    key = f"{p.name}_{st.st_size}_{int(st.st_mtime)}_v{INDEX_VERSION}"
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
    idx = build_index(p)
    cache.parent.mkdir(parents=True, exist_ok=True)
    tmp = cache.with_suffix(".tmp")
    tmp.write_text(
        json.dumps(
            {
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
        ),
        encoding="utf-8",
    )
    tmp.replace(cache)
    return idx
