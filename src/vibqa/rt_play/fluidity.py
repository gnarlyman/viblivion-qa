"""Extended decision/loop fluidity telemetry subclass for real-time play (`H-541`).

Subclasses `vibqa.play.decision_stats.DecisionStatsCollector` without modifying
`src/vibqa/play/decision_stats.py` so existing `decision-stats/1` key sets stay exact while
adding top-level `snap["fluidity"]`, per-step carry-grace tracking, and planner worker-ready
wait freeze accounting.
"""

from __future__ import annotations

import math
import time
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from typing import Any

from vibqa.play.decision_stats import (
    CARRY_DROP_GAP_FRAMES,
    SAMPLE_CAP,
    SHIM_FPS,
    WINDOW_BUCKETS,
    DecisionStatsCollector,
    _pct,
    _percentile,
)


@dataclass(slots=True)
class _FluidCounters:
    zero_gap_steps: int = 0
    turn_steps: int = 0
    smooth_turn_steps: int = 0
    turn_active_frames: int = 0
    yaw_sign_flips: int = 0
    glide_think_frames: int = 0
    grace_bridged_drops: int = 0

    def reset(self) -> None:
        self.zero_gap_steps = 0
        self.turn_steps = 0
        self.smooth_turn_steps = 0
        self.turn_active_frames = 0
        self.yaw_sign_flips = 0
        self.glide_think_frames = 0
        self.grace_bridged_drops = 0

    def add_from(self, other: _FluidCounters) -> None:
        self.zero_gap_steps += other.zero_gap_steps
        self.turn_steps += other.turn_steps
        self.smooth_turn_steps += other.smooth_turn_steps
        self.turn_active_frames += other.turn_active_frames
        self.yaw_sign_flips += other.yaw_sign_flips
        self.glide_think_frames += other.glide_think_frames
        self.grace_bridged_drops += other.grace_bridged_drops


@dataclass(slots=True)
class _FluidBucket:
    sec: int = -1
    counts: _FluidCounters | None = None


def extract_turn_metrics(lines: Iterable[str]) -> tuple[int, int, int]:
    """Extract `(active_turn_frames, peak_abs_count, net_yaw_counts)` from TurnFile lines in O(n)."""
    active_frames = 0
    peak_counts = 0
    net_yaw = 0
    seen_frames: set[str] = set()
    for ln in lines:
        if " mouse_move " not in ln:
            continue
        parts = ln.split()
        if len(parts) < 4 or parts[1] != "mouse_move":
            continue
        try:
            dx = int(parts[2])
            dy = int(parts[3])
        except ValueError:
            continue
        if dx or dy:
            if parts[0] not in seen_frames:
                seen_frames.add(parts[0])
                active_frames += 1
            mag = max(abs(dx), abs(dy))
            if mag > peak_counts:
                peak_counts = mag
            net_yaw += dx
    return active_frames, peak_counts, net_yaw


