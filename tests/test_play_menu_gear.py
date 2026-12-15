"""Clean gear menu projections using the tile names and layout from recorded Viblivion sessions."""

from __future__ import annotations

from typing import Any

from vibqa.play.v3 import menu_of, public_menu


def _tile(i: int, name: str, string: str = "", **traits: Any) -> dict[str, Any]:
    return {"i": i, "n": name, "s": string, "v": 1, "a": 255, **traits}


def test_clean_inventory_shows_item_stats_and_clickable_tabs() -> None:
    # X3_explore9/obs_000003: gear rows have a transparent clickable parent and opaque text children.
    obs = {
        "mode": 2,
        "top_menu": 1,
        "menu_class": 1002,
        "menu_tiles": [
            _tile(0, "inv_list_contents", id=10, a=0),
            _tile(1, "Sack_Cloth_Pants", p=0, id=1001, tg=1, a=0, x=67, y=213, w=650, h=81),
            _tile(2, "inv_item_name", "Sack Cloth Pants", p=1, x=147, y=234.5),
            _tile(3, "inv_item_weight", "1", p=1, x=558, y=234.5),
            _tile(4, "inv_item_cost", "1", p=1, x=485, y=234.5),
            _tile(5, "inv_item_damage", "99", p=1, x=618, y=234.5, v=0),
            _tile(6, "inv_apparel_header_text", "Apparel", y=167),
            _tile(7, "inv_weapon_header_text", "Weapons", y=167, v=0),
            _tile(8, "inv_encumberance_text", "4", x=188, y=708),
            _tile(9, "inv_encumberance_slash", "/", x=209, y=708),
            _tile(10, "inv_encumberance_max", "200", x=227, y=708),
            _tile(11, "inv_tabs_p1", id=1, tg=0, a=0, x=55, y=762, w=135, h=85),
            _tile(12, "inv_tabs_p4", id=4, tg=1, a=0, x=470, y=762, w=135, h=85),
            _tile(13, "inv_scroll_bar", id=11, tg=1, x=717, y=221, w=20, h=486),
        ],
    }
    menu = menu_of(obs, clean=True)
    assert menu is not None
    assert [opt["_px"] for opt in menu["options"]] == [[196.0, 126.8], [268.8, 402.2]]
    assert public_menu(menu) == {
        "kind": "inventory",
        "text": ["Apparel"],
        "carry_weight": {"current": 4, "max": 200},
        "options": [
            {"i": 0, "label": "Sack Cloth Pants", "stats": {"weight": 1, "value": 1}, "category": "Apparel"},
            {"i": 1, "label": "Alchemy tab"},
        ],
    }
    assert public_menu(menu_of(obs)) == {
        "kind": "inventory",
        "text": ["Apparel", "4", "/", "200"],
        "options": [{"i": 0, "label": "Sack Cloth Pants", "detail": "1 1"}],
    }


def test_clean_container_distinguishes_loot_from_the_hidden_inventory_side() -> None:
    # S7_full_r2/obs_000966: one visible item and a hidden list of the player's possessions.
    obs = {
        "mode": 2,
        "top_menu": 1008,
        "menu_tiles": [
            _tile(1, "cont_icon_inv_off", id=42, tg=1, x=365, y=786, w=86, h=78),
            _tile(2, "cont_list_contents", id=13, a=0),
            _tile(3, "Rumare_Slaughterfish_Scales", p=2, id=51, tg=1, a=0, x=105, y=148, w=650, h=81),
            _tile(8, "cont_item_name", "Rumare Slaughterfish Scales", p=3, x=185, y=155.5),
            _tile(9, "cont_item_count", "2", p=3, x=174, y=199),
            _tile(10, "Steel_Longsword", p=2, id=51, tg=1, v=0, y=-14, w=650, h=81),
            _tile(11, "cont_item_name", "Steel Longsword", p=10, y=7.5, v=0),
            _tile(12, "cont_item_damage", "5", p=10, y=7.5, v=0),
            _tile(56, "cont_ingr_header_text", "Ingredients", x=337, y=102),
            _tile(79, "cont_button_take_all", id=32, tg=1, x=106, y=808, w=177, h=44),
            _tile(80, "cont_button_exit_text", "Take All", p=79, x=190.5, y=808),
            _tile(81, "cont_encumberance_max", "200", x=692, y=641),
            _tile(83, "cont_encumberance_text", "28", x=638, y=641),
        ],
    }
    menu = public_menu(menu_of(obs, clean=True))
    assert menu is not None
    assert menu["showing"] == "container" and menu["carry_weight"] == {"current": 28, "max": 200}
    assert menu["options"] == [
        {"i": 0, "label": "Rumare Slaughterfish Scales", "stats": {"count": 2}, "category": "Ingredients"},
        {"i": 1, "label": "Show your inventory"},
        {"i": 2, "label": "Take All"},
    ]
    assert menu["text"] == ["Ingredients"]


