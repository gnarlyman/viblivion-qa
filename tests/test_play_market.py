"""AI-364: what will never be used is sold in one action; what is worn or needed never is."""

import struct
from dataclasses import replace
from types import SimpleNamespace

import pytest

from vibqa.play import apparel, dialogue_gates, lands, loot, market, preparation, skills, world, world_map
from vibqa.play.ui import holdings

NAMES = {"0000000F": "Gold", "0000000C": "Repair Hammer", "00000001": "Iron Arrow", "00000002": "Fur Boots",
         "00000003": "Steel Boots", "00000004": "Iron Mace", "00000005": "Club", "00000006": "Shirt",
         "00000007": "Amulet", "00000008": "Rat Meat", "00000009": "Steel Longsword"}
GEAR = apparel.Catalog(
    {"00000002": apparel.Piece("Fur Boots", 1 << 5, 1.5, 2.0, False, False),
     "00000003": apparel.Piece("Steel Boots", 1 << 5, 4.5, 10.5, False, True),
     "00000007": apparel.Piece("Amulet", 1 << 8, 0.0, 1.0, True)},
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
        ("00000002", 5, 2.0, False), ("00000004", 25, 20.0, False),
        ("00000005", 3, 8.0, False), ("00000006", 1, 1.0, False),
        ("00000007", 500, 1.0, True))}
    return SimpleNamespace(
        saved_stats={"skills": {"Blade": 50, "Blunt": 20, "Heavy Armor": 40}},
        apparel=GEAR, commerce=prices, seq=0, opt=SimpleNamespace(width=1, height=1),
        magic=SimpleNamespace(ingredients={"00000008": ("Rat Meat", [], [])}, describe=lambda f: {}),
        name_of=lambda ref, base: NAMES.get(base), cur={"mode": 2, "top_menu": 1008, "possessions": {
            "items_complete": True,
            "items": [dict(id=i, ft=ft, count=n, equipped=bool(e)) for i, ft, n, e in items]}})


def test_what_will_never_be_used(monkeypatch):
    # One club stays to train Blunt: the weakest weapon gives the most practice, and one is enough for that.
    # So do the fur boots: light pieces are worn while the heavy ones would raise the level.
    # The amulet is enchanted, and does nothing for her.
    goods = {"Iron Arrow", "Shirt", "Rat Meat", "Club", "Iron Mace", "Amulet"}
    s = _session(monkeypatch)
    out = market.unused(s)
    assert set(out) == goods and out["Club"]["count"] == 1 and "enough" in out["Club"]["why"]
    s.bonus_gear = {"00000007": [{"effect": "Fortify Attribute", "attribute": "Strength", "magnitude": 4}]}
    assert "Amulet" not in market.unused(s)
    s.saved_stats["skills"].update({"Blunt": 100, "Heavy Armor": 100})  # nothing left to train
    assert {"Fur Boots", "Club"} <= set(market.unused(s))


def test_a_heavy_mace_is_no_practice_weapon_and_a_ring_always_fits(monkeypatch):
    # life_01_035 and onward_try_038 each carried one of 43, and left everything they found where it was.
    s = _session(monkeypatch)
    mace = apparel.Weapon("Dremora Mace", "Blunt", False, 12, 0.9, 200, 43, False)
    s.apparel = apparel.Catalog(GEAR.by_id, {**GEAR.weapons, "0000000A": mace})
    s.name_of = lambda ref, base: {**NAMES, "0000000A": "Dremora Mace"}.get(base)
    s.commerce["0000000A"] = dict(base_value=40, weight=43.0, enchanted=False, scripted=False)
    pack = s.cur["possessions"]
    pack["items"].append(dict(id="0x0000000A", ft=33, count=1, equipped=False))
    assert "0000000A" not in market.kept(s) and market.unused(s)["Dremora Mace"]["count"] == 1
    pack["items"] = [i for i in pack["items"] if i["id"] not in ("00000004", "00000005")]
    pack.update(carry_weight=100.0, carry_capacity=260.0)
    s.saved_stats["skills"]["Blunt"] = 20
    row = {"category": "Weapons", "label": "Dremora Mace", "stats": dict(weight=43, value=40, condition=100)}
    s.magic, held = None, loot._Pack(s)
    assert "Blunt" not in held.trained and loot.wanted(s, row, held) is None
    club = {**row, "label": "Club", "stats": dict(weight=8, value=3, condition=100)}
    assert loot.wanted(s, club, held) == "practice weapon"
    pack["carry_weight"] = 253.25
    ring = {"category": "Clothing", "label": "Gold Ring", "stats": dict(weight=0.1, value=60)}
    assert loot.wanted(s, club, loot._Pack(s)) is None and loot.wanted(s, ring, loot._Pack(s)) == "valuable"
    pack["carry_weight"] = 259.5
    assert loot.wanted(s, ring, loot._Pack(s)) is None


