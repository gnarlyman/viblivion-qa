"""Bounded, process-local WebUI measurements. Only the storage probe touches SQLite."""

from __future__ import annotations

import asyncio
import re
import sqlite3
import threading
import time
from collections import deque
from contextlib import closing
from math import ceil
from pathlib import Path
from typing import Any

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from vibqa.config import AppConfig
from vibqa.ops.store import ops_db_path

_CAPS = {"requests": 512, "routes": 64, "per_route": 128, "slow_requests": 50, "event_loop": 300}
_DYNAMIC = re.compile(r"(?<=/)(?:[a-fA-F0-9]{16,}|\d+|(?<=/sessions/)[^/]+)(?=/|$)")


def _route(scope: Scope) -> str:
    template = getattr(scope.get("route"), "path", None)
    return template or _DYNAMIC.sub("{id}", scope["path"])[:160]


def _summary(samples: deque[float]) -> dict[str, int | float]:
    values = sorted(samples)
    n = len(values)
    return {
        "samples": n,
        **{f"p{p}_ms": round(values[ceil(n * p / 100) - 1], 2) if n else 0 for p in (50, 95, 99)},
        "max_ms": round(values[-1], 2) if n else 0,
    }


class WebUiMetrics:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._viewers = 0
        self.reset()

    def reset(self) -> None:
        with self._lock:
            self._started = time.monotonic()
            self._requests = deque(maxlen=_CAPS["requests"])
            self._counts = {"total": 0, "304": 0, "2xx": 0, "errors": 0, "bytes_sent": 0}
            self._routes: dict[str, deque[float]] = {}
            self._route_totals: dict[str, dict[str, int]] = {}
            self._slow = deque(maxlen=_CAPS["slow_requests"])
            self._lag = deque(maxlen=_CAPS["event_loop"])
            self._stalls = 0
            # Active viewers are a live gauge. Their disconnects can follow a reset.
            self._video = {
                "frames_relayed": 0,
                "audio_packets_relayed": 0,
                "max_send_stall_ms": 0.0,
                "errors": 0,
            }

    def record(self, route: str, dur_ms: float, status: int, size: int) -> None:
        with self._lock:
            if route not in self._routes:
                if len(self._routes) >= _CAPS["routes"] - 1:
                    route = "other"
                if route not in self._routes:
                    self._routes[route] = deque(maxlen=_CAPS["per_route"])
                    self._route_totals[route] = {"count": 0, "304": 0, "bytes_sent": 0}
            self._routes[route].append(dur_ms)
            totals = self._route_totals[route]
            totals["count"] += 1
            totals["304"] += int(status == 304)
            totals["bytes_sent"] += size
            self._requests.append(dur_ms)
            self._counts["total"] += 1
            self._counts["304"] += status == 304
            self._counts["2xx"] += 200 <= status < 300
            self._counts["errors"] += status >= 400
            self._counts["bytes_sent"] += size
            if dur_ms >= 100:
                self._slow.append(
                    {"route": route, "dur_ms": round(dur_ms, 2), "status": status, "bytes": size}
                )

    async def monitor(self) -> None:
        loop = asyncio.get_running_loop()
        while True:
            expected = loop.time() + 0.1
            await asyncio.sleep(0.1)
            lag = max(0.0, (loop.time() - expected) * 1000)
            with self._lock:
                self._lag.append(lag)
                self._stalls += lag >= 50

    def viewer(self, change: int, *, error: bool = False) -> None:
        with self._lock:
            self._viewers += change
            self._video["errors"] += error

    def sent(self, kind: int, elapsed_ms: float) -> None:
        with self._lock:
            self._video["frames_relayed"] += kind == ord("F")
            self._video["audio_packets_relayed"] += kind == ord("S")
            self._video["max_send_stall_ms"] = max(self._video["max_send_stall_ms"], round(elapsed_ms, 3))

    def snapshot(self, storage: dict | None = None) -> dict[str, Any]:
        with self._lock:
            return {
                "uptime_s": round(time.monotonic() - self._started, 2),
                "event_loop": {**_summary(self._lag), "stalls_50ms": self._stalls},
                "requests": {**self._counts, **_summary(self._requests)},
                "routes": {
                    key: {**_summary(samples), **self._route_totals[key]}
                    for key, samples in self._routes.items()
                },
                "slow_requests": list(self._slow),
                "video_relay": {**self._video, "active_viewers": self._viewers},
                "storage": storage or {},
                "metrics_buffer_cap": _CAPS.copy(),
            }


class WebUiMiddleware:
    def __init__(self, app: ASGIApp, metrics: WebUiMetrics) -> None:
        self.app = app
        self.metrics = metrics

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not scope["path"].startswith("/api/"):
            await self.app(scope, receive, send)
            return
        start = time.perf_counter()
        status, size = 500, 0

        async def measured_send(message: Message) -> None:
            nonlocal status, size
            if message["type"] == "http.response.start":
                status = message["status"]
                elapsed = (time.perf_counter() - start) * 1000
                MutableHeaders(scope=message).append("Server-Timing", f"app;dur={elapsed:.2f}")
            elif message["type"] == "http.response.body":
                size += len(message.get("body", b""))
            await send(message)

        try:
            await self.app(scope, receive, measured_send)
        finally:
            if scope["path"] != "/api/perf/webui/reset":
                self.metrics.record(_route(scope), (time.perf_counter() - start) * 1000, status, size)


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _database_health(path: Path, table: str) -> dict[str, Any]:
    result = {"size_bytes": _size(path), "wal_bytes": _size(Path(str(path) + "-wal"))}
    try:
        with closing(sqlite3.connect(path.absolute().as_uri() + "?mode=ro", uri=True, timeout=0.1)) as conn:
            for pragma in ("page_count", "freelist_count", "page_size", "auto_vacuum"):
                result[pragma] = conn.execute(f"PRAGMA {pragma}").fetchone()[0]
            result["free_bytes"] = result["freelist_count"] * result["page_size"]
            # Separate scalar subqueries enable two rowid seeks even on a legacy multi-GB log.
            lo, hi = conn.execute(
                f"SELECT (SELECT MIN(id) FROM {table}), (SELECT MAX(id) FROM {table})"
            ).fetchone()
            result["event_id_span"] = hi - lo + 1 if lo is not None else 0
    except sqlite3.Error as exc:
        result["error"] = exc.sqlite_errorname
    return result


def storage_health(cfg: AppConfig) -> dict[str, Any]:
    try:
        exports = sum(p.is_dir() for p in (cfg.artifacts_root / "runtime").iterdir())
    except OSError:
        exports = 0
    return {
        "vibqa.sqlite": _database_health(cfg.db_path, "events"),
        "ops.sqlite": _database_health(ops_db_path(cfg), "ops_events"),
        "runtime_exports_count": exports,
    }
