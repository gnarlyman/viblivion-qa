"""AI-753: how a fight would end at what she deals and takes, and what a kind heals by itself. The kinds of
the tests are in conftest: the Troll heals 2 health a second."""

from dataclasses import replace
from types import SimpleNamespace as NS

import pytest

from vibqa.play import bestiary, prospects
from vibqa.play.progress import Progress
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


def test_one_that_hits_hard_costs_more_than_one_that_does_not(monkeypatch):
    """An ogre took 8 health a second and a goblin 1, and the same was said of both (AI-866)."""
    blows = {TROLL[2:]: 40.0, SCAMP[2:]: 3.0}
    monkeypatch.setattr(prospects.bestiary, "kind", lambda base, level=None: bestiary.Kind(
        blow=blows[base.removeprefix("0x")]))
    pace = [500.0, 100.0, 230.0, 100.0]
    ogre, goblin = ((base, 200.0, 300.0, 0.0) for base in (TROLL, SCAMP))
    alone = _seen(_session(ogre, hp=250.0, pace=pace))["fight_outlook"]
    assert "about 40 s and cost you about 224 health" in alone
    assert "fight_outlook" not in _seen(_session(goblin, hp=250.0, pace=pace))
    # Both at once: the first to fall takes the share of its own kind out of the rest.
    both = _seen(_session(ogre, (SCAMP, 100.0, 300.0, 0.0), hp=250.0, pace=pace))["fight_outlook"]
    assert "about 60 s and cost you about 376 health" in both
    # And a hard fight with the one that hits hard says nothing of how the next goblin will hit.
    s = _session()
    prospects.note(s, 100.0, prospects.LOST * prospects.weight(TROLL) * 60.0, 60.0, 1.0, TROLL)
    assert prospects.pace(s)[1] == pytest.approx(prospects.LOST, abs=0.01)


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
    assert "all 4" in many["fight_outlook"] and "828 health" in many["fight_outlook"]
    far = _seen(_session((SCAMP, 120.0, 300.0, 0.0), *[(SCAMP, 120.0, 300.0, 900.0)] * 3, pace=pace))
    assert "fight_outlook" not in far  # on another floor


def test_a_bag_full_of_potions_does_not_hide_what_a_fight_costs(monkeypatch):
    """batch1_good_082 had brewed 60 potions, read of no danger, and died with most of them (AI-866)."""
    bag = [{"total": 64.0, "count": 60}, {"total": 30.0, "count": 9}]
    monkeypatch.setattr(prospects.combat_magic, "healing_potions", lambda session, obs: bag)
    s = _session(*[(SCAMP, 120.0, 300.0 + n, 0.0) for n in range(4)], pace=[600.0, 100.0, 300.0, 100.0])
    assert prospects._healing(s, s.cur) == 128.0  # half of the four that work at once
    said = _seen(s)["fight_outlook"]
    assert "828 health. You have 300, and time in it for potions that heal about 128" in said
    assert prospects.too_much(s)
    bag[0]["count"] = 1
    assert prospects._healing(s, s.cur) == 77.0  # one strong and three weak ones
    bag.clear()
    assert _seen(s)["fight_outlook"].endswith("You have 300")


def test_a_move_says_what_the_whole_fight_costs_and_not_its_first_seconds():
    """"Costs about 19 health" stood beside a blow at two ogres. It took 1,421 (AI-836)."""
    whole = "To kill all 2 would take about 290 s and cost you about 751 health. You have 311"
    strike = {"id": "engage_guarded", "summary": "Guarded on Ogre", "horizon_s": 3.5,
              "expected_hp_delta": -19.1, "action": {"type": "attack", "ref": "000000A1"}}
    walk = {**strike, "id": "funnel_to_P1", "summary": "Move to P1", "action": {"type": "evade", "option": 0}}
    seen = {"situation": {"options": [strike, walk]}, "fight_outlook": whole}
    texts = {m.key: m.text for m in moves.listed(seen)}
    assert texts["engage_guarded"] == f"Guarded on Ogre ({whole})"
    assert texts["funnel_to_P1"] == "Move to P1 (costs about 19 health)"
    assert moves._card(strike, {}) == "Guarded on Ogre (costs about 19 health in the first 4 s)"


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


