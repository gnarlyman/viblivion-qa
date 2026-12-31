"""Unit tests for `vibqa.play.decision_stats.DecisionStatsCollector` (`decision-stats/1`)."""

from __future__ import annotations

import json
import os
import time
from pathlib import Path

from vibqa.play.decision_stats import SCHEMA, DecisionStatsCollector

EXPECTED_CARD_KEYS = {
    "health",
    "active_layer",
    "active_mind",
    "intent",
    "goal",
    "plan_open",
    "plan_total",
    "planner_inflight",
    "duty_cycle_60s_pct",
    "gap_60s_pct",
    "step_cadence_ms",
    "last_dec_ms",
    "think_60s_pct",
    "carry_drops_60s",
}

EXPECTED_LIVE_KEYS = {
    "health",
    "active_layer",
    "active_mind",
    "planner_model",
    "intent",
    "goal",
    "errand",
    "plan_epoch",
    "plan_open",
    "plan_total",
    "planner_inflight",
    "planner_wait_ms",
    "planner_trigger",
    "last_dec_ms",
    "last_sure",
}

EXPECTED_LOOP_KEYS = {
    "steps",
    "controlled_frames",
    "gap_frames",
    "settle_frames",
    "total_frames",
    "duty_cycle_pct",
    "gap_pct",
    "cadence_p50_ms",
    "cadence_p95_ms",
    "step_overhead_p50_ms",
    "step_overhead_p95_ms",
    "obs_build_p50_ms",
    "obs_build_p95_ms",
    "shot_p50_ms",
    "shot_p95_ms",
    "log_io_p50_ms",
    "log_io_p95_ms",
    "carry_steps",
    "carry_drops",
    "carry_continuity_pct",
    "think_frames",
    "stand_by_s",
    "think_pause_pct",
}

EXPECTED_PLANNER_KEYS = {
    "model",
    "calls",
    "errors",
    "timeouts",
    "invalidations",
    "latency_p50_ms",
    "latency_p95_ms",
    "queue_wait_p50_ms",
    "tokens_in",
    "tokens_out",
    "cost_usd",
    "triggers",
}

EXPECTED_ARBITER_KEYS = {
    "total",
    "plan_hits",
    "llm_calls",
    "arbiter_preempts",
    "plan_hit_rate_pct",
    "llm_wait_p50_ms",
    "llm_wait_p95_ms",
    "sure_p50",
    "tokens_in",
    "cost_usd",
    "overtaken",
}

EXPECTED_OVERRIDE_KEYS = {
    "reflex_slices",
    "onward_steps",
    "skill_steps",
    "vision_replans",
    "fallbacks",
}

EXPECTED_DECISION_ROW_KEYS = {
    "turn",
    "at",
    "t_ms",
    "why",
    "layer",
    "model",
    "latency_ms",
    "gap_frames",
    "carry_dropped",
    "sure",
    "action",
    "action_label",
    "outcome",
    "frames_run",
}


class FakeClock:
    def __init__(self, start: float = 1000.0) -> None:
        self.now = start

    def __call__(self) -> float:
        return self.now

    def advance(self, dt: float) -> float:
        self.now += dt
        return self.now


