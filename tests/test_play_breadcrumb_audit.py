"""Exercise the offline audit with a minimal coherent session and corrupted variants."""

import hashlib
import json
from pathlib import Path

import pytest

from vibqa.play import journal
from vibqa.play.breadcrumb_audit import _settle_wait, load_attempt
from vibqa.play.drivers import DecisionRequest, user_prompt
from vibqa.play.judge import judge_for, load_goal


def test_long_arrival_wait_requires_the_correct_target_and_no_input():
    target = dict(ref="000000AD", type="BOOK", crime_warning=False)
    arrival = dict(
        actor="model", phase="play", action=dict(type="go_to", ref=target["ref"]),
        result={"go_to": {"outcome": "arrived"}}, model_obs_after=dict(target=target),
        after=dict(mode=1, fade_lock=1, crime_warning=False, target=dict(ref="AD", form_type=21, base="15")),
    )
    first = dict(phase="settle", action={"type": "wait", "ms": 100.0})
    rest = dict(phase="settle", action={"type": "wait", "ms": 500.0},
                compiled="turn 9\nframes 30\nstop_on_target 0\nend\n", result={"delivered": {"key_down": 0}})
    assert _settle_wait([arrival, first, rest], 2, 9)
    assert _settle_wait([arrival, first, rest, rest, rest], 4, 9)
    assert _settle_wait([arrival, first, *([rest] * 5)], 6, 9)
    assert not _settle_wait([arrival, first, *([rest] * 6)], 7, 9)
    assert not _settle_wait([arrival, rest], 1, 9)
    assert not _settle_wait([arrival, first, rest], 2, 8)
    for changed in (
        dict(compiled=rest["compiled"].replace("30", "31")), dict(result={"delivered": {"key_down": 1}}),
    ):
        assert not _settle_wait([arrival, first, dict(rest, **changed)], 2, 9)
    arrival["after"]["crime_warning"] = True
    assert not _settle_wait([arrival, first, rest], 2, 9)


def write_rows(path, rows):
    path.write_bytes(b"".join(journal.dumps_line(row) for row in rows))


def write_json(path, doc):
    path.write_text(json.dumps(doc), encoding="utf-8")


_NEW_DRIVERS = ("codex-cli", "openai-compatible", "deepseek")


def model_evidence(driver, call_id, reply):
    if driver == "claude-cli":
        usage = {"output_tokens": 3}
        payload = {
            "type": "result",
            "session_id": str(call_id),
            "is_error": False,
            "usage": usage,
            "structured_output": reply,
        }
        identity = {}
    elif driver == "codex-cli":
        model = "test"
        counts = {"input_tokens": 5, "cached_input_tokens": 2, "output_tokens": 3}
        usage = {
            "input_tokens": 3,
            "cache_read_input_tokens": 2,
            "output_tokens": 3,
            "reasoning_output_tokens": 0,
            "cache_creation_input_tokens": 0,
        }
        payload = {
            "model": model,
            "events": [
                {"type": "thread.started", "thread_id": str(call_id)},
                {"type": "turn.started"},
                {
                    "type": "item.completed",
                    "item": {
                        "id": "item_0",
                        "type": "agent_message",
                        "text": json.dumps(reply),
                        "phase": "final_answer",
                    },
                },
                {"type": "turn.completed", "usage": counts},
            ],
        }
        identity = {"driver": driver, "model_id": model}
    else:
        model = "resolved-test"
        counts = {"prompt_tokens": 5, "completion_tokens": 3, "total_tokens": 8}
        usage = {"input_tokens": 5, "output_tokens": 3, "total_tokens": 8}
        payload = {
            "id": str(call_id),
            "model": model,
            "usage": counts,
            "choices": [
                {"finish_reason": "stop", "message": {"role": "assistant", "content": json.dumps(reply)}}
            ],
        }
        identity = {"driver": driver, "model_id": model}
    return {**identity, "raw": json.dumps(payload), "usage": usage}


