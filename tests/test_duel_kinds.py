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
    ({"base": TROLL}, False),  # cannot have summoned it
])
def test_who_summoned_it_comes_first(tmp_path, monkeypatch, caster, first):
    """The user on Mazgra: "it just gets resummoned. Going after the one casting it is more beneficial"."""
    monkeypatch.setattr(duel, "CASTER_FIRST", True)
    beast = _foe("0xFF0000B2", CLANNFEAR, 150.0)
    rows, _ = _fight(tmp_path, beast, {**_foe("0x000000A1", CAITIFF, 900.0), **caster}, ticks=3)
    assert (rows[0]["opp"] in ("000000A1", "0x000000A1")) is first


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
