from __future__ import annotations

import json
import os
import struct
import zlib
from pathlib import Path
from types import SimpleNamespace

import pytest

from vibqa.play import advancement, belongings, magic, opportunities, v3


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


def test_scroll_effect_lookup_uses_the_carried_book_link_not_a_same_named_spell(tmp_path):
    path = tmp_path / "Scrolls.esm"

    def book(fid, linked, flags=1):
        data = _sub(b"DATA", bytes([flags]) + bytes(9)) + _sub(b"ENAM", struct.pack("<I", linked))
        return _rec(b"BOOK", fid, _name("Beguile") + data)

    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"MGEF", _base(1, b"CHRM", "Charm"))
        + _group(b"BOOK", book(2, 6), book(3, 6, flags=0), book(4, 8), book(5, 7))
        + _group(b"SPEL", _spell(10, "Beguile", _effect(b"CHRM", 2, 1)))
        + _group(b"ENCH", _rec(b"ENCH", 6, _sub(b"ENIT", bytes(16)) + _effect(b"CHRM", 30, 20, 2)),
                 _rec(b"ENCH", 7, _sub(b"ENIT", bytes(16)) + _effect(b"CHRM", 30, 20) +
                      _effect(b"BAD!", 1, 1)))
    )
    source = dict(items_complete=True, items=[dict(id="00000002", count=1, ft=21)])
    s = SimpleNamespace(cur=dict(possessions=source), magic=magic.catalog(path), name_of=lambda *_: "Beguile")
    for term in ("Beguile", "charm", "scroll", "scrolls", "charm scroll"):
        row, = belongings.query(s, dict(topic="inventory", query=term))["rows"]
        assert row["name"] == "Beguile" and row["kind"] == "scroll"
        effect, = row["effects"]
        assert (effect["magnitude"], effect["duration"], effect["range"]) == (30, 20, "target")
    assert s.magic.lookup("Beguile")[0]["magnitude"] == 2
    before = dict(possessions=dict(items_complete=True, items=[dict(id="00000002", count=1)]))
    after = dict(possessions=dict(items_complete=True, items=[]))
    spent = belongings.cast_result(before, after, s.magic, s.name_of)
    assert spent["inventory_change"]["items"] == [
        dict(id="00000002", name="Beguile", delta=-1, count=0)
    ]
    assert "unconfirmed" in spent["cast_check"] and "verify" in spent["cast_check"]
    assert not belongings.cast_result(before, before, s.magic, s.name_of)
    assert not s.magic.describe("00000003")
    for fid in ("00000004", "00000005"):
        assert "effects" not in s.magic.describe(fid)
    source["items"] = []
    assert not belongings.query(s, dict(topic="inventory", query="charm"))["rows"]


@pytest.mark.parametrize("rows,complete", [
    ([dict(id="00000002", count=True)], True),
    ([dict(id="00000002", count=-1)], True),
    ([dict(id="00000002", count=1.0)], True),
    ([dict(id="00000002", count=2)], True),
    ([dict(id="00000002", count=1)], False),
    ([dict(id="00000002", count=1), dict(id="2", count=1)], True),
    ([dict(id="00000002", count=1), dict(id="00000003", count=1)], True),
    ([None], True),
])
def test_cast_result_rejects_incomplete_invalid_or_ambiguous_debits(rows, complete):
    catalog = SimpleNamespace(describe=lambda fid: {"kind": "scroll"})
    before = dict(possessions=dict(items_complete=complete, items=rows))
    after = dict(possessions=dict(items_complete=True, items=[]))
    assert not belongings.cast_result(before, after, catalog, lambda *_: "Scroll")


def test_cast_result_requires_exact_scroll_identity_not_name_or_selected_spell():
    before = dict(possessions=dict(items_complete=True, items=[dict(id="00000002", count=1)]))
    after = dict(possessions=dict(items_complete=True, items=[]))
    calls = []

    def describe(fid):
        calls.append(fid)
        return {"kind": "book"}

    assert not belongings.cast_result(before, after, SimpleNamespace(describe=describe), lambda *_: "Beguile")
    assert calls == ["00000002"]
    assert not belongings.cast_result(before, after, None, lambda *_: "Beguile")


