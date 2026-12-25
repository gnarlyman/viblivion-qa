"""Claude screenshot transport with a local mock subprocess."""

from __future__ import annotations

import base64
import json
import subprocess
from pathlib import Path
from typing import Any

import pytest

from vibqa.play import drivers
from vibqa.play.drivers import ClaudeCliDriver, DecisionRequest, ExternalDriver, MockDriver, user_prompt

_PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jSfkAAAAASUVORK5CYII="
_REPLY = {"action": {"type": "wait", "ms": 100}, "why": "Let time pass."}


def _request(screenshot: Path | None = None) -> DecisionRequest:
    return DecisionRequest("Explore", "Rules", [], "", {"mode": "game"}, 1, screenshot=screenshot)


def test_claude_image_uses_stream_json_and_logs_only_the_result(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    shot = tmp_path / "frame.png"
    shot.write_bytes(base64.b64decode(_PNG))
    driver = ClaudeCliDriver("test-model", "Rules", exe=tmp_path / "claude.exe")
    request = _request(shot)
    result = {
        "type": "result",
        "subtype": "success",
        "structured_output": _REPLY,
        "usage": {"input_tokens": 42},
        "total_cost_usd": 0.001,
    }

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert args[args.index("--input-format") + 1] == "stream-json"
        assert args[args.index("--output-format") + 1] == "stream-json"
        assert args[args.index("--tools") + 1] == ""
        assert "--verbose" in args and "--strict-mcp-config" in args and "--no-session-persistence" in args
        assert "--replay-user-messages" not in args and all(_PNG not in arg for arg in args)
        assert kwargs["input"].endswith("\n") and len(kwargs["input"].splitlines()) == 1
        message = json.loads(kwargs["input"])
        assert message == {
            "type": "user",
            "parent_tool_use_id": None,
            "message": {
                "role": "user",
                "content": [
                    {"type": "text", "text": user_prompt(request)},
                    {"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": _PNG}},
                ],
            },
        }
        upload_echo = kwargs["input"]
        return subprocess.CompletedProcess(args, 0, upload_echo + json.dumps(result) + "\n", "")

    monkeypatch.setattr(subprocess, "run", run)
    decision = driver.decide(request)
    assert decision.reply == _REPLY and decision.error is None
    assert decision.prompt == user_prompt(request) and json.loads(decision.raw) == result
    assert decision.usage == {"input_tokens": 42} and decision.cost_usd == 0.001
    assert _PNG not in decision.prompt and _PNG not in decision.raw and str(shot) not in decision.prompt


def test_claude_without_screenshot_keeps_plain_text_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    request = _request()
    raw = json.dumps({"structured_output": _REPLY})
    driver = ClaudeCliDriver("test-model", "Rules", exe=Path("claude.exe"))

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        assert "--input-format" not in args and "--verbose" not in args
        assert args[args.index("--output-format") + 1] == "json"
        assert kwargs["input"] == user_prompt(request)
        return subprocess.CompletedProcess(args, 0, raw, "")

    monkeypatch.setattr(subprocess, "run", run)
    decision = driver.decide(request)
    assert decision.reply == _REPLY and decision.raw == raw and decision.error is None


def test_claude_long_rules_go_through_a_file_and_effort_is_passed(tmp_path: Path) -> None:
    rules = "R" * 60_000  # over Windows' 32 KB command-line limit (WinError 206)
    driver = ClaudeCliDriver("test-model", rules, exe=Path("claude.exe"), workdir=tmp_path, effort="low")
    args = driver.command()
    assert "--system-prompt" not in args
    path = Path(args[args.index("--system-prompt-file") + 1])
    assert path.read_text(encoding="utf-8") == rules
    assert args[args.index("--effort") + 1] == "low"
    assert sum(len(a) for a in args) < 32_000
    assert "--effort" not in ClaudeCliDriver("m", "Rules", exe=Path("claude.exe"), workdir=tmp_path).command()


@pytest.mark.parametrize("missing_result", [True, False])
def test_claude_image_errors_do_not_log_image_data(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, missing_result: bool
) -> None:
    shot = tmp_path / "frame.png"
    shot.write_bytes(base64.b64decode(_PNG))
    driver = ClaudeCliDriver("test-model", "Rules", exe=tmp_path / "claude.exe")

    def run(args: list[str], **kwargs: Any) -> subprocess.CompletedProcess[str]:
        stdout = kwargs["input"] + "malformed message\n"
        if not missing_result:
            stdout += json.dumps({"type": "result", "is_error": True, "errors": [_PNG]}) + "\n"
        return subprocess.CompletedProcess(args, 1, stdout, f"echoed transport data {_PNG}")

    monkeypatch.setattr(subprocess, "run", run)
    decision = driver.decide(_request(shot))
    if missing_result:
        assert decision.error == "missing stream result rc=1" and decision.raw == ""
    else:
        assert decision.error is not None and "[image omitted]" in decision.error
    assert _PNG not in decision.prompt and _PNG not in decision.raw and _PNG not in (decision.error or "")


@pytest.mark.parametrize("exists", [True, False])
def test_claude_missing_or_invalid_screenshot_fails_before_launch(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, exists: bool
) -> None:
    shot = tmp_path / "frame.png"
    if exists:
        shot.write_bytes(b"junk data")

    def run(*args: Any, **kwargs: Any) -> Any:
        pytest.fail("launched the CLI despite an invalid screenshot")

    monkeypatch.setattr(subprocess, "run", run)
    decision = ClaudeCliDriver("test-model", "Rules", exe=Path("claude.exe")).decide(_request(shot))
    assert decision.error == ("screenshot_not_png" if exists else "screenshot_unreadable")


def test_other_drivers_do_not_read_or_share_the_screenshot(tmp_path: Path) -> None:
    shot = tmp_path / "missing.png"
    request = _request(shot)
    assert MockDriver("noop").decide(request).error is None
    request.cancel = lambda: True
    assert ExternalDriver(tmp_path).decide(request).error == "cancelled"
    pending = (tmp_path / "pending_0001_001.json").read_text(encoding="utf-8")
    assert "screenshot" not in json.loads(pending) and str(shot) not in pending


def test_the_claude_child_caches_for_minutes_only(monkeypatch: pytest.MonkeyPatch) -> None:
    # An hour's cache costs twice the input to write, and no later turn reads what a turn wrote.
    monkeypatch.setenv("CLAUDE_CODE_SESSION_ID", "parent")
    monkeypatch.setenv("PATH_FOR_TEST", "kept")
    env = drivers._child_env()
    assert env["FORCE_PROMPT_CACHING_5M"] == "1" and env["PATH_FOR_TEST"] == "kept"
    assert "CLAUDE_CODE_SESSION_ID" not in env