def test_sell_answers_the_shop_and_leaves_what_it_does_not_buy(monkeypatch):
    s = _session(monkeypatch)
    shop = {"screen": "list", "item": None, "gold": 34}
    buys = {"Fur Boots": 4, "Club": 2, "Iron Arrow": 20}
    slider = []
    monkeypatch.setattr(skills, "set_quantity", lambda session, n: slider.append(n) or {
        "outcome": "set", "steps": 0, "frames": 0})

    def rows():
        return [NAMES[i["id"]] for i in s.cur["possessions"]["items"] if i["id"] != "0000000F"]

    def menu_of(session):
        if shop.get("notice"):
            return {"kind": "generic", "text": ["You are now an Apprentice of Mercantile."],
                    "options": [dict(i=0, label="Ok")]}
        if shop["screen"] == "list":
            opts = [dict(i=n, label=x, stats={"value": 1}) for n, x in enumerate([*rows()])]
            opts.append(dict(i=99, label="Weapons tab"))
            return {"kind": "container", "showing": "inventory", "options": opts,
                    "barter": {"your_gold": shop["gold"], "merchant_gold": 500},
                    "text": ["Sell All", "Apparel", "500", "Seed-Neeus", "34"]}
        if shop["screen"] == "quantity":
            return {"kind": "quantity", "text": ["41" if shop["item"] == "Iron Arrow" else "2"],
                    "options": [dict(i=0, label="Ok"), dict(i=1, label="Cancel")]}
        return {"kind": "message", "text": [f"Sell {shop['item']} for 9 gold?"],
                "options": [dict(i=0, label="Yes"), dict(i=1, label="No")]}

    def menu_select(session, i):
        if i == 99 or shop.pop("notice", False):
            return {"outcome": "clicked", "steps": 1, "frames": 1}
        if shop["screen"] == "list":
            shop["item"] = rows()[i]
            assert shop["item"] in ("Iron Arrow", "Shirt", "Rat Meat", "Club", "Iron Mace", "Amulet")
            if shop["item"] in buys:
                shop["screen"] = "quantity"
        elif shop["screen"] == "quantity":
            shop["screen"] = "ask"
        else:
            assert i == 0
            shop["gold"] += buys[shop["item"]]
            shop["notice"] = shop["item"] == "Iron Arrow"  # a new rank does not end the sale (AI-748)
            s.cur["possessions"]["items"] = [
                {**r, "count": 1} if shop["item"] == NAMES[r["id"]] == "Club" else r
                for r in s.cur["possessions"]["items"]
                if NAMES[r["id"]] != shop["item"] or shop["item"] == "Club"]
            shop["screen"] = "list"
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    monkeypatch.setattr(loot, "_menu", menu_of)
    monkeypatch.setattr(skills, "menu_select", menu_select)
    out = market.sell(s)
    assert out["outcome"] == "done" and out["sold"] == {"Iron Arrow": 41, "Club": 1}
    assert slider == [1]  # one of the two clubs, and all of the arrows
    left = {"Shirt", "Rat Meat", "Iron Mace", "Amulet"}
    assert out["gold_gained"] == 22 and set(out["not_bought_here"]) == left
    assert set(market.refusals(s)["Seed-Neeus"]) == left


def test_the_pile_names_who_buys_it_and_who_would_not(monkeypatch):
    s = _session(monkeypatch)
    s.commerce["00000001"] = dict(base_value=2, weight=0.1, enchanted=False, scripted=False)  # 82 gold
    del s.commerce["00000007"]  # no price, no sale
    heap = market.pile(s)
    assert heap["buyer"] == "weapon merchant" and "refused_by" not in heap
    market.refusals(s)["Seed-Neeus"] = ["Iron Arrow", "Club", "Iron Mace"]
    assert market.pile(s)["refused_by"] == ["Seed-Neeus"]


def test_one_smith_takes_armor_and_weapons(monkeypatch):
    # shara_after_018 carried 25 weight of chainmail and 14 of steel. As two piles neither was worth a trip.
    s = _session(monkeypatch)
    row = {"why": "", "count": 1}
    monkeypatch.setattr(market, "unused", lambda session: {
        "Chainmail Cuirass": dict(row, buyer="armor merchant", value=20, weight=18.0),
        "Steel Longsword": dict(row, buyer="weapon merchant", value=10, weight=14.0),
        "Shirt": dict(row, buyer="clothing merchant", value=1, weight=1.0)})
    assert market.pile(s) is None and market.advice(s) == ""
    smith = {"offers": ["Weapon merchant", "Armor merchant", "Repair service"]}
    s.world = world.World({}, {}, [], {}, {"00000001": smith, "00000002": {"offers": ["Clothing merchant"]}})
    heap = market.pile(s)
    assert heap["things"] == ["1 Chainmail Cuirass", "1 Steel Longsword"] and heap["weight"] == 32
    assert market.advice(s).startswith("To sell: 1 Chainmail Cuirass, 1 Steel Longsword. Worth about 30 gold")


def test_a_missing_piece_is_bought_with_what_the_rest_of_the_list_leaves(monkeypatch):
    # life_01 stood before a steel shield at 174 gold with 404, and was sent on to the next smith.
    needs = {"hammers": {"have": 5}, "heal_spell": {"met": True}, "shield_spell": {"met": True}}
    monkeypatch.setattr(market.readiness, "report", lambda session, obs: {"needs": needs})
    s = SimpleNamespace(cur={})
    assert market.afford(s, 404) == 404 - market.PURSE - 5 * market.readiness.HAMMER_PRICE
    needs["heal_spell"]["met"] = False  # the spell comes first
    assert market.afford(s, 404) == market.SHARE * 404


def test_practice_gear_is_packed_away_after_the_herbs(monkeypatch):
    # onward_try: 80 weight too much for Kvatch, and 45 of it clubs, a mace, daggers and the light outfit.
    s = _session(monkeypatch)
    s.world, s._packing = None, True
    s.cur["possessions"].update(carry_weight=190.0, carry_capacity=250.0)
    assert list(market.to_pack(s))[:4] == ["Rat Meat", "Iron Mace", "Club", "Fur Boots"]
    s.cur["possessions"]["carry_weight"] = 150.0  # one mace is enough
    assert list(market.to_pack(s)) == ["Rat Meat", "Iron Mace"]
    s._packing = False
    assert market.to_pack(s) == {}


