"""Streaming health accounting for one engine lifetime, independent of controller lifetimes."""

from __future__ import annotations

import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from . import recording
from .chapters import metadata

_MILESTONES = (6, 24, 100)
_MIB = 1 << 20


@dataclass(frozen=True, slots=True)
class SoakLimits:
    """Configurable screening thresholds, not evidence of a confirmed engine defect."""

    warmup_s: float = 1800
    window_s: float = 1800
    sustained_windows: int = 2
    working_set_mib_h: float = 64
    private_mib_h: float = 32
    handles_h: float = 100
    stall_s: float = 180
    max_gap_s: float = 180

    def __post_init__(self):
        positive = (
            self.window_s,
            self.stall_s,
            self.max_gap_s,
            self.working_set_mib_h,
            self.private_mib_h,
            self.handles_h,
        )
        if not all(math.isfinite(x) and x > 0 for x in positive):
            raise ValueError("Limits must be positive and finite")
        if (
            not math.isfinite(self.warmup_s)
            or self.warmup_s < 0
            or type(self.sustained_windows) is not int
            or self.sustained_windows < 1
        ):
            raise ValueError("Invalid soak window")


@dataclass(frozen=True, slots=True)
class SoakAnomaly:
    pid: int
    birth_time: int | float
    build_id: int
    session_id: str | None
    at: float
    reasons: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SoakHealthSummary:
    pid: int
    birth_time: int | float
    build_id: int
    uptime_s: float
    milestones: tuple[int, ...]
    samples: int
    sessions: int
    chapters: int
    handovers: int
    releases: int
    cell_loads: int | None
    save_loads: int | None
    working_set_mib_h: float | None
    private_mib_h: float | None
    handles_h: float | None
    frame_stalled_s: float
    anomaly: SoakAnomaly | None


@dataclass(slots=True)
class _Fit:
    """Numerically stable online least squares with time in seconds."""

    n: int = 0
    x: float = 0
    y: float = 0
    xx: float = 0
    xy: float = 0

    def add(self, t, value):
        self.n += 1
        dx = t - self.x
        self.x += dx / self.n
        self.y += (value - self.y) / self.n
        self.xx += dx * (t - self.x)
        self.xy += dx * (value - self.y)

    def hourly(self):
        return 3600 * self.xy / self.xx if self.xx > 0 else None


@dataclass(slots=True)
class _Trend:
    limit: float
    overall: _Fit = field(default_factory=_Fit)
    window: _Fit = field(default_factory=_Fit)
    first: float = 0
    last: float | None = None
    streak: int = 0

    def observe(self, t, value, limits):
        if self.last is not None and t - self.last > limits.max_gap_s:
            self.window = _Fit()
            self.streak = 0
        if value is None:
            return
        self.overall.add(t, value)
        if not self.window.n:
            self.first = t
        self.window.add(t, value)
        self.last = t
        if t - self.first >= limits.window_s:
            above = self.window.n >= 3 and self.window.hourly() > self.limit
            self.streak = self.streak + 1 if above else 0
            # Share just the boundary point, so one step change cannot trip two windows.
            self.window = _Fit()
            self.window.add(t, value)
            self.first = t


def _stamp(value):
    if isinstance(value, str):
        stamp = datetime.fromisoformat(value)
        if stamp.tzinfo is None:
            raise ValueError("Expected a timezone on the process timestamp")
        return stamp.timestamp()
    if type(value) not in (float, int) or not math.isfinite(value) or value < 0:
        raise ValueError("Invalid process timestamp")
    return value


def _number(value):
    if type(value) in (float, int) and math.isfinite(value) and value >= 0:
        return value
    return None


def _memory(row, key):
    # The existing meter names MiB fields *_mb and shifts by 20 bits.
    raw = _number(row.get(key + "_bytes"))
    return raw / _MIB if raw is not None else _number(row.get(key + "_mb"))


def _counter(previous, value):
    if type(value) is not int or value < 0:
        return previous
    return max(previous or 0, value)


