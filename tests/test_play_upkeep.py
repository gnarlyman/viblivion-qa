"""AI-868: batch1_good_083 went into a gate with 7,221 gold and 11 hammers, wore an enchanted helmet at 5
percent though it had Armorer 91, and died in its third tower with no hammer and three pieces at 0."""

from types import SimpleNamespace

import pytest

from vibqa import probe_saves
from vibqa.play import apparel, belongings, chores, field_repair, foes, market, preparation
from vibqa.play.ui.memory import ui_memory

HELM, PLAIN, GOLD, HAMMER = "0000AAAA", "0000BBBB", "0000000F", "0000000C"
PIECES = {HELM: apparel.Piece("Helm of Ferocity", 1 << 1, 7.5, 12.0, True, True, 100),
          PLAIN: apparel.Piece("Orcish Helmet", 1 << 1, 6.8, 10.0, False, True, 100)}
WEAR = {HELM: ("ARMO", "Helm of Ferocity", 100, True), PLAIN: ("ARMO", "Orcish Helmet", 100, False)}


def wearer(on=HELM, *, armorer=91, hammers=0, gold=7221, room=30.0, worn=None, spare=None):
    items = [dict(id=f, ft=20, count=1, equipped=f == on) for f in PIECES]
    items += [dict(id=GOLD, ft=27, count=gold)] + [dict(id=HAMMER, ft=27, count=hammers)] * bool(hammers)
    return SimpleNamespace(
        apparel=apparel.Catalog(PIECES, {}), magic=None, quest_items=set(), broken_items=set(), commerce={},
        training=SimpleNamespace(durability=WEAR), saved_stats={"skills": {"Armorer": armorer}},
        name_of=lambda ref, base: PIECES[base].name if base in PIECES else None,
        saved_wear=worn if worn is not None else {HELM: 5.0},
        saved_whole=set(), saved_spare=spare if spare is not None else {PLAIN: 73.0},
        cur={"mode": 1, "possessions": {"items_complete": True, "items": items, "carry_weight": 300.0 - room,
                                        "carry_capacity": 300.0}})


@pytest.mark.parametrize("armorer, mends", [(91, True), (50, True), (49, False), (None, False)])
def test_hammers_mend_an_enchanted_piece_from_journeyman_on(armorer, mends):
    s = wearer(armorer=armorer, hammers=3)
    assert (field_repair._worn_gear(s) == {"Helm of Ferocity": "ARMO"}) is mends
    assert field_repair.worst(s) == (5 if mends else 100)
    assert (preparation.enchanted(s) == set()) is mends
    told = belongings.maintenance(s.saved_wear, s.training, s.cur["possessions"], s)["check"]
    assert ("a smith does" in told) is not mends


def test_a_worn_out_piece_does_not_beat_a_sound_one():
    assert chores.better_carried(wearer()) == ["Orcish Helmet"]
    # The other way round it stays in the pack, though its rating is the higher one.
    assert chores.better_carried(wearer(PLAIN, worn={PLAIN: 73.0}, spare={HELM: 5.0})) == []
    # Changed since the last save: each is still on the other list.
    assert chores.better_carried(wearer(PLAIN)) == []
    # Not for a few points without a hammer. With one the better piece goes on, for it can be mended.
    assert chores.better_carried(wearer(worn={HELM: 80.0}, spare={PLAIN: 100.0})) == []
    assert chores.better_carried(wearer(PLAIN, hammers=2)) == ["Helm of Ferocity"]
    assert chores.better_carried(wearer(PLAIN, hammers=2, armorer=30, spare={HELM: 5.0}, worn={})) == []


def test_without_a_hammer_she_still_changes_what_fell_apart(monkeypatch):
    monkeypatch.setattr(foes, "blockers", lambda session, obs: [])
    monkeypatch.setattr(foes, "hint", lambda session: None)
    s = wearer()
    assert "Orcish Helmet in her pack is better" in field_repair.due(s)
    assert field_repair.due(wearer(spare={PLAIN: 4.0})) is None  # nor is that one any better

    class Run:
        steps, frames = 4, 60

        def __init__(self, session):
            pass

        def wear(self, names):
            return names

    monkeypatch.setattr(chores.loot, "_Search", Run)
    monkeypatch.setattr(chores, "_mend_round", lambda *_: pytest.fail("there is no list to open"))
    out = chores.repair(s)
    assert out["outcome"] == "complete" and out["put_on"] == ["Orcish Helmet"] and out["steps"] == 4


@pytest.mark.parametrize("gold, have, room, buys", [
    (7221, 9, 100.0, 16),  # up to 25, and not one
    (7221, 9, 30.0, 15),  # no more than half of what she can still carry
    (7221, 23, 100.0, 0),  # two are not worth a talk
    (900, 9, 100.0, 5), (393, 0, 100.0, 10), (200, 0, 100.0, 3), (7221, 12, 2.0, 0)])
def test_the_stock_of_hammers_goes_by_the_purse(gold, have, room, buys):
    s = wearer(gold=gold, hammers=have, room=room)
    assert market.hammers_short(s, "Rasheda") == buys
    ui_memory(s).sold_out["Rasheda", "Repair Hammer"] = market.loot._hours(s)
    assert market.hammers_short(s, "Rasheda") == 0  # and their shelf is empty


def test_the_save_tells_how_all_in_the_pack_is(tmp_path, monkeypatch):
    on, off = [(0x1B, True), (0x2B, 40.0)], [(0x2B, 73.0)]
    monkeypatch.setattr(probe_saves, "_read_record", lambda *_: (None, None))
    monkeypatch.setattr(probe_saves, "_player_contents", lambda *_, **__: (
        [(0xAAAA, 1, [on]), (0xBBBB, 1, [off]), (0xCCCC, 1, []), (0xDDDD, 2, [on, off])], ()))
    assert probe_saves.spare_health(tmp_path) == {PLAIN: 73.0, "0000CCCC": None, "0000DDDD": 73.0}
