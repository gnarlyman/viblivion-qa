"""Turn evidence from the shim's shared live video, without taking the WebUI reader lock."""

from __future__ import annotations

import time
from collections import deque
from io import BytesIO

from vibqa.rt_play.shm_bridge import LiveVideoTap


class TurnVideo:
    """Keep only the last JPEGs and non-blocking bounded WebP conversions."""

    def __init__(self, capacity: int, *, max_pending: int = 8):
        self.tap = None
        self.recent = deque(maxlen=capacity)
        self.max_pending = max(1, int(max_pending))
        self._inflight = deque()
        self._manual_pending = None
        self.saved = 0
        self.misses = 0

    @property
    def pending(self):
        if self._manual_pending is not None:
            return self._manual_pending
        return self._inflight[0] if self._inflight else None

    @pending.setter
    def pending(self, value):
        self._manual_pending = value
        if value is None:
            self._inflight.clear()

    def _reap_done(self) -> None:
        if self._manual_pending is not None and self._manual_pending.done():
            self.saved += bool(self._manual_pending.result())
            self._manual_pending = None
        while self._inflight and self._inflight[0].done():
            self.saved += bool(self._inflight.popleft().result())

    def attach(self, pid: int):
        self.detach()
        self.tap = LiveVideoTap(pid)
        self.keep_alive()

    def detach(self):
        if self.tap is not None:
            self.tap.close()
            self.tap = None

    def keep_alive(self):
        if self.tap is not None:
            self.tap.keep_alive(seconds=3)

    def capture(self, name, frames, encode, pool=None):
        """Sample now without ever blocking gameplay on an in-flight WebP encode."""
        if pool is not None:
            self._reap_done()
            if self._manual_pending is not None or len(self._inflight) >= self.max_pending:
                return None
            quality, max_h = 85, 480
        else:
            quality, max_h = 92, 0
        deadline = time.monotonic() + (0.08 if pool else 0.5)
        while self.tap is not None:
            shot = self.tap.poll_jpeg(quality=quality, max_model_height=max_h)
            if shot:
                break
            if time.monotonic() >= deadline:
                self.misses += 1
                return None
            time.sleep(0.005)
        else:
            return None
        self.misses = 0
        self.recent.append((name, shot.jpeg_bytes))
        args = (BytesIO(shot.jpeg_bytes), frames / f"{name}.webp")
        if pool is not None:
            self._inflight.append(pool.submit(encode, *args))
        else:
            if self._manual_pending is not None:
                self.saved += bool(self._manual_pending.result())
                self._manual_pending = None
            while self._inflight:
                self.saved += bool(self._inflight.popleft().result())
            if encode(*args):
                self.saved += 1
            else:
                return None
        return f"frames/{name}.png"

    def finish(self, frames, crashed, to_png):
        self.detach()
        if self._manual_pending is not None:
            self.saved += bool(self._manual_pending.result())
            self._manual_pending = None
        while self._inflight:
            self.saved += bool(self._inflight.popleft().result())
        while self.recent:
            name, data = self.recent.popleft()
            if crashed and to_png(BytesIO(data), frames / f"{name}.png"):
                (frames / f"{name}.webp").unlink(missing_ok=True)
