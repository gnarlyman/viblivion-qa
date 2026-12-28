from types import SimpleNamespace

import pytest

from vibqa.play import belongings
from vibqa.play.progress import Progress

_LEAF = "Lady's Mantle Leaves"
_EFFECT = dict(effect="Restore Health", code="REHE", hostile=False, detrimental=False)


def _session():
    ingredients = {
        "00000010": (_LEAF, [_EFFECT], ["Lady's Mantle"]),
        "00000011": ("Cairn Bolete Cap", [_EFFECT], ["Cairn Bolete"]),
        "00000012": ("Flax Seeds", [dict(_EFFECT, effect="Restore Magicka", code="RESP")], []),
    }
    cur = {"possessions": {"items_complete": True, "items": [
        dict(ft=19, id="000105E3", count=1),
        dict(ft=25, id="00000012", count=1),
    ]}}
    magic = SimpleNamespace(ingredients=ingredients, mortars={"000105E3"}, describe=lambda _: {})
    return SimpleNamespace(
        cur=cur, magic=magic, progress=Progress(), saved_stats={"skills": {"Alchemy": 11}},
        name_of=lambda _, fid: ingredients.get(fid, ("Novice Mortar & Pestle",))[0],
    )


def _merchant(session, *, label=_LEAF, category="Ingredients", side="container", duplicate=False):
    # Reduced record from L5_terra_41 d102/t594 and d104/t603 (Three Brothers Trade Goods).
    target = dict(name="Tertullian Verus", ref="0001D20A", type="NPC_", dead=False)
    dialogue = dict(kind="dialogue", text=["Tertullian Verus"], options=[dict(label="Barter")])
    session.progress.remember_visit(dict(
        action=dict(type="activate"), model_obs=dict(cell="0002C165", target=target),
        model_obs_after=dict(menu=dialogue),
    ))
    row = dict(i=14, label=label, category=category, stats=dict(weight=0.1, value=10))
    page = dict(
        kind="container", showing=side, text=["Ingredients", "Potions", "1000", "Tertullian Verus", "54"],
        options=[row, dict(row, i=15)] if duplicate else [row], barter=dict(your_gold=54, merchant_gold=1000),
    )
    session.progress.remember_visit(dict(
        action=dict(type="menu_select"), model_obs=dict(menu=dialogue),
        model_obs_after=dict(menu=page, cell="0002C165", place="Three Brothers Trade Goods"),
    ))


def _recipe(session):
    return belongings.query(session, dict(topic="alchemy", query="Restore Health"))


def test_observed_listing_identifies_one_ingredient_without_claiming_a_pair_is_for_sale():
    session = _session()
    _merchant(session)
    reply = _recipe(session)
    assert reply["recipe"] == {
        "effect": "Restore Health", "mortar_held": True, "missing_distinct_ingredients": 2,
        "without_observed_source": 1,
        "ingredients": [
            {"name": _LEAF, "count": 0, "harvest_from": ["Lady's Mantle"], "past_merchant_listing": {
                "place": "Three Brothers Trade Goods", "vendor": "Tertullian Verus",
                "vendor_ref": "0001D20A", "gold_each": 10,
            }},
            {"name": "Cairn Bolete Cap", "count": 0, "harvest_from": ["Cairn Bolete"]},
        ],
        "gather": "Free source: survey \"Lady's Mantle\" to find one nearby, go_to it and activate to "
                  "harvest. A plant can yield nothing; try another. Buy only if no plant is reachable.",
    }
    session.cur["possessions"]["items"].append(dict(ft=25, id="00000011", count=3))
    assert _recipe(session)["recipe"]["missing_distinct_ingredients"] == 1
    session.cur["possessions"]["items"].append(dict(ft=25, id="00000010", count=1))
    assert _recipe(session)["recipe"]["missing_distinct_ingredients"] == 0


@pytest.mark.parametrize("change", [
    {"side": "inventory"}, {"label": "Dried " + _LEAF}, {"category": "Potions"}, {"duplicate": True},
])
def test_false_listing_is_ignored(change):
    session = _session()
    _merchant(session, **change)
    assert all("past_merchant_listing" not in row for row in _recipe(session)["rows"])


def test_partial_pack_and_duplicate_catalog_names_fail_closed():
    session = _session()
    _merchant(session)
    session.magic.ingredients["00000013"] = (_LEAF.upper(), [_EFFECT], [])
    assert all("past_merchant_listing" not in row for row in _recipe(session)["rows"])
    session.cur["possessions"]["items_complete"] = False
    reply = _recipe(session)
    assert "recipe" not in reply
    assert all(row["count"] is None for row in reply["rows"])


def test_only_rank_visible_effects_in_a_pair_and_no_shared_detriment():
    session = _session()
    harm = dict(_EFFECT, code="DAMAGE", effect="Damage Health", hostile=True, detrimental=True)
    session.magic.ingredients["00000010"] = (_LEAF, [harm, _EFFECT], [])
    session.magic.ingredients["00000011"] = ("Cairn Bolete Cap", [_EFFECT, harm], [])
    for rank in (11, 25):
        session.saved_stats["skills"]["Alchemy"] = rank
        assert _recipe(session)["recipe"]["status"] == "no_known_pair"


