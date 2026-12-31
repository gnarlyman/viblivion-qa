"""H-531: the goals and the readiness card stand until something that they rest on has changed."""

from types import SimpleNamespace

import pytest

from vibqa.play import goal_board, preparation, quest_log, session, stash, tracker


@pytest.fixture
def play(monkeypatch):
    s = object.__new__(session.PlaySession)
    s.seq, s.attempt, s._ck_parent, s.broken_items, s.goal = 1, 0, "n1", set(), {}
    s._goal_board, s._goal_stash, s._entered_world, s.turns = goal_board.Board(), None, True, []
    s.opt = SimpleNamespace(decision_mode="rt-play", real_time=True)
    s.cur = {"mode": 1, "cell_id": "1", "game_hour": 9.2, "max_hp": 100, "possessions": {"items": [
        {"id": "0000000F", "count": 40}]}}
    s.made, s.cards, s.journal, clock = [], [], {"A Quest": "Go."}, [100.0]
    row = {"id": "quests", "goal": "Do quests", "have": 0, "target": None, "how": "Go.", "state": "open"}
    monkeypatch.setattr(goal_board.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(quest_log, "current", lambda _: s.journal)
    monkeypatch.setattr(tracker, "build", lambda *a: s.made.append(1) or [dict(row)])
    monkeypatch.setattr(preparation, "view", lambda *a: s.cards.append(1) or {"score": len(s.cards)})
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    monkeypatch.setattr(stash, "summary", lambda *a: None)
    monkeypatch.setattr(session.PlaySession, "_status_from_tracker_rows", staticmethod(lambda *a: {}))
    s.pass_time = lambda by: clock.__setitem__(0, clock[0] + by)
    return s


def _look(s):
    s.seq += 1
    seen = {"mode": "game"}
    s._add_goals(s.cur, seen)
    return seen


def test_on_a_walk_the_goals_are_worked_out_once(play):
    first = _look(play)
    first["readiness"]["score"] = "changed by a reader"
    play._goal_board.after({"type": "travel", "option": 0})
    assert _look(play)["readiness"] == {"score": 1} and _look(play)["your_goals"]["open"]
    assert len(play.made) == len(play.cards) == 1


@pytest.mark.parametrize("change", [
    lambda s: s._goal_board.after({"type": "sell"}),
    lambda s: s.cur.update(cell_id="2"),
    lambda s: s.cur.update(game_hour=10.0),
    lambda s: s.cur["possessions"]["items"].append({"id": "00000C22", "count": 1}),
    lambda s: s.journal.update({"A Quest": "Go back."}),
    lambda s: s.broken_items.add("00000C22"),
    lambda s: setattr(s, "attempt", 1),
    lambda s: s.pass_time(goal_board.HOLDS_S + 1),
    lambda s: setattr(s.opt, "real_time", False),  # the game waits for this driver: it may take its time
])
def test_they_are_worked_out_again_when_something_changed(play, change):
    _look(play)
    change(play)
    _look(play)
    assert len(play.made) == len(play.cards) == 2


def test_the_planner_gets_them_anew(play):
    seen = _look(play)
    play.seq += 1
    assert play.planner_view(seen) is seen and len(play.made) == 1  # just done
    play.pass_time(goal_board.AGED_S + 1)
    assert play.planner_view(seen)["readiness"] == {"score": 2} and len(play.made) == 2
