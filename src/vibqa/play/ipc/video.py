"""Turn evidence from the shim's shared live video, without taking the WebUI reader lock."""

from __future__ import annotations

import time
from collections import deque
from io import BytesIO

from vibqa.rt_play.shm_bridge import LiveVideoTap


class TurnVideo:
    """Keep only the last JPEGs and at most one outstanding WebP conversion."""

    def __init__(self, capacity: int):
        self.tap = None
        self.recent = deque(maxlen=capacity)
        self.pending = None
        self.saved = 0
        self.misses = 0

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
        """Sample now, even if the compression worker is busy. Never reuse an older picture."""
        deadline = time.monotonic() + (0.08 if pool else 0.5)
        while self.tap is not None:
            shot = self.tap.poll_jpeg(quality=92, max_model_height=0)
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
        if self.pending:
            self.saved += bool(self.pending.result())
            self.pending = None
        args = (BytesIO(shot.jpeg_bytes), frames / f"{name}.webp")
        if pool:
            self.pending = pool.submit(encode, *args)
        elif encode(*args):
            self.saved += 1
        else:
            return None
        return f"frames/{name}.png"

    def finish(self, frames, crashed, to_png):
        self.detach()
        if self.pending:
            self.saved += bool(self.pending.result())
            self.pending = None
        while self.recent:
            name, data = self.recent.popleft()
            if crashed and to_png(BytesIO(data), frames / f"{name}.png"):
                (frames / f"{name}.webp").unlink(missing_ok=True)