def test_alchemy_uses_current_rank_and_harvest_sources_without_leaking_item_effects(tmp_path: Path):
    p = tmp_path / "Garden.esm"
    health = _effect(b"REHE", 0, 0)
    damage = _effect(b"DGHE", 0, 0)
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"MGEF", _base(1, b"REHE", "Restore Health"), _base(2, b"DGHE", "Damage Health", 5))
        + _group(b"SPEL", _spell(3, "Cap", _effect(b"REHE", 5, 1)))
        + _group(b"INGR", _rec(b"INGR", 10, _name("Cap") + health + damage),
                 _rec(b"INGR", 11, _name("Apple") + damage + health))
        + _group(b"FLOR", _rec(b"FLOR", 12, _name("Cairn Bolete") + _sub(b"PFIG", struct.pack("<I", 10))))
    )
    sample = {"items": [{"id": "0x0000000B", "ft": 25, "count": 2}], "items_complete": True}
    s = SimpleNamespace(magic=magic.catalog(p), saved_stats={}, cur={"possessions": sample})
    assert s.magic.lookup("Cap")[0]["magnitude"] == 5
    assert s.magic.describe("0000000A") == {"kind": "ingredient", "name": "Cap", "type": "INGR"}

    def read(term):
        action = {"type": "consult", "topic": "alchemy", "query": term}
        valid = v3.validate_reply_v3({"action": action, "why": "Check ingredients"}, clean=True)
        return belongings.query(s, valid["action"])

    for rank in (None, "25", 5, 24):
        s.saved_stats = {"skills": {"Alchemy": rank}}
        assert read("Restore Health")["rows"] == [
            dict(name="Cap", effects=["Restore Health"], count=0, harvest_from=["Cairn Bolete"])
        ]
    s.saved_stats = {"skills": {"Alchemy": 25}}
    assert read("restore health")["rows"][0] == dict(
        name="Apple", effects=["Damage Health", "Restore Health"], count=2
    )
    # onward_try_012 asked in whole sentences, and nothing matched.
    for question in ("Where can I find a Cap to restore health?", "Restore Health: Cap locations"):
        assert read(question)["rows"] == read("restore health")["rows"]
        assert read(question)["recipe"]["effect"] == "Restore Health"
    assert [row["name"] for row in read("Where does the Cairn Bolete grow?")["rows"]] == ["Cap"]
    sample["items_complete"] = False
    assert read("Cairn Bolete")["rows"][0]["count"] is None
    assert read("Cap")["rows"][0]["effects"] == ["Restore Health", "Damage Health"]
    s.magic = None
    assert read("health") == {"outcome": "unavailable"}