def test_brews_nobody_drinks_are_packed_away_last(monkeypatch):
    # AI-414: life_01_026 was 1.15 too heavy for Kvatch, with 27 potions she had only brewed for practice.
    s = _session(monkeypatch)
    s.world, s._packing = None, True
    brews = {"FF000D82": "Restore Fatigue", "FF000F4B": "Restore Fatigue", "FF000F50": "Restore Health",
             "FF000F51": "Fortify Health"}
    known, named = s.magic.describe, s.name_of
    s.magic.describe = lambda fid: {"name": brews[fid], "effects": [
        {"effect": brews[fid], "detrimental": False}]} if fid in brews else known(fid)
    s.name_of = lambda ref, base: brews.get(base) or named(ref, base)
    pack = s.cur["possessions"]
    pack["items"] += [dict(id=f"0x{fid}", ft=40, count=6, equipped=False) for fid in brews]
    pack.update(carry_weight=250.0, carry_capacity=250.0)
    out = market.to_pack(s)
    assert list(out)[-1] == "Fortify Health" and out["Fortify Health"] == ("FF000F51", 6)
    assert "Restore Health" not in out and "Restore Fatigue" not in out  # drunk, and two rows of one name


@pytest.mark.parametrize("carried, declined", [({}, []), ({"Fur Boots": {"count": 1}}, ["Fur Boots"])])
def test_with_nothing_to_sell_she_does_not_page_through_the_shop(monkeypatch, carried, declined):
    """AI-540: 40 clicks at Borba's, twice."""
    s = _session(monkeypatch)
    monkeypatch.setattr(loot, "_menu", lambda session: {
        "kind": "container", "barter": {"your_gold": 34, "merchant_gold": 500}, "options": [],
        "text": ["Sell All", "500", "Seed-Neeus", "34"]})
    monkeypatch.setattr(market, "unused", lambda session: carried)
    market.refusals(s)["Seed-Neeus"] = declined
    out = market.sell(s)
    assert (out["outcome"], out["steps"]) == ("nothing_to_sell", 0)


def test_sell_needs_an_open_shop(monkeypatch):
    s = _session(monkeypatch)
    monkeypatch.setattr(loot, "_menu", lambda session: {})
    assert market.sell(s)["outcome"] == "no_shop"


@pytest.mark.parametrize("name,sold", [
    ("Iron Arrow", True), ("Arrow of Harm", False), ("Rose of Sithis", False)])
def test_only_plain_arrows_are_for_sale(name, sold):
    assert bool(holdings.PLAIN_ARROW.search(name)) is sold


def test_steel_taken_off_for_training_is_neither_stored_nor_sold():
    steel, iron = "000000C1", "000000C2"
    gear = apparel.Catalog({steel: apparel.Piece("Steel Cuirass", 4, 11.25, 35.0, False, True),
                            iron: apparel.Piece("Iron Cuirass", 4, 10.0, 30.0, False, True)}, {})
    s = SimpleNamespace(apparel=gear, cur={"possessions": {"items": [
        dict(id=f, ft=20, count=1, equipped=False) for f in (steel, iron)]}})
    assert market.kept(s) == {steel} and market.spare(s) == [(30.0, "Iron Cuirass")]


def test_practice_potions_are_for_sale_and_healing_ones_are_not(monkeypatch):
    # nat_01_zk carried about 65 home-made potions. They have IDs of their own, so no name was found for them.
    s = _session(monkeypatch)
    brews = {"FF000D82": "Restore Fatigue", "FF000F4B": "Restore Fatigue", "FF000F50": "Restore Health"}
    s.magic = SimpleNamespace(ingredients={}, describe=lambda fid: {
        "name": brews.get(fid), "kind": "potion", "effects": [{"effect": brews.get(fid)}]})
    s.name_of = lambda ref, base: brews.get(base) or NAMES.get(base)
    s.cur["possessions"]["items"] = [
        dict(id=f, ft=40, count=n) for f, n in zip(brews, (10, 4, 6), strict=True)]
    found = market.unused(s)
    assert set(found) == {"Restore Fatigue"} and found["Restore Fatigue"]["count"] == 14
    assert market.pile(s)["base_value"] == 14 * holdings.BREW_VALUE


def test_every_stack_of_one_name_is_sold(monkeypatch):
    """Eight brews were all called Restore Fatigue. After two of them the rest counted as refused."""
    s = _session(monkeypatch)
    stacks = [(7, 4), (5, 7), (4, 10), (3, 5), (2, 1)]
    gold = [100]
    ids = {n: f"FF00000{n:X}" for _, n in stacks}
    names = s.name_of
    s.name_of = lambda ref, base: "Restore Fatigue" if base in ids.values() else names(ref, base)

    def carried():
        s.cur["possessions"]["items"] = [dict(id="0000000F", ft=27, count=gold[0])] + [
            dict(id=ids[n], ft=40, count=n) for _, n in stacks]

    carried()
    monkeypatch.setattr(holdings, "leaving", lambda pack: [
        (replace(r, role="sell"), "Restore Fatigue", False) for r in pack.rows if r.form_id in ids.values()])
    monkeypatch.setattr(market, "unused", lambda session: {"Restore Fatigue": {
        "count": sum(n for _, n in stacks)}} if stacks else {})

    def menu_of(session):
        rows = [dict(i=i, label="Restore Fatigue", stats={"value": v, "count": n})
                for i, (v, n) in enumerate(stacks)]
        return {"kind": "container", "showing": "inventory", "text": ["Potions", "800", "Seed-Neeus", "100"],
                "options": [*rows, dict(i=99, label="Weapons tab")], "barter": {"your_gold": gold[0]}}

    def menu_select(session, i):
        if i != 99:
            gold[0] += stacks[i][0] * stacks[i][1]
            stacks.pop(i)
            carried()
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    monkeypatch.setattr(loot, "_menu", menu_of)
    monkeypatch.setattr(skills, "menu_select", menu_select)
    out = market.sell(s)
    assert not stacks and out["gold_gained"] == 28 + 35 + 40 + 15 + 2 and "not_bought_here" not in out



