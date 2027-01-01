"""Live video, recordings and their settings (vibqa.live) for the WebUI.

The server starts a session's streamer when somebody first watches or records, and passes its bytes to the
browser over a WebSocket. A WebSocket, because browsers allow only six ordinary connections per host and
the pages already hold event streams open.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from contextlib import suppress
from dataclasses import asdict
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.concurrency import run_in_threadpool
from starlette.types import Receive, Scope, Send

from vibqa.live import frames, settings
from vibqa.live import state as live_state
from vibqa.play import store
from vibqa.web.ai import _card, _local_file
from vibqa.web.ai_start import _require_action
from vibqa.web.folder_check import folder_call

_HEAD = struct.Struct("<IB")
_START_TIMEOUT_S = 15.0
_OLD_SHIM = "This run started before live video was available. New runs have it."


class VideoSettings(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    folder: str = Field(min_length=1, max_length=400)
    fps: int
    max_height: int


class RecordSwitch(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)

    on: bool


class Streamers:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.locks: dict[str, threading.Lock] = {}
        self.guard = threading.Lock()

    def ensure(self, sid: str, status: dict) -> dict:
        """The session's streamer, started if needed. Blocks for a moment: call it from a worker thread."""
        with self.guard:
            lock = self.locks.setdefault(sid, threading.Lock())
        with lock:
            entry = live_state.streamer(self.root, sid)
            if entry and entry.get("game_pid") == status.get("game_pid"):
                return entry
            pid = status.get("game_pid")
            if not frames.available(pid):
                raise HTTPException(409, _OLD_SHIM if store.owner_alive(status) else "This run has ended.")
            return self._start(sid, pid)

    def _start(self, sid: str, pid: int) -> dict:
        folder = self.root / "live_video"
        folder.mkdir(parents=True, exist_ok=True)
        args = [sys.executable, "-m", "vibqa.live.streamer", "--session", sid, "--pid", str(pid),
                "--root", str(self.root)]
        # Below the games' priority. Out of the server's job object, so that restarting the server does not
        # end a recording; not every job allows that.
        quiet, low, away = (getattr(subprocess, name, 0) for name in (
            "CREATE_NO_WINDOW", "BELOW_NORMAL_PRIORITY_CLASS", "CREATE_BREAKAWAY_FROM_JOB"))
        # A local WebUI export can run from a different tree than its working
        # directory. Launch the matching recorder instead of the installed copy.
        env = os.environ.copy()
        src = str(Path(__file__).resolve().parents[2])
        env["PYTHONPATH"] = os.pathsep.join(filter(None, (src, env.get("PYTHONPATH"))))
        with (folder / f"{sid}.log").open("wb") as log:
            for extra in (away, 0):
                try:
                    process = subprocess.Popen(
                        args, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=log,
                        creationflags=quiet | low | extra,
                    )
                    break
                except PermissionError:
                    if not extra:
                        raise
        timer = threading.Timer(_START_TIMEOUT_S, process.kill)
        timer.start()
        try:
            hello = json.loads(process.stdout.readline() or b"{}")
        except ValueError:
            hello = {}
        finally:
            timer.cancel()
            process.stdout.close()
        threading.Thread(target=process.wait, daemon=True).start()
        if "port" not in hello:
            detail = hello.get("error") or f"Live video did not start. See {folder / sid}.log"
            raise HTTPException(503, detail)
        return {**hello, "game_pid": pid}

    def ask(self, entry: dict, op: str) -> dict | None:
        try:
            with socket.create_connection(("127.0.0.1", entry["port"]), 5) as conn:
                conn.sendall(json.dumps({"token": entry["token"], "op": op}).encode() + b"\n")
                return json.loads(conn.makefile("rb").readline())
        except (OSError, ValueError) as exc:
            raise HTTPException(503, "Live video stopped answering. Try again.") from exc