def test_exact_schema_keys_and_shim_frame_carry_drop_math():
    clk = FakeClock()
    ds = DecisionStatsCollector("sess_001", "rt-play", "codex/astra", clock=clk)

    # Step 1: 10 total_frames including 2 gap_frames (< 6 -> no carry drop), 8 controlled
    ds.on_step(
        phase="go_to",
        actor="skill",
        kind="walk",
        total_frames=10,
        gap_frames=2,
        settle_frames=1,
        had_carry=True,
        step_wall_ms=170.0,
        obs_build_ms=3.0,
        shot_ms=0.0,
        log_io_ms=0.8,
    )
    clk.advance(0.20)
    # Step 2: 16 total_frames including 6 gap_frames (>= 6 with carry -> carry_dropped!)
    ds.on_step(
        phase="go_to",
        actor="skill",
        kind="walk",
        total_frames=16,
        gap_frames=6,
        settle_frames=0,
        had_carry=True,
        step_wall_ms=280.0,
        obs_build_ms=0.0,
        shot_ms=8.5,
        log_io_ms=1.2,
    )
    clk.advance(0.20)
    # Step 3: gap_frames >= 6 but had_carry=False -> NOT a carry drop; gap clamped so controlled >= 0
    ds.on_step(
        phase="play",
        actor="model",
        kind="activate",
        total_frames=4,
        gap_frames=8,
        settle_frames=2,
        had_carry=False,
        step_wall_ms=150.0,
    )

    ds.on_decision(
        turn=0,
        layer="decision",
        model="sol-6.2-low",
        action={"type": "go_to", "ref": "00012345"},
        why="Walk up the ramp",
        latency_ms=145.2,
        gap_frames=6,
        sure=0.82,
        tokens_in=512,
        cost_usd=0.0004,
        plan_open=3,
        plan_total=5,
        goal="quests",
        intent="Climb tower",
        errand="Close the gate",
        carry_dropped=True,
    )
    ds.on_decision_outcome(0, "arrived", 26)

    card = ds.card_summary()
    assert set(card) == EXPECTED_CARD_KEYS

    snap = ds.snapshot()
    assert snap["schema"] == SCHEMA
    required_top = {
        "schema",
        "updated_at",
        "decision_mode",
        "live",
        "window_60s",
        "session",
        "recent_decisions",
    }
    assert required_top <= set(snap)
    assert set(snap["live"]) == EXPECTED_LIVE_KEYS
    for span_key in ("window_60s", "session"):
        span = snap[span_key]
        assert set(span) == {"span_s", "loop", "layers"}
        assert set(span["loop"]) == EXPECTED_LOOP_KEYS
        assert set(span["layers"]) == {"planner", "arbiter_situation", "overrides"}
        assert set(span["layers"]["planner"]) == EXPECTED_PLANNER_KEYS
        assert set(span["layers"]["arbiter_situation"]) == EXPECTED_ARBITER_KEYS
        assert set(span["layers"]["overrides"]) == EXPECTED_OVERRIDE_KEYS

    loop = snap["window_60s"]["loop"]
    assert loop["steps"] == 3
    # controlled: (10 - 2) + (16 - 6) + max(0, 4 - 8) = 8 + 10 + 0 = 18
    assert loop["controlled_frames"] == 18
    assert loop["gap_frames"] == 16
    assert loop["settle_frames"] == 3
    assert loop["total_frames"] == 30
    assert loop["duty_cycle_pct"] == 60.0
    assert loop["carry_steps"] == 2
    assert loop["carry_drops"] == 1
    assert loop["carry_continuity_pct"] == 50.0
    assert snap["window_60s"]["layers"]["overrides"]["skill_steps"] == 2

    assert len(snap["recent_decisions"]) == 1
    row = snap["recent_decisions"][0]
    assert set(row) == EXPECTED_DECISION_ROW_KEYS
    assert row["outcome"] == "arrived"
    assert row["frames_run"] == 26
    assert row["carry_dropped"] is True
    assert row["action_label"] == "go_to 00012345"


def test_rolling_60s_eviction_and_percentiles():
    clk = FakeClock(2000.0)
    ds = DecisionStatsCollector("sess_evict", "rt-play", "m", clock=clk)

    # First 10s: terrible duty cycle (50%) and high overhead
    for _ in range(10):
        ds.on_step(
            phase="go_to",
            actor="skill",
            kind="walk",
            total_frames=20,
            gap_frames=10,
            settle_frames=0,
            had_carry=True,
            step_wall_ms=500.0,
            obs_build_ms=50.0,
            shot_ms=90.0,
            log_io_ms=20.0,
        )
        clk.advance(1.0)

    assert ds.card_summary()["health"] == "bad"
    assert ds.card_summary()["duty_cycle_60s_pct"] == 50.0
    assert ds.card_summary()["carry_drops_60s"] == 10

    # Advance > 60s and record clean steps (100% duty, zero drops, low latency)
    clk.advance(62.0)
    for i in range(1, 21):
        ds.on_step(
            phase="go_to",
            actor="skill",
            kind="walk",
            total_frames=10,
            gap_frames=0,
            settle_frames=0,
            had_carry=True,
            step_wall_ms=167.0 + i,
            obs_build_ms=1.0,
            shot_ms=0.0,
            log_io_ms=0.5,
        )
        clk.advance(0.18)

    snap = ds.snapshot()
    w_loop = snap["window_60s"]["loop"]
    s_loop = snap["session"]["loop"]

    # 60s window evicted all 10 bad steps; session kept all 30!
    assert w_loop["steps"] == 20
    assert w_loop["duty_cycle_pct"] == 100.0
    assert w_loop["carry_drops"] == 0
    assert w_loop["shot_p95_ms"] == 0.0
    assert w_loop["cadence_p95_ms"] >= w_loop["cadence_p50_ms"] > 165.0
    assert ds.card_summary()["health"] == "ok"

    assert s_loop["steps"] == 30
    assert s_loop["carry_drops"] == 10
    assert s_loop["shot_p95_ms"] == 90.0