def test_the_stops_of_another_land_do_not_count(monkeypatch):
    """In The Fringe the map has one stop, the door home. batch1_neutral_117 came out of it and set out on
    foot for the Imperial City, 120,000 units away (AI-906)."""
    ways = {"Door to Cyrodiil": 120969.0, "Imperial City Market District": 2417.0}
    world = SimpleNamespace(
        worldspace=lambda cell: {"1": "0000003C", "2": "0002C108", "3": "00011F7B"}.get(cell),
        walks_to=lambda here, pos, place, spot, stops: (120896.0, {n: ways[n] for n in stops}))
    s = SimpleNamespace(world=world, lands={"0002C108": "0000003C", "00011F7B": "00009F18"},
                        cur={"cell_id": "1", "pos": [0, 0, 0]}, map_stops=["Door to Cyrodiil"])
    shop = {"cell": "9", "pos": [1, 1, 0]}
    s.map_stops_of = "00009F18"
    assert world_map.stops_here(s) is None and world_map.spares(s, shop, 12000.0)  # so she looks again
    s.map_stops_of = "0000003C"
    assert not world_map.spares(s, shop, 12000.0)  # looked at here, and nothing is nearer
    s.map_stops = list(ways)
    for cell in ("1", "2", "4"):  # a walled city shares the map, and a house is in no land
        s.cur["cell_id"] = cell
        assert world_map.stops_here(s) == list(ways)
    s.cur["cell_id"] = "3"
    assert world_map.stops_here(s) is None


def test_the_land_whose_map_a_place_uses_comes_from_its_record(tmp_path):
    def rec(kind, ref, *subs):
        body = b"".join(tag + struct.pack("<H", len(d)) + d for tag, d in subs)
        return kind + struct.pack("<IIII", len(body), 0, ref, 0) + body

    def group(label, body):
        return b"GRUP" + struct.pack("<I", 20 + len(body)) + label + struct.pack("<II", 0, 0) + body

    esm = tmp_path / "Oblivion.esm"
    esm.write_bytes(
        rec(b"TES4", 0) + group(b"CELL", b"x" * 7) + group(
            b"WRLD", rec(b"WRLD", 0x3C, (b"EDID", b"Tamriel\0")) + group(b"\x3c\0\0\0", b"y" * 31)
            + rec(b"WRLD", 0x3633E, (b"EDID", b"ChorrolWorld\0"), (b"WNAM", struct.pack("<I", 0x3C)))))
    assert lands.load(esm) == {"0003633E": "0000003C"}


def test_a_far_place_is_reached_on_the_map(monkeypatch):
    from types import SimpleNamespace

    from vibqa.play import preparation, world_map
    from vibqa.play.world import World, _Cell, _Record

    hub = 60
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    cells = {1: _Cell("", hub, None), 2: _Cell("Leyawiin", 50, None), 3: _Cell("Guild", None, None),
             4: _Cell("Guild Upstairs", None, None), 5: _Cell("Undertow Cavern", None, None)}

    def door(ref, cell, x, link):
        return _Record(ref, cell, "DOOR", "", (x, 0, 0), link)

    world = World(cells, {hub: "Tamriel", 50: "Leyawiin"}, [
        door(10, 1, 300000, 11), door(11, 2, 0, 10), door(12, 2, 900, 13), door(13, 3, 0, 12),
        door(14, 3, 50, 15), door(15, 4, 0, 14), door(16, 1, 290000, 17), door(17, 5, 0, 16),
        _Record(20, 1, "PLACE", "Leyawiin - West Gate", (300100, 0, 0)),
        _Record(21, 1, "PLACE", "Undertow Cavern", (290100, 0, 0)),
        _Record(22, 1, "PLACE", "Chorrol North Gate", (500, 0, 0)),
    ])
    s = SimpleNamespace(goal={}, world=world, cur={"cell_id": "1", "cflags": 0, "pos": [0, 0, 0]})
    guild = {"cell": "4", "pos": [5, 5, 0]}  # two rooms behind the city gate
    cave = {"cell": "5", "pos": [9, 9, 0]}
    assert preparation.by_map(s, guild)  # the map has not been looked at yet
    assert not preparation.by_map(s, {"pos": [9000, 0, 0]})  # in sight, so it names no cell
    assert preparation.by_map(s, {"pos": [13000, 0, 0]})
    stops = ["Leyawiin - West Gate", "Undertow Cavern", "Chorrol North Gate"]
    assert world_map._near(s, guild, stops, preparation.FAR) == ["Leyawiin - West Gate", "Undertow Cavern"]
    assert world_map._near(s, cave, stops, preparation.FAR)[0] == "Undertow Cavern"
    s.map_stops = stops
    assert preparation.by_map(s, cave)
    assert not preparation.by_map(s, {"cell": "1", "pos": [13000, 0, 0]})  # no stop near that
    # "On foot" is meant for a road away. rt_shara_52 set out across the whole land with it (AI-706).
    assert preparation.by_map(s, cave, on_foot=True)
    near = {"cell": "1", "pos": [30000, 0, 0]}
    s.map_stops = None
    assert preparation.by_map(s, near) and not preparation.by_map(s, near, on_foot=True)
    s.map_stops = stops
    s.cur.update(cell_id="2")  # in the streets of Leyawiin, where the map works too
    assert not preparation.by_map(s, guild)
    s.map_stops = ["Chorrol North Gate"]
    assert preparation.by_map(s, {"cell": "1", "pos": [700, 0, 0]})
    # Every part of the story, not only the preparing. In a plane of Oblivion no map takes her anywhere.
    monkeypatch.setattr(preparation, "active", lambda goal: False)
    assert not preparation.by_map(s, {"cell": "1", "pos": [700, 0, 0]})
    s.new_game = True
    assert preparation.by_map(s, {"cell": "1", "pos": [700, 0, 0]})
    world._worlds[50] = "Plane of Oblivion"
    cells[2] = cells[2]._replace(name="")
    assert not preparation.by_map(s, {"cell": "1", "pos": [700, 0, 0]})


