from __future__ import annotations

import json
import os
import struct
import zlib
from pathlib import Path

import pytest

from vibqa.play import magic


def _sub(kind: bytes, raw: bytes) -> bytes:
    return struct.pack("<4sH", kind, len(raw)) + raw


def _rec(kind: bytes, ref: int, body: bytes = b"", flags: int = 0) -> bytes:
    if flags & 0x40000:
        body = struct.pack("<I", len(body)) + zlib.compress(body)
    return struct.pack("<4sIII4x", kind, len(body), flags, ref) + body


def _group(kind: bytes, *records: bytes) -> bytes:
    body = b"".join(records)
    return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(body), kind, 0) + body


def _name(name: str) -> bytes:
    return _sub(b"FULL", name.encode("cp1252") + b"\0")


def _base(ref: int, code: bytes, name: str, flags: int = 0) -> bytes:
    return _rec(
        b"MGEF", ref, _sub(b"EDID", code + b"\0") + _name(name) + _sub(b"DATA", struct.pack("<I", flags))
    )


def _effect(
    code: bytes, magnitude: int, duration: int, range_id: int = 0, area: int = 0, actor: int = 8
) -> bytes:
    return _sub(b"EFID", code) + _sub(
        b"EFIT", struct.pack("<4sIIIIi", code, magnitude, area, duration, range_id, actor)
    )


def _spell(ref: int, name: str, effects: bytes, *, kind: int = 0, flags: int = 0) -> bytes:
    return _rec(b"SPEL", ref, _name(name) + _sub(b"SPIT", bytes([kind]) + b"\0" * 15) + effects, flags)


def _potion(ref: int, name: str, effects: bytes, *, food: bool = False) -> bytes:
    return _rec(
        b"ALCH", ref, _name(name) + _sub(b"ENIT", struct.pack("<IB3x", 9, 2 if food else 0)) + effects
    )


def test_master_looks_up_spell_and_potion_profiles_by_visible_exact_name(tmp_path: Path) -> None:
    p = tmp_path / "Oblivion.esm"
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(
            b"SPEL",
            _spell(10, "Heal Minor Wounds", _effect(b"REHE", 10, 0), flags=0x40000),
            _spell(11, "Heal Minor Wounds", _effect(b"REHE", 8, 0)),
            _spell(12, "Flare", _effect(b"FIDG", 6, 0, range_id=2, area=10)),
            _spell(13, "Long Guard", _effect(b"SHLD", 25, 15)),
            _spell(14, "Long Guard", _effect(b"SHLD", 30, 20)),
        )
        + _group(b"STAT", b"irrelevant fake group that is never read")
        + _group(
            b"MGEF",
            _base(1, b"REHE", "Restore Health"),
            _base(2, b"FIDG", "Fire Damage", 0x05),
            _base(3, b"SHLD", "Shield", 0x08),
        )
        + _group(
            b"ALCH",
            _potion(20, "Potion of Healing", _effect(b"REHE", 35, 0)),
            _potion(21, "Food of Healing", _effect(b"REHE", 35, 0), food=True),
            _potion(22, "Bad Brew", _effect(b"REHE", 35, 0) + _effect(b"FIDG", 5, 4)),
            _potion(23, "Heal Minor Wounds", _effect(b"REHE", 11, 0)),
        )
    )
    c = magic.catalog(p)
    assert c.lookup(" heal minor\nWOUNDS ") == [
        {
            "effect": "Restore Health",
            "code": "REHE",
            "range": "self",
            "magnitude": 8,
            "magnitude_max": 10,
            "duration": 0,
            "area": 0,
            "hostile": False,
            "detrimental": False,
        }
    ]
    assert c.lookup("Flare") == [
        {
            "effect": "Fire Damage",
            "code": "FIDG",
            "range": "target",
            "magnitude": 6,
            "duration": 0,
            "area": 10,
            "hostile": True,
            "detrimental": True,
        }
    ]
    (shield,) = c.lookup("Long Guard")
    assert shield["magnitude"] == 25 and shield["magnitude_max"] == 30
    assert shield["duration"] == 20 and shield["duration_min"] == 15 and shield["magnitude_unit"] == "percent"
    (healing,) = c.lookup("Potion of Healing", potion=True)
    assert healing["magnitude"] == 35 and healing["range"] == "self" and not healing["hostile"]
    assert json.loads(json.dumps(healing)) == healing
    assert c.lookup("Potion of Healing") == [] and c.lookup("Food of Healing", potion=True) == []
    assert c.lookup("Heal Minor Wounds", potion=True)[0]["magnitude"] == 11
    assert c.lookup("Bad Brew", potion=True)[1]["hostile"] is True
    assert c.lookup("Heal Minor") == []


