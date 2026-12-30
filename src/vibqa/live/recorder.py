"""Write the live stream's packets, and the sound, to an MP4 file, on a thread of its own.

The file may be on a NAS. A slow or lost share only fills this queue: the game, the encoder and the
viewers never wait for it. The file is written in fragments, so it plays even if this process is killed,
then remuxed for fast browser playback after it is closed.
"""

from __future__ import annotations

import io
import queue
import sys
import tempfile
import threading
import time
from collections.abc import Callable
from datetime import datetime
from fractions import Fraction
from pathlib import Path

import av
import numpy as np

from vibqa.live import settings
from vibqa.live.fmp4 import TIMESCALE, sample
from vibqa.live.frames import SOUND_RATE
from vibqa.live.sound import SoundTrack

QUEUE_BYTES = 96 * 1024 * 1024
FLUSH_S = 5.0
AAC_BLOCK = 1024


def faststart(path: Path) -> None:
    """Interleave the saved tracks and put their index first, without decoding packets.

    Keep the recoverable capture until the new MP4 is closed and verified. The
    muxer needs a real file name for its second pass. A sibling also allows an
    atomic replace on a network share.
    """
    with tempfile.NamedTemporaryFile(dir=path.parent, suffix=".tmp", delete=False) as tmp:
        target = Path(tmp.name)
    try:
        with av.open(str(path)) as source, av.open(
            str(target), "w", format="mp4", options={"movflags": "+faststart"}
        ) as output:
            tracks = [output.add_stream_from_template(stream) for stream in source.streams]
            expected = [(s.type, s.frames) for s in source.streams]
            for packet in source.demux():
                if packet.dts is not None:
                    packet.stream = tracks[packet.stream.index]
                    output.mux(packet)
        with av.open(str(target)) as check:
            if not check.streams.video or [(s.type, s.frames) for s in check.streams] != expected:
                raise ValueError("Incomplete fast-start MP4")
        target.replace(path)
    finally:
        target.unlink(missing_ok=True)


