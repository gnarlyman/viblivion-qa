"""Weapon ENCH strike-cost valuation, ghost capability, dull tracking, and charge-aware helpers."""

from __future__ import annotations

import struct
from dataclasses import replace
from types import SimpleNamespace

import pytest

from vibqa.play import apparel, chores, preparation, readiness, recharge
from vibqa.play.combat.model import weapon_readiness
from vibqa.play.state import ItemCatalog, ItemRecord, StackView, WorldSnapshot
from vibqa.play.state.catalog import blow_rate, current_charge, strikes_left
from vibqa.play.ui import InventoryModel, hits_ghosts, holdings, value_for_me
from vibqa.play.ui.memory import ui_memory


def _sub(tag: bytes, data: bytes) -> bytes:
    return struct.pack("<4sH", tag, len(data)) + data


def _rec(tag: bytes, fid: int, body: bytes, flags: int = 0) -> bytes:
    return struct.pack("<4sIII4x", tag, len(body), flags, fid) + body


def _grup(label: bytes, body: bytes) -> bytes:
    return struct.pack("<4sI4s8x", b"GRUP", 20 + len(body), label) + body


def _efit(code: bytes, mag: int, area: int = 0, dur: int = 1, rng: int = 1, av: int = 0) -> bytes:
    return _sub(b"EFID", code) + _sub(b"EFIT", struct.pack("<4s5I", code, mag, area, dur, rng, av))


def _weap(fid: int, name: str, damage: int, speed: float, charge: int, enam: int = 0, bits: int = 0) -> bytes:
    data = struct.pack("<IffIIIfH", 0, speed, 0.8, bits, 1000, 1200, 9.0, damage)
    extra = (
        _sub(b"ANAM", struct.pack("<H", charge)) + _sub(b"ENAM", struct.pack("<I", enam))
    ) if enam else b""
    return _rec(b"WEAP", fid, _sub(b"FULL", name.encode("cp1252") + b"\0") + _sub(b"DATA", data) + extra)


def _ench(fid: int, cost: int, effects: bytes) -> bytes:
    return _rec(b"ENCH", fid, _sub(b"ENIT", struct.pack("<4I", 2, cost * 2, cost, 1)) + effects)


def _plugin(*masters: str) -> bytes:
    header = b"".join(_sub(b"MAST", m.encode("ascii") + b"\0") for m in masters)
    return _rec(b"TES4", 0, header)


def test_catalog_parses_ench_strike_cost_damage_and_utility(tmp_path):
    esm = tmp_path / "Oblivion.esm"
    mgef = _grup(b"MGEF", _rec(b"MGEF", 1, _sub(b"EDID", b"DIAR\0") + _sub(b"DATA", struct.pack("<I", 1))))
    enchs = _grup(
        b"ENCH",
        _ench(0x10, 163, _efit(b"SEFF", 0, dur=0) + _efit(b"DIAR", 15, dur=7))
        + _ench(0x11, 100, _efit(b"FIDG", 10, dur=2) + _efit(b"ABHE", 5, dur=1) + _efit(b"DGHE", 99, rng=0)),
    )
    weaps = _grup(
        b"WEAP",
        _weap(0x20, "Mehrunes Razor", 19, 1.4, 8000, enam=0x10)
        + _weap(0x21, "Flame Blade", 14, 1.0, 1600, enam=0x11),
    )
    esm.write_bytes(_plugin() + mgef + enchs + weaps)
    cat = ItemCatalog.load(esm)
    razor = cat.get("00000020")
    assert (razor.enchant_cost, razor.enchant_damage, razor.enchant_utility) == (163, 0.0, True)
    assert (razor.damage, razor.speed) == (19.0, 1.4)
    flame = cat.get("00000021")
    assert (flame.enchant_cost, flame.enchant_damage, flame.enchant_utility) == (100, 25.0, False)


def test_catalog_load_data_dir_and_holdings_use_session_plugins(tmp_path):
    data = tmp_path / "Data"
    data.mkdir()
    (data / "Oblivion.esm").write_bytes(_plugin() + _grup(b"WEAP", _weap(0x01, "Base", 5, 1.0, 0)))
    (data / "Other.esp").write_bytes(_plugin())
    (data / "DLCMehrunesRazor.esp").write_bytes(
        _plugin("Oblivion.esm")
        + _grup(b"ENCH", _ench(0x01000DC5, 163, _efit(b"SEFF", 0, dur=0)))
        + _grup(b"WEAP", _weap(0x01005FBD, "Mehrunes Razor", 19, 1.4, 8000, enam=0x01000DC5))
    )
    session = SimpleNamespace(
        cfg=SimpleNamespace(game_dir=tmp_path),
        plugins=["Oblivion.esm", "Other.esp", "DLCMehrunesRazor.esp"],
        cur={"possessions": {"items_complete": True}},
    )
    rec = holdings.Records(session).game.get("02005FBD")
    assert rec is not None and rec.name == "Mehrunes Razor" and rec.enchant_cost == 163
    assert holdings.Records(session).called("Mehrunes Razor")[0].form_id == "02005FBD"


