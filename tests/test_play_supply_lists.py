"""Potential static supplies never establish live inventory, legality or safety."""

import struct
from types import SimpleNamespace

import pytest

from vibqa.play.supply_lists import SupplyLists


def sub(tag, data):
    return struct.pack("<4sH", tag, len(data)) + data


def rec(tag, fid, data=b""):
    return struct.pack("<4sIII4x", tag, len(data), 0, fid) + data


def container(fid, *items, editor="Chest", script=False):
    body = sub(b"EDID", editor.encode() + b"\0")
    body += b"".join(sub(b"CNTO", struct.pack("<Ii", item, 1)) for item in items)
    if script:
        body += sub(b"SCRI", struct.pack("<I", 99))
    return rec(b"CONT", fid, body)


def leveled(fid, entries, chance=0, flags=0):
    return rec(b"LVLI", fid, sub(b"LVLD", bytes([chance])) + sub(b"LVLF", bytes([flags]))
               + b"".join(sub(b"LVLO", struct.pack("<H2xIH2x", level, item, 1)) for level, item in entries))


def load(tmp_path, *records, changes=None):
    profile = dict(kind="potion", name="Unrelated label", effects=[dict(
        code="REHE", range="self", magnitude=20, hostile=False, detrimental=False,
    )])
    profiles = {1: profile, 2: {**profile, "name": "Blue", "effects": [
        {**profile["effects"][0], "code": "RESP"},
    ]}}
    if changes:
        profiles.update(changes)
    magic = SimpleNamespace(describe=lambda fid: profiles.get(int(fid, 16), {}))
    path = tmp_path / "supplies.esm"
    path.write_bytes(rec(b"TES4", 0) + rec(b"ALCH", 1) + rec(b"ALCH", 2)
                     + rec(b"MISC", 12, sub(b"FULL", b"Repair Hammer\0")) + b"".join(records))
    return SupplyLists.load(path, magic)


def test_fixed_items_are_exact_catalog_effects_not_potion_name_matching(tmp_path):
    index = load(tmp_path, container(100, 1, 2, 12))
    for kind, fid in (("healing", "00000001"), ("magicka", "00000002"), ("repair", "0000000C")):
        answer = index.query("00000064", 1, kind)
        assert answer["potential"][0]["id"] == fid
        assert answer["potential"][0]["source"] == "fixed"
        assert "safety are unverified" in answer["check"]
        assert "ownership" in answer["check"]
    assert index.query("00000065", 1, "healing") == {}


def test_loose_supplies_use_the_same_effect_screen_and_require_the_right_form_type(tmp_path):
    potion = dict(kind="potion", name="Health", effects=[dict(
        code="REHE", range="self", magnitude=10, hostile=False, detrimental=False,
    )])
    index = load(tmp_path, rec(b"ALCH", 3, sub(b"SCRI", struct.pack("<I", 123))),
                 rec(b"ALCH", 4), changes={3: potion, 4: {**potion, "effects": [
                     {**potion["effects"][0], "detrimental": True},
                 ]}})
    assert index.loose("00000001", "ALCH", "healing") == "Unrelated label"
    assert index.loose("00000002", "ALCH", "magicka") == "Blue"
    assert index.loose("0000000C", "MISC", "repair") == "Repair Hammer"
    for base in ("00000002", "00000003", "00000004", "0000000C", "bad"):
        assert not index.loose(base, "ALCH", "healing")
    assert not index.loose("00000001", "MISC", "healing")
    assert not index.loose("0000000C", "ALCH", "repair")


def test_nested_thresholds_highest_vs_all_levels_and_none_chance(tmp_path):
    index = load(tmp_path, container(100, 10), leveled(10, [(1, 11), (5, 2)]),
                 leveled(11, [(1, 1)], chance=50), container(101, 13),
                 leveled(13, [(1, 1)], chance=100), container(102, 14),
                 leveled(14, [(1, 1), (5, 2)], flags=1))
    answer = index.query("00000064", 1, "healing")
    assert answer["potential"][0]["source"] == "leveled"
    assert "may yield nothing" in answer["check"]
    assert index.query("00000064", 5, "healing") == {}
    assert index.query("00000064", 5, "magicka")
    assert index.query("00000065", 10, "healing") == {}
    assert index.query("00000066", 5, "healing")


@pytest.mark.parametrize("profile", [
    {}, {"kind": "ingredient", "name": "Healing Potion"},
    {"kind": "potion", "name": "Healing Potion", "effects": []},
    {"kind": "potion", "name": "Healing Potion", "effects": [None]},
    {"kind": "potion", "name": "Healing Potion", "effects": {"REHE": 1}},
    {"kind": "potion", "name": "Healing Potion", "effects": [dict(
        code="REHE", range="target", magnitude=20, hostile=False, detrimental=False,
    )]},
])
def test_unknown_or_unsupported_profiles_do_not_become_supplies(tmp_path, profile):
    assert not load(tmp_path, container(100, 1), changes={1: profile}).query("00000064", 1, "healing")


def test_vendor_test_scripted_malformed_duplicate_and_cyclic_data_withheld(tmp_path):
    malformed = rec(b"LVLI", 10, sub(b"LVLD", b"\0") + sub(b"LVLO", b"bad"))
    index = load(tmp_path, container(100, 1, editor="VendorChest"), container(101, 1, editor="TestChest"),
                 container(102, 1, script=True), container(103, 10), malformed,
                 container(104, 11), leveled(11, [(1, 11)]), container(105, 1), container(105, 2),
                 rec(b"CONT", 106, sub(b"CNTO", b"bad")))
    assert all(index.query(f"{base:08X}", 1, "healing") == {} for base in range(100, 107))


@pytest.mark.parametrize("base,level,kind", [("../bad", 1, "healing"), ("00000064", True, "healing"),
                                         ("00000064", 0, "healing"), ("00000064", 1, "food")])
def test_invalid_queries_never_escape_static_index(tmp_path, base, level, kind):
    assert load(tmp_path, container(100, 1)).query(base, level, kind) == {}


def test_hazards_are_not_a_static_stock_or_safety_claim(tmp_path):
    index = load(tmp_path, container(100, 10), leveled(10, [(1, 1)], chance=99))
    reply = index.query("00000064", 1, "healing")
    assert set(reply) == {"potential", "more", "check"}
    assert set(reply["potential"][0]) == {"id", "name", "source"}
    assert "safety are unverified" in reply["check"]
    # A static base cannot distinguish an empty, rolled, looted or combat-guarded live instance.
    assert "Stock" in reply["check"] and "may yield nothing" in reply["check"]