def test_a_fight_that_killed_her_counts_though_her_hand_was_empty_then():
    # batch1_knight went back to Gable the Traitor after a death: the dead hold no weapon (AI-803).
    s = _session((SCAMP, 100.0, 300.0, 0.0), pace=[600.0, 100.0, 100.0, 100.0])
    s.cur["possessions"] = {"items": [{"id": "0x00000AAA", "ft": 33, "equipped": 1}]}
    s.too_strong = {SCAMP[2:]: {"name": "Gable", "regenerates": True, "weapon": None}}
    assert "you cannot kill it with what is in your hand" in _seen(s)["nearby"][0]["outlook"]
    del s.too_strong[SCAMP[2:]]["weapon"]  # from before the weapon was kept at all
    assert "outlook" not in _seen(s)["nearby"][0]


def test_the_bottles_in_her_pack_count(monkeypatch):
    """batch1_knight_035 had six bottles that cost a Painted Troll 100 health each, was told of the first one
    that it could not be killed, and ran past it into five others (AI-805)."""
    left = {"n": 6}
    monkeypatch.setattr(prospects.poisons, "supply", lambda session, obs, base, hp: (
        ("Turpentine", 100.0, left["n"]) if TROLL.endswith(base) and left["n"] else None))
    trolls = lambda n: _session(*[(TROLL, 275.0, 1400.0 - i, 0.0) for i in range(n)],  # noqa: E731
                                pace=[360.0, 100.0, 100.0, 100.0])
    one = trolls(1)
    assert 8 < prospects.takes(one, TROLL[2:], 275.0) < 12 and "outlook" not in _seen(one)["nearby"][0]
    one.too_strong = {TROLL[2:]: {"name": "Painted Troll", "regenerates": True, "weapon": None}}
    assert "outlook" not in _seen(one)["nearby"][0]
    many = _seen(trolls(4))  # enough for two of them
    assert sum("outlook" in row for row in many["nearby"]) == 2 and "Do not stay" in many["fight_outlook"]
    left["n"] = 0
    assert "cannot kill it" in _seen(trolls(1))["nearby"][0]["outlook"]
    assert "cannot kill it" in _seen(one)["nearby"][0]["outlook"]


def test_the_bottles_are_named_with_the_fight():
    row = {"ref": "000000A1", "type": "CREA", "name": "Painted Troll", "hostile": True, "dist": 1400.0,
           "health_pct": 100, "poison": "You carry 6 Turpentine. Each costs it 100 health. In a fight"}
    said = " (You carry 6 Turpentine. Each costs it 100 health)"
    assert moves._thing(row, None)[0].text.endswith(said)
    card = {"summary": "Guarded on Painted Troll", "action": {"type": "attack", "ref": row["ref"]}}
    assert moves._card(card, {}, {row["ref"]: moves._vials(row)}) == card["summary"] + said
    assert moves._card(card, {}) == card["summary"]
    assert "Turpentine" not in moves._thing({**row, "outlook": "heals"}, None)[0].text


def test_what_it_drains_from_her_counts_as_what_it_heals(monkeypatch):
    s = _session((SCAMP, 100.0, 300.0, 0.0), pace=[400.0, 100.0, 100.0, 100.0])
    assert prospects.takes(s, SCAMP, 100.0) == 25.0
    plain = bestiary.kind(SCAMP)
    monkeypatch.setattr(bestiary, "kind", lambda *_: replace(plain, drains=2.0))
    assert prospects.takes(s, SCAMP, 100.0) == 50.0
    monkeypatch.setattr(bestiary, "kind", lambda *_: replace(plain, drains=2.0, regrows=2.0))
    assert prospects.takes(s, SCAMP, 100.0) is None and "heals 4 health" in _seen(s)["nearby"][0]["outlook"]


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


# --- Held on the spot (AI-790) ---

SPOT = [0.0, 0.0, 0.0]
RATS = ((SCAMP, 170.0, 60.0, 0.0), (SCAMP, 4.0, 80.0, 0.0), (SCAMP, 75.0, 700.0, 0.0))