def test_loaded_plant_is_separate_from_a_historical_listing():
    session = _session()
    _merchant(session)
    session.magic.harvests = {"00000090": ("00000011", "Cairn Bolete")}
    plant = dict(ft=31, ref="00000091", base="00000090", pos=[3, 4, 12])
    session.cur.update(pos=[0, 0, 0], nearby=[plant])

    recipe = _recipe(session)["recipe"]
    assert recipe["without_observed_source"] == 0
    assert recipe["ingredients"][1]["possible_harvest"] == {
        "ref": "00000091", "name": "Cairn Bolete", "distance": 13,
    }
    session.progress.plants.append("00000091")
    assert _recipe(session)["recipe"]["without_observed_source"] == 1


def test_recipe_prefers_wild_plants_over_shop_only_or_unsourced_ingredients():
    session = _session()
    _merchant(session, label="Void Essence")
    # Void Essence has no plant. Only a shop sells it, so the wild pair wins.
    session.magic.ingredients["00000014"] = ("Void Essence", [_EFFECT], [])
    names = [row["name"] for row in _recipe(session)["recipe"]["ingredients"]]
    assert sorted(names) == ["Cairn Bolete Cap", _LEAF]


def test_distant_wild_plants_are_out_of_reach_and_not_a_gather_errand(monkeypatch):
    from vibqa.play import vision

    session = _session()
    session.world = object()
    walks = {"lady's mantle": 2500, "cairn bolete": 190000}

    def survey(_session, plant):
        return [dict(type="FLOR", name=plant, estimated_walk=walks[plant.casefold()])]

    monkeypatch.setattr(vision, "survey", survey)
    recipe = _recipe(session)["recipe"]
    rows = {row["name"]: row for row in recipe["ingredients"]}
    assert rows["Cairn Bolete Cap"]["nearest_plant_walk"] == 190000
    assert "Lady's Mantle" in recipe["gather"] and "out_of_reach" in recipe
    walks["cairn bolete"] = 3000
    session._plant_walks.clear()
    assert "out_of_reach" not in _recipe(session)["recipe"]


def test_carried_pairs_list_what_can_be_brewed_now():
    fatigue = dict(_EFFECT, effect="Restore Fatigue", code="REFA")
    harm = dict(_EFFECT, effect="Damage Health", code="DGHE", hostile=True, detrimental=True)
    ingredients = {
        "01": ("Aloe Vera Leaves", [fatigue], []),
        "02": ("Potato", [fatigue], []),
        "03": ("Nightshade", [harm], []),
        "04": ("Deathbell", [harm], []),
        "05": ("Lavender Sprig", [dict(_EFFECT, effect="Resist Fire", code="RSFI")], []),
    }
    counts = dict.fromkeys(ingredients, 1)
    pairs = belongings.carried_pairs(ingredients, counts, 1)
    assert pairs == [{"ingredients": ["Aloe Vera Leaves", "Potato"], "effects": ["Restore Fatigue"]}]
    session = _session()
    reply = _recipe(session)
    assert reply["carried_pairs"] == "No two carried ingredients share an effect you know yet."


@pytest.mark.parametrize("leaves,caps,ready", [(12, 4, False), (12, 10, True)])
def test_each_carried_pair_says_how_many_and_whether_brew_takes_it(leaves, caps, ready):
    session = _session()  # AI-845
    session.cur["possessions"]["items"] += [
        dict(ft=25, id="00000010", count=leaves), dict(ft=25, id="00000011", count=caps)]
    reply = _recipe(session)
    assert reply["carried_pairs"] == [{
        "ingredients": [_LEAF, "Cairn Bolete Cap"], "effects": ["Restore Health"], "carried": [leaves, caps],
        "brew_takes_it": ready}]
    assert reply.get("a_batch_takes") == (None if ready else "10 of each")


def test_carried_pairs_do_not_match_different_restore_attribute_targets():
    agility = dict(_EFFECT, effect="Restore Attribute", code="REST", attribute="Agility")
    personality = dict(_EFFECT, effect="Restore Attribute", code="REST", attribute="Personality")
    fatigue = dict(_EFFECT, effect="Restore Fatigue", code="REFA")
    ingredients = {
        "01": ("Fly Amanita Cap", [agility], []),
        "02": ("Lavender Sprig", [personality], []),
        "03": ("Aloe Vera Leaves", [fatigue], []),
        "04": ("Potato", [fatigue], []),
    }
    counts = dict.fromkeys(ingredients, 1)
    assert belongings.carried_pairs(ingredients, counts, 2) == [
        {"ingredients": ["Aloe Vera Leaves", "Potato"], "effects": ["Restore Fatigue"]},
    ]
    # The same targeted attribute is a genuine match and keeps its target in the preview.
    ingredients["04"] = ("Potato", [dict(agility)], [])
    assert belongings.carried_pairs(ingredients, counts, 2) == [
        {"ingredients": ["Fly Amanita Cap", "Potato"], "effects": ["Restore Attribute Agility"]},
    ]


def test_inventory_category_search_uses_the_item_type():
    session = _session()
    ingredients = belongings.query(session, dict(topic="inventory", query=" Ingredients "))
    apparatus = belongings.query(session, dict(topic="inventory", query="apparatuses"))
    assert [r["name"] for r in ingredients["rows"]] == ["Flax Seeds"]
    assert [r["name"] for r in apparatus["rows"]] == ["Novice Mortar & Pestle"]
