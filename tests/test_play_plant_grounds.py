"""Where healing plants grow thickest (AI-274)."""

from vibqa.play import world as W


def _world() -> W.World:
    cells = {
        1: W._Cell("", 60, (0, 0)), 2: W._Cell("", 60, (1, 0)), 3: W._Cell("", 60, (20, 0)),
        4: W._Cell("Farm", 60, (40, 0)),
    }
    rec = []
    n = 100
    for cell, grid_x, plants in ((2, 1, ["Lady's Mantle"] * 6 + ["Aloe Vera"] * 4),
                                 (3, 20, ["Aloe Vera"] * 9),
                                 (4, 40, ["Lady's Mantle"] * 9 + ["Aloe Vera"] * 9)):
        for name in plants:
            n += 1
            rec.append(W._Record(n, cell, "FLOR", name, ((grid_x + 0.5) * 4096, 2048.0, 0.0)))
    owners = {W.fmt_id(r.ref): [7] for r in rec if r.cell == 4}  # a farm's crop is owned
    return W.World(cells, {60: "Tamriel"}, rec, owners=owners)


def test_plant_grounds_rank_nearby_areas_with_both_ingredients_and_skip_owned_crops():
    wanted = {"Lady's Mantle": "Lady's Mantle Leaves", "Aloe Vera": "Aloe Vera Leaves"}
    grounds = _world().plant_grounds(wanted, "00000001", [100.0, 100.0, 0.0])
    assert len(grounds) == 1
    assert grounds[0]["plants"] == {"Lady's Mantle Leaves": 6, "Aloe Vera Leaves": 4}
    assert grounds[0]["dist"] < 8192


def test_gathering_grounds_follow_the_effects_visible_at_the_alchemy_rank():
    from types import SimpleNamespace

    from vibqa.play import belongings

    heal = {"effect": "Restore Health", "code": "REHE", "hostile": False, "detrimental": False}
    other = {"effect": "Restore Fatigue", "code": "REFA", "hostile": False, "detrimental": False}
    ingredients = {
        "1": ("Lady's Mantle Leaves", [heal], ["Lady's Mantle"]),
        "2": ("Aloe Vera Leaves", [other, heal], ["Aloe Vera"]),
    }
    s = SimpleNamespace(world=_world(), cur={"cell_id": "00000001", "pos": [100.0, 100.0, 0.0]})
    assert belongings._gathering_grounds(s, ingredients, "restore health", 1) == []
    rows = belongings._gathering_grounds(s, ingredients, "restore health", 2)
    assert rows and rows[0]["plants"] == {"Lady's Mantle Leaves": 6, "Aloe Vera Leaves": 4}


def _with_a_walled_town() -> W.World:
    """The town lies at the far end of the land, and a cellar under it."""
    w = _world()
    door = lambda ref, cell, link, x: W._Record(  # noqa: E731
        ref, cell, "DOOR", "Door", (x, 0.0, 0.0), link, (x, 0.0, 0.0, 0.0))
    cells = {**w._cells, 5: W._Cell("Town", 70, (30, 0)), 6: W._Cell("Cellar", None, None)}
    doors = [door(50, 6, 51, 0.0), door(51, 5, 50, 122900.0),
             door(52, 5, 53, 123000.0), door(53, 1, 52, 200.0)]
    return W.World(cells, {60: "Tamriel", 70: "Town"},
                   [*w._by_type["FLOR"][2], *w._by_type["FLOR"][3], *doors])


def test_from_a_cellar_or_a_town_the_way_out_comes_first():
    wanted = {"Lady's Mantle": "Lady's Mantle Leaves", "Aloe Vera": "Aloe Vera Leaves"}
    w = _with_a_walled_town()
    assert w.open_land("00000005", [123000.0, 0.0, 0.0])[:2] == (W.fmt_id(52), W.fmt_id(1))
    assert w.open_land("00000006", [0.0, 0.0, 0.0])[0] == W.fmt_id(50)
    assert w.open_land("00000001", [0.0, 0.0, 0.0]) is None
    assert w.way_out("00000006", [0.0, 0.0, 0.0]) == W.fmt_id(50)
    for cell in ("00000005", "00000006"):
        grounds = w.plant_grounds(wanted, cell, [123000.0, 0.0, 0.0])
        assert [g["dist"] < 8192 for g in grounds] == [True] and grounds[0]["cell"] == W.fmt_id(2)


