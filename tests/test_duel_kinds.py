"""AI-639: a fight goes by what the game knows of each kind of enemy (bestiary.py; the kinds of the tests are
in conftest)."""

import json
import math
from types import SimpleNamespace as NS

import pytest

from vibqa.play import companions, duel

GHOST, TROLL, CAITIFF, CLANNFEAR = "0x00033E70", "0x0003D792", "0x00092D9A", "0x000C8BCD"


def _foe(ref, base, y, **more):
    return {"ref": ref, "ft": 36, "base": base, "hp_base": 100.0, "hp": 100.0, "pos": [0.0, y, 0.0],
            "dead": 0, "hostile": 1, "act": duel.ACT_NONE, "strat": 0, "los": 1, "rot": [0.0, 3.14], **more}


def _fight(tmp_path, *foes, ticks=6, **me):
    """The first ticks of a fight in which nobody moves or is hurt: its trace, and what she pressed."""
    base = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "cflags": 0, "mode": 1, "hp": 180.0, "fatigue": 250.0,
            "body": {"weapon_out": 1}, "frames_run": 10, "world_frame": 5000,
            "possessions": {"max_hp": 180.0}, **me}
    s = NS(cur={**base, "nearby": [dict(f) for f in foes]}, nav=None, seq=0, peak_hp=180.0, dir=tmp_path,
           opt=NS(width=640, height=480), saved_stats={"level": 13})
    pressed = []

    def step(turn, kind):
        pressed.append(turn.text())
        s.seq += 1
        over = len(pressed) >= ticks
        s.cur = {**base, "world_frame": 5000 + 10 * len(pressed),
                 "nearby": [dict(f, **({"dead": 1, "hp": 0.0} if over else {})) for f in foes]}
        return s.cur

    s.step = step
    duel.duel(s, foes[0]["ref"])
    rows = [json.loads(x) for x in (tmp_path / "duel_trace.jsonl").read_text().splitlines()]
    return [r for r in rows if "k" in r], pressed


SHIELD, BLOW = "mouse_button 1 down", "mouse_button 0 down"


@pytest.mark.parametrize("act", [duel.ACT_NONE, duel.ACT_ATTACK])
def test_no_shield_against_a_ghost_but_blows(tmp_path, act):
    rows, pressed = _fight(tmp_path, _foe("0x000000A1", GHOST, 110.0, act=act))
    assert not any(SHIELD in p for p in pressed) and any(BLOW in p for p in pressed)
    assert not {"block", "guard", "bash", "backblock"} & {r["k"] for r in rows}


def test_too_tired_for_a_power_attack_she_still_strikes_a_ghost(tmp_path):
    rows, pressed = _fight(tmp_path, _foe("0x000000A1", GHOST, 110.0), fatigue=5.0)
    assert any(BLOW in p for p in pressed) and not any(SHIELD in p for p in pressed)


def test_the_shield_is_still_there_for_a_blow(tmp_path):
    _, pressed = _fight(tmp_path, _foe("0x000000A1", TROLL, 110.0, act=duel.ACT_ATTACK))
    assert any(SHIELD in p for p in pressed)


@pytest.mark.parametrize("caster,first", [
    ({}, True),  # in sight, 900 off, on her floor
    ({"los": 0}, False), ({"pos": [0.0, 900.0, 300.0]}, False), ({"pos": [0.0, 2100.0, 0.0]}, False),
    ({"los": 0, "can_reach": 1}, True), ({"pos": [0.0, 900.0, 300.0], "can_reach": 1}, True),  # AI-691
    ({"base": TROLL}, False),  # cannot have summoned it
])
def test_who_summoned_it_comes_first(tmp_path, monkeypatch, caster, first):
    """The user on Mazgra: "it just gets resummoned. Going after the one casting it is more beneficial"."""
    monkeypatch.setattr(duel, "CASTER_FIRST", True)
    beast = _foe("0xFF0000B2", CLANNFEAR, 150.0)
    rows, _ = _fight(tmp_path, beast, {**_foe("0x000000A1", CAITIFF, 900.0), **caster}, ticks=3)
    assert (rows[0]["opp"] in ("000000A1", "0x000000A1")) is first


FRIEND = {"ref": "0x0008596A", "ft": 35, "base": "0x00085969", "hp": 70.0, "hp_base": 100.0, "dead": 0,
          "hostile": 0, "pos": [300.0, 300.0, 0.0], "follows": 1}