def test_unknown_scripted_and_disagreeing_effect_profiles_are_omitted(tmp_path: Path) -> None:
    p = tmp_path / "Oblivion.esm"
    heal = _effect(b"REHE", 10, 1)
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"MGEF", _base(1, b"REHE", "Restore Health"), _base(2, b"FIDG", "Fire Damage"))
        + _group(
            b"SPEL",
            _spell(10, "Unknown side effect", heal + _effect(b"ABCD", 11, 1)),
            _spell(11, "Scripted side effect", heal + _effect(b"SEFF", 0, 0) + _sub(b"SCIT", b"\0" * 16)),
            _spell(12, "Mismatched pair", _sub(b"EFID", b"FIDG") + heal[10:]),
            _spell(13, "Truncated list", heal + _sub(b"EFID", b"FIDG")),
            _spell(14, "Unsupported range", _effect(b"REHE", 5, 2, range_id=3)),
            _spell(15, "Ambiguous effect", heal),
            _spell(16, "Ambiguous effect", _effect(b"FIDG", 10, 1)),
            _spell(17, "Ambiguous class", heal),
            _spell(18, "Ambiguous class", heal, kind=2),
            _spell(19, "Ambiguous area", heal),
            _spell(20, "Ambiguous area", _effect(b"REHE", 10, 1, area=3)),
            _spell(21, "Known plus unknown", heal),
            _spell(22, "Known plus unknown", heal + _effect(b"ABCD", 10, 0)),
            _spell(23, "Passive ability", heal, kind=4),
            _spell(24, "Deleted", heal, flags=0x20),
        )
        + _group(b"ALCH", _potion(30, "Scripted potion", _sub(b"SCRI", struct.pack("<I", 50)) + heal))
    )
    c = magic.catalog(p)
    for name in (
        "Unknown side effect",
        "Scripted side effect",
        "Mismatched pair",
        "Truncated list",
        "Unsupported range",
        "Ambiguous effect",
        "Ambiguous class",
        "Ambiguous area",
        "Known plus unknown",
        "Passive ability",
        "Deleted",
    ):
        assert c.lookup(name) == [], name
    assert c.lookup("Scripted potion", potion=True) == []


def test_actor_value_and_ignored_dimensions_follow_the_base_effect(tmp_path: Path) -> None:
    p = tmp_path / "Oblivion.esm"
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"MGEF", _base(1, b"DGAT", "Damage Attribute", (1 << 20) | 0x285))
        + _group(b"SPEL", _spell(2, "Disrupt", _effect(b"DGAT", 20, 65535, range_id=1, area=100, actor=5)))
    )
    (effect,) = magic.catalog(p).lookup("Disrupt")
    assert effect == {
        "effect": "Damage Attribute",
        "code": "DGAT",
        "range": "touch",
        "magnitude": 20,
        "duration": 0,
        "area": 0,
        "hostile": True,
        "detrimental": True,
        "attribute": "Endurance",
    }