def make_attempt(folder, *, passed=True, driver="claude-cli"):
    goal = load_goal("new_game")
    goal_file = Path(__file__).parents[1] / "src/vibqa/play/goals/new_game.json"
    manifest = {
        "session_id": folder.name,
        "created_at": "2026-12-15T08:00:00+00:00",
        "goal": "new_game",
        "goal_text": goal["goal_text"],
        "goal_sha256": hashlib.sha256(goal_file.read_bytes()).hexdigest(),
        "driver": driver,
        "model": "test",
        "prompt_file": "driver_clean.txt",
        "prompt_sha256": "a" * 64,
        "senses": 3,
        "seed_save_sha256": None,
        "from_node": None,
        "lineage": None,
        "build": {"id": 1, "git_sha": "b" * 40, "exe_path": "Oblivion64.exe"},
        "shim": {"shim_dll_sha256": "c" * 64},
        "options": {
            "goal": "new_game",
            "senses": 3,
            "start_seed": None,
            "from_node": "",
            "hold_delays_s": [],
        },
    }
    mailbox = folder / "mailbox"
    mailbox.mkdir(parents=True)
    turns = []
    calls = []
    events = []
    recent = []
    obs = {"seq": 0, "frame": 100, "mode": 2, "top_menu": 1044, "stop_reason": "start"}
    write_json(mailbox / "obs_000000.json", obs)

    def physical(actor, phase, action, cell, flags, commands="", **extra):
        nonlocal obs
        seq = obs["seq"]
        delivered = {
            "key_down": int("key_down" in commands),
            "key_up": int("key_up" in commands),
            "btn_down": int("mouse_button" in commands),
        }
        result = {"stop_reason": "completed", "frames_run": 30, "settle_frames": 0, "delivered": delivered}
        after = {
            "seq": seq + 1,
            "frame": obs["frame"] + 30,
            "mode": 1,
            "top_menu": 0,
            "cell_id": cell,
            "cflags": flags,
            "hp": 80,
            **result,
            "valid": dict.fromkeys(("player", "cell", "im", "target"), True),
            **extra,
        }
        text = f"turn {seq}\nframes 30\nstop_on_target 0\n{commands}end\n"
        row = {
            "turn": len(turns),
            "attempt": 0,
            "seq": seq,
            "actor": actor,
            "phase": phase,
            "action": action,
            "before": obs,
            "after": after,
            "compiled": text,
            "result": result,
        }
        (mailbox / f"act_{seq:06d}.txt").write_text(text, encoding="ascii")
        write_json(mailbox / f"obs_{seq + 1:06d}.json", after)
        obs = after
        turns.append(row)
        return row

    def model(row, model_obs):
        i = len(calls)
        reply = {"action": row["action"], "why": "Try this.", "note": "Current goal."}
        meta = {"call": 0, "error": None, "latency_s": 1.1, "source": "model"}
        row.update(
            model_turn=i,
            model_obs=model_obs,
            decision={"source": "model", "calls": [meta], "why": reply["why"], "note": reply["note"]},
        )
        req = DecisionRequest(
            screenshot=None,
            goal_text=goal["goal_text"],
            rules_text="",
            recent=recent,
            note=events[-1]["note"] if events else "",
            observation=model_obs,
            turn=i,
        )
        calls.append(
            {
                "turn": i,
                **meta,
                "valid": True,
                **model_evidence(driver, i, reply),
                "prompt": user_prompt(req),
            }
        )
        events.append({"model_turn": i, "actor": "model", **reply, "model_obs": model_obs})
        recent.append(
            {
                "turn": i,
                "action": row["action"],
                "stop_reason": row["result"].get("stop_reason"),
                "last": None,
            }
        )

    interior = "0x000272F2"
    exterior = "0x00005E3D"
    door = {"ref": "0x0004BED7", "form_type": 24}
    click = physical(
        "skill",
        "menu_select",
        {"type": "skill_step", "kind": "click"},
        "0x0001FBB9",
        1,
        "0 mouse_button 0 down\n3 mouse_button 0 up\n",
        target=door,
    )
    first = {
        "turn": 1,
        "attempt": 0,
        "seq": None,
        "actor": "model",
        "phase": "play",
        "action": {"type": "menu_select", "option": 0},
        "result": {"skill_turns": [0, 0]},
        "before": click["before"],
        "after": click["after"],
    }
    turns.append(first)
    model(first, {"menu": {"kind": "title", "options": [{"i": 0, "label": "New"}]}})
    if passed:
        sewers = physical(
            "model",
            "play",
            {"type": "activate"},
            interior,
            1,
            "0 key_down 0x39\n3 key_up 0x39\n",
            target=door,
        )
        model(sewers, {"mode": "game"})
        exit_turn = physical(
            "model", "play", {"type": "activate"}, exterior, 0, "0 key_down 0x39\n3 key_up 0x39\n"
        )
        model(exit_turn, {"mode": "game"})
        for _ in range(9):
            physical("harness", "confirm", {"type": "wait", "ms": 100.0}, exterior, 0)

    origin = {"ok": True, "origin": "new_game", "menu": "title", "saves": 0}
    audited = judge_for("new_game", goal)(turns, goal, forced_stop=False)
    result = {
        "session_id": folder.name,
        "driver": driver,
        "model": "test",
        "finished_at": "2026-12-15T08:02:00+00:00",
        "first_obs_check": origin,
        "from_node": None,
        "preroll": [],
        "verdict": audited["verdict"],
        "stop_reason": "exited" if passed else "max_turns",
        "model_calls": len(calls),
        "records": len(turns),
        "model_turns": len(calls),
        "harness_turns": 9 if passed else 0,
        "judge_checks": {**audited["checks"], "assisted": False, "origin_verified": True},
        "verdict_reasons": audited["reasons"],
        "oblivion_processes_after": [],
        "game": {"final": {"clean_exit": True, "killed": False, "exit_code": 0}},
        "run": {
            "first_obs_check": origin,
            "exe_sha256": "d" * 64,
            "symbols": {"exe_sha256": "d" * 64},
            "launches": [
                {
                    "attempt": 0,
                    "at": "2026-12-15T08:00:01+00:00",
                    "env": {
                        "VIBQA_ANCHOR_MODE": "boot",
                        "VIBQA_TURN_NEW_GAME": "1",
                        "VIBQA_SHIM_ENABLED": "1",
                        "VIBQA_TURN_DIR": str(mailbox),
                    },
                    "ini_overrides": [
                        ["General", "sHarnessLoadSave", ""],
                        ["General", "bAllowConsole", "0"],
                        ["General", "bHarnessGodMode", "0"],
                    ],
                }
            ],
        },
    }
    status = {
        key: result[key]
        for key in ("session_id", "driver", "model", "records", "verdict", "stop_reason", "model_calls")
    }
    status.update(state="finished", goal="new_game", attempt=0, turn=len(calls), seq=obs["seq"])
    write_json(folder / "manifest.json", manifest)
    write_json(folder / "result.json", result)
    write_rows(folder / "status.jsonl", [status])
    write_rows(folder / "driver_io.jsonl", calls)
    write_rows(folder / "events.jsonl", events)
    write_rows(folder / "turns.jsonl", turns[::-1])
    return result, status, turns, calls