class _RecordingResponse(FileResponse):
    """Stop reading the old range from the recording drive when the viewer seeks away."""

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        async def watch_disconnect() -> None:
            while (await receive())["type"] != "http.disconnect":
                pass
            transfer.cancel()

        async with asyncio.TaskGroup() as tasks:
            transfer = tasks.create_task(super().__call__(scope, receive, send))
            watcher = tasks.create_task(watch_disconnect())
            transfer.add_done_callback(lambda _: watcher.cancel())


def _saved_clips(root: Path) -> dict[str, dict]:
    """Only completed MP4s written by the recorder. No network I/O for the library."""
    clips = {}
    for row in live_state.recording_history(root):
        sid, raw = row.get("session_id"), row.get("path")
        if row.get("state") != "saved" or not isinstance(raw, str) or not isinstance(sid, str):
            continue
        if not store.SESSION_ID_RE.fullmatch(sid) or sid.startswith(("_", ".")):
            continue
        path = Path(raw)
        if not path.is_absolute() or ".." in path.parts or path.parent.name != sid:
            continue
        if re.fullmatch(re.escape(sid) + r"_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d(?:_\d+)?\.mp4", path.name):
            clips[path.name] = row
    return clips


def register_video_routes(app: FastAPI, artifacts_root: Path) -> None:
    root = artifacts_root
    sessions = (root / "ai_sessions").resolve()
    streamers = Streamers(root)

    def session(sid: str) -> dict:
        status = None
        if store.SESSION_ID_RE.fullmatch(sid) and not sid.startswith(("_", ".")):
            status = store.current_status(sessions / sid)
        if not isinstance(status, dict):
            raise HTTPException(404, "Session not found")
        if not store.is_active(sessions / sid, status):
            raise HTTPException(409, "This run has ended.")
        return status

    @app.get("/api/ai/recordings")
    def recordings() -> dict:
        clips = _saved_clips(root)
        items = []
        cards = {}
        for name, row in reversed(clips.items()):
            sid = row["session_id"]
            if sid not in cards:
                cards[sid] = _card(sessions / sid) or {}
            card = cards[sid]
            items.append({
                "id": name, "session_id": sid, "started_at": row.get("started_at"),
                "seconds": row.get("seconds"), "bytes": row.get("bytes"),
                "character": card.get("character_name"), "label": card.get("label"),
                "build": card.get("build_id"), "frame": card.get("frame"),
            })
        return {"recordings": items}

    @app.api_route("/api/ai/recordings/{clip}", methods=["GET", "HEAD"])
    def playback(clip: str, request: Request) -> FileResponse:
        row = _saved_clips(root).get(clip)
        if not row:
            raise HTTPException(404, "Unknown recording")
        # Resolve the folder on this host, including a mapped share in another
        # logon. Only the journal provides the path, even after a settings change.
        path = Path(row["path"])
        try:
            folder = path.parent.parent
            if sys.platform == "win32":
                folder = settings.resolve_folder(str(folder))
            source = _local_file(folder, row["session_id"], path.name)
            info = source.stat() if source else None
        except (OSError, ValueError):
            raise HTTPException(404, "Recording unavailable") from None
        if not source or not info or not info.st_size:
            raise HTTPException(404, "Recording unavailable")
        if "," in request.headers.get("range", ""):
            raise HTTPException(416, "Request one range at a time")
        return _RecordingResponse(
            source, media_type="video/mp4", filename=clip, content_disposition_type="inline",
            stat_result=info, headers={"Content-Encoding": "identity", "X-Content-Type-Options": "nosniff"},
        )

    @app.get("/api/settings/video")
    def get_settings() -> dict:
        return {**asdict(settings.load(root)), "fps_choices": settings.FPS_CHOICES,
                "height_choices": settings.HEIGHT_CHOICES}

    @app.get("/api/settings/video/folder")
    def get_folder() -> dict:
        return folder_call(settings.folder_status, settings.load(root).folder)

    @app.put("/api/settings/video")
    def put_settings(request: Request, body: VideoSettings) -> dict:
        _require_action(request)
        if body.fps not in settings.FPS_CHOICES or body.max_height not in settings.HEIGHT_CHOICES:
            raise HTTPException(422, "Unknown frame rate or size.")
        status = folder_call(settings.prepare_folder, body.folder)
        if not status["ok"]:
            raise HTTPException(422, str(status["message"]))
        settings.save(root, settings.LiveSettings(body.folder.strip().strip('"'), body.fps, body.max_height))
        return status

    @app.post("/api/ai/sessions/{sid}/recording")
    def record(request: Request, sid: str, body: RecordSwitch) -> dict:
        _require_action(request)
        status = session(sid)
        if not body.on:
            entry = live_state.streamer(root, sid)
            return {"recording": streamers.ask(entry, "stop") if entry else None}
        ready = folder_call(settings.prepare_folder, settings.load(root).folder)
        if not ready["ok"]:
            raise HTTPException(409, f"{ready['message']} Change the recording folder in Settings.")
        return {"recording": streamers.ask(streamers.ensure(sid, status), "record")}

    @app.post("/api/ai/sessions/{sid}/video")
    def prepare(request: Request, sid: str) -> dict:
        """The pointer is on the button: start the streamer before the click. Unused, it leaves."""
        _require_action(request)
        streamers.ensure(sid, session(sid))
        return {"ready": True}

    @app.websocket("/api/ai/sessions/{sid}/video")
    async def video(socket_: WebSocket, sid: str) -> None:
        await socket_.accept()
        writer = None
        try:
            status = await run_in_threadpool(session, sid)
            entry = await run_in_threadpool(streamers.ensure, sid, status)
            reader, writer = await asyncio.open_connection("127.0.0.1", entry["port"], limit=1 << 21)
            writer.write(json.dumps({"token": entry["token"], "op": "watch"}).encode() + b"\n")
            gone = asyncio.ensure_future(_commands(socket_, writer))
            relay = asyncio.ensure_future(_relay(reader, socket_))
            await asyncio.wait((gone, relay), return_when=asyncio.FIRST_COMPLETED)
            for task in (gone, relay):
                task.cancel()
            await asyncio.gather(gone, relay, return_exceptions=True)
        except HTTPException as exc:
            with suppress(RuntimeError, WebSocketDisconnect):
                await socket_.send_text(json.dumps({"type": "unavailable", "message": exc.detail}))
        except OSError:
            pass  # the streamer left between the look-up and the connection: the page connects again
        finally:
            if writer is not None:
                writer.close()
            with suppress(RuntimeError, WebSocketDisconnect):
                await socket_.close()


