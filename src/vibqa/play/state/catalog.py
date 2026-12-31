"""Immutable master and DLC item facts. Instance extras live in StackView."""

from __future__ import annotations

import math
import mmap
import os
import struct
import zlib
from collections.abc import Collection, Iterable, Mapping
from dataclasses import dataclass, replace
from pathlib import Path
from types import MappingProxyType

from .snapshot import StackView

SPEED_COUNTS = 0.2  # how much of a weapon's speed shows in a fight, as a power of it
_DAMAGE_CODES = frozenset({b"FIDG", b"FRDG", b"SHDG", b"DGHE", b"ABHE"})
_UTILITY_CODES = frozenset({
    b"TURN", b"PARA", b"STRP", b"SEFF", b"DIAR", b"DIWE", b"SLNC",
    b"DRHE", b"DRSP", b"DRFA", b"DGFA", b"DGSP", b"DGAT",
    b"DEMO", b"FRNZ", b"CALM", b"BRDN",
    b"WKFI", b"WKFR", b"WKSH", b"WKMA", b"WKPO", b"WKDI",
    b"ABSP", b"ABFA",
})
_HOSTILE_FLAG = 0x1
_ENIT = struct.Struct("<3I")
_EFIT = struct.Struct("<4s5I")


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
    enchant_cost: int = 0
    enchant_damage: float = 0.0
    enchant_utility: bool = False
    damage: float = 0.0
    speed: float = 1.0


def current_charge(
    stack: StackView,
    record: ItemRecord | None,
    dull_weapons: Collection[str] = (),
) -> float:
    """Live enchantment charge remaining on a stack, treating dull weapons as empty."""
    if stack.form in dull_weapons:
        return 0.0
    if stack.charge is not None:
        return max(0.0, float(stack.charge))
    return float(record.max_charge) if record is not None and record.max_charge else 0.0