def test_a_journey_that_begins_beside_an_enemy_still_takes_the_map(monkeypatch):
    # vanilla_new_good_008 ran from a bandit who gave up after seconds, and then walked nine minutes.
    from types import SimpleNamespace

    from vibqa.play import preparation, trip, world_map

    bandit = {"ref": "0x00000009", "base": "0x0000000A", "ft": 35, "pos": [300.0, 0.0, 0.0], "hostile": 1,
              "dead": 0, "hp": 50.0}
    s = SimpleNamespace(new_game=True, world=SimpleNamespace(place=lambda cell: "Tamriel"),
                        cur={"mode": 1, "cell_id": "1", "cflags": 0, "pos": [0.0, 0.0, 0.0],
                             "nearby": [bandit]})
    monkeypatch.setattr(world_map, "spares", lambda session, hit, saves: True)
    assert preparation.by_map(s, {"name": "Cheydinhal"})
    real, asked = world_map.travel, []

    def travel(session, query, to, saves):
        asked.append(bool(session.cur["nearby"]))
        return real(session, query, to, saves) if asked[-1] else {
            "outcome": "travelled", "place": query, "steps": 3, "frames": 90}

    def walk():
        assert s._map_refused_at == ([0.0, 0.0, 0.0], trip.AWAY)
        s.cur = {**s.cur, "nearby": []}
        return {"outcome": "map_again", "steps": 9, "frames": 300}

    monkeypatch.setattr(world_map, "travel", travel)
    out = preparation.ride(s, {"name": "Cheydinhal"}, walk)
    assert (out["outcome"], asked) == ("travelled", [True, False])


@pytest.mark.parametrize("looks,walks,ended,steps", [
    (["near", "travelled"], ["map_again"], "travelled", 3),
    (["near", "near"], ["map_again", "hostile_near"], "hostile_near", 4),
    (["near"] * 9, ["map_again"] * 8 + ["arrived"], "arrived", 18),
    (["no_stop_nearer"], ["arrived"], "arrived", 2)])
def test_a_refused_map_is_looked_at_again_on_the_way(monkeypatch, looks, walks, ended, steps):
    from types import SimpleNamespace

    from vibqa.play import preparation, trip, world_map

    s, marks = SimpleNamespace(cur={"pos": [1.0, 2.0, 3.0]}), []
    left, legs = iter(looks), iter(walks)

    def look(session, query, to, saves):
        how = next(left)
        return {"outcome": "refused_by_game" if how == "near" else how, "place": "Weynon Priory", "steps": 1,
                "frames": 100, **({"enemies_near": True} if how == "near" else {})}

    def walk():
        marks.append(s._map_refused_at)
        return {"outcome": next(legs), "steps": 1, "frames": 10, "took_on_the_way": {"Flax Seeds": 2}}

    monkeypatch.setattr(world_map, "travel", look)
    out = preparation.ride(s, {"name": "Weynon Priory"}, walk)
    assert (out["outcome"], out["steps"]) == (ended, steps) and s._map_refused_at is None
    assert out["took_on_the_way"] == {"Flax Seeds": 2 * len(marks)}
    # Only a refusal because of enemies asks for another look, from the second on each after the same way.
    assert marks == [([1.0, 2.0, 3.0], trip.AWAY * min(i + 1, 2)) if how == "near" else None
                     for i, how in enumerate(looks[:len(marks)])]


@pytest.mark.parametrize("beats,many,far,stops", [
    (True, False, 62.0, 2), (False, False, 62.0, 0), (True, True, 62.0, 0), (True, False, 2400.0, 0)])
