"""AI-364: steel and hammers a guild member may simply take come before fighting bandits for them."""

from types import SimpleNamespace

import pytest

from vibqa.play import apparel, free_gear, loot
from vibqa.play.progress import Progress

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


def test_a_hammer_out_of_reach_is_not_advised_again():
    other = _spot("2", "0000000C", room="Other Hall", city="Bravil")
    s = _session([_spot("1", "0000000C"), other], hammers=0)
    s._stash = {"hours": 105.0, "missed": {"1": 100.0}}  # kept with the save, so a new session knows it too
    assert [o["city"] for o in free_gear.offers(s)] == ["Bravil"]
    s._stash["hours"] = 1800.0  # it still lies under its shelf (nat_01_zj)
    assert [o["city"] for o in free_gear.offers(s)] == ["Bravil"]


def _pickup():
    valid = dict(player=True, cell=True, target=True, im=True)
    before = dict(seq=7, frame=70, mode=1, cell_id="0x0001C93F", valid=valid, crime_warning=False,
                  target=dict(ref="0x000C861A", base="0x0000000C", form_type=27),
                  possessions=dict(items_complete=True, items=[]))
    delivered = dict(key_down=1, key_up=1)
    after = dict(before, seq=8, frame=80, delivered=delivered, frames_run=10, target={},
                 possessions=dict(items_complete=True, items=[dict(id="0000000C", count=1)]))
    return dict(seq=7, action={"type": "activate"}, before=before, after=after,
                result=dict(delivered=delivered, frames_run=10),
                compiled="turn 7\nframes 10\nstop_on_target 0\n0 key_down 0x39\n3 key_up 0x39\nend")


@pytest.mark.parametrize("source", [None, "nat_01_g"])
def test_confirmed_manual_pickup_retires_only_the_exact_offer(source):
    # nat_01_g m129, loose Chorrol hammer. The barrel alongside it can still refill.
    first = _spot("000C861A", "0000000C", city="Chorrol")
    other = _spot("000C85CF", "0000000C", city="Bravil")
    s = _session([first, other], hammers=0)
    s.progress = Progress()
    s.progress.remember_visit(_pickup(), source_session=source)
    assert [row["city"] for row in free_gear.offers(s)] == ["Bravil"]
    assert not loot.searched(s)
    assert len(free_gear.offers(_session([first, other], hammers=0))) == 2


@pytest.mark.parametrize("case", ["no_gain", "wrong_base", "partial", "crime", "undelivered", "barrel"])
def test_direct_attempt_alone_does_not_remove_an_offer(case):
    rec = _pickup()
    inv = rec["after"]["possessions"]
    if case == "no_gain":
        inv["items"] = []
    if case == "wrong_base":
        inv["items"][0]["id"] = "0000000F"
    if case == "partial":
        inv["items_complete"] = False
    if case == "crime":
        rec["before"]["crime_warning"] = None
    if case == "undelivered":
        rec["compiled"] = ""
    if case == "barrel":
        rec["before"]["target"]["form_type"] = 23
    s = _session([_spot("000C861A", "0000000C")], hammers=0)
    s.progress = Progress()
    s.progress.remember_visit(rec, source_session="nat_01_g")
    assert free_gear.offers(s)