def test_field_alchemy_links_two_distinct_ingredients_to_actual_loaded_plants(tmp_path):
    p = tmp_path / "field.esm"
    health = _effect(b"REHE", 0, 0)
    harm = _effect(b"DGHE", 0, 0)
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"MGEF", _base(1, b"REHE", "Restore Health"), _base(2, b"DGHE", "Damage Health", 5))
        + _group(b"INGR", _rec(b"INGR", 10, _name("Cap") + health + harm),
                 _rec(b"INGR", 11, _name("Root") + harm + health),
                 _rec(b"INGR", 15, _name("Berry") + health))
        + _group(b"FLOR", _rec(b"FLOR", 12, _name("Plant") + _sub(b"PFIG", struct.pack("<I", 10))),
                 _rec(b"FLOR", 13, _name("Plant") + _sub(b"PFIG", struct.pack("<I", 11))),
                 _rec(b"FLOR", 14, _name("Bush") + _sub(b"PFIG", struct.pack("<I", 15))))
        + _group(b"APPA", _rec(b"APPA", 16, _name("Mortar") + _sub(b"DATA", bytes(13))),
                 _rec(b"APPA", 17, _name("Retort") + _sub(b"DATA", bytes([3]) + bytes(12))))
    )
    items = [dict(ft=19, id="10", count=1)]
    nearby = [dict(ft=31, ref="21", base="C", pos=[10, 0, 0]),
              dict(ft=31, ref="22", base="C", pos=[1, 0, 200]),
              dict(ft=31, ref="23", base="D", pos=[12, 0, 0])]
    obs = dict(pos=[0, 0, 0], nearby=nearby, possessions=dict(items=items, items_complete=False))
    s = SimpleNamespace(magic=magic.catalog(p), saved_stats={"skills": {"Alchemy": 5}}, cur=obs)
    assert belongings.field_recipe(s, obs) is None  # two copies of the same ingredient
    rows = belongings.query(s, dict(topic="alchemy", query="Restore Health"))["rows"]
    assert rows[0]["name"] == "Cap" and rows[0]["count"] is None
    assert rows[0]["possible_harvest"] == dict(ref="00000021", name="Plant", distance=10)
    assert "possible_harvest" not in rows[1]
    s.progress = SimpleNamespace(plants=["00000021"])
    alternate = belongings.query(s, dict(topic="alchemy", query="Cap"))["rows"][0]["possible_harvest"]
    assert alternate["ref"] == "00000022"
    s.progress.plants.append("00000022")
    retry = belongings.query(s, dict(topic="alchemy", query="Cap"))["rows"][0]["possible_harvest"]
    assert retry["ref"] == "00000021" and retry["recent_attempts"] == 1
    s.progress.plants.clear()
    s.saved_stats["skills"]["Alchemy"] = 25
    assert belongings.field_recipe(s, obs) is None  # also shares a harmful effect
    nearby.append(dict(ft=31, ref="24", base="E", pos=[15, 0, 0]))
    s.progress.plants.extend(["00000021", "00000022", "00000023"])
    assert belongings.field_recipe(s, obs) is None
    s.progress.plants.clear()
    assert belongings.field_recipe(s, obs) == {
        "effect": "Restore Health", "possible_ingredients": ["Cap", "Berry"],
    }
    s.training = advancement.Training({"C": ("Scout", ("Block",))}, {}, {})
    s.world = None
    s.saved_stats.update(class_id="C", attributes={"Intelligence": 35})
    plan = dict(minor_ranks_needed_at_least=2, ranks_to_plus_4={"Intelligence": 5})
    view = dict(mode="game", last_checkpoint=plan)
    lead = opportunities.local_lead(s, obs, view)
    assert lead["skill"] == "Alchemy" and lead["minor_for"] == "Intelligence"
    assert lead["effect"] == "Restore Health" and "gold" not in lead
    # A full bar in instant reserves removes an automatic nudge only.
    effect = dict(code="REHE", effect="Restore Health", range="self", magnitude=50, duration=0,
                  hostile=False, detrimental=False)
    original = s.magic
    s.magic = SimpleNamespace(
        ingredients=original.ingredients, mortars=original.mortars, harvests=original.harvests,
        describe=lambda _: dict(kind="potion", effects=[effect]),
    )
    obs["possessions"]["max_hp"] = 100
    items.append(dict(ft=40, id="99", count=1))
    assert opportunities.local_lead(s, obs, view)
    items[-1]["count"] = 2
    assert not opportunities.local_lead(s, obs, view)
    assert belongings.query(s, dict(topic="alchemy", query="Restore Health"))["rows"]
    effect["duration"] = 1
    assert opportunities.local_lead(s, obs, view)
    effect.update(duration=0, detrimental=True)
    assert opportunities.local_lead(s, obs, view)
    items.pop()
    s.magic = original
    s.training.classes["C"] = ("Scholar", ("Alchemy",))
    assert not opportunities.local_lead(s, obs, view)
    items[0]["id"] = "11"
    assert belongings.field_recipe(s, obs) is None  # a retort alone is insufficient
    items[0]["id"] = "10"
    nearby[-1]["pos"] = [0, 0, 6000]
    assert belongings.field_recipe(s, obs) is None
    items.append(dict(ft=25, id="F", count=1))
    assert belongings.field_recipe(s, obs)["possible_ingredients"] == ["Berry", "Cap"]
    items[-1]["count"] = 0
    assert belongings.field_recipe(s, obs) is None


