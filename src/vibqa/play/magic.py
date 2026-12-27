"""Spell and alchemy profiles from a TES4 master and an optional verified player save."""

from __future__ import annotations

import mmap
import re
import struct
from collections import defaultdict
from copy import copy
from functools import lru_cache
from pathlib import Path
from typing import NamedTuple

from vibqa.compare import ess_diff
from vibqa.play import esm_names as E

_TYPES = {b"MGEF", b"SPEL", b"ALCH", b"INGR", b"FLOR", b"APPA", b"BOOK", b"ENCH"}
_EFFECT = struct.Struct("<4sIIIIi")
_RANGES = ("self", "touch", "target")
_SPELL_KINDS = ("spell", "disease", "power", "lesser_power", "ability", "poison")
DEADLY = 1000  # points of damage at one stroke: nobody lives through it
_CASTABLE = {"spell", "power", "lesser_power"}
# TES4 MGEF DATA flags (xEdit wbDefinitionsTES4).
_HOSTILE, _DETRIMENTAL, _PERCENT = 0x1, 0x4, 0x8
_NO_DURATION, _NO_MAGNITUDE, _NO_AREA = 0x80, 0x100, 0x200
_USE_SKILL, _USE_ATTRIBUTE = 1 << 19, 1 << 20
_ATTRIBUTES = (
    "Strength",
    "Intelligence",
    "Willpower",
    "Agility",
    "Speed",
    "Endurance",
    "Personality",
    "Luck",
)
_SKILLS = (
    "Armorer",
    "Athletics",
    "Blade",
    "Block",
    "Blunt",
    "Hand to Hand",
    "Heavy Armor",
    "Alchemy",
    "Alteration",
    "Conjuration",
    "Destruction",
    "Illusion",
    "Mysticism",
    "Restoration",
    "Acrobatics",
    "Light Armor",
    "Marksman",
    "Mercantile",
    "Security",
    "Sneak",
    "Speechcraft",
)
_VARIABLE = {"magnitude", "duration"}
Effect = dict[str, str | int | bool]


class _BaseEffect(NamedTuple):
    name: str
    flags: int


class _EffectEntry(NamedTuple):
    code: bytes
    magnitude: int
    area: int
    duration: int
    range_id: int
    actor_value: int


class _Item(NamedTuple):
    name: str
    type: str
    kind: str
    effects: list[Effect]


def _key(name: str) -> str:
    return " ".join(name.casefold().split())


