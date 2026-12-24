"""Real time: the game runs on while a skill is at the controls, and stands still only for the model."""

from types import SimpleNamespace

import pytest

from vibqa.play import protocol as P
from vibqa.play import session as S


def _walk(**more) -> P.TurnFile:
    return P.TurnFile(7, 10, False, ["0 mouse_move -9 0", "0 key_down 0x11", "9 key_up 0x11"], **more)


def test_a_walk_goes_on_until_the_next_turn_and_a_hold_lets_go() -> None:
    assert _walk().text().splitlines()[3:] == ["0 mouse_move -9 0", "0 key_down 0x11", "9 key_up 0x11", "end"]
    text = _walk(hold=False, shot=False).text().splitlines()
    assert text[3:] == ["hold 0", "shot 0", "carry 0x11", "0 mouse_move -9 0", "0 key_down 0x11", "end"]


@pytest.mark.parametrize("line", ["9 key_up 0x39", "4 key_up 0x11", "9 mouse_button 0 up"])
def test_only_a_walking_key_let_go_at_the_very_end_stays_down(line) -> None:
    # A tap (activate), a key let go earlier on purpose and a sword blow end when they say so.
    text = P.TurnFile(7, 10, False, ["0 key_down 0x39", line], hold=False).text()
    assert "carry" not in text and line in text


def _session(real_time=True, control=None):
    s = object.__new__(S.PlaySession)
    s.opt = SimpleNamespace(real_time=real_time)
    s.sent, s.cur, s.turn_index, s.turns, s.attempt = [], {"mode": 1}, 0, [], 0
    commands = iter(control or [])
    s._control = lambda: next(commands, None)
    s._check_wall = s._status = lambda *a, **k: None
    s._latest_frame = lambda: None

    def execute(action, *, hold=True, turnfile=None, **more):
        s.sent.append((action.get("kind") or action["type"], hold))
        s._running = not hold

    s.execute = execute
    return s


def _skill(s, steps=3):
    def fn():
        for _ in range(steps):
            s.step(_walk(), "walk")
        return {"outcome": "arrived"}
    return s._run_go_to({"type": "go_to", "ref": "1"}, actor="model", decision={}, model_obs={}, fn=fn)


def test_practice_runs_the_clock_faster_and_everything_else_does_not() -> None:
    # Practice was 42 percent of three characters' time (AI-389).
    s = _session()
    sent = []
    s.execute = lambda action, *, turnfile=None, **more: sent.append(turnfile.text().splitlines()[3])

    def fn():
        s.step(_walk(), "walk")
        with P.hurried(s):
            with P.hurried(s):  # an hour of waiting in the middle of it
                s.step(_walk(), "countdown")
            s.step(_walk(), "practice_cast")
        s.step(_walk(), "walk")

    fn()
    assert sent == ["0 mouse_move -9 0", f"pace {P.HURRY}", f"pace {P.HURRY}", "0 mouse_move -9 0"]


def test_the_clock_is_back_to_normal_after_a_skill_that_failed() -> None:
    s = _session()
    with pytest.raises(S.SessionEnd), P.hurried(s):
        raise S.SessionEnd("game_exited", "")
    assert s.pace == 1


def test_a_skill_runs_on_and_the_game_stands_still_for_the_model() -> None:
    s = _session()
    _skill(s)
    assert s.sent == [("walk", False)] * 3 + [("wait", True)] and not s._running
    s.step(_walk(), "talk")  # outside a skill
    s.stand_still()  # it stands already
    assert s.sent[4:] == [("talk", True)]


def test_without_real_time_every_step_holds() -> None:
    s = _session(real_time=False)
    _skill(s)
    assert s.sent == [("walk", True)] * 3


def test_a_skill_that_fails_does_not_leave_the_next_step_running() -> None:
    s = _session()

    def broken():
        s.step(_walk(), "walk")
        raise S.SessionEnd("game_exited", "")

    with pytest.raises(S.SessionEnd):
        s._run_go_to({"type": "go_to", "ref": "1"}, actor="model", decision={}, model_obs={}, fn=broken)
    assert not s._in_skill


def test_a_pause_stops_the_game_first(monkeypatch) -> None:
    s = _session(control=[None, None, "pause", "pause", None, None])
    s._honour_control = lambda: None
    _skill(s, steps=2)
    assert ("wait", True) in s.sent[1:3]
