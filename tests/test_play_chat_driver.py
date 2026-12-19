"""OpenAI-compatible decision transport exercised without a live API."""

from __future__ import annotations

import asyncio
import base64
import json
from pathlib import Path
from typing import Any

import httpx
import pytest

import vibqa.play.chat_driver as chat
from vibqa.play.chat_driver import ChatDriver, parse_chat_completion, validate_chat_base_url
from vibqa.play.drivers import DecisionRequest, user_prompt

_KEY = "private-test-token"
_MODEL = "third-party/any:model-tag"
_PNG = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+jSfkAAAAASUVORK5CYII="
_REPLY = {"action": {"type": "wait", "ms": 100}, "why": "Let time pass."}


def _request(screenshot: Path | None = None) -> DecisionRequest:
    return DecisionRequest(
        "Explore", "Rules", [], "", {"mode": "game"}, 1, repair_error="Missing action", screenshot=screenshot
    )


def _response(content: str, **metadata: Any) -> dict[str, Any]:
    return {
        "id": "provider-turn-id",
        "model": "provider/reported-version",
        "choices": [{"message": {"role": "assistant", "content": content}, "finish_reason": "stop"}],
        "usage": {
            "prompt_tokens": 10,
            "prompt_tokens_details": {"cached_tokens": 4},
            "completion_tokens": 5,
            "total_tokens": 15,
        },
        **metadata,
    }


def test_explicit_model_and_existing_prompt_are_sent_and_usage_is_normalized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("PROVIDER_KEY", _KEY)
    monkeypatch.setenv("OPENAI_API_KEY", "unrelated-openai-key")
    request = _request()

    def handle(outgoing: httpx.Request) -> httpx.Response:
        assert outgoing.method == "POST"
        assert str(outgoing.url) == "https://provider.example/compatible/v1/chat/completions"
        assert outgoing.headers["Authorization"] == f"Bearer {_KEY}"
        assert json.loads(outgoing.content) == {
            "model": _MODEL,
            "messages": [
                {"role": "system", "content": "Rules"},
                {"role": "user", "content": user_prompt(request)},
            ],
            "stream": False,
        }
        return httpx.Response(200, json=_response(json.dumps(_REPLY), extra={"credential": _KEY}))

    driver = ChatDriver(
        _MODEL,
        "Rules",
        base_url="https://provider.example/compatible/v1/",
        api_key_env="PROVIDER_KEY",
        transport=httpx.MockTransport(handle),
    )
    decision = driver.decide(request)
    assert driver.name == "openai-compatible" and driver.model == _MODEL
    assert decision.error is None and decision.reply == _REPLY and decision.source == "model"
    assert decision.prompt == user_prompt(request) and decision.cost_usd is None
    assert decision.model_id == "provider/reported-version"
    assert decision.usage == {
        "input_tokens": 6,
        "cache_read_input_tokens": 4,
        "output_tokens": 5,
        "total_tokens": 15,
    }
    evidence = parse_chat_completion(decision.raw)
    assert evidence.completion_id == "provider-turn-id" and evidence.finish_reason == "stop"
    assert evidence.model_id == decision.model_id and evidence.usage == decision.usage
    assert json.loads(evidence.content) == _REPLY
    assert _KEY not in decision.raw and "extra" not in decision.raw


