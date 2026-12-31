"""Twitch control plane. Only the detached broadcaster reads the saved credentials."""

from __future__ import annotations

import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

import httpx
from fastapi import APIRouter, Depends, FastAPI, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from vibqa import procinfo
from vibqa.play import career, retention, store
from vibqa.web.ai import _card
from vibqa.web.ai_soak import _last, _read
from vibqa.web.ai_start import _require_action

_SCOPE = "channel:read:stream_key"
_KEY = re.compile(r"live_[A-Za-z0-9_-]{1,512}")
_STATE = (
    "pid pid_started state career session_id character_name game_pid started_at uptime_s "
    "frames_sent dropped_frames encode_dropped_frames network_dropped_frames "
    "actual_fps actual_kbps frame_ms_p50 frame_ms_p95 mux_queue_depth "
    "source_width source_height encoder canvas_width canvas_height fps bitrate_kbps "
    "sound_active holding_slate last_error updated_at"
).split()
_STREAM_HEADER_FIELDS = (
    "ingest_url",
    "canvas_width",
    "canvas_height",
    "fps",
    "bitrate_kbps",
    "audio_bitrate_kbps",
)


class Settings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    career: str = Field(default="", pattern=r"^[a-zA-Z0-9_-]*$")
    enabled: bool = False
    prepare_career: bool = True
    ingest_url: Literal["rtmps://live.twitch.tv:443/app"] = "rtmps://live.twitch.tv:443/app"
    canvas_width: Literal[1920] = 1920
    canvas_height: Literal[1080] = 1080
    game_width: Literal[1440, 1920] = 1440
    game_height: Literal[1080] = 1080
    fps: Literal[30, 60] = 30
    bitrate_kbps: int = Field(default=6000, ge=2500, le=8000)
    audio_bitrate_kbps: Literal[160] = 160
    music_enabled: bool = True
    overlay_enabled: bool = True
    overlay_layout: Literal["sidebar", "hud"] = "sidebar"