def test_describe_returns_exact_effects_for_each_id_and_preserves_name_bounds(tmp_path: Path) -> None:
    p = tmp_path / "Oblivion.esm"
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"MGEF", _base(1, b"REHE", "Restore Health"), _base(2, b"DGHE", "Damage Health", 5))
        + _group(
            b"SPEL",
            _spell(0xA, "Shared name", _effect(b"REHE", 10, 12)),
            _spell(0xB, "Shared name", _effect(b"REHE", 8, 15)),
            _spell(0xC, "Passive Health", _effect(b"REHE", 5, 0), kind=4),
            _spell(0xD, "Disease", _effect(b"DGHE", 2, 4), kind=1),
            _spell(0xE, "Unsupported power", _effect(b"REHE", 100, 0) + _effect(b"UNKN", 1, 0), kind=2),
            _spell(0xF, "Deleted record", _effect(b"REHE", 8, 15), flags=0x20),
        )
        + _group(
            b"ALCH",
            _potion(0x10, "Potion", _effect(b"REHE", 35, 1)),
            _potion(0x11, "Food", _effect(b"REHE", 5, 1), food=True),
            _potion(0x12, "Poison", _effect(b"DGHE", 10, 2)),
        )
    )
    c = magic.catalog(p)
    first = c.describe("0000000A")
    assert first == {
        "name": "Shared name",
        "type": "SPEL",
        "kind": "spell",
        "effects": [
            {
                "effect": "Restore Health",
                "code": "REHE",
                "range": "self",
                "magnitude": 10,
                "duration": 12,
                "area": 0,
                "hostile": False,
                "detrimental": False,
            }
        ],
    }
    (other,) = c.describe("0000000b")["effects"]
    assert other["magnitude"] == 8 and other["duration"] == 15
    (bounded,) = c.lookup("Shared name")
    assert bounded["magnitude_max"] == 10 and bounded["duration_min"] == 12
    assert "magnitude_max" not in other and "duration_min" not in other
    assert json.loads(json.dumps(first)) == first

    passive = c.describe("0000000C")
    disease = c.describe("0000000D")
    assert passive["kind"] == "ability" and passive["effects"][0]["magnitude"] == 5
    assert disease["kind"] == "disease" and disease["effects"][0]["hostile"] is True
    assert c.lookup("Passive Health") == c.lookup("Disease") == []
    assert c.describe("0000000E") == {"name": "Unsupported power", "type": "SPEL", "kind": "power"}

    potion = c.describe("00000010")
    assert potion["type"] == "ALCH" and potion["kind"] == "potion" and potion["effects"][0]["magnitude"] == 35
    assert c.describe("00000011")["kind"] == "food" and c.lookup("Food", potion=True) == []
    assert c.describe("00000012")["kind"] == "poison" and c.lookup("Poison", potion=True)[0]["hostile"]
    for unknown in ("0000000F", "000000FE", "FF000010", "100000000", "0x0000000A", " 0000000A", "ZZ00000A"):
        assert c.describe(unknown) == {}


def test_catalog_reuses_unchanged_master_and_refreshes_after_update(tmp_path: Path) -> None:
    p = tmp_path / "Oblivion.esm"
    header = _rec(b"TES4", 0) + _group(b"MGEF", _base(1, b"REHE", "Restore Health"))
    p.write_bytes(header + _group(b"SPEL", _spell(2, "Heal", _effect(b"REHE", 5, 0))))
    original = magic.catalog(p)
    assert magic.catalog(p) is original
    original.lookup("Heal")[0]["magnitude"] = 1000
    assert original.lookup("Heal")[0]["magnitude"] == 5
    original.describe("00000002")["effects"][0]["magnitude"] = 1000
    assert original.describe("00000002")["effects"][0]["magnitude"] == 5
    stat = p.stat()
    p.write_bytes(header + _group(b"SPEL", _spell(2, "Heal", _effect(b"REHE", 9, 0))))
    os.utime(p, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
    assert p.stat().st_size == stat.st_size
    assert magic.catalog(p).lookup("Heal")[0]["magnitude"] == 9


def test_catalog_rejects_a_non_tes4_file(tmp_path: Path) -> None:
    p = tmp_path / "wrong.esm"
    p.write_bytes(_rec(b"TES5", 0))
    with pytest.raises(ValueError, match="TES4 master file"):
        magic.catalog(p)