def test_pass_uses_full_sorted_trace(tmp_path):
    result, _, turns, _ = make_attempt(tmp_path)
    manifest, verified, records = load_attempt(tmp_path)
    assert manifest["session_id"] == tmp_path.name
    assert verified == result and verified["verdict"] == "passed"
    assert records == turns


@pytest.mark.parametrize("driver", _NEW_DRIVERS)
def test_autonomous_driver_evidence_reconciles_with_full_trace(tmp_path, driver):
    result, _, turns, _ = make_attempt(tmp_path, driver=driver)
    manifest, verified, records = load_attempt(tmp_path)
    assert manifest["driver"] == driver
    assert verified == result and verified["verdict"] == "passed"
    assert records == turns


@pytest.mark.parametrize("driver", _NEW_DRIVERS)
@pytest.mark.parametrize(
    "fault", ["driver", "model", "model switch", "usage", "replayed id", "tool", "action", "prompt"]
)
def test_reject_altered_autonomous_driver_evidence(tmp_path, driver, fault):
    _, _, _, calls = make_attempt(tmp_path, driver=driver)
    call = calls[1]
    if fault == "driver":
        call["driver"] = "claude-cli"
    elif fault == "model":
        call["model_id"] = "different-model"
    elif fault == "model switch":
        raw = json.loads(call["raw"])
        raw["model"] = call["model_id"] = "different-model"
        call["raw"] = json.dumps(raw)
    elif fault == "usage":
        call["usage"]["output_tokens"] += 1
    elif fault == "replayed id":
        raw = json.loads(call["raw"])
        first = json.loads(calls[0]["raw"])
        if driver == "codex-cli":
            raw["events"][0] = first["events"][0]
        else:
            raw["id"] = first["id"]
        call["raw"] = json.dumps(raw)
    elif fault == "tool":
        raw = json.loads(call["raw"])
        if driver == "codex-cli":
            raw["events"].insert(
                2, {"type": "item.completed", "item": {"id": "item_1", "type": "command_execution"}}
            )
        else:
            raw["choices"][0]["message"]["tool_calls"] = [{"id": "call_1"}]
        call["raw"] = json.dumps(raw)
    elif fault == "action":
        call.update(model_evidence(driver, 1, {"action": {"type": "wait", "ms": 100}, "why": "Try this."}))
    else:
        call["prompt"] = call["prompt"].replace('"Current goal."', '"Use the hidden shortcut."')
    write_rows(tmp_path / "driver_io.jsonl", calls)
    with pytest.raises(ValueError):
        load_attempt(tmp_path)


