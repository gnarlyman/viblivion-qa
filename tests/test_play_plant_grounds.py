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
