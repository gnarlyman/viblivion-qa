"""Synthetic evidence for the goal-defined physical exit transition."""

from __future__ import annotations

from copy import deepcopy
from typing import Any

import pytest

from vibqa.play.judge import judge_for, load_goal

GOAL = load_goal("new_game")
VALID = {"player": True, "cell": True, "im": True, "target": True}


def obs(seq: int, cell: str, flags: int, **extra: Any) -> dict[str, Any]:
    return {
        "seq": seq, "frame": seq * 30, "mode": 1, "top_menu": 0, "cell_id": cell,
        "cflags": flags, "hp": 100, "valid": dict(VALID), **extra,
    }


def turn(n: int, before: dict[str, Any], after: dict[str, Any], *, activate: bool = False) -> dict[str, Any]:
    seq = before["seq"]
    delivered = {"key_down": int(activate), "key_up": int(activate), "btn_down": 0}
    after["delivered"] = delivered
    after["frames_run"] = 30
    lines = "0 key_down 0x39\n3 key_up 0x39\n" if activate else ""
    return {
        "turn": n, "seq": seq, "actor": "model" if activate else "harness",
        "phase": "play" if activate else "confirm",
        "action": {"type": "activate" if activate else "wait"},
        "decision": {"source": "model"} if activate else None,
        "before": before, "after": after,
        "compiled": f"turn {seq}\nframes 30\nstop_on_target 0\n{lines}end\n",
        "result": {"delivered": delivered, "frames_run": 30},
    }


def history() -> list[dict[str, Any]]:
    before = obs(1, "0x000272F2", 1, target={"ref": "0x0004BED7", "form_type": 24})
    after = obs(2, "0x00005E3D", 0)
    records = [turn(1, before, after, activate=True)]
    for i in range(2, 11):
        before = deepcopy(records[-1]["after"])
        records.append(turn(i, before, obs(i + 1, "0x00005E3D", 0)))
    return records


def judge(records: list[dict[str, Any]], *, forced: bool = False) -> dict[str, Any]:
    fn = judge_for("new_game", GOAL)
    return fn(records, GOAL, forced_stop=forced)


def test_physical_exit_and_confirmation_pass() -> None:
    result = judge(history())
    assert result["verdict"] == "passed", result
    assert result["checks"]["exit_turn"] == 1
    assert result["checks"]["outside_valid_samples"] == 10


@pytest.mark.parametrize(
    ("section", "key", "value"),
    [
        ("before", "target", {"ref": "0x00000001", "form_type": 24}),
        ("before", "cell_id", "0x0001FBB9"),
        ("before", "cflags", 0),
        ("after", "cell_id", "0x00007BC4"),
        ("after", "cflags", 1),
        ("after", "mode", 2),
        ("after", "hp", 0),
        ("after", "stop_reason", "interrupted"),
        ("after", "valid", {}),
    ],
)
def test_wrong_transition_is_never_a_pass(section: str, key: str, value: Any) -> None:
    records = history()
    records[0][section][key] = value
    assert judge(records)["verdict"] != "passed"


@pytest.mark.parametrize(
    "change", ["no_activation", "no_delivery", "no_compile", "no_sequence", "fake_source"]
)
def test_model_claims_and_positions_do_not_prove_exit(change: str) -> None:
    records = history()
    t = records[0]
    if change == "no_activation":
        t["action"]["type"] = "wait"
    elif change == "no_delivery":
        t["result"]["delivered"]["key_down"] = 0
    elif change == "no_compile":
        t["compiled"] = None
    elif change == "no_sequence":
        t["seq"] = None
    else:
        t["decision"]["source"] = "mock"
    assert judge(records)["verdict"] != "passed"


def test_the_next_step_of_a_request_and_the_pause_after_it_count_too() -> None:
    """The gate is walked through without asking the model again (AI-380). In a real-time run the game stands
    still for the model to think, and life_01_001 lost its exit to that one frame."""
    records = history()
    records[0]["decision"]["source"] = "onward"
    records[1]["phase"] = "hold"
    result = judge(records)
    assert result["verdict"] == "passed" and result["checks"]["outside_valid_samples"] == 10


@pytest.mark.parametrize("source", ["decision", "obvious", "onward"])
def test_an_exit_in_rt_play_counts_too(source) -> None:
    """There the game runs on while a model thinks, and the choice is made by the decision model. A save that
    was due came between the door and the world outside (AI-761)."""
    records = history()
    records[0]["decision"]["source"] = source
    for record in records:
        record["compiled"] = record["compiled"].replace("on_target 0\n", "on_target 0\nhold 0\nshot 0\n")
    records[1]["phase"] = "checkpoint"
    records[1]["action"] = {"type": "press", "key": "quicksave"}
    records[1]["compiled"] = records[1]["compiled"].replace("end\n", "0 key_down 0x3F\n3 key_up 0x3F\nend\n")
    records[2]["phase"], records[3]["phase"] = "checkpoint", "think"
    assert judge(records)["verdict"] == "passed"
    records[1]["action"] = {"type": "press", "key": "activate"}
    assert judge(records)["verdict"] == "unverified"


