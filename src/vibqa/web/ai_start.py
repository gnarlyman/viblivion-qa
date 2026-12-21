"""Start an ordinary foreground play CLI in a separate process from the trusted QA dashboard."""

from __future__ import annotations

import ipaddress
import os
import shutil
import socket
import subprocess
import sys
import threading
from functools import lru_cache
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Query, Request, Response
from pydantic import BaseModel, ConfigDict, Field

from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.play import judge, store
from vibqa.play.chat_driver import ChatDriver
from vibqa.play.cli import LimitMode, request_stop
from vibqa.play.drivers import MODEL_DRIVERS, find_claude_exe
from vibqa.play.recovery import MAX_RECOVERIES
from vibqa.play.session import new_session_id, sessions_root
from vibqa.web import play_keys
from vibqa.web.ai import _local_file, _saved_header, _sig, checkpoint_metadata


class StartRun(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    build_id: int = Field(gt=0, le=2**63 - 1)
    goal: str = Field(pattern=r"^[a-zA-Z0-9_-]{1,80}$")
    from_node: str = Field(default="", max_length=96)
    archetype: str = Field(default="", max_length=500, pattern=r"^[^\x00-\x1f]*$")
    driver: Literal["codex-cli", "claude-cli", "openai-compatible", "deepseek", "mock"]
    model: str = Field(pattern=r"^[a-zA-Z0-9_][a-zA-Z0-9_.:/@+-]{0,199}$")
    decision_mode: Literal["classic", "situation-v1"] = "classic"
    effort: Literal["", "none", "minimal", "low", "medium", "high", "xhigh", "max"] = ""
    images: bool = False
    sample: bool = False
    limit_mode: LimitMode = "combined"
    max_turns: int | None = Field(default=None, ge=1, le=10000)
    recoveries: int = Field(default=0, ge=0, le=MAX_RECOVERIES)
    active_minutes: int = Field(default=15, ge=1, le=1440)
    wall_minutes: int = Field(default=240, ge=1, le=1440)
    label: str = Field(default="", max_length=80, pattern=r"^[^\x00-\x1f]*$")
    allow_console: bool = False
    cross_build: bool = False  # continue a checkpoint saved on another build (e.g. a newer game build)


class PlayKeySetting(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    api_key: str


def _trusted_host(header: str) -> bool:
    """DNS rebinding needs a domain name. Accept IP literals, localhost and this machine's name."""
    host = header.strip().casefold()
    if host.startswith("["):
        host = host[1:].split("]", 1)[0]
    elif host.count(":") == 1:
        host = host.split(":", 1)[0]
    try:
        ipaddress.ip_address(host)
        return True
    except ValueError:
        pass
    return host in {"localhost", socket.gethostname().casefold()}


def _require_action(request: Request) -> None:
    # A cross-site form cannot set the custom header. The dashboard does not grant CORS access.
    # A rebound DNS name counts as same-site, so the Host header must also be trusted.
    if (
        request.headers.get("x-vibqa-action") != "play"
        or request.headers.get("sec-fetch-site") == "cross-site"
        or not _trusted_host(request.headers.get("host") or "")
    ):
        raise HTTPException(403, "Use the AI Sessions controls to do this.")


def _shim(cfg: AppConfig) -> Path:
    if cfg.play.web_shim:
        return ((cfg.config_dir or cfg.repo_root) / cfg.play.web_shim).resolve()
    return cfg.shim_dll


def _driver_key_env(cfg: AppConfig, driver: str) -> str | None:
    """The environment variable that holds this driver's bearer token, when it needs one."""
    if driver == "openai-compatible":
        try:
            client = ChatDriver(
                "check",
                "",
                base_url=cfg.play.driver_base_url,
                api_key_env=cfg.play.driver_api_key_env or None,
                timeout_s=cfg.play.driver_timeout_s,
            )
        except ValueError:
            return None
        return client.api_key_env
    if driver == "deepseek":
        from vibqa.play.deepseek_driver import DeepSeekDriver

        configured = cfg.play.driver_provider == "deepseek"
        try:
            client = DeepSeekDriver(
                "check",
                "",
                base_url=(cfg.play.driver_base_url if configured else "") or None,
                api_key_env=(cfg.play.driver_api_key_env if configured else "") or None,
                timeout_s=cfg.play.driver_timeout_s,
            )
        except ValueError:
            return None
        return client.api_key_env
    return None


def _key_available(cfg: AppConfig, env_name: str) -> bool:
    return bool(os.environ.get(env_name) or play_keys.load_key(cfg, env_name))


def _key_status(cfg: AppConfig, driver: str) -> dict:
    env_name = _driver_key_env(cfg, driver)
    if not env_name:
        return {
            "required": False,
            "saved": False,
            "environment": False,
            "available": False,
        }
    saved = play_keys.load_key(cfg, env_name) is not None
    environment = bool(os.environ.get(env_name))
    return {
        "required": True,
        "saved": saved,
        "environment": environment,
        "available": saved or environment,
    }


def _updatable_key_env(cfg: AppConfig, driver: str) -> str:
    if driver not in ("openai-compatible", "deepseek"):
        raise HTTPException(404, "This driver has no API key setting.")
    env_name = _driver_key_env(cfg, driver)
    if not env_name:
        raise HTTPException(
            422, "This driver does not use a configurable API key with the current server config."
        )
    return env_name


def _driver_error(cfg: AppConfig, driver: str) -> str:
    if driver == "codex-cli" and not shutil.which("codex"):
        return "Codex CLI is missing from the server PATH."
    if driver == "claude-cli" and not find_claude_exe():
        return "Claude CLI is missing from the server PATH."
    if driver == "openai-compatible":
        try:
            # The constructor checks endpoint and credential policy without making a request.
            client = ChatDriver(
                "check",
                "",
                base_url=cfg.play.driver_base_url,
                api_key_env=cfg.play.driver_api_key_env or None,
                timeout_s=cfg.play.driver_timeout_s,
            )
        except ValueError:
            return "Configure base_url and api_key_env under [play.roles.driver] on the server."
        if client.api_key_env and not _key_available(cfg, client.api_key_env):
            return "The configured API key is missing. Set it in AI Sessions or in the server environment."
    if driver == "deepseek":
        from vibqa.play.deepseek_driver import DeepSeekDriver

        configured = cfg.play.driver_provider == "deepseek"
        try:
            # The constructor checks endpoint and credential policy without making a request.
            client = DeepSeekDriver(
                "check",
                "",
                base_url=(cfg.play.driver_base_url if configured else "") or None,
                api_key_env=(cfg.play.driver_api_key_env if configured else "") or None,
                timeout_s=cfg.play.driver_timeout_s,
            )
        except ValueError:
            return "Configure a valid base_url and api_key_env under [play.roles.driver] for DeepSeek."
        if client.api_key_env and not _key_available(cfg, client.api_key_env):
            return "The DeepSeek API key is missing. Set it in AI Sessions or in the server environment."
    return ""


def _builds(db: Database) -> list[dict]:
    # The campaign may be pinned much further back than the dashboard's most recent 100 builds.
    with db.connect() as conn:
        rows = conn.execute(
            "SELECT id, label, exe_path FROM builds WHERE engine_kind='viblivion' AND status='ready' "
            "ORDER BY id DESC"
        ).fetchall()
    return [{"id": r["id"], "label": r["label"]} for r in rows if Path(r["exe_path"] or "").is_file()]


def _goals() -> dict[str, dict]:
    result = {}
    for p in sorted(judge.GOALS_DIR.glob("*.json")):
        goal = judge.load_goal(p.stem)
        mode = "save" if goal.get("requires_new_game_node") else "new" if p.stem == "new_game" else "seed"
        script = {
            "weye_exit": "scan_then_activate",
            "go_fish": "go_fish",
            "venerable_vintage": "venerable_vintage",
        }.get(p.stem)
        result[p.stem] = {
            "id": p.stem,
            "mode": mode,
            "text": goal["goal_text"],
            "script": script,
            "planning": bool(goal.get("self_directed")),
        }
    return result


def _summary(root: Path, nid: str, build_id: int | None = None) -> dict | None:
    node = checkpoint_metadata(root, nid)
    bid = (node.get("build") or {}).get("id")
    if not bid or (build_id and bid != build_id) or not judge.is_new_game_lineage(node.get("goal")):
        return None
    save = _local_file(root, "_nodes", nid, "save.ess")
    if not save:
        return None
    level, place = _saved_header(save, _sig(save))
    return dict(
        node_id=nid,
        build_id=bid,
        goal=node["goal"],
        location=place,
        level=level or (node.get("advancement") or {}).get("level"),
        event=(node.get("trigger") or {}).get("event"),
        created_at=node.get("created_at"),
    )


@lru_cache(maxsize=4)
def _ordered_names(folder: Path, signature: tuple[int, int]) -> list[str]:
    # Find recent candidates without opening thousands of saves or loading their journals.
    try:
        with os.scandir(folder) as entries:
            rows = [
                (e.stat(follow_symlinks=False).st_mtime_ns, e.name)
                for e in entries
                if e.is_dir(follow_symlinks=False)
            ]
    except OSError:
        return []
    return [name for _, name in sorted(rows, reverse=True)]


def _arguments(cfg: AppConfig, db: Database, body: StartRun) -> list[str]:
    goal = _goals().get(body.goal)
    if not goal or body.build_id not in {b["id"] for b in _builds(db)}:
        raise HTTPException(422, "Choose a bundled goal and a ready Viblivion build.")
    if not 1 <= cfg.play.max_total_games <= 12:
        raise HTTPException(422, "Configure between 1 and 12 game slots on the server.")
    if not _shim(cfg).is_file():
        raise HTTPException(422, "The server's play shim is missing.")
    if error := _driver_error(cfg, body.driver):
        raise HTTPException(422, error)
    if body.effort and body.driver not in ("codex-cli", "deepseek", "claude-cli"):
        raise HTTPException(422, "Only Codex CLI, Claude CLI and DeepSeek support reasoning effort.")
    if body.effort == "none" and body.driver != "deepseek":
        raise HTTPException(422, "Only DeepSeek supports the none reasoning effort.")
    if body.effort == "minimal" and body.driver == "claude-cli":
        raise HTTPException(422, "Claude CLI supports low, medium, high, xhigh and max effort.")
    if body.driver == "deepseek" and body.images:
        from vibqa.play.deepseek_driver import deepseek_accepts_images

        if not deepseek_accepts_images(body.model):
            raise HTTPException(
                422, f"{body.model} is text-only. Turn off screenshot requests or choose deepseek-flash."
            )
    if body.from_node:
        node_build = None if body.cross_build else body.build_id
        if goal["mode"] == "seed" or not _summary(sessions_root(cfg), body.from_node, node_build):
            raise HTTPException(422, "Choose a New Game checkpoint on the selected build.")
    elif body.cross_build:
        raise HTTPException(422, "A cross-build start needs a checkpoint.")
    elif goal["mode"] == "save":
        raise HTTPException(422, "This goal requires a New Game checkpoint.")
    if goal["mode"] == "seed" and (body.sample or body.recoveries or body.images):
        raise HTTPException(422, "Prepared saves do not support New Game options.")
    argv = [sys.executable, "-m", "vibqa.cli"]
    if cfg.config_file:
        argv.extend(["--config", str(cfg.config_file)])
    argv.extend(
        [
            "play",
            "start",
            "--build-id",
            str(body.build_id),
            "--goal",
            body.goal,
            "--driver",
            body.driver,
            "--senses",
            "3",
            "--limit-mode",
            body.limit_mode,
            "--recoveries",
            str(body.recoveries),
            "--driver-images" if body.images else "--no-driver-images",
        ]
    )
    if body.limit_mode in ("combined", "turns"):
        if body.max_turns is None:
            raise HTTPException(422, "Specify a positive number of model turns.")
        argv.extend(["--max-turns", str(body.max_turns)])
    if body.limit_mode in ("combined", "wall"):
        argv.extend(["--wall-limit-s", str(body.wall_minutes * 60)])
    if body.limit_mode in ("combined", "active"):
        argv.extend(["--max-active-ms", str(body.active_minutes * 60_000)])
    if body.driver == "mock":
        if body.model not in ("noop", goal["script"]) or body.recoveries or body.images:
            raise HTTPException(422, "Choose a matching scripted plan without recovery or images.")
        argv.extend(["--mock-plan", body.model])
    else:
        argv.extend(["--model", body.model])
    if body.from_node:
        argv.extend(["--from-node", body.from_node])
    if body.archetype.strip():
        argv.extend(["--archetype", " ".join(body.archetype.split())])
    if body.effort:
        argv.extend(["--reasoning-effort", body.effort])
    if body.sample:
        argv.append("--sample-interactions")
    if body.label:
        argv.append(f"--label={body.label}")
    if body.allow_console:
        argv.append("--allow-console")
    if body.cross_build:
        argv.append("--cross-build")
    if body.decision_mode != "classic":
        argv.extend(["--decision-mode", body.decision_mode])
    return argv


def _launch(cfg: AppConfig, args: list[str], running: set[str]) -> str:
    sid = new_session_id()
    folder = sessions_root(cfg) / sid
    log = cfg.logs_dir / f"play-{sid}.log"
    env = dict(
        os.environ,
        VIBQA_HOME=str(cfg.artifacts_root.resolve()),
        VIBQA_HEADLESS="1",
        VIBQA_SHIM_DLL=str(_shim(cfg)),
    )
    driver = ""
    if "--driver" in args:
        position = args.index("--driver")
        if position + 1 < len(args):
            driver = args[position + 1]
    key_env = _driver_key_env(cfg, driver)
    if key_env:
        stored_key = play_keys.load_key(cfg, key_env)
        if stored_key:
            # Pass the dashboard's key only to this child process, never through argv or the game.
            env[key_env] = stored_key
    try:
        folder.mkdir(parents=True, exist_ok=False)
        with log.open("xb") as output:
            process = subprocess.Popen(
                [*args, "--session-id", sid],
                env=env,
                stdin=subprocess.DEVNULL,
                stdout=output,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
    except OSError as exc:
        raise HTTPException(503, "Could not start the play process on the server.") from exc

    def reap() -> None:
        try:
            process.wait()
        finally:
            running.discard(sid)

    if process.poll() is None:
        running.add(sid)
        threading.Thread(target=reap, daemon=True).start()
    return sid


def register_start_routes(app: FastAPI, cfg: AppConfig, db: Database) -> None:
    root = sessions_root(cfg).resolve()
    running: set[str] = set()

    @app.get("/api/ai/start-status/{sid}")
    def startup(sid: str, response: Response) -> dict:
        # An earned branch can take tens of seconds to verify before the first journal entry.
        log = f"play-{sid}.log"
        if not store.SESSION_ID_RE.fullmatch(sid) or not _local_file(cfg.logs_dir, log):
            raise HTTPException(404, "Unknown launch.")
        alive = sid in running
        if store.current_status(root / sid) is None:
            if not alive:
                raise HTTPException(422, f"Play exited before startup. Check the server log {log}.")
            response.status_code = 202
        return {"session_id": sid}

    @app.get("/api/ai/start-options")
    def options(from_node: str = "") -> dict:
        source = _summary(root, from_node) if from_node else None
        if from_node and not source:
            raise HTTPException(422, "This campaign checkpoint is unavailable.")
        if source:
            sid = from_node.rsplit("_t", 1)[0]
            file = _local_file(root, sid, "manifest.json")
            manifest = store.read_json_cached(file) if file else {}
            if manifest and manifest.get("driver") in MODEL_DRIVERS:
                original = manifest.get("options") or {}
                source.update(
                    driver=manifest["driver"],
                    model=manifest.get("model"),
                    effort=manifest.get("reasoning_effort"),
                    images=original.get("driver_images"),
                    sample=original.get("sample_interactions"),
                    decision_mode=manifest.get("decision_mode") or original.get("decision_mode") or "classic",
                )
        p = cfg.play
        return dict(
            goals=list(_goals().values()),
            builds=_builds(db),
            source=source,
            shim_ready=_shim(cfg).is_file(),
            max_recoveries=MAX_RECOVERIES,
            drivers={d: _driver_error(cfg, d) for d in (*MODEL_DRIVERS, "mock")},
            decision_modes=[
                {"id": "classic", "label": "Classic (default)"},
                {"id": "situation-v1", "label": "Situation Model v1 (experimental)"},
            ],
            key_status={d: _key_status(cfg, d) for d in MODEL_DRIVERS},
            defaults=dict(
                driver=p.driver_provider,
                model=p.driver_model,
                images=p.driver_images,
                max_turns=p.max_turns,
                effort=p.driver_reasoning_effort,
                decision_mode="classic",
            ),
        )

    @app.get("/api/ai/checkpoints")
    def checkpoints(build_id: int = Query(gt=0), q: str = Query("", max_length=96)) -> dict:
        folder = root / "_nodes"
        query = q.strip().casefold()
        nodes = []
        for nid in _ordered_names(folder, _sig(folder)):
            if query in nid.casefold() and (node := _summary(root, nid, build_id)):
                nodes.append(node)
                if len(nodes) == 32:
                    break
        return {"nodes": nodes}

    @app.post("/api/ai/keys/{driver}")
    def save_api_key(request: Request, driver: str, body: PlayKeySetting) -> dict:
        _require_action(request)
        env_name = _updatable_key_env(cfg, driver)
        try:
            play_keys.save_key(cfg, env_name, body.api_key)
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from None
        except OSError as exc:
            raise HTTPException(503, "Could not save the API key on the server.") from exc
        return {
            "driver": driver,
            "key_status": _key_status(cfg, driver),
            "driver_error": _driver_error(cfg, driver),
        }

    @app.delete("/api/ai/keys/{driver}")
    def clear_api_key(request: Request, driver: str) -> dict:
        _require_action(request)
        env_name = _updatable_key_env(cfg, driver)
        try:
            play_keys.clear_key(cfg, env_name)
        except OSError as exc:
            raise HTTPException(503, "Could not clear the API key on the server.") from exc
        return {
            "driver": driver,
            "key_status": _key_status(cfg, driver),
            "driver_error": _driver_error(cfg, driver),
        }

    @app.post("/api/ai/sessions", status_code=201)
    def start(request: Request, body: StartRun, response: Response) -> dict:
        _require_action(request)
        sid = _launch(cfg, _arguments(cfg, db, body), running)
        return startup(sid, response)

    @app.post("/api/ai/sessions/{sid}/stop")
    def stop(request: Request, sid: str) -> dict:
        _require_action(request)
        if (
            not store.SESSION_ID_RE.fullmatch(sid)
            or sid.startswith(("_", "."))
            or not any(_local_file(root, sid, f) for f in store.STATUS_FILES)
        ):
            raise HTTPException(404, "Session not found.")
        if not store.is_active(root / sid):
            raise HTTPException(409, "This session is no longer active.")
        request_stop(root / sid)
        return {"session_id": sid, "command": "stop"}
