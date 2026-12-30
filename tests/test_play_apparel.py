from pathlib import Path

import pytest

from vibqa.play.apparel import Catalog, Piece, changes, load

MASTER = Path("C:/Program Files (x86)/Steam/steamapps/common/Oblivion/Data/Oblivion.esm")


def _catalog():
    return Catalog(
        {
            "A": Piece("Shirt", 4, 0, 1, False),
            "B": Piece("Greaves", 8, 5, 12, False),
            "C": Piece("Cuirass", 4, 9, 30, False),
            "D": Piece("Suit", 12, 8, 16, True),
        }
    )


def _snapshot(*ids):
    return dict(
        items_complete=True,
        carry_capacity=100,
        carry_weight=85,
        items=[dict(id=i, ft=22 if i == "A" else 20, equipped=True) for i in ids],
    )


def _view(name):
    return dict(
        mode="menu",
        menu=dict(
            kind="container",
            showing="container",
            options=[dict(label=name, category="Apparel", stats=dict(armor=4, condition=100))],
        ),
    )


def test_comparison_includes_all_replaced_slots_and_loaded_weight():
    catalog = _catalog()
    view = _view("Cuirass")
    catalog.annotate(view, _snapshot("A", "B"))
    c = view["menu"]["options"][0]["compare"]
    assert c["armor_change"] == 4 and c["base_armor_change"] == 9
    assert c["replaces"] == ["Shirt"] and c["room_after_pickup"] == -15
    view = _view("Suit")
    catalog.annotate(view, _snapshot("C", "B"))
    c = view["menu"]["options"][0]["compare"]
    assert c["base_armor_change"] == -6 and c["replaces"] == ["Cuirass", "Greaves"]
    assert c["check_enchantment"] and "armor_change" not in c


def test_equipping_and_looting_have_different_evidence():
    before = _snapshot("A", "B")
    taken = _snapshot("A", "B")
    taken["items"].append(dict(id="C", ft=20, equipped=False))
    after = _snapshot("C", "B")

    def delta(a, b):
        return changes(dict(possessions=a), dict(possessions=b), lambda _, fid: _catalog().by_id[fid].name)

    assert delta(before, taken) == {}
    view = dict(mode="game")
    _catalog().annotate(view, taken)
    assert view["carried_armor_to_compare"] == ["Cuirass"]
    assert view["armor_pieces_worn"] == 1
    assert delta(taken, after) == dict(put_on=["Cuirass"], removed=["Shirt"])
    assert not delta(taken, {**after, "items_complete": False})


def test_no_armor_requires_a_complete_equipment_sample():
    for source, count in [
        (_snapshot("A"), 0),
        (_snapshot("B", "C"), 2),
        (_snapshot("UNKNOWN"), None),
        ({**_snapshot("A"), "items_complete": False}, None),
    ]:
        view = dict(mode="game")
        _catalog().annotate(view, source)
        assert view.get("armor_pieces_worn") == count


def test_loot_compares_the_pack_separately_before_equipping():
    catalog = Catalog({
        **_catalog().by_id,
        "E": Piece("Light cuirass", 4, 6, 8, False),
        "F": Piece("Boots", 32, 3, 4, False),
    })
    source = _snapshot("A")
    for item_id in ("C", "E", "F", "B"):
        source["items"].append(dict(id=item_id, ft=20, equipped=False))
    view = _view("Light cuirass")
    catalog.annotate(view, source)
    comparison = view["menu"]["options"][0]["compare"]
    assert comparison["base_armor_change"] == 6 and comparison["replaces"] == ["Shirt"]
    assert comparison["carried_same_slots"] == {
        "name": "Cuirass", "base_armor_change": -3, "weight": 30, "enchanted": False,
    }
    game = {"mode": "game"}
    catalog.annotate(game, source)
    assert game["carried_armor_to_compare"] == ["Cuirass", "Greaves", "Boots"]
    for label, sample in [("Suit", source), ("Light cuirass", _snapshot("C"))]:
        view = _view(label)
        catalog.annotate(view, sample)
        assert "carried_same_slots" not in view["menu"]["options"][0]["compare"]


def test_uncertain_equipment_and_ambiguous_labels_are_not_upgrades():
    for source in [
        _snapshot("UNKNOWN"),
        {**_snapshot("A"), "items_complete": False},
        dict(items_complete=True, items=[dict(id="C", ft=20, equipped=None)]),
    ]:
        view = _view("Cuirass")
        _catalog().annotate(view, source)
        assert "compare" not in view["menu"]["options"][0]
    for change in ["ambiguous", "wrong_side"]:
        catalog = _catalog()
        view = _view("Cuirass")
        if change == "ambiguous":
            catalog.by_name["cuirass"].add(Piece("Cuirass", 4, 1, 20, False))
        else:
            view["menu"]["showing"] = "inventory"
        catalog.annotate(view, _snapshot("A"))
        assert "compare" not in view["menu"]["options"][0]