def test_scripted_recovery_uses_unique_editor_ids_and_complete_target_profiles(tmp_path: Path):
    p = tmp_path / "Well.esm"

    def spell(ref, key, effects):
        return _spell(ref, "Common label", _sub(b"EDID", key + b"\0") + effects)

    heal = _effect(b"REHE", 10, 3, range_id=2)
    p.write_bytes(
        _rec(b"TES4", 0)
        + _group(
            b"SPEL",
            spell(10, b"TrapHelp", heal),
            spell(11, b"Other", _effect(b"RESP", 10, 3, range_id=2)),
            spell(12, b"Mixed", heal + _effect(b"FIDG", 1, 3)),
            spell(13, b"Duplicate", heal),
            spell(14, b"DUPLICATE", heal),
            spell(15, b"Self", _effect(b"REHE", 5, 3)),
            spell(16, b"Incomplete", heal + _effect(b"XXXX", 1, 3)),
            spell(17, b"TrapDeath", _effect(b"DGHE", 10000, 3, range_id=2)),
            spell(18, b"TrapHurt", _effect(b"DGHE", 40, 3, range_id=2)),
        )
        + _group(
            b"MGEF",
            _base(1, b"REHE", "Restore Health"),
            _base(2, b"RESP", "Restore Magicka"),
            _base(3, b"FIDG", "Fire Damage", 5),
            _base(4, b"DGHE", "Damage Health", 5),
        )
    )
    assert magic.catalog(p).restorative_spells == {"traphelp": "Restore Health", "other": "Restore Magicka"}
    assert magic.catalog(p).deadly_spells == {"trapdeath"}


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


def test_player_made_potions_are_scoped_to_the_verified_save(tmp_path, monkeypatch):
    path = tmp_path / "Game.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(b"MGEF", _base(1, b"REHE", "Restore Health"), _base(2, b"DGHE", "Damage Health", 5))
        + _group(b"ALCH", _potion(3, "Remedy", _effect(b"REHE", 15, 0)))
    )
    base = magic.catalog(path)
    save = SimpleNamespace(parse_complete=True, raw_extras={})
    monkeypatch.setattr("vibqa.compare.ess_diff.parse_ess", lambda _: save)
    restore = _potion(0, "Home Brew", _effect(b"REHE", 1, 5))[20:]
    poison = _potion(0, "Remedy", _effect(b"DGHE", 3, 1))[20:]
    save.raw_extras["created_form_bodies"] = [
        ("ALCH", 0xFF000976, 0, restore),
        ("ALCH", 0xFF000977, 0, poison),
        ("ALCH", 0xFF000978, 0, restore[:-2]),
        ("ALCH", 3, 0, poison),
        ("ALCH", 0xFF000979, 0x20, restore),
        ("SPEL", 0xFF000980, 0, restore),
    ]
    current = base.with_saved_potions(tmp_path / "first.ess")
    info = current.describe("FF000976")
    assert info["name"] == "Home Brew" and info["kind"] == "potion"
    assert current.lookup("Home Brew", potion=True) == info["effects"]
    assert info["effects"][0]["duration"] == 5 and info["effects"][0]["magnitude"] == 1
    assert current.describe("FF000977")["kind"] == "poison"
    assert not current.lookup("Remedy", potion=True)  # harmful same-name creation
    assert current.describe("00000003")["kind"] == "potion"
    for fid in ("FF000978", "FF000979", "FF000980"):
        assert not current.describe(fid)
    assert not base.describe("FF000976") and base.lookup("Remedy", potion=True)
    save.raw_extras["created_form_bodies"] = [("ALCH", 0xFF000976, 0, poison)]
    assert base.with_saved_potions(tmp_path / "other.ess").describe("FF000976")["kind"] == "poison"
    assert current.describe("FF000976") == info
    save.parse_complete = False
    assert base.with_saved_potions(tmp_path / "partial.ess") is base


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
