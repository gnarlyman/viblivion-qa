"""One process per watched game: `python -m vibqa.live.streamer --session S --pid P --root <artifacts>`.

It asks the shim for frames only while somebody watches or a recording runs, encodes each frame once and
serves viewers over a loopback socket (the WebUI's server relays it). It outlives a restart of that
server, so a recording does too, and ends itself soon after the last viewer or with the game.

Protocol: the client sends one JSON line {"token", "op"}. "watch" then receives messages of
`u32 length, u8 kind, payload` (little endian): "J" JSON, "I" init segment, "F" a frame's fragment behind
`u8 key, f64 capture time in unix ms`, "S" sound (48 kHz stereo, 16 bit) behind the same f64. A watcher gets
sound after it sends the line {"sound": true}. Other ops answer with one JSON line.
"""

from __future__ import annotations

import argparse
import asyncio
import hmac
import json
import os
import secrets
import struct
import sys
import threading
import time
from collections import deque
from contextlib import suppress
from pathlib import Path

from vibqa.live import fmp4, settings
from vibqa.live.encoder import Encoder
from vibqa.live.frames import FrameSource, SoundSource, SourceUnavailable, qpc
from vibqa.live.recorder import Recorder
from vibqa.live.sound import SoundFeed
from vibqa.net import keep_listening, no_delay
from vibqa.procinfo import probe_process

LINGER_S = 20.0  # keep the encoder warm after the last viewer: coming back is instant
REPEAT_S = 0.06  # a paused game shows its last picture again at this pace, so players never run dry
HELD_S = 0.8  # no new picture for this long: the game waits for the model
PACE_S = 0.4  # over this much play the speed of the game is measured
STEP_S = 0.05  # pictures further apart: the game stopped in between
GAME_FPS = 60
SOUND_WAIT_S = 0.02  # the game makes sound every frame
VIEWER_BACKLOG = 45  # frames a slow viewer may fall behind before it skips to the next key frame
_HEAD = struct.Struct("<IB")
_FRAME = struct.Struct("<Bd")
_SOUND = struct.Struct("<d")


def message(kind: str, payload: bytes) -> bytes:
    return _HEAD.pack(len(payload), ord(kind)) + payload


def json_message(body: dict) -> bytes:
    return message("J", json.dumps(body, separators=(",", ":")).encode())


class Viewer:
    def __init__(self) -> None:
        self.items: deque[bytes] = deque()
        self.ready = asyncio.Event()
        self.skipping = True  # until the first key frame
        self.sound = False
        self.closed = False

    def push(self, data: bytes) -> None:
        self.items.append(data)
        self.ready.set()


