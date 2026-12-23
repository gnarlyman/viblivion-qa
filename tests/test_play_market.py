"""AI-364: what will never be used is sold in one action; what is worn or needed never is."""

from types import SimpleNamespace

import pytest

from vibqa.play import apparel, loot, market, preparation, skills

NAMES = {"0000000F": "Gold", "0000000C": "Repair Hammer", "00000001": "Iron Arrow", "00000002": "Fur Boots",
         "00000003": "Steel Boots", "00000004": "Iron Mace", "00000005": "Club", "00000006": "Shirt",
         "00000007": "Amulet", "00000008": "Rat Meat", "00000009": "Steel Longsword"}
GEAR = apparel.Catalog(
    {"00000002": apparel.Piece("Fur Boots", 1 << 5, 1.5, 2.0, False, False),
     "00000003": apparel.Piece("Steel Boots", 1 << 5, 4.5, 10.5, False, True)},
    {"00000004": apparel.Weapon("Iron Mace", "Blunt", False, 11, 0.9, 150, 20, False),
     "00000005": apparel.Weapon("Club", "Blunt", False, 5, 0.9, 100, 8, False),
     "00000009": apparel.Weapon("Steel Longsword", "Blade", False, 12, 1.0, 200, 24, False)})


def _session(monkeypatch):
    monkeypatch.setattr(preparation, "useful_ingredients", lambda session: {"Lavender Sprig"})
    items = [("0000000F", 27, 34, 0), ("0000000C", 27, 2, 0), ("00000001", 34, 41, 0),
             ("00000002", 20, 1, 0), ("00000003", 20, 1, 1), ("00000004", 33, 1, 0),
             ("00000005", 33, 2, 0), ("00000006", 22, 1, 0),
             ("00000007", 22, 1, 0), ("00000008", 25, 22, 0), ("00000009", 33, 1, 1)]
    prices = {f: dict(base_value=v, weight=w, enchanted=e, scripted=False) for f, v, w, e in (
        ("00000002", 5, 2.0, False), ("00000005", 3, 8.0, False), ("00000006", 1, 1.0, False),
        ("00000007", 500, 1.0, True))}
    return SimpleNamespace(
        apparel=GEAR, commerce=prices, seq=0, opt=SimpleNamespace(width=1, height=1),
        magic=SimpleNamespace(ingredients={"00000008": ("Rat Meat", [], [])}, describe=lambda f: {}),
        name_of=lambda ref, base: NAMES.get(base), cur={"mode": 2, "possessions": {
            "items_complete": True,
            "items": [dict(id=i, ft=ft, count=n, equipped=bool(e)) for i, ft, n, e in items]}})


def test_what_will_never_be_used(monkeypatch):
    # The better mace stays to train Strength. The amulet is enchanted, and the steel boots are worn.
    # A club stays as well: the weakest weapon gives the most practice.
    # So do the fur boots: light pieces are worn while Blunt is trained.
    goods = {"Iron Arrow", "Shirt", "Rat Meat"}
    assert set(market.unused(_session(monkeypatch))) == goods


def test_sell_answers_the_shop_and_leaves_what_it_does_not_buy(monkeypatch):
    s = _session(monkeypatch)
    shop = {"screen": "list", "item": None, "gold": 34}
    buys = {"Fur Boots": 4, "Club": 2, "Iron Arrow": 20}

    def rows():
        return [NAMES[i["id"]] for i in s.cur["possessions"]["items"] if i["id"] != "0000000F"]

    def menu_of(session):
        if shop["screen"] == "list":
            opts = [dict(i=n, label=x, stats={"value": 1}) for n, x in enumerate([*rows()])]
            opts.append(dict(i=99, label="Weapons tab"))
            return {"kind": "container", "showing": "inventory", "options": opts,
                    "barter": {"your_gold": shop["gold"], "merchant_gold": 500},
                    "text": ["Sell All", "Apparel", "500", "Seed-Neeus", "34"]}
        if shop["screen"] == "quantity":
            return {"kind": "quantity", "options": [dict(i=0, label="Ok"), dict(i=1, label="Cancel")]}
        return {"kind": "message", "text": [f"Sell {shop['item']} for 9 gold?"],
                "options": [dict(i=0, label="Yes"), dict(i=1, label="No")]}

    def menu_select(session, i):
        if i == 99:
            return {"outcome": "clicked", "steps": 1, "frames": 1}
        if shop["screen"] == "list":
            shop["item"] = rows()[i]
            assert shop["item"] in ("Iron Arrow", "Shirt", "Rat Meat")
            if shop["item"] in buys:
                shop["screen"] = "quantity" if shop["item"] == "Iron Arrow" else "ask"
        elif shop["screen"] == "quantity":
            shop["screen"] = "ask"
        else:
            assert i == 0
            shop["gold"] += buys[shop["item"]]
            s.cur["possessions"]["items"] = [
                r for r in s.cur["possessions"]["items"] if NAMES[r["id"]] != shop["item"]]
            shop["screen"] = "list"
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    monkeypatch.setattr(loot, "_menu", menu_of)
    monkeypatch.setattr(skills, "menu_select", menu_select)
    out = market.sell(s)
    assert out["outcome"] == "done" and out["sold"] == {"Iron Arrow": 41}
    assert out["gold_gained"] == 20 and set(out["not_bought_here"]) == {"Shirt", "Rat Meat"}
    assert set(market.refusals(s)["Seed-Neeus"]) == {"Shirt", "Rat Meat"}


def test_the_pile_names_who_buys_it_and_who_would_not(monkeypatch):
    s = _session(monkeypatch)
    s.commerce["00000001"] = dict(base_value=2, weight=0.1, enchanted=False, scripted=False)  # 82 gold
    heap = market.pile(s)
    assert heap["buyer"] == "weapon merchant" and "refused_by" not in heap
    market.refusals(s)["Seed-Neeus"] = ["Iron Arrow"]
    assert market.pile(s)["refused_by"] == ["Seed-Neeus"]


def test_sell_needs_an_open_shop(monkeypatch):
    s = _session(monkeypatch)
    monkeypatch.setattr(loot, "_menu", lambda session: {})
    assert market.sell(s)["outcome"] == "no_shop"


@pytest.mark.parametrize("name,sold", [
    ("Iron Arrow", True), ("Arrow of Harm", False), ("Rose of Sithis", False)])
def test_only_plain_arrows_are_for_sale(name, sold):
    assert bool(market.PLAIN_ARROW.search(name)) is sold


def test_steel_taken_off_for_training_is_neither_stored_nor_sold():
    steel, iron = "000000C1", "000000C2"
    gear = apparel.Catalog({steel: apparel.Piece("Steel Cuirass", 4, 11.25, 35.0, False, True),
                            iron: apparel.Piece("Iron Cuirass", 4, 10.0, 30.0, False, True)}, {})
    s = SimpleNamespace(apparel=gear, cur={"possessions": {"items": [
        dict(id=f, ft=20, count=1, equipped=False) for f in (steel, iron)]}})
    assert market.kept(s) == {steel} and market.spare(s) == [(30.0, "Iron Cuirass")]
