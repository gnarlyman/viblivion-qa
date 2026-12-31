"""Zero-overhead in-memory decision and step-loop telemetry collector (`decision-stats/1`).

All hot-path recording methods (`on_step`, `on_decision`, `on_decision_outcome`,
`on_planner_event`, `on_stand_by`) perform pure O(1) in-memory updates with zero
syscalls (`< 5 us` per step). Snapshots are materialized lazily (`<= 1 Hz`) for
`status["decision_health"]` and non-blocking `<session_dir>/decision_stats.json`.
"""

from __future__ import annotations

import json
import math
import time
from collections import deque
from collections.abc import Callable, Iterable, Sequence
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime
from itertools import islice
from pathlib import Path
from typing import Any

from vibqa.play.soak.chapters import publish_snapshot

SCHEMA = "decision-stats/1"
SHIM_FPS = 60.0
CARRY_DROP_GAP_FRAMES = 6
WINDOW_BUCKETS = 60
SAMPLE_CAP = 256
RECENT_DECISIONS_CAP = 30

_LAYER_NORMALIZE = {
    "plan": "plan",
    "plan_step": "plan",
    "plan_hit": "plan",
    "obvious": "plan",
    "decision": "decision",
    "classic": "decision",
    "model": "decision",
    "llm": "decision",
    "situation": "decision",
    "tactician": "decision",
    "arbiter": "arbiter",
    "preempt": "arbiter",
    "arbiter_preempt": "arbiter",
    "reflex": "reflex",
    "onward": "onward",
    "vision": "vision",
    "vision_replan": "vision",
    "fallback": "fallback",
}


def _pct(num: float, den: float, *, empty: float = 0.0) -> float:
    if den <= 0.0:
        return empty
    return round(100.0 * num / den, 1)


def _percentile(values: list[float], q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], 1)
    pos = max(0.0, min(float(len(ordered) - 1), q * (len(ordered) - 1)))
    lo = int(math.floor(pos))
    hi = min(len(ordered) - 1, lo + 1)
    frac = pos - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, 1)


def _percentile_opt(values: list[float], q: float, *, digits: int = 3) -> float | None:
    if not values:
        return None
    ordered = sorted(values)
    if len(ordered) == 1:
        return round(ordered[0], digits)
    pos = max(0.0, min(float(len(ordered) - 1), q * (len(ordered) - 1)))
    lo = int(math.floor(pos))
    hi = min(len(ordered) - 1, lo + 1)
    frac = pos - lo
    return round(ordered[lo] + (ordered[hi] - ordered[lo]) * frac, digits)


def _format_action_label(action: dict[str, Any]) -> str:
    kind = str(action.get("type") or "").strip()
    if not kind:
        return ""
    parts = [kind]
    for key in ("query", "topic", "item", "ref", "key", "dir"):
        val = action.get(key)
        if val not in (None, ""):
            parts.append(str(val))
            break
    else:
        if "option" in action and action.get("option") is not None:
            parts.append(f"#{action['option']}")
        elif "until" in action and action.get("until") is not None:
            parts.append(f"until {action['until']}")
        elif "ms" in action and isinstance(action.get("ms"), (int, float)):
            parts.append(f"{int(round(action['ms']))}ms")
    return " ".join(parts)


def _compute_health(duty_60s: float, think_60s: float, carry_drops_60s: int) -> str:
    if duty_60s < 75.0 or think_60s > 45.0:
        return "bad"
    if duty_60s < 90.0 or think_60s > 20.0 or carry_drops_60s >= 3:
        return "warn"
    return "ok"