class EngineProcessRun:
    """Append matching observations in time order. One instance per PID, birth and build.

    Keep the original Windows FILETIME for identity. Use epoch seconds for elapsed
    time. Missing counters stay unknown. Both load counters are process totals.
    """

    def __init__(
        self, pid: int, birth_time: int | float, build_id: int, *, limits: SoakLimits = SoakLimits()
    ):
        if type(pid) is not int or pid <= 0 or type(build_id) is not int or build_id <= 0:
            raise ValueError("Invalid PID or build ID")
        self.pid, self.birth_time, self.build_id = pid, birth_time, build_id
        self.limits = limits
        self._start = _stamp(birth_time)
        if self._start >= 116444736000000000:
            self._start = (self._start - 116444736000000000) / 10_000_000
        self._at = None
        self._session = self._code = None
        self._parked = False
        self._chapter = None
        self._samples = self._sessions = self._chapters = self._handovers = self._releases = 0
        self._cells = self._saves = None
        self._frame = self._frame_since = None
        self._working = _Trend(limits.working_set_mib_h)
        self._private = _Trend(limits.private_mib_h)
        self._handles = _Trend(limits.handles_h)

    def _check(self, row):
        build = row.get("build_id", row.get("build", self.build_id))
        if isinstance(build, Mapping):
            build = build.get("id")
        key = row.get("pid"), row.get("born", row.get("birth_time")), build
        if key != (self.pid, self.birth_time, self.build_id):
            raise ValueError("Different engine process or build")

    def transition(self, session_id: str, code: str | None, *, handover: bool = False):
        """Count a release when a successor actually takes over the same game."""
        if self._session == session_id:
            return
        if self._session is not None:
            release = bool(self._code and code and code != self._code)
            self._releases += release
            self._handovers += bool(release or handover or self._parked)
        self._session, self._code = session_id, code
        self._sessions += 1
        self._parked = False
        self._chapter = self._frame = self._frame_since = None

    def chapter(self, number: int):
        """ChapterWriter numbers restart in each session. A boundary never resets process trends."""
        if self._chapter is None or number > self._chapter:
            self._chapter = number
            self._chapters += 1

    def observe(self, row: Mapping) -> bool:
        """Accept one meter row, ignoring duplicates or out-of-order observations."""
        self._check(row)
        at = _stamp(row.get("at"))
        if at < self._start or (self._at is not None and at <= self._at):
            return False
        if row.get("session_id"):
            self.transition(row["session_id"], row.get("code"), handover=bool(row.get("handover")))
        if row.get("chapter") is not None:
            self.chapter(int(row["chapter"]))
        loads = self._cells, self._saves
        self._cells = _counter(self._cells, row.get("cell_loads"))
        self._saves = _counter(self._saves, row.get("save_loads", row.get("loads")))
        frame = _number(row.get("world_frame"))
        if row.get("paused") or row.get("loading") or row.get("parked"):
            frame = None
        if (
            frame is None
            or frame != self._frame
            or loads != (self._cells, self._saves)
            or self._at is None
            or at - self._at > self.limits.max_gap_s
        ):
            self._frame_since = at if frame is not None else None
        self._frame = frame
        self._at = at
        self._samples += 1
        elapsed = at - self._start
        if elapsed >= self.limits.warmup_s:
            self._working.observe(elapsed, _memory(row, "working_set"), self.limits)
            self._private.observe(elapsed, _memory(row, "private"), self.limits)
            self._handles.observe(elapsed, _number(row.get("handles")), self.limits)
        return True

    def ingest_session(self, folder: Path) -> int:
        """Stream a session's proc_metrics.jsonl and account for sealed chapter metadata."""
        manifest = json.loads((folder / "manifest.json").read_bytes())
        result_file = folder / "result.json"
        result = json.loads(result_file.read_bytes()) if result_file.is_file() else {}
        game = result.get("running") or {}
        if game:
            self._check(game)
        build = manifest.get("build_id", manifest.get("build"))
        if isinstance(build, dict):
            build = build.get("id")
        if build is not None and build != self.build_id:
            raise ValueError("Different engine build")
        count = 0
        for row in recording.legacy(folder / "proc_metrics.jsonl"):
            if self.observe(dict(row, session_id=folder.name, code=manifest.get("code"))):
                count += 1
        # Parking can outlast the final meter write, or the write may have failed.
        if game:
            self._cells = _counter(self._cells, game.get("cell_loads"))
            self._saves = _counter(self._saves, game.get("save_loads", game.get("loads")))
        # A chapter seal or park receipt can arrive after the last meter sample.
        if self._session == folder.name:
            for chapter in recording._chapters(folder):
                self.chapter(int(metadata(chapter)["chapter"]))
            self._parked = bool(game.get("parked") or result.get("handover"))
        return count

    def summary(self) -> SoakHealthSummary:
        uptime = self._at - self._start if self._at is not None else 0.0
        stalled = self._at - self._frame_since if self._frame_since is not None else 0.0
        reasons = [
            name
            for name, trend in (
                ("working_set_growth", self._working),
                ("private_growth", self._private),
                ("handle_growth", self._handles),
            )
            if trend.streak >= self.limits.sustained_windows
        ]
        if stalled >= self.limits.stall_s:
            reasons.append("frame_stall")
        anomaly = (
            SoakAnomaly(self.pid, self.birth_time, self.build_id, self._session, self._at, tuple(reasons))
            if reasons
            else None
        )
        return SoakHealthSummary(
            pid=self.pid,
            birth_time=self.birth_time,
            build_id=self.build_id,
            uptime_s=uptime,
            milestones=tuple(h for h in _MILESTONES if uptime >= h * 3600),
            samples=self._samples,
            sessions=self._sessions,
            chapters=self._chapters,
            handovers=self._handovers,
            releases=self._releases,
            cell_loads=self._cells,
            save_loads=self._saves,
            working_set_mib_h=self._working.overall.hourly(),
            private_mib_h=self._private.overall.hourly(),
            handles_h=self._handles.overall.hourly(),
            frame_stalled_s=stalled,
            anomaly=anomaly,
        )
