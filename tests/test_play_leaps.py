"""AI-641: every level is built for attributes that can still grow, and the road raises Speed."""

from types import SimpleNamespace as NS

import pytest

from vibqa.play import leaps, leveling, readiness
from vibqa.play import protocol as P

MAJORS = ["Blade", "Conjuration", "Heavy Armor", "Illusion", "Mysticism", "Security", "Speechcraft"]
BASE = {"Strength": 64, "Intelligence": 73, "Willpower": 100, "Agility": 37, "Speed": 35, "Endurance": 100,
        "Personality": 29, "Luck": 50}
WAY = [[0.0, 200.0, 5.0], [0.0, 2000.0, 60.0]]


def _saved(base=BASE, **gains):
    return {"level": 13, "attributes": base, "attribute_skill_counts": [{**dict.fromkeys(base, 0), **gains}],
            "skill_advance_count": 0, "ready_to_level_up": False, "skills": {"Restoration": 56},
            "custom_class": {"major_skills": MAJORS}}


def _session(saved=None, **obs):
    cur = {"mode": 1, "cflags": 0, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0], "hp": 300.0, "fatigue": 301.0,
           "world_frame": 1000, "possessions": {"max_hp": 307.0}, "body": {}, "nearby": [], **obs}
    return NS(cur=cur, saved_stats=saved or _saved(), seq=1)


def _jumps(s, way=WAY):
    turn = P.TurnFile(1, 10, False, ["0 key_down 0x11", "9 key_up 0x11"])
    lines = leaps.along(s, s.cur, turn, way).lines
    return sum(f"key_down 0x{P.KEY_DIK['jump']:02X}" in line for line in lines)


def test_a_level_is_built_for_attributes_that_are_not_full_and_that_she_can_raise():
    level = leveling.plan(_saved(Endurance=7, Willpower=2, Agility=1))
    assert sorted(level["raise"]) == ["Intelligence", "Speed", "Strength"]
    assert level["need"]["Speed"] == 10 and level["target_bonus"] == dict.fromkeys(level["raise"], 5)
    young = {**BASE, "Endurance": 60, "Willpower": 50}
    assert leveling.plan(_saved(young, Speed=9))["raise"] == ["Endurance", "Strength", "Willpower"]


def test_no_practice_for_an_attribute_that_is_full():
    assert readiness.practice_room(_saved()) == 0  # five minutes of casting for nothing in rt_shara_21
    assert readiness.practice_room(_saved({**BASE, "Willpower": 90}, Willpower=4)) == 6


def test_she_jumps_on_the_open_road_now_and_then():
    s = _session()
    assert _jumps(s) == 1 and _jumps(s) == 0
    s.cur["world_frame"] += leaps.APART
    assert _jumps(s) == 1


@pytest.mark.parametrize("why", [
    {"cflags": 1}, {"mode": 2}, {"fatigue": 200.0}, {"hp": 150.0}, {"body": {"in_water": 1}},
    {"body": {"sneaking": 1}}, {"rot": [0.0, 0.6]},
    {"nearby": [{"ref": "0xA1", "ft": 36, "hostile": 1, "dead": 0, "pos": [0.0, 2000.0, 0.0]}]},
    {"nearby": [{"ref": "0xA2", "ft": 35, "hostile": 0, "dead": 0, "pos": [0.0, 250.0, 0.0]}]},
])
def test_not_where_it_could_do_harm(why):
    assert _jumps(_session(**why)) == 0


@pytest.mark.parametrize("way", [
    [[0.0, 150.0, 0.0]],  # she is nearly there
    [[0.0, 150.0, 0.0], [400.0, 150.0, 0.0]],  # a bend
    [[0.0, 400.0, -300.0]],  # steeply down
])
def test_not_where_the_way_is_not_straight_and_even(way):
    assert _jumps(_session(), way) == 0


def test_not_when_the_level_has_no_use_for_it():
    assert _jumps(_session(_saved(Speed=10))) == 0
    assert _jumps(_session(_saved({**BASE, "Endurance": 60, "Willpower": 50}))) == 0


def test_a_level_waiting_for_a_bed_does_not_stop_it():
    saved = _saved()
    saved = {**saved, "ready_to_level_up": True, "skill_advance_count": 10,
             "attribute_skill_counts": [*saved["attribute_skill_counts"], dict.fromkeys(BASE, 4)]}
    assert _jumps(_session(saved)) == 1
