from types import SimpleNamespace

from vibqa.play import skills
from vibqa.play.progress import Progress


def record(i, **changes):
    view = {
        "mode": "game",
        "cell": "aa",
        "pos": [100, 20, 0],
        "hp": 80,
        "stop_reason": "completed",
        **changes,
    }
    return {
        "model_turn": i,
        "action": {"type": "listen" if i % 2 else "activate"},
        "frame": f"frames/t{i:04d}.png",
        "model_obs_after": view,
    }


def test_unchanged_scene_with_alternating_actions_produces_bounded_recovery_evidence():
    progress = Progress()
    for i in range(10):
        progress.observe(record(i, target={"ref": str(i), "dead": False}))
    assert progress.stalled and progress.alert
    failure = progress.failure("stalled", {"step": 3})
    assert len(failure["evidence"]) == 4 and failure["evidence"][-1]["frame"] == "frames/t0009.png"
    assert "note" not in str(failure)
    progress.observe(record(10, cell="bb"))
    assert not progress.stalled and not progress.alert


def test_new_speech_movement_or_damage_is_progress():
    for change in (
        lambda i: {"heard": [f"Line {i}"]},
        lambda i: {"pos": [100 * i, 0, 0]},
        lambda i: {"hp": 70 + i},
    ):
        progress = Progress()
        for i in range(12):
            progress.observe(record(i, **change(i)))
            assert not progress.stalled and not progress.alert


def test_dialogue_without_choices_waits_then_stops_before_any_click(monkeypatch):
    from vibqa.play import v3

    def speech(text):
        return {"mode": 2, "top_menu": 1009, "menu_tiles": [{"n": "dialog_text", "v": 1, "s": text}]}

    session = SimpleNamespace(
        cur=speech("One"), seq=1, new_game=True, opt=SimpleNamespace(width=640, height=480)
    )
    steps = []

    def step(tf, kind):
        steps.append(tf)
        session.cur = speech("Two" if len(steps) == 1 else "Choose")
        return session.cur

    session.step = step
    monkeypatch.setattr(
        v3, "menu_of", lambda raw, **kw: {"options": [{}] if raw["menu_tiles"][0]["s"] == "Choose" else []}
    )
    assert skills.waiting_for_dialogue(session)
    result = skills.advance_dialogue(session)
    assert result["lines"] == ["One", "Two", "Choose"] and result["outcome"] == "topics"
    assert len(steps) == 2 and all(not tf.lines for tf in steps)
    assert not skills.waiting_for_dialogue(session)
