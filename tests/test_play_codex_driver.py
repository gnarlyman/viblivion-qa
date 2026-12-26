"""Codex transport and model selection controls without a network or game."""

import argparse
import json
import subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from vibqa.config import _parse_play
from vibqa.play import cli, codex_driver, protocol
from vibqa.play.codex_driver import CodexCliDriver, parse_codex_response, strict_schema
from vibqa.play.drivers import DecisionRequest, user_prompt
from vibqa.play.v3 import reply_schema_v3


def _events():
    return [
        {"type": "thread.started", "thread_id": "test-1"},
        {"type": "turn.started"},
        {
            "type": "item.completed",
            "item": {
                "type": "agent_message",
                "phase": "final_answer",
                "text": json.dumps({"action": {"type": "listen"}, "note": "Stay.", "why": "Listen."}),
            },
        },
        {
            "type": "turn.completed",
            "usage": {
                "input_tokens": 500,
                "cached_input_tokens": 400,
                "output_tokens": 32,
                "reasoning_output_tokens": 4,
            },
        },
    ]


def _driver(tmp_path, **kwargs):
    return CodexCliDriver(
        "my-model",
        "rules",
        workdir=tmp_path / "isolated",
        schema=reply_schema_v3(clean=True),
        exe="codex",
        **kwargs,
    )


def _process(monkeypatch):
    child = MagicMock()
    child.returncode = 0
    child.poll.return_value = 0
    child.__enter__.return_value = child
    child.communicate.return_value = ("\n".join(map(json.dumps, _events())), None)
    launch = MagicMock(return_value=child)
    monkeypatch.setattr(subprocess, "Popen", launch)
    monkeypatch.setattr(codex_driver, "lean_catalog", lambda *a: None)
    return launch, child


ENTRY = {"slug": "my-model", "shell_type": "unified_exec", "tool_mode": "code_mode_only", "context_window": 9,
         "base_instructions": "You are Codex."}


def test_the_tools_of_the_cli_are_left_out_of_the_call(tmp_path, monkeypatch):
    """5,488 tokens for a call that says "ok", 1,564 with this (AI-722)."""
    known = MagicMock(return_value=SimpleNamespace(stdout=json.dumps(
        {"models": [{"slug": "other"}, ENTRY]}).encode()))
    monkeypatch.setattr(subprocess, "run", known)
    lean = codex_driver.lean_catalog("codex", "my-model")
    assert lean == {"models": [{"slug": "my-model", "shell_type": "disabled", "tool_mode": "direct",
                                "context_window": 9, "base_instructions": ""}]}
    assert codex_driver.lean_catalog("codex", "unknown") is None
    known.return_value.stdout = b"error: unrecognized subcommand"
    assert codex_driver.lean_catalog("codex", "my-model") is None


@pytest.mark.parametrize("answers, calls, lean", [
    ([True, True], 2, True), ([False, True, True], 3, False),  # an entry that the CLI does not take
    ([True, False], 2, True)])  # it did take it: a later fault has another reason
def test_a_cli_that_does_not_take_the_short_entry_gets_its_usual_call(
        tmp_path, monkeypatch, answers, calls, lean):
    launch, child = _process(monkeypatch)
    monkeypatch.setattr(codex_driver, "lean_catalog", lambda *a: {"models": [ENTRY]})
    good = child.communicate.return_value
    child.communicate.side_effect = [good if ok else ("", None) for ok in answers]
    driver = _driver(tmp_path)
    req = DecisionRequest("Explore", "rules", [], "Walk", {"mode": "game"}, 0)
    first, second = driver.decide(req), driver.decide(req)
    assert first.error is None and (second.error is None) is answers[-1] and launch.call_count == calls
    sent = [any(str(a).startswith("model_catalog_json=") for a in c.args[0]) for c in launch.call_args_list]
    assert sent[0] is True and sent[-1] is lean
    assert json.loads(driver.catalog_file.read_text(encoding="utf-8")) == {"models": [ENTRY]}


