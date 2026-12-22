import json
import sys

import pytest

from tools import kvatch_audit, kvatch_replay, kvatch_strikes


def test_trial_checks_effective_goal_before_results_exist(tmp_path, monkeypatch):
    trial = tmp_path / "trial.json"
    trial.write_text(json.dumps({"sessions": ["sig_c46"], "archetype": "Steel  Crusader."}))
    goal = tmp_path / "src/vibqa/play/goals/kvatch_sigil.json"
    goal.parent.mkdir(parents=True)
    goal.write_text(json.dumps({"goal_text": "Close the gate."}))
    folder = tmp_path / "sig_c46"
    folder.mkdir()
    manifest = {
        "session_id": "sig_c46", "goal": "kvatch_sigil", "goal_sha256": "same_base_goal",
        "goal_text": "Close the gate. Character build preference: Steel Crusader.",
        "options": {"archetype": "Steel Crusader."},
    }
    path = folder / "manifest.json"
    path.write_text(json.dumps(manifest))
    output = tmp_path / "checks.json"
    monkeypatch.setattr(sys, "argv", ["audit", str(folder), "--trial", str(trial), "--manifests-only",
                                     "--out", str(output)])
    assert kvatch_audit.main() == 0
    check = json.loads(output.read_bytes())[0]
    assert check["actual_goal_text_sha256"] == check["expected_goal_text_sha256"]
    assert not kvatch_audit.trial_checks(trial, [manifest, manifest])[0]["roster"]
    manifest["goal_text"] = "Close the gate. Character build preference: Save default."
    path.write_text(json.dumps(manifest))
    assert kvatch_audit.main() == 1
    check = json.loads(output.read_bytes())[0]
    assert check["archetype"] and not check["goal_text"]
    assert check["actual_goal_text_sha256"] != check["expected_goal_text_sha256"]
    manifest["options"]["archetype"] = "Save default."
    assert not kvatch_audit.trial_checks(trial, [manifest])[0]["archetype"]


def write_rows(path, rows):
    path.write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")


def test_driver_goal_matches_every_call_including_retries(tmp_path):
    path = tmp_path / "driver_io.jsonl"
    write_rows(path, [])
    assert not kvatch_audit.prompt_check(tmp_path, "Steel")["driver_prompts"]
    good = {"prompt": "Goal: Steel\nRecent turns"}
    write_rows(path, [good, {"prompt": "Goal: Steel fallback\nGoal: Steel\n"}, good])
    check = kvatch_audit.prompt_check(tmp_path, "Steel")
    assert check == {"driver_prompts": False, "calls": 3, "mismatch_lines": [2]}
    write_rows(path, [good, good])
    assert kvatch_audit.prompt_check(tmp_path, "Steel")["driver_prompts"]


def attack(hp=59, nearby=None):
    return {
        "turn": 3, "seq": None, "model_turn": 1, "action": {"type": "attack", "ref": "FF002001"},
        "before": {"mode": 1, "cell_id": "0x0001D0C8", "hp": hp, "possessions": {"max_hp": 100},
                   "pos": [0, 0, 0], "nearby_ok": True, "nearby": nearby or []},
        "after": {"hp": 100}, "result": {"stop_reason": "killed", "skill_turns": [1, 2]},
    }


def test_replay_uses_pre_attack_health_and_checks_pursuit():
    assert kvatch_replay.entry(attack(60), 0.6)["decision"] == "above_floor"
    turn = attack()
    assert kvatch_replay.entry(turn, 0.6)["decision"] == "recover"
    turn["model_obs"] = {"pursuit": "possible follower"}
    assert kvatch_replay.entry(turn, 0.6)["decision"] == "unsafe"
    del turn["before"]["possessions"]
    assert kvatch_replay.entry(turn, 0.6)["decision"] == "unknown"


def test_no_future_trail_samples_leak_into_attack(tmp_path, monkeypatch):
    foe = {"ref": "0xFF002001", "ft": 36, "dead": 0, "hostile": 1, "pos": [500, 0, 0], "los": 1}
    turn = attack(nearby=[foe])
    steps = [{"turn": i, "seq": i, "action": {"type": "skill_step"}, "phase": "attack",
              "after": {**turn["before"], "pos": [i * 100, 0, 0]}} for i in range(3)]
    write_rows(tmp_path / "turns.jsonl", [*steps, turn])

    def check_route(session, obs, pos, foes):
        assert session._trail == [("0x0001D0C8", [0, 0, 0])]
        assert foes == [[500, 0, 0]]
        return [], ""

    monkeypatch.setattr(kvatch_replay.duel, "_kite_route", check_route)
    report = kvatch_replay.replay(tmp_path)
    assert report["counts"] == {"engaged": 1}
    assert report["entries"][0]["fallback"]["vetoes"] == ["no_route"]
    write_rows(tmp_path / "turns.jsonl", [steps[0], turn])
    with pytest.raises(ValueError, match="missing first skill"):
        kvatch_replay.replay(tmp_path)


def test_ledger_uses_each_actual_strike_target_and_entire_duel_for_proximity(tmp_path):
    def tick(seq, kind, opp="FF002001", others=()):
        return {"seq": seq, "k": kind, "opp": opp, "n_other": len(others), "others": others}

    trace = [
        tick(0, "power"), tick(1, "zap", "FF002002"), tick(2, "block", others=[["2002", 299]]),
        {"end": "killed", "ref": "FF002001", "strikes": [["power_idle", 0, 8], ["spell_open", 11, 0]]},
        tick(3, "punish", others=[["2002", 300]]), tick(4, "bash"),
        {"end": "timeout", "ref": "FF002001", "strikes": [["tap_recoil", 1.1, 2.2]]},
    ]
    nearby = [{"ref": "0xFF002001", "base": "0x0002D802"}, {"ref": "0xFF002002", "base": "0x00092D9A"}]
    write_rows(tmp_path / "duel_trace.jsonl", trace)
    write_rows(tmp_path / "turns.jsonl", [{"seq": i, "before": {"nearby": nearby}} for i in range(5)])
    data = kvatch_strikes.export([tmp_path])
    assert data["all"]["0x00092D9A"] == {"spell_open": [1, 11, 0]}
    assert data["all"]["0x0002D802"]["power_idle"] == [1, 0, 8]
    assert data["one_v_one"] == {"0x0002D802": {"tap_recoil": [1, 1.1, 2.2]}}
    assert data["meta"]["totals"]["unbooked_final"] == 1
    with pytest.raises(ValueError, match="duplicate session"):
        kvatch_strikes.export([tmp_path, tmp_path])
    trace[0]["k"] = "bash"
    write_rows(tmp_path / "duel_trace.jsonl", trace)
    with pytest.raises(ValueError, match="ambiguous strike"):
        kvatch_strikes.export([tmp_path])