class Recorder(threading.Thread):
    def __init__(self, folder: str, session_id: str, init: bytes,
                 changed: Callable[[Recorder], None], sound: bool = False) -> None:
        """`init` is the stream's init segment: it describes the video to the muxer."""
        super().__init__(name="recorder", daemon=True)
        self.folder, self.session_id, self.init, self.changed = folder, session_id, init, changed
        self.sound = sound
        self.started_at = datetime.now().astimezone().isoformat(timespec="seconds")
        self.path = ""
        self.state = "starting"  # starting | recording | finishing | saved | error
        self.error = ""
        self.seconds = 0.0
        self.bytes = 0
        self.capture_closed = False
        self._items: queue.Queue[tuple[bytes, int, int, bool] | tuple[np.ndarray, int] | None] = queue.Queue()
        self._queued = 0
        self._lock = threading.Lock()
        self._origin: int | None = None

    def info(self) -> dict[str, object]:
        return {
            "state": self.state, "path": self.path, "error": self.error, "started_at": self.started_at,
            "seconds": round(self.seconds, 1), "bytes": self.bytes,
        }

    @property
    def active(self) -> bool:
        return self.state in ("starting", "recording")

    def put(self, data: bytes, start: int, duration: int, key: bool) -> None:
        if not self.active or (self._origin is None and not key):
            return
        if self._origin is None:
            self._origin = start
        self._enqueue((data, start - self._origin, duration, key), len(data))

    def put_sound(self, pcm: np.ndarray, end: int) -> None:
        """Samples that end at `end`, on the same clock as the frames."""
        if self.active and self.sound and self._origin is not None:
            self._enqueue((pcm, end - self._origin), pcm.nbytes)

    def _enqueue(self, item: tuple, size: int) -> None:
        with self._lock:
            self._queued += size
            behind = self._queued > QUEUE_BYTES
        if behind:
            self._fail("The recording folder is too slow or stopped answering.")
            return
        self._items.put(item)

    def stop(self) -> None:
        if self.active:
            self.state = "finishing"
        self._items.put(None)

    def _fail(self, message: str) -> None:
        self.state, self.error = "error", message
        self._items.put(None)
        self.changed(self)

    def run(self) -> None:
        try:
            self._write()
            if self.state != "error":
                self.state = "saved"
        except Exception as exc:  # noqa: BLE001 - a lost share must not end the live view
            if not self.error:
                self.error = str(getattr(exc, "strerror", "") or exc)
            self.state = "error"
        self.changed(self)

    def _write(self) -> None:
        folder = settings.resolve_folder(self.folder)
        path = settings.recording_path(folder, self.session_id, datetime.now().strftime("%Y-%m-%d_%H-%M-%S"))
        path.parent.mkdir(parents=True, exist_ok=True)
        self.path = str(path)
        with path.open("x+b", buffering=1 << 20) as fh:
            options = {"movflags": "+hybrid_fragmented+frag_keyframe",
                       "video_track_timescale": str(TIMESCALE)}
            with av.open(io.BytesIO(self.init), format="mp4") as template, av.open(
                fh, "w", format="mp4", options=options
            ) as out:
                track = out.add_stream_from_template(template.streams.video[0])
                sound = SoundWriter(out) if self.sound else None
                if self.state == "starting":
                    self.state = "recording"
                self.changed(self)
                flushed = 0.0  # the first fragment goes out at once
                while (item := self._items.get()) is not None:
                    if len(item) == 2:
                        pcm, end = item
                        with self._lock:
                            self._queued -= pcm.nbytes
                        sound.put(pcm, end)
                        continue
                    data, start, duration, key = item
                    with self._lock:
                        self._queued -= len(data)
                    if sound:
                        sound.keep_up(start)
                    packet = av.Packet(sample(data))  # the muxer does not convert it
                    packet.stream, packet.time_base = track, Fraction(1, TIMESCALE)
                    packet.pts = packet.dts = start
                    packet.duration, packet.is_keyframe = duration, key
                    out.mux(packet)
                    self.seconds = (start + duration) / TIMESCALE
                    self.bytes = max(self.bytes, fh.tell())
                    if time.monotonic() - flushed > FLUSH_S:
                        fh.flush()
                        flushed = time.monotonic()
                if sound:
                    sound.finish(int(self.seconds * TIMESCALE))
        self.bytes = path.stat().st_size
        if self.state != "error" and self.seconds:
            self.capture_closed = True
            try:
                faststart(path)
                self.bytes = path.stat().st_size
            except (OSError, ValueError, av.error.FFmpegError) as exc:
                # A full drive or a busy file must not hide a successful capture.
                print(f"Keeping original recording {path.name}: {exc}", file=sys.stderr, flush=True)


class SoundWriter:
    """The recording's sound track. AAC, which every player opens."""

    def __init__(self, out: av.container.OutputContainer) -> None:
        self._out = out
        self._stream = out.add_stream("aac", rate=SOUND_RATE, layout="stereo")
        self._stream.codec_context.bit_rate = 160_000
        self._track = SoundTrack(AAC_BLOCK)
        self._pts = 0

    def put(self, pcm: np.ndarray, end: int) -> None:
        self._track.put(pcm, end * SOUND_RATE // TIMESCALE)
        self._write()

    def keep_up(self, start: int) -> None:
        """The muxer holds frames back until there is sound for them too: a held game makes none."""
        self._track.fill((start - TIMESCALE) * SOUND_RATE // TIMESCALE)
        self._write()

    def finish(self, end: int) -> None:
        self._track.fill(end * SOUND_RATE // TIMESCALE)
        self._write(final=True)
        for packet in self._stream.encode(None):
            self._out.mux(packet)

    def _write(self, final: bool = False) -> None:
        for block in self._track.blocks(final):
            planes = np.ascontiguousarray(block.T.astype(np.float32) / 32768)
            frame = av.AudioFrame.from_ndarray(planes, format="fltp", layout="stereo")
            frame.sample_rate, frame.pts, frame.time_base = SOUND_RATE, self._pts, Fraction(1, SOUND_RATE)
            self._pts += AAC_BLOCK
            for packet in self._stream.encode(frame):
                self._out.mux(packet)
