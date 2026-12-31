"""Immutable master and DLC item facts. Instance extras live in StackView."""

from __future__ import annotations

import mmap
import os
import struct
import zlib
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from .snapshot import StackView

SPEED_COUNTS = 0.2  # how much of a weapon's speed shows in a fight, as a power of it


def blow_rate(damage: float, speed: float) -> float:
    """How much harm a weapon does over a fight, for comparing. A dagger swings half as fast again as a sword,
    but whoever fights with a guard waits for an opening: over 4 hours of blows in the six careers the damage
    a second went with the 0.2th power of the speed. It counted in full, so batch1_knight held a Mehrunes'
    Razor without charge (13.6 a second) for days, with Duskfang (17.5) in the pack."""
    return round(damage * speed ** SPEED_COUNTS, 1)


@dataclass(frozen=True, slots=True)
class ItemRecord:
    form_id: str
    name: str
    form_type: str
    weight: float = 0
    gold_value: int = 0
    rating: float = 0
    slot: str = ""
    skill: str = ""
    quest_item: bool = False
    ghost_capable: bool = False
    enchanted: bool = False
    max_charge: int = 0
    max_health: int = 0
    kind: str = ""
    ignores_resistance: bool = False


@dataclass(frozen=True, slots=True)
class ItemCatalog:
    records: Mapping[str, ItemRecord]

    def __post_init__(self):
        object.__setattr__(self, "records", MappingProxyType(dict(self.records)))

    def get(self, form_id: str) -> ItemRecord | None:
        return self.records.get(form_id.upper())

    def resolve(self, stack: StackView) -> ItemRecord | None:
        """Only the runtime type establishes what a save-local form represents."""
        if stack.form.startswith("FF") and stack.form_type == 40:
            return ItemRecord(stack.form, "", "ALCH", kind="potion")
        return self.get(stack.form)

    @classmethod
    def load(cls, path: Path) -> ItemCatalog:
        with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
            return cls({r.form_id: r for r in _items(data, 0, len(data))})

    @classmethod
    def load_data_dir(cls, data_dir: Path, plugins: Iterable[str | Path] | None = None) -> ItemCatalog:
        """Read official items. An explicit plugin sequence is in runtime load order."""
        paths = cls.load_order(data_dir, plugins)
        records = dict(cls.load(paths[0]).records)
        slots = {paths[0].name.casefold(): 0}
        for index, path in enumerate(paths[1:], 1):
            name = path.name.casefold()
            if name in _OFFICIAL:
                with (
                    path.open("rb") as stream,
                    mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data,
                ):
                    if len(data) < _HEADER.size or data[:4] != b"TES4":
                        raise ValueError(f"Missing TES4 header in {name}")
                    end = _HEADER.size + _HEADER.unpack_from(data)[1]
                    if end > len(data):
                        raise ValueError(f"Truncated TES4 header in {name}")
                    masters = [
                        v.rstrip(b"\0").decode("cp1252").casefold()
                        for k, v in _subrecords(data[_HEADER.size : end])
                        if k == b"MAST"
                    ]
                    if any(m not in slots for m in masters):
                        raise ValueError(f"Missing or out-of-order master in {name}")
                    # Local slots enumerate this file's MASTs, followed by the file itself.
                    remap = tuple(slots[m] for m in masters) + (index,)
                    for item in _items(data, end, len(data), remap=remap, records=records):
                        records[item.form_id] = item
            # Other active plugins still occupy a runtime slot.
            slots[name] = index
        return cls(records)

    @staticmethod
    def load_order(data_dir: Path, plugins: Iterable[str | Path] | None = None) -> tuple[Path, ...]:
        files = {
            p.name.casefold(): p
            for p in data_dir.iterdir()
            if p.suffix.casefold() in (".esm", ".esp") and p.is_file()
        }
        master = files.get("oblivion.esm", data_dir / "Oblivion.esm")
        if plugins is None:
            active = data_dir / "Plugins.txt"
            if (
                not active.is_file()
                and data_dir.parent.name.casefold() == "oblivion"
                and os.getenv("LOCALAPPDATA")
            ):
                active = Path(os.environ["LOCALAPPDATA"]) / "Oblivion" / "Plugins.txt"
            enabled = _OFFICIAL
            if active.is_file():
                lines = active.read_text(encoding="utf-8-sig", errors="replace").splitlines()
                enabled = {line.strip().lstrip("*").casefold() for line in lines}
            # Plugins.txt determines membership. TES4 sorts by file time. Reverse name
            # ties reproduce the archived SpellTomes / MehrunesRazor order.
            names = sorted((enabled & files.keys()) - {"oblivion.esm"}, reverse=True)
            names.sort(key=lambda n: (files[n].suffix.lower() != ".esm", files[n].stat().st_mtime_ns))
        else:
            names = list(dict.fromkeys(Path(p).name.casefold() for p in plugins))
            names = [n for n in names if n != "oblivion.esm"]
        if len(names) >= 255 or any(n not in files for n in names):
            raise ValueError("Invalid or missing plugin in load order")
        return (master, *(files[n] for n in names))


