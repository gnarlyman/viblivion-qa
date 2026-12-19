"""One stateless decision through an OpenAI-compatible Chat Completions endpoint."""

from __future__ import annotations

import asyncio
import base64
import ipaddress
import json
import math
import os
import re
import time
from dataclasses import dataclass
from typing import Any

import httpx

from vibqa.play.drivers import Decision, DecisionRequest, user_prompt

_CHAT_PATH = "/chat/completions"
_MAX_IMAGE_BYTES = 8 * 1024 * 1024
_MAX_REQUEST_BYTES = 12 * 1024 * 1024
_MAX_RESPONSE_BYTES = 1024 * 1024
_PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
_ENV_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]*\Z")


def _is_loopback(host: str) -> bool:
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def validate_chat_base_url(base_url: str) -> httpx.URL:
    """Resolve an explicit API base or full Chat Completions URL without embedded credentials."""
    if not base_url or any(c.isspace() or ord(c) < 32 or c in "\\?#" for c in base_url):
        raise ValueError("Chat API URL must be explicit and contain no query or fragment")
    try:
        url = httpx.URL(base_url)
    except httpx.InvalidURL:
        raise ValueError("Invalid Chat API URL") from None
    _, separator, remainder = base_url.partition("://")
    if not separator or not url.host or url.userinfo or "@" in remainder.partition("/")[0]:
        raise ValueError("Chat API URL must contain a host and no credentials")
    if url.port is not None and not 0 < url.port <= 65535:
        raise ValueError("Invalid Chat API port")
    if url.scheme != "https" and not (url.scheme == "http" and _is_loopback(url.host)):
        raise ValueError("Chat API URL requires HTTPS except for loopback addresses")
    path = url.raw_path.rstrip(b"/")
    if not path.endswith(_CHAT_PATH.encode("ascii")):
        path += _CHAT_PATH.encode("ascii")
    return url.copy_with(raw_path=path)


def validate_chat_api_key_env(api_key_env: str | None) -> None:
    if api_key_env is not None and not _ENV_NAME.fullmatch(api_key_env):
        raise ValueError("Chat API key setting must be an environment variable name")


@dataclass(frozen=True, slots=True)
class ChatCompletion:
    completion_id: str | None
    model_id: str | None
    usage: dict[str, int]
    content: str
    finish_reason: str | None


class _ChatTransportError(Exception):
    pass


class _UnusableCompletion(ValueError):
    def __init__(self, error: str, doc: dict[str, Any]) -> None:
        super().__init__(error)
        self.model_id = _text(doc.get("model"))
        self.usage = _usage(doc.get("usage"))


def _text(value: Any) -> str | None:
    return value if isinstance(value, str) and value.strip() else None


def _tokens(value: Any) -> int | None:
    return value if type(value) is int and 0 <= value <= 2**63 - 1 else None


def _usage(value: Any) -> dict[str, int]:
    if not isinstance(value, dict):
        return {}
    details = value.get("prompt_tokens_details")
    cached = _tokens(details.get("cached_tokens")) if isinstance(details, dict) else None
    # DeepSeek historically reported cache hits only at the top level. Accept both shapes.
    if cached is None:
        cached = _tokens(value.get("prompt_cache_hit_tokens"))
    prompt = _tokens(value.get("prompt_tokens"))
    if prompt is None:
        hit = _tokens(value.get("prompt_cache_hit_tokens"))
        miss = _tokens(value.get("prompt_cache_miss_tokens"))
        if hit is not None and miss is not None:
            prompt = hit + miss
    if cached is not None and prompt is not None and cached > prompt:
        cached = None
    numbers = {
        # Match the existing accounting convention: input excludes separately counted cache hits.
        "input_tokens": prompt - (cached or 0) if prompt is not None else None,
        "cache_read_input_tokens": cached,
        "output_tokens": _tokens(value.get("completion_tokens")),
        "total_tokens": _tokens(value.get("total_tokens")),
    }
    return {key: count for key, count in numbers.items() if count is not None}