def test_nonpass_is_reviewable_without_believing_forged_pass(tmp_path):
    result, status, _, _ = make_attempt(tmp_path, passed=False)
    assert load_attempt(tmp_path, require_pass=False)[1]["verdict"] == "unverified"
    with pytest.raises(ValueError, match="no verified pass"):
        load_attempt(tmp_path)
    result["verdict"] = status["verdict"] = "passed"
    write_json(tmp_path / "result.json", result)
    write_rows(tmp_path / "status.jsonl", [status])
    with pytest.raises(ValueError, match="independent judge"):
        load_attempt(tmp_path)


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("driver", "mock"),
        ("driver", "external"),
        ("seed_save_sha256", "e" * 64),
        ("from_node", "old_checkpoint"),
        ("origin_assisted", True),
        ("goal_sha256", "f" * 64),
    ],
)
def test_rejects_inadmissible_provenance(tmp_path, field, value):
    make_attempt(tmp_path)
    path = tmp_path / "manifest.json"
    manifest = json.loads(path.read_bytes())
    manifest[field] = value
    write_json(path, manifest)
    with pytest.raises(ValueError):
        load_attempt(tmp_path, require_pass=False)


@pytest.mark.parametrize(
    "scenario",
    [
        "gap",
        "replayed call",
        "replayed observation",
        "fallback",
        "marker",
        "raw",
        "invalid call",
        "torn tail",
        "operator stop",
    ],
)
def test_rejects_corrupted_or_assisted_evidence(tmp_path, scenario):
    result, status, turns, calls = make_attempt(tmp_path)
    if scenario == "gap":
        turns.pop(4)
    elif scenario == "replayed call":
        calls[1]["raw"] = calls[0]["raw"]
    elif scenario == "replayed observation":
        sample = tmp_path / "mailbox/obs_000005.json"
        sample.write_bytes(sample.with_name("obs_000004.json").read_bytes())
    elif scenario == "fallback":
        turns[1]["decision"]["source"] = "fallback"
    elif scenario == "marker":
        turns[1]["action"] = {"type": "go_to", "marker": 0}
    elif scenario == "raw":
        turns[1]["action"] = {"type": "raw"}
    elif scenario == "invalid call":
        calls[1]["valid"] = False
    elif scenario == "operator stop":
        result["stop_reason"] = status["stop_reason"] = "stopped"
    write_rows(tmp_path / "driver_io.jsonl", calls)
    write_rows(tmp_path / "turns.jsonl", turns)
    write_json(tmp_path / "result.json", result)
    write_rows(tmp_path / "status.jsonl", [status])
    if scenario == "torn tail":
        with (tmp_path / "turns.jsonl").open("ab") as stream:
            stream.write(b'{"turn":')
    with pytest.raises(ValueError):
        load_attempt(tmp_path, require_pass=False)