def test_a_carried_shield_that_is_not_worn_is_reported_every_time():
    """AI-276 lab: Haiku blocked with a bare sword for sessions after its Fur Shield broke."""
    from vibqa.play import apparel

    shield_bit = 1 << apparel._SLOTS.index("shield")
    catalog = Catalog({**_catalog().by_id, "S": Piece("Fur Shield", shield_bit, 6, 10, False)})
    source = _snapshot("A")
    source["items"] += [dict(id="S", ft=20, equipped=False),
                        dict(id="0000000C", ft=27, count=2, equipped=False)]
    view = {"mode": "game"}
    catalog.annotate(view, source)
    note = view["shield_not_worn"]
    assert note["name"] == "Fur Shield" and "pay a smith" in note["hint"]
    assert "Repair Hammer" not in note["hint"]
    worn = _snapshot("A", "S")
    view = {"mode": "game"}
    catalog.annotate(view, worn)
    assert "shield_not_worn" not in view


def _armed():
    from vibqa.play import apparel
    from vibqa.play.apparel import Weapon

    shield_bit = 1 << apparel._SLOTS.index("shield")
    return Catalog(
        {**_catalog().by_id, "S": Piece("Iron Shield", shield_bit, 12, 14, False)},
        {
            "W1": Weapon("Steel Shortsword", "Blade", False, 9, 1.2, 144, 12, False),
            "W2": Weapon("Silver Longsword", "Blade", False, 14, 1.0, 252, 20, False),
            "W3": Weapon("Iron Warhammer", "Blunt", True, 18, 0.7, 200, 40, False),
            "W4": Weapon("Steel Longsword", "Blade", False, 12, 1.0, 192, 18, False),
            "W5": Weapon("Steel Longsword", "Blade", False, 12, 1.0, 100, 18, False),
        },
    )


def test_gear_priorities_put_the_weapon_first_then_the_shield_then_armor():
    """The user: a good weapon and a shield matter most, then armor."""
    source = _snapshot("A", "B")
    source["items"] += [
        dict(id="W1", ft=33, equipped=True), dict(id="W2", ft=33, equipped=False),
        dict(id="S", ft=20, equipped=False),
    ]
    view = {"mode": "game"}
    _armed().annotate(view, source, {"Blade": 40, "Blunt": 12})
    gear = view["gear_priorities"]
    assert list(gear)[:3] == ["1_weapon", "2_shield", "3_armor"]
    assert "Steel Shortsword" in gear["1_weapon"]["wielding"]
    better = gear["1_weapon"]["carried_better"][0]
    assert better["name"] == "Silver Longsword" and better["rating_change"] == 3.2
    assert gear["2_shield"] == {"wearing": None, "carried": "Iron Shield"}
    assert "shield" not in gear["3_armor"].get("bare_armor_slots", [])
    assert "pay a smith" in gear["check"]
    # Fully equipped with the best weapon: nothing to seek, so no advice.
    source = _snapshot("A", "B", "C", "S")
    source["items"] += [dict(id="W2", ft=33, equipped=True)]
    view = {"mode": "game"}
    catalog = _armed()
    catalog.annotate(view, source, {})
    assert "carried_better" not in view["gear_priorities"]["1_weapon"]
    assert view["gear_priorities"]["2_shield"]["wearing"] == "Iron Shield"


def test_weapon_rows_in_loot_and_barter_are_compared_with_the_wielded_weapon():
    source = _snapshot("A")
    source["items"] += [dict(id="W1", ft=33, equipped=True)]
    view = dict(mode="menu", menu=dict(kind="container", showing="container", options=[
        dict(label="Iron Warhammer", category="Weapons", stats=dict(damage=18, condition=100)),
        dict(label="Steel Longsword", category="Weapons", stats=dict(damage=12, condition=0)),
    ]))
    _armed().annotate(view, source, {"Blade": 40, "Blunt": 12})
    hammer, sword = (row["compare"] for row in view["menu"]["options"])
    assert hammer["replaces"] == "Steel Shortsword" and hammer["rating_change"] == 1.8
    assert "no shield" in hammer["two_handed"] and "Blade is 40" in hammer["weaker_skill"]
    assert sword["rating_change"] == 1.2 and "smith" in sword["broken"]


@pytest.mark.skipif(not MASTER.with_name("Knights.esp").is_file(), reason="needs the game")
def test_the_pieces_of_a_plugin_are_known():
    boots = load(MASTER, ["Knights.esp"]).by_id["01000EBB"]
    assert boots.name == "Boots of the Crusader" and boots.slots() == ["feet"] and boots.base > 0