def test_image_is_inline_and_echoes_are_scrubbed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROVIDER_KEY", _KEY)
    image = tmp_path / "frame.png"
    image.write_bytes(base64.b64decode(_PNG))
    request = _request(image)

    def handle(outgoing: httpx.Request) -> httpx.Response:
        content = json.loads(outgoing.content)["messages"][1]["content"]
        assert content == [
            {"type": "text", "text": user_prompt(request)},
            {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{_PNG}"}},
        ]
        echoed = {**_REPLY, "why": f"data:image/png;base64,{_PNG} {_PNG} {_KEY} {image}"}
        return httpx.Response(200, json=_response(json.dumps(echoed), input=content))

    driver = ChatDriver(
        _MODEL,
        "Rules",
        base_url="https://provider.example/v1",
        api_key_env="PROVIDER_KEY",
        transport=httpx.MockTransport(handle),
    )
    decision = driver.decide(request)
    assert decision.error is None
    assert (
        decision.reply["why"] == "[image omitted] [image omitted] [credential omitted] [image path omitted]"
    )
    assert not any(value in decision.raw for value in (_PNG, _KEY, "frame.png"))
    assert decision.prompt == user_prompt(request)


def test_escaped_credential_is_scrubbed_from_raw_and_parsed_reply(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROVIDER_KEY", _KEY)
    escaped = "".join(f"\\u{ord(char):04x}" for char in _KEY)
    reply = json.dumps({**_REPLY, "note": "placeholder"}).replace("placeholder", escaped)
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=_response(reply)))
    driver = ChatDriver(
        _MODEL,
        "Rules",
        base_url="https://provider.example/v1",
        api_key_env="PROVIDER_KEY",
        transport=transport,
    )
    decision = driver.decide(_request())
    assert decision.reply["note"] == "[credential omitted]"
    assert escaped not in parse_chat_completion(decision.raw).content


@pytest.mark.parametrize(
    "url",
    [
        "",
        "example.com/v1",
        "//example.com/v1",
        "http://example.com/v1",
        "http://127.0.0.1.example.com/v1",
        "https://user:secret@provider.example/v1",
        "https://@provider.example/v1",
        "https://provider.example/v1?api_key=secret",
        "https://provider.example/v1#secret",
        "https://provider.example:90000/v1",
        "https://provider.example\\@localhost/v1",
    ],
)
def test_invalid_endpoint_does_not_echo_its_value(url: str) -> None:
    with pytest.raises(ValueError) as caught:
        validate_chat_base_url(url)
    assert "secret" not in str(caught.value)