def test_an_enemy_she_can_beat_comes_before_a_long_way_on_foot(monkeypatch, beats, many, far, stops):
    """vanilla_new_knight_055: a Minotaur came out of the cave behind her, and she walked 66,000 units."""
    from types import SimpleNamespace

    from vibqa.play import heels, preparation, prospects, world_map

    minotaur = {"ref": "0xFF009D6B", "base": "0x00009D6E", "ft": 36, "pos": [far, 0.0, 0.0], "hostile": 1,
                "dead": 0, "hp": 287.5}
    s = SimpleNamespace(cur={"mode": 1, "hp": 300.0, "pos": [0.0, 0.0, 0.0], "nearby": [minotaur]},
                        name_of=lambda ref, base: "Minotaur")
    monkeypatch.setattr(heels, "beatable", lambda session, obs, row: beats)
    monkeypatch.setattr(prospects, "too_much", lambda session: many)
    monkeypatch.setattr(world_map, "travel", lambda session, query, to, saves: {
        "outcome": "refused_by_game", "enemies_near": True, "steps": 3, "frames": 30})
    ends = [preparation.ride(s, {"name": "Whitmond Farm"}, lambda: {"outcome": "arrived", "frames": 13908})
            for _ in range(4)]
    assert [e["outcome"] for e in ends] == ["hostile_near"] * stops + ["arrived"] * (4 - stops)
    if stops:
        assert ends[0]["hostile"] == "FF009D6B" and "Minotaur (FF009D6B)" in ends[0]["hint"]
        assert ends[0]["frames"] == 30


def test_food_is_bought_to_brew_when_the_level_waits_for_intelligence(monkeypatch):
    from types import SimpleNamespace

    fatigue = [{"effect": "Restore Fatigue"}]
    heal = [{"effect": "Restore Health"}, *fatigue]
    magic = SimpleNamespace(ingredients={
        "000000A1": ("Apple", fatigue, []), "000000A2": ("Bread Loaf", fatigue, []),
        "000000A3": ("Ham", heal, [])})
    s = SimpleNamespace(magic=magic, cur={"possessions": {"items": [dict(id="000000A1", ft=25, count=5)]}})
    need = {"Intelligence": 2}
    monkeypatch.setattr(market.leveling, "current", lambda session: {})
    monkeypatch.setattr(market.leveling, "plan", lambda saved: {"need": need})
    monkeypatch.setattr(market.preparation, "mind_short", lambda session: bool(need))
    names, count = market.mind_food(s)
    assert names == {"Apple", "Bread Loaf"} and count == 2 * 2 * 7 - 5
    need.clear()
    assert market.mind_food(s) == (set(), 0)


def test_what_brews_with_the_piles_in_her_pack_is_bought_and_gathered(monkeypatch):
    # onward_try_016 had 24 Viper's Bugloss Leaves, and looked for bread and healing plants.
    from types import SimpleNamespace

    from vibqa.play import preparation

    def effect(name, bad=False):
        return {"effect": name, "code": name[:4], "hostile": False, "detrimental": bad}

    magic = SimpleNamespace(ingredients={
        "1": ("Bugloss", [effect("Resist Paralysis"), effect("Night-Eye")], ["Bugloss Plant"]),
        "2": ("Carrot", [effect("Restore Fatigue"), effect("Night-Eye")], ["Carrot Plant"]),
        "3": ("Silk", [effect("Burden", True), effect("Night-Eye")], []),
        "4": ("Rice", [effect("Restore Fatigue"), effect("Silence")], []),
        "5": ("Apple", [effect("Restore Fatigue"), effect("Damage Luck", True)], []),
        "6": ("Poison Root", [effect("Damage Luck", True)], ["Root"])})
    pack = {"1": 24, "4": 7}
    s = SimpleNamespace(magic=magic, saved_stats={"skills": {"Alchemy": 39}},
                        cur={"possessions": {"items": [dict(id=k, ft=25, count=n) for k, n in pack.items()]}})
    monkeypatch.setattr(preparation.belongings, "_ingredient_counts", lambda source: pack)
    monkeypatch.setattr(preparation, "mind_short", lambda session: True)
    assert preparation.mates(s) == {"Carrot": "Bugloss", "Silk": "Bugloss"}  # seven of rice can wait
    assert preparation.mates_note(s) == "Bugloss with Carrot, Silk"
    pack["2"] = 9  # she has what she needed
    assert "Carrot" not in preparation.mates(s)
    pack["1"] = 2
    assert preparation.mates(s)["Apple"] == "Carrot" and "Poison Root" not in preparation.mates(s)
    monkeypatch.setattr(preparation, "mind_short", lambda session: False)
    assert preparation.mates(s) == {}


@pytest.mark.parametrize("gold,trip", [(34, True), (929, False)])
def test_a_few_pelts_are_no_trip_for_someone_rich(monkeypatch, gold, trip):
    s = _session(monkeypatch)
    s.cur["possessions"]["items"][0]["count"] = gold
    monkeypatch.setattr(market, "unused", lambda session: {
        "Wolf Pelt": {"why": "goods", "count": 5, "buyer": "general merchant", "weight": 1.0, "value": 10}})
    assert bool(market.pile(s)) is trip


