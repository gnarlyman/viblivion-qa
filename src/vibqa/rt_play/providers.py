"""Unified Multi-Provider Decision (System-1) & Planner (System-2) Layer for `rt_play`.

Supports BOTH zero-marginal-cost Subscription CLI Harnesses and cheap Decision / Chat / Local APIs:
  1. Subscription Harnesses ($0 API spend, uses installed signed-in CLIs):
     - `agy-cli` (Antigravity CLI: Gemini Helium/Hydrogen/Neon/Carbon + 3P Claude)
     - `codex-cli` (OpenAI Codex CLI: gpt-6.3-astra / gpt-6.2-sol / gpt-6.1-terra)
     - `claude-cli` (Claude Code CLI: claude-haiku-5-5 fast decision tier + Sonnet/Opus)
  2. Native Zero-Output-Token Decision Model APIs:
     - `gemini-decision` (`gemini-decision-2` via Google Gemini Decisions API `v1beta`)
     - `jev-api` (`jev-latest` via TypeSafe AI `/v1` or OpenRouter `typesafe/jev-latest`)
     - `openai-decision` (`gpt-6-luna` via OpenAI `POST /v1/decisions`)
  3. Chat / Messages APIs & Free Local Self-Hosted Endpoints:
     - `anthropic-api` (Claude Haiku/Sonnet with ephemeral prompt caching)
     - `gemini-api` (Gemini Flash-Lite / Flash / Pro `generateContent`)
     - `deepseek` (`deepseek-flash` non-thinking + `deepseek-v4-pro`)
     - `openrouter` (`openrouter.ai/api/v1/chat/completions`)
     - `openai-compatible` (Custom / Local Ollama, vLLM, LM Studio)
  4. Zero-Token Deterministic QA Soak Bot:
     - `heuristic-soak` (`curiosity-v1` — 0 tokens, $0, ideal for 12-instance overnight crash soaks)
"""

from __future__ import annotations

import base64
import json
import os
import pathlib
import shutil
import subprocess
import tempfile
import threading
import time
from collections.abc import Sequence
from dataclasses import dataclass, field
from typing import Any

import httpx

from vibqa.config import AppConfig
from vibqa.play.drivers import find_claude_exe
from vibqa.play.session import sessions_root
from vibqa.rt_play import ledger
from vibqa.rt_play.intents import IntentCandidate
from vibqa.web import play_keys

CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
BELOW_NORMAL_PRIORITY = 0x00004000 if os.name == "nt" else 0


@dataclass(frozen=True, slots=True)
class ProviderSpec:
    id: str
    label: str
    category: str  # "subscription" | "decision_api" | "chat_api" | "builtin"
    roles: tuple[str, ...]  # ("decision", "planner")
    api_key_env: str | None
    default_decision_model: str
    default_planner_model: str
    suggested_models: tuple[str, ...]
    supports_vision: bool = True
    default_base_url: str = ""
    description: str = ""


