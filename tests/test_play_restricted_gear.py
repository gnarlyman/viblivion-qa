"""Crusader/infamy and equip-rejected gear quarantine, safe fallback equipping, and SCRIPTED shed guard."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from vibqa.play import apparel, chores, loot, shed, skills, v3
from vibqa.play.ui import holdings
from vibqa.play.ui.memory import ui_memory

CRUSADER_CUIRASS = "01000EB9"
GLASS_CUIRASS = "00036341"
CRUSADER_SWORD = "01000EC0"
IRON_SWORD = "00000D81"
OTHER_ARMOR = "00000B77"

NAMES = {
    CRUSADER_CUIRASS: "Cuirass of the Crusader",
    GLASS_CUIRASS: "Glass Cuirass",
    CRUSADER_SWORD: "Sword of the Crusader",
    IRON_SWORD: "Iron Longsword",
    OTHER_ARMOR: "Cursebound Vest",
}


def _session(items, **extra):
    catalog = apparel.Catalog(
        {
            CRUSADER_CUIRASS: apparel.Piece(
                "Cuirass of the Crusader", 1 << 2, 18.0, 40.0, True, heavy=True, health=400
            ),
            GLASS_CUIRASS: apparel.Piece("Glass Cuirass", 1 << 2, 15.0, 12.0, False, heavy=False, health=300),
            OTHER_ARMOR: apparel.Piece("Cursebound Vest", 1 << 3, 9.0, 10.0, False, heavy=True, health=200),
        },
        {
            CRUSADER_SWORD: apparel.Weapon("Sword of the Crusader", "Blade", False, 20, 1.0, 400, 18.0, True),
            IRON_SWORD: apparel.Weapon("Iron Longsword", "Blade", False, 10, 1.0, 150, 16.0, False),
        },
    )
    return SimpleNamespace(
        goal={"success": {"ready": True}},
        new_game=True,
        magic=None,
        apparel=catalog,
        commerce={f: {"base_value": 500} for f in NAMES},
        saved_stats={"skills": {"Heavy Armor": 50, "Light Armor": 20, "Blade": 50}},
        name_of=lambda _, fid: NAMES.get(fid),
        seq=0,
        opt=SimpleNamespace(width=640, height=480),
        cur={
            "mode": 1,
            "hp": 150.0,
            "pos": [0.0, 0.0, 0.0],
            "possessions": {"items_complete": True, "items": [dict(i) for i in items]},
            "nearby": [],
        },
        **extra,
    )


@pytest.mark.parametrize(
    "message",
    [
        "You are unfit to wield the Crusader's Relics. Seek redemption.",
        "You are unable to equip the holy relic while your infamy is too high.",
        "The Cuirass of the Crusader was unequipped on you.",
    ],
)
def test_unfit_messages_quarantine_crusader_items_and_repentance_clears_only_crusader(message):
    s = _session([
        {"id": CRUSADER_CUIRASS, "ft": 20, "count": 1, "equipped": False},
        {"id": CRUSADER_SWORD, "ft": 33, "count": 1, "equipped": False},
        {"id": GLASS_CUIRASS, "ft": 20, "count": 1, "equipped": False},
    ])
    ui_memory(s).restricted_gear.add(OTHER_ARMOR)
    loot.observe_restriction(s, message)
    mem = ui_memory(s)
    assert mem.relics_unfit is True
    assert CRUSADER_CUIRASS in mem.restricted_gear
    assert "cuirass of the crusader" in mem.restricted_gear
    assert "sword of the crusader" in mem.restricted_gear
    assert "glass cuirass" not in mem.restricted_gear

    loot.observe_restriction(s, "You are not forgiven yet.")
    assert mem.relics_unfit is True

    loot.observe_restriction(s, "Your sins are forgiven and your pilgrimage is complete.")
    assert mem.relics_unfit is False
    assert CRUSADER_CUIRASS not in mem.restricted_gear
    assert "cuirass of the crusader" not in mem.restricted_gear
    assert OTHER_ARMOR in mem.restricted_gear


def test_wear_quarantines_non_broken_item_that_refuses_to_equip(monkeypatch):
    s = _session([{"id": CRUSADER_CUIRASS, "ft": 20, "count": 1, "equipped": False}])
    menu = {"kind": "inventory"}

    def menu_select(session, i):
        if menu["kind"] == "inventory":
            s.cur["top_menu"], menu["kind"] = 1011, "message"
        else:
            s.cur["top_menu"], menu["kind"] = 1002, "inventory"
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    s.step = lambda turn, kind: s.cur.update(mode=2 if kind == "loot_wear" else 1) or {"frames_run": 1}
    monkeypatch.setattr(skills, "menu_select", menu_select)
    monkeypatch.setattr(
        v3,
        "menu_of",
        lambda obs, **kw: {
            **menu,
            "text": ["You are unfit to wield the Crusader's Relics."] if menu["kind"] == "message" else [],
            "options": [
                {
                    "i": 0,
                    "label": "Ok" if menu["kind"] == "message" else "Cuirass of the Crusader",
                    "stats": {"condition": 100},
                }
            ],
        },
    )
    assert loot._Search(s).wear(["Cuirass of the Crusader"]) == []
    assert ui_memory(s).relics_unfit is True
    assert "cuirass of the crusader" in ui_memory(s).restricted_gear
    assert CRUSADER_CUIRASS in ui_memory(s).restricted_gear


def test_wear_does_not_quarantine_broken_or_transient_attack_refusal(monkeypatch):
    s = _session([{"id": GLASS_CUIRASS, "ft": 20, "count": 1, "equipped": False}])
    s.step = lambda turn, kind: s.cur.update(mode=2 if kind == "loot_wear" else 1) or {"frames_run": 1}
    monkeypatch.setattr(
        skills, "menu_select", lambda session, i: {"outcome": "clicked", "steps": 1, "frames": 1}
    )
    monkeypatch.setattr(
        v3,
        "menu_of",
        lambda obs, **kw: {
            "kind": "inventory",
            "options": [{"i": 0, "label": "Glass Cuirass", "stats": {"condition": 0}}],
        },
    )
    assert loot._Search(s).wear(["Glass Cuirass"]) == []
    assert not ui_memory(s).restricted_gear

    s.cur["hud_since"] = ["You cannot change weapons while attacking."]
    monkeypatch.setattr(
        v3,
        "menu_of",
        lambda obs, **kw: {
            "kind": "inventory",
            "options": [{"i": 0, "label": "Glass Cuirass", "stats": {"condition": 100}}],
        },
    )
    assert loot._Search(s).wear(["Glass Cuirass"]) == []
    assert not ui_memory(s).restricted_gear


def test_fallback_glass_cuirass_is_best_retained_equipped_and_never_stripped(monkeypatch):
    # Case 1: torso bare, Crusader Cuirass quarantined -> Glass Cuirass becomes best, retained, auto-equipped.
    s = _session([
        {"id": CRUSADER_CUIRASS, "ft": 20, "count": 1, "equipped": False},
        {"id": GLASS_CUIRASS, "ft": 20, "count": 1, "equipped": False},
        {"id": CRUSADER_SWORD, "ft": 33, "count": 1, "equipped": False},
        {"id": IRON_SWORD, "ft": 33, "count": 1, "equipped": False},
    ])
    ui_memory(s).relics_unfit = True
    ui_memory(s).restricted_gear.update(
        {CRUSADER_CUIRASS, "cuirass of the crusader", CRUSADER_SWORD, "sword of the crusader"}
    )
    pack = holdings.Pack(s)
    glass = next(r for r in pack.rows if r.form_id == GLASS_CUIRASS)
    assert glass.is_best
    assert all(r.form_id != GLASS_CUIRASS for r, _, _ in holdings.leaving(pack))
    assert "Glass Cuirass" in chores.better_carried(s)
    assert [a.form for a in holdings.arms(s)] == [IRON_SWORD]

    worn_calls = []
    monkeypatch.setattr(
        loot._Search, "wear", lambda self, names, blunt=False: worn_calls.extend(names) or list(names)
    )
    monkeypatch.setattr(loot._Search, "take_off", lambda self, names: pytest.fail(f"must not strip: {names}"))
    assert chores.ready_armor(s, "00000A01") == {"put_on": ["Glass Cuirass"]}
    assert chores.ready_weapon(s, "00000A01") == "Iron Longsword"

    # Case 2: Glass Cuirass already worn, only restricted Crusader Cuirass in pack -> never stripped!
    s.cur["possessions"]["items"][1]["equipped"] = True
    worn_calls.clear()
    assert chores.ready_armor(s, "00000A01") == {}
    assert worn_calls == []


def test_shed_loose_never_drops_scripted_items():
    s = _session([
        {"id": CRUSADER_CUIRASS, "ft": 20, "count": 1, "equipped": False},
        {"id": GLASS_CUIRASS, "ft": 20, "count": 1, "equipped": False},
    ])
    # Mark Crusader Cuirass as scripted / unpriced.
    s.commerce = {GLASS_CUIRASS: {"base_value": 500}, CRUSADER_CUIRASS: {"base_value": 500, "scripted": True}}
    loose_forms = {row[4] for row in shed._loose(s, s.cur)}
    assert CRUSADER_CUIRASS not in loose_forms
    assert GLASS_CUIRASS in loose_forms
