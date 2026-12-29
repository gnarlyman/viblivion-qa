"""Adapter for the existing RT seqlock, virtual controller and live JPEG tap.

One owner per engine process. Commands describe one controller update, not a
frame-exact TurnFile. The caller owns frame scheduling and acknowledgement.
"""

from __future__ import annotations

import math
import os
from collections import deque
from copy import deepcopy
from dataclasses import dataclass

from vibqa.rt_play.shm_bridge import (
    RT_TAP_RING_SIZE,
    CapturedVideoFrame,
    FastTelemetry,
    LiveVideoTap,
    RtStreamBridge,
    RtStreamUnavailable,
)


@dataclass(frozen=True, slots=True)
class Inputs:
    held_diks: frozenset[int] = frozenset()
    held_buttons: frozenset[int] = frozenset()
    mouse_dx: int = 0
    mouse_dy: int = 0
    taps: tuple[int, ...] = ()
    clicks: tuple[int, ...] = ()
    hold_frames: int = 3
    watchdog_s: float = 0.6

    def validate(self):
        if any(type(d) is not int or not 0 < d < 128 for d in (*self.held_diks, *self.taps)):
            raise ValueError("invalid DIK code")
        if any(type(b) is not int or not 0 <= b < 3 for b in (*self.held_buttons, *self.clicks)):
            raise ValueError("invalid mouse button")
        if len(self.taps) + len(self.clicks) > RT_TAP_RING_SIZE:
            raise ValueError("tap batch exceeds the SHM ring")
        if type(self.hold_frames) is not int or not 0 < self.hold_frames < 2**31:
            raise ValueError("invalid tap duration")
        if any(type(d) is not int or not -(2**31) <= d < 2**31 for d in (self.mouse_dx, self.mouse_dy)):
            raise ValueError("invalid mouse delta")
        if not math.isfinite(self.watchdog_s) or self.watchdog_s <= 0:
            raise ValueError("invalid controller watchdog")


@dataclass(frozen=True, slots=True)
class RawFrameState:
    fast: FastTelemetry
    observation: dict | None
    video: CapturedVideoFrame | None


class TurnStreamBridge:
    """Own both handles. Keep telemetry, rich observations and video on their own frame clocks."""

    def __init__(self, stream: RtStreamBridge, video: LiveVideoTap | None = None, *, capacity: int = 32):
        if capacity < 1:
            raise ValueError("positive frame capacity required")
        self.stream, self.video = stream, video
        self.frames: deque[CapturedVideoFrame] = deque(maxlen=capacity)
        self.closed = False

    @staticmethod
    def environment() -> dict[str, str]:
        return {"VIBQA_RT_STREAM": "1", "VIBQA_RT_OWNER_PID": str(os.getpid())}

    @classmethod
    def connect_shm(cls, pid: int, *, capacity: int = 32) -> TurnStreamBridge:
        if pid <= 0 or capacity < 1:
            raise ValueError("positive pid and frame capacity required")
        stream = RtStreamBridge.connect(pid)
        try:
            if stream.hdr.pid != pid:
                raise RtStreamUnavailable("unexpected RT stream owner")
            return cls(stream, LiveVideoTap(pid), capacity=capacity)
        except BaseException:
            stream.close()
            raise

    def _check(self):
        if self.closed:
            raise RuntimeError("closed turn stream")

    def read_snapshot(self, *, active_sessions: int = 1, capture: bool = True) -> RawFrameState:
        self._check()
        fast = self.stream.read_fast()
        obs = self.stream.read_json_obs()
        frame = self.video.poll_jpeg(active_sessions=active_sessions) if capture and self.video else None
        if frame is not None and (not self.frames or frame.seq != self.frames[-1].seq):
            self.frames.append(frame)
        # RT may reuse both the JSON object and its possessions across reads.
        return RawFrameState(fast, deepcopy(obs), frame)

    def send_inputs(self, cmd: Inputs) -> tuple[int, ...]:
        self._check()
        cmd.validate()
        self.stream.set_controls(
            held_diks=cmd.held_diks,
            held_mouse_buttons=cmd.held_buttons,
            mouse_dx=cmd.mouse_dx,
            mouse_dy=cmd.mouse_dy,
            watchdog_s=cmd.watchdog_s,
        )
        ids = [self.stream.tap_key(key, hold_frames=cmd.hold_frames) for key in cmd.taps]
        ids.extend(self.stream.click_mouse(button, hold_frames=cmd.hold_frames) for button in cmd.clicks)
        return tuple(ids)

    def close(self):
        if self.closed:
            return
        self.closed = True
        try:
            self.stream.release_all()
        finally:
            try:
                if self.video:
                    self.video.close()
            finally:
                self.stream.close()
                self.frames.clear()

    def __enter__(self):
        self._check()
        return self

    def __exit__(self, *exc):
        self.close()