PROVIDER_SPECS: tuple[ProviderSpec, ...] = (
    ProviderSpec(
        id="heuristic-soak",
        label="Built-in QA Curiosity Bot ($0 · 0 tokens)",
        category="builtin",
        roles=("decision",),
        api_key_env=None,
        default_decision_model="curiosity-v1",
        default_planner_model="",
        suggested_models=("curiosity-v1",),
        supports_vision=False,
        description="Deterministic 60 Hz exploration & combat stress bot for zero-token 12-game crash soaks.",
    ),
    ProviderSpec(
        id="agy-cli",
        label="Antigravity CLI (Subscription)",
        category="subscription",
        roles=("decision", "planner"),
        api_key_env=None,
        default_decision_model="Gemini Helium (Low)",
        default_planner_model="Gemini Neon (High)",
        suggested_models=(
            "Gemini Helium (Low)",
            "Gemini Helium (Medium)",
            "Gemini Hydrogen (Low)",
            "Gemini Neon (High)",
            "Gemini Carbon (High)",
            "Claude Sonnet 5.5 (Medium)",
        ),
        supports_vision=True,
        description="Uses your installed & signed-in agy CLI subscription quota (structured choice adapter).",
    ),
    ProviderSpec(
        id="codex-cli",
        label="Codex CLI (Subscription)",
        category="subscription",
        roles=("decision", "planner"),
        api_key_env=None,
        default_decision_model="gpt-6.2-sol",
        default_planner_model="gpt-6.3-astra",
        suggested_models=("gpt-6.3-astra", "gpt-6.2-sol", "gpt-6.1-terra"),
        supports_vision=True,
        description="Uses your installed & signed-in OpenAI codex CLI subscription.",
    ),
    ProviderSpec(
        id="claude-cli",
        label="Claude Code CLI (Subscription)",
        category="subscription",
        roles=("decision", "planner"),
        api_key_env=None,
        default_decision_model="claude-haiku-5-5",
        default_planner_model="claude-sonnet-5-6",
        suggested_models=("claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"),
        supports_vision=True,
        description=(
            "Uses your signed-in claude CLI subscription (Haiku serves as Claude's fast decision tier)."
        ),
    ),
    ProviderSpec(
        id="gemini-decision",
        label="Google Gemini Decision 2 (Decisions API)",
        category="decision_api",
        roles=("decision",),
        api_key_env="GEMINI_API_KEY",
        default_decision_model="gemini-decision-2",
        default_planner_model="",
        suggested_models=("gemini-decision-2",),
        supports_vision=True,
        default_base_url="https://generativelanguage.googleapis.com/v1beta",
        description=(
            "Prefill-only multimodal Decision Model ($0.10/1M in, $0 out, ~140 ms + live visual QA probes)."
        ),
    ),
    ProviderSpec(
        id="jev-api",
        label="TypeSafe Jev (System-One Decision API)",
        category="decision_api",
        roles=("decision",),
        api_key_env="TYPESAFE_API_KEY",
        default_decision_model="jev-latest",
        default_planner_model="",
        suggested_models=("jev-latest", "jev-1.16", "typesafe/jev-latest"),
        supports_vision=False,
        default_base_url="https://api.typesafe.ai/v1",
        description="TypeSafe AI Jev System-One decision model (~$0.042/1M in, $0 out).",
    ),
    ProviderSpec(
        id="openai-decision",
        label="OpenAI Decisions API (gpt-6-luna)",
        category="decision_api",
        roles=("decision",),
        api_key_env="OPENAI_API_KEY",
        default_decision_model="gpt-6-luna",
        default_planner_model="",
        suggested_models=("gpt-6-luna",),
        supports_vision=True,
        default_base_url="https://api.openai.com/v1",
        description="OpenAI /v1/decisions endpoint ($0.10/1M in, $0.01/1M cached, $0 out).",
    ),
    ProviderSpec(
        id="gemini-api",
        label="Google Gemini API (Flash / Pro)",
        category="chat_api",
        roles=("decision", "planner"),
        api_key_env="GEMINI_API_KEY",
        default_decision_model="gemini-3.5-flash-lite",
        default_planner_model="gemini-pro-latest",
        suggested_models=("gemini-3.5-flash-lite", "gemini-3.8-flash", "gemini-pro-latest"),
        supports_vision=True,
        default_base_url="https://generativelanguage.googleapis.com/v1beta",
        description="Standard Gemini generateContent API using GEMINI_API_KEY.",
    ),
    ProviderSpec(
        id="anthropic-api",
        label="Anthropic Messages API (Haiku / Sonnet)",
        category="chat_api",
        roles=("decision", "planner"),
        api_key_env="ANTHROPIC_API_KEY",
        default_decision_model="claude-haiku-5-5",
        default_planner_model="claude-sonnet-5-6",
        suggested_models=("claude-haiku-5-5", "claude-sonnet-5-6", "claude-opus-5-6"),
        supports_vision=True,
        default_base_url="https://api.anthropic.com/v1",
        description="Anthropic API with ephemeral prompt caching for low-cost Claude Haiku decisions.",
    ),
    ProviderSpec(
        id="deepseek",
        label="DeepSeek API",
        category="chat_api",
        roles=("decision", "planner"),
        api_key_env="DEEPSEEK_API_KEY",
        default_decision_model="deepseek-flash",
        default_planner_model="deepseek-v4-pro",
        suggested_models=("deepseek-flash", "deepseek-v4-pro"),
        supports_vision=True,
        default_base_url="https://api.deepseek.com/v1",
        description=(
            "DeepSeek API (deepseek-flash non-thinking for fast vision decisions, "
            "deepseek-v4-pro for planning)."
        ),
    ),
    ProviderSpec(
        id="openrouter",
        label="OpenRouter Gateway (Jev / Multi-Model)",
        category="chat_api",
        roles=("decision", "planner"),
        api_key_env="OPENROUTER_API_KEY",
        default_decision_model="typesafe/jev-latest",
        default_planner_model="anthropic/claude-sonnet-4.5",
        suggested_models=(
            "typesafe/jev-latest",
            "google/gemini-2.5-flash-lite",
            "anthropic/claude-haiku-4.5",
        ),
        supports_vision=True,
        default_base_url="https://openrouter.ai/api/v1",
        description="OpenRouter gateway supporting typesafe/jev-latest and 200+ hosted models.",
    ),
    ProviderSpec(
        id="openai-compatible",
        label="Local / Custom OpenAI-Compatible (Ollama / vLLM)",
        category="chat_api",
        roles=("decision", "planner"),
        api_key_env="VIBQA_CUSTOM_API_KEY",
        default_decision_model="local-model",
        default_planner_model="local-model",
        suggested_models=("local-model",),
        supports_vision=True,
        default_base_url="http://127.0.0.1:11434/v1",
        description="Free local Ollama / vLLM / LM Studio endpoint or custom OpenAI-compatible URL.",
    ),
)

PROVIDERS_BY_ID: dict[str, ProviderSpec] = {p.id: p for p in PROVIDER_SPECS}
TOKEN_VAULT_ENVS: tuple[tuple[str, str, str], ...] = (
    ("GEMINI_API_KEY", "Google Gemini API Key", "Used by Gemini Decision 2 and Gemini Flash/Pro API"),
    ("TYPESAFE_API_KEY", "TypeSafe AI (Jev) API Key", "Used by Jev System-One Decision API"),
    ("OPENAI_API_KEY", "OpenAI Platform API Key", "Used by OpenAI Decisions API (gpt-6-luna)"),
    ("ANTHROPIC_API_KEY", "Anthropic API Key", "Used by Claude Haiku / Sonnet Messages API"),
    ("DEEPSEEK_API_KEY", "DeepSeek API Key", "Used by DeepSeek Flash & V4 Pro"),
    ("OPENROUTER_API_KEY", "OpenRouter API Key", "Used by OpenRouter (including typesafe/jev-latest)"),
    (
        "VIBQA_CUSTOM_API_KEY",
        "Custom OpenAI-Compatible Key",
        "Optional bearer token for custom remote gateways",
    ),
)


