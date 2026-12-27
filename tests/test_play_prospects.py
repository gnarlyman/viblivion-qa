"""AI-753: how a fight would end at what she deals and takes, and what a kind heals by itself. The kinds of
the tests are in conftest: the Troll heals 2 health a second."""

from types import SimpleNamespace as NS

import pytest

from vibqa.play import bestiary, prospects
from vibqa.play.session import PlaySession
from vibqa.play.situation_v1.belief import EntityTrack, PlayerState, SituationState
from vibqa.play.situation_v1.options import generate_options
from vibqa.rt_play import moves

TROLL, SCAMP = "0x0003D792", "0x0002D802"


def _session(*foes, hp=300.0, pace=None):
    rows = [{"ref": f"0x{n:08X}", "ft": 36, "base": base, "hp": health, "hp_base": health,
             "pos": [0.0, at, z], "dead": 0, "hostile": 1}
            for n, (base, health, at, z) in enumerate(foes, 0xA1)]
    return NS(cur={"pos": [0.0, 0.0, 0.0], "hp": hp, "nearby": rows}, saved_stats={"level": 13},
              _stash={"fight_pace": pace} if pace else {})


def _seen(session):
    seen = {"nearby": [{"ref": f"{n:08X}", "type": "CREA", "name": "Foe", "hostile": True}
                       for n in range(0xA1, 0xA1 + len(session.cur["nearby"]))]}
    prospects.annotate(session, seen)
    return seen


def test_what_a_kind_heals_by_itself_is_read_with_its_amount():
    assert bestiary.kind(TROLL).regrows == 2 and not bestiary.kind(SCAMP).regrows
    assert "2 health a second" in bestiary.tells(TROLL)


def test_the_pace_is_that_of_her_latest_fights():
    s = _session()
    assert prospects.pace(s) == (prospects.DEALT, prospects.LOST)
    prospects.note(s, 300.0, 60.0, 30.0, 2.0)
    first = prospects.pace(s)
    assert first[0] > prospects.DEALT and first[1] < prospects.LOST
    for _ in range(8):
        prospects.note(s, 90.0, 300.0, 60.0, 1.0)  # the sword is worn down by now
    dealt, lost = prospects.pace(s)
    assert dealt < 2.5 and lost > 4.0 and s._stash["fight_pace"]  # and the save keeps it


@pytest.mark.parametrize("dealt, falls", [(2.1, False), (6.0, True)])
def test_one_that_heals_as_fast_as_she_hurts_it_is_said_to_stay_up(dealt, falls):
    seen = _seen(_session((TROLL, 200.0, 300.0, 0.0), pace=[dealt * 100, 100.0, 100.0, 100.0]))
    row = seen["nearby"][0]
    assert ("outlook" in row) != falls and "fight_outlook" not in seen
    fight = moves._thing({**row, "health_pct": 100, "dist": 300}, None)[0]
    assert ("cannot kill it" in fight.text) != falls


def test_what_all_of_them_would_cost_is_said_when_it_is_more_than_she_has():
    pace = [600.0, 100.0, 300.0, 100.0]
    one = _seen(_session((SCAMP, 120.0, 300.0, 0.0), pace=pace))
    many = _seen(_session(*[(SCAMP, 120.0, 300.0 + n, 0.0) for n in range(4)], pace=pace))
    assert "fight_outlook" not in one
    assert "all 4" in many["fight_outlook"] and "600 health" in many["fight_outlook"]
    far = _seen(_session((SCAMP, 120.0, 300.0, 0.0), *[(SCAMP, 120.0, 300.0, 900.0)] * 3, pace=pace))
    assert "fight_outlook" not in far  # on another floor


def test_some_that_stay_up_among_others_are_no_fight_to_stay_for():
    seen = _seen(_session((TROLL, 200.0, 300.0, 0.0), (SCAMP, 50.0, 400.0, 0.0),
                          pace=[200.0, 100.0, 100.0, 100.0]))
    assert seen["fight_outlook"].startswith("1 of the 2 enemies")


@pytest.mark.parametrize("bleak", [True, False])
def test_nobody_is_lured_away_to_be_fought_alone_when_it_would_not_fall_then_either(bleak):
    foes = [EntityTrack(ref_id=f"000000A{n}", entity_type="CREA", name="Dread Zombie", dist=100.0 + n,
                        hostile=True, hp=340.0, visible_now=True) for n in (1, 2)]
    state = SituationState(player=PlayerState(hp=300.0, max_hp=300.0), tracks={f.ref_id: f for f in foes})
    seen = {"nearby": [{"ref": f.ref_id, **({"outlook": "heals 5 health a second"} if bleak else {})}
                       for f in foes]}
    options, _ = generate_options(state, seen)
    assert ("pull_and_isolate" in {o.option_id for o in options}) != bleak
    why = {f.ref_id: "heals" for f in foes} if bleak else {}
    fights = [moves._card(o.to_card(), why) for o in options if o.action["type"] == "attack"]
    assert fights and all(("(it heals)" in text) == bleak for text in fights)


def test_one_that_stood_up_to_her_weapon_is_left_alone_until_she_has_another():
    # Gable healed as fast as batch1_knight_010 hurt him, and the next forecast was "commit", 89% (AI-781).
    sword = {"id": "0x00000AAA", "ft": 33, "equipped": 1}
    s = _session((SCAMP, 100.0, 300.0, 0.0), pace=[600.0, 100.0, 100.0, 100.0])
    s.cur["possessions"] = {"items": [sword]}
    assert "outlook" not in _seen(s)["nearby"][0]
    s.too_strong = {SCAMP[2:]: {"name": "Gable", "regenerates": True, "weapon": "00000AAA"}}
    assert "you cannot kill it with what is in your hand" in _seen(s)["nearby"][0]["outlook"]
    s.cur["possessions"] = {"items": [{**sword, "id": "0x00000BBB"}]}
    assert "outlook" not in _seen(s)["nearby"][0]


@pytest.mark.parametrize("hp, foes, lost_fight", [
    (95.0, (45.0, 56.0), False),  # batch1_neutral_017: she turned round and won
    (80.0, (180.0, 280.0), True),  # rt_life_41
    (40.0, (71.0, 34.0, 16.0), True)])  # fort_lab_2
def test_running_is_refused_only_from_a_fight_that_can_be_won(monkeypatch, hp, foes, lost_fight):
    s = _session(*[(SCAMP, health, 200.0 + n, 0.0) for n, health in enumerate(foes)], hp=hp)
    monkeypatch.setattr(PlaySession, "_trapped_standoff", lambda self: False)
    s.new_game, s.progress = True, NS(trapped=lambda: (4, 6, hp + 30, hp))
    assert prospects.too_much(s) is lost_fight
    refused = PlaySession._trapped_flight(s, {"type": "travel", "option": 0, "past_enemies": True})
    assert (refused is None) is lost_fight
    s.cur["nearby"] = []
    assert not prospects.too_much(s)