def test_codex_uses_fresh_restricted_turn_and_preserves_usage(tmp_path, monkeypatch):
    launch, child = _process(monkeypatch)
    image = tmp_path / "sample.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n")
    driver = _driver(tmp_path, effort="low")
    req = DecisionRequest("Explore", "rules", [], "Walk", {"mode": "game"}, 0, screenshot=image)
    decision = driver.decide(req)
    args = launch.call_args.args[0]
    assert args[args.index("--model") + 1] == "my-model"
    assert args[args.index("--image") + 1] == str(image)
    assert "--image" not in driver.command(None)
    assert launch.call_args.kwargs["cwd"] == tmp_path / "isolated"
    assert {"--ephemeral", "--ignore-user-config", "read-only", 'model_reasoning_effort="low"'} <= set(args)
    assert {"shell_tool", "apps", "multi_agent"} <= {
        args[i + 1] for i, v in enumerate(args) if v == "--disable"
    }
    assert driver.rules_file.read_text() == "rules"
    assert child.communicate.call_args.args[0] == decision.prompt == user_prompt(req)
    assert decision.model_id == driver.model and decision.cost_usd is None
    assert decision.usage["input_tokens"] == 100 and decision.usage["cache_read_input_tokens"] == 400
    assert parse_codex_response(decision.raw) == (decision.reply, "test-1", "my-model", decision.usage)
    assert json.loads(decision.reply)["action"] == {"type": "listen"}


@pytest.mark.parametrize("kind", ["incomplete", "tool", "duplicate", "counts", "commentary", "failed"])
def test_refuse_missing_or_unsafe_cli_evidence(kind):
    events = _events()
    if kind == "incomplete":
        events.pop()
    if kind == "tool":
        events[2]["item"]["type"] = "command_execution"
    if kind == "duplicate":
        events.insert(2, events[2])
    if kind == "counts":
        events[-1]["usage"]["cached_input_tokens"] = 501
    if kind == "commentary":
        events[2]["item"]["phase"] = "commentary"
    if kind == "failed":
        events[-1]["type"] = "turn.failed"
    with pytest.raises(ValueError):
        parse_codex_response(json.dumps({"model": "my-model", "events": events}))


@pytest.mark.parametrize("cancel", [True, False])
def test_cancel_or_timeout_reaps_only_the_driver(tmp_path, monkeypatch, cancel):
    _, child = _process(monkeypatch)
    child.poll.return_value = None
    child.communicate.side_effect = subprocess.TimeoutExpired("codex", 0.5)
    kill = MagicMock()
    monkeypatch.setattr(codex_driver, "kill_process_tree", kill)
    clock = iter([0, 0, 1 if cancel else 3, 4])
    monkeypatch.setattr(codex_driver, "time", SimpleNamespace(monotonic=lambda: next(clock)))
    req = DecisionRequest("Test", "rules", [], "", {}, 1, cancel=lambda: cancel and child.communicate.called)
    d = _driver(tmp_path, timeout_s=2).decide(req)
    assert d.error == ("cancelled" if cancel else "driver_timeout")
    kill.assert_called_once_with(child)


@pytest.mark.parametrize(
    "source",
    [protocol.reply_schema(1), protocol.reply_schema(2), reply_schema_v3(), reply_schema_v3(clean=True)],
)
def test_strict_variants_cover_the_selected_protocol(source):
    result = strict_schema(source)
    variants = result["properties"]["action"]["anyOf"]
    fields = source["properties"]["action"]["properties"]
    assert {s["properties"]["type"]["enum"][0] for s in variants} == set(fields["type"]["enum"])
    assert {key for v in variants for key in v["properties"]} == set(fields)
    for v in variants:
        assert set(v["properties"]) == set(v["required"])
        assert not v["additionalProperties"]
        assert set(v["properties"]) <= set(fields)
    if "marker" not in fields:
        assert "marker" not in json.dumps(variants)
    attacks = [v for v in variants if v["properties"]["type"]["enum"] == ["attack"]]
    if "style" in fields:
        assert {frozenset(v["required"]) for v in attacks} == {
            frozenset(("type", "ref")), frozenset(("type", "ref", "style"))
        }
        assert all(
            v["properties"]["style"]["enum"] == ["auto", "melee", "guarded", "backpedal", "tactical", "duel"]
            and v["properties"]["type"]["enum"] == ["attack"]
            for v in variants if "style" in v["properties"]
        )