@dataclass(slots=True)
class _Counters:
    # Step loop
    steps: int = 0
    controlled_frames: int = 0
    gap_frames: int = 0
    settle_frames: int = 0
    total_frames: int = 0
    carry_steps: int = 0
    carry_drops: int = 0
    think_frames: int = 0
    stand_by_s: float = 0.0

    # Planner layer
    planner_calls: int = 0
    planner_errors: int = 0
    planner_timeouts: int = 0
    planner_invalidations: int = 0
    planner_tokens_in: int = 0
    planner_tokens_out: int = 0
    planner_cost_usd: float = 0.0
    planner_triggers: dict[str, int] = field(default_factory=dict)

    # Arbiter / situation layer
    arb_total: int = 0
    plan_hits: int = 0
    llm_calls: int = 0
    arbiter_preempts: int = 0
    arb_tokens_in: int = 0
    arb_cost_usd: float = 0.0
    overtaken: int = 0

    # Overrides layer
    reflex_slices: int = 0
    onward_steps: int = 0
    skill_steps: int = 0
    vision_replans: int = 0
    fallbacks: int = 0

    def reset(self) -> None:
        self.steps = 0
        self.controlled_frames = 0
        self.gap_frames = 0
        self.settle_frames = 0
        self.total_frames = 0
        self.carry_steps = 0
        self.carry_drops = 0
        self.think_frames = 0
        self.stand_by_s = 0.0
        self.planner_calls = 0
        self.planner_errors = 0
        self.planner_timeouts = 0
        self.planner_invalidations = 0
        self.planner_tokens_in = 0
        self.planner_tokens_out = 0
        self.planner_cost_usd = 0.0
        self.planner_triggers.clear()
        self.arb_total = 0
        self.plan_hits = 0
        self.llm_calls = 0
        self.arbiter_preempts = 0
        self.arb_tokens_in = 0
        self.arb_cost_usd = 0.0
        self.overtaken = 0
        self.reflex_slices = 0
        self.onward_steps = 0
        self.skill_steps = 0
        self.vision_replans = 0
        self.fallbacks = 0

    def add_from(self, other: _Counters) -> None:
        self.steps += other.steps
        self.controlled_frames += other.controlled_frames
        self.gap_frames += other.gap_frames
        self.settle_frames += other.settle_frames
        self.total_frames += other.total_frames
        self.carry_steps += other.carry_steps
        self.carry_drops += other.carry_drops
        self.think_frames += other.think_frames
        self.stand_by_s += other.stand_by_s
        self.planner_calls += other.planner_calls
        self.planner_errors += other.planner_errors
        self.planner_timeouts += other.planner_timeouts
        self.planner_invalidations += other.planner_invalidations
        self.planner_tokens_in += other.planner_tokens_in
        self.planner_tokens_out += other.planner_tokens_out
        self.planner_cost_usd += other.planner_cost_usd
        for k, v in other.planner_triggers.items():
            self.planner_triggers[k] = self.planner_triggers.get(k, 0) + v
        self.arb_total += other.arb_total
        self.plan_hits += other.plan_hits
        self.llm_calls += other.llm_calls
        self.arbiter_preempts += other.arbiter_preempts
        self.arb_tokens_in += other.arb_tokens_in
        self.arb_cost_usd += other.arb_cost_usd
        self.overtaken += other.overtaken
        self.reflex_slices += other.reflex_slices
        self.onward_steps += other.onward_steps
        self.skill_steps += other.skill_steps
        self.vision_replans += other.vision_replans
        self.fallbacks += other.fallbacks


@dataclass(slots=True)
class _SecBucket:
    sec: int = -1
    counts: _Counters = field(default_factory=_Counters)


_COMMITMENT_EVENTS = frozenset({
    "acquire", "advance", "pause", "resume", "reject_leave", "stale_premise_dropped", "surrender", "close",
})


def _bounded(value: Any, size: int) -> str:
    """Cap even escaped JSON bytes. Never cut a code point or scan an unbounded prompt."""
    if not isinstance(value, str):
        return ""
    text = " ".join(value[:size].split())
    if text.isascii() and text.isprintable() and '"' not in text and '\\' not in text:
        return text
    text = text.encode("utf-8", "replace").decode()
    if len(json.dumps(text)) <= size + 2:
        return text
    low, high = 0, len(text)
    while high - low > 1:
        middle = (low + high) // 2
        if len(json.dumps(text[:middle])) <= size + 2:
            low = middle
        else:
            high = middle
    return text[:low]