def _save(path: Path, data: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            json.dump(data, stream, allow_nan=False)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(tmp, path)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _careers(sessions: Path) -> list[dict]:
    parent = sessions / "_careers"
    rows = []
    if not retention._ordinary(parent, True):
        return rows
    for folder in sorted(parent.iterdir()):
        if not retention._ordinary(folder, True) or not re.fullmatch(r"[a-zA-Z0-9_-]+", folder.name):
            continue
        info = _last(folder / "career.jsonl") or _read(folder / "career.json")
        game = _read(folder / "game.json")
        if not info and not game:
            continue
        history = info.get("sessions")
        last = history[-1] if isinstance(history, list) and history and isinstance(history[-1], dict) else {}
        sid = last.get("session") or last.get("session_id") or game.get("session_id") or ""
        if not isinstance(sid, str) or not store.SESSION_ID_RE.fullmatch(sid) or sid in (".", ".."):
            sid = ""
        card = {}
        if sid and retention._ordinary(sessions / sid, True):
            card = _card(sessions / sid) or {}
        rows.append(
            dict(
                career=folder.name,
                session_id=sid,
                size=game.get("size") if isinstance(game.get("size"), list) else None,
                character_name=card.get("character_name")
                or info.get("character_name")
                or info.get("character"),
                build_id=game.get("build")
                or game.get("build_id")
                or last.get("build_id")
                or info.get("build_id"),
            )
        )
    return rows


def _alive(state: dict) -> bool:
    pid, started = state.get("pid"), state.get("pid_started")
    return (
        type(pid) is int
        and pid > 0
        and type(started) is int
        and procinfo.probe_process(pid) == ("alive", started)
    )


def _terminate(state: dict) -> None:
    if os.name == "nt":
        import _winapi

        # Pin the process object before checking creation time again.
        handle = _winapi.OpenProcess(0x1001, False, state["pid"])
        try:
            if _alive(state):
                _winapi.TerminateProcess(handle, 1)
        finally:
            _winapi.CloseHandle(handle)
    elif _alive(state):
        os.kill(state["pid"], signal.SIGTERM)


def _launch(root: Path):
    env = os.environ.copy()
    env["PYTHONPATH"] = os.pathsep.join(
        filter(None, [str(Path(__file__).resolve().parents[2]), env.get("PYTHONPATH")])
    )
    cmd = [sys.executable, "-m", "vibqa.live.twitch", "--root", str(root)]
    flags = [0]
    if os.name == "nt":
        # Keep the lightweight 30/60 Hz broadcaster above BelowNormal games and workers.
        base = subprocess.CREATE_NO_WINDOW | subprocess.NORMAL_PRIORITY_CLASS
        flags = [base | subprocess.CREATE_BREAKAWAY_FROM_JOB, base]
    with (root / "live_video" / "twitch.log").open("ab") as log:
        for flag in flags:
            try:
                return subprocess.Popen(
                    cmd,
                    stdin=subprocess.DEVNULL,
                    stdout=log,
                    stderr=subprocess.STDOUT,
                    creationflags=flag,
                    env=env,
                )
            except OSError:
                if flag == flags[-1]:
                    raise


def _public(auth: dict) -> dict:
    present = bool(auth.get("stream_key"))
    return dict(
        connected=present,
        has_stream_key=present,
        **{field: auth.get(field, "") for field in ("auth_mode", "login", "display_name", "client_id")},
    )


def _sanitize(state: dict, auth: dict) -> dict:
    def clean(value):
        if isinstance(value, str):
            for key in ("access_token", "refresh_token", "stream_key"):
                if auth.get(key):
                    value = value.replace(auth[key], "[redacted]")
            return re.sub(r"(?i)live_[\w-]+|bearer\s+\S+|rtmps?://\S+", "[redacted]", value)[:512]
        return value if isinstance(value, (int, float)) else None

    return {k: clean(state[k]) for k in _STATE if k in state}


def _twitch(path, *, form=None, headers=None, params=None):
    try:
        if form is not None:
            result = httpx.post("https://id.twitch.tv/oauth2/" + path, data=form, timeout=10)
        else:
            result = httpx.get(
                "https://api.twitch.tv/helix/" + path, headers=headers, params=params, timeout=10
            )
        data = result.json()
        if isinstance(data, dict):
            if result.status_code == 200:
                return data
            if path == "token" and result.status_code == 400:
                reason = data.get("message") or data.get("error")
                if reason in ("authorization_pending", "slow_down"):
                    return {"wait": reason}
                raise HTTPException(400, "Twitch authorization expired or was declined. Connect again.")
            if path == "device" and result.status_code == 400:
                raise HTTPException(400, "Check the Twitch public client ID.")
    except (ValueError, httpx.HTTPError):
        pass
    raise HTTPException(502, "Twitch could not complete authorization. Check the channel and try again.")


def _exchange(flow: dict) -> dict:
    tokens = _twitch(
        "token",
        form={
            "client_id": flow["client_id"],
            "device_code": flow["device_code"],
            "scopes": _SCOPE,
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        },
    )
    if "wait" in tokens:
        return tokens
    try:
        headers = {"Client-Id": flow["client_id"], "Authorization": "Bearer " + tokens["access_token"]}
        user = _twitch("users", headers=headers)["data"][0]
        key = _twitch("streams/key", headers=headers, params={"broadcaster_id": user["id"]})["data"][0][
            "stream_key"
        ]
        if not _KEY.fullmatch(key):
            raise ValueError
        return dict(
            auth_mode="oauth",
            client_id=flow["client_id"],
            access_token=tokens["access_token"],
            refresh_token=tokens.get("refresh_token", ""),
            expires_at=time.time() + int(tokens["expires_in"]),
            broadcaster_id=user["id"],
            login=user["login"],
            display_name=user["display_name"],
            stream_key=key,
        )
    except (KeyError, IndexError, TypeError, ValueError):
        raise HTTPException(502, "Twitch did not provide channel access and a stream key.") from None


async def _body(request: Request) -> dict:
    # FastAPI's standard validation errors echo the offending input, including bad keys.
    try:
        data = await request.json()
        if isinstance(data, dict):
            return data
    except ValueError:
        pass
    raise HTTPException(400, "Expected a JSON object.")


def register_twitch_routes(app: FastAPI, root: Path) -> None:
    base = "/api/settings/twitch"
    actions = APIRouter(prefix=base, dependencies=[Depends(_require_action)])
    sessions = root / "ai_sessions"
    live = root / "live_video"
    settings = live / "twitch_settings.json"
    state = live / "twitch_state.json"
    stop = live / "twitch_stop"
    vault = root / "secrets" / "twitch_auth.json"
    lock = threading.Lock()
    flow = {}
    child = None

    def config():
        try:
            return Settings.model_validate(_read(settings))
        except ValidationError:
            raise HTTPException(409, "Invalid Twitch settings on disk.") from None

    def status():
        raw = _read(state)
        running = _alive(raw)
        if not running and child is not None and child.poll() is None:
            raw = {"pid": child.pid, "pid_started": procinfo.probe_process(child.pid)[1], "state": "starting"}
            running = True
        elif not running:
            raw["state"] = "offline"
            if child is not None and child.poll() and not raw.get("last_error"):
                raw["last_error"] = "Broadcaster exited unexpectedly. Check live_video/twitch.log."
        # A previous channel's log may refer to credentials no longer in this vault.
        auth = _read(vault)
        if not auth:
            raw.pop("last_error", None)
        return dict(_sanitize(raw, auth), running=running)

    def require_idle():
        if status()["running"]:
            raise HTTPException(409, "Stop the broadcast before changing Twitch settings.")

    def check_career(name):
        if not name or name not in {row["career"] for row in _careers(sessions)}:
            raise HTTPException(400, "Choose an existing career.")

    @app.get(base)
    def overview(response: Response):
        response.headers["Cache-Control"] = "no-store"
        return dict(settings=config(), auth=_public(_read(vault)), careers=_careers(sessions), state=status())

    @actions.put("")
    def save(body: dict = Depends(_body)):
        with lock:
            cur_cfg = config()
            roll = body.pop("rollover_now", False)
            try:
                cfg = Settings.model_validate(cur_cfg.model_dump() | body)
            except ValidationError:
                raise HTTPException(
                    400, "Invalid broadcast settings. Check the layout, FPS and bitrate."
                ) from None
            if type(roll) is not bool:
                raise HTTPException(400, "Expected a rollover switch.")
            if status()["running"]:
                cur_dump = cur_cfg.model_dump()
                new_dump = cfg.model_dump()
                if any(cur_dump[f] != new_dump[f] for f in _STREAM_HEADER_FIELDS):
                    raise HTTPException(
                        409, "Stop the broadcast before changing FPS, bitrate, or resolution."
                    )
            if cfg.career or roll or cfg.enabled:
                check_career(cfg.career)
            cfg.game_width = 1440 if cfg.overlay_layout == "sidebar" else 1920
            _save(settings, cfg.model_dump())
            asked = None
            if roll:
                try:
                    asked = career.ask_handover(sessions, cfg.career)
                except (OSError, ValueError):
                    raise HTTPException(409, "Saved, but no running session could be rolled over.") from None
            return dict(settings=cfg, handover=asked)

    @actions.put("/key")
    def key(body: dict = Depends(_body)):
        value = body.get("stream_key")
        if not isinstance(value, str) or not _KEY.fullmatch(value.strip()):
            raise HTTPException(400, "Enter a Twitch stream key starting with live_.")
        auth = dict(
            auth_mode="stream_key",
            stream_key=value.strip(),
            client_id="",
            access_token="",
            refresh_token="",
            expires_at=None,
            broadcaster_id="",
            login="",
            display_name="",
        )
        with lock:
            require_idle()
            _save(vault, auth)
            flow.clear()
        return dict(auth=_public(auth))

    @actions.delete("/auth")
    def disconnect():
        with lock:
            require_idle()
            flow.clear()
            vault.unlink(missing_ok=True)
        return dict(auth=_public({}))

    @actions.post("/oauth/start")
    def start_oauth(response: Response, body: dict = Depends(_body)):
        client = body.get("client_id")
        if not isinstance(client, str) or not re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", client):
            raise HTTPException(400, "Enter a public Twitch client ID.")
        with lock:
            require_idle()
            result = _twitch("device", form={"client_id": client, "scopes": _SCOPE})
            try:
                uri = urlsplit(result["verification_uri"])
                if uri.scheme != "https" or uri.hostname not in ("www.twitch.tv", "twitch.tv"):
                    raise ValueError
                expires = int(result["expires_in"])
                interval = max(1, int(result["interval"]))
                code, device = result["user_code"], result["device_code"]
                if not code or not device or expires <= 0:
                    raise ValueError
            except (ValueError, KeyError, TypeError):
                raise HTTPException(502, "Invalid Twitch device response.") from None
            flow.update(
                client_id=client,
                device_code=device,
                expires=time.monotonic() + expires,
                interval=interval,
                next_poll=time.monotonic() + interval,
            )
            response.headers["Cache-Control"] = "no-store"
            return dict(verification_uri=uri.geturl(), user_code=code, expires_in=expires, interval=interval)

    @actions.post("/oauth/poll")
    def poll(response: Response):
        with lock:
            require_idle()
            if not flow or time.monotonic() >= flow["expires"]:
                flow.clear()
                raise HTTPException(410, "No active Twitch code. Connect again.")
            if time.monotonic() >= flow["next_poll"]:
                try:
                    auth = _exchange(flow)
                except HTTPException:
                    flow.clear()
                    raise
                if "wait" not in auth:
                    _save(vault, auth)
                    flow.clear()
                    return dict(auth=_public(auth))
                if auth["wait"] == "slow_down":
                    flow["interval"] += 5
                flow["next_poll"] = time.monotonic() + flow["interval"]
            response.status_code = 202
            return dict(pending=True, interval=flow["interval"])

    @actions.post("/stream")
    def stream(body: dict = Depends(_body)):
        nonlocal child
        on = body.get("on")
        if type(on) is not bool:
            raise HTTPException(400, "Expected a broadcast switch.")
        with lock:
            current = status()
            if on:
                cfg = config()
                if current["running"]:
                    return dict(state=current)
                check_career(cfg.career)
                if not _read(vault).get("stream_key"):
                    raise HTTPException(409, "Connect Twitch before broadcasting.")
                stop.unlink(missing_ok=True)
                _save(settings, cfg.model_dump() | {"enabled": True})
                try:
                    child = _launch(root)
                    if child.poll() is not None:
                        raise OSError
                except OSError:
                    _save(settings, cfg.model_dump() | {"enabled": False})
                    raise HTTPException(503, "Could not start the broadcaster.") from None
            else:
                if current["running"]:
                    stop.touch()
                    deadline = time.monotonic() + 2.5
                    while _alive(current) and time.monotonic() < deadline:
                        time.sleep(0.05)
                    if _alive(current):
                        try:
                            _terminate(current)
                        except OSError:
                            if _alive(current):
                                raise HTTPException(503, "Broadcaster did not stop.") from None
                # An invalid settings file must never prevent a stop request.
                _save(settings, _read(settings) | {"enabled": False})
            return dict(state=status())

    app.include_router(actions)