def _make(path: Path, *flags, role=None):
    parser = argparse.ArgumentParser()
    cli.add_play_parser(parser.add_subparsers())
    args = parser.parse_args(["play", "start", "--build-id", "135", "--goal", "new_game", *flags])
    cfg = SimpleNamespace(play=_parse_play({"roles": {"driver": role or {}}}))
    return cli._make_driver(cfg, args, path, "rules")


def test_configured_arbitrary_models_and_provider_switching(tmp_path, monkeypatch):
    monkeypatch.setattr(codex_driver.shutil, "which", lambda _: "codex")
    role = {"provider": "codex-cli", "model": "any-new-id", "reasoning_effort": "low"}
    driver = _make(tmp_path, role=role)
    assert (driver.name, driver.model, driver.effort) == ("codex-cli", "any-new-id", "low")
    with pytest.raises(SystemExit, match="Specify --model"):
        _make(tmp_path, "--driver", "codex-cli")
    with pytest.raises(SystemExit, match="Specify --model"):
        _make(tmp_path, role={"provider": "openai-compatible"})
    with pytest.raises(SystemExit, match="Endpoint options"):
        _make(tmp_path, "--driver-base-url", "https://example.org")
    # Re-selecting an endpoint cannot redirect a configured key to another host.
    role = {
        "provider": "openai-compatible",
        "model": "arbitrary/v1:8b",
        "base_url": "https://example.test/v1",
        "api_key_env": "SERVICE_SECRET",
    }
    local = _make(tmp_path, "--driver-base-url", "http://127.0.0.1:1212/v1", role=role)
    assert local.model == role["model"] and local.api_key_env is None
    assert "JSON Schema" in local.rules and '"action"' in local.rules
    monkeypatch.delenv("SERVICE_SECRET", raising=False)
    with pytest.raises(ValueError, match="missing"):
        _make(tmp_path, role=role)
    with pytest.raises(ValueError, match="explicit"):
        _make(tmp_path, "--driver-base-url", "https://another.test/v1", role=role)


def test_does_not_replace_evidence_in_an_existing_directory(tmp_path):
    existing = tmp_path / "isolated"
    existing.mkdir()
    (existing / "rules.txt").write_text("old rules")
    _driver(tmp_path)
    assert (existing / "rules.txt").read_text() == "old rules"


@pytest.mark.parametrize(
    "driver", ["codex-cli", "openai-compatible", "deepseek", "claude-cli", "external", "mock"]
)
@pytest.mark.parametrize("enabled", [False, True])
def test_session_shares_images_only_with_enabled_model_drivers(tmp_path, driver, enabled):
    from vibqa.play.drivers import Decision
    from vibqa.play.session import PlaySession

    session = object.__new__(PlaySession)
    session.new_game = True
    session.driver = SimpleNamespace(name=driver)
    session.opt = SimpleNamespace(senses=3, driver_images=enabled)
    session.goal = {"goal_text": "Start"}
    session.rules = "rules"
    session.dir = tmp_path
    session.turns, session._onward = [], None
    session.progress = SimpleNamespace(alert=None)
    session._latest_frame = lambda: "frame.png"
    (tmp_path / "frame.png").write_bytes(b"test")
    session._append = MagicMock()
    reply = {"action": {"type": "listen"}, "why": "Listen.", "note": "Wait."}
    session._call_driver = MagicMock(return_value=Decision(reply, model_id="model"))
    session._decide({"last": {"action": "inspect"}}, 0, "")
    expected = enabled and driver not in ("external", "mock")
    assert bool(session._call_driver.call_args.args[0].screenshot) == expected
    log = session._append.call_args.args[1]
    assert log["driver"] == driver and log["model_id"] == "model" and bool(log["screenshot"]) == expected


