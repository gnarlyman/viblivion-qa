"""WebUI routes for AI Provider Readiness, API Token Vault (`#settings`), and `rt-play` Launches."""

from __future__ import annotations

import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.play import store
from vibqa.rt_play.intents import IntentCandidate
from vibqa.rt_play.lives import SOAK
from vibqa.rt_play.providers import (
    PROVIDER_SPECS,
    PROVIDERS_BY_ID,
    TOKEN_VAULT_ENVS,
    ProviderExecutor,
    load_custom_urls,
    provider_readiness,
    save_custom_urls,
)
from vibqa.rt_play.runner import new_rt_session_id, resolve_goal_info, sessions_root
from vibqa.rt_play.shm_bridge import shim_supports_rt
from vibqa.web import play_keys
from vibqa.web.ai import _local_file
from vibqa.web.ai_start import Compass, _builds, _goals, _require_action, _shim

ALLOWED_VAULT_ENVS = frozenset(env_name for env_name, _, _ in TOKEN_VAULT_ENVS)

TOKEN_PORTAL_LINKS: dict[str, tuple[str, str]] = {
    "GEMINI_API_KEY": ("https://aistudio.google.com/apikey", "Get key on Google AI Studio"),
    "TYPESAFE_API_KEY": ("https://console.typesafe.ai", "Get key on TypeSafe Console"),
    "OPENAI_API_KEY": ("https://platform.openai.com/api-keys", "Get key on OpenAI Platform"),
    "ANTHROPIC_API_KEY": ("https://console.anthropic.com/settings/keys", "Get key on Anthropic Console"),
    "DEEPSEEK_API_KEY": ("https://platform.deepseek.com/api_keys", "Get key on DeepSeek Platform"),
    "OPENROUTER_API_KEY": ("https://openrouter.ai/settings/keys", "Get key on OpenRouter"),
    "VIBQA_CUSTOM_API_KEY": ("https://ollama.com/download", "Ollama / local servers (no key needed locally)"),
}


class TokenUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    api_key: str = Field(min_length=1, max_length=4096)