def test_quest_items_are_neither_sold_nor_stored(monkeypatch, tmp_path):
    # nat_01_zzzb: Burz lent it three weapons for The Desolate Mine. The game lets nobody store them.
    import struct

    from vibqa.play import commerce

    def rec(kind, fid, flags):
        return struct.pack("<4sIII4x", kind, 0, flags, fid)

    body = rec(b"WEAP", 5, 0x400) + rec(b"WEAP", 6, 0) + rec(b"WEAP", 7, 0x420)
    esm = tmp_path / "a.esm"
    esm.write_bytes(rec(b"TES4", 0, 0) + struct.pack("<4sI4sI4x", b"GRUP", 20 + len(body), b"WEAP", 0) + body)
    assert commerce.quest_items(esm) == {"00000005"}
    # rt_life_03 went back for the crystal she had just set into its nexus: it cannot be picked up (AI-577).
    fixed = "begin onActivate\n if isActionRef player == 1 ; hers\n  message \"It is fixed.\"\n endif\nend"
    assert commerce._fixed(fixed) and commerce._fixed('Begin OnActivate\n\tMessageBox "No."\nEnd')
    assert not commerce._fixed(fixed.replace("endif", " activate\n endif"))
    assert not commerce._fixed("begin onadd\n message \"Yours.\"\nend")
    s = _session(monkeypatch)
    before = set(market.unused(s)), {n for _, n in market.spare(s)}
    s.quest_items = {"00000006", *(i["id"] for i in s.cur["possessions"]["items"] if i["ft"] == 33)}
    assert before[0] - set(market.unused(s)) == {"Shirt", "Club", "Iron Mace"}
    assert not {n for _, n in market.spare(s)} & {NAMES[f] for f in s.quest_items if f in NAMES}


@pytest.mark.parametrize("stage, over, sold", [(20, False, False), (10, False, True), (20, True, True)])
def test_what_somebody_takes_for_an_open_quest_is_not_sold(monkeypatch, stage, over, sold):
    """batch1_neutral_211 brought two rare wines to Sinderion, who wanted them, and sold them to him first."""
    s, training = _session(monkeypatch), 0x18BA2A
    s.dialogue_gates = dialogue_gates.Gates(replies={"training": (
        dialogue_gates.Reply("sinderion", at=((training, 0, 20.0),), items=((0x6, 3, 1.0),), quest=training),
        dialogue_gates.Reply("", quest=training))})
    s.quest_catalog = {training: SimpleNamespace(title="Alchemy Training", entries=(), completes=())}
    s.saved_journal = SimpleNamespace(entries=[(training, stage, 0)], done={training} if over else set())
    assert ("Shirt" in market.unused(s)) is sold
    assert "Iron Mace" in market.unused(s)


def test_what_a_quest_is_after_is_known_by_its_name(tmp_path):
    import struct

    from vibqa.play import commerce

    def sub(tag, data):
        return tag + struct.pack("<H", len(data)) + data

    def rec(kind, fid, flags=0, name="", script=0, text=""):
        body = (sub(b"FULL", name.encode() + b"\0") if name else b"") + (
            sub(b"SCRI", struct.pack("<I", script)) if script else b"") + (
            sub(b"SCTX", text.encode()) if text else b"")
        return struct.pack("<4sIII4x", kind, len(body), flags, fid) + body

    def group(kind, *records):
        body = b"".join(records)
        return struct.pack("<4sI4sI4x", b"GRUP", 20 + len(body), kind, 0) + body

    esm = tmp_path / "a.esm"
    esm.write_bytes(rec(b"TES4", 0) + group(
        b"SCPT",
        rec(b"SCPT", 0x90, text="scn a\nbegin OnAdd player\n  SetStage MQ05 25\nend"),
        rec(b"SCPT", 0x91, text="scn b\nbegin OnAdd\n  ; setstage MQ05 25\nend"),
        rec(b"SCPT", 0x92, text="scn c\nbegin OnEquip\n  setstage MQ05 25\nend"),
    ) + group(
        b"BOOK",
        rec(b"BOOK", 1, 0x400, "List of Candidates"), rec(b"BOOK", 2, 0, "Commentaries 3", 0x90),
        rec(b"BOOK", 3, 0, "A Dull Book", 0x91), rec(b"BOOK", 4, 0, "Another", 0x92),
        rec(b"BOOK", 5, 0x400, "Note"), rec(b"BOOK", 6, 0, "Note"),
    ))
    assert commerce.quest_names(esm) == {"list of candidates", "commentaries 3"}
    assert commerce.goods_names(esm) == {"List of Candidates", "Commentaries 3", "A Dull Book"}


def test_who_near_her_buys_what_she_has_to_sell(monkeypatch):
    """Not the one who said no to it, not a shop that is shut, and not a smith for a potion (AI-541)."""
    people = {"0000000A": ("Smith", ["Weapon merchant", "Armor merchant"], None, 100),
              "0000000B": ("Refuser", ["General merchant"], None, 200),
              "0000000C": ("Asleep", ["General merchant"], 9, 300),
              "0000000D": ("Borba", ["General merchant"], None, 400),
              "0000000E": ("Far", ["General merchant"], None, 9000)}
    monkeypatch.setattr(market, "unused", lambda s: {"Ruby": {"buyer": "general merchant"}})
    s = SimpleNamespace(
        _stash={"declined": {"Refuser": ["Ruby"]}}, name_of=lambda ref, base: people[ref][0],
        world=SimpleNamespace(providers={r: {"offers": p[1]} for r, p in people.items()},
                              sells_again=lambda ref, hour: people[ref][2]),
        cur={"pos": [0, 0, 0], "game_hour": 12.0, "nearby": [
            {"ref": f"0x{r}", "base": "0x1", "ft": 35, "pos": [p[3], 0, 0]} for r, p in people.items()]})
    assert [r["name"] for r in market.takers(s)] == ["Borba"]
    monkeypatch.setattr(market, "unused", lambda s: {})
    assert market.takers(s) == []


MAGE, SPELLS = "00003646", {"0000A001": "Heal Major Wounds", "0000A002": "Protect", "0000A003": "Soul Trap"}
PRICES = {"Defend": 214, "Heal Major Wounds": 267, "Protect": 68, "Protect Other": 82, "Soul Trap": 355}