def test_the_map_brings_far_plants_near_and_swept_ones_do_not_count():
    w, wanted = _world(), {"Aloe Vera": "Aloe Vera Leaves"}
    here = ("00000001", [100.0, 100.0, 0.0])
    w._map_points = {"west gate": [W._Record(900, 3, "REFR", "West Gate", (20 * 4096.0, 2048.0, 0.0))]}
    by_foot, by_map = (w.plant_grounds(wanted, *here, kinds=1, stops=s) for s in ((), ("West Gate",)))
    far = {g["cell"]: g for g in by_foot}[W.fmt_id(3)]
    assert far["dist"] > 80000 and "by_map_from" not in far
    assert by_map[0]["cell"] == W.fmt_id(3) and by_map[0]["by_map_from"] == "West Gate"
    assert by_map[0]["dist"] < 4096
    left = w.plant_grounds(wanted, *here, kinds=1, skip=[far["pos"]])
    assert W.fmt_id(3) not in {g["cell"] for g in left}
    picked = {W.fmt_id(r.ref) for r in w._by_type["FLOR"][3]}
    assert W.fmt_id(3) not in {g["cell"] for g in w.plant_grounds(wanted, *here, kinds=1, picked=picked)}


def test_a_batch_in_the_pack_needs_only_one_more_kind():
    """life_01_016 carried 22 Cairn Bolete Caps."""
    from types import SimpleNamespace

    from vibqa.play import belongings

    heal = {"effect": "Restore Health", "code": "REHE", "hostile": False, "detrimental": False}
    ingredients = {"0000000A": ("Lady's Mantle Leaves", [heal], ["Lady's Mantle"]),
                   "0000000B": ("Aloe Vera Leaves", [heal], ["Aloe Vera"]),
                   "0000000C": ("Cairn Bolete Cap", [heal], ["Cairn Bolete"])}

    def cells(count, only=None):
        s = SimpleNamespace(world=_world(), cur={"cell_id": "00000001", "pos": [100.0, 100.0, 0.0],
                            "possessions": {"items": [{"id": "0000000C", "ft": 25, "count": count}]}})
        rows = belongings._gathering_grounds(s, ingredients, "restore health", 1, only=only)
        return {g["cell"] for g in rows}

    assert cells(3) == {W.fmt_id(2)} and cells(22) == {W.fmt_id(2), W.fmt_id(3)}
    assert cells(3, "aloe vera leaves") == {W.fmt_id(2), W.fmt_id(3)}


def test_create_waits_for_ten_of_each_ingredient_then_brews_the_batch():
    from types import SimpleNamespace

    from vibqa.play import session

    P = session.PlaySession
    catalog = SimpleNamespace(ingredients={
        "000A7924": ("Aloe Vera Leaves", [], []), "00033682": ("Fennel Seeds", [], []),
    })
    menu = {"kind": "alchemy", "options": [
        {"i": 0, "label": "Restore Fatigue"}, {"i": 1, "label": "Aloe Vera Leaves"},
        {"i": 2, "label": "Fennel Seeds"}, {"i": 5, "label": "Create"}, {"i": 6, "label": "Exit"},
    ]}

    def held(aloe, fennel):
        return {"possessions": {"items": [
            {"id": "000A7924", "ft": 25, "count": aloe}, {"id": "00033682", "ft": 25, "count": fennel},
        ]}}

    s = SimpleNamespace(magic=catalog, _shown_menu=menu, cur=held(12, 3), _brew_batch=None)
    refused = P._brew_unstocked(s, {"option": 5})
    assert refused["outcome"] == "refused"
    assert refused["carried"] == {"Aloe Vera Leaves": 12, "Fennel Seeds": 3}
    assert P._brew_unstocked(s, {"option": 1}) is None  # adding an ingredient is fine
    s.cur = held(10, 10)
    assert P._brew_unstocked(s, {"option": 5}) is None
    s.cur = held(9, 9)  # the batch continues while the menu stays open
    assert P._brew_unstocked(s, {"option": 5}) is None