class Catalog:
    """Magic records by exact form ID or visible name."""

    def __init__(
        self,
        entries: dict[tuple[bool, str], list[Effect]],
        by_id: dict[int, _Item],
        bases: dict[bytes, _BaseEffect | None],
        spell_ids: dict[str, int | None],
        harvests: dict[str, tuple[str, str]],
        mortars: set[str],
    ) -> None:
        self._entries = entries
        self._by_id = by_id
        self._bases = bases
        self.harvests = harvests
        self.mortars = mortars
        plants: dict[str, set[str]] = defaultdict(set)
        for ingredient, name in harvests.values():
            plants[ingredient].add(name)
        self.ingredients = {
            f"{fid:08X}": (item.name, item.effects, sorted(plants.get(f"{fid:08X}", ())))
            for fid, item in by_id.items() if item.kind == "ingredient" and item.effects
        }
        # Scripts cast by editor ID. Display names can alias different spells.
        self.restorative_spells: dict[str, str] = {}
        self.deadly_spells: set[str] = set()
        for key, ref in spell_ids.items():
            item = by_id.get(ref) if ref else None
            if not item or item.kind != "spell":
                continue
            if any(e["code"] == "DGHE" and e["range"] != "self" and int(e["magnitude"]) >= DEADLY
                   for e in item.effects):
                self.deadly_spells.add(key)
            if len(item.effects) != 1:
                continue
            effect = item.effects[0]
            if (
                effect["code"] in ("REHE", "RESP")
                and effect["range"] == "target"
                and int(effect["magnitude"]) > 0
                and not effect["hostile"]
                and not effect["detrimental"]
            ):
                self.restorative_spells[key] = str(effect["effect"])

    def with_saved_potions(self, path: Path) -> Catalog:
        """Overlay player creations at load. FF IDs can differ between branches."""
        try:
            save = ess_diff.parse_ess(path)
        except (OSError, ValueError, IndexError, OverflowError, struct.error):
            return self
        if not save.parse_complete:
            return self
        created = {}
        for kind, fid, flags, raw in save.raw_extras.get("created_form_bodies", ()):
            if kind != "ALCH" or fid < 0xFF000000 or flags & 0x20:
                continue
            parsed = ess_diff._parse_created_form_subrecords(raw)
            if not parsed:
                continue
            subs = [(tag.encode("ascii", errors="replace"), data) for tag, data in parsed]
            name = next((E._zstr(data) for tag, data in subs if tag == b"FULL"), "")
            if name:
                created[fid] = _profile(
                    name, kind, _item_kind(b"ALCH", subs), _effect_entries(subs), self._bases
                )
        if not created:
            return self
        # Keep cached master data immutable. Reconcile ambiguous on-screen
        # names while preserving exact ID lookups for the inventory.
        result = copy(self)
        result._by_id = {**self._by_id, **created}
        result._entries = self._entries.copy()
        names = {_key(row.name) for row in created.values()}
        variants = defaultdict(list)
        for item in result._by_id.values():
            if item.type == "ALCH" and _key(item.name) in names:
                variants[_key(item.name)].append(item)
        for key, items in variants.items():
            result._entries[True, key] = _merge(items)
        return result

    def effect_name(self, code: str) -> str:
        base = self._bases.get(code.encode("ascii", errors="replace"))
        return base.name if base else code

    def describe(self, form_id: str) -> dict[str, str | list[Effect]]:
        """Return one exact profile, including passive spell kinds."""
        if not isinstance(form_id, str) or re.fullmatch(r"[0-9A-Fa-f]{8}", form_id) is None:
            return {}
        item = self._by_id.get(int(form_id, 16))
        if item is None:
            return {}
        doc: dict[str, str | list[Effect]] = {"name": item.name, "type": item.type, "kind": item.kind}
        if item.effects and item.kind != "ingredient":
            doc["effects"] = [dict(effect) for effect in item.effects]
        return doc

    def spell(self, name: str) -> list[Effect]:
        """What the spell of that name does. A scroll may bear the same name, and do something else."""
        return next(([dict(e) for e in item.effects] for item in self._by_id.values()
                     if item.kind == "spell" and item.name == name), [])

    def lookup(self, label: str, *, potion: bool = False) -> list[Effect]:
        """Return described effects, or an empty list for an unsupported or ambiguous item.

        Hostility, detrimental effects, and bounds on
        variant magnitudes or durations are explicit. The catalog takes no game action.
        """
        return [dict(effect) for effect in self._entries.get((potion, _key(label)), ())]


def _item_kind(kind: bytes, subs: list[tuple[bytes, bytes]]) -> str:
    if kind == b"INGR":
        return "ingredient"
    if kind == b"SPEL":
        spell = next((raw for field, raw in subs if field == b"SPIT"), b"")
        return _SPELL_KINDS[spell[0]] if len(spell) == 16 and spell[0] < len(_SPELL_KINDS) else "unknown"
    alchemy = next((raw for field, raw in subs if field == b"ENIT"), b"")
    if len(alchemy) != 8:
        return "unknown"
    return "food" if alchemy[4] & 0x02 else "potion"