def _mage(monkeypatch, gold=375, knows=(), plan=("Heal Major Wounds", "protect spell"), goods=()):
    """Trayvond as recorded: his talk, the list of spells, and one question for each."""
    ids = {name: fid for fid, name in SPELLS.items()}
    s = SimpleNamespace(
        goods_names=set(goods), plan_buys=dict.fromkeys(plan, 1), name_of=lambda ref, base: "Trayvond",
        magic=SimpleNamespace(describe=lambda fid: {"kind": "spell", "name": SPELLS.get(fid)}),
        world=SimpleNamespace(sells_again=lambda ref, hour: None, providers={
            MAGE: {"offers": ["Spell merchant"], "spells": [{"name": n} for n in PRICES]},
            "0000000A": {"offers": ["General merchant"]}}),
        cur={"mode": 2, "game_hour": 12.0, "pos": [0, 0, 0], "possessions": {
            "items": [], "spells": [{"id": ids[n]} for n in knows]}, "nearby": [
            {"ref": f"0x{r}", "base": "0x1", "ft": 35, "pos": [x, 0, 0]}
            for r, x in (("0000000A", 100), (MAGE, 200))]})
    shop = {"screen": "talk", "gold": gold, "item": None}

    def rows():
        have = {SPELLS[r["id"]] for r in s.cur["possessions"]["spells"]}
        return [n for n in PRICES if n not in have]

    def menu_of(session):
        if shop["screen"] == "talk":
            return {"kind": "dialogue", "text": ["Trayvond"], "options": [
                dict(i=0, label="Rumors"), dict(i=1, label="Buy spells"), dict(i=2, label="Goodbye")]}
        if shop["screen"] == "list":
            return {"kind": "spell_shop", "your_gold": shop["gold"], "options": [
                *(dict(i=n, label=x, stats={"gold": PRICES[x], "magicka": 9}) for n, x in enumerate(rows())),
                dict(i=50, label="Haggle"), dict(i=51, label="Exit")]}
        return {"kind": "message", "options": [dict(i=0, label="Yes"), dict(i=1, label="No")], "text": [
            f"Are you sure you want to buy {shop['item']} for {PRICES[shop['item']]} gold?"]}

    def pick(session, i):
        if shop["screen"] == "talk":
            assert i == 1
            shop["screen"] = "list"
        elif shop["screen"] == "list":
            shop.update(screen="talk") if i == 51 else shop.update(screen="ask", item=rows()[i])
        else:
            assert i == 0
            shop["gold"] -= PRICES[shop["item"]]
            s.cur["possessions"]["spells"].append({"id": ids[shop["item"]]})
            shop["screen"] = "list"
        return {"outcome": "clicked", "steps": 1, "frames": 1}

    monkeypatch.setattr(loot, "_menu", menu_of)
    monkeypatch.setattr(skills, "menu_select", pick)
    return s, shop


@pytest.mark.parametrize("gold, bought, protect", [
    (375, {"Heal Major Wounds": 1, "protect spell": 1}, "bought 1"),
    (300, {"Heal Major Wounds": 1}, "it costs 68 gold, and she has 33")])
def test_the_spells_of_the_plan_are_learned_in_the_talk(monkeypatch, gold, bought, protect):
    """batch1_knight asked Trayvond five times, saw "Buy spells" and said goodbye (AI-777)."""
    s, shop = _mage(monkeypatch, gold)
    assert market.to_learn(s) == ["Heal Major Wounds", "protect spell"]
    out = market.learn(s, market.to_learn(s))
    assert out["bought"] == bought and out["errand"] == {
        "Heal Major Wounds": "bought 1", "protect spell": protect}
    assert shop["screen"] == "talk"
    assert shop["gold"] == out["your_gold"] == gold - sum(267 if n[0] == "H" else 68 for n in bought)


def test_a_spell_she_knows_or_nobody_teaches_is_not_looked_for(monkeypatch):
    s, _ = _mage(monkeypatch, knows=["Protect"], plan=("Protect", "Ectoplasm"), goods=["Ectoplasm"])
    assert market.to_learn(s) == []
    assert market.errand_goods(s, "Trayvond") == {"Ectoplasm": 1}


def test_a_spell_is_bought_from_who_teaches_it(monkeypatch):
    s, _ = _mage(monkeypatch, goods=["Soul Trap", "Ectoplasm"])
    assert [r["ref"] for r in market.who_has(s, "Protect")] == [MAGE]
    assert [r["ref"] for r in market.who_has(s, "Ectoplasm")] == ["0000000A", MAGE]
    s.cur["nearby"].pop()
    assert market.who_has(s, "Protect") == []
    assert [r["ref"] for r in market.who_has(s, "Soul Trap")] == ["0000000A"]  # a scroll has that name too


def test_buy_learns_a_spell_from_the_open_list(monkeypatch):
    s, shop = _mage(monkeypatch)
    shop["screen"] = "list"
    assert market.buy(s, "Protect")["outcome"] == "bought" and shop["screen"] == "list"
    assert market.buy(s, "Protect")["outcome"] == "known"
    assert market.buy(s, "Soul Trap") == {"outcome": "dear", "item": "Soul Trap", "price": 355,
                                          "your_gold": 307, "steps": 0, "frames": 0}
    assert market.buy(s, "Fireball")["outcome"] == "not_for_sale"
