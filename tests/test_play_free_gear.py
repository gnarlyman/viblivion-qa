"""AI-364: steel and hammers a guild member may simply take come before fighting bandits for them."""

from types import SimpleNamespace

from vibqa.play import apparel, free_gear, loot

GUILD, SHOP = "00022296", "00035EB3"
BOOTS, HELMET, SHOW, LIGHT = "00000032", "00000033", "00000034", "00000035"
GEAR = apparel.Catalog({
    BOOTS: apparel.Piece("Steel Boots", 1 << 5, 4.5, 10.5, False, True),
    HELMET: apparel.Piece("Steel Helmet", 1 << 1, 4.5, 7.5, False, True),
    SHOW: apparel.Piece("Ebony Ceremonial Gauntlets", 1 << 4, 1.0, 9.0, False, True),
    LIGHT: apparel.Piece("Fur Boots", 1 << 5, 9.0, 2.0, False, False)}, {})


def _spot(ref, base, room="Hall", city="Leyawiin", owner=GUILD, rank=0):
    return free_gear.Spot(ref, base, 1, room, city, owner, rank)


def _session(spots, ranks=None, hammers=10, items=()):
    pack = [dict(id="0000000C", ft=27, count=hammers), *items]
    return SimpleNamespace(
        apparel=GEAR, free_gear=spots, saved_stats={"faction_ranks": {GUILD: 0} if ranks is None else ranks},
        magic=SimpleNamespace(ingredients={}, lookup=lambda *a, **k: []), name_of=lambda ref, base: None,
        cur={"possessions": {"items": pack, "carry_weight": 50.0, "carry_capacity": 225.0}})


def test_a_member_is_sent_to_the_guild_steel_and_a_stranger_is_not():
    spots = [_spot("1", BOOTS), _spot("2", HELMET), _spot("3", SHOW), _spot("4", LIGHT)]
    assert free_gear.offers(_session(spots)) == [
        {"place": "Hall", "city": "Leyawiin", "guild": True, "things": ["Steel Boots", "Steel Helmet"]}]
    assert free_gear.offers(_session(spots, ranks={})) == []


def test_rank_and_other_owners_are_respected():
    spots = [_spot("1", BOOTS, rank=3), _spot("2", HELMET, owner=SHOP)]
    assert free_gear.offers(_session(spots)) == []
    assert free_gear.offers(_session(spots, ranks={GUILD: 3}))[0]["things"] == ["Steel Boots"]


def test_nothing_is_offered_that_is_already_carried_or_searched():
    s = _session([_spot("1", BOOTS)], items=[dict(id=BOOTS, ft=20, count=1)])
    assert free_gear.offers(s) == []
    s = _session([_spot("1", "0000000C")], hammers=0)
    assert free_gear.offers(s)[0]["things"] == ["Repair Hammer"]
    loot.searched(s).add("1") if isinstance(loot.searched(s), set) else loot.searched(s).update({"1": {}})
    assert free_gear.offers(s) == []


def test_a_town_comes_before_a_ruin_with_as_much():
    spots = [_spot("1", BOOTS, "Grotto", "Bravil", None), _spot("2", HELMET)]
    found = free_gear.offers(_session(spots))
    assert [(o["place"], o["city"]) for o in found] == [("Hall", "Leyawiin"), ("Grotto", None)]
