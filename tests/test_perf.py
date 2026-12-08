"""H-42: live real-fps readout and fps history for regression hunting."""

from __future__ import annotations

import json
from pathlib import Path

from vibqa.perf import (
    LiveFps,
    annotate_concurrency,
    concurrency_bucket,
    find_regressions,
    perf_rows,
    run_fps,
)
from vibqa.runners.viblivion_runner import _shim_live_frame


def test_live_fps_rolling_window_timeline_and_summary() -> None:
    m = LiveFps(window_s=5.0, timeline_every_s=5.0)
    assert m.update(0.0, 0) is None  # no frames counted yet (boot)
    for s in range(1, 31):  # 100 fps for 30 s
        m.update(float(s), 100 * s)
    assert m.fps == 100.0
    for s in range(31, 41):  # then 50 fps; the 5 s window follows it
        m.update(float(s), 3000 + 50 * (s - 30))
    assert m.fps == 50.0
    assert [p[0] for p in m.timeline] == [
        2.0,
        7.0,
        12.0,
        17.0,
        22.0,
        27.0,
        32.0,
        37.0,
    ]  # first rate needs two samples
    sm = m.summary(wall_s=42.0, frames=3500)
    assert sm["real_fps"] == round(3500 / 42.0, 1)
    assert sm["counting_fps"] == round((3500 - 100) / 39.0, 1)
    assert sm["fps_median"] > sm["fps_p10"]
    m.update(41.0, 10)  # frame counter restarted: no negative rate
    assert m.fps is not None and m.fps >= 0


def test_concurrency_from_overlapping_run_spans() -> None:
    runs = [
        {"id": 1, "started_at": "2026-12-07T10:00:00+00:00", "finished_at": "2026-12-07T10:01:40+00:00"},
        {"id": 2, "started_at": "2026-12-07T10:00:50+00:00", "finished_at": "2026-12-07T10:05:00+00:00"},
        {"id": 3, "started_at": "2026-12-07T10:01:00+00:00", "finished_at": "2026-12-07T10:01:10+00:00"},
        {"id": 4, "started_at": "2026-12-07T11:00:00+00:00", "finished_at": "2026-12-07T11:00:30+00:00"},
    ]
    annotate_concurrency(runs, runs)
    # run 1 (100 s): run 2 overlaps 50 s, run 3 overlaps 10 s -> 1 + 60/100; peak 3 games
    assert runs[0]["concurrency"] == {"mean": 1.6, "max": 3}
    assert runs[3]["concurrency"] == {"mean": 1.0, "max": 1}
    assert concurrency_bucket(1.0) == "solo" and concurrency_bucket(1.6) == "2-4"
    assert concurrency_bucket(8.0) == "5-8" and concurrency_bucket(9.2) == "9+"


def test_run_fps_prefers_recorded_throughput_and_backfills_old_runs() -> None:
    assert run_fps({"frames_run": 1000, "summary": {"wall_seconds": 20.0}}) == 50.0
    assert (
        run_fps({"frames_run": 1000, "summary": {"wall_seconds": 20.0, "throughput": {"real_fps": 48.0}}})
        == 48.0
    )
    assert run_fps({"frames_run": 0, "summary": {"wall_seconds": 20.0}}) is None


def _run(i: int, fps: float, build: int, engine: str = "viblivion", minute: int | None = None) -> dict:
    m = minute if minute is not None else i * 2
    return {
        "id": i,
        "scenario_name": "s_x",
        "engine_kind": engine,
        "build_id": build,
        "status": "ok",
        "started_at": f"2026-12-07T10:{m:02d}:00+00:00",
        "finished_at": f"2026-12-07T10:{m:02d}:40+00:00",
        "frames_run": int(fps * 40),
        "summary": {"wall_seconds": 40.0, "harness_mode": "shim"},
    }


def test_regressions_need_two_runs_and_compare_builds_for_viblivion() -> None:
    builds = {1: {"label": "old"}, 2: {"label": "new"}}
    # Same build, one slow run among fast ones: speed variance, not a regression.
    same = [_run(i, f, 1) for i, f in enumerate([300, 310, 305, 60], start=1)]
    assert find_regressions(perf_rows(same, same, builds)) == []
    # Build 2's median is 50% below build 1's, over two runs each: flagged.
    two = [_run(i, f, b) for i, (f, b) in enumerate([(300, 1), (310, 1), (150, 2), (155, 2)], start=1)]
    regs = find_regressions(perf_rows(two, two, builds))
    assert len(regs) == 1
    assert (
        regs[0]["kind"] == "build"
        and regs[0]["build_label"] == "new"
        and regs[0]["baseline_build_label"] == "old"
    )
    assert regs[0]["delta_pct"] < -45
    # A single run of the new build is not enough.
    one = two[:3]
    assert find_regressions(perf_rows(one, one, builds)) == []


def test_retail_regressions_use_recent_runs() -> None:
    builds = {9: {"label": "retail"}}
    rs = [_run(i, f, 9, engine="retail") for i, f in enumerate([50, 49, 51, 50, 20, 21], start=1)]
    regs = find_regressions(perf_rows(rs, rs, builds))
    assert len(regs) == 1 and regs[0]["kind"] == "recent" and regs[0]["run_ids"] == [5, 6]
    ok = [_run(i, f, 9, engine="retail") for i, f in enumerate([50, 49, 51, 50, 20, 50], start=1)]
    assert find_regressions(perf_rows(ok, ok, builds)) == []


def test_retail_frame_sleep_runs_are_a_separate_group(tmp_path: Path) -> None:
    """H-44: Retail without the 16 ms frame sleep is ~4x faster; normal runs must not look slow beside it."""
    from vibqa.db import Database

    db = Database(tmp_path / "v.sqlite")
    db.init_schema()
    db.sync_scenarios_from_index(
        [{"name": "s_x", "subsystem": "t", "intent": "t", "status": "confirmed", "exit_frame": 1800,
          "shot_frames": [900], "world_anchor_frame": 750, "owner_note": "", "source_sha256": "x"}]
    )
    b = db.create_build(engine_kind="retail", label="retail")
    speeds = [(50, None), (49, None), (190, 0), (195, 0), (200, 0), (51, None), (50, None)]
    for fps, frame_ms in speeds:
        rid = db.create_run(build_id=b, engine_kind="retail", scenario_name="s_x")
        summary = {"wall_seconds": 40.0, "throughput": {"real_fps": fps}}
        if frame_ms is not None:
            summary["capture_inputs"] = {"frame_ms": frame_ms}
        db.finish_run(rid, status="ok", frames_run=int(fps * 40), summary=summary)
    runs = db.run_perf_rows()
    modes = [r["summary"]["harness_mode"] for r in runs]
    assert modes == ["", "", "frame_ms=0", "frame_ms=0", "frame_ms=0", "", ""]
    builds = {b: {"label": "retail"}}
    rows = perf_rows(runs, runs, builds)
    assert {r["harness_mode"] for r in rows} == {"", "frame_ms=0"}
    assert find_regressions(rows) == []  # the last two normal runs are compared with normal runs only


def test_shim_live_frame_reads_the_last_complete_line(tmp_path: Path) -> None:
    p = tmp_path / "shim_state.jsonl"
    assert _shim_live_frame(p) == 0
    lines = [json.dumps({"frame": f, "mode": 1, "pos": [0.0, 0.0, 0.0]}) for f in range(800, 1400)]
    p.write_text("\n".join(lines) + '\n{"frame": 1400, "mo', encoding="utf-8")  # last line half-written
    assert _shim_live_frame(p) == 1399