class FluidDecisionStatsCollector(DecisionStatsCollector):
    """Drop-in `DecisionStatsCollector` adding fluidity metrics and per-step grace accounting."""

    supports_planner_ready = True

    def __init__(
        self,
        session_id: str = "",
        decision_mode: str = "classic",
        driver_model: str = "",
        *,
        clock: Callable[[], float] = time.monotonic,
        carry_grace_frames: int = CARRY_DROP_GAP_FRAMES,
    ) -> None:
        super().__init__(session_id, decision_mode, driver_model, clock=clock)
        self._default_grace_frames = max(1, int(carry_grace_frames or CARRY_DROP_GAP_FRAMES))
        self._last_grace_frames = self._default_grace_frames
        self._fluid_ring: list[_FluidBucket] = [
            _FluidBucket(sec=-1, counts=_FluidCounters()) for _ in range(WINDOW_BUCKETS)
        ]
        self._fluid_session = _FluidCounters()
        # (ts, peak_deg_s, max_frame_deg)
        self._turn_samples: deque[tuple[float, float, float]] = deque(maxlen=SAMPLE_CAP)
        self._last_walk_yaw_sign = 0
        self._planner_ready_ts: float | None = None

    def _fluid_now_and_bucket(self, now: float) -> _FluidCounters:
        sec = max(self._last_sec, int(now - self._t0))
        slot = self._fluid_ring[sec % WINDOW_BUCKETS]
        assert slot.counts is not None
        if slot.sec != sec:
            slot.sec = sec
            slot.counts.reset()
        return slot.counts

    def on_planner_ready(self) -> None:
        """Freeze `live.planner_wait_ms` when the planner worker finishes, before `_take_plan` runs."""
        if self._planner_inflight and self._planner_ready_ts is None:
            self._planner_ready_ts = float(self._clock())
            self._version += 1

    def on_planner_event(
        self,
        event: str,
        epoch: int = 0,
        reason: str | None = "",
        model: str | None = "",
        latency_ms: float = 0.0,
        queue_wait_ms: float = 0.0,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost_usd: float = 0.0,
        error: str | None = "",
    ) -> None:
        ev = str(event or "").strip().casefold()
        if ev in ("request", "done", "timeout", "invalidate"):
            self._planner_ready_ts = None
        super().on_planner_event(
            event,
            epoch=epoch,
            reason=reason,
            model=model,
            latency_ms=latency_ms,
            queue_wait_ms=queue_wait_ms,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost_usd,
            error=error,
        )

    def on_step(
        self,
        phase: str = "",
        actor: str = "",
        kind: str = "",
        total_frames: int = 0,
        gap_frames: int = 0,
        settle_frames: int = 0,
        had_carry: bool = False,
        step_wall_ms: float = 0.0,
        obs_build_ms: float = 0.0,
        shot_ms: float = 0.0,
        log_io_ms: float = 0.0,
        *,
        turn_frames_active: int = 0,
        peak_turn_counts: int = 0,
        net_yaw_counts: int = 0,
        glide_frames: int = 0,
        grace_frames: int = 0,
    ) -> None:
        tot = max(0, int(total_frames or 0))
        gap = max(0, int(gap_frames or 0))
        carry = bool(had_carry)
        eff_grace = max(1, int(grace_frames or self._default_grace_frames))
        self._last_grace_frames = eff_grace
        bridged = carry and CARRY_DROP_GAP_FRAMES <= gap < eff_grace
        g_frames = max(0, int(glide_frames or 0))
        super().on_step(
            phase=phase,
            actor=actor,
            kind=kind,
            total_frames=tot,
            gap_frames=gap,
            settle_frames=settle_frames,
            had_carry=carry,
            step_wall_ms=step_wall_ms,
            obs_build_ms=obs_build_ms,
            shot_ms=shot_ms,
            log_io_ms=log_io_ms,
        )
        now = float(self._last_step_ts if self._last_step_ts is not None else self._clock())
        base_bucket = self._ring[self._last_sec % WINDOW_BUCKETS].counts
        fb = self._fluid_now_and_bucket(now)
        if bridged:
            if base_bucket.carry_drops > 0:
                base_bucket.carry_drops -= 1
            if self._session.carry_drops > 0:
                self._session.carry_drops -= 1
            fb.grace_bridged_drops += 1
            self._fluid_session.grace_bridged_drops += 1
        if phase == "think" and g_frames > 0:
            credit = min(tot, g_frames)
            base_bucket.think_frames = max(0, base_bucket.think_frames - credit)
            self._session.think_frames = max(0, self._session.think_frames - credit)

        t_active = max(0, int(turn_frames_active or 0))
        t_peak = max(0, int(peak_turn_counts or 0))
        t_net_yaw = int(net_yaw_counts or 0)
        is_turn = t_active > 0 or t_peak > 0
        is_smooth = is_turn and t_peak <= 55 and (abs(t_net_yaw) < 12 or t_active >= 2)
        sign_flip = False
        if carry and abs(t_net_yaw) >= 15:
            sgn = 1 if t_net_yaw > 0 else -1
            if self._last_walk_yaw_sign and sgn != self._last_walk_yaw_sign:
                sign_flip = True
            self._last_walk_yaw_sign = sgn

        for c in (fb, self._fluid_session):
            if gap == 0:
                c.zero_gap_steps += 1
            if is_turn:
                c.turn_steps += 1
                c.turn_active_frames += t_active
                if is_smooth:
                    c.smooth_turn_steps += 1
            if sign_flip:
                c.yaw_sign_flips += 1
            if g_frames:
                c.glide_think_frames += g_frames

        if is_turn:
            deg_per_frame = t_peak * (180.0 / (math.pi * 500.0))
            self._turn_samples.append((now, deg_per_frame * SHIM_FPS, deg_per_frame))

    def on_decision(
        self,
        turn: int = 0,
        layer: str = "decision",
        model: str | None = None,
        action: dict[str, Any] | str | None = None,
        why: str | None = "",
        latency_ms: float = 0.0,
        gap_frames: int = 0,
        sure: float | None = None,
        tokens_in: int = 0,
        tokens_out: int = 0,
        cost_usd: float = 0.0,
        plan_open: int = 0,
        plan_total: int = 0,
        goal: str | None = "",
        intent: str | None = "",
        errand: str | None = "",
        t_ms: int | None = None,
        at: str | None = "",
        carry_dropped: bool | None = None,
        overtaken: int = 0,
    ) -> None:
        if carry_dropped is None:
            eff_grace = max(
                CARRY_DROP_GAP_FRAMES, int(self._last_grace_frames or self._default_grace_frames)
            )
            carry_dropped = bool(self._last_step_had_carry and max(0, int(gap_frames or 0)) >= eff_grace)
        super().on_decision(
            turn=turn,
            layer=layer,
            model=model,
            action=action,
            why=why,
            latency_ms=latency_ms,
            gap_frames=gap_frames,
            sure=sure,
            tokens_in=tokens_in,
            tokens_out=tokens_out,
            cost_usd=cost_usd,
            plan_open=plan_open,
            plan_total=plan_total,
            goal=goal,
            intent=intent,
            errand=errand,
            t_ms=t_ms,
            at=at,
            carry_dropped=carry_dropped,
            overtaken=overtaken,
        )

    def _fluid_window(self, now: float) -> _FluidCounters:
        cur_sec = max(self._last_sec, int(now - self._t0))
        agg = _FluidCounters()
        for slot in self._fluid_ring:
            if slot.sec >= 0 and (cur_sec - slot.sec) < WINDOW_BUCKETS and slot.counts is not None:
                agg.add_from(slot.counts)
        return agg

    def _build_fluidity(
        self,
        fc: _FluidCounters,
        steps: int,
        carry_steps: int,
        turn_samples: Iterable[tuple[float, float, float]],
    ) -> dict[str, Any]:
        deg_s, frame_deg = [], []
        for _ts, ds_val, fd_val in turn_samples:
            deg_s.append(ds_val)
            frame_deg.append(fd_val)
        return {
            "zero_gap_pct": _pct(fc.zero_gap_steps, steps, empty=100.0),
            "zero_gap_steps": fc.zero_gap_steps,
            "turn_steps": fc.turn_steps,
            "smooth_turn_pct": _pct(fc.smooth_turn_steps, fc.turn_steps, empty=100.0),
            "turn_rate_p50_deg_s": _percentile(deg_s, 0.50),
            "turn_rate_p95_deg_s": _percentile(deg_s, 0.95),
            "max_frame_step_p95_deg": _percentile(frame_deg, 0.95),
            "oscillation_pct": _pct(fc.yaw_sign_flips, carry_steps, empty=0.0),
            "yaw_sign_flips": fc.yaw_sign_flips,
            "glide_think_s": round(fc.glide_think_frames / SHIM_FPS, 2),
            "carry_grace_frames": self._last_grace_frames,
        }

    def snapshot(self) -> dict[str, Any]:
        snap = super().snapshot()
        now = float(self._clock())
        if self._planner_inflight and self._planner_req_ts is not None and self._planner_ready_ts is not None:
            snap["live"]["planner_wait_ms"] = round(
                max(0.0, (self._planner_ready_ts - self._planner_req_ts) * 1000.0), 1
            )
        cutoff = now - float(WINDOW_BUCKETS)
        fw = self._fluid_window(now)
        w_loop = snap["window_60s"]["loop"]
        s_loop = snap["session"]["loop"]
        snap["fluidity"] = {
            "window_60s": self._build_fluidity(
                fw,
                int(w_loop["steps"]),
                int(w_loop["carry_steps"]),
                (s for s in self._turn_samples if s[0] >= cutoff),
            ),
            "session": self._build_fluidity(
                self._fluid_session,
                int(s_loop["steps"]),
                int(s_loop["carry_steps"]),
                self._turn_samples,
            ),
        }
        return snap