RAZOR = ItemRecord(
    "01005FBD",
    "Mehrunes Razor",
    "WEAP",
    weight=9.0,
    gold_value=2000,
    rating=blow_rate(19.0, 1.4),
    slot="melee",
    skill="Blade",
    ghost_capable=True,
    enchanted=True,
    ignores_resistance=False,
    max_charge=8000,
    max_health=1200,
    kind="weapon",
    enchant_cost=163,
    enchant_damage=0.0,
    enchant_utility=True,
    damage=19.0,
    speed=1.4,
)
SILVER = ItemRecord(
    "0002299C",
    "Silver Longsword",
    "WEAP",
    weight=18.0,
    gold_value=140,
    rating=blow_rate(14.0, 1.0),
    slot="melee",
    skill="Blade",
    ghost_capable=True,
    ignores_resistance=True,
    max_health=252,
    kind="weapon",
    damage=14.0,
    speed=1.0,
)
FLAME = ItemRecord(
    "000AAA01",
    "Flame Longsword",
    "WEAP",
    weight=20.0,
    gold_value=500,
    rating=blow_rate(14.0, 1.0),
    slot="melee",
    skill="Blade",
    ghost_capable=True,
    enchanted=True,
    ignores_resistance=False,
    max_charge=1600,
    max_health=300,
    kind="weapon",
    enchant_cost=100,
    enchant_damage=20.0,
    enchant_utility=False,
    damage=14.0,
    speed=1.0,
)


def test_mehrunes_razor_101_of_8000_is_depleted_and_reserves_ghost_backup():
    stack = StackView(RAZOR.form_id, 0, 33, 1, True, charge=101.0, health=1200.0)
    assert current_charge(stack, RAZOR) == 101.0
    assert strikes_left(stack, RAZOR) == 0
    assert not hits_ghosts(stack, RAZOR)
    assert value_for_me(stack, RAZOR, {"Blade": 50}) == blow_rate(19.0, 1.4)

    snap = WorldSnapshot.from_obs({
        "possessions": {
            "stacks_complete": True,
            "stacks": [
                {"id": RAZOR.form_id, "ft": 33, "count": 1, "worn": True, "charge": 101.0, "health": 1200.0},
                {"id": SILVER.form_id, "ft": 33, "count": 1, "worn": False, "health": 252.0},
            ],
        }
    })
    catalog = ItemCatalog({RAZOR.form_id: RAZOR, SILVER.form_id: SILVER})
    assert weapon_readiness(snap, catalog=catalog) == "depleted"
    worn, backup = InventoryModel.view(snap, catalog=catalog, skills={"Blade": 50})
    assert worn.role == "worn" and backup.role == "ghosts"

    # At exactly one strike left it regains ghost capability and readiness.
    one_strike = replace(stack, charge=163.0)
    assert strikes_left(one_strike, RAZOR) == 1
    assert hits_ghosts(one_strike, RAZOR)
    assert not hits_ghosts(one_strike, RAZOR, dull_weapons={RAZOR.form_id})
    assert weapon_readiness(
        WorldSnapshot.from_obs({
            "possessions": {
                "stacks_complete": True,
                "stacks": [{"id": RAZOR.form_id, "ft": 33, "count": 1, "worn": True, "charge": 163.0}],
            }
        }),
        catalog=catalog,
    ) == "ready"


def test_damaging_enchant_tapers_and_drops_to_physical_when_empty():
    full = value_for_me(StackView(FLAME.form_id, 0, 33, 1, False, charge=1600.0), FLAME, {"Blade": 50})
    four = value_for_me(StackView(FLAME.form_id, 0, 33, 1, False, charge=400.0), FLAME, {"Blade": 50})
    empty = value_for_me(StackView(FLAME.form_id, 0, 33, 1, False, charge=99.0), FLAME, {"Blade": 50})
    dull = value_for_me(
        StackView(FLAME.form_id, 0, 33, 1, False, charge=1600.0), FLAME, {"Blade": 50},
        dull_weapons={FLAME.form_id},
    )
    assert full == blow_rate(34.0, 1.0)
    assert four == blow_rate(24.0, 1.0)
    assert empty == dull == blow_rate(14.0, 1.0)


def test_recharge_observe_marks_dull_and_overrides_stale_shim_charge():
    s = SimpleNamespace(
        cur={
            "possessions": {
                "stacks_complete": True,
                "stacks": [
                    {"id": RAZOR.form_id, "ft": 33, "count": 1, "worn": True, "charge": 101.0},
                ],
                "items_complete": True,
                "items": [{"id": RAZOR.form_id, "ft": 33, "count": 1, "equipped": True}],
            },
            "hud_since": ["The enchanted item does not have enough charge."],
        },
        saved_charge={},
    )
    recharge.observe(s, s.cur, {"hud_since": []})
    assert RAZOR.form_id in ui_memory(s).dull_weapons
    assert holdings.stacks(s)[0].charge == 0.0
    recharge._filled(s, recharge.Need(RAZOR.form_id, RAZOR.name, 500.0, []), 800)
    assert RAZOR.form_id not in ui_memory(s).dull_weapons


