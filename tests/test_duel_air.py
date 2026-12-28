"""AI-817: a fight under water pauses for air. batch1_neutral_043 fought on until she had drowned."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import breath, duel, skills
from vibqa.play.session import PlaySession

REF = "FF002078"


def _wet(air, *, hp=280.0, z=-181.0, foe_hp=150.0, under=1):
    return {
        "mode": 1, "fade_lock": 0, "stop_reason": "completed", "cell_id": "0x0001D0C8",
        "pos": [0.0, 0.0, z], "rot": [0.0, math.pi / 2], "hp": hp, "frames_run": 3,
        "body": {"weapon_out": 1, "act": duel.ACT_NONE, "underwater": under, "swimming": 1,
                 "breath": air, "breath_max": 34.0},
        "nearby": [{"ref": REF, "base": "00000007", "ft": 35, "pos": [100.0, 0.0, z], "yaw": -math.pi / 2,
                    "act": duel.ACT_ATTACK, "hp": foe_hp, "hp_base": 200.0, "hostile": 1,
                    "dead": int(foe_hp <= 0)}],
    }


class _Session:
    new_game = False
    opt = SimpleNamespace(width=640, height=480)
    world = SimpleNamespace(water=lambda cell: 0.0)

    def __init__(self, start, *then):
        self.cur, self.then, self.seq, self.kinds = start, list(then), 0, []

    def step(self, turn, kind):
        assert turn.seq == self.seq
        self.seq += 1
        self.kinds.append(kind)
        assert self.then, f"Unexpected extra step {kind}"
        self.cur = self.then.pop(0)
        return self.cur


def _rises(session, monkeypatch, outcome, after):
    def surface(s):
        s.kinds.append("surface")
        s.cur = after
        return {"outcome": outcome, "steps": 4, "frames": 80}

    monkeypatch.setattr(skills, "surface", surface)


def test_she_goes_up_for_air_and_fights_on(monkeypatch):
    dead = _wet(34.0, z=-100.0, foe_hp=0.0, under=0)
    s = _Session(_wet(9.9), dead, dead)
    _rises(s, monkeypatch, "surfaced", _wet(34.0, hp=270.0, z=-100.0, under=0))
    result = duel.duel(s, REF)
    assert s.kinds[0] == "surface" and result["outcome"] == "killed"
    assert result["up_for_air"] == ["surfaced"] and result["frames"] >= 80


@pytest.mark.parametrize("outcome", ["ceiling", "interrupted", "timeout"])
def test_without_a_way_up_the_fight_ends_for_want_of_air(monkeypatch, outcome):
    s = _Session(_wet(9.9))
    _rises(s, monkeypatch, outcome, _wet(6.0))
    assert duel.duel(s, REF)["outcome"] == "low_breath"


def test_a_drowned_fighter_is_told_what_killed_her(monkeypatch):
    s = _Session(_wet(0.0, hp=20.0))
    _rises(s, monkeypatch, "interrupted", _wet(0.0, hp=0.0))
    s.too_strong, s.beaten, s.name_of = {}, {}, lambda ref, base: "Slaughterfish"
    result = PlaySession._watch_fight(s, REF, lambda: duel.duel(s, REF))
    assert result["dead"] and result["drowned"]
    assert result["fight_odds"]["verdict"] == "drowned" and not s.too_strong


@pytest.mark.parametrize("air,z,roof,due", [
    (20.0, -181.0, False, False), (10.0, -181.0, False, True),  # 30% of 34 seconds
    (20.0, -1200.0, False, True), (24.0, -1200.0, False, False),  # 18 seconds up, and three to spare
    (20.0, -1200.0, True, False), (10.0, -1200.0, True, True),
])
def test_the_deeper_she_is_the_sooner_she_must_go(air, z, roof, due):
    s = _Session(_wet(air, z=z))
    if roof:
        s._air_tries = {"roof": 1}
    assert breath.must_rise(s, s.cur) is due


def test_who_breathes_water_or_has_her_head_out_fights_on():
    s = _Session(_wet(5.0))
    s.cur["possessions"] = {"effects": [{"code": "WABR", "active": 1}]}
    assert not breath.must_rise(s, s.cur)
    assert not breath.must_rise(s, _wet(5.0, under=0))