@pytest.mark.parametrize("theirs,friend,me,first", [
    ({}, {}, {}, True),
    ({"los": 0}, {}, {}, False), ({"pos": [0.0, 1200.0, 0.0]}, {}, {}, False),  # she cannot get there
    ({}, {"hp": 100.0}, {"hp": 150.0}, False),  # the friend is better off than she is
    ({}, {"hp": 30.0}, {"hp": 80.0}, False),  # she needs her health herself
])
def test_who_attacks_a_friend_comes_first(tmp_path, theirs, friend, me, first):
    """rt_shara_53: Shara stood behind her shield for half a minute while Mogens killed Mazoga (AI-717)."""
    foe = {**_foe("0x000000A1", TROLL, 500.0, at_companion="0x0008596A"), **theirs}
    rows, _ = _fight(tmp_path, _foe("0x000000C3", TROLL, 110.0), foe, {**FRIEND, **friend}, ticks=3, **me)
    assert (int(rows[0]["opp"], 16) == 0xA1) is first


def test_a_real_enemy_of_a_friend_before_a_summoned_one_and_a_dying_one_before_both(tmp_path):
    at = {"at_companion": "0x0008596A"}
    called, real = _foe("0xFF0000B2", CLANNFEAR, 200.0, **at), _foe("0x000000A1", TROLL, 500.0, **at)
    rows, _ = _fight(tmp_path, _foe("0x000000C3", TROLL, 110.0), called, real, FRIEND, ticks=3)
    assert int(rows[0]["opp"], 16) == 0xA1
    rows, _ = _fight(tmp_path, _foe("0x000000C3", TROLL, 110.0, hp=20.0), called, real, FRIEND, ticks=3)
    assert int(rows[-1]["opp"], 16) == 0xC3


@pytest.mark.parametrize("off,first", [(900.0, False), (350.0, True)])
def test_no_run_after_a_far_summoner_with_a_real_enemy_beside_her(tmp_path, monkeypatch, off, first):
    """rt_shara_53: a Clannfear nobody had summoned struck at her back while she ran down the ramp after a
    Caitiff 1,338 off."""
    monkeypatch.setattr(duel, "CASTER_FIRST", True)
    real, beast = _foe("0x000000C3", TROLL, 195.0), _foe("0xFF0000B2", CLANNFEAR, 1200.0)
    rows, _ = _fight(tmp_path, real, beast, _foe("0x000000A1", CAITIFF, off), ticks=3)
    assert (int(rows[0]["opp"], 16) == 0xA1) is first


def test_one_she_cannot_get_at_is_given_up(tmp_path, monkeypatch):
    monkeypatch.setattr(duel, "CASTER_FIRST", True)
    monkeypatch.setattr(duel, "CASTER_RUN", 60)
    beast = _foe("0xFF0000B2", CLANNFEAR, 150.0)
    rows, _ = _fight(tmp_path, beast, _foe("0x000000A1", CAITIFF, 900.0), ticks=25)
    who = [int(r["opp"], 16) for r in rows]
    assert who[0] == 0xA1 and who[-1] == 0xFF0000B2


@pytest.mark.parametrize("base,where,best", [
    (GHOST, "touch", "fire"), (TROLL, "touch", "fire"), (CAITIFF, "touch", "frost"), (GHOST, "far", None)])
def test_the_spell_that_hurts_this_kind_most(base, where, best):
    hurts = [{"name": "frost", "code": "FRDG", "touch": 30, "far": 20},
             {"name": "fire", "code": "FIDG", "touch": 25, "far": 0}]
    chosen = duel._fitting(hurts, where, base)
    assert (chosen and chosen["name"]) == best


def test_a_friend_beside_the_line_does_not_stop_a_blow():
    """A blow hits one body: the one nearest to where she looks. In rt_life_15 friends kept her from 932 of
    them (AI-614)."""
    for off, stops in ((3.0, True), (20.0, False)):
        a = math.radians(off)
        friend = {"ref": "0x000000F1", "ft": 35, "base": "0x000000F2", "dead": 0, "hostile": 0, "hp": 90.0,
                  "pos": [80 * math.sin(a), 80 * math.cos(a), 0.0]}
        obs = {"mode": 1, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0],
               "nearby": [_foe("0x000000A1", GHOST, 120.0), friend]}
        got = companions.in_the_way(NS(cur=obs), obs, "0x000000A1")
        assert bool(got) is stops, off


