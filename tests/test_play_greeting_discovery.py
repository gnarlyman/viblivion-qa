from copy import deepcopy

import pytest

from vibqa import probe_dialogue
from vibqa.play import discovery

_GOLD = "0000000F"
_SPEAKER = "000234C7"
_CELL = "0x00000804"


@pytest.fixture
def greeting(tmp_path, monkeypatch):
    """Reduce L5_terra_43 t109–141 to checkpoint, activation, neutral dialogue, and settle."""
    (tmp_path / "frames").mkdir()
    (tmp_path / "frames/t0003.png").touch()
    monkeypatch.setattr(probe_dialogue, "speaker_signature", lambda _: "signature")
    initial = dict(
        seq=0, frame=141, mode=1, top_menu=0, fade_lock=0, cell_id=_CELL,
        target=dict(ref=_SPEAKER, form_type=35, base="000222A8"),
        nearby=[dict(ref=_SPEAKER, dead=0, hostile=0)], pos=[877.0, 42.0, -455.0], rot=[0.0, 1.7],
        valid=dict.fromkeys(("player", "cell", "im", "target"), True),
    )
    turns = []

    def physical(actor, phase, action, frames, *, inputs="", delivered=None, reason="completed", **state):
        before = deepcopy(turns[-1]["after"] if turns else initial)
        seq = before["seq"]
        counters = dict.fromkeys(
            ("key_down", "key_up", "mouse_dx", "mouse_dy", "btn_down", "btn_up", "forced_release"), 0,
        )
        counters.update(delivered or {})
        after = dict(
            deepcopy(before), seq=seq + 1, frame=before["frame"] + frames, frames_run=frames,
            delivered=counters, **state,
        )
        turns.append(dict(
            turn=len(turns), seq=seq, actor=actor, phase=phase, action=action, before=before, after=after,
            compiled=f"turn {seq}\nframes {frames}\nstop_on_target 0\n{inputs}end\n",
            result=dict(delivered=after["delivered"], stop_reason=reason, frames_run=frames),
        ))

    physical("harness", "checkpoint", dict(type="press", key="quicksave"), 31,
             inputs="0 key_down 0x3F\n3 key_up 0x3F\n", delivered={"key_down": 1, "key_up": 1})
    physical("harness", "checkpoint", dict(type="wait", ms=500), 31, pos=[877.0, 42.0, -463.0])
    physical("model", "play", dict(type="activate"), 44, inputs="0 key_down 0x39\n3 key_up 0x39\n",
             delivered={"key_down": 1, "forced_release": 1}, reason="menu_opened", mode=2, top_menu=1009)
    turns[2].update(
        model_turn=10, frame="frames/t0003.png",
        model_obs=dict(target=dict(ref=_SPEAKER, name="Reynald Jemane", dead=False)),
    )
    dialogue = dict(type="skill_step", kind="dialogue")
    physical("skill", "dialogue", dialogue, 121)
    previous = deepcopy(turns[-1]["after"])
    turns.append(dict(
        turn=4, seq=None, actor="model", phase="play", action=dict(type="listen"),
        before=previous, after=deepcopy(previous), compiled=None, result=dict(skill_turns=[]),
    ))
    physical("skill", "dialogue", dialogue, 97, reason="menu_closed", mode=1, top_menu=0, fade_lock=1)
    physical("harness", "settle", dict(type="wait", ms=100), 14, fade_lock=0)

    def sample(row, side, gold=104, complete=True, other=5):
        turns[row][side]["possessions"] = dict(items_complete=complete, items=[
            dict(id=_GOLD, count=gold), dict(id="00000037", count=other),
        ])

    for index in range(len(turns)):
        sample(index, "before", 54 if index <= 2 else 104)
        sample(index, "after", 54 if index < 2 else 104)
    return turns, sample