def _tried(*tries, foes=RATS):
    """She stands there after these tries: (kind, outcome, frames, where she was then)."""
    s = _session(*foes, hp=69.0)
    s.progress = Progress()
    for kind, outcome, frames, at in tries:
        s.progress._pin({"type": kind}, {"outcome": outcome, "frames": frames,
                                         "swings": 2 if kind == "attack" else 0}, at)
    return s


STUCK = [("travel", "stuck", 300, SPOT), ("retreat", "blocked", 95, [1.0, 1.0, 3.0]),
         ("rejoin_path", "stuck", 270, SPOT)]


def test_who_cannot_get_a_step_away_is_told_to_strike_the_weakest_in_the_way():
    seen = _seen(_tried(*STUCK))
    assert "fight_outlook" not in seen and "3 tries" in seen["hemmed_in"]
    assert "2 enemies stand in the way" in seen["hemmed_in"] and "000000A2 has 4 health" in seen["hemmed_in"]
    assert "fight_outlook" in _seen(_tried(*STUCK[:2]))  # two tries tell nothing yet


@pytest.mark.parametrize("tries", [
    STUCK[:2] + [("travel", "stuck", 300, [90.0, 0.0, 0.0])],  # she got on
    STUCK + [("go_to", "arrived", 60, SPOT)],
    STUCK + [("attack", "timeout", 200, SPOT)],  # she strikes already
    STUCK[:2] + [("travel", "hostile_near", 80, SPOT)], STUCK[:2] + [("retreat", "refused", 0, SPOT)],
    STUCK[:2] + [("retreat", "danger", 10, SPOT)], STUCK[:2] + [("heal", "partial", 90, SPOT)]])
def test_what_does_not_count_as_held(tries):
    assert "hemmed_in" not in _seen(_tried(*tries))


@pytest.mark.parametrize("foes", [
    ((SCAMP, 170.0, 400.0, 0.0),), ((TROLL, 5000.0, 60.0, 0.0),)])  # nobody in the way, or nobody to strike
def test_nobody_is_made_to_fight_what_is_not_there_or_does_not_fall(foes):
    assert prospects.hemmed(_tried(*STUCK, foes=foes)) == []


def test_running_is_refused_and_not_offered_while_she_is_held():
    s = _tried(*STUCK)
    s.new_game, s.turns = True, []
    out = PlaySession._trapped_flight(s, {"type": "retreat", "ref": "000000A1"})
    assert out["outcome"] == "refused" and "000000A2" in out["hint"]
    assert PlaySession._trapped_flight(s, {"type": "move", "dir": "back"}) is None
    turn = {"actor": "model", "action": {"type": "retreat"}, "result": out}
    s.turns = [turn] * PlaySession.STANDOFF_REFUSALS
    assert PlaySession._trapped_flight(s, {"type": "retreat", "ref": "000000A1"}) is None  # it will not fight
    foe = {"ref": "000000A2", "type": "CREA", "name": "Rat", "hostile": True, "dist": 80}
    held, free = (moves.listed({"nearby": [foe], **more}, plan=[("plan_1", "Leave", {
        "type": "travel", "query": "exits"})]) for more in ({"hemmed_in": "x"}, {}))
    assert [m.action["type"] for m in held] == ["attack"]
    assert {m.action["type"] for m in free} == {"attack", "retreat", "travel"}


def test_no_blows_are_offered_at_what_she_cannot_kill_while_she_can_leave():
    """batch1_neutral_054 read "you cannot kill it", struck at it, and died of four Gloom Wraiths (AI-833)."""
    wraith, rat = ({"ref": ref, "type": "CREA", "name": name, "hostile": True, "dist": 80}
                   for ref, name in (("000000A1", "Gloom Wraith"), ("000000A2", "Rat")))
    wraith.update(killable=False, outlook="regenerates")

    def struck(plan=(), **more):
        rows = moves.listed({"nearby": [wraith, rat], **more}, plan=plan)
        assert more or "retreat" in {m.action["type"] for m in rows}
        return {m.action["ref"] for m in rows if m.action["type"] == "attack"}

    assert struck() == {"000000A2"}
    assert struck(hemmed_in="x") == {"000000A1", "000000A2"}  # there is nowhere to go
    planned = {"type": "attack", "ref": "000000A1"}
    assert struck(plan=[("plan_1", "It has 32 health left", planned)]) == {"000000A1", "000000A2"}
    wraith.update(killable=True, outlook=prospects.CANNOT)  # prose is never a veto
    assert struck() == {"000000A1", "000000A2"}
    del wraith["killable"]
    assert struck() == {"000000A1", "000000A2"}