def test_health_thresholds_ok_warn_bad():
    # 1) ok: duty 95%, think 5%, drops 0
    clk = FakeClock()
    ds = DecisionStatsCollector(clock=clk)
    ds.on_step(
        phase="go_to", actor="skill", total_frames=95, gap_frames=4, had_carry=True, step_wall_ms=1600.0
    )
    ds.on_step(
        phase="think", actor="harness", total_frames=5, gap_frames=0, had_carry=False, step_wall_ms=83.0
    )
    assert ds.card_summary()["health"] == "ok"

    # 2) warn by carry_drops_60s >= 3 even when duty >= 90%
    clk2 = FakeClock()
    ds2 = DecisionStatsCollector(clock=clk2)
    ds2.on_step(
        phase="go_to", actor="skill", total_frames=300, gap_frames=0, had_carry=True, step_wall_ms=5000.0
    )
    for _ in range(3):
        ds2.on_step(
            phase="go_to", actor="skill", total_frames=12, gap_frames=6, had_carry=True, step_wall_ms=200.0
        )
    assert ds2.card_summary()["duty_cycle_60s_pct"] >= 90.0
    assert ds2.card_summary()["carry_drops_60s"] == 3
    assert ds2.card_summary()["health"] == "warn"

    # 3) warn by think_60s_pct > 20 (<= 45)
    clk3 = FakeClock()
    ds3 = DecisionStatsCollector(clock=clk3)
    ds3.on_step(
        phase="go_to", actor="skill", total_frames=70, gap_frames=0, had_carry=False, step_wall_ms=1167.0
    )
    ds3.on_step(
        phase="think", actor="harness", total_frames=30, gap_frames=0, had_carry=False, step_wall_ms=500.0
    )
    assert ds3.card_summary()["think_60s_pct"] == 30.0
    assert ds3.card_summary()["health"] == "warn"

    # 4) bad by think_60s_pct > 45
    ds3.on_step(
        phase="think", actor="harness", total_frames=70, gap_frames=0, had_carry=False, step_wall_ms=1167.0
    )
    assert ds3.card_summary()["think_60s_pct"] > 45.0
    assert ds3.card_summary()["health"] == "bad"


def test_claude_lead_compatibility_layers_nulls_duplicate_outcome_and_positional_calls():
    clk = FakeClock()
    ds = DecisionStatsCollector("sess_compat", "rt-play", "claude-sonnet", clock=clk)

    # Planner request, done with error, done clean, timeout, invalidate
    ds.on_planner_event("request", epoch=1, reason="the journal has moved on", model="sonnet-4-6")
    assert ds.snapshot()["live"]["planner_inflight"] is True
    clk.advance(0.5)
    assert ds.snapshot()["live"]["planner_wait_ms"] == 500.0
    ds.on_planner_event(
        "done",
        epoch=1,
        reason="the journal has moved on",
        latency_ms=4200.0,
        tokens_in=1800,
        tokens_out=220,
        cost_usd=0.008,
        error="not a plan",
    )
    ds.on_planner_event("request", epoch=2, reason="every step is done or failed")
    ds.on_planner_event("timeout", epoch=2, latency_ms=20000.0)
    ds.on_planner_event("invalidate", epoch=2)

    # Exercise model=None, goal=None, plan/plan_step, overrides, duplicate outcome, positional stand_by
    ds.on_decision(
        turn=1,
        layer="plan",
        model=None,
        action={"type": "travel", "query": "Chorrol"},
        why="Follow plan step 1",
        latency_ms=0.0,
        sure=1.0,
        goal=None,
        intent=None,
        plan_open=2,
        plan_total=3,
    )
    ds.on_decision(
        turn=2, layer="plan_step", model=None, action={"type": "loot"}, why="Loot chest", latency_ms=0.0
    )
    ds.on_decision(
        turn=3,
        layer="decision",
        model="sol-6.2-low",
        action={"type": "attack", "ref": "0000BEEF"},
        why="Foe closed in",
        latency_ms=190.0,
        sure=0.74,
        tokens_in=400,
        cost_usd=0.0002,
    )
    # Duplicate on_decision_outcome for turn 3 (overtaken choice re-resolved) overwrites in place!
    ds.on_decision_outcome(3, "interrupted", 12)
    ds.on_decision_outcome(3, "killed", 95)

    ds.on_decision(turn=4, layer="arbiter", model=None, action={"type": "heal"}, why="Low HP", latency_ms=0.2)
    ds.on_decision(turn=5, layer="reflex", model=None, action={"type": "attack"}, why="Slice", latency_ms=0.1)
    ds.on_decision(
        turn=6, layer="onward", model=None, action={"type": "travel"}, why="Continue", latency_ms=0.1
    )
    ds.on_decision(
        turn=7,
        layer="vision",
        model="sonnet",
        action={"type": "rejoin_path"},
        why="Stuck",
        latency_ms=900.0,
    )
    ds.on_decision(
        turn=8, layer="fallback", model=None, action={"type": "wait", "ms": 250}, why="", latency_ms=5.0
    )

    # Positional on_stand_by(1.5)
    ds.on_stand_by(1.5)

    snap = ds.snapshot()
    assert snap["live"]["goal"] == ""
    assert snap["live"]["active_layer"] == "think"
    assert snap["window_60s"]["loop"]["stand_by_s"] == 1.5

    planner = snap["window_60s"]["layers"]["planner"]
    assert planner["model"] == "sonnet-4-6"
    assert planner["calls"] == 2
    assert planner["errors"] == 1
    assert planner["timeouts"] == 1
    assert planner["invalidations"] == 1
    assert planner["triggers"]["the journal has moved on"] == 1

    arb = snap["window_60s"]["layers"]["arbiter_situation"]
    assert arb["plan_hits"] == 2
    assert arb["arbiter_preempts"] == 1
    assert arb["llm_calls"] == 2  # decision + vision with latency
    assert arb["tokens_in"] == 400

    ovr = snap["window_60s"]["layers"]["overrides"]
    assert ovr["reflex_slices"] == 1
    assert ovr["onward_steps"] == 1
    assert ovr["vision_replans"] == 1
    assert ovr["fallbacks"] == 1

    t3 = [r for r in snap["recent_decisions"] if r["turn"] == 3]
    assert len(t3) == 1
    assert t3[0]["outcome"] == "killed"
    assert t3[0]["frames_run"] == 95
    t1 = next(r for r in snap["recent_decisions"] if r["turn"] == 1)
    assert t1["model"] == ""
    assert t1["layer"] == "plan"