def parse_chat_completion(raw: str | bytes) -> ChatCompletion:
    """Extract text-only completion evidence from a provider reply or an audit row."""
    try:
        doc = json.loads(raw)
    except (ValueError, RecursionError):
        raise ValueError("chat_invalid_response") from None
    if not isinstance(doc, dict) or doc.get("error"):
        raise ValueError("chat_invalid_response")
    choices = doc.get("choices")
    if not isinstance(choices, list) or len(choices) != 1 or not isinstance(choices[0], dict):
        raise ValueError("chat_invalid_response")
    choice = choices[0]
    message = choice.get("message")
    reason = _text(choice.get("finish_reason"))
    if not isinstance(message, dict) or message.get("role", "assistant") != "assistant":
        raise ValueError("chat_invalid_response")
    if reason in ("tool_calls", "function_call") or message.get("tool_calls") or message.get("function_call"):
        raise _UnusableCompletion("chat_tool_reply", doc)
    if reason == "content_filter" or message.get("refusal"):
        raise _UnusableCompletion("chat_refusal", doc)
    if reason in ("length", "insufficient_system_resource", "aborted"):
        raise _UnusableCompletion("chat_truncated_reply", doc)
    content = _text(message.get("content"))
    if content is None:
        raise _UnusableCompletion("chat_empty_reply", doc)
    return ChatCompletion(
        _text(doc.get("id")), _text(doc.get("model")), _usage(doc.get("usage")), content, reason
    )


def _audit_raw(completion: ChatCompletion) -> str:
    """Keep the text and token evidence while dropping provider-defined metadata."""
    usage = completion.usage
    cached = usage.get("cache_read_input_tokens")
    counts: dict[str, Any] = {}
    if cached is not None:
        counts["prompt_tokens_details"] = {"cached_tokens": cached}
    if "input_tokens" in usage:
        counts["prompt_tokens"] = usage["input_tokens"] + (cached or 0)
    if "output_tokens" in usage:
        counts["completion_tokens"] = usage["output_tokens"]
    if "total_tokens" in usage:
        counts["total_tokens"] = usage["total_tokens"]
    return json.dumps(
        {
            "id": completion.completion_id,
            "model": completion.model_id,
            "choices": [
                {"message": {"content": completion.content}, "finish_reason": completion.finish_reason}
            ],
            "usage": counts,
        },
        separators=(",", ":"),
    )