def resolve_agy_exe() -> pathlib.Path | None:
    local_app = os.environ.get("LOCALAPPDATA", "")
    cands = [
        shutil.which("agy.exe"),
        shutil.which("agy"),
        os.path.join(local_app, "agy", "bin", "agy.exe") if local_app else "",
        str(pathlib.Path.home() / "AppData" / "Local" / "agy" / "bin" / "agy.exe"),
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return pathlib.Path(c)
    return None


def resolve_codex_exe() -> pathlib.Path | None:
    local_app = os.environ.get("LOCALAPPDATA", "")
    cands = [
        shutil.which("codex.exe"),
        shutil.which("codex.cmd"),
        shutil.which("codex"),
        os.path.join(local_app, "Programs", "OpenAI", "Codex", "bin", "codex.exe") if local_app else "",
        str(
            pathlib.Path.home() / "AppData" / "Local" / "Programs" / "OpenAI" / "Codex" / "bin" / "codex.exe"
        ),
    ]
    for c in cands:
        if c and os.path.isfile(c):
            return pathlib.Path(c)
    return None


def resolve_api_key(cfg: AppConfig, env_name: str | None) -> str:
    if not env_name:
        return ""
    stored = play_keys.load_key(cfg, env_name)
    if stored:
        return stored
    return os.environ.get(env_name, "").strip()


def custom_settings_path(cfg: AppConfig) -> pathlib.Path:
    return cfg.artifacts_root / "secrets" / "rt_provider_urls.json"


def load_custom_urls(cfg: AppConfig) -> dict[str, str]:
    p = custom_settings_path(cfg)
    if not p.is_file():
        return {}
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
        return {str(k): str(v) for k, v in doc.items() if isinstance(k, str) and isinstance(v, str)}
    except (OSError, ValueError):
        return {}


def save_custom_urls(cfg: AppConfig, updates: dict[str, str]) -> dict[str, str]:
    cur = load_custom_urls(cfg)
    for k, v in updates.items():
        v_clean = v.strip()
        if v_clean:
            cur[k] = v_clean
        else:
            cur.pop(k, None)
    p = custom_settings_path(cfg)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(cur, indent=2), encoding="utf-8")
    tmp.replace(p)
    return cur


def provider_readiness(cfg: AppConfig, provider_id: str) -> dict[str, Any]:
    spec = PROVIDERS_BY_ID.get(provider_id)
    if spec is None:
        return {"ready": False, "reason": f"Unknown provider {provider_id!r}"}
    if provider_id == "heuristic-soak":
        return {"ready": True, "source": "builtin", "reason": ""}
    if provider_id == "agy-cli":
        exe = resolve_agy_exe()
        return {
            "ready": exe is not None,
            "source": "subscription_cli",
            "exe": str(exe) if exe else None,
            "reason": "" if exe else "Antigravity `agy` CLI not found on PATH.",
        }
    if provider_id == "codex-cli":
        exe = resolve_codex_exe()
        return {
            "ready": exe is not None,
            "source": "subscription_cli",
            "exe": str(exe) if exe else None,
            "reason": "" if exe else "OpenAI `codex` CLI not found on PATH.",
        }
    if provider_id == "claude-cli":
        exe = find_claude_exe()
        return {
            "ready": exe is not None,
            "source": "subscription_cli",
            "exe": str(exe) if exe else None,
            "reason": "" if exe else "Claude Code `claude` CLI not found on PATH.",
        }
    if provider_id == "openai-compatible":
        urls = load_custom_urls(cfg)
        url = urls.get("openai-compatible") or cfg.play.driver_base_url or spec.default_base_url
        is_local = any(h in url for h in ("127.0.0.1", "localhost", "[::1]"))
        has_key = bool(resolve_api_key(cfg, spec.api_key_env))
        ok = bool(url) and (is_local or has_key)
        return {
            "ready": ok,
            "source": "local_http" if is_local else "api_key",
            "base_url": url,
            "reason": "" if ok else f"Configure {spec.api_key_env} or a loopback base URL in Settings.",
        }
    if provider_id == "jev-api":
        has_ts = bool(resolve_api_key(cfg, "TYPESAFE_API_KEY"))
        has_or = bool(resolve_api_key(cfg, "OPENROUTER_API_KEY"))
        ok = has_ts or has_or
        return {
            "ready": ok,
            "source": "api_key",
            "reason": "" if ok else "Set TYPESAFE_API_KEY (or OPENROUTER_API_KEY) in Settings.",
        }
    key = resolve_api_key(cfg, spec.api_key_env)
    return {
        "ready": bool(key),
        "source": "api_key",
        "api_key_env": spec.api_key_env,
        "reason": "" if key else f"Missing {spec.api_key_env} — configure it on the Settings page.",
    }


@dataclass(slots=True)
class DecisionResult:
    chosen_id: str
    why: str
    probabilities: dict[str, float] = field(default_factory=dict)
    visual_qa: dict[str, float] = field(default_factory=dict)
    need_planner: bool = False
    usage: dict[str, int] = field(default_factory=dict)
    cost_usd: float | None = None
    latency_s: float = 0.0
    provider: str = ""
    model: str = ""
    error: str | None = None


@dataclass(slots=True)
class PlanResult:
    payload: dict[str, Any]
    usage: dict[str, int] = field(default_factory=dict)
    latency_s: float = 0.0
    provider: str = ""
    model: str = ""
    error: str | None = None


def _extract_json_obj(raw: str) -> dict[str, Any]:
    text = raw.strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    s, e = text.find("{"), text.rfind("}")
    if s >= 0 and e > s:
        doc = json.loads(text[s : e + 1])
        if isinstance(doc, dict):
            return doc
    doc = json.loads(text)
    if not isinstance(doc, dict):
        raise ValueError("Expected JSON object")
    return doc


def _build_choice_state_text(
    goal_text: str,
    state_summary: dict[str, Any],
    candidates: list[IntentCandidate],
    blackboard_hints: dict[str, Any],
) -> str:
    opts = [{"id": c.intent_id, "prior": c.prior_score, "do": c.summary} for c in candidates]
    parts = [
        f"QA Mission / Goal: {goal_text}",
        f"Blackboard Errand: {blackboard_hints.get('errand') or 'Explore, survive, test doors/menus/NPCs'}",
        "Live State: " + json.dumps(state_summary, separators=(",", ":")),
        "Legal Intents: " + json.dumps(opts, separators=(",", ":")),
    ]
    return "\n".join(parts)