def _effect_entries(subs: list[tuple[bytes, bytes]]) -> list[_EffectEntry]:
    """Read complete paired EFID/EFIT records. A script makes the entire profile unsupported."""
    effects = []
    pending = None
    for field, raw in subs:
        if field == b"SCIT" or (field == b"SCRI" and raw != b"\0" * 4):
            return []
        if field == b"EFID":
            if pending is not None or len(raw) != 4 or raw == b"SEFF":
                return []
            pending = raw
        elif field == b"EFIT":
            if pending is None or len(raw) != _EFFECT.size or raw[:4] != pending:
                return []
            effects.append(_EffectEntry(*_EFFECT.unpack(raw)))
            pending = None
    return effects if pending is None else []


def _describe(entry: _EffectEntry, effect: _BaseEffect) -> Effect | None:
    flags = effect.flags
    if entry.range_id >= len(_RANGES):
        return None
    doc: Effect = {
        "effect": effect.name,
        "code": entry.code.decode("ascii", errors="replace"),
        "range": _RANGES[entry.range_id],
        "magnitude": 0 if flags & _NO_MAGNITUDE else entry.magnitude,
        "duration": 0 if flags & _NO_DURATION else entry.duration,
        "area": 0 if flags & _NO_AREA else entry.area,
        "hostile": bool(flags & _HOSTILE),
        "detrimental": bool(flags & _DETRIMENTAL),
    }
    if flags & _PERCENT and not flags & _NO_MAGNITUDE:
        doc["magnitude_unit"] = "percent"
    if flags & (_USE_ATTRIBUTE | _USE_SKILL):
        if flags & _USE_ATTRIBUTE and 0 <= entry.actor_value < len(_ATTRIBUTES):
            doc["attribute"] = _ATTRIBUTES[entry.actor_value]
        elif flags & _USE_SKILL and 12 <= entry.actor_value < 12 + len(_SKILLS):
            doc["skill"] = _SKILLS[entry.actor_value - 12]
        else:
            return None
    return doc


def _describe_entries(entries: list[_EffectEntry], bases: dict[bytes, _BaseEffect | None]) -> list[Effect]:
    effects = []
    for entry in entries:
        base = bases.get(entry.code)
        if base is None or (described := _describe(entry, base)) is None:
            return []  # A partial effect list can hide a harmful or scripted side effect.
        effects.append(described)
    return effects


def _profile(name: str, form_type: str, kind: str, entries: list[_EffectEntry], bases: dict) -> _Item:
    effects = _describe_entries(entries, bases) if kind != "unknown" else []
    if kind == "potion" and effects and all(effect["hostile"] for effect in effects):
        kind = "poison"
    return _Item(name, form_type, kind, effects)


def _merge(variants: list[_Item]) -> list[Effect]:
    first = variants[0]
    eligible = _CASTABLE if first.type == "SPEL" else {"potion", "poison"}
    if first.kind not in eligible or not first.effects:
        return []
    effects = [dict(effect) for effect in first.effects]
    expected = [{k: v for k, v in effect.items() if k not in _VARIABLE} for effect in effects]
    for other in variants[1:]:
        if (
            other.kind != first.kind
            or [{k: v for k, v in e.items() if k not in _VARIABLE} for e in other.effects] != expected
        ):
            return []
    for i, effect in enumerate(effects):
        magnitudes = [int(item.effects[i]["magnitude"]) for item in variants]
        durations = [int(item.effects[i]["duration"]) for item in variants]
        if min(magnitudes) != max(magnitudes):
            effect["magnitude"] = min(magnitudes)
            effect["magnitude_max"] = max(magnitudes)
        if min(durations) != max(durations):
            effect["duration"] = max(durations)
            effect["duration_min"] = min(durations)
    return effects