def test_apparel_weapon_compare_and_preparation_use_charge_aware_valuation():
    w_razor = apparel.Weapon("Mehrunes Razor", "Blade", False, 19, 1.4, 1200, 9.0, True, 0.8, False, 8000)
    w_silver = apparel.Weapon("Silver Longsword", "Blade", False, 14, 1.0, 252, 18.0, False, 1.0, True, 0)
    cat = apparel.Catalog({}, {RAZOR.form_id: w_razor, SILVER.form_id: w_silver})
    item_cat = ItemCatalog({RAZOR.form_id: RAZOR, SILVER.form_id: SILVER})
    view = {
        "mode": "menu",
        "menu": {
            "kind": "container",
            "showing": "container",
            "options": [{"label": "Silver Longsword", "category": "Weapons", "stats": {"condition": 100}}],
        },
    }
    source = {
        "items_complete": True,
        "items": [{"id": RAZOR.form_id, "ft": 33, "equipped": True, "count": 1}],
    }
    cat.annotate(view, source, {"Blade": 50}, item_catalog=item_cat, charges={RAZOR.form_id: 101.0})
    cmp = view["menu"]["options"][0]["compare"]
    assert cmp["held_depleted"] is True
    assert cmp["rating_change"] == round(SILVER.rating - RAZOR.rating, 1)

    s = SimpleNamespace(
        apparel=cat,
        broken_items={FLAME.form_id},
        saved_charge={RAZOR.form_id: 101.0, FLAME.form_id: 1600.0},
        saved_stats={"skills": {"Blade": 50}},
        cur={
            "possessions": {
                "items_complete": True,
                "items": [
                    {"id": RAZOR.form_id, "ft": 33, "equipped": True, "count": 1},
                    {"id": FLAME.form_id, "ft": 33, "equipped": False, "count": 1},
                ],
            }
        },
        name_of=lambda _, fid: {RAZOR.form_id: "Mehrunes Razor", FLAME.form_id: "Flame Longsword"}.get(fid),
    )
    cat.weapons[FLAME.form_id] = apparel.Weapon(
        "Flame Longsword", "Blade", False, 14, 1.0, 300, 20.0, True, 1.0, False, 1600
    )
    # Give holdings.Records the exact records via gear; Razor marked dull has 0 ghost ability in _arms.
    ui_memory(s).dull_weapons.add(RAZOR.form_id)
    s.apparel.weapons[RAZOR.form_id] = replace(w_razor, pure=False)
    listed = preparation._arms(s, s.cur)
    assert listed and listed[0].startswith("Mehrunes Razor (Blade)")
    assert "hurts ghosts" not in listed[0]
    assert preparation.broken_arm(s) in (None, FLAME.form_id)


def test_ready_weapon_and_ready_armor_allow_career_without_ready_goal(monkeypatch):
    gear = {"000000B1": apparel.Weapon("Steel Longsword", "Blade", False, 12, 1.0, 100, 5, False)}
    s = SimpleNamespace(
        goal={"success": {"done": True}},
        new_game=True,
        apparel=apparel.Catalog({}, gear),
        saved_stats={"skills": {"Blade": 40, "Heavy Armor": 40}},
        cur={
            "mode": 1,
            "hp": 100.0,
            "pos": [0.0, 0.0, 0.0],
            "possessions": {
                "max_hp": 100.0,
                "items": [{"id": "000000B1", "ft": 33, "count": 1, "equipped": False}],
            },
            "nearby": [],
        },
    )
    monkeypatch.setattr(chores.loot._Search, "wear", lambda self, names, blunt=False: list(names))
    assert chores.ready_weapon(s, "00000A01") == "Steel Longsword"
    assert chores.ready_armor(s, "00000A01") == {}


@pytest.mark.parametrize("unsaved, expected_met", [([], False), (["Restoration"], True)])
def test_readiness_spells_include_unsaved_gains(unsaved, expected_met):
    fx = dict(effect="Restore Health", code="REHE", range="self", magnitude=25, duration=0,
                hostile=False, detrimental=False)
    s = SimpleNamespace(
        magic=SimpleNamespace(describe=lambda fid: {"kind": "spell", "effects": [fx]}),
        saved_stats={"skills": {"Restoration": 24}},
        _unsaved_gains=unsaved,
        training=SimpleNamespace(schools={"REHE": "Restoration"}, spell_min_skill={"000A9822": 25}),
    )
    obs = {"possessions": {"spells_complete": True, "spells": [{"id": "000A9822"}]}}
    heal, _ = readiness._spells(s, obs)
    assert (heal >= 25.0) is expected_met