class Streamer:
    def __init__(self, session_id: str, pid: int, root: Path) -> None:
        self.session_id, self.root = session_id, root
        self.source = FrameSource(pid)
        try:
            self.sound: SoundFeed | None = SoundFeed(SoundSource(pid))
        except SourceUnavailable:  # a shim from before live sound
            self.sound = None
        self.listening = False  # some viewer wants sound
        self.settings = settings.load(root)
        self.token = secrets.token_hex(16)
        self.port = 0
        self.loop: asyncio.AbstractEventLoop
        self.viewers: set[Viewer] = set()
        self.recorder: Recorder | None = None
        self.unsaved: list[Recorder] = []  # a new resolution starts a new file while the last one finishes
        self.encoder: Encoder | None = None
        self.header: list[bytes] = []
        self.want_key = False
        self.error = ""
        self.game = {"type": "game", "held": False, "speed": 1}
        self.done: asyncio.Event
        self.wake = threading.Event()
        self.idle_since = time.monotonic()
        self.registry = root / "live_video" / f"{session_id}.json"
        self.journal = root / "live_video" / "recordings.jsonl"

    # ---- state other processes read ----

    def recording(self) -> dict | None:
        return self.recorder.info() if self.recorder else None

    def register(self) -> None:
        rec = self.recording()
        body = {
            "session_id": self.session_id, "pid": os.getpid(), "pid_started": probe_process(os.getpid())[1],
            "game_pid": self.source.pid, "port": self.port, "token": self.token, "recording": rec,
        }
        tmp = self.registry.with_suffix(".tmp")
        tmp.write_text(json.dumps(body), encoding="utf-8")
        for _ in range(20):
            try:
                os.replace(tmp, self.registry)
                return
            except PermissionError:  # a reader has it open
                time.sleep(0.01)

    def recorder_changed(self, rec: Recorder) -> None:
        """From the recorder's thread."""
        self.loop.call_soon_threadsafe(self._recorder_changed, rec)

    def _recorder_changed(self, rec: Recorder) -> None:
        if rec in self.unsaved and rec.state in ("saved", "error"):
            self.unsaved.remove(rec)
            with self.journal.open("a", encoding="utf-8") as fh:
                fh.write(json.dumps({"session_id": self.session_id, **rec.info()}) + "\n")
            if self.recorder is rec:
                self.recorder = None
                self.idle_since = time.monotonic()
                self.register()
                self.broadcast(json_message({"type": "recording", "recording": rec.info()}))
                return
        self.register()
        self.broadcast_status()

    def broadcast_status(self) -> None:
        self.broadcast(json_message({"type": "recording", "recording": self.recording()}))

    # ---- frames: encoder thread -> loop -> viewers ----

    def active(self) -> bool:
        return bool(self.viewers) or self.recorder is not None

    def capture(self) -> None:
        """Encoder thread."""
        try:
            self._capture()
        except Exception as exc:  # noqa: BLE001 - tell the viewers instead of freezing
            print(f"capture failed: {exc!r}", file=sys.stderr, flush=True)
            self.error = str(exc)
        self.loop.call_soon_threadsafe(self.done.set)

    def _capture(self) -> None:
        src, cfg = self.source, self.settings
        ticks = fmp4.TIMESCALE / src.qpc_freq
        seen = sequence = 0
        clock: int | None = None  # QPC of the newest frame, in stream ticks
        position = 0  # where the next frame starts
        next_record_key = 0
        asked = shown = 0.0
        hearing = False
        moved = time.monotonic()
        last, played, frames, speed = None, 0.0, 0, 1  # the picture before, and what was counted since

        while src.running():
            sound = self.sound if self.listening or self.recorder else None
            if hearing and not sound:
                self.sound.release()
            hearing = sound is not None
            if not self.active():
                if asked:
                    src.release()
                    asked, clock = 0.0, None
                moved, last = time.monotonic(), None
                self.wake.wait(0.5)
                self.wake.clear()
                continue
            now = time.monotonic()
            if now - asked > 0.4:
                src.request(cfg.fps, cfg.max_height)
                asked = now
            if sound:
                sound.source.request()
            fresh = src.wait(SOUND_WAIT_S if sound else REPEAT_S)
            if src.failed():
                raise RuntimeError("The game could not copy its frames. See the session's shim.log.")
            if sound and clock is not None and (heard := sound.poll(qpc())):
                self.hear(*heard, position + int(heard[1] * ticks) - clock)
            frame = src.latest(seen) if fresh else None
            if frame:
                if self.encoder is None or self.encoder.source != (frame.width, frame.height, frame.format):
                    self._start_encoder(frame)
                self.encoder.load(frame)
                if not src.intact(frame):
                    continue  # overwritten while copying: the next one is already there
                seen, stamp = frame.seq, frame.qpc
                if last and (step := (stamp - last.qpc) / src.qpc_freq) < STEP_S:
                    played, frames = played + step, frames + frame.presents - last.presents
                    if played >= PACE_S:
                        now_speed = max(1, round(frames / played / GAME_FPS))
                        if now_speed == speed:  # twice: a loading screen draws fast for a moment
                            self.tell(speed=speed)
                        speed, played, frames = now_speed, 0.0, 0
                last, moved = frame, time.monotonic()
                if self.game["held"]:
                    self.tell(held=False)
            elif self.encoder is None or time.monotonic() - shown < REPEAT_S:
                continue
            else:
                stamp = qpc()
            shown = time.monotonic()
            if shown - moved > HELD_S:
                self.tell(held=True)
            # A frame starts where the one before ended and lasts as long as the game took to make it. The
            # stream has no gaps, whatever the frame rate does.
            tick = int(stamp * ticks)
            duration = fmp4.TIMESCALE // cfg.fps if clock is None else max(90, tick - clock)
            clock = tick if clock is None else max(clock + 90, tick)
            key, self.want_key = self.want_key, False
            # Bound seek distance by elapsed video time, even when a held game
            # sends fewer frames than the encoder's nominal frame rate.
            recording = self.recorder
            if recording and recording.active and position >= next_record_key:
                key = True
            out = self.encoder.encode(position, key)
            if out is None:
                continue
            data, is_key = out
            if is_key:
                next_record_key = position + fmp4.TIMESCALE
            sequence += 1
            body = fmp4.fragment(sequence, position, duration, data, is_key)
            age_ms = (qpc() - stamp) * 1000 / src.qpc_freq
            if recording:
                recording.put(data, position, duration, is_key)
            position += duration
            packed = message("F", _FRAME.pack(is_key, time.time() * 1000 - age_ms) + body)
            self.loop.call_soon_threadsafe(self.deliver, packed, is_key)

    def tell(self, **state: object) -> None:
        """Why the picture stands still or runs fast."""
        if self.game | state != self.game:
            self.game = self.game | state
            self.loop.call_soon_threadsafe(self.broadcast, json_message(self.game))

    def hear(self, pcm, made: int, position: int) -> None:
        """Sound whose end was made at QPC `made`, which is `position` in the stream."""
        if self.recorder:
            # The picture made at that time is shown until `position`, so the sound belongs a frame earlier.
            self.recorder.put_sound(pcm, position - fmp4.TIMESCALE // self.settings.fps)
        if self.listening:
            age_ms = (qpc() - made) * 1000 / self.source.qpc_freq
            packed = message("S", _SOUND.pack(time.time() * 1000 - age_ms) + pcm.tobytes())
            self.loop.call_soon_threadsafe(self.deliver_sound, packed)

    def _start_encoder(self, frame) -> None:
        self.encoder = enc = Encoder(frame, self.settings.fps)
        self.want_key = True
        header = [
            json_message({"type": "init", "codec": enc.codec, "width": enc.width, "height": enc.height,
                          "fps": self.settings.fps, "encoder": enc.name, "sound": self.sound is not None}),
            message("I", enc.init),
        ]
        self.loop.call_soon_threadsafe(self._new_header, header, enc.init)

    def _new_header(self, header: list[bytes], init: bytes) -> None:
        self.header = header
        for viewer in self.viewers:
            viewer.items.clear()
            viewer.skipping = True
            for part in header:
                viewer.push(part)
        rec = self.recorder
        if rec and rec.init and rec.init != init:  # another resolution needs another file
            rec.stop()
            self.recorder = None
            self.start_recording()
        elif rec and not rec.init:
            rec.init = init
            rec.start()

    def deliver(self, packed: bytes, key: bool) -> None:
        for viewer in self.viewers:
            if len(viewer.items) > VIEWER_BACKLOG * (3 if viewer.sound else 1):
                viewer.items.clear()
                viewer.skipping = True
                self.want_key = True
            if viewer.skipping and not key:
                continue
            viewer.skipping = False
            viewer.push(packed)

    def deliver_sound(self, packed: bytes) -> None:
        for viewer in self.viewers:
            if viewer.sound and not viewer.skipping:
                viewer.push(packed)

    def broadcast(self, packed: bytes) -> None:
        for viewer in self.viewers:
            viewer.push(packed)

    # ---- requests ----

    def start_recording(self) -> dict:
        if self.recorder is None:
            folder = settings.load(self.root).folder
            self.recorder = Recorder(folder, self.session_id, self.encoder.init if self.encoder else b"",
                                     self.recorder_changed, sound=self.sound is not None)
            self.unsaved.append(self.recorder)
            if self.encoder:
                self.recorder.start()
            self.want_key = True
            self.wake.set()
            self.broadcast_status()
        return self.recorder.info()

    def stop_recording(self) -> dict | None:
        rec = self.recorder
        if rec is None:
            return None
        rec.stop()
        if not rec.is_alive() and not rec.init:  # no picture ever came
            self.recorder = None
            self.unsaved.remove(rec)
        return rec.info()

    def status(self) -> dict:
        return {
            "viewers": len(self.viewers), "recording": self.recording(), "stats": self.source.stats(),
            "sound": self.sound.source.stats() if self.sound else None,
            "encoder": self.encoder.name if self.encoder else None,
        }

    async def handle(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        no_delay(writer)
        try:
            request = json.loads(await asyncio.wait_for(reader.readline(), 5))
            if not hmac.compare_digest(str(request.get("token")), self.token):
                return
            op = request.get("op")
            if op == "watch":
                await self.watch(reader, writer)
                return
            answer = {
                "record": self.start_recording, "stop": self.stop_recording, "status": self.status,
            }[op]()
            writer.write(json.dumps(answer).encode() + b"\n")
            await writer.drain()
        except (OSError, ValueError, KeyError, AttributeError, TimeoutError):
            pass
        finally:
            writer.close()

    async def watch(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        viewer = Viewer()
        for part in self.header:
            viewer.push(part)
        viewer.push(json_message({"type": "recording", "recording": self.recording()}))
        viewer.push(json_message(self.game))
        self.viewers.add(viewer)
        self.want_key = True
        self.wake.set()
        gone = asyncio.ensure_future(self._commands(reader, viewer))
        gone.add_done_callback(lambda _: viewer.ready.set())
        try:
            while not gone.done():
                await viewer.ready.wait()
                viewer.ready.clear()
                while viewer.items:
                    writer.write(viewer.items.popleft())
                    await writer.drain()
                if viewer.closed:
                    break
        finally:
            gone.cancel()
            self.viewers.discard(viewer)
            self._count_listeners()
            self.idle_since = time.monotonic()

    async def _commands(self, reader: asyncio.StreamReader, viewer: Viewer) -> None:
        """What a watcher sends, until it leaves."""
        with suppress(OSError, ValueError, AttributeError):
            while line := await reader.readline():
                viewer.sound = json.loads(line).get("sound") is True
                self._count_listeners()

    def _count_listeners(self) -> None:
        self.listening = self.sound is not None and any(v.sound for v in self.viewers)

    async def run(self) -> None:
        self.loop = asyncio.get_running_loop()
        keep_listening(self.loop)
        self.done = asyncio.Event()
        server = await asyncio.start_server(self.handle, "127.0.0.1", 0)
        self.port = server.sockets[0].getsockname()[1]
        self.registry.parent.mkdir(parents=True, exist_ok=True)
        self.register()
        print(json.dumps({"port": self.port, "token": self.token}), flush=True)
        thread = threading.Thread(target=self.capture, name="capture", daemon=True)
        thread.start()
        try:
            last = 0.0
            while not self.done.is_set():
                try:
                    await asyncio.wait_for(self.done.wait(), 1.0)
                except TimeoutError:
                    pass
                if self.recorder and self.viewers:
                    self.broadcast_status()
                if self.recorder and time.monotonic() - last > 5:
                    last = time.monotonic()
                    self.register()
                if not self.active() and time.monotonic() - self.idle_since > LINGER_S:
                    break
            self.stop_recording()  # the game ended: finish the file
            for rec in list(self.unsaved):
                await asyncio.to_thread(rec.join, 60)
                if rec.is_alive() and rec.capture_closed:
                    # Long NAS recordings can outlast the capture shutdown grace
                    # period. Allow 5 MiB/s for the remux, then list the intact
                    # original even if the share stopped answering.
                    await asyncio.to_thread(rec.join, rec.bytes / (5 * 1024**2))
                    if rec.is_alive() and rec.state == "finishing":
                        rec.state = "saved"
                        self._recorder_changed(rec)
            await asyncio.sleep(0)
            for viewer in self.viewers:
                viewer.push(json_message({"type": "ended", "error": self.error}))
                viewer.closed = True
            await asyncio.sleep(0.2)
        finally:
            server.close()
            print(json.dumps(self.status()), file=sys.stderr, flush=True)
            self.registry.unlink(missing_ok=True)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Live video of one AI play session (started by the WebUI)")
    ap.add_argument("--session", required=True)
    ap.add_argument("--pid", type=int, required=True)
    ap.add_argument("--root", type=Path, required=True)
    args = ap.parse_args(argv)
    try:
        streamer = Streamer(args.session, args.pid, args.root)
    except SourceUnavailable as exc:
        print(json.dumps({"error": str(exc)}), flush=True)
        return 1
    asyncio.run(streamer.run())
    return 0


if __name__ == "__main__":
    sys.exit(main())