def strikes_left(
    stack: StackView,
    record: ItemRecord | None,
    dull_weapons: Collection[str] = (),
) -> float:
    """Full enchantment strikes remaining on a stack (`math.inf` when unenchanted or cost unknown)."""
    if record is None or not (record.enchanted and record.enchant_cost > 0):
        return math.inf
    charge = current_charge(stack, record, dull_weapons)
    return 0 if charge <= 0 else int(charge // record.enchant_cost)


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
            items: list[tuple[ItemRecord, str]] = []
            enchants: dict[str, tuple[int, list[tuple[bytes, int, int, int]]]] = {}
            hostile_codes: set[bytes] = set()
            for kind, value in _scan(data, 0, len(data)):
                if kind == "item":
                    items.append(value)
                elif kind == "ench":
                    fid, cost, effects = value
                    enchants[fid] = (cost, effects)
                elif kind == "mgef":
                    hostile_codes.add(value)
            return cls(_attach_enchants(items, enchants, hostile_codes))

    @classmethod
    def load_data_dir(cls, data_dir: Path, plugins: Iterable[str | Path] | None = None) -> ItemCatalog:
        """Read official items. An explicit plugin sequence is in runtime load order."""
        paths = cls.load_order(data_dir, plugins)
        if len(paths) == 1:
            return cls.load(paths[0])
        records: dict[str, ItemRecord] = {}
        weap_ench: dict[str, str] = {}
        enchants: dict[str, tuple[int, list[tuple[bytes, int, int, int]]]] = {}
        hostile_codes: set[bytes] = set()
        with paths[0].open("rb") as stream, mmap.mmap(stream.fileno(), 0, access=mmap.ACCESS_READ) as data:
            for kind, value in _scan(data, 0, len(data)):
                if kind == "item":
                    rec, enam = value
                    records[rec.form_id] = rec
                    if enam:
                        weap_ench[rec.form_id] = enam
                elif kind == "ench":
                    fid, cost, effects = value
                    enchants[fid] = (cost, effects)
                elif kind == "mgef":
                    hostile_codes.add(value)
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
                    for kind, value in _scan(data, end, len(data), remap=remap, records=records,
                                             weap_ench=weap_ench, enchants=enchants):
                        if kind == "item":
                            rec, enam = value
                            records[rec.form_id] = rec
                            if enam:
                                weap_ench[rec.form_id] = enam
                            else:
                                weap_ench.pop(rec.form_id, None)
                        elif kind == "ench":
                            fid, cost, effects = value
                            enchants[fid] = (cost, effects)
                        elif kind == "mgef":
                            hostile_codes.add(value)
            # Other active plugins still occupy a runtime slot.
            slots[name] = index
        return cls(_attach_enchants(((rec, weap_ench.get(rec.form_id, "")) for rec in records.values()),
                                    enchants, hostile_codes))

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


_SCAN_GROUPS = frozenset(_KINDS) | {b"ENCH", b"MGEF"}


def _decompress_body(body, flags):
    if not (flags & 0x40000):
        return body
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
    return body


def _scan(data, pos, end, *, grouped=False, remap=None, records=None, weap_ench=None, enchants=None):
    while pos < end:
        if end - pos < _HEADER.size:
            raise ValueError("Truncated TES4 record header")
        tag, size, flags, fid = _HEADER.unpack_from(data, pos)
        start = pos + _HEADER.size
        pos = (pos if tag == b"GRUP" else start) + size
        if not start <= pos <= end:
            raise ValueError("Invalid TES4 record size")
        if tag == b"GRUP":
            # Only top-level item/magic groups. Never walk the world/cell trees.
            if not grouped and flags.to_bytes(4, "little") in _SCAN_GROUPS and fid == 0:
                yield from _scan(
                    data, start, pos, grouped=True, remap=remap,
                    records=records, weap_ench=weap_ench, enchants=enchants,
                )
        elif tag in _KINDS:
            if remap is not None:
                if fid >> 24 >= len(remap):
                    raise ValueError("Unknown master index in TES4 item")
                fid = (remap[fid >> 24] << 24) | (fid & 0xFFFFFF)
            if flags & 0x20:
                key = f"{fid:08X}"
                if records is not None:
                    records.pop(key, None)
                if weap_ench is not None:
                    weap_ench.pop(key, None)
                continue
            fields = _fields(_decompress_body(data[start:pos], flags))
            enam_id = ""
            if tag == b"WEAP" and len(raw_enam := fields.get(b"ENAM", b"")) == 4:
                raw_fid = int.from_bytes(raw_enam, "little")
                if raw_fid:
                    if remap is not None and (raw_fid >> 24) < len(remap):
                        raw_fid = (remap[raw_fid >> 24] << 24) | (raw_fid & 0xFFFFFF)
                    enam_id = f"{raw_fid:08X}"
            yield "item", (_decode(tag, fid, flags, fields), enam_id)
        elif tag == b"ENCH":
            if remap is not None:
                if fid >> 24 >= len(remap):
                    raise ValueError("Unknown master index in TES4 item")
                fid = (remap[fid >> 24] << 24) | (fid & 0xFFFFFF)
            key = f"{fid:08X}"
            if flags & 0x20:
                if enchants is not None:
                    enchants.pop(key, None)
                continue
            body = _decompress_body(data[start:pos], flags)
            enit = b""
            effects: list[tuple[bytes, int, int, int]] = []
            for skey, payload in _subrecords(body):
                if skey == b"ENIT" and not enit:
                    enit = payload
                elif skey == b"EFIT" and len(payload) >= _EFIT.size:
                    code, mag, _area, dur, rng, _av = _EFIT.unpack_from(payload)
                    effects.append((code, mag, dur, rng))
            cost = max(0, int(_ENIT.unpack_from(enit)[2])) if len(enit) >= _ENIT.size else 0
            yield "ench", (key, cost, effects)
        elif tag == b"MGEF" and not (flags & 0x20):
            fields = _fields(_decompress_body(data[start:pos], flags))
            edid = fields.get(b"EDID", b"").split(b"\0")[0]
            raw = fields.get(b"DATA", b"")
            if len(edid) == 4 and len(raw) >= 4 and (int.from_bytes(raw[:4], "little") & _HOSTILE_FLAG):
                yield "mgef", edid


def _attach_enchants(items, enchants, hostile_codes):
    out: dict[str, ItemRecord] = {}
    for rec, enam in items:
        if rec.form_type == "WEAP" and enam and (ench := enchants.get(enam)):
            cost, effects = ench
            dmg = 0.0
            utility = False
            for code, mag, dur, rng in effects:
                if rng not in (1, 2):
                    continue
                if code in _DAMAGE_CODES:
                    dmg += mag * max(1, dur)
                elif code in _UTILITY_CODES or code in hostile_codes:
                    utility = True
            rec = replace(rec, enchant_cost=cost, enchant_damage=dmg, enchant_utility=utility)
        out[rec.form_id] = rec
    return out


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
    weight = rating = damage_val = 0.0
    speed_val = 1.0
    slot = skill = ""
    bypass = False
    if tag == b"WEAP" and len(raw) >= 30:
        subtype, speed, _, bits, value, health, weight, damage = struct.unpack_from("<IffIIIfH", raw)
        skill = _WEAPONS[subtype] if subtype < len(_WEAPONS) else ""
        slot = "melee" if subtype < 4 else skill
        bypass = bool(bits & 1)
        damage_val = float(damage)
        speed_val = round(speed, 2)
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
        damage=damage_val,
        speed=speed_val,
    )