class ChatDriver:
    name = "openai-compatible"

    def __init__(
        self,
        model: str,
        rules_text: str,
        *,
        base_url: str,
        api_key_env: str | None,
        timeout_s: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
        schema: dict | None = None,
    ) -> None:
        if not model.strip() or model != model.strip() or any(ord(c) < 32 for c in model):
            raise ValueError("Chat API model ID must be nonempty and contain no surrounding whitespace")
        if not math.isfinite(timeout_s) or timeout_s <= 0:
            raise ValueError("Chat API timeout must be finite and positive")
        self.url = validate_chat_base_url(base_url)
        validate_chat_api_key_env(api_key_env)
        if api_key_env is None and not _is_loopback(self.url.host):
            raise ValueError("A remote Chat API requires an explicit API key environment variable")
        if (
            api_key_env
            and api_key_env.upper() == "OPENAI_API_KEY"
            and (self.url.host != "api.openai.com" or self.url.port not in (None, 443))
        ):
            raise ValueError("OPENAI_API_KEY is reserved for https://api.openai.com")
        if (
            api_key_env
            and api_key_env.upper() == "DEEPSEEK_API_KEY"
            and (self.url.host != "api.deepseek.com" or self.url.port not in (None, 443))
        ):
            raise ValueError("DEEPSEEK_API_KEY is reserved for https://api.deepseek.com")
        self.model = model
        self.rules = rules_text
        if schema:
            # Some compatible endpoints do not support response_format. Supply the same contract in text.
            self.rules += "\nReturn just one object matching this JSON Schema. Omit unused action fields.\n"
            self.rules += json.dumps(schema, separators=(",", ":"))
        self.api_key_env = api_key_env
        self.timeout_s = timeout_s
        self.transport = transport

    async def _fetch(self, body: bytes, headers: dict[str, str]) -> bytes:
        async with (
            httpx.AsyncClient(
                transport=self.transport, timeout=self.timeout_s, trust_env=False, follow_redirects=False
            ) as client,
            client.stream("POST", self.url, content=body, headers=headers) as response,
        ):
            if not response.is_success:
                # The body or headers can contain echoed request data or credentials.
                raise _ChatTransportError(f"chat_transport_http_{response.status_code}")
            if response.headers.get("content-encoding", "identity").lower() != "identity":
                raise _ChatTransportError("chat_transport_encoded_response")
            data = bytearray()
            async for chunk in response.aiter_bytes():
                if len(data) + len(chunk) > _MAX_RESPONSE_BYTES:
                    raise _ChatTransportError("chat_transport_response_too_large")
                data.extend(chunk)
            return bytes(data)

    async def _request(self, body: bytes, headers: dict[str, str], request: DecisionRequest) -> bytes:
        return await asyncio.wait_for(self._fetch(body, headers), timeout=request.time_left(self.timeout_s))

    def _request_payload(self, content: str | list[dict[str, Any]]) -> dict[str, Any]:
        """The JSON body sent to the endpoint. Subclasses may add provider-specific parameters."""
        return {
            "model": self.model,
            "messages": [{"role": "system", "content": self.rules}, {"role": "user", "content": content}],
            "stream": False,
        }

    def decide(self, request: DecisionRequest) -> Decision:
        t0 = time.monotonic()
        prompt = user_prompt(request)

        def failed(error: str) -> Decision:
            return Decision(
                reply=None, error=error, cost_usd=None, latency_s=time.monotonic() - t0, prompt=prompt
            )

        if request.cancel():
            return failed("cancelled")
        headers = {
            "Content-Type": "application/json",
            "Accept": "application/json",
            "Accept-Encoding": "identity",
        }
        key = ""
        if self.api_key_env is not None:
            key = os.environ.get(self.api_key_env, "")
            if not key or any(not 33 <= ord(c) <= 126 for c in key):
                return failed("chat_transport_api_key_missing_or_invalid")
            headers["Authorization"] = f"Bearer {key}"

        content: str | list[dict[str, Any]] = prompt
        image_data = ""
        if request.screenshot is not None:
            try:
                with request.screenshot.open("rb") as image:
                    data = image.read(_MAX_IMAGE_BYTES + 1)
            except OSError:
                return failed("screenshot_unreadable")
            if len(data) > _MAX_IMAGE_BYTES:
                return failed("screenshot_too_large")
            if not data.startswith(_PNG_SIGNATURE):
                return failed("screenshot_not_png")
            image_data = base64.b64encode(data).decode("ascii")
            content = [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/png;base64,{image_data}"}},
            ]

        body = json.dumps(self._request_payload(content), separators=(",", ":")).encode("ascii")
        if len(body) > _MAX_REQUEST_BYTES:
            return failed("chat_transport_request_too_large")
        try:
            raw = asyncio.run(self._request(body, headers, request))
        except (TimeoutError, httpx.TimeoutException):
            return failed("driver_timeout")
        except _ChatTransportError as exc:
            return failed(str(exc))
        except (httpx.HTTPError, OSError, ValueError):
            return failed("chat_transport_request_failed")
        if request.cancel():
            return failed("cancelled")

        def scrub(value: str | None) -> str | None:
            if value is None:
                return None
            if image_data:
                value = value.replace(f"data:image/png;base64,{image_data}", "[image omitted]")
                value = value.replace(image_data, "[image omitted]")
            path = str(request.screenshot) if request.screenshot is not None else ""
            for private, replacement in ((path, "[image path omitted]"), (key, "[credential omitted]")):
                if private:
                    value = value.replace(json.dumps(private)[1:-1], replacement).replace(
                        private, replacement
                    )
            return value

        try:
            completion = parse_chat_completion(raw)
        except _UnusableCompletion as exc:
            decision = failed(str(exc))
            decision.usage = exc.usage
            decision.model_id = scrub(exc.model_id)
            return decision
        except ValueError as exc:
            return failed(str(exc))

        text = scrub(completion.content)
        assert text is not None
        try:
            reply = json.loads(text)
            canonical = json.dumps(reply)
            scrubbed = scrub(canonical)
            if scrubbed != canonical:
                # An echoed value can be escaped inside the model's JSON text.
                assert scrubbed is not None
                text = scrubbed
                reply = json.loads(text)
        except json.JSONDecodeError:
            reply = text  # Let the session's regular JSON repair path handle malformed output.
        except (ValueError, RecursionError):
            return failed("chat_invalid_reply")
        completion = ChatCompletion(
            scrub(completion.completion_id),
            scrub(completion.model_id),
            completion.usage,
            text,
            scrub(completion.finish_reason),
        )
        return Decision(
            # Leave the session exactly one decoding step for a top-level string.
            reply=text if isinstance(reply, str) else reply,
            raw=_audit_raw(completion),
            usage=completion.usage,
            model_id=completion.model_id,
            cost_usd=None,
            latency_s=time.monotonic() - t0,
            prompt=prompt,
        )