def test_completed_turn_preserves_pre_reply_error_count_without_provider_text(tmp_path, monkeypatch):
    _, child = _process(monkeypatch)
    events = _events()
    events[2:2] = [{"type": "error", "message": "PRIVATE"} for _ in range(4)]
    child.communicate.return_value = ("\n".join(map(json.dumps, events)), None)
    decision = _driver(tmp_path).decide(DecisionRequest("Goal", "rules", [], "", {}, 0))
    assert decision.reply == events[-2]["item"]["text"]
    assert "PRIVATE" not in str(decision)
    assert [e["type"] for e in json.loads(decision.raw)["events"][2:-2]] == ["error"] * 4
    assert parse_codex_response(decision.raw) == (decision.reply, "test-1", "my-model", decision.usage)


@pytest.mark.parametrize("fault", ["trailing", "tool", "extra", "many", "rc", "unfinished", "message"])
def test_error_notices_never_excuse_ambiguous_codex_turns(tmp_path, monkeypatch, fault):
    _, child = _process(monkeypatch)
    events = _events()
    note = {"type": "error", "message": "PRIVATE"}
    events.insert(3 if fault == "trailing" else 2, note)
    if fault == "tool":
        events.insert(3, {"type": "item.completed", "item": {"type": "command_execution"}})
    if fault == "extra":
        note["item"] = {"type": "agent_message", "text": "PRIVATE"}
    if fault == "many":
        events[2:2] = [note] * 8
    if fault == "rc":
        child.returncode = 1
    if fault == "unfinished":
        events[-1]["type"] = "turn.failed"
    if fault == "message":
        note["message"] = {"type": "tool", "text": "PRIVATE"}
    child.communicate.return_value = ("\n".join(map(json.dumps, events)), None)
    decision = _driver(tmp_path).decide(DecisionRequest("Goal", "rules", [], "", {}, 0))
    assert decision.reply is None and decision.error and "PRIVATE" not in str(decision)


def test_unexpected_events_do_not_turn_into_actions_or_leak_tool_payloads(tmp_path, monkeypatch):
    _, child = _process(monkeypatch)
    events = _events()
    events.insert(2, {"type": "item.completed", "item": {"type": "command_execution", "text": "PRIVATE"}})
    child.communicate.return_value = ("\n".join(map(json.dumps, events)), None)
    decision = _driver(tmp_path).decide(DecisionRequest("Goal", "rules", [], "", {}, 0))
    assert decision.reply is None and "command_execution" in decision.error
    assert "PRIVATE" not in str(decision)


def test_a_plan_has_one_shape_for_each_kind_of_step_and_no_empty_fields_after_a_name(tmp_path, monkeypatch):
    """With nulls to write after a name, Astra wrote on inside it: "survey containerarchetype=" (AI-647)."""
    from vibqa.rt_play import minds, pilot

    schema = codex_driver.closed_schema(minds.closed_plan())
    assert schema["required"] == list(schema["properties"]) and schema["required"][-1] == "steps"
    assert {"type": "null"} in schema["properties"]["who"]["anyOf"]
    step = schema["properties"]["steps"]["items"]
    plain, with_needs = step["anyOf"]  # a step may name a thing that she must carry for it (AI-657)
    assert set(with_needs["required"]) - set(plain["required"]) == {"needs"}
    shapes = plain["properties"]["action"]["anyOf"]
    assert all(s["required"] == list(s["properties"]) and not s["additionalProperties"] for s in shapes)
    assert "null" not in json.dumps(step)
    assert {kind for s in shapes for kind in s["properties"]["type"]["enum"]} == set(minds.STEPS)

    _, child = _process(monkeypatch)
    plan = {"strategy": "Go on.", "who": None, "look_up": None, "errand": None, "goal": None,
            "steps": [{"action": {"type": "travel", "query": "Weye"}, "why": "It is near."}]}
    events = _events()
    events[-2]["item"]["text"] = json.dumps(plan)
    child.communicate.return_value = ("\n".join(map(json.dumps, events)), None)
    monkeypatch.setattr(codex_driver.shutil, "which", lambda _: "codex")
    mind = minds.PlannerMind("codex-cli", "my-model", workdir=tmp_path / "planner")
    got = mind.plan("goal", [], "", {}, 1)
    assert got.reply == {k: v for k, v in plan.items() if v} and got.usage["output_tokens"] == 32
    assert pilot.read_plan(got.reply)[0].steps[0].action == {"type": "travel", "query": "Weye"}
