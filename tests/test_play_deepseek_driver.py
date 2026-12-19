"""DeepSeek chat transport and AI-play selection, exercised without a live API."""

from __future__ import annotations

import argparse
import base64
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import httpx
import pytest

from vibqa.config import _parse_play
from vibqa.play import cli
from vibqa.play.chat_driver import ChatDriver, parse_chat_completion
from vibqa.play.deepseek_driver import (
    DEEPSEEK_API_KEY_ENV,
    DEEPSEEK_BASE_URL,
    DeepSeekDriver,
)
from vibqa.play.drivers import MODEL_DRIVERS, DecisionRequest, user_prompt

_KEY = "private-deepseek-test-token"
_MODEL = "deepseek-flash"
_PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jSfkAAAAASUVORK5CYII="
_REPLY = {"action": {"type": "wait", "ms": 100}, "why": "Let time pass."}


def _request(screenshot: Path | None = None) -> DecisionRequest:
    return DecisionRequest(
        "Explore", "Rules", [], "", {"mode": "game"}, 1, repair_error="Missing action", screenshot=screenshot
    )


def _response(content: str, **usage: Any) -> dict[str, Any]:
    return {
        "id": "deepseek-completion-id",
        "model": _MODEL,
        "choices": [
            {
                "message": {
                    "role": "assistant",
                    "content": content,
                    "reasoning_content": "private chain of thought",
                },
                "finish_reason": "stop",
            }
        ],
        "usage": {
            "prompt_tokens": 10,
            "prompt_cache_hit_tokens": 4,
            "prompt_cache_miss_tokens": 6,
            "prompt_tokens_details": {"cached_tokens": 4},
            "completion_tokens": 7,
            "completion_tokens_details": {"reasoning_tokens": 5},
            "total_tokens": 17,
            **usage,
        },
    }