@pytest.mark.parametrize("url", ["http://localhost:11434/v1", "http://127.0.0.1/v1", "http://[::1]/v1"])
def test_loopback_allows_anonymous_api_and_preserves_full_route(url: str) -> None:
    endpoint = f"{url}/chat/completions"

    def handle(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == endpoint
        assert "Authorization" not in request.headers
        return httpx.Response(200, json={"choices": [{"message": {"content": json.dumps(_REPLY)}}]})

    driver = ChatDriver(
        _MODEL, "Rules", base_url=endpoint, api_key_env=None, transport=httpx.MockTransport(handle)
    )
    decision = driver.decide(_request())
    assert decision.reply == _REPLY and decision.model_id is None and decision.usage == {}


@pytest.mark.parametrize("env", [None, "OPENAI_API_KEY", "openai_api_key", "literal-api-key"])
def test_remote_endpoint_requires_its_own_credential_setting(env: str | None) -> None:
    with pytest.raises(ValueError):
        ChatDriver(_MODEL, "Rules", base_url="https://provider.example/v1", api_key_env=env)


def test_missing_key_invalid_image_and_cancellation_fail_before_transport(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv("PROVIDER_KEY", raising=False)

    def handle(request: httpx.Request) -> httpx.Response:
        pytest.fail("POST was sent despite an invalid request")

    driver = ChatDriver(
        _MODEL,
        "Rules",
        base_url="https://provider.example/v1",
        api_key_env="PROVIDER_KEY",
        transport=httpx.MockTransport(handle),
    )
    assert driver.decide(_request()).error == "chat_transport_api_key_missing_or_invalid"
    monkeypatch.setenv("PROVIDER_KEY", "injected\r\nheader")
    assert driver.decide(_request()).error == "chat_transport_api_key_missing_or_invalid"
    monkeypatch.setenv("PROVIDER_KEY", _KEY)
    screenshot = tmp_path / "frame.png"
    request = _request(screenshot)
    assert driver.decide(request).error == "screenshot_unreadable"
    screenshot.write_bytes(b"fake png")
    assert driver.decide(request).error == "screenshot_not_png"
    monkeypatch.setattr(chat, "_MAX_IMAGE_BYTES", 2)
    assert driver.decide(request).error == "screenshot_too_large"
    request.cancel = lambda: True
    assert driver.decide(request).error == "cancelled"


@pytest.mark.parametrize("status", [302, 401, 429, 503])
def test_http_errors_never_follow_redirects_or_expose_body(
    status: int, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("PROVIDER_KEY", _KEY)
    paths = []

    def handle(request: httpx.Request) -> httpx.Response:
        paths.append(str(request.url))
        return httpx.Response(status, text=f"echoed {_KEY}", headers={"Location": "https://redirect.example"})

    driver = ChatDriver(
        _MODEL,
        "Rules",
        base_url="https://provider.example/v1",
        api_key_env="PROVIDER_KEY",
        transport=httpx.MockTransport(handle),
    )
    decision = driver.decide(_request())
    assert paths == ["https://provider.example/v1/chat/completions"]
    assert decision.error == f"chat_transport_http_{status}" and decision.raw == ""
    assert decision.reply is None and decision.prompt == user_prompt(_request())


def test_session_deadline_limits_even_a_long_chat_timeout():
    async def slow(request):
        await asyncio.sleep(0.4)
        pytest.fail("provider request outlived the session deadline")

    driver = ChatDriver(_MODEL, "Rules", base_url="http://localhost:8000/v1", timeout_s=60,
                        api_key_env=None, transport=httpx.MockTransport(slow))
    request = _request()
    request.deadline = chat.time.monotonic() + 0.02
    assert driver.decide(request).error == "driver_timeout"


def test_timeout_connection_failure_and_response_limit(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PROVIDER_KEY", _KEY)

    async def slow(request: httpx.Request) -> httpx.Response:
        await asyncio.sleep(1)
        pytest.fail("request outlived its deadline")

    def broken(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError(f"echoed {_KEY}", request=request)

    def oversized(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, content=b"x" * 101)

    monkeypatch.setattr(chat, "_MAX_RESPONSE_BYTES", 100)
    for handle, error in [
        (slow, "driver_timeout"),
        (broken, "chat_transport_request_failed"),
        (oversized, "chat_transport_response_too_large"),
    ]:
        driver = ChatDriver(
            _MODEL,
            "Rules",
            base_url="https://provider.example/v1",
            timeout_s=0.02,
            api_key_env="PROVIDER_KEY",
            transport=httpx.MockTransport(handle),
        )
        decision = driver.decide(_request())
        assert decision.error == error and decision.raw == "" and decision.reply is None


@pytest.mark.parametrize(
    ("response", "error"),
    [
        ({"object": "unexpected"}, "chat_invalid_response"),
        (_response("", choices=[{"message": {"content": None}}]), "chat_empty_reply"),
        (
            _response("", choices=[{"message": {"content": "{}", "refusal": "private detail"}}]),
            "chat_refusal",
        ),
        (
            _response("", choices=[{"message": {"content": "{}"}, "finish_reason": "length"}]),
            "chat_truncated_reply",
        ),
        (
            _response("", choices=[{"message": {"content": "{}", "tool_calls": [{"id": "call"}]}}]),
            "chat_tool_reply",
        ),
    ],
)
def test_unusable_provider_response_is_rejected(response: dict[str, Any], error: str) -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=response))
    driver = ChatDriver(
        _MODEL, "Rules", base_url="http://localhost/v1", api_key_env=None, transport=transport
    )
    decision = driver.decide(_request())
    assert decision.error == error and decision.raw == "" and decision.reply is None


def test_malformed_model_text_is_available_for_normal_session_repair() -> None:
    transport = httpx.MockTransport(lambda _: httpx.Response(200, json=_response("{broken json")))
    driver = ChatDriver(
        _MODEL, "Rules", base_url="http://localhost/v1", api_key_env=None, transport=transport
    )
    decision = driver.decide(_request())
    assert decision.error is None and decision.reply == "{broken json"
    assert parse_chat_completion(decision.raw).content == decision.reply