_OFFICIAL = frozenset(
    {
        "knights.esp",
        "dlcbattlehorncastle.esp",
        "dlcfrostcrag.esp",
        "dlchorsearmor.esp",
        "dlcmehrunesrazor.esp",
        "dlcorrery.esp",
        "dlcshiveringisles.esp",
        "dlcspelltomes.esp",
        "dlcthievesden.esp",
        "dlcvilelair.esp",
    }
)


_KINDS = {
    b"WEAP": "weapon",
    b"ARMO": "armor",
    b"CLOT": "clothing",
    b"MISC": "misc",
    b"KEYM": "key",
    b"SLGM": "soul_gem",
    b"BOOK": "book",
    b"INGR": "ingredient",
    b"ALCH": "potion",
    b"AMMO": "ammo",
    b"APPA": "apparatus",
    b"SGST": "sigil_stone",
    b"LIGH": "light",
}
_SPECIAL = {0xA: "lockpick", 0xC: "hammer", 0xF: "gold", 0x193: "azuras_star"}
_SLOTS = (
    "head",
    "hair",
    "torso",
    "legs",
    "hands",
    "feet",
    "right_ring",
    "left_ring",
    "neck",
    "weapon",
    "back",
    "side",
    "quiver",
    "shield",
    "torch",
    "tail",
)
_WEAPONS = ("Blade", "Blade", "Blunt", "Blunt", "Staff", "Marksman")
_HEADER = struct.Struct("<4sIII4x")
_SUB = struct.Struct("<4sH")


def _items(data, pos, end, *, grouped=False, remap=None, records=None):
    while pos < end:
        if end - pos < _HEADER.size:
            raise ValueError("Truncated TES4 record header")
        tag, size, flags, fid = _HEADER.unpack_from(data, pos)
        start = pos + _HEADER.size
        pos = (pos if tag == b"GRUP" else start) + size
        if not start <= pos <= end:
            raise ValueError("Invalid TES4 record size")
        if tag == b"GRUP":
            # Only top-level item groups. Never walk the world/cell trees.
            if not grouped and flags.to_bytes(4, "little") in _KINDS and fid == 0:
                yield from _items(data, start, pos, grouped=True, remap=remap, records=records)
        elif tag in _KINDS:
            if remap is not None:
                if fid >> 24 >= len(remap):
                    raise ValueError("Unknown master index in TES4 item")
                fid = (remap[fid >> 24] << 24) | (fid & 0xFFFFFF)
            if flags & 0x20:
                if records is not None:
                    records.pop(f"{fid:08X}", None)
                continue
            body = data[start:pos]
            if flags & 0x40000:
                expected = int.from_bytes(body[:4], "little")
                if not 0 < expected <= 16 * 1024 * 1024:
                    raise ValueError("Invalid TES4 item size")
                decoder = zlib.decompressobj()
                try:
                    body = decoder.decompress(body[4:], expected + 1)
                except zlib.error as exc:
                    raise ValueError("Invalid compressed TES4 item") from exc
                if not decoder.eof or len(body) != expected:
                    raise ValueError("Truncated compressed TES4 item")
            yield _decode(tag, fid, flags, _fields(body))