def test_clean_magic_reports_spell_costs_and_keeps_the_offscreen_header_out() -> None:
    # X3_explore8/obs_000337: visible magicka cost plus an out-of-bounds Scrolls section header.
    obs = {
        "mode": 2,
        "top_menu": 1,
        "menu_class": 1022,
        "menu_tiles": [
            _tile(0, "magic_list_contents", id=10, a=0),
            _tile(21, "Flare", p=0, id=1002, tg=1, a=0, x=67, y=375, w=650, h=81),
            _tile(22, "magic_item_cost", "14", p=21, x=667, y=396.5),
            _tile(23, "magic_item_duration", " ", p=21, x=623, y=396.5),
            _tile(25, "magic_item_name", "Flare", p=21, x=147, y=396.5),
            _tile(31, "magic_scrolls_header_text", "Scrolls", x=299, y=81000168),
            _tile(32, "magic_spells_header_text", "Spells", x=299, y=329),
            _tile(36, "magic_p1234_header_top", "Greater Power", id=13, tg=1, x=302, y=181),
            _tile(40, "magic_tabs_p4", id=4, tg=1, a=0, x=470, y=762, w=135, h=85),
            _tile(46, "magic_effectivness", "Spell effectiveness: 100%", x=397, y=710),
        ],
    }
    menu = public_menu(menu_of(obs, clean=True))
    assert menu == {
        "kind": "magic",
        "text": ["Spells", "Greater Power", "Spell effectiveness: 100%"],
        "options": [
            {"i": 0, "label": "Flare", "stats": {"magicka_cost": 14}, "category": "Spells"},
            {"i": 1, "label": "Self magic tab"},
        ],
    }


def test_weapon_and_armor_rows_use_the_visible_category_to_label_the_same_stat_column() -> None:
    obs = {
        "mode": 2,
        "top_menu": 1002,
        "menu_tiles": [
            _tile(0, "inv_weapon_header_text", "Weapons", y=100),
            _tile(1, "Iron_Sword", id=1001, tg=1, a=0, y=110),
            _tile(2, "inv_item_name", "Iron Sword", p=1, y=110),
            _tile(3, "inv_item_damage", "5", p=1, y=110),
            _tile(4, "inv_item_health", "83", p=1, y=110),
            _tile(5, "inv_apparel_header_text", "Apparel", y=200),
            _tile(6, "Iron_Helmet", id=1002, tg=1, a=0, y=210),
            _tile(7, "inv_item_name", "Iron Helmet", p=6, y=210),
            _tile(8, "inv_item_damage", "3", p=6, y=210),
            _tile(9, "inv_encumberance_text", "80", y=700),
            _tile(10, "inv_encumberance_max", "200", y=700, v=0),
        ],
    }
    menu = public_menu(menu_of(obs, clean=True))
    assert menu is not None and "carry_weight" not in menu
    assert menu["options"][0]["stats"] == {"damage": 5, "condition": 83}
    assert menu["options"][1]["stats"] == {"armor": 3}


def test_equipment_state_is_taken_from_the_item_row_only():
    for cls, prefix in [(1002, "inv"), (1022, "magic")]:
        row = _tile(1, "Test", id=1001, tg=1, a=0, x=67, y=213, w=650, h=81)
        text = _tile(2, f"{prefix}_item_name", "Test", p=1, x=147, y=234.5, equipped=True)
        raw = {"mode": 2, "top_menu": 1, "menu_class": cls, "menu_tiles": [row, text]}
        assert "equipped" not in menu_of(raw, clean=True)["options"][0]
        for state in (True, False):
            row["equipped"] = state
            assert public_menu(menu_of(raw, clean=True))["options"][0]["equipped"] is state