def ordered_frames(frames: Sequence[bytes], latest: bytes | None = None) -> tuple[bytes, ...]:
    """Earlier attempts first. The legacy single-image argument is the current view."""
    images = tuple(frames) + ((latest,) if latest else ())
    if any(not isinstance(image, bytes) or not image for image in images):
        raise ValueError("Expected nonempty encoded frames")
    return images


def _mime(image: bytes) -> str:
    if image.startswith(b"RIFF") and image[8:12] == b"WEBP":
        return "image/webp"
    if image.startswith(b"\x89PNG"):
        return "image/png"
    return "image/jpeg"


def image_blocks(kind: str, frames: Sequence[bytes]) -> list[dict[str, Any]]:
    blocks = []
    for frame in frames:
        data = base64.b64encode(frame).decode("ascii")
        mime = _mime(frame)
        if kind == "gemini-decision":
            block = {"type": "image", "mime_type": mime, "data": data}
        elif kind == "openai-decision":
            block = {"type": "input_image", "image_url": f"data:{mime};base64,{data}"}
        elif kind == "gemini-api":
            block = {"inline_data": {"mime_type": mime, "data": data}}
        elif kind == "claude":
            block = {"type": "image", "source": {"type": "base64", "media_type": mime, "data": data}}
        elif kind == "acp":
            block = {"type": "image", "mimeType": mime, "data": data}
        elif kind == "chat":
            block = {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{data}"}}
        else:
            raise ValueError("Unknown image format")
        blocks.append(block)
    return blocks


def _agy_vision(exe: pathlib.Path, model: str, prompt: str, frames: Sequence[bytes]):
    """Use native ACP image blocks. Print mode has no image attachment flag."""
    with (
        tempfile.TemporaryDirectory(prefix="vibqa_rt_agy_") as td,
        subprocess.Popen(
            [str(exe), "acp"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            encoding="utf-8",
            cwd=td,
            creationflags=CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY,
        ) as proc,
    ):
        timeout = threading.Timer(45, proc.kill)
        timeout.start()
        chunks = []

        def rpc(key, method, **params):
            proc.stdin.write(json.dumps(dict(jsonrpc="2.0", method=method, id=key, params=params)) + "\n")
            proc.stdin.flush()
            for line in proc.stdout:
                event = json.loads(line)
                if "method" in event and "id" in event:
                    raise RuntimeError("Unexpected client request during visual diagnosis")
                if event.get("id") == key:
                    if "error" in event:
                        raise RuntimeError(f"ACP {method} failed")
                    return event["result"]
                if event.get("method") == "session/update" and key == 4:
                    update = event["params"]["update"]
                    if update["sessionUpdate"] == "agent_message_chunk":
                        chunks.append(update["content"].get("text", ""))
            raise RuntimeError("Antigravity ended before its reply")

        try:
            hello = rpc(1, "initialize", protocolVersion=1, clientCapabilities={})
            caps = hello.get("agentCapabilities", {}).get("promptCapabilities", {})
            session = rpc(2, "session/new", cwd=td, mcpServers=[])
            sid = session["sessionId"]
            if model:
                options = (session.get("models") or {}).get("availableModels", [])
                slug = next((m["modelId"] for m in options if m.get("name") == model), model)
                rpc(3, "session/set_model", sessionId=sid, modelId=slug)
            content = [{"type": "text", "text": prompt}]
            if caps.get("image"):
                content.extend(image_blocks("acp", frames))
            else:
                content.append({"type": "text", "text": "No images available. Use only the text evidence."})
            result = rpc(4, "session/prompt", sessionId=sid, prompt=content)
            if result.get("stopReason") != "end_turn":
                raise RuntimeError("Incomplete Antigravity reply")
            usage = result.get("usage") or {}
            if not caps.get("image"):
                usage["text_only"] = 1
            return "".join(chunks), usage
        finally:
            timeout.cancel()
            proc.stdin.close()
            try:
                proc.wait(timeout=2)
            except subprocess.TimeoutExpired:
                proc.kill()


class ProviderExecutor:
    """Executes System-1 Decision and System-2 Planner calls across HTTP/2 pools and CLI workers."""

    def __init__(self, cfg: AppConfig, *, timeout_s: float = 18.0) -> None:
        self.cfg = cfg
        self._http = httpx.Client(http2=False, timeout=timeout_s, trust_env=False, follow_redirects=False)

    def close(self) -> None:
        self._http.close()

    def decide(
        self,
        *,
        provider: str,
        model: str,
        goal_text: str,
        state_summary: dict[str, Any],
        candidates: list[IntentCandidate],
        blackboard_hints: dict[str, Any],
        jpeg_frame: bytes | None = None,
        frames: Sequence[bytes] = (),
        effort: str = "low",
        session: str | None = None,
    ) -> DecisionResult:
        t0 = time.monotonic()
        if not candidates:
            return DecisionResult(chosen_id="", why="no_candidates", error="empty_candidates")

        valid_ids = {c.intent_id for c in candidates}
        top_prior = candidates[0]

        if provider == "heuristic-soak":
            return DecisionResult(
                chosen_id=top_prior.intent_id,
                why=f"[curiosity] {top_prior.summary}",
                probabilities={c.intent_id: c.prior_score for c in candidates[:5]},
                latency_s=time.monotonic() - t0,
                provider=provider,
                model=model or "curiosity-v1",
                cost_usd=0.0,
            )

        state_text = _build_choice_state_text(goal_text, state_summary, candidates, blackboard_hints)
        try:
            frames = ordered_frames(frames, jpeg_frame)
            if provider == "gemini-decision":
                res = self._call_gemini_decision(model, state_text, candidates, frames)
            elif provider == "openai-decision":
                res = self._call_openai_decision(model, state_text, candidates, frames)
            elif provider == "jev-api":
                res = self._call_jev_decision(model, state_text, candidates)
            elif provider in ("agy-cli", "codex-cli", "claude-cli"):
                res = self._call_cli_structured_decision(
                    provider, model, state_text, candidates, frames, effort=effort
                )
            elif provider == "gemini-api":
                res = self._call_gemini_generate_decision(model, state_text, candidates, frames)
            elif provider == "anthropic-api":
                res = self._call_anthropic_decision(model, state_text, candidates, frames)
            else:
                res = self._call_openai_compat_decision(provider, model, state_text, candidates, frames)
        except Exception as exc:
            return DecisionResult(
                chosen_id=top_prior.intent_id,
                why=f"[fallback:{type(exc).__name__}] {top_prior.summary}",
                probabilities={top_prior.intent_id: 1.0},
                latency_s=time.monotonic() - t0,
                provider=provider,
                model=model,
                error=str(exc)[:200],
            )

        res.latency_s = time.monotonic() - t0
        res.provider = provider
        res.model = model
        ledger.note(
            sessions_root(self.cfg) / ledger.NAME,
            provider=provider,
            model=model,
            session=session,
            about=ledger.SOAK if session else ledger.TEST,
            tokens=res.usage.get("input_tokens", 0),
            usd=res.cost_usd,
            latency_s=res.latency_s,
            moves=len(candidates),
        )
        if res.chosen_id not in valid_ids:
            res.chosen_id = top_prior.intent_id
        return res

    def plan(
        self,
        *,
        provider: str,
        model: str,
        goal_text: str,
        state_summary: dict[str, Any],
        current_errand: str,
        frames: Sequence[bytes] = (),
        effort: str = "medium",
    ) -> PlanResult:
        t0 = time.monotonic()
        prompt = (
            "You are the asynchronous System-2 Strategic QA Planner for Oblivion64. "
            "Given the mission, recent HUD/dialogue/quest clues, and nearby world state, "
            "return ONE compact JSON "
            'object with keys: {"errand": "<=40 words next multi-step objective", '
            '"target_names": ["optional NPC/door/place names"], '
            '"target_refs": ["optional 0x... refs"], '
            '"preferred_topics": ["optional dialogue topic labels"]}.\n'
            f"Goal: {goal_text}\nCurrent errand: {current_errand}\n"
            f"State: {json.dumps(state_summary, separators=(',', ':'))}"
        )
        try:
            raw_text, usage = self._generate_json_text(provider, model, prompt, effort=effort, frames=frames)
            doc = _extract_json_obj(raw_text)
            return PlanResult(
                payload=doc,
                usage=usage,
                latency_s=time.monotonic() - t0,
                provider=provider,
                model=model,
            )
        except Exception as exc:
            return PlanResult(
                payload={},
                latency_s=time.monotonic() - t0,
                provider=provider,
                model=model,
                error=str(exc)[:200],
            )

    # ---- Native Decision Model APIs ----

    def _call_gemini_decision(
        self,
        model: str,
        state_text: str,
        candidates: list[IntentCandidate],
        frames: Sequence[bytes],
    ) -> DecisionResult:
        key = resolve_api_key(self.cfg, "GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Missing GEMINI_API_KEY")
        if len(candidates) < 2:  # a choice question needs 2 to 255 options, and there is nothing to choose
            only = candidates[0]
            return DecisionResult(
                chosen_id=only.intent_id,
                why=f"[only option] {only.summary}",
                probabilities={only.intent_id: 1.0},
                usage={"input_tokens": 0, "output_tokens": 0},
                cost_usd=0.0,
            )
        criteria = {c.intent_id: c.summary[:160] for c in candidates}
        questions: dict[str, Any] = {
            "chosen_intent": {
                "type": "choice",
                "instructions": "Select the highest-value immediate gameplay or QA exploration intent.",
                "criteria": criteria,
            },
            "need_planner": {
                "type": "noul",
                "instructions": (
                    "Does a new quest clue, dialogue riddle, or stall require deep strategic planning?"
                ),
            },
        }
        blocks: list[dict[str, Any]] = [{"type": "text", "text": state_text}]
        if frames:
            blocks.extend(image_blocks("gemini-decision", frames))
            questions["qa_missing_asset"] = {
                "type": "noul",
                "instructions": (
                    "Is a bright magenta missing texture or giant yellow '!' missing-mesh diamond visible?"
                ),
            }
            questions["qa_render_corruption"] = {
                "type": "noul",
                "instructions": (
                    "Is the 3D scene severely corrupted (exploded vertices, "
                    "solid black/white viewport with HUD visible)?"
                ),
            }
            questions["qa_ui_corruption"] = {
                "type": "noul",
                "instructions": "Are UI text glyphs garbled/unreadable or menu tiles visibly broken?",
            }

        # https://aistudio.google.com/docs/decisions. Never answer with another model here: the session
        # records this one as the author of every decision.
        resp = self._http.post(
            "https://generativelanguage.googleapis.com/v1beta/decisions",
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={"model": model, "input": blocks, "questions": questions},
        )
        resp.raise_for_status()
        return self._parse_decisions_api_payload(resp.json(), candidates)

    def _call_openai_decision(
        self,
        model: str,
        state_text: str,
        candidates: list[IntentCandidate],
        frames: Sequence[bytes],
    ) -> DecisionResult:
        key = resolve_api_key(self.cfg, "OPENAI_API_KEY")
        if not key:
            raise RuntimeError("Missing OPENAI_API_KEY")
        content: list[dict[str, Any]] = [{"type": "input_text", "text": state_text}]
        content.extend(image_blocks("openai-decision", frames))
        questions: dict[str, Any] = {
            "chosen_intent": {
                "type": "choice",
                "instructions": "Select the best immediate gameplay or QA exploration intent.",
                "criteria": {c.intent_id: c.summary[:160] for c in candidates},
            },
            "need_planner": {
                "type": "noul",
                "instructions": "Does the agent need multi-step quest planning?",
            },
        }
        if frames:
            questions["qa_missing_asset"] = {
                "type": "noul",
                "instructions": "Is a missing purple texture or yellow '!' missing-mesh marker visible?",
            }
            questions["qa_render_corruption"] = {
                "type": "noul",
                "instructions": "Is there severe 3D rendering corruption in the viewport?",
            }
        resp = self._http.post(
            "https://api.openai.com/v1/decisions",
            headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
            json={"model": model, "input": content, "questions": questions},
        )
        resp.raise_for_status()
        return self._parse_decisions_api_payload(resp.json(), candidates)

    def _call_jev_decision(
        self,
        model: str,
        state_text: str,
        candidates: list[IntentCandidate],
    ) -> DecisionResult:
        ts_key = resolve_api_key(self.cfg, "TYPESAFE_API_KEY")
        if ts_key:
            urls = load_custom_urls(self.cfg)
            base = (urls.get("jev-api") or "https://api.typesafe.ai/v1").rstrip("/")
            key = ts_key
            use_model = model or "jev-latest"
        else:
            key = resolve_api_key(self.cfg, "OPENROUTER_API_KEY")
            if not key:
                raise RuntimeError("Missing TYPESAFE_API_KEY and OPENROUTER_API_KEY")
            base = "https://openrouter.ai/api/v1"
            use_model = model if "/" in model else "typesafe/jev-latest"
        return self._call_chat_structured_choice(
            url=f"{base}/chat/completions",
            api_key=key,
            model=use_model,
            state_text=state_text,
            candidates=candidates,
            frames=(),
        )

    def _parse_decisions_api_payload(
        self,
        doc: dict[str, Any],
        candidates: list[IntentCandidate],
    ) -> DecisionResult:
        answers = doc.get("answers") or doc.get("results") or {}
        ch_block = answers.get("chosen_intent") or {}
        probs: dict[str, float] = {}
        if isinstance(ch_block.get("probabilities"), dict):
            probs = {str(k): float(v) for k, v in ch_block["probabilities"].items()}
        elif isinstance(ch_block.get("choice"), dict):
            c_inner = ch_block["choice"]
            if isinstance(c_inner.get("probabilities"), dict):
                probs = {str(k): float(v) for k, v in c_inner["probabilities"].items()}
            elif isinstance(c_inner.get("value"), str):
                probs = {c_inner["value"]: float(c_inner.get("confidence") or 1.0)}
        chosen = str(
            ch_block.get("answer")
            or (ch_block.get("choice") if isinstance(ch_block.get("choice"), str) else "")
            or ""
        )
        # Bayesian log-fusion with local prior utility
        best_id = chosen or candidates[0].intent_id
        if probs:
            import math

            best_score = -1e9
            for c in candidates:
                p_m = max(1e-4, float(probs.get(c.intent_id, 1e-4)))
                fused = math.log(p_m) + 0.35 * c.prior_score
                if fused > best_score:
                    best_score = fused
                    best_id = c.intent_id

        def _noul_p(key: str) -> float:
            b = answers.get(key)
            if isinstance(b, (int, float)):
                return float(b)
            if isinstance(b, dict):
                for f in ("noul", "probability", "yes", "score", "confidence"):
                    if isinstance(b.get(f), (int, float)):
                        return float(b[f])
            return 0.0

        vqa = {
            k: round(_noul_p(k), 4)
            for k in ("qa_missing_asset", "qa_render_corruption", "qa_ui_corruption")
            if k in answers
        }
        usage_raw = doc.get("usage") or doc.get("usageMetadata") or {}
        in_tok = int(usage_raw.get("total_input_tokens") or usage_raw.get("input_tokens") or 0)
        matched = next((c for c in candidates if c.intent_id == best_id), candidates[0])
        return DecisionResult(
            chosen_id=best_id,
            why=f"[decision p={probs.get(best_id, 1.0):.2f}] {matched.summary}",
            probabilities=probs,
            visual_qa=vqa,
            need_planner=_noul_p("need_planner") >= 0.65,
            usage={"input_tokens": in_tok, "output_tokens": 0},
            cost_usd=round(in_tok * 0.10 / 1_000_000.0, 7),
        )

    # ---- Structured Choice Adapter for CLI Subscriptions & Chat APIs ----

    def _choice_prompt(self, state_text: str, candidates: list[IntentCandidate], with_vision: bool) -> str:
        ids = [c.intent_id for c in candidates]
        vqa_hint = (
            ', "qa_missing_asset": 0.0, "qa_render_corruption": 0.0, "qa_ui_corruption": 0.0'
            if with_vision
            else ""
        )
        return (
            "Pick ONE intent_id from the Legal Intents list. "
            "Reply with ONLY one compact JSON object, no prose:\n"
            f'{{"intent_id": "<one of {ids[:12]}...>", '
            f'"confidence": 0.0..1.0, "need_planner": false{vqa_hint}}}\n\n' + state_text
        )

    def _parse_adapter_json(
        self,
        raw_text: str,
        candidates: list[IntentCandidate],
        usage: dict[str, int],
        cost_usd: float | None = None,
    ) -> DecisionResult:
        doc = _extract_json_obj(raw_text)
        cid = str(doc.get("intent_id") or doc.get("choice") or candidates[0].intent_id)
        conf = float(doc.get("confidence") or 0.8)
        matched = next((c for c in candidates if c.intent_id == cid), candidates[0])
        vqa = {
            k: float(doc[k])
            for k in ("qa_missing_asset", "qa_render_corruption", "qa_ui_corruption")
            if isinstance(doc.get(k), (int, float))
        }
        return DecisionResult(
            chosen_id=matched.intent_id,
            why=f"[conf={conf:.2f}] {matched.summary}",
            probabilities={matched.intent_id: conf},
            visual_qa=vqa,
            need_planner=bool(doc.get("need_planner")),
            usage=usage,
            cost_usd=cost_usd,
        )

    def _call_cli_structured_decision(
        self,
        provider: str,
        model: str,
        state_text: str,
        candidates: list[IntentCandidate],
        frames: Sequence[bytes],
        *,
        effort: str = "low",
    ) -> DecisionResult:
        prompt = self._choice_prompt(state_text, candidates, with_vision=bool(frames))
        raw, usage = self._generate_json_text(provider, model, prompt, effort=effort, frames=frames)
        return self._parse_adapter_json(raw, candidates, usage, cost_usd=0.0)

    def _call_gemini_generate_decision(
        self,
        model: str,
        state_text: str,
        candidates: list[IntentCandidate],
        frames: Sequence[bytes],
    ) -> DecisionResult:
        key = resolve_api_key(self.cfg, "GEMINI_API_KEY")
        if not key:
            raise RuntimeError("Missing GEMINI_API_KEY")
        prompt = self._choice_prompt(state_text, candidates, with_vision=bool(frames))
        parts: list[dict[str, Any]] = [{"text": prompt}]
        parts.extend(image_blocks("gemini-api", frames))
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
        resp = self._http.post(
            url,
            headers={"x-goog-api-key": key, "Content-Type": "application/json"},
            json={
                "contents": [{"parts": parts}],
                "generationConfig": {"responseMimeType": "application/json", "temperature": 0.1},
            },
        )
        resp.raise_for_status()
        doc = resp.json()
        txt = doc["candidates"][0]["content"]["parts"][0]["text"]
        um = doc.get("usageMetadata") or {}
        usage = {
            "input_tokens": int(um.get("promptTokenCount") or 0),
            "output_tokens": int(um.get("candidatesTokenCount") or 0),
        }
        return self._parse_adapter_json(txt, candidates, usage)

    def _call_anthropic_decision(
        self,
        model: str,
        state_text: str,
        candidates: list[IntentCandidate],
        frames: Sequence[bytes],
    ) -> DecisionResult:
        key = resolve_api_key(self.cfg, "ANTHROPIC_API_KEY")
        if not key:
            raise RuntimeError("Missing ANTHROPIC_API_KEY")
        content = image_blocks("claude", frames)
        content.append(
            {
                "type": "text",
                "text": self._choice_prompt(state_text, candidates, with_vision=bool(frames)),
            }
        )
        resp = self._http.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 96,
                "temperature": 0.1,
                "system": [
                    {
                        "type": "text",
                        "text": (
                            "You are a real-time game QA decision router. Output one strict JSON object only."
                        ),
                        "cache_control": {"type": "ephemeral"},
                    }
                ],
                "messages": [{"role": "user", "content": content}],
            },
        )
        resp.raise_for_status()
        doc = resp.json()
        txt = "".join(b.get("text", "") for b in doc.get("content") or [] if b.get("type") == "text")
        u = doc.get("usage") or {}
        usage = {
            "input_tokens": int(u.get("input_tokens") or 0),
            "cache_read_input_tokens": int(u.get("cache_read_input_tokens") or 0),
            "output_tokens": int(u.get("output_tokens") or 0),
        }
        return self._parse_adapter_json(txt, candidates, usage)

    def _call_openai_compat_decision(
        self,
        provider: str,
        model: str,
        state_text: str,
        candidates: list[IntentCandidate],
        frames: Sequence[bytes],
    ) -> DecisionResult:
        spec = PROVIDERS_BY_ID[provider]
        urls = load_custom_urls(self.cfg)
        base = (urls.get(provider) or spec.default_base_url).rstrip("/")
        if not base.endswith("/chat/completions"):
            url = f"{base}/chat/completions"
        else:
            url = base
        key = resolve_api_key(self.cfg, spec.api_key_env)
        extra: dict[str, Any] = {}
        if provider == "deepseek":
            extra["reasoning_effort"] = "none"
        return self._call_chat_structured_choice(
            url=url,
            api_key=key,
            model=model,
            state_text=state_text,
            candidates=candidates,
            frames=frames,
            extra_body=extra,
        )

    def _call_chat_structured_choice(
        self,
        *,
        url: str,
        api_key: str,
        model: str,
        state_text: str,
        candidates: list[IntentCandidate],
        frames: Sequence[bytes],
        extra_body: dict[str, Any] | None = None,
    ) -> DecisionResult:
        prompt = self._choice_prompt(state_text, candidates, with_vision=bool(frames))
        user_content: str | list[dict[str, Any]] = prompt
        if frames:
            user_content = [{"type": "text", "text": prompt}, *image_blocks("chat", frames)]
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        payload: dict[str, Any] = {
            "model": model,
            "messages": [
                {"role": "system", "content": "Output strictly one JSON object selecting intent_id."},
                {"role": "user", "content": user_content},
            ],
            "temperature": 0.1,
            "max_tokens": 96,
            "stream": False,
            **(extra_body or {}),
        }
        resp = self._http.post(url, headers=headers, json=payload)
        resp.raise_for_status()
        doc = resp.json()
        txt = str(doc["choices"][0]["message"]["content"] or "")
        u = doc.get("usage") or {}
        usage = {
            "input_tokens": int(u.get("prompt_tokens") or 0),
            "output_tokens": int(u.get("completion_tokens") or 0),
        }
        return self._parse_adapter_json(txt, candidates, usage)

    def _generate_json_text(
        self,
        provider: str,
        model: str,
        prompt: str,
        *,
        effort: str = "low",
        max_tokens: int = 256,
        frames: Sequence[bytes] = (),
    ) -> tuple[str, dict[str, int]]:
        frames = ordered_frames(frames)
        if provider == "agy-cli":
            exe = resolve_agy_exe()
            if not exe:
                raise FileNotFoundError("agy CLI not found")
            if frames:
                return _agy_vision(exe, model, prompt, frames)
            cmd = [str(exe), "-p", prompt, "--output-format", "json", "--disable-slash-commands"]
            if model:
                cmd.extend(["--model", model])
            res = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=45.0,
                creationflags=CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY,
            )
            raw = (res.stdout or "").strip()
            try:
                outer = json.loads(raw)
                if isinstance(outer, dict) and isinstance(outer.get("response") or outer.get("result"), str):
                    u = outer.get("usage") if isinstance(outer.get("usage"), dict) else {}
                    usage = {
                        "input_tokens": int(u.get("input_tokens") or 0),
                        "output_tokens": int(u.get("output_tokens") or 0),
                        "cache_read_input_tokens": int(u.get("cache_read_tokens") or 0),
                    }
                    return str(outer.get("response") or outer.get("result")), usage
            except ValueError:
                pass
            return raw, {}

        if provider == "claude-cli":
            exe = find_claude_exe()
            if not exe:
                raise FileNotFoundError("claude CLI not found")
            env = {
                k: v
                for k, v in os.environ.items()
                if not k.upper().startswith(("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_PID"))
            }
            cmd = [
                str(exe),
                "-p",
                "--model",
                model,
                "--tools",
                "",
                "--setting-sources",
                "",
                "--max-turns",
                "1",
                "--output-format",
                "stream-json" if frames else "json",
                "--no-session-persistence",
            ]
            if frames:
                cmd.extend(["--input-format", "stream-json", "--verbose", "--strict-mcp-config"])
                content = [*image_blocks("claude", frames), {"type": "text", "text": prompt}]
                prompt = (
                    json.dumps(
                        {
                            "type": "user",
                            "message": {"role": "user", "content": content},
                            "parent_tool_use_id": None,
                        }
                    )
                    + "\n"
                )
            if effort in ("low", "medium", "high", "max"):
                cmd.extend(["--effort", effort])
            res = subprocess.run(
                cmd,
                input=prompt,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=env,
                timeout=45.0,
                creationflags=CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY,
            )
            if frames:
                events = (json.loads(line) for line in reversed(res.stdout.splitlines()) if line.strip())
                doc = next((event for event in events if event.get("type") == "result"), {})
            else:
                doc = json.loads(res.stdout or "{}")
            u = doc.get("usage") or {}
            return str(doc.get("result") or ""), {
                "input_tokens": int(u.get("input_tokens") or 0),
                "output_tokens": int(u.get("output_tokens") or 0),
            }

        if provider == "codex-cli":
            exe = resolve_codex_exe()
            if not exe:
                raise FileNotFoundError("codex CLI not found")
            with tempfile.TemporaryDirectory(prefix="vibqa_rt_codex_") as td:
                out_file = pathlib.Path(td) / "reply.txt"
                cmd = [
                    str(exe),
                    "exec",
                    "--skip-git-repo-check",
                    "--ephemeral",
                    "-m",
                    model,
                    "-c",
                    f'model_reasoning_effort="{effort or "low"}"',
                    "-o",
                    str(out_file),
                    "-",
                ]
                for i, frame in enumerate(frames):
                    suffix = _mime(frame).split("/")[1]
                    path = pathlib.Path(td) / f"frame-{i}.{suffix}"
                    path.write_bytes(frame)
                    cmd[-1:-1] = ["--image", str(path)]
                subprocess.run(
                    cmd,
                    input=prompt,
                    capture_output=True,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    cwd=td,
                    timeout=50.0,
                    creationflags=CREATE_NO_WINDOW | BELOW_NORMAL_PRIORITY,
                )
                return (out_file.read_text(encoding="utf-8") if out_file.is_file() else ""), {}

        if provider == "gemini-api":
            key = resolve_api_key(self.cfg, "GEMINI_API_KEY")
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"
            resp = self._http.post(
                url,
                headers={"x-goog-api-key": key, "Content-Type": "application/json"},
                json={
                    "contents": [{"parts": [{"text": prompt}, *image_blocks("gemini-api", frames)]}],
                    "generationConfig": {"responseMimeType": "application/json"},
                },
            )
            resp.raise_for_status()
            doc = resp.json()
            usage = doc.get("usageMetadata") or {}
            return doc["candidates"][0]["content"]["parts"][0]["text"], {
                "input_tokens": int(usage.get("promptTokenCount") or 0),
                "output_tokens": int(usage.get("candidatesTokenCount") or 0),
            }

        if provider == "anthropic-api":
            key = resolve_api_key(self.cfg, "ANTHROPIC_API_KEY")
            body = [*image_blocks("claude", frames), {"type": "text", "text": prompt}] if frames else prompt
            resp = self._http.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": key,
                    "anthropic-version": "2023-06-01",
                    "Content-Type": "application/json",
                },
                json={
                    "model": model,
                    "max_tokens": max_tokens,
                    "messages": [{"role": "user", "content": body}],
                },
            )
            resp.raise_for_status()
            doc = resp.json()
            txt = "".join(b.get("text", "") for b in doc.get("content") or [] if b.get("type") == "text")
            return txt, doc.get("usage") or {}

        spec = PROVIDERS_BY_ID[provider]
        urls = load_custom_urls(self.cfg)
        base = (urls.get(provider) or spec.default_base_url).rstrip("/")
        url = base if base.endswith("/chat/completions") else f"{base}/chat/completions"
        key = resolve_api_key(self.cfg, spec.api_key_env)
        headers = {"Content-Type": "application/json"}
        if key:
            headers["Authorization"] = f"Bearer {key}"
        body = (
            [{"type": "text", "text": prompt}, *image_blocks("chat", frames)]
            if frames and spec.supports_vision
            else prompt
        )
        resp = self._http.post(
            url,
            headers=headers,
            json={
                "model": model,
                "messages": [{"role": "user", "content": body}],
                "max_tokens": max_tokens,
                "stream": False,
            },
        )
        resp.raise_for_status()
        doc = resp.json()
        usage = doc.get("usage") or {}
        return str(doc["choices"][0]["message"]["content"] or ""), {
            "input_tokens": int(usage.get("prompt_tokens") or 0),
            "output_tokens": int(usage.get("completion_tokens") or 0),
        }
