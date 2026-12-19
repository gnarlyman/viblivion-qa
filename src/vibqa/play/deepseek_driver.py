"""DeepSeek Chat Completions driver for AI play.

DeepSeek exposes an OpenAI-compatible endpoint, so this reuses the validated chat transport. The
official endpoint and key are defaults only: another host needs its own explicit key setting so a
DeepSeek credential is never redirected by an endpoint override.
"""

from __future__ import annotations

import time
from typing import Any

import httpx

from vibqa.play.chat_driver import ChatDriver, validate_chat_base_url
from vibqa.play.drivers import Decision, DecisionRequest, user_prompt

DEEPSEEK_BASE_URL = "https://api.deepseek.com"
DEEPSEEK_API_KEY_ENV = "DEEPSEEK_API_KEY"
DEEPSEEK_MODELS = ("deepseek-flash", "deepseek-v4-pro")
DEEPSEEK_TEXT_ONLY_MODELS = frozenset({"deepseek-v4-pro"})


def deepseek_accepts_images(model: str) -> bool:
    """Known text-only DeepSeek models cannot receive screenshots."""
    return model not in DEEPSEEK_TEXT_ONLY_MODELS


def _is_official_endpoint(base_url: str) -> bool:
    try:
        url = validate_chat_base_url(base_url)
    except ValueError:
        return False
    return url.host == "api.deepseek.com" and url.port in (None, 443)


class DeepSeekDriver(ChatDriver):
    """One stateless decision through DeepSeek's Chat Completions API."""

    name = "deepseek"

    def __init__(
        self,
        model: str,
        rules_text: str,
        *,
        base_url: str | None = None,
        api_key_env: str | None = None,
        timeout_s: float = 120.0,
        transport: httpx.AsyncBaseTransport | None = None,
        schema: dict | None = None,
        effort: str | None = None,
    ) -> None:
        endpoint = base_url or DEEPSEEK_BASE_URL
        if not api_key_env and _is_official_endpoint(endpoint):
            api_key_env = DEEPSEEK_API_KEY_ENV
        super().__init__(
            model,
            rules_text,
            base_url=endpoint,
            api_key_env=api_key_env or None,
            timeout_s=timeout_s,
            transport=transport,
            schema=schema,
        )
        self.effort = effort.strip() if isinstance(effort, str) and effort.strip() else None

    def decide(self, request: DecisionRequest) -> Decision:
        if request.screenshot is not None and not deepseek_accepts_images(self.model):
            t0 = time.monotonic()
            return Decision(
                reply=None,
                error="screenshot_not_supported",
                cost_usd=None,
                latency_s=time.monotonic() - t0,
                prompt=user_prompt(request),
            )
        return super().decide(request)

    def _request_payload(self, content: str | list[dict[str, Any]]) -> dict[str, Any]:
        payload = super()._request_payload(content)
        if self.effort:
            # DeepSeek uses the OpenAI-compatible top-level reasoning effort and maps unsupported
            # aliases such as minimal, medium and xhigh itself.
            payload["reasoning_effort"] = self.effort
        return payload
