"""Real (wall-clock) frame rate of runs: live readout and history for spotting regressions (H-42).

The game frame counters used here are real frames presented, so frames / wall seconds is the
actual simulation speed of a run. It depends on how many games run at once (H-28), so every
stored or reported rate comes with the run's concurrency.
"""

from __future__ import annotations

import bisect
import statistics
from collections import deque
from datetime import datetime
from typing import Any

LIVE_WINDOW_S = 5.0
TIMELINE_EVERY_S = 5.0
TIMELINE_MAX_POINTS = 720


class LiveFps:
    """Rolling frame rate from (elapsed seconds, frame counter) samples taken by a run's poll loop."""

    def __init__(self, window_s: float = LIVE_WINDOW_S, timeline_every_s: float = TIMELINE_EVERY_S) -> None:
        self.window_s = window_s
        self.timeline_every_s = timeline_every_s
        self._samples: deque[tuple[float, int]] = deque()
        self.timeline: list[list[float]] = []  # [elapsed_s, frame, fps]
        self.fps: float | None = None
        self._first: tuple[float, int] | None = None

    def update(self, elapsed: float, frames: int) -> float | None:
        if frames <= 0:
            return self.fps
        if self._first is None:
            self._first = (elapsed, frames)
        if self._samples and frames < self._samples[-1][1]:
            self._samples.clear()  # counter restarted
        self._samples.append((elapsed, frames))
        while len(self._samples) > 2 and elapsed - self._samples[0][0] > self.window_s:
            self._samples.popleft()
        t0, f0 = self._samples[0]
        if elapsed - t0 >= 0.5 and frames >= f0:
            self.fps = round((frames - f0) / (elapsed - t0), 1)
        if self.fps is not None and (
            not self.timeline or elapsed - self.timeline[-1][0] >= self.timeline_every_s
        ):
            if len(self.timeline) < TIMELINE_MAX_POINTS:
                self.timeline.append([round(elapsed, 1), int(frames), self.fps])
        return self.fps

    def summary(self, wall_s: float | None, frames: int) -> dict[str, Any]:
        """Stored with the finished run under summary['throughput']."""
        out: dict[str, Any] = {"timeline": self.timeline}
        if wall_s and wall_s > 0 and frames > 0:
            out["real_fps"] = round(frames / wall_s, 1)
        if self._first is not None and self._samples:
            t0, f0 = self._first
            t1, f1 = self._samples[-1]
            if t1 - t0 > 1.0 and f1 > f0:
                out["counting_fps"] = round(
                    (f1 - f0) / (t1 - t0), 1
                )  # excludes start-up before frames counted
        rates = [p[2] for p in self.timeline]
        if len(rates) >= 3:
            q = statistics.quantiles(rates, n=10)
            out["fps_p10"] = round(q[0], 1)
            out["fps_median"] = round(statistics.median(rates), 1)
        return out


def _ts(iso: str | None) -> float | None:
    if not iso:
        return None
    try:
        return datetime.fromisoformat(iso).timestamp()
    except ValueError:
        return None


def concurrency_bucket(mean_games: float | None) -> str:
    if mean_games is None:
        return "?"
    if mean_games < 1.5:
        return "solo"
    if mean_games < 4.5:
        return "2-4"
    if mean_games < 8.5:
        return "5-8"
    return "9+"


def run_fps(run: dict[str, Any]) -> float | None:
    """Real frames per second of a finished run (frames / wall seconds)."""
    sm = run.get("summary") or {}
    tp = sm.get("throughput") or {}
    if tp.get("real_fps"):
        return float(tp["real_fps"])
    wall = sm.get("wall_seconds")
    frames = run.get("frames_run") or 0
    if wall and float(wall) > 0 and frames:
        return round(float(frames) / float(wall), 1)
    return None


def annotate_concurrency(runs: list[dict[str, Any]], all_runs: list[dict[str, Any]]) -> None:
    """Set run['concurrency'] = {'mean': games, 'max': games} from overlapping run time spans.

    `mean` is the time-weighted number of games (this one included) running during the run, so it
    works for every past run, not only ones recorded after H-42.
    """
    spans = []
    for r in all_runs:
        a, b = _ts(r.get("started_at")), _ts(r.get("finished_at"))
        if a is not None and b is not None and b >= a:
            spans.append((a, b, r["id"]))
    spans.sort()
    starts = [s[0] for s in spans]
    # A span that starts more than the longest span before `a` ends before `a`, so it cannot
    # overlap: skip those instead of scanning every earlier run (was O(n^2) over all runs).
    max_len = max((sb - sa for sa, sb, _ in spans), default=0.0)
    for r in runs:
        a, b = _ts(r.get("started_at")), _ts(r.get("finished_at"))
        if a is None or b is None or b <= a:
            r["concurrency"] = None
            continue
        lo = bisect.bisect_left(starts, a - max_len)
        hi = bisect.bisect_left(starts, b)
        overlap = 0.0
        events: list[tuple[float, int]] = []
        for sa, sb, sid in spans[lo:hi]:
            if sid == r["id"] or sb <= a:
                continue
            lo_, hi_ = max(a, sa), min(b, sb)
            if hi_ > lo_:
                overlap += hi_ - lo_
                events.append((lo_, 1))
                events.append((hi_, -1))
        cur = peak = 0
        for _, d in sorted(events, key=lambda e: (e[0], e[1])):
            cur += d
            peak = max(peak, cur)
        r["concurrency"] = {"mean": round(1.0 + overlap / (b - a), 2), "max": 1 + peak}


