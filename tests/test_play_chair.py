"""AI-384: sitting down as asked and getting up again, and what each number and word of a turn means."""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from vibqa.play import navgrid, preparation, session, skills, v3, vision
from vibqa.play import protocol as P

STOOL = {
    "ref": "00002000", "type": "FURN", "name": "Stool", "pos": [60, 85, 0], "cell": "00001000",
    "static": True, "can_approach": True, "i": 0, "leg_dist": 104, "leg_bearing": 35,
}


class Seat:
    """A chair: only the use key with nothing usable under the crosshair gets her up."""

    seq = 0

    def __init__(self, target=None, sit=4):
        self.cur = {"mode": 1, "cell_id": "00001000", "pos": [0, 0, 0], "rot": [0.0, 0.0], "hp": 50,
                    "body": {"sit": sit}, "target": target}
        self.kinds = []

    def step(self, turn, kind):
        self.kinds.append(kind)
        self.seq += 1
        cur = {**self.cur, "frames_run": turn.frames, "body": dict(self.cur["body"])}
        if kind == "look_away":
            cur["target"] = None
        elif kind == "get_up" and (cur["target"] or {}).get("form_type") in (None, *skills.PASSIVE_TARGETS):
            cur["body"]["sit"] = 5
        elif kind == "get_up_wait":
            cur["body"]["sit"] = 0
        self.cur = cur
        return cur


@pytest.mark.parametrize("target,kinds", [
    (None, ["get_up", "get_up_wait"]),
    ({"ref": "0002AB4E", "form_type": 32}, ["get_up", "get_up_wait"]),  # the stool itself
    ({"ref": "000238E4", "form_type": 35}, ["look_away", "get_up", "get_up_wait"]),  # she would talk to him
])
def test_the_use_key_gets_her_up_once_nothing_usable_is_in_the_way(target, kinds):
    s = Seat(target)
    assert skills.get_up(s)["up"] and s.kinds == kinds


def test_nobody_gets_up_who_is_not_sitting():
    for state in (0, 3, 9, None):
        s = Seat(sit=state)
        assert skills.get_up(s)["steps"] == 0 and s.kinds == []


def test_the_use_key_with_nothing_under_the_crosshair_is_for_the_chair():
    act = {"type": "activate"}
    s = SimpleNamespace(new_game=True, cur={"mode": 1, "top_menu": 0, "target": None, "nearby": [],
                                            "body": {"sit": 4}})
    assert session.PlaySession._blind_activation(s, act) is None
    s.cur["body"]["sit"] = 0
    assert session.PlaySession._blind_activation(s, act)["outcome"] == "refused"


def test_walking_and_fighting_leave_the_chair_and_talking_does_not():
    on_foot = session.PlaySession._ON_FOOT
    assert {"move", "go_to", "travel", "follow", "attack", "loot"} <= on_foot
    assert not on_foot & {"look", "activate", "ask", "listen", "wait", "survey", "menu_select", "press"}


def test_the_body_says_that_she_sits():
    body = {"swimming": 0, "in_water": 0, "underwater": 0}
    assert v3.body_of({"body": {**body, "sit": 4}})["sitting"] is True
    assert "sitting" not in (v3.body_of({"body": {**body, "sit": 0}}) or {})


@pytest.mark.parametrize("on_it", [False, True])
def test_a_stool_is_aimed_at_like_a_bed(monkeypatch, on_it):
    # shara_after_009 stood over the stool beside Baurus and looked for it with nine decisions.
    s = Seat(sit=0)
    seen = {"ref": "000238E4", "form_type": 35} if on_it else {"ref": "00002000", "form_type": 32}
    s.step = lambda turn, kind: s.cur.update(frames_run=turn.frames, target=seen) or s.cur
    monkeypatch.setattr(skills, "travel", lambda *_, **__: {"outcome": "arrived", "steps": 1, "frames": 5})
    out = vision.approach(s, STOOL)
    if on_it:
        assert out["outcome"] == "arrived_no_target" and "Take another one" in out["hint"]
    else:
        assert out["outcome"] == "arrived"


# ---- the words of a turn

def _reply(**action):
    return v3.validate_reply_v3({"action": action, "why": "aim lower"}, clean=True)["action"]


@pytest.mark.parametrize("asked,yaw,pitch", [
    ({"down_deg": 20}, 0, 20), ({"up_deg": 20}, 0, -20), ({"left_deg": 45}, -45, 0),
    ({"right_deg": 45, "up_deg": 5}, 45, -5), ({"yaw_deg": 10, "pitch_deg": 3}, 10, 3),
])
def test_a_turn_is_asked_for_by_its_direction(asked, yaw, pitch):
    got = _reply(type="look", **asked)
    assert got.get("yaw_deg") == yaw and got.get("pitch_deg") == pitch and not P.TURNS.keys() & got.keys()


def test_two_turns_the_same_way_round_are_a_mistake():
    with pytest.raises(P.ActionError, match="same way round"):
        _reply(type="look", right_deg=10, left_deg=20)
    with pytest.raises(P.ActionError):
        _reply(type="look", down_deg="far")


def test_what_happened_is_told_in_the_same_words():
    row = {"view": {"x": 1}, "pitch_deg": 12.0,
           "last": {"stop_reason": "completed", "asked_pitch_deg": 20, "got_pitch_deg": 12,
                    "asked_yaw_deg": -5, "got_yaw_deg": -5},
           "action": {"type": "look", "yaw_deg": -5, "pitch_deg": 20}}
    out = P.told(row)
    assert out["looking_down_deg"] == 12.0 and "pitch_deg" not in out
    assert out["last"] == {"stop_reason": "step_done", "asked_down_deg": 20, "got_down_deg": 12,
                           "asked_right_deg": -5, "got_right_deg": -5}
    assert out["action"] == {"type": "look", "right_deg": -5, "down_deg": 20}
    assert row["last"]["stop_reason"] == "completed"  # the record itself stays as it was
    assert P.told(None) is None and P.told({"stop_reason": "timeout"}) == {"stop_reason": "timeout"}


# ---- things that cannot be reached from here

def _hall():
    return navgrid.NavGrid(
        pts=[(0, 0, 0), (0, 200, 0), (200, 300, 0), (200, 480, 0), (0, 520, 0)],
        adj=[[1], [0, 2], [1, 3], [2, 4], [3]], z_tol=100)


def test_a_thing_behind_a_post_is_looked_at_from_the_other_side():
    sack = {"type": "CONT", "pos": [0, 330, 20]}
    path = skills._other_side(_hall(), [0, 200, 0], sack, [])
    assert path and path[-1] in ([200, 300, 0], [200, 480, 0], [0, 520, 0])
    assert not skills._other_side(_hall(), [0, 200, 0], dict(sack, type="NPC_"), [])
    assert not skills._other_side(_hall(), [0, 200, 0], dict(sack, pos=[0, 330, -200]), [])  # another floor
    one_side = navgrid.NavGrid(pts=[(0, 0, 0), (0, 200, 0)], adj=[[1], [0]], z_tol=100)
    assert not skills._other_side(one_side, [0, 200, 0], sack, [])


@pytest.mark.parametrize("goal,label", [
    ("own_life", "ready_for_a_hard_fight"), ("prepare_kvatch", "ready_for_kvatch"),
])
def test_after_kvatch_the_measures_are_for_any_hard_fight(monkeypatch, goal, label):
    from test_preparation import _obs, _report, _session
    s = _session(monkeypatch, _report(), opt=SimpleNamespace(goal=goal, career=None))
    assert label in preparation.view(s, _obs())