class DecisionStatsCollector:
    """Bounded O(1)-memory collector for `decision-stats/1` telemetry."""

    def __init__(
        self,
        session_id: str = "",
        decision_mode: str = "classic",
        driver_model: str = "",
        *,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.session_id = str(session_id or "")
        self.decision_mode = str(decision_mode or "classic")
        self.driver_model = str(driver_model or "")
        self._clock = clock
        self._t0 = float(clock())
        self._wall0 = time.time()

        self._ring: list[_SecBucket] = [_SecBucket() for _ in range(WINDOW_BUCKETS)]
        self._session = _Counters()

        # Bounded timing sample deques:
        # (ts, cadence_ms, step_overhead_ms, obs_build_ms, shot_ms, log_io_ms)
        self._step_samples: deque[tuple[float, float, float, float, float, float]] = deque(
            maxlen=SAMPLE_CAP
        )
        # (ts, latency_ms, queue_wait_ms)
        self._planner_samples: deque[tuple[float, float, float]] = deque(maxlen=SAMPLE_CAP)
        # (ts, latency_ms)
        self._llm_wait_samples: deque[tuple[float, float]] = deque(maxlen=SAMPLE_CAP)
        # (ts, sure)
        self._sure_samples: deque[tuple[float, float]] = deque(maxlen=SAMPLE_CAP)

        self._recent_decisions: deque[dict[str, Any]] = deque(maxlen=RECENT_DECISIONS_CAP)

        self._last_sec = 0
        self._last_step_ts: float | None = None
        self._last_step_had_carry = False

        # Live state
        self._active_layer = ""
        self._active_mind = self.driver_model
        self._planner_model = ""
        self._intent = ""
        self._commitment: dict[str, Any] | None = None
        self._commitment_strip = ""
        self._goal = ""
        self._errand = ""
        self._plan_epoch = 0
        self._plan_open = 0
        self._plan_total = 0
        self._planner_inflight = False
        self._planner_req_ts: float | None = None
        self._planner_trigger = ""
        self._last_dec_ms = 0.0
        self._last_sure: float | None = None
        self.last_decision_turn: int | None = None

        # Flush state
        self._version = 0
        self._flushed_version = -1
        self._last_flush_ts = -math.inf

    def _now_and_bucket(self) -> tuple[float, _Counters]:
        now = float(self._clock())
        sec = max(self._last_sec, int(now - self._t0))
        self._last_sec = sec
        slot = self._ring[sec % WINDOW_BUCKETS]
        if slot.sec != sec:
            slot.sec = sec
            slot.counts.reset()
        return now, slot.counts

    def _iso_at(self, now: float) -> str:
        ts = self._wall0 + max(0.0, now - self._t0)
        return datetime.fromtimestamp(ts, tz=UTC).isoformat(timespec="milliseconds")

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
    ) -> None:
        now, b = self._now_and_bucket()
        tot = max(0, int(total_frames or 0))
        gap = max(0, int(gap_frames or 0))
        stl = max(0, int(settle_frames or 0))
        ctrl = max(0, tot - gap)
        carry = bool(had_carry)
        dropped = carry and gap >= CARRY_DROP_GAP_FRAMES
        wall_ms = max(0.0, float(step_wall_ms or 0.0))
        obs_ms = max(0.0, float(obs_build_ms or 0.0))
        sh_ms = max(0.0, float(shot_ms or 0.0))
        lg_ms = max(0.0, float(log_io_ms or 0.0))

        if self._last_step_ts is None or (now - self._last_step_ts) > 5.0:
            cadence_ms = wall_ms
        else:
            cadence_ms = max(wall_ms, (now - self._last_step_ts) * 1000.0)
        self._last_step_ts = now
        self._last_step_had_carry = carry

        sim_ms = ctrl * (1000.0 / SHIM_FPS)
        overhead_ms = max(0.0, wall_ms - sim_ms)

        is_think = phase == "think"
        is_skill = actor == "skill"

        for c in (b, self._session):
            c.steps += 1
            c.controlled_frames += ctrl
            c.gap_frames += gap
            c.settle_frames += stl
            c.total_frames += tot
            if carry:
                c.carry_steps += 1
                if dropped:
                    c.carry_drops += 1
            if is_think:
                c.think_frames += tot
            if is_skill:
                c.skill_steps += 1

        self._step_samples.append((now, cadence_ms, overhead_ms, obs_ms, sh_ms, lg_ms))
        self._version += 1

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
        now, b = self._now_and_bucket()
        raw_layer = str(layer or "decision").strip()
        low_layer = raw_layer.casefold()
        norm_layer = _LAYER_NORMALIZE.get(low_layer, low_layer or "decision")

        model_str = str(model) if model is not None else ""
        lat_ms = max(0.0, float(latency_ms or 0.0))
        gap = max(0, int(gap_frames or 0))
        tok_in = max(0, int(tokens_in or 0))
        cost = max(0.0, float(cost_usd or 0.0))
        sure_val = float(sure) if isinstance(sure, (int, float)) and math.isfinite(sure) else None

        self._active_layer = norm_layer
        if model_str:
            self._active_mind = model_str
        elif not self._active_mind:
            self._active_mind = self.driver_model
        self._last_dec_ms = round(lat_ms, 1)
        self._last_sure = round(sure_val, 3) if sure_val is not None else None
        self._plan_open = max(0, int(plan_open or 0))
        self._plan_total = max(0, int(plan_total or 0))
        if goal is not None and str(goal) != "":
            self._goal = str(goal)
        elif goal is None and not self._goal:
            self._goal = ""
        if intent is not None:
            self._intent = str(intent) if intent else (str(why or "") if not self._intent else self._intent)
        if errand is not None and str(errand) != "":
            self._errand = str(errand)

        is_plan_hit = low_layer in ("plan", "plan_step", "plan_hit", "obvious")
        is_llm = low_layer in ("decision", "classic", "model", "llm", "situation", "tactician")
        is_arbiter = low_layer in ("arbiter", "preempt", "arbiter_preempt")
        is_reflex = low_layer == "reflex"
        is_onward = low_layer == "onward"
        is_vision = low_layer in ("vision", "vision_replan")
        is_fallback = low_layer == "fallback"

        reasked_same_turn = any(d["turn"] == int(turn) for d in self._recent_decisions)
        over_inc = max(0, int(overtaken or 0)) + (1 if reasked_same_turn and not overtaken else 0)

        for c in (b, self._session):
            c.arb_total += 1
            if is_plan_hit:
                c.plan_hits += 1
            elif is_llm:
                c.llm_calls += 1
            elif is_arbiter:
                c.arbiter_preempts += 1
            elif is_reflex:
                c.reflex_slices += 1
            elif is_onward:
                c.onward_steps += 1
            elif is_vision:
                c.vision_replans += 1
                if tok_in > 0 or lat_ms > 0.0:
                    c.llm_calls += 1
            elif is_fallback:
                c.fallbacks += 1
            c.arb_tokens_in += tok_in
            c.arb_cost_usd += cost
            if over_inc:
                c.overtaken += over_inc

        if is_llm or (is_vision and lat_ms > 0.0):
            self._llm_wait_samples.append((now, lat_ms))
        if sure_val is not None:
            self._sure_samples.append((now, sure_val))

        if isinstance(action, dict):
            act_dict = dict(action)
        elif action is None:
            act_dict = {}
        else:
            act_dict = {"type": str(action)}

        if carry_dropped is None:
            dropped = bool(self._last_step_had_carry and gap >= CARRY_DROP_GAP_FRAMES)
        else:
            dropped = bool(carry_dropped)

        entry = {
            "turn": int(turn),
            "at": str(at) if at else self._iso_at(now),
            "t_ms": int(t_ms) if t_ms is not None else int(round((now - self._t0) * 1000.0)),
            "why": str(why or ""),
            "layer": norm_layer,
            "model": model_str,
            "latency_ms": round(lat_ms, 1),
            "gap_frames": gap,
            "carry_dropped": dropped,
            "sure": round(sure_val, 3) if sure_val is not None else None,
            "action": act_dict,
            "action_label": _format_action_label(act_dict),
            "outcome": "",
            "frames_run": 0,
        }

        for existing in reversed(self._recent_decisions):
            if existing["turn"] == int(turn):
                existing.update(entry)
                break
        else:
            self._recent_decisions.append(entry)

        self.last_decision_turn = int(turn)
        self._version += 1

    def on_decision_outcome(
        self,
        turn: int,
        outcome: str | None = "",
        frames_run: int = 0,
    ) -> None:
        target = int(turn)
        out_str = str(outcome or "")
        frames = max(0, int(frames_run or 0))
        for entry in reversed(self._recent_decisions):
            if entry["turn"] == target:
                entry["outcome"] = out_str
                entry["frames_run"] = frames
                self._version += 1
                return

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
        now, b = self._now_and_bucket()
        ev = str(event or "").strip().casefold()
        if epoch:
            self._plan_epoch = int(epoch)
        if model:
            self._planner_model = str(model)
        why = str(reason or "").strip()
        err = str(error or "").strip()

        if ev == "request":
            self._planner_inflight = True
            self._planner_req_ts = now
            if why:
                self._planner_trigger = why
            for c in (b, self._session):
                c.planner_calls += 1
                if why:
                    c.planner_triggers[why] = c.planner_triggers.get(why, 0) + 1
        elif ev == "done":
            self._planner_inflight = False
            self._planner_req_ts = None
            lat = max(0.0, float(latency_ms or 0.0))
            qwait = max(0.0, float(queue_wait_ms or 0.0))
            tin = max(0, int(tokens_in or 0))
            tout = max(0, int(tokens_out or 0))
            cost = max(0.0, float(cost_usd or 0.0))
            for c in (b, self._session):
                if c.planner_calls == 0:
                    c.planner_calls = 1
                if err:
                    c.planner_errors += 1
                c.planner_tokens_in += tin
                c.planner_tokens_out += tout
                c.planner_cost_usd += cost
            self._planner_samples.append((now, lat, qwait))
        elif ev == "timeout":
            self._planner_inflight = False
            self._planner_req_ts = None
            lat = max(0.0, float(latency_ms or 0.0))
            qwait = max(0.0, float(queue_wait_ms or 0.0))
            tin = max(0, int(tokens_in or 0))
            tout = max(0, int(tokens_out or 0))
            cost = max(0.0, float(cost_usd or 0.0))
            for c in (b, self._session):
                if c.planner_calls == 0:
                    c.planner_calls = 1
                c.planner_timeouts += 1
                c.planner_tokens_in += tin
                c.planner_tokens_out += tout
                c.planner_cost_usd += cost
            if lat > 0.0 or qwait > 0.0:
                self._planner_samples.append((now, lat, qwait))
        elif ev == "invalidate":
            self._planner_inflight = False
            self._planner_req_ts = None
            for c in (b, self._session):
                c.planner_invalidations += 1

        self._version += 1

    def on_stand_by(self, stood_s: float, why: str = "stood_by") -> None:
        _now, b = self._now_and_bucket()
        dur = max(0.0, float(stood_s or 0.0))
        b.stand_by_s += dur
        self._session.stand_by_s += dur
        self._active_layer = "think"
        self._version += 1

    def on_overtaken(self, why: str = "") -> None:
        _now, b = self._now_and_bucket()
        b.overtaken += 1
        self._session.overtaken += 1
        self._version += 1

    def _window_counters(self, now: float) -> tuple[float, _Counters]:
        cur_sec = max(self._last_sec, int(now - self._t0))
        agg = _Counters()
        oldest_sec: int | None = None
        for slot in self._ring:
            if slot.sec >= 0 and (cur_sec - slot.sec) < WINDOW_BUCKETS:
                agg.add_from(slot.counts)
                oldest_sec = slot.sec if oldest_sec is None else min(oldest_sec, slot.sec)
        elapsed = max(0.0, now - self._t0)
        span_s = round(min(float(WINDOW_BUCKETS), elapsed), 1)
        return span_s, agg

    def _build_loop(
        self,
        c: _Counters,
        samples: Iterable[tuple[float, float, float, float, float, float]],
    ) -> dict[str, Any]:
        cad, ovh, obs, sht, lio = [], [], [], [], []
        for _ts, ca, ov, ob, sh, lg in samples:
            cad.append(ca)
            ovh.append(ov)
            obs.append(ob)
            sht.append(sh)
            lio.append(lg)
        duty = _pct(c.controlled_frames, c.total_frames, empty=100.0)
        gap = _pct(c.gap_frames, c.total_frames, empty=0.0)
        carry_cont = _pct(c.carry_steps - c.carry_drops, c.carry_steps, empty=100.0)
        play_s = max(0, c.total_frames - c.think_frames) / SHIM_FPS
        pause_s = max(c.think_frames / SHIM_FPS, c.stand_by_s)
        think_pct = _pct(pause_s, play_s + pause_s, empty=0.0)
        return {
            "steps": c.steps,
            "controlled_frames": c.controlled_frames,
            "gap_frames": c.gap_frames,
            "settle_frames": c.settle_frames,
            "total_frames": c.total_frames,
            "duty_cycle_pct": duty,
            "gap_pct": gap,
            "cadence_p50_ms": _percentile(cad, 0.50),
            "cadence_p95_ms": _percentile(cad, 0.95),
            "step_overhead_p50_ms": _percentile(ovh, 0.50),
            "step_overhead_p95_ms": _percentile(ovh, 0.95),
            "obs_build_p50_ms": _percentile(obs, 0.50),
            "obs_build_p95_ms": _percentile(obs, 0.95),
            "shot_p50_ms": _percentile(sht, 0.50),
            "shot_p95_ms": _percentile(sht, 0.95),
            "log_io_p50_ms": _percentile(lio, 0.50),
            "log_io_p95_ms": _percentile(lio, 0.95),
            "carry_steps": c.carry_steps,
            "carry_drops": c.carry_drops,
            "carry_continuity_pct": carry_cont,
            "think_frames": c.think_frames,
            "stand_by_s": round(c.stand_by_s, 2),
            "think_pause_pct": think_pct,
        }

    def _build_layers(
        self,
        c: _Counters,
        planner_samples: Iterable[tuple[float, float, float]],
        llm_samples: Iterable[tuple[float, float]],
        sure_samples: Iterable[tuple[float, float]],
    ) -> dict[str, Any]:
        plat, pqw = [], []
        for _ts, lat, qw in planner_samples:
            plat.append(lat)
            pqw.append(qw)
        lwait = [lat for _ts, lat in llm_samples]
        sures = [s for _ts, s in sure_samples]
        return {
            "planner": {
                "model": self._planner_model,
                "calls": c.planner_calls,
                "errors": c.planner_errors,
                "timeouts": c.planner_timeouts,
                "invalidations": c.planner_invalidations,
                "latency_p50_ms": _percentile(plat, 0.50),
                "latency_p95_ms": _percentile(plat, 0.95),
                "queue_wait_p50_ms": _percentile(pqw, 0.50),
                "tokens_in": c.planner_tokens_in,
                "tokens_out": c.planner_tokens_out,
                "cost_usd": round(c.planner_cost_usd, 6),
                "triggers": dict(c.planner_triggers),
            },
            "arbiter_situation": {
                "total": c.arb_total,
                "plan_hits": c.plan_hits,
                "llm_calls": c.llm_calls,
                "arbiter_preempts": c.arbiter_preempts,
                "plan_hit_rate_pct": _pct(c.plan_hits, c.arb_total, empty=0.0),
                "llm_wait_p50_ms": _percentile(lwait, 0.50),
                "llm_wait_p95_ms": _percentile(lwait, 0.95),
                "sure_p50": _percentile_opt(sures, 0.50, digits=3),
                "tokens_in": c.arb_tokens_in,
                "cost_usd": round(c.arb_cost_usd, 6),
                "overtaken": c.overtaken,
            },
            "overrides": {
                "reflex_slices": c.reflex_slices,
                "onward_steps": c.onward_steps,
                "skill_steps": c.skill_steps,
                "vision_replans": c.vision_replans,
                "fallbacks": c.fallbacks,
            },
        }

    def on_commitment_change(
        self, *, event: str, turn: int, quest: str | None = None, expedition_id: str | None = None,
        site: str = "", phase: str = "", milestone: str = "", blocker: str = "",
        untried_ways: Sequence[str] = (), reason: str = "", **extra: Any,
    ) -> None:
        """Project transitions only. The pilot owns acceptance, persistence and recovery."""
        if event not in _COMMITMENT_EVENTS:
            return
        previous = self._commitment or {}
        identity = _bounded(expedition_id, 128)
        if (event == "acquire" or previous.get("event") in ("close", "surrender")
                or (identity and identity != previous.get("expedition_id"))):
            previous = {}
        ways = () if isinstance(untried_ways, str) else untried_ways or ()
        detail = {
            "event": event, "turn": turn,
            "expedition_id": identity or previous.get("expedition_id"),
            "quest": _bounded(quest, 160) or previous.get("quest"),
            "site": _bounded(site, 144) or previous.get("site", ""),
            "phase": _bounded(phase, 80),
            "milestone": _bounded(milestone, 240) or previous.get("milestone", ""),
            "blocker": _bounded(blocker, 208),
            "untried_ways": [_bounded(way, 112) for way in islice(ways, 3) if isinstance(way, str)],
            "reason": _bounded(reason, 288),
            "way_left": _bounded(extra.get("way_left"), 144),
            "way_back_later": _bounded(extra.get("way_back_later"), 144),
        }
        history = previous.get("history", [])
        entry = {"turn": turn, "event": event, "reason": _bounded(reason or blocker or milestone, 128)}
        detail["history"] = [*history[-3:], entry]
        self._commitment = detail
        if event in ("surrender", "close"):
            self._commitment_strip = ""
        else:
            stage = detail["phase"] or event
            parts = (detail["site"] or detail["quest"], stage.replace("_", " "),
                     detail["blocker"] or detail["milestone"])
            self._commitment_strip = _bounded(" · ".join(filter(None, parts)), 136)
        self._version += 1

    def card_summary(self) -> dict[str, Any]:
        now = float(self._clock())
        _span_s, c60 = self._window_counters(now)
        cutoff = now - float(WINDOW_BUCKETS)
        step_60 = [s for s in self._step_samples if s[0] >= cutoff]
        loop_60 = self._build_loop(c60, step_60)
        health = _compute_health(
            loop_60["duty_cycle_pct"],
            loop_60["think_pause_pct"],
            loop_60["carry_drops"],
        )
        return {
            "health": health,
            "active_layer": self._active_layer,
            "active_mind": self._active_mind,
            "intent": self._intent,
            "goal": self._goal,
            "plan_open": self._plan_open,
            "plan_total": self._plan_total,
            "planner_inflight": self._planner_inflight,
            "duty_cycle_60s_pct": loop_60["duty_cycle_pct"],
            "gap_60s_pct": loop_60["gap_pct"],
            "step_cadence_ms": loop_60["cadence_p50_ms"],
            "last_dec_ms": self._last_dec_ms,
            "think_60s_pct": loop_60["think_pause_pct"],
            "carry_drops_60s": loop_60["carry_drops"],
            **({"commitment": self._commitment_strip} if self._commitment_strip else {}),
        }

    def snapshot(self) -> dict[str, Any]:
        now = float(self._clock())
        span_60s, c60 = self._window_counters(now)
        cutoff = now - float(WINDOW_BUCKETS)
        loop_60 = self._build_loop(c60, (s for s in self._step_samples if s[0] >= cutoff))
        layers_60 = self._build_layers(
            c60,
            (s for s in self._planner_samples if s[0] >= cutoff),
            (s for s in self._llm_wait_samples if s[0] >= cutoff),
            (s for s in self._sure_samples if s[0] >= cutoff),
        )
        loop_sess = self._build_loop(self._session, self._step_samples)
        layers_sess = self._build_layers(
            self._session,
            self._planner_samples,
            self._llm_wait_samples,
            self._sure_samples,
        )
        health = _compute_health(
            loop_60["duty_cycle_pct"],
            loop_60["think_pause_pct"],
            loop_60["carry_drops"],
        )
        wait_ms = (
            round(max(0.0, (now - self._planner_req_ts) * 1000.0), 1)
            if self._planner_inflight and self._planner_req_ts is not None
            else 0.0
        )
        return {
            "schema": SCHEMA,
            "session_id": self.session_id,
            "updated_at": self._iso_at(now),
            "decision_mode": self.decision_mode,
            "live": {
                "health": health,
                "active_layer": self._active_layer,
                "active_mind": self._active_mind,
                "planner_model": self._planner_model,
                "intent": self._intent,
                "goal": self._goal,
                "errand": self._errand,
                "plan_epoch": self._plan_epoch,
                "plan_open": self._plan_open,
                "plan_total": self._plan_total,
                "planner_inflight": self._planner_inflight,
                "planner_wait_ms": wait_ms,
                "planner_trigger": self._planner_trigger,
                "last_dec_ms": self._last_dec_ms,
                "last_sure": self._last_sure,
                **({"commitment": deepcopy(self._commitment)} if self._commitment else {}),
            },
            "window_60s": {
                "span_s": span_60s,
                "loop": loop_60,
                "layers": layers_60,
            },
            "session": {
                "span_s": round(max(0.0, now - self._t0), 1),
                "loop": loop_sess,
                "layers": layers_sess,
            },
            "recent_decisions": [dict(d) for d in self._recent_decisions],
        }

    def flush_json(self, path: Path, *, force: bool = False) -> bool:
        """Atomically publish `snapshot()` to `path` (`<= 1 Hz` non-blocking unless `force`)."""
        dst = Path(path)
        now = float(self._clock())
        if not force:
            if (now - self._last_flush_ts) < 1.0:
                return False
            if self._version == self._flushed_version:
                return False
        elif self._version == self._flushed_version and dst.is_file():
            return False

        payload = json.dumps(self.snapshot(), separators=(",", ":"), ensure_ascii=False).encode("utf-8")
        if not publish_snapshot(dst, payload, retry=force):
            return False

        self._flushed_version = self._version
        self._last_flush_ts = now
        return True