def _subrecords(body):
    pos = 0
    extended = None
    while pos < len(body):
        if len(body) - pos < _SUB.size:
            raise ValueError("Truncated TES4 item field")
        key, size = _SUB.unpack_from(body, pos)
        start = pos + _SUB.size
        pos = start + (size if extended is None else extended)
        extended = None
        if pos > len(body):
            raise ValueError("Invalid TES4 item field size")
        if key == b"XXXX":
            if size != 4:
                raise ValueError("Invalid extended field length")
            extended = int.from_bytes(body[start:pos], "little")
        else:
            yield key, body[start:pos]


def _fields(body):
    fields = {}
    for key, payload in _subrecords(body):
        if key in (b"FULL", b"DATA", b"ENIT", b"BMDT", b"ENAM", b"ANAM", b"EDID"):
            # A second FULL can be the name of a scripted effect.
            fields.setdefault(key, payload)
    return fields


def _decode(tag, fid, flags, fields):
    name = fields.get(b"FULL", fields.get(b"EDID", b"")).split(b"\0")[0].decode("cp1252", "replace")
    raw = fields.get(b"DATA", b"")
    kind = _SPECIAL.get(fid, _KINDS[tag])
    enchanted = bool(int.from_bytes(fields.get(b"ENAM", b""), "little"))
    charge = int.from_bytes(fields.get(b"ANAM", b""), "little") if tag == b"WEAP" else 0
    value = health = 0
    weight = rating = 0.0
    slot = skill = ""
    bypass = False
    if tag == b"WEAP" and len(raw) >= 30:
        subtype, speed, _, bits, value, health, weight, damage = struct.unpack_from("<IffIIIfH", raw)
        skill = _WEAPONS[subtype] if subtype < len(_WEAPONS) else ""
        slot = "melee" if subtype < 4 else skill
        bypass = bool(bits & 1)
        rating = blow_rate(damage, speed)
    elif tag == b"ARMO" and len(raw) >= 14:
        armor, value, health, weight = struct.unpack_from("<HIIf", raw)
        rating = armor / 100
    elif tag in (b"CLOT", b"MISC", b"KEYM", b"SLGM") and len(raw) >= 8:
        value, weight = struct.unpack_from("<If", raw)
    elif tag == b"BOOK" and len(raw) >= 10:
        kind = "scroll" if raw[0] & 1 else "book"
        value, weight = struct.unpack_from("<If", raw, 2)
    elif tag in (b"INGR", b"ALCH") and len(raw) >= 4:
        (weight,) = struct.unpack_from("<f", raw)
        value = int.from_bytes(fields.get(b"ENIT", b"")[:4], "little")
    elif tag == b"AMMO" and len(raw) >= 18:
        value, weight, rating = struct.unpack_from("<IfH", raw, 8)
    elif tag == b"APPA" and len(raw) >= 13:
        value, weight, rating = struct.unpack_from("<Iff", raw, 1)
        skill = "Alchemy"
        slot = f"apparatus_{raw[0]}"
    elif tag == b"SGST" and len(raw) >= 9:
        value, weight = struct.unpack_from("<If", raw, 1)
    elif tag == b"LIGH" and len(raw) >= 24:
        value, weight = struct.unpack_from("<If", raw, len(raw) - 8)
    if tag in (b"ARMO", b"CLOT"):
        mask = int.from_bytes(fields.get(b"BMDT", b""), "little")
        slot = "+".join(label for i, label in enumerate(_SLOTS) if mask & (1 << i))
        if tag == b"ARMO":
            skill = "Heavy Armor" if mask & 0x800000 else "Light Armor"
    return ItemRecord(
        form_id=f"{fid:08X}",
        name=name,
        form_type=tag.decode("ascii"),
        kind=kind,
        weight=weight,
        gold_value=value,
        rating=rating,
        slot=slot,
        skill=skill,
        quest_item=bool(flags & 0x400),
        enchanted=enchanted,
        ghost_capable=tag == b"WEAP" and (bypass or enchanted),
        ignores_resistance=bypass,
        max_health=health,
        max_charge=charge,
    )