def perf_rows(
    runs: list[dict[str, Any]],
    all_runs: list[dict[str, Any]],
    builds: dict[int, dict[str, Any]],
) -> list[dict[str, Any]]:
    """Finished ok runs with real fps, concurrency and bucket, oldest first."""
    ok = [r for r in runs if r.get("status") == "ok" and run_fps(r)]
    annotate_concurrency(ok, all_runs)
    out = []
    for r in sorted(ok, key=lambda x: int(x["id"])):
        conc = r.get("concurrency")
        b = builds.get(int(r.get("build_id") or 0)) or {}
        tp = (r.get("summary") or {}).get("throughput") or {}
        out.append(
            {
                "run_id": r["id"],
                "scenario": r.get("scenario_name"),
                "engine": r.get("engine_kind"),
                "build_id": r.get("build_id"),
                "build_label": b.get("label") or "",
                "started_at": r.get("started_at"),
                "frames": r.get("frames_run"),
                "wall_s": (r.get("summary") or {}).get("wall_seconds"),
                "fps": run_fps(r),
                "fps_p10": tp.get("fps_p10"),
                "harness_mode": (r.get("summary") or {}).get("harness_mode") or "",
                "concurrency_mean": conc["mean"] if conc else None,
                "concurrency_max": conc["max"] if conc else None,
                "bucket": concurrency_bucket(conc["mean"] if conc else None),
            }
        )
    return out


def find_regressions(
    rows: list[dict[str, Any]], *, drop_pct: float = 15.0, history: int = 5, confirm: int = 2
) -> list[dict[str, Any]]:
    """Suspected slowdowns, never from one run (AGENTS.md, H-31; viblivion speed alone varies up to
    10x at the same width, H-43). Compared only within a scenario, engine and concurrency bucket.

    - viblivion: a build whose median fps (>= `confirm` runs) is `drop_pct`% below the median of the
      previous build that has >= `confirm` runs.
    - Retail (one fixed game, but the harness changes): the latest `confirm` runs all `drop_pct`%
      below the median of the `history` runs before them.
    """
    groups: dict[tuple[str, str, str, str], list[dict[str, Any]]] = {}
    for r in rows:
        if r["bucket"] != "?":
            key = (str(r["scenario"]), str(r["engine"]), r["bucket"], str(r.get("harness_mode") or ""))
            groups.setdefault(key, []).append(r)
    out = []
    for (sc, eng, bucket, mode), lst in groups.items():
        base_info = {"scenario": sc, "engine": eng, "bucket": bucket, "harness_mode": mode}
        if eng == "viblivion":
            by_build: dict[int, list[dict[str, Any]]] = {}
            for r in lst:
                by_build.setdefault(int(r["build_id"] or 0), []).append(r)
            order = sorted(
                (b for b, rs in by_build.items() if len(rs) >= confirm),
                key=lambda b: by_build[b][0]["run_id"],
            )
            for prev_b, cur_b in zip(order, order[1:], strict=False):
                prev_med = statistics.median(r["fps"] for r in by_build[prev_b])
                cur_med = statistics.median(r["fps"] for r in by_build[cur_b])
                if prev_med > 0 and 100.0 * (cur_med - prev_med) / prev_med <= -drop_pct:
                    out.append(
                        base_info
                        | {
                            "kind": "build",
                            "build_label": by_build[cur_b][-1]["build_label"],
                            "baseline_build_label": by_build[prev_b][-1]["build_label"],
                            "run_ids": [r["run_id"] for r in by_build[cur_b]],
                            "fps": round(cur_med, 1),
                            "baseline_fps": round(prev_med, 1),
                            "baseline_runs": [r["run_id"] for r in by_build[prev_b]],
                            "delta_pct": round(100.0 * (cur_med - prev_med) / prev_med, 1),
                        }
                    )
            continue
        if len(lst) < confirm + 2:
            continue
        recent, prev = lst[-confirm:], lst[-confirm - history : -confirm]
        base = statistics.median(p["fps"] for p in prev)
        if base <= 0:
            continue
        deltas = [100.0 * (r["fps"] - base) / base for r in recent]
        if max(deltas) <= -drop_pct:
            out.append(
                base_info
                | {
                    "kind": "recent",
                    "build_label": recent[-1]["build_label"],
                    "baseline_build_label": "",
                    "run_ids": [r["run_id"] for r in recent],
                    "fps": round(statistics.median(r["fps"] for r in recent), 1),
                    "baseline_fps": round(base, 1),
                    "baseline_runs": [p["run_id"] for p in prev],
                    "delta_pct": round(max(deltas), 1),
                }
            )
    return sorted(out, key=lambda x: x["delta_pct"])
