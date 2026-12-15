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


def test_only_observed_container_opens_are_counted_by_live_reference_and_area():
    progress = Progress()
    body = {"ref": "123", "dead": True}
    for i, kind in enumerate(["dialogue", "container", "container"]):
        turn = record(i, menu={"kind": kind})
        turn["action"] = {"type": "activate"}
        turn["model_obs"] = {"cell": "a", "target": body}
        progress.observe(turn)
    view = {
        "cell": "a",
        "target": body.copy(),
        "nearby": [{"ref": "321"}, {**body, "dead": False}],
        "survey": [{**body, "static": True}, body.copy()],
    }
    progress.annotate_searches(view)
    assert view["target"]["opened_before"] == view["survey"][1]["opened_before"] == 2
    assert not any("opened_before" in obj for obj in [*view["nearby"], view["survey"][0]])
    progress.annotate_searches({"cell": "b", "target": body})
    assert "opened_before" not in body


def test_route_cycle_uses_selected_ref_from_before_movement_and_allows_real_detours():
    def walk(i, x, ref="AA"):
        turn = record(i, pos=[x, 10, 0], last={"result": {"outcome": "timeout"}})
        turn["action"] = {"type": "go_to", "ref": ref} if i % 2 else {"type": "travel", "option": 0}
        turn["model_obs"] = {"survey": [{"i": 0, "ref": ref, "static": False}]}
        turn["model_obs_after"]["survey"] = [{"i": 0, "ref": "CC"}]
        return turn

    progress = Progress()
    progress.observe(walk(-1, -1000))
    for i in range(8):
        progress.observe(walk(i, (i % 2) * 600 + i * 4))
        if i == 3:
            assert "AA" in progress.alert and not progress.stalled
    assert progress.stalled and "Survey exit" in progress.failure("stalled", None)["next_attempt"]
    for mode in ("different", "progress", "detour"):
        progress = Progress()
        for i in range(10):
            x = (i % 2) * 600 if mode == "different" or (mode == "detour" and i < 3) else i * 500
            progress.observe(walk(i, x, "BB" if mode == "different" and i % 2 else "AA"))
            assert not progress.alert and not progress.stalled


def test_repeated_speech_and_tiny_shifts_do_not_mask_a_stall():
    def repeated(i, **changes):
        view = dict(
            pos=[i % 5, 0, 0],
            nearby=[{"ref": "a", "dist": 210 + i % 5, "dead": False, "health_pct": 100}],
            heard=["Please make room"] if i % 3 == 0 else [],
        )
        turn = record(i, **{**view, **changes})
        turn["action"] = {
            "type": ["look", "retreat", "wait", "move", "inspect", "listen", "survey"][i % 7],
            "dir": str(i),
        }
        return turn

    p = Progress()
    for i in range(24):
        p.observe(repeated(i))
        if i == 11:
            assert p.alert and "sidestep" in p.alert and not p.stalled
    assert p.stalled
    for change in [
        {"pos": [150, 0, 0]},
        {"menu": {"kind": "dialogue"}},
        {"hp": 65},
        {"cell": "bb"},
        {"heard": ["A new line", "Please make room"]},
        {"nearby": [{"ref": "a", "dead": False, "dist": 80, "health_pct": 100}]},
        {"nearby": [{"ref": "a", "dead": False, "dist": 210, "health_pct": 50}]},
        {"nearby": [{"ref": "b", "dead": False, "dist": 210, "health_pct": 100}]},
    ]:
        p = Progress()
        for i in range(24):
            p.observe(repeated(i, **(change if i == 15 else {})))
        assert not p.stalled and not p.alert