@pytest.mark.parametrize("driver", ("claude-cli", *_NEW_DRIVERS))
@pytest.mark.parametrize("damage", [None, "wrong error", "changed prompt", "valid twice"])
def test_one_autonomous_retry_requires_an_observed_rejection_and_matching_request(tmp_path, damage, driver):
    result, status, turns, calls = make_attempt(tmp_path, driver=driver)
    retry = calls[0]
    action = turns[1]["action"] if damage == "valid twice" else {"type": "heal"}
    first = model_evidence(driver, "initial", {"action": action, "why": "Try this.", "note": "Current goal."})
    error = "heal requires game mode" if damage != "wrong error" else "invented"
    invalid = {**retry, **first, "valid": False, "error": error}
    calls.insert(0, invalid)
    retry["call"] = 1
    retry["prompt"] += f"\nYour previous reply was rejected: {error}. Reply again with one valid JSON object."
    if damage == "changed prompt":
        retry["prompt"] = retry["prompt"].replace("Recent turns", "Other turns")
    turns[1]["decision"]["calls"] = [
        {k: c[k] for k in ("call", "error", "source", "latency_s")} for c in calls[:2]
    ]
    result["model_calls"] = status["model_calls"] = len(calls)
    write_rows(tmp_path / "driver_io.jsonl", calls)
    write_rows(tmp_path / "turns.jsonl", turns)
    write_json(tmp_path / "result.json", result)
    write_rows(tmp_path / "status.jsonl", [status])
    if damage:
        with pytest.raises(ValueError):
            load_attempt(tmp_path)
    else:
        _, final, _ = load_attempt(tmp_path)
        assert final["model_calls"] == final["model_turns"] + 1


def test_reject_input_from_a_load_screen_before_review_even_for_a_nonpass(tmp_path):
    _, _, turns, _ = make_attempt(tmp_path)
    # The preceding physical sample is authoritative even without a menu label.
    sample = turns[2]["after"]
    sample.update(mode=2, top_menu=1038, hp=0.064)
    write_json(tmp_path / "mailbox" / "obs_000002.json", sample)
    write_rows(tmp_path / "turns.jsonl", turns)
    with pytest.raises(ValueError, match="load menu"):
        load_attempt(tmp_path, require_pass=False)


