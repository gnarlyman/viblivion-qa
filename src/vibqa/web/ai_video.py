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
from collections.abc import Awaitable
from concurrent.futures import Future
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
_START_BACKOFF_S = 2.5
_RELAY_TIMEOUT_S = 15.0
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
        self.guard = threading.Lock()
        self.inflight: dict[tuple[str, int | None], Future[dict]] = {}
        self.failures: dict[tuple[str, int | None], tuple[float, HTTPException]] = {}

    def _begin(self, sid: str, status: dict) -> tuple[dict | None, Future[dict] | None, bool]:
        pid = status.get("game_pid")
        key = (sid, pid)
        with self.guard:
            entry = live_state.streamer(self.root, sid)
            if entry and entry.get("game_pid") == pid:
                self.failures.pop(key, None)
                return entry, None, False
            if fail := self.failures.get(key):
                until, exc = fail
                if time.monotonic() < until:
                    raise exc
                self.failures.pop(key, None)
            if fut := self.inflight.get(key):
                return None, fut, False
            fut = Future()
            self.inflight[key] = fut
            return None, fut, True

    def _run_ensure(self, sid: str, status: dict, fut: Future[dict]) -> None:
        pid = status.get("game_pid")
        key = (sid, pid)
        try:
            if not frames.available(pid):
                raise HTTPException(409, _OLD_SHIM if store.owner_alive(status) else "This run has ended.")
            entry = self._start(sid, pid)
        except BaseException as exc:
            with self.guard:
                if isinstance(exc, HTTPException) and exc.status_code == 503:
                    self.failures[key] = (time.monotonic() + _START_BACKOFF_S, exc)
                self.inflight.pop(key, None)
            fut.set_exception(exc)
        else:
            with self.guard:
                self.failures.pop(key, None)
                self.inflight.pop(key, None)
            fut.set_result(entry)

    def ensure(self, sid: str, status: dict) -> dict:
        """The session's streamer, started once per (sid, pid) across concurrent callers."""
        entry, fut, owner = self._begin(sid, status)
        if entry is not None:
            return entry
        assert fut is not None
        if owner:
            self._run_ensure(sid, status, fut)
        return fut.result()

    def ensure_async(self, sid: str, status: dict) -> Awaitable[dict]:
        """Share one startup future without parking multiple AnyIO worker threads."""
        entry, fut, owner = self._begin(sid, status)
        if entry is not None:
            ready: asyncio.Future[dict] = asyncio.get_running_loop().create_future()
            ready.set_result(entry)
            return ready
        assert fut is not None
        if owner:
            threading.Thread(
                target=self._run_ensure,
                args=(sid, status, fut),
                name=f"video-start-{sid}",
                daemon=True,
            ).start()
        return asyncio.wrap_future(fut)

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
            entry = await streamers.ensure_async(sid, status)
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
            head = await asyncio.wait_for(reader.readexactly(_HEAD.size), _RELAY_TIMEOUT_S)
            size, kind = _HEAD.unpack(head)
            data = await asyncio.wait_for(reader.readexactly(size), _RELAY_TIMEOUT_S)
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
    except (OSError, RuntimeError, TimeoutError, UnicodeError):
        failed = True
    finally:
        if metrics:
            metrics.viewer(-1, error=failed)
