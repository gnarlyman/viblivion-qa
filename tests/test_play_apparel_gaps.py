"""AI-264: dress for the fight. Bare slots and armor of the wrong kind before field practice."""

from vibqa.play import apparel

HEAD, TORSO, LEGS, HANDS, FEET, SHIELD = 1 << 0, 1 << 2, 1 << 3, 1 << 4, 1 << 5, 1 << 13
CATALOG = apparel.Catalog({
    "00025056": apparel.Piece("Fur Shield", SHIELD, 4, 6, False),
    "00024768": apparel.Piece("Fur Helmet", HEAD, 1.5, 2, False),
    "00029920": apparel.Piece("Arena Light Raiment", TORSO, 5, 12, True),
    "000229A3": apparel.Piece("Iron Greaves", LEGS, 6, 22, False, heavy=True),
    "00025059": apparel.Piece("Steel Cuirass", TORSO, 15, 36, False, heavy=True),
})


def _purse(*equipped, packed=()):
    items = [{"id": i, "ft": 20, "equipped": True, "count": 1} for i in equipped]
    items += [{"id": i, "ft": 20, "equipped": False, "count": 1} for i in packed]
    return {"items_complete": True, "items": items}


def test_v17p_crusader_gear_shows_bare_slots_and_an_unused_heavy_armor_skill():
    gear = apparel.gaps(CATALOG, _purse("00025056", "00024768", "00029920", packed=["000229A3"]),
                        {"Heavy Armor": 45, "Light Armor": 12})
    assert gear["bare_armor_slots"] == ["legs", "hands", "feet"]
    assert gear["armor_skill_unused"] == {
        "skill": "Heavy Armor", "rank": 45, "pieces_of_that_kind_worn": 0, "armor_pieces_worn": 3,
    }
    assert gear["carried_pieces_for_bare_slots"] == ["Iron Greaves"]
    assert "Wear carried pieces" in gear["check"]


def test_full_suitable_armor_reports_nothing():
    full = apparel.Catalog({
        f"{i:08X}": apparel.Piece(f"Steel {i}", mask, 10, 10, False, heavy=True)
        for i, mask in enumerate((HEAD, TORSO, LEGS, HANDS, FEET, SHIELD), 1)
    })
    assert apparel.gaps(full, _purse(*full.by_id), {"Heavy Armor": 45, "Light Armor": 12}) == {}
    assert apparel.gaps(full, {"items_complete": False}, {}) == {}