@pytest.mark.parametrize(
    "fault", [None, "payload", "turn", "call", "gap", "trailing", "limit", "empty", "actor"]
)
@pytest.mark.parametrize("driver", ("claude-cli", *_NEW_DRIVERS))
def test_audit_only_skips_confirmed_launch_failures_at_the_same_gate(tmp_path, fault, driver):
    result, _, _, calls = make_attempt(tmp_path, driver=driver)
    failed = dict(
        turn=1, call=0, transport_attempt=0, transport=True, source="model",
        error="launch_failed: [WinError 2] missing process", latency_s=0.001, valid=False,
        at="2026-12-15T18:42:02+00:00",
    )
    if fault == "payload":
        failed["raw"] = calls[1]["raw"]
    elif fault == "turn":
        failed["turn"] = 2
    elif fault == "call":
        failed["call"] = 1
    elif fault == "gap":
        failed["transport_attempt"] = 1
    elif fault == "empty":
        failed["error"] = "empty output"
    elif fault == "actor":
        failed["source"] = "external"
    if fault == "trailing":
        calls.append(failed)
    elif fault == "limit":
        calls[1:1] = [dict(failed, transport_attempt=i) for i in range(4)]
    else:
        calls.insert(1, failed)
    write_rows(tmp_path / "driver_io.jsonl", calls)
    if fault or driver in ("openai-compatible", "deepseek"):
        with pytest.raises(ValueError):
            load_attempt(tmp_path, require_pass=False)
    else:
        assert load_attempt(tmp_path)[1] == result


@pytest.mark.parametrize("driver", ["claude-cli", *_NEW_DRIVERS])
def test_audit_routes_only_a_current_disclosed_door_for_new_clean_runs(driver):
    from vibqa.play.breadcrumb_audit import _validated_reply
    from vibqa.play.protocol import ActionError

    manifest = {"driver": driver, "model": "test"}
    survey = [dict(i=0, via_ref="00000007"), dict(i=1, via_ref="000000DA")]
    view = dict(mode="game", nearby=[], survey=survey)

    def accept(action, **changes):
        evidence = model_evidence(driver, "1", dict(action=action, why="Approach the second entrance."))
        return _validated_reply(evidence, dict(view, **changes), manifest, set(), 0)["action"]

    walk = dict(type="go_to", ref="000000DA")
    with pytest.raises(ActionError, match="nearby"):
        accept(walk)  # the same request was rejected in older sessions
    manifest["survey_door_refs"] = True
    assert accept(walk) == dict(type="travel", option=1)
    assert accept(walk, nearby=[dict(ref="000000DA")]) == walk
    blocked = [dict(i=0, via_ref="000000DA", no_route=True)]
    for changes in (dict(mode="menu"), dict(survey=[]), dict(survey=blocked)):
        with pytest.raises(ActionError):
            accept(walk, **changes)
    for action in (dict(walk, type="attack"), dict(walk, type="follow"), dict(walk, marker=0)):
        with pytest.raises(ActionError):
            accept(action)


@pytest.mark.parametrize("driver", ["claude-cli", *_NEW_DRIVERS])
def test_audit_matches_interrupted_arrival_repairs_and_accepts_old_traces(driver):
    from vibqa.play.breadcrumb_audit import _validated_reply
    from vibqa.play.protocol import ActionError

    manifest = {"driver": driver, "model": "test"}
    done = {"action": {"type": "done"}, "why": "I arrived."}
    call = model_evidence(driver, "1", done)
    obs = {"menu": {"kind": "generic", "options": [{"i": 0}]}, "last": None}
    assert _validated_reply(call, obs, manifest, set(), 0)["action"]["type"] == "done"
    obs["last"] = {"resume_play": "Resume play first."}
    with pytest.raises(ActionError, match="resume play"):
        _validated_reply(call, obs, manifest, set(), 0)
    click = {"action": {"type": "menu_select", "option": 0}, "why": "Resume."}
    reply = _validated_reply(model_evidence(driver, "2", click), obs, manifest, set(), 0)
    assert reply["action"] == click["action"]
    walk = {"action": {"type": "go_to", "ref": "000000DA"}, "why": "Inspect book."}
    disclosed = {"nearby": [], "local_training": {"book": {"ref": "000000DA"}}}
    request = model_evidence(driver, "3", walk)
    assert _validated_reply(request, disclosed, manifest, set(), 0)["action"] == walk["action"]
    with pytest.raises(ActionError, match="nearby"):
        _validated_reply(request, {"nearby": []}, manifest, set(), 0)