class CustomUrlsUpdate(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    openai_compatible_url: str = Field(default="", max_length=300)
    jev_api_url: str = Field(default="", max_length=300)


class RtStartRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    build_id: int = Field(gt=0, le=2**63 - 1)
    goal: str = Field(default="soak_explore", pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    start_mode: Literal["", "seed", "new", "save"] = ""
    from_node: str = Field(default="", max_length=96)
    decision_provider: str = Field(pattern=r"^[a-z0-9-]{2,40}$")
    decision_model: str = Field(default="", max_length=200, pattern=r"^[^\x00-\x1f]*$")
    decision_effort: Literal["", "minimal", "low", "medium", "high", "max"] = "low"
    planner_provider: str = Field(default="off", pattern=r"^[a-z0-9-]{2,40}$")
    planner_model: str = Field(default="", max_length=200, pattern=r"^[^\x00-\x1f]*$")
    planner_effort: Literal["", "low", "medium", "high", "max"] = "medium"
    vision_mode: Literal["every", "anomaly_only", "off"] = "every"
    cadence_mode: Literal["adaptive", "fast", "soak"] = "adaptive"
    instances: int = Field(default=1, ge=1, le=12)
    wall_minutes: int = Field(default=30, ge=1, le=1440)
    label: str = Field(default="", max_length=80, pattern=r"^[^\x00-\x1f]*$")
    alignment: Compass = ""  # for a character who has none yet


def _vault_row(cfg: AppConfig, env_name: str, label: str, description: str) -> dict:
    saved = play_keys.load_key(cfg, env_name) is not None
    env_set = bool(os.environ.get(env_name, "").strip())
    key_url, key_url_label = TOKEN_PORTAL_LINKS.get(env_name, ("", ""))
    return {
        "id": env_name,
        "label": label,
        "description": description,
        "key_url": key_url,
        "key_url_label": key_url_label,
        "saved": saved,
        "environment": env_set,
        "available": saved or env_set,
    }


def _provider_rows(cfg: AppConfig) -> list[dict]:
    rows = []
    for spec in PROVIDER_SPECS:
        rd = provider_readiness(cfg, spec.id)
        rows.append(
            {
                "id": spec.id,
                "label": spec.label,
                "category": spec.category,
                "roles": list(spec.roles),
                "default_decision_model": spec.default_decision_model,
                "default_planner_model": spec.default_planner_model,
                "suggested_models": list(spec.suggested_models),
                "supports_vision": spec.supports_vision,
                "description": spec.description,
                "ready": bool(rd.get("ready")),
                "reason": str(rd.get("reason") or ""),
            }
        )
    return rows


def _rt_shim(cfg: AppConfig) -> Path | None:
    """The play DLL if it has the realtime stream, else the harness's own build, else None."""
    return next((dll for dll in (_shim(cfg), cfg.shim_dll) if shim_supports_rt(dll)), None)


def _validate_custom_url(raw: str) -> str:
    val = raw.strip()
    if not val:
        return ""
    if not (
        val.startswith("https://") or val.startswith("http://127.0.0.1") or val.startswith("http://localhost")
    ):
        raise HTTPException(
            422,
            "Custom provider URLs must use https:// "
            "(or http://127.0.0.1 / http://localhost for local servers).",
        )
    if "@" in val or any(ord(c) < 33 or ord(c) > 126 for c in val):
        raise HTTPException(422, "Custom provider URL must not contain spaces or embedded credentials.")
    return val


def register_provider_routes(app: FastAPI, cfg: AppConfig, db: Database) -> None:
    root = sessions_root(cfg).resolve()
    running_batches: set[str] = set()

    @app.get("/api/settings/providers")
    def get_provider_settings() -> dict:
        urls = load_custom_urls(cfg)
        harnesses = [row for row in _provider_rows(cfg) if row["category"] == "subscription"]
        tokens = [_vault_row(cfg, env_name, label, desc) for env_name, label, desc in TOKEN_VAULT_ENVS]
        return {
            "harnesses": harnesses,
            "tokens": tokens,
            "custom_urls": {
                "openai_compatible_url": urls.get("openai-compatible", "http://127.0.0.1:11434/v1"),
                "jev_api_url": urls.get("jev-api", "https://api.typesafe.ai/v1"),
            },
            "providers": _provider_rows(cfg),
        }

    @app.put("/api/settings/providers/tokens/{env_name}")
    def put_provider_token(request: Request, env_name: str, body: TokenUpdate) -> dict:
        _require_action(request)
        if env_name not in ALLOWED_VAULT_ENVS:
            raise HTTPException(404, "Unknown API token slot.")
        try:
            play_keys.save_key(cfg, env_name, body.api_key)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        except OSError as exc:
            raise HTTPException(503, "Could not write API token on the server.") from exc
        return get_provider_settings()

    @app.delete("/api/settings/providers/tokens/{env_name}")
    def delete_provider_token(request: Request, env_name: str) -> dict:
        _require_action(request)
        if env_name not in ALLOWED_VAULT_ENVS:
            raise HTTPException(404, "Unknown API token slot.")
        try:
            play_keys.clear_key(cfg, env_name)
        except OSError as exc:
            raise HTTPException(503, "Could not clear API token on the server.") from exc
        return get_provider_settings()

    @app.put("/api/settings/providers/urls")
    def put_provider_urls(request: Request, body: CustomUrlsUpdate) -> dict:
        _require_action(request)
        oa_url = _validate_custom_url(body.openai_compatible_url)
        jev_url = _validate_custom_url(body.jev_api_url)
        save_custom_urls(cfg, {"openai-compatible": oa_url, "jev-api": jev_url})
        return get_provider_settings()

    @app.post("/api/settings/providers/test/{provider_id}")
    def test_provider_connection(request: Request, provider_id: str) -> dict:
        _require_action(request)
        spec = PROVIDERS_BY_ID.get(provider_id)
        if spec is None:
            raise HTTPException(404, "Unknown AI provider.")
        rd = provider_readiness(cfg, provider_id)
        if not rd.get("ready"):
            return {
                "ok": False,
                "provider_id": provider_id,
                "model": spec.default_decision_model,
                "latency_ms": 0.0,
                "detail": str(rd.get("reason") or "Provider is not configured."),
            }
        probe_candidates = [
            IntentCandidate(
                intent_id="roam_forward",
                kind="roam_heading",
                summary="Continue exploring straight ahead along the Weye road",
                prior_score=0.82,
                params={"rel_yaw_deg": 0.0, "duration_s": 2.0},
            ),
            IntentCandidate(
                intent_id="idle_wait",
                kind="idle_wait",
                summary="Pause briefly and observe surroundings",
                prior_score=0.25,
                params={"duration_s": 0.5},
            ),
        ]
        executor = ProviderExecutor(cfg)
        try:
            res = executor.decide(
                provider=provider_id,
                model=spec.default_decision_model,
                goal_text="Autonomous QA connectivity smoke test: choose the forward exploration intent.",
                state_summary={"mode": 1, "cell": "0x000097FB", "hp": "80/80"},
                candidates=probe_candidates,
                blackboard_hints={"errand": "Verify decision model connectivity"},
                jpeg_frame=None,
                effort="low",
            )
        finally:
            executor.close()
        ok = res.error is None and res.chosen_id in {"roam_forward", "idle_wait"}
        return {
            "ok": ok,
            "provider_id": provider_id,
            "model": res.model or spec.default_decision_model,
            "chosen_id": res.chosen_id,
            "latency_ms": round(res.latency_s * 1000.0, 1),
            "detail": res.error if res.error else f"Selected '{res.chosen_id}' ({res.why[:96]})",
        }

    @app.get("/api/ai/rt-options")
    def get_rt_options() -> dict:
        soak = resolve_goal_info(cfg, "soak_explore")
        all_goals = [
            {
                "id": "soak_explore",
                "mode": "seed",
                "text": soak["goal_text"],
                "planning": False,
            },
            *[g for g in _goals().values() if g["id"] != "soak_explore"],
        ]
        return {
            "max_instances": max(1, min(12, int(cfg.play.max_total_games))),
            "shim_ready": _rt_shim(cfg) is not None,
            "builds": _builds(db),
            "goals": all_goals,
            "providers": _provider_rows(cfg),
        }

    @app.post("/api/ai/rt-sessions", status_code=201)
    def start_rt_sessions(request: Request, body: RtStartRequest, response: Response) -> dict:
        _require_action(request)
        if body.build_id not in {b["id"] for b in _builds(db)}:
            raise HTTPException(422, "Choose a ready Viblivion build.")
        max_games = max(1, min(12, int(cfg.play.max_total_games)))
        if not 1 <= body.instances <= max_games:
            raise HTTPException(422, f"Instances must be between 1 and {max_games}.")
        rt_shim = _rt_shim(cfg)
        if rt_shim is None:
            raise HTTPException(422, "No shim DLL with the realtime stream — run `vibqa build-shim`.")

        if body.goal != SOAK:
            goal = _goals().get(body.goal)
            if goal is None:
                raise HTTPException(422, "Unknown goal.")
            made = goal["mode"] != "new" or body.from_node.strip()
            if not made and body.planner_provider in ("off", "same"):
                raise HTTPException(422, "Choose a planner: it decides who the new character is.")
            if goal["mode"] == "save" and not body.from_node.strip():
                raise HTTPException(422, "Choose a save to continue from.")

        if body.decision_provider not in PROVIDERS_BY_ID:
            raise HTTPException(422, "Unknown Decision provider.")
        d_ready = provider_readiness(cfg, body.decision_provider)
        if not d_ready["ready"]:
            raise HTTPException(422, d_ready["reason"] or "Selected Decision provider is not ready.")

        if body.planner_provider not in ("off", "same"):
            p_spec = PROVIDERS_BY_ID.get(body.planner_provider)
            if p_spec is None or "planner" not in p_spec.roles:
                raise HTTPException(422, "Selected Planner provider does not support planning.")
            p_ready = provider_readiness(cfg, body.planner_provider)
            if not p_ready["ready"]:
                raise HTTPException(422, p_ready["reason"] or "Selected Planner provider is not ready.")

        primary_sid = new_rt_session_id(prefix="rt1" if body.instances > 1 else "rt")
        log_path = cfg.logs_dir / f"play-{primary_sid}.log"
        cfg.logs_dir.mkdir(parents=True, exist_ok=True)

        argv = [sys.executable, "-m", "vibqa.cli"]
        if cfg.config_file:
            argv.extend(["--config", str(cfg.config_file)])
        argv.extend(
            [
                "rt-play",
                "start",
                "--build-id",
                str(body.build_id),
                "--goal",
                body.goal,
                "--decision-provider",
                body.decision_provider,
                "--planner-provider",
                body.planner_provider,
                "--vision",
                body.vision_mode,
                "--cadence",
                body.cadence_mode,
                "--instances",
                str(body.instances),
                "--wall-limit-s",
                str(body.wall_minutes * 60),
            ]
        )
        if body.instances == 1:
            argv.extend(["--session-id", primary_sid])
        if body.decision_model.strip():
            argv.extend(["--decision-model", body.decision_model.strip()])
        if body.decision_effort:
            argv.extend(["--decision-effort", body.decision_effort])
        if body.planner_model.strip():
            argv.extend(["--planner-model", body.planner_model.strip()])
        if body.planner_effort:
            argv.extend(["--planner-effort", body.planner_effort])
        if body.start_mode:
            argv.extend(["--start-mode", body.start_mode])
        if body.from_node.strip():
            argv.extend(["--from-node", body.from_node.strip()])
        if body.alignment and body.goal != SOAK:
            argv.extend(["--alignment", body.alignment])
        if body.label.strip():
            argv.append(f"--label={body.label.strip()}")

        env = dict(
            os.environ,
            VIBQA_HOME=str(cfg.artifacts_root.resolve()),
            VIBQA_HEADLESS="1",
            VIBQA_SHIM_DLL=str(rt_shim),
        )
        # Inject saved vault keys strictly into the Python rt-play supervisor environment
        for env_name, _, _ in TOKEN_VAULT_ENVS:
            saved_val = play_keys.load_key(cfg, env_name)
            if saved_val:
                env[env_name] = saved_val

        try:
            if body.instances == 1:
                (root / primary_sid).mkdir(parents=True, exist_ok=False)
            with log_path.open("xb") as out_fh:
                proc = subprocess.Popen(
                    argv,
                    env=env,
                    stdin=subprocess.DEVNULL,
                    stdout=out_fh,
                    stderr=subprocess.STDOUT,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
        except OSError as exc:
            raise HTTPException(503, "Could not launch rt-play process on the server.") from exc

        def _reap() -> None:
            try:
                proc.wait()
            finally:
                running_batches.discard(primary_sid)

        if proc.poll() is None:
            running_batches.add(primary_sid)
            threading.Thread(target=_reap, daemon=True).start()

        if body.instances == 1 and store.current_status(root / primary_sid) is None:
            response.status_code = 202
        return {
            "session_id": primary_sid,
            "instances": body.instances,
            "batch": body.instances > 1,
        }

    @app.get("/api/ai/rt-start-status/{sid}")
    def rt_start_status(sid: str, response: Response) -> dict:
        log = f"play-{sid}.log"
        if not store.SESSION_ID_RE.fullmatch(sid) or not _local_file(cfg.logs_dir, log):
            raise HTTPException(404, "Unknown launch.")
        alive = sid in running_batches
        if store.current_status(root / sid) is None:
            if not alive:
                raise HTTPException(422, f"rt-play exited before startup. Check {log}.")
            response.status_code = 202
        return {"session_id": sid}