def test_a_long_run_is_not_offered_with_one_at_her_heels():
    foe = {"ref": "000000A2", "type": "CREA", "name": "Mountain Lion", "hostile": True, "dist": 120}
    plan = [("plan_1", "Go on", {"type": "travel", "query": "Belletor's Folly", "past_enemies": True})]
    bitten, free = (moves.listed({"nearby": [foe], **more}, plan=plan)
                    for more in ({"at_your_heels": "x"}, {}))
    assert {m.action["type"] for m in free} - {m.action["type"] for m in bitten} == {"travel"}
    assert "attack" in {m.action["type"] for m in bitten}


def test_what_she_cannot_kill_alone_may_fall_to_two():
    """AI-916: "you cannot kill it" of the Gatekeeper, with Jayred at its side, who had come to shoot it."""
    s = _session((TROLL, 200.0, 300.0, 0.0), pace=[100.0, 100.0, 230.0, 100.0])  # 1 a second, it heals 2
    assert _seen(s)["nearby"][0]["killable"] is False
    assert "you cannot kill it" in _seen(s)["nearby"][0]["outlook"] and prospects.too_much(s)
    jayred = {"ref": "0x00011FC4", "ft": 35, "base": "0x00011FA1", "hp": 285.0, "hp_base": 285.0,
              "pos": [0.0, 500.0, 0.0], "dead": 0, "hostile": 0}
    s.cur["nearby"].append(jayred)
    assert "outlook" in _seen(s)["nearby"][0]  # somebody who stands about is no help
    s.cur["nearby"][-1] = {**jayred, "after": "0x000000A1"}
    row = _seen(s)["nearby"][0]
    assert "outlook" not in row and "together" in row["with_help"] and not prospects.too_much(s)
    s.cur["nearby"][-1], s._companions = jayred, {0x11FC4: 5}
    assert "with_help" in _seen(s)["nearby"][0]
    # What stood up to her alone may fall to both, but not what stood up to both.
    s.cur["possessions"] = {"items": [{"id": "0x00000AAA", "ft": 33, "equipped": 1}]}
    s.too_strong = {TROLL[2:]: {"name": "Troll", "regenerates": True, "weapon": "00000AAA"}}
    assert "with_help" in _seen(s)["nearby"][0]
    s.too_strong[TROLL[2:]]["helped"] = True
    assert "you cannot kill it" in _seen(s)["nearby"][0]["outlook"]


@pytest.mark.parametrize("hp, foes, runs", [(300.0, 2, False), (120.0, 2, True), (300.0, 9, True)])
def test_she_runs_when_there_is_a_reason_to(hp, foes, runs):
    """Two enemies in reach were one, with all her health and no end in sight (AI-916)."""
    rows = [EntityTrack(ref_id=f"000000A{n}", entity_type="CREA", name="Scamp", dist=90.0 + n, hostile=True,
                        hp=140.0, visible_now=True) for n in range(foes)]
    state = SituationState(player=PlayerState(hp=hp, max_hp=300.0), tracks={f.ref_id: f for f in rows},
                           interior=False, attackers_in_reach_2s=2)
    seen = {"nearby": [{"ref": f.ref_id} for f in rows], "survey": [{"i": 0, "name": "Anvil"}]}
    options, exchange = generate_options(state, seen)
    assert exchange.recommendation != "commit"
    ids = {o.option_id for o in options}
    assert ("escape_via_travel" in ids) == ("retreat_from_hostile" in ids) == runs, exchange


def test_regenerates_ignores_closed_door_and_zero_hit_exchanges():
    s = NS(cur={"cell_id": "0x01001E1A"}, name_of=lambda *a: "Dread Zombie",
           too_strong={}, _stash={"hours": 1.0})
    actor = {"base": "0009F955", "type": "CREA", "hp": 340.0, "hp_base": 340.0, "dead": 0}
    base_res = {"swings": 11, "exchange": {"opponent_recovered_hp": 6.7}, "reach": {"our_hits": []}}
    assert PlaySession._regenerates(s, "FF0082AD", actor, base_res, 0.0, 460.0) is None
    closed = {**base_res, "outcome": "closed_door", "reach": {"our_hits": [100, 110, 120]}}
    assert PlaySession._regenerates(s, "FF0082AD", actor, closed, 0.0, 460.0) is None
    assert not s.too_strong