@lru_cache(maxsize=4)
def _load(path: Path, size: int, mtime_ns: int) -> Catalog:
    # The fingerprint keys this bounded process cache. mmap skips unrelated world data without copying it.
    bases: dict[bytes, _BaseEffect | None] = {}
    spell_ids: dict[str, int | None] = {}
    harvests: dict[str, tuple[str, str]] = {}
    mortars: set[str] = set()
    pending: list[tuple[int, str, str, str, list[_EffectEntry]]] = []
    scrolls: dict[int, tuple[str, int]] = {}
    enchantments: dict[int, list[_EffectEntry]] = {}
    with path.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            if len(buf) < E._REC.size:
                raise ValueError("Truncated TES4 header")
            signature, header, _, _ = E._REC.unpack_from(buf)
            if signature != b"TES4" or E._REC.size + header > len(buf):
                raise ValueError("Expected a TES4 master file")
            for kind, form_id, data in E.group_records(_TYPES, buf, E._REC.size + header, len(buf)):
                subs = list(E._subrecords(data))
                name = next((E._zstr(raw) for field, raw in subs if field == b"FULL"), "")
                if kind == b"BOOK":
                    fields = dict(subs)
                    book, link = fields.get(b"DATA", b""), fields.get(b"ENAM", b"")
                    if name and len(book) == 10 and book[0] & 1 and len(link) == 4:
                        scrolls[form_id] = name, struct.unpack("<I", link)[0]
                    continue
                if kind == b"ENCH":
                    enit = next((raw for field, raw in subs if field == b"ENIT"), b"")
                    if len(enit) == 16 and struct.unpack_from("<I", enit)[0] == 0:
                        enchantments[form_id] = _effect_entries(subs)
                    continue
                if kind == b"APPA":
                    apparatus = next((raw for field, raw in subs if field == b"DATA"), b"")
                    if len(apparatus) == 13 and apparatus[0] == 0:
                        mortars.add(f"{form_id:08X}")
                    continue
                if kind == b"FLOR":
                    harvest = next((raw for field, raw in subs if field == b"PFIG"), b"")
                    if name and len(harvest) == 4:
                        ingredient = struct.unpack("<I", harvest)[0]
                        harvests[f"{form_id:08X}"] = (f"{ingredient:08X}", name)
                    continue
                if kind == b"SPEL":
                    editor_id = next((E._zstr(raw).casefold() for field, raw in subs if field == b"EDID"), "")
                    if editor_id:
                        spell_ids[editor_id] = form_id if editor_id not in spell_ids else None
                if kind == b"MGEF":
                    tag = next((raw for field, raw in subs if field == b"EDID"), b"")
                    raw_flags = next((raw for field, raw in subs if field == b"DATA"), b"")
                    if len(tag.rstrip(b"\0")) != 4:
                        continue
                    code = tag[:4]
                    base = (
                        _BaseEffect(name, struct.unpack_from("<I", raw_flags)[0])
                        if name and len(raw_flags) >= 4
                        else None
                    )
                    bases[code] = base if code not in bases or bases[code] == base else None
                elif name:
                    pending.append(
                        (form_id, name, kind.decode("ascii"), _item_kind(kind, subs), _effect_entries(subs))
                    )
    by_id: dict[int, _Item] = {}
    # Resolve the exact book after the full scan. A scroll can share its
    # displayed name with a learned spell of different potency or range.
    for fid, (name, linked) in scrolls.items():
        by_id[fid] = _profile(name, "BOOK", "scroll", enchantments.get(linked, []), bases)
    profiles: dict[tuple[bool, str], list[_Item]] = defaultdict(list)
    for form_id, name, form_type, kind, entries in pending:
        item = _profile(name, form_type, kind, entries, bases)
        by_id[form_id] = item
        if form_type != "INGR":
            profiles[(form_type == "ALCH", _key(name))].append(item)
    return Catalog(
        {key: effects for key, entries in profiles.items() if (effects := _merge(entries))},
        by_id,
        bases,
        spell_ids,
        harvests,
        mortars,
    )


def catalog(path: Path) -> Catalog:
    """Load the static effect catalog, reusing it while the file's path, size and time match."""
    master = Path(path).resolve()
    st = master.stat()
    return _load(master, st.st_size, st.st_mtime_ns)