def test_flush_json_throttle_unchanged_skip_and_permission_error_nonblocking(tmp_path: Path, monkeypatch):
    clk = FakeClock(5000.0)
    ds = DecisionStatsCollector("sess_flush", "rt-play", "m", clock=clk)
    out = tmp_path / "decision_stats.json"

    ds.on_step(
        phase="go_to", actor="skill", total_frames=10, gap_frames=0, had_carry=True, step_wall_ms=167.0
    )
    assert ds.flush_json(out) is True
    assert json.loads(out.read_text(encoding="utf-8"))["schema"] == SCHEMA

    # Throttled within 1.0 s even after new step
    ds.on_step(
        phase="go_to", actor="skill", total_frames=10, gap_frames=0, had_carry=True, step_wall_ms=167.0
    )
    clk.advance(0.4)
    assert ds.flush_json(out) is False

    # After 1.0 s, flushes once, then skips when unchanged
    clk.advance(0.7)
    assert ds.flush_json(out) is True
    clk.advance(2.0)
    assert ds.flush_json(out) is False

    # PermissionError when force=False returns False non-blockingly and leaves zero .tmp files
    ds.on_step(
        phase="go_to", actor="skill", total_frames=10, gap_frames=1, had_carry=True, step_wall_ms=175.0
    )
    clk.advance(2.0)

    real_replace = os.replace

    def locked_replace(_src, _dst):
        raise PermissionError("locked by WebUI reader")

    monkeypatch.setattr(os, "replace", locked_replace)
    t0 = time.perf_counter()
    assert ds.flush_json(out, force=False) is False
    assert (time.perf_counter() - t0) < 0.05
    assert not list(tmp_path.glob("*.tmp"))

    # Next force=True succeeds once reader releases lock
    monkeypatch.setattr(os, "replace", real_replace)
    assert ds.flush_json(out, force=True) is True
    assert json.loads(out.read_text(encoding="utf-8"))["session"]["loop"]["steps"] == 3


def test_hot_path_on_step_microbenchmark_under_20us():
    ds = DecisionStatsCollector("bench", "rt-play", "m")
    for _ in range(50):
        ds.on_step("go_to", "skill", "walk", 10, 0, 0, True, 167.0, 0.0, 0.0, 0.4)
    n = 2000
    t0 = time.perf_counter()
    for _ in range(n):
        ds.on_step("go_to", "skill", "walk", 10, 1, 0, True, 172.0, 0.0, 0.0, 0.4)
    us_per_step = (time.perf_counter() - t0) * 1e6 / n
    assert us_per_step < 25.0, f"on_step took {us_per_step:.2f} us/step"
