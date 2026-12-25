"""What she set out for outlives a talk, a fight and a reload (AI-463)."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from vibqa.play import errands, preparation, tracker
from vibqa.play.drivers import Decision
from vibqa.play.session import PlaySession
from vibqa.play.situation_v1.context import PREPARATION_PROMPT

DUST = "Azura wants Glow Dust, 5-7 or 17-19 h: buy it in the Market District, then back to the shrine."


def test_it_is_kept_until_it_is_done():
    s = SimpleNamespace(_stash={})
    assert errands.view(s) is None and errands.take(s, None) is None
    assert errands.take(s, DUST) == DUST
    for _ in range(3):
        assert errands.take(s, None) is None  # a talk, a fight, a blocked wait
    assert errands.take(s, DUST) is None  # said again is no new errand
    assert errands.view(s) == {"errand": DUST, "decisions_since": 4}
    assert errands.view(SimpleNamespace(_stash=dict(s._stash)))["errand"] == DUST  # loaded with the game
    assert errands.take(s, "I carry the dust: be at the shrine at 17 h.").startswith("I carry")
    assert errands.view(s)["decisions_since"] == 0
    assert errands.take(s, "Done.") == "done" and errands.view(s) is None
    assert errands.take(s, "done") is None


def test_an_old_one_is_questioned_and_a_long_one_is_cut():
    s = SimpleNamespace(_stash={})
    errands.take(s, "word " * 200)
    assert len(errands.view(s)["errand"].split()) == errands.MOST_WORDS
    for _ in range(errands.OLD):
        assert "hint" not in errands.view(s)
        errands.take(s, "")
    assert "done" in errands.view(s)["hint"]


@pytest.mark.parametrize("said, kept", [(DUST, DUST), (None, None), (7, None), ("", None)])
def test_the_reply_carries_it_beside_the_action(tmp_path, monkeypatch, said, kept):
    monkeypatch.setattr(preparation, "active", lambda goal: True)
    monkeypatch.setattr(tracker, "serve", lambda session, action, named: named)
    s = object.__new__(PlaySession)
    s.new_game, s.rules, s.dir, s._stash, s.cur = True, "rules", tmp_path, {}, {}
    s.driver, s.opt = SimpleNamespace(name="codex-cli"), SimpleNamespace(senses=3, driver_images=False)
    s.goal, s.turns, s._onward = {"goal_text": "Live"}, [], None
    s.progress, s._append = SimpleNamespace(alert=None), MagicMock()
    reply = {"action": {"type": "listen"}, "why": "Listen.", "note": "Wait.", "goal": "quests"}
    s._call_driver = MagicMock(return_value=Decision(
        {**reply, **({"errand": said} if said is not None else {})}, model_id="model"))
    out, decision = s._decide({"mode": "game"}, 0, "")
    assert out["action"]["type"] == "listen" and "errand" not in out
    assert decision.get("errand") == kept and (errands.view(s) or {}).get("errand") == kept


def test_the_prompt_tells_her():
    assert "`errand`" in PREPARATION_PROMPT and "`your_errand`" in PREPARATION_PROMPT