async def _commands(socket_: WebSocket, writer: asyncio.StreamWriter) -> None:
    """The page turns the sound on and off. Ends when the page leaves."""
    with suppress(OSError, RuntimeError, WebSocketDisconnect):
        while True:
            try:
                on = json.loads(await socket_.receive_text()).get("sound") is True
            except (ValueError, KeyError, AttributeError):
                continue
            writer.write(json.dumps({"sound": on}).encode() + b"\n")


async def _relay(reader: asyncio.StreamReader, socket_: WebSocket) -> None:
    metrics = getattr(socket_.app.state, "webui_metrics", None)
    if metrics:
        metrics.viewer(1)
    failed = False
    try:
        while True:
            size, kind = _HEAD.unpack(await reader.readexactly(_HEAD.size))
            data = await reader.readexactly(size)
            started = time.perf_counter()
            if kind == ord("J"):
                await socket_.send_text(data.decode())
            else:
                await socket_.send_bytes(bytes((kind,)) + data)
            if metrics:
                metrics.sent(kind, (time.perf_counter() - started) * 1000)
    except WebSocketDisconnect:
        pass
    except asyncio.IncompleteReadError as exc:
        failed = bool(exc.partial)
    except (OSError, RuntimeError, UnicodeError):
        failed = True
    finally:
        if metrics:
            metrics.viewer(-1, error=failed)