def test_official_endpoint_uses_deepseek_key_effort_and_normalizes_usage(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(DEEPSEEK_API_KEY_ENV, _KEY)
    request = _request()

    def handle(outgoing: httpx.Request) -> httpx.Response:
        assert outgoing.method == "POST"
        assert str(outgoing.url) == f"{DEEPSEEK_BASE_URL}/chat/completions"
        assert outgoing.headers["Authorization"] == f"Bearer {_KEY}"
        assert json.loads(outgoing.content) == {
            "model": _MODEL,
            "messages": [
                {"role": "system", "content": "Rules"},
                {"role": "user", "content": user_prompt(request)},
            ],
            "stream": False,
            "reasoning_effort": "high",
        }
        return httpx.Response(200, json=_response(json.dumps(_REPLY)))

    driver = DeepSeekDriver(
        _MODEL, "Rules", effort="high", transport=httpx.MockTransport(handle)
    )
    decision = driver.decide(request)
    assert driver.name == "deepseek" and driver.model == _MODEL
    assert driver.effort == "high" and driver.api_key_env == DEEPSEEK_API_KEY_ENV
    assert decision.error is None and decision.reply == _REPLY and decision.source == "model"
    assert decision.cost_usd is None and decision.model_id == _MODEL
    assert decision.usage == {
        "input_tokens": 6,
        "cache_read_input_tokens": 4,
        "output_tokens": 7,
        "total_tokens": 17,
    }
    evidence = parse_chat_completion(decision.raw)
    assert evidence.completion_id == "deepseek-completion-id" and evidence.finish_reason == "stop"
    assert evidence.model_id == _MODEL and evidence.usage == decision.usage
    assert json.loads(evidence.content) == _REPLY
    # Thinking text is neither replayed to the game nor committed to the evidence log.
    assert "reasoning_content" not in decision.raw and "private chain" not in decision.raw


def test_legacy_top_level_cache_fields_are_enough_usage_evidence() -> None:
    usage = {
        "prompt_tokens": 10,
        "completion_tokens": 7,
        "total_tokens": 17,
        "prompt_cache_hit_tokens": 4,
        "prompt_cache_miss_tokens": 6,
    }
    transport = httpx.MockTransport(
        lambda _: httpx.Response(200, json=_response(json.dumps(_REPLY), **usage))
    )
    driver = DeepSeekDriver(
        _MODEL, "Rules", base_url="http://127.0.0.1:8000/v1", transport=transport
    )
    assert driver.api_key_env is None
    decision = driver.decide(_request())
    assert decision.usage == {
        "input_tokens": 6,
        "cache_read_input_tokens": 4,
        "output_tokens": 7,
        "total_tokens": 17,
    }
    assert parse_chat_completion(decision.raw).usage == decision.usage


def test_vision_model_receives_png_and_official_key_is_not_sent_to_other_hosts(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(DEEPSEEK_API_KEY_ENV, _KEY)
    image = tmp_path / "frame.png"
    image.write_bytes(base64.b64decode(_PNG))
    request = _request(image)

    def handle(outgoing: httpx.Request) -> httpx.Response:
        content = json.loads(outgoing.content)["messages"][1]["content"]
        assert content == [
            {"type": "text", "text": user_prompt(request)},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{_PNG}"}},
        ]
        return httpx.Response(200, json=_response(json.dumps(_REPLY)))

    driver = DeepSeekDriver(_MODEL, "Rules", transport=httpx.MockTransport(handle))
    decision = driver.decide(request)
    assert decision.error is None and decision.reply == _REPLY

    # A custom remote endpoint needs its own credential setting explicitly.
    with pytest.raises(ValueError, match="explicit"):
        DeepSeekDriver(_MODEL, "Rules", base_url="https://gateway.example/v1")
    monkeypatch.setenv("GATEWAY_KEY", "gateway-token")
    gateway = DeepSeekDriver(
        _MODEL,
        "Rules",
        base_url="https://gateway.example/v1",
        api_key_env="GATEWAY_KEY",
        transport=httpx.MockTransport(handle),
    )
    assert gateway.decide(request).error is None

    # Official provider keys stay with their official hosts.
    with pytest.raises(ValueError, match="reserved"):
        ChatDriver(_MODEL, "Rules", base_url="https://gateway.example/v1", api_key_env=DEEPSEEK_API_KEY_ENV)
    with pytest.raises(ValueError, match="reserved"):
        ChatDriver(_MODEL, "Rules", base_url=DEEPSEEK_BASE_URL, api_key_env="OPENAI_API_KEY")


def test_deepseek_aborted_completion_is_not_an_action(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(DEEPSEEK_API_KEY_ENV, _KEY)
    doc = _response(json.dumps(_REPLY))
    doc["choices"][0]["finish_reason"] = "aborted"
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=doc))
    driver = DeepSeekDriver(_MODEL, "Rules", transport=transport)
    decision = driver.decide(_request())
    assert decision.error == "chat_truncated_reply" and decision.reply is None
    assert decision.raw == ""


def test_text_only_model_rejects_a_screenshot_before_transport(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(DEEPSEEK_API_KEY_ENV, _KEY)
    image = tmp_path / "frame.png"
    image.write_bytes(base64.b64decode(_PNG))
    driver = DeepSeekDriver(
        "deepseek-v4-pro",
        "Rules",
        transport=httpx.MockTransport(lambda _: pytest.fail("POST was sent with an image")),
    )
    decision = driver.decide(_request(image))
    assert decision.error == "screenshot_not_supported" and decision.reply is None
    assert decision.raw == "" and decision.cost_usd is None


def test_game_environment_never_inherits_model_credentials(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from vibqa.play.session import PlaySession

    for name in ("DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GATEWAY_KEY"):
        monkeypatch.setenv(name, f"secret-{name}")
    monkeypatch.setenv("UNRELATED_VARIABLE", "kept")
    session = object.__new__(PlaySession)
    session.symbols = SimpleNamespace(shim_rvas=lambda: {})
    session.driver = SimpleNamespace(name="deepseek", api_key_env="GATEWAY_KEY")
    session.sandbox = tmp_path / "sandbox"
    session.dir = tmp_path / "session"
    session.attempt = 0
    session.mailbox = tmp_path / "mailbox"
    session.opt = SimpleNamespace(hold_timeout_s=10, senses=3)
    session.new_game = False
    session.fresh = False
    session.goal = {}
    env = session._env()
    assert not {"DEEPSEEK_API_KEY", "OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GATEWAY_KEY"} & env.keys()
    assert env["UNRELATED_VARIABLE"] == "kept"
    assert env["TES4_USER_DIR"] == str(session.sandbox)


def _make(tmp_path: Path, *flags: str, role: dict[str, Any]) -> Any:
    parser = argparse.ArgumentParser()
    cli.add_play_parser(parser.add_subparsers())
    args = parser.parse_args(["play", "start", "--build-id", "135", "--goal", "new_game", *flags])
    cfg = SimpleNamespace(play=_parse_play({"roles": {"driver": role}}))
    return cli._make_driver(cfg, args, tmp_path, "rules")


def test_cli_selects_deepseek_and_does_not_carry_another_providers_endpoint(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert "deepseek" in MODEL_DRIVERS
    monkeypatch.setenv(DEEPSEEK_API_KEY_ENV, _KEY)
    role = {"provider": "deepseek", "model": "deepseek-flash", "reasoning_effort": "low"}
    driver = _make(tmp_path, role=role)
    assert (driver.name, driver.model, driver.effort) == ("deepseek", "deepseek-flash", "low")
    assert str(driver.url) == f"{DEEPSEEK_BASE_URL}/chat/completions"
    assert driver.api_key_env == DEEPSEEK_API_KEY_ENV

    other = {
        "provider": "openai-compatible",
        "model": "vendor/model",
        "base_url": "https://gateway.example/v1",
        "api_key_env": "OTHER_KEY",
    }
    switched = _make(tmp_path, "--driver", "deepseek", "--model", "deepseek-v4-pro", role=other)
    assert str(switched.url) == f"{DEEPSEEK_BASE_URL}/chat/completions"
    assert switched.api_key_env == DEEPSEEK_API_KEY_ENV
    assert switched.effort is None

    with pytest.raises(SystemExit, match="Specify --model"):
        _make(tmp_path, "--driver", "deepseek", role={})
    with pytest.raises(SystemExit, match="requires --driver codex-cli, deepseek or claude-cli"):
        _make(
            tmp_path,
            "--driver",
            "openai-compatible",
            "--model",
            "vendor/model",
            "--reasoning-effort",
            "low",
            role={},
        )
    monkeypatch.setenv("GATEWAY_KEY", "gateway-token")
    gateway = _make(
        tmp_path,
        "--driver",
        "deepseek",
        "--model",
        "deepseek-flash",
        "--driver-base-url",
        "https://gateway.example/v1",
        "--driver-api-key-env",
        "GATEWAY_KEY",
        role={},
    )
    assert gateway.url.host == "gateway.example" and gateway.api_key_env == "GATEWAY_KEY"


def test_cli_reports_a_missing_configured_deepseek_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(DEEPSEEK_API_KEY_ENV, raising=False)
    role = {"provider": "deepseek", "model": "deepseek-flash"}
    with pytest.raises(ValueError, match="DEEPSEEK_API_KEY"):
        _make(tmp_path, role=role)
    monkeypatch.setenv(DEEPSEEK_API_KEY_ENV, _KEY)
    assert _make(tmp_path, role=role).name == "deepseek"