def test_discover_input_free_reward_and_preserve_plain_dialogue(tmp_path, greeting):
    turns, _ = greeting
    found, saved, elapsed = discovery._find(turns, 0, tmp_path, "greeting_reward")
    assert (saved, elapsed) == (1, 293)
    assert found["turn"] == 2 and found["model_turn"] == 10
    assert found["changes"] == {_GOLD: 50} and found["settled_frame"] == 262
    assert found["inputs"] == ["0 key_down 0x39", "3 key_up 0x39"]
    assert found["source_frame"] == "frames/t0003.png" and found["speaker"] == "signature"
    assert discovery._find(turns, 0, tmp_path, None)[0] == found
    dialogue = discovery._find(turns, 0, tmp_path, "dialogue")[0]
    assert dialogue["kind"] == "dialogue" and "changes" not in dialogue and "settled_frame" not in dialogue


@pytest.mark.parametrize("control", [
    "changed_aim", "later_payout", "other_item", "partial", "unstable", "extra_input",
    "fake_listen", "broken_chain", "fade_never_clears", "short", "long", "nonpositive", "missing_counters",
])
def test_reward_fails_closed_on_ambiguous_or_impure_evidence(tmp_path, greeting, control):
    turns, sample = greeting
    if control == "changed_aim":
        turns[0]["before"]["rot"] = [0.0, 2.0]
    elif control == "later_payout":
        sample(2, "after", 54)
        sample(3, "before", 54)
    elif control == "other_item":
        sample(2, "after", other=4)
        sample(3, "before", other=4)
    elif control == "partial":
        sample(5, "after", complete=False)
        sample(6, "before", complete=False)
    elif control == "unstable":
        sample(6, "after", 105)
    elif control == "extra_input":
        turns[5]["compiled"] = turns[5]["compiled"].replace("end", "0 mouse_button 0 down\nend")
    elif control == "fake_listen":
        turns[4]["result"]["skill_turns"] = [3, 3]
    elif control == "broken_chain":
        turns[3]["before"]["frame"] += 1
    elif control == "fade_never_clears":
        turns.pop()
    elif control == "missing_counters":
        turns[5]["result"]["delivered"] = {}
        turns[5]["after"]["delivered"] = {}
        turns[6]["before"]["delivered"] = {}
    elif control in ("short", "long"):
        frame = turns[2]["before"]["frame"] + (149 if control == "short" else 4801)
        turns[3]["after"]["frame"] = frame - 1
        turns[4]["before"]["frame"] = turns[4]["after"]["frame"] = frame - 1
        turns[5]["before"]["frame"] = frame - 1
        turns[5]["after"]["frame"] = turns[6]["before"]["frame"] = frame
        turns[6]["after"]["frame"] = frame + 14
    else:
        for index in range(2, len(turns)):
            sample(index, "after", 53)
            if index > 2:
                sample(index, "before", 53)
    assert discovery._find(turns, 0, tmp_path, "greeting_reward") is None
    assert discovery._find(turns, 0, tmp_path, "dialogue") is not None


def test_saved_gold_must_match_observed_seed(tmp_path, monkeypatch, greeting):
    turns, _ = greeting
    build = dict(id=135, label="build", git_sha="a" * 40)
    manifest = dict(session_id="fixture", goal="new_game", build=build)
    node = dict(node_id="fixture_t00000", turn=0, session_id="fixture", goal="new_game", build=build,
                parent="new_game:fixture", save_sha256="a" * 64)
    # Use the same frame path for extraction but stub load/receipt IO to focus on the saved gold control.
    monkeypatch.setattr(discovery.checkpoints, "_read_json", lambda _: manifest)
    monkeypatch.setattr(discovery, "load_attempt", lambda *_args, **_kw: (manifest, {"nodes": [node]}, turns))
    monkeypatch.setattr(discovery, "_verify_save", lambda *_: tmp_path / "save.ess")
    find = discovery._find
    monkeypatch.setattr(discovery, "_find", lambda trace, start, _, kind: find(trace, start, tmp_path, kind))
    monkeypatch.setattr(discovery, "inventory_count", lambda _path, _item: 53)
    report = discovery.discover(tmp_path, ["fixture"], 135, "greeting_reward")
    assert not report["candidates"]
    assert any("saved gold does not match" in entry["reason"] for entry in report["rejected"])
    monkeypatch.setattr(discovery, "inventory_count", lambda _path, _item: 54)
    report = discovery.discover(tmp_path, ["fixture"], 135, "greeting_reward")
    assert report["candidates"][0]["changes"] == {_GOLD: 50}