@pytest.mark.parametrize("base, hides", [(CAITIFF, False), (TROLL, True)])
def test_she_does_not_hide_from_one_who_summons(tmp_path, monkeypatch, base, hides):
    """AI-691: rt_shara_46 waited behind corners for a Necromancer, who sent seven creatures round them."""
    monkeypatch.setattr(duel, "_cover_route", lambda *a, **k: [[-300.0, 0.0, 0.0]])
    rows, _ = _fight(tmp_path, _foe("0x000000A1", base, 900.0, strat=duel.STRAT_RANGED_MAGIC), ticks=4)
    assert ("hide" in {r["k"] for r in rows}) is hides


@pytest.mark.parametrize("heals, end", [(1.0, "hopeless"), (0.0, "killed")])
def test_a_fight_with_one_that_heals_as_fast_as_she_hurts_it_ends(tmp_path, heals, end):
    """rt_shara_60 struck a Dread Zombie 59 times in 200 s: 1,031 health, of which it healed 879 (AI-753)."""
    me = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "cflags": 0, "mode": 1, "hp": 180.0, "fatigue": 250.0,
          "body": {"weapon_out": 1}, "frames_run": 10, "possessions": {"max_hp": 180.0}}
    foe = _foe("0x000000A1", TROLL, 110.0, hp_base=340.0, hp=340.0)
    s = NS(cur={**me, "world_frame": 5000, "nearby": [dict(foe)]}, nav=None, seq=0, peak_hp=180.0,
           dir=tmp_path, opt=NS(width=640, height=480), saved_stats={"level": 13})

    def step(turn, kind):
        s.seq += 1
        foe["hp"] -= 8.0 if s.seq % 10 == 0 else 0.0
        foe["hp"] = min(340.0, foe["hp"] + heals)
        s.cur = {**me, "world_frame": 5000 + 10 * s.seq, "nearby": [dict(foe, dead=int(foe["hp"] <= 0))]}
        return s.cur

    s.step = step
    out = duel.duel(s, foe["ref"])
    assert out["outcome"] == end and (out["exchange"].get("opponent_recovered_hp", 0) > 50) == bool(heals)
    dealt, seconds, *_ = s.fight_pace
    assert 3.0 < dealt / seconds < 6.0  # 8 health every 100 frames, and what was taken for granted before


@pytest.mark.parametrize("healer", [0, 1])
def test_what_another_one_healed_is_not_laid_to_the_one_she_is_after(tmp_path, healer):
    """Four Faded Wraiths came at Veyra. What the three others healed was told of the fourth, unhurt."""
    me = {"pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "cflags": 0, "mode": 1, "hp": 180.0, "fatigue": 250.0,
          "body": {"weapon_out": 1}, "frames_run": 10, "possessions": {"max_hp": 180.0}}
    foes = [_foe("0x000000A1", TROLL, 110.0, hp_base=340.0, hp=340.0),
            _foe("0x000000A2", TROLL, 130.0, hp_base=340.0, hp=200.0)]
    foes[healer]["hp"] = 200.0
    s = NS(cur={**me, "world_frame": 5000, "nearby": [dict(f) for f in foes]}, nav=None, seq=0, peak_hp=180.0,
           dir=tmp_path, opt=NS(width=640, height=480), saved_stats={"level": 13})

    def step(turn, kind):
        s.seq += 1
        foes[healer]["hp"] += 5.0 if s.seq < 10 else 0.0
        s.cur = {**me, "world_frame": 5000 + 10 * s.seq,
                 "nearby": [dict(f, dead=int(s.seq > 20)) for f in foes]}
        return s.cur

    s.step = step
    out = duel.duel(s, foes[0]["ref"])
    assert ("opponent_recovered_hp" in out["exchange"]) is (healer == 0), out["exchange"]


def test_a_step_short_of_her_line_and_held_up_she_strikes(tmp_path):
    """rt_life_48 and a bear held their guard for 80 seconds, 171 apart with a reach of 181 (AI-723)."""
    rows, pressed = _fight(tmp_path, _foe("0x000000A1", TROLL, 140.0, act=duel.ACT_BLOCK), ticks=30)
    assert rows[0]["reach"][0] == 150 and rows[0]["k"] == "close_in"
    assert any(BLOW in p for p in pressed)
