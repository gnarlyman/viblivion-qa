"""Immutable item facts from the Oblivion master. Instance extras live in StackView."""

from __future__ import annotations

import mmap
import struct
import zlib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType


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

    @classmethod
    def load(cls, path: Path) -> ItemCatalog:
        with path.open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
            return cls({r.form_id: r for r in _items(data, 0, len(data))})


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


def _items(data, pos, end, *, grouped=False):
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
                yield from _items(data, start, pos, grouped=True)
        elif tag in _KINDS and not flags & 0x20:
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


def _fields(body):
    fields = {}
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
        elif key in (b"FULL", b"DATA", b"ENIT", b"BMDT", b"ENAM", b"ANAM", b"EDID"):
            # A second FULL can be the name of a scripted effect.
            fields.setdefault(key, body[start:pos])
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
        rating = round(speed * damage, 2)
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