@pytest.mark.parametrize("fell, lost_cause", [("0009F955", False), ("000000AA", True)])
def test_a_kind_that_fell_in_the_same_fight_can_be_killed(fell, lost_cause):
    """Veyra killed three Faded Wraiths while she was after a fourth, and then heard that this weapon kills
    none of them."""
    s = NS(cur={"cell_id": "0x1", "pos": [0.0, 0.0, 0.0], "nearby": [
        {"ref": "0xFF0128A8", "base": f"0x{fell}", "ft": 36, "dead": 1, "pos": [90.0, 0.0, 0.0]}]},
           name_of=lambda *a: "Faded Wraith", too_strong={}, _stash={"hours": 1.0})
    actor = {"base": "0009F955", "type": "CREA", "hp": 280.0, "hp_base": 280.0, "dead": 0}
    fight = {"outcome": "timeout", "swings": 17, "also_killed": ["FF0128A8"],
             "exchange": {"opponent_recovered_hp": 10.0}, "reach": {"our_hits": [85, 105, 159]}}
    assert bool(PlaySession._regenerates(s, "FF0128A7", actor, fight, 0.0, 491.0)) is lost_cause
    assert bool(s.too_strong) is lost_cause


def test_no_lost_cause_keeps_attack_after_disrupted_move():
    zombie = {"ref": "FF0082AD", "type": "CREA", "name": "Dread Zombie", "hostile": True,
              "dist": 200, "killable": False, "outlook": "regenerates"}
    for out in ("hp_drop", "same_blocked_route", "stuck", "blocked"):
        rows = moves.listed({"nearby": [zombie], "last": {"result": {"outcome": out}}})
        assert "attack" in {m.action["type"] for m in rows}, out
    rows_calm = moves.listed({"nearby": [zombie], "last": {"result": {"outcome": "retreated"}}})
    assert "attack" not in {m.action["type"] for m in rows_calm}


def test_live_hostile_under_crosshair_omits_activate_target():
    zombie = EntityTrack(ref_id="FF0082AD", entity_type="CREA", name="Dread Zombie", dist=80.0,
                         hostile=True, dead=False, hp=340.0, visible_now=True)
    player = PlayerState(hp=450.0, max_hp=475.0, target_ref="FF0082AD", target_type="CREA",
                         target_name="Dread Zombie")
    state = SituationState(player=player, tracks={"FF0082AD": zombie})
    seen = {"target": {"ref": "FF0082AD", "type": "CREA", "hostile": True, "dead": False},
            "nearby": [{"ref": "FF0082AD", "type": "CREA", "hostile": True, "dead": False}]}
    options, _ = generate_options(state, seen)
    assert "activate_target" not in {o.option_id for o in options}


def test_loss_bar_health_scales_with_foes_and_drops_with_dps_or_potions(monkeypatch):
    # AI-1083 / AI-1087: preparation after 3 deaths prices surviving the encounter that barred her.
    book = bestiary.Book(actors={0x10: ("Clannfear", False, 26.0, (), ())})
    monkeypatch.setattr(bestiary, "BOOK", book)
    bestiary._kind.cache_clear()
    try:
        losses = [{"cell": "00001234", "place": "Kvatch", "foes": {"Clannfear": 4}, "level": 13}]
        weak = _session(hp=194.0, pace=[120.0, 30.0, 90.0, 30.0])  # 4 dps dealt, 3 dps lost
        need_weak = prospects.loss_bar_health(weak, losses)
        assert need_weak > 194
        strong = _session(hp=194.0, pace=[450.0, 30.0, 60.0, 30.0])  # 15 dps dealt, 2 dps lost
        assert prospects.loss_bar_health(strong, losses) < need_weak
        assert prospects.area_clear_of_hostiles({"pos": [0, 0, 0], "nearby": []})
    finally:
        bestiary._kind.cache_clear()
