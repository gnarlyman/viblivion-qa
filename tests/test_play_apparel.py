from vibqa.play.apparel import Catalog, Piece, changes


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