def test_single_sample_and_broken_confirmation_are_unverified() -> None:
    records = history()
    result = judge(records[:1])
    assert result["verdict"] == "unverified" and result["checks"]["outside_valid_samples"] == 1
    records[1]["before"]["frame"] += 1
    assert judge(records)["verdict"] == "unverified"


@pytest.mark.parametrize("source", ["human", "external", "raw", "death", "forced"])
def test_disallowed_controls_and_interruption(source: str) -> None:
    records = history()
    if source == "human":
        records[0]["actor"] = "human"
    elif source == "external":
        records[0]["decision"]["source"] = "external"
    elif source == "raw":
        records[0]["action"]["type"] = "raw"
    elif source == "death":
        records[0]["after"]["hp"] = 0
    assert judge(records, forced=source == "forced")["verdict"] == "failed"


def test_source_confirmation_menu_with_model_click_then_exterior() -> None:
    records = history()
    records[0]["after"].update(cell_id="0x000272F2", cflags=1, mode=2, top_menu=1036)
    before = deepcopy(records[0]["after"])
    after = obs(3, "0x00005E3D", 0)
    click = turn(2, before, after)
    click.update(actor="skill", phase="menu_select", action={"type": "skill_step", "kind": "click"})
    click["compiled"] = (
        "turn 2\nframes 30\nstop_on_target 0\n0 mouse_button 0 down\n3 mouse_button 0 up\nend\n"
    )
    click["result"]["delivered"]["btn_down"] = 1
    wrapper = {
        "turn": 3, "seq": None, "actor": "model", "phase": "play",
        "action": {"type": "menu_select", "option": 0}, "decision": {"source": "model"},
        "before": before, "after": after, "result": {"skill_turns": [2, 2]},
    }
    tail = [records[0], click, wrapper]
    for i in range(3, 12):
        tail.append(turn(i + 1, deepcopy(tail[-1]["after"]), obs(i + 1, "0x00005E3D", 0)))
    assert judge(tail)["verdict"] == "passed", judge(tail)
    assert judge([t for t in tail if t is not wrapper])["verdict"] != "passed"


def test_exterior_notice_requires_model_dismissal_and_ten_fresh_samples():
    rows = history()[:1]
    episode = obs(3, "0x00005E3D", 0, mode=2, top_menu=1011)
    rows.append(turn(2, deepcopy(rows[-1]["after"]), episode))
    waiting = judge(rows)
    assert waiting["verdict"] == "unverified" and waiting["checks"]["exterior_notice"]
    assert waiting["checks"]["outside_valid_samples"] == 0
    after = obs(4, "0x00005E3D", 0)
    click = turn(3, deepcopy(episode), after)
    click.update(actor="skill", phase="menu_select", action={"type": "skill_step", "kind": "click"})
    click["compiled"] = (
        "turn 3\nframes 30\nstop_on_target 0\n0 mouse_button 0 down\n3 mouse_button 0 up\nend\n"
    )
    click["result"]["delivered"]["btn_down"] = 1
    wrapper = {
        "turn": 4, "seq": None, "actor": "model", "phase": "play",
        "action": {"type": "menu_select", "option": 0}, "decision": {"source": "model"},
        "before": episode, "after": after, "result": {"skill_turns": [3, 3]},
    }
    rows.extend([click, wrapper])
    for seq in range(4, 13):
        rows.append(turn(seq + 1, deepcopy(rows[-1]["after"]), obs(seq + 1, "0x00005E3D", 0)))
    assert judge(rows[:-1])["verdict"] == "unverified"
    assert judge(rows)["verdict"] == "passed"
    assert judge([r for r in rows if r is not wrapper])["verdict"] != "passed"
    episode["top_menu"] = 1002
    assert judge(rows)["verdict"] != "passed"


def test_direct_load_menu_interrupts_even_with_fractional_hp_and_a_later_valid_exit():
    obs_low = obs(0, "0x000272F2", 1, hp=0.064)
    after = obs(1, "0x000272F2", 1, hp=0.064, mode=2, top_menu=1038)
    result = judge([turn(0, obs_low, after), *history()])
    assert result["verdict"] == "failed" and result["checks"]["interrupted_turns"] == [0]
    after["top_menu"] = 1001
    assert judge([turn(0, obs_low, after), *history()])["verdict"] == "passed"


def test_load_screen_severs_clean_save_history_without_menu_labels():
    from vibqa.play.checkpoints import _verify_turn

    screen = obs(0, "0x000272F2", 1, hp=0.329, mode=2, top_menu=1038)
    record = turn(0, screen, obs(1, "0x000272F2", 1, mode=2, top_menu=1001))
    record.update(attempt=0, actor="skill", action={"type": "skill_step", "kind": "click"})
    with pytest.raises(ValueError, match="load menu"):
        _verify_turn(record, 0)
    screen["top_menu"] = 1001
    assert _verify_turn(record, 0) == (1, False)
