"""AI-496: when a staff is taken in hand, and where she runs between two shots."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import care, duel, ranged, staffs

STAFF = staffs.Staff("000914B5", "Staff of Lightning", 40, "shock", 0, 24)
MINOTAUR = "0008C81A"


def _foe(ref, d, hp, **more):
    return {"ref": f"0x{ref}", "base": "0x00000111", "ft": 36, "pos": [d, 0.0, 0.0], "hostile": 1, "dead": 0,
            "hp": hp, **more}


def _session(*foes, held=False, **more):
    items = [{"id": "0x000914B5", "count": 1, "equipped": held}]
    cur = {"mode": 1, "pos": [0.0, 0.0, 0.0], "yaw": 0.0, "nearby": list(foes),
           "possessions": {"items": items}}
    return SimpleNamespace(staffs={STAFF.form: STAFF}, _stash={}, cur=cur, apparel=None, **more)


def test_a_carried_staff_is_for_a_hard_fight(monkeypatch):
    # staff_lab_3: both stood more than 1,500 away at first, and the staff stayed in the pack.
    two = _foe(MINOTAUR, 1525.0, 200.0), _foe("0008C81B", 1814.0, 200.0)
    assert ranged.choose(_session(*two), MINOTAUR) == (STAFF, 24, False)
    assert ranged.choose(_session(_foe(MINOTAUR, 400.0, 30.0)), MINOTAUR) is None  # a rat
    assert ranged.choose(_session(_foe(MINOTAUR, 400.0, 30.0), held=True), MINOTAUR) == (STAFF, 24, True)
    assert ranged.choose(_session(*two, _practice_fight=True), MINOTAUR) is None
    assert ranged.choose(_session(*two), "00000999") is None  # not here
    empty = _session(*two)
    staffs.fired(empty, STAFF, 24)
    assert ranged.choose(empty, MINOTAUR) is None
    monkeypatch.setattr(ranged, "ON", False)
    assert ranged.choose(_session(*two), MINOTAUR) is None


def _after(x, y, speed=298.0, reach=245.0):
    return {"x": x, "y": y, "reach": reach, "speed": speed, "comes": 1.0}


OPEN = SimpleNamespace(cost=lambda *_: 0.0, off=lambda *_: 0.0)


def test_she_runs_from_the_one_that_comes():
    way, worth = ranged.steer([0.0, 0.0, 0.0], 330.0, [_after(0.0, 400.0)], OPEN)
    assert math.cos(way) < -0.9 and worth > 0.0  # it stands to the north


def test_she_does_not_run_from_one_into_the_other():
    foes = [_after(-400.0, 0.0), _after(400.0, 0.0)]
    way, _ = ranged.steer([0.0, 0.0, 0.0], 330.0, foes, OPEN)
    assert abs(math.sin(way)) < 0.4


def test_she_does_not_run_where_the_ground_ends():
    # South is a wall: along it, not into it.
    wall = SimpleNamespace(off=lambda *_: 0.0, cost=lambda x, y, z, here: 800.0 if y < -60.0 else 0.0)
    way, _ = ranged.steer([0.0, 0.0, 0.0], 330.0, [_after(0.0, 500.0)], wall)
    assert math.cos(way) > -0.3 and abs(math.sin(way)) > 0.7


def test_a_place_where_she_got_no_farther_is_remembered_for_a_while():
    ground = ranged._Ground(None)
    ground.jam(100.0, 0.0, 0)
    assert ground.cost(100.0, 20.0, 0.0, 0.0) == 300.0 and ground.cost(300.0, 0.0, 0.0, 0.0) == 0.0
    ground.jam(900.0, 0.0, ranged.FORGET + 1)
    assert ground.cost(100.0, 20.0, 0.0, 0.0) == 0.0


@pytest.mark.parametrize("who, free", [
    ({"hostile": 0}, False), ({"hostile": 1}, True), ({"dead": 1, "hostile": 0}, True),
    ({"pos": [500.0, 300.0, 0.0], "hostile": 0}, True), ({"pos": [-300.0, 0.0, 0.0], "hostile": 0}, True)])
def test_nobody_innocent_stands_in_the_line(who, free):
    e = {**_foe("00000222", 500.0, 50.0), **who}
    assert ranged._clear({"nearby": [e]}, [0.0, 0.0, 0.0], [900.0, 0.0, 0.0], set()) is free


def _shot(outcome):
    return {"outcome": outcome, "with": STAFF.name, "shots": 5, "shots_left": 0, "dealt": 120.0, "kills": [],
            "steps": 7, "frames": 70, "swings": 5}


def _attack(monkeypatch, shot, *foes):
    struck = []
    monkeypatch.setattr(care, "_duel_mode", lambda _: True)
    monkeypatch.setattr(ranged, "fight", lambda *_: shot)
    monkeypatch.setattr(care, "_after_kill", lambda *_: struck.append("after"))
    monkeypatch.setattr(care, "_strike", lambda s, ref, style: (
        struck.append(ref), {"outcome": "killed", "steps": 1, "frames": 10})[1])
    return care.attack(_session(*foes), MINOTAUR, "tactical"), struck


def test_an_empty_staff_hands_over_to_the_blade(monkeypatch):
    result, struck = _attack(monkeypatch, _shot("empty"), _foe(MINOTAUR, 300.0, 80.0))
    assert struck == [MINOTAUR] and result["frames"] == 80
    assert result["before_that"] == {"outcome": "empty", "with": STAFF.name, "shots": 5, "shots_left": 0,
                                     "dealt": 120.0, "kills": []}
    # With that one dead, the nearest of the rest.
    dead, near = _foe(MINOTAUR, 300.0, 0.0, dead=1), _foe("0008C81B", 500.0, 80.0)
    _, struck = _attack(monkeypatch, _shot("empty"), dead, _foe("0008C81C", 900.0, 80.0), near)
    assert struck == ["0x0008C81B"]


def test_a_fight_won_or_lost_with_the_staff_is_over(monkeypatch):
    won, struck = _attack(monkeypatch, _shot("killed"))
    assert won["outcome"] == "killed" and struck == ["after"]
    lost, struck = _attack(monkeypatch, _shot("hp_low"), _foe(MINOTAUR, 100.0, 80.0))
    assert lost["outcome"] == "hp_low" and struck == []
    gone, struck = _attack(monkeypatch, _shot("lost_sight"))
    assert gone["outcome"] == "lost_sight" and struck == []


def test_without_a_staff_it_is_the_blade(monkeypatch):
    result, struck = _attack(monkeypatch, None, _foe(MINOTAUR, 300.0, 80.0))
    assert struck == [MINOTAUR] and "before_that" not in result


def test_a_staff_with_a_shot_left_stays_in_her_hand(monkeypatch):
    from vibqa.play import chores, preparation

    monkeypatch.setattr(preparation, "active", lambda _: True)
    s = _session(_foe(MINOTAUR, 300.0, 80.0), held=True, goal="own_life")
    assert chores.ready_weapon(s, MINOTAUR) is None
    assert duel.hostiles(s.cur, 400.0)


def test_her_own_blast_does_her_nothing_but_a_bystander_counts():
    """The game leaves out who cast it (FindExplosionLOS), and a foot is 22 units (AI-811)."""
    at = [300.0, 0.0, 0.0]
    her = {**_foe("00000014", 0.0, 50.0), "ft": 35, "hostile": 0}
    citizen = {**_foe("00000222", 600.0, 50.0), "ft": 35, "hostile": 0}
    assert not ranged._bystander({"pos": [0.0] * 3, "nearby": [her, _foe(MINOTAUR, 300.0, 9.0)]}, at, 15)
    assert ranged._bystander({"pos": [0.0] * 3, "nearby": [citizen]}, at, 15)
    assert not ranged._bystander({"pos": [0.0] * 3, "nearby": [citizen]}, at, 0)
    assert not ranged._bystander({"pos": [0.0] * 3, "nearby": [{**citizen, "dead": 1}]}, at, 15)


def test_with_no_shot_and_her_health_going_the_blade_goes_on(monkeypatch):
    """batch1_knight_039 held a staff at a Clannfear for 264 steps, fired nothing, and died."""
    storm = staffs.Staff("000914B8", "Staff of Storms", 30, "shock", 15, 15)
    s = _session(_foe(MINOTAUR, 300.0, 180.0), held=True)
    s.cur |= {"hp": 308.0, "body": {"weapon_out": 1, "act": duel.ACT_NONE}, "cell_id": "0x1",
              "world_frame": 0, "possessions": {"max_hp": 308.0}, "rot": [0.0, math.pi / 2]}
    s.seq = 0
    monkeypatch.setattr(ranged, "_clear", lambda *a: False)  # something is always in the way
    monkeypatch.setattr(duel, "_trace_file", lambda session: None)
    monkeypatch.setattr(ranged.skills, "nav_for", lambda *a: None)
    monkeypatch.setattr(ranged.combat_magic, "drink_health", lambda session: (None, 0, 0))

    def step(turn, kind):
        assert kind != "staff_shoot"
        s.cur = {**s.cur, "hp": s.cur["hp"] - 1.5, "world_frame": s.cur["world_frame"] + turn.frames,
                 "frames_run": turn.frames}
        return s.cur

    s.step = step
    out = ranged._shoot(s, MINOTAUR, storm, 15)
    assert out["outcome"] == "no_shot" and out["outcome"] in ranged.TO_BLADE
    assert ranged.NO_SHOT <= out["frames"] < 2 * ranged.NO_SHOT and s.cur["hp"] > 150.0


def _shooting(monkeypatch, **more):
    s = _session(_foe(MINOTAUR, 300.0, 180.0), held=True, seq=0, **more)
    s.cur |= {"hp": 308.0, "body": {"weapon_out": 1, "act": duel.ACT_NONE}, "cell_id": "0x1",
              "world_frame": 0, "rot": [0.0, math.pi / 2]}
    monkeypatch.setattr(duel, "_trace_file", lambda session: None)
    monkeypatch.setattr(ranged.skills, "nav_for", lambda *a: None)
    return s


def test_the_game_says_that_the_staff_is_empty(monkeypatch):
    """The count said 261 shots left, and Veyra took the empty staff again for the next one (AI-900)."""
    s, kinds_, since = _shooting(monkeypatch), [], []

    def step(turn, kind):
        kinds_.append(kind)
        since.append(kind) if kind == "staff_shoot" or since else None
        s.cur = {**s.cur, "world_frame": s.cur["world_frame"] + turn.frames, "frames_run": turn.frames,
                 "body": {"weapon_out": 1, "act": duel.ACT_ATTACK if 0 < len(since) < 5 else duel.ACT_NONE},
                 "hud_since": ["The enchanted item does not have enough charge."] if len(since) == 4 else []}
        return s.cur

    s.step = step
    out = ranged._shoot(s, MINOTAUR, STAFF, 24)
    assert out["outcome"] == "empty" and out["shots_left"] == 0 and out["shots"] == 0
    assert kinds_.count("staff_shoot") == 1 and staffs.carried(s) == []


def test_a_blade_follows_the_staff_she_came_with(monkeypatch):
    from vibqa.play import immunity

    s, taken = _session(_foe(MINOTAUR, 300.0, 180.0), held=True), []
    monkeypatch.setattr(ranged, "_shoot", lambda *_: {"outcome": "empty"})
    monkeypatch.setattr(immunity, "spare", lambda *_: "Daedric Dagger of Frost")
    monkeypatch.setattr(ranged, "take", lambda _, name: bool(taken.append(name)) or True)
    assert ranged.fight(s, MINOTAUR)["put_away"] and taken == ["Daedric Dagger of Frost"]


def test_two_shots_are_not_worth_a_change_of_weapons():
    s = _session(_foe(MINOTAUR, 400.0, 200.0), _foe("0008C81B", 500.0, 200.0))
    staffs.fired(s, STAFF, 22)
    assert ranged.choose(s, MINOTAUR) is None
    s.cur["possessions"]["items"][0]["equipped"] = True
    assert ranged.choose(s, MINOTAUR) == (STAFF, 2, True)


def test_a_blade_that_gave_way_to_a_staff_is_not_broken():
    from vibqa.play.session import PlaySession

    def note(staff_held, blade_ft=33):
        items = [{"id": "FF0060D3", "ft": blade_ft, "count": 1, "equipped": False},
                 {"id": "000914B5", "ft": 33, "count": 1, "equipped": staff_held}]
        s = SimpleNamespace(staffs={STAFF.form: STAFF}, cur={"possessions": {"items": items}})
        PlaySession._note_broken_gear(s, {"FF0060D3"}, out := {})
        return "gear_broke" in out

    assert not note(True) and note(False)
    assert note(True, blade_ft=20)  # her armor did break
