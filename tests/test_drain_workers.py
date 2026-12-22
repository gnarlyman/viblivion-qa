"""H-170: plumbing of the shim's opt-in worker drain (`--drain-workers`, VIBQA_DRAIN=1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from test_thread_sched import FAKE_RVAS, _make_env

from vibqa.config import DEFAULT_REPO_ROOT

DRAIN_RVAS = {**FAKE_RVAS, "harness_tick": 0x3E1BE0, "harness_tick_size": 0x15DF}


def test_resolve_drain_workers_and_conflict() -> None:
    from vibqa.runners.viblivion_runner import (
        DEFAULT_DRAIN_WORKERS,
        check_drain_workers_conflict,
        resolve_drain_workers,
    )

    assert DEFAULT_DRAIN_WORKERS is False
    assert resolve_drain_workers(DRAIN_RVAS, drain_workers=True, is_shim=True) == (True, [])
    assert resolve_drain_workers(DRAIN_RVAS, drain_workers=False, is_shim=True) == (False, [])
    assert resolve_drain_workers(DRAIN_RVAS, drain_workers=True, is_shim=False) == (False, [])
    no_tick = {k: v for k, v in DRAIN_RVAS.items() if not k.startswith("harness_tick")}
    assert resolve_drain_workers(no_tick, drain_workers=True, is_shim=True) == (
        False,
        ["harness_tick", "harness_tick_size"],
    )
    no_procs = {k: v for k, v in DRAIN_RVAS.items() if not k.startswith("thread_proc_")}
    assert resolve_drain_workers(no_procs, drain_workers=True, is_shim=True) == (
        False,
        ["thread_proc_bstask"],
    )
    assert check_drain_workers_conflict(drain_workers=True, thread_sched=True)
    assert check_drain_workers_conflict(drain_workers=True, thread_sched=False) is None
    assert check_drain_workers_conflict(drain_workers=False, thread_sched=True) is None


def test_shim_log_drain_stats(tmp_path: Path) -> None:
    from vibqa.runners.viblivion_runner import shim_log_drain_stats

    log = tmp_path / "shim.log"
    assert shim_log_drain_stats(log) is None
    log.write_text("init: enabled=1\n", encoding="utf-8")
    assert shim_log_drain_stats(log) is None
    log.write_text(
        "drain: init enabled=1 hooks=8/8 procs=3 (thread_proc_*: 0x117410,0x118F50,0x3C1C30) "
        "timeout_ms=200 ntq=1/1 adopted=0\n"
        "drain: worker 0 rva=0x117410 f=3 suspended=0\n"
        "drain: worker 1 rva=0x117410 f=3 suspended=0\n"
        "drain: worker 2 rva=0x3C1C30 f=9 suspended=0\n"
        "drain: f=1000 presents=1000 avg_us=40.0 max_us=900 timeouts=0 spins=10 workers=3\n"
        "drain: timeout f=1500 after 200100 us (alive/inWait/nh) w0:1/0/0\n"
        "drain: f=2000 presents=2000 avg_us=60.0 max_us=200100 timeouts=1 spins=99 workers=3\n",
        encoding="utf-8",
    )
    st = shim_log_drain_stats(log)
    assert st == {
        "enabled": True,
        "workers": 3,
        "frames_in_windows": 2000,
        "avg_us": 50.0,
        "max_us": 200100,
        "timeouts": 1,
    }
    log.write_text("drain: init enabled=0 (procs=0 harness_tick=0x0); needs ...\n", encoding="utf-8")
    st = shim_log_drain_stats(log)
    assert st is not None and st["enabled"] is False and st["avg_us"] is None


def test_run_viblivion_drain_env_and_summary(tmp_path: Path, monkeypatch) -> None:
    import vibqa.runners.viblivion_runner as vr_mod
    from vibqa.runners.viblivion_runner import run_viblivion_scenario

    cfg, db, v_build = _make_env(tmp_path)
    captured: dict[str, object] = {}

    class _FakeProc:
        def __init__(self, cmd, cwd=None, env=None, stdout=None, stderr=None) -> None:
            sb = Path(str(cwd))
            captured["env"] = dict(env or {})
            (sb / "Harness.log").write_text("main menu up\nin world\nquit\n", encoding="utf-8")
            (sb / "shim.log").write_text(
                "drain: init enabled=1 hooks=8/8 procs=3\n"
                "drain: f=1000 presents=1000 avg_us=48.5 max_us=700 timeouts=0 spins=3 workers=3\n",
                encoding="utf-8",
            )
            self.returncode = 0

        def poll(self) -> int:
            return 0

    monkeypatch.setattr(vr_mod, "_resolve_pdb_rvas_for_exe", lambda _p: dict(DRAIN_RVAS))
    monkeypatch.setattr(
        "vibqa.sandbox.create_junction", lambda link, _t: Path(link).mkdir(parents=True, exist_ok=True)
    )
    monkeypatch.setattr(vr_mod.subprocess, "Popen", _FakeProc)
    # A stale value from the caller's environment must never leak into a run.
    monkeypatch.setenv("VIBQA_DRAIN", "1")
    monkeypatch.setenv("VIBQA_DRAIN_PROCS", "117410")

    # Default: off, no env var, thread procs not passed to the shim.
    run_off = run_viblivion_scenario(cfg, db, "s_walk", build_id=v_build, harness_mode="shim")
    env = captured["env"]
    assert isinstance(env, dict)
    assert "VIBQA_DRAIN" not in env
    assert "VIBQA_DRAIN_PROCS" not in env
    assert "thread_proc_" not in env["VIBQA_PDB_RVAS"]
    s_off = run_off["summary"]
    assert s_off["drain_workers"] is False
    assert s_off["drain_workers_active"] is False
    assert s_off["drain_workers_missing_symbols"] == []
    assert s_off["drain_workers_shim"] is None

    # On: VIBQA_DRAIN=1 and every resolved thread proc goes to the shim (any build, not only 63).
    run_on = run_viblivion_scenario(
        cfg, db, "s_walk", build_id=v_build, harness_mode="shim", drain_workers=True
    )
    env = captured["env"]
    assert isinstance(env, dict)
    assert env["VIBQA_DRAIN"] == "1"
    assert "VIBQA_THREAD_MODE" not in env
    rvas = json.loads(env["VIBQA_PDB_RVAS"])
    for key in ("thread_proc_bstask", "thread_proc_bsthread", "thread_proc_voice", "harness_tick"):
        assert rvas[key] == hex(DRAIN_RVAS[key])
    s_on = run_on["summary"]
    assert s_on["drain_workers"] is True
    assert s_on["drain_workers_active"] is True
    assert s_on["drain_workers_shim"]["enabled"] is True
    assert s_on["drain_workers_shim"]["avg_us"] == 48.5

    # Requested on a build without the PDB symbols: recorded as inactive, env var not set.
    monkeypatch.setattr(
        vr_mod,
        "_resolve_pdb_rvas_for_exe",
        lambda _p: {k: v for k, v in DRAIN_RVAS.items() if not k.startswith("thread_proc_")},
    )
    run_miss = run_viblivion_scenario(
        cfg, db, "s_walk", build_id=v_build, harness_mode="shim", drain_workers=True
    )
    env = captured["env"]
    assert isinstance(env, dict)
    assert "VIBQA_DRAIN" not in env
    s_miss = run_miss["summary"]
    assert s_miss["drain_workers"] is True
    assert s_miss["drain_workers_active"] is False
    assert s_miss["drain_workers_missing_symbols"] == ["thread_proc_bstask"]

    # tier0 never drains, whatever was requested.
    run_t0 = run_viblivion_scenario(cfg, db, "s_walk", build_id=v_build, drain_workers=True)
    env = captured["env"]
    assert isinstance(env, dict)
    assert "VIBQA_DRAIN" not in env
    assert run_t0["summary"]["drain_workers"] is False

    # Refused together with the H-69 scheduler, before anything runs.
    with pytest.raises(ValueError, match="thread-sched"):
        run_viblivion_scenario(
            cfg, db, "s_walk", build_id=v_build, harness_mode="shim", drain_workers=True, thread_sched=True
        )


def test_cli_drain_workers_flag_forwarding_and_conflict(tmp_path: Path, monkeypatch, capsys) -> None:
    import vibqa.cli as cli_mod

    cfg, _db, _v_build = _make_env(tmp_path)
    calls: list[dict[str, object]] = []
    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(
        cli_mod,
        "run_viblivion_scenario",
        lambda *_a, **kw: calls.append(dict(kw))
        or {
            "id": 77,
            "status": "ok",
            "summary": {"wall_seconds": 0.1, "shots_captured": 1, "shots_expected": 1},
        },
    )

    assert cli_mod.main(["run-viblivion", "s_walk", "--shim"]) == 0
    assert calls[-1]["drain_workers"] is False
    assert cli_mod.main(["run-viblivion", "s_walk", "--shim", "--drain-workers"]) == 0
    assert calls[-1]["drain_workers"] is True

    retail_calls: list[object] = []
    monkeypatch.setattr(
        cli_mod,
        "run_retail_capture",
        lambda *_a, **_kw: retail_calls.append(1) or {"id": 10, "status": "ok"},
    )
    monkeypatch.setattr(cli_mod, "compare_runs", lambda *_a, **_kw: {"scorecard": {}})
    assert cli_mod.main(["run-ab", "s_walk", "--shim", "--refresh-retail", "--drain-workers"]) == 0
    assert calls[-1]["drain_workers"] is True
    # run-ab refuses the combination before capturing a Retail golden.
    n_retail = len(retail_calls)
    n_calls = len(calls)
    rc = cli_mod.main(
        ["run-ab", "s_walk", "--shim", "--refresh-retail", "--drain-workers", "--thread-sched"]
    )
    assert rc == 1
    assert len(retail_calls) == n_retail and len(calls) == n_calls
    assert "--thread-sched" in capsys.readouterr().out

    # sweep / compare-builds refuse it too (before any run).
    assert cli_mod.main(["sweep", "--shim", "--drain-workers", "--thread-sched"]) == 1
    assert cli_mod.main(["compare-builds", "1", "2", "--shim", "--drain-workers", "--thread-sched"]) == 1
    assert len(calls) == n_calls

    parsed: list[object] = []
    monkeypatch.setattr(cli_mod, "_run_sweep_cmd", lambda _c, a: parsed.append(a) or 0)
    assert cli_mod.main(["sweep", "--shim"]) == 0
    assert parsed[-1].drain_workers is False
    assert cli_mod.main(["sweep", "--shim", "--drain-workers"]) == 0
    assert parsed[-1].drain_workers is True
    monkeypatch.setattr(cli_mod, "_run_compare_builds_cmd", lambda _c, a: parsed.append(a) or 0)
    assert cli_mod.main(["compare-builds", "1", "2", "--shim", "--drain-workers"]) == 0
    assert parsed[-1].drain_workers is True


def test_run_matching_keeps_drained_and_undrained_apart() -> None:
    from vibqa.compare.orchestrator import _vib_run_matches_config, shim_variant_matches

    drained = {"harness_mode": "shim", "shim_fps": 60, "drain_workers": True}
    legacy = {"harness_mode": "shim", "shim_fps": 60}
    kw = {"harness_mode": "shim", "shim_fps": 60, "load_pause": None, "guard_heap": None}
    # Default: an undrained run is wanted, so drained runs are never reused by older callers.
    assert _vib_run_matches_config(legacy, **kw)
    assert not _vib_run_matches_config(drained, **kw)
    assert _vib_run_matches_config(drained, **kw, drain_workers=True)
    assert not _vib_run_matches_config(legacy, **kw, drain_workers=True)
    # None ignores it (WebUI loose lookups).
    assert _vib_run_matches_config(drained, **kw, drain_workers=None)
    # tier0 runs never drain, so the key does not apply.
    assert shim_variant_matches({"harness_mode": "tier0"}, harness_mode="tier0", drain_workers=True)


def test_resumable_comparison_respects_drain(tmp_path: Path) -> None:
    import vibqa.cli as cli_mod

    cfg, db, v_build = _make_env(tmp_path)
    ret_b = db.create_build(engine_kind="retail", label="retail")
    r_ret = db.create_run(build_id=ret_b, engine_kind="retail", scenario_name="s_walk")
    db.finish_run(r_ret, status="ok", summary={})
    v_run = db.create_run(build_id=v_build, engine_kind="viblivion", scenario_name="s_walk")
    db.finish_run(
        v_run,
        status="ok",
        summary={
            "harness_mode": "shim",
            "shim_fps": 60,
            "drain_workers": True,
            "headless": cli_mod.shim_headless(),
        },
    )
    with db.connect() as conn:
        conn.execute(
            """
            INSERT INTO comparison_summaries (scenario_name, baseline_run_id, candidate_run_id,
                headline_pct, visual_pct, state_memory_pct, audio_config_pct, stability_rhi_pct,
                hard_gate_failed, verdict_label, updated_at)
            VALUES ('s_walk', ?, ?, 99.0, 99.0, 99.0, 99.0, 99.0, 0, 'MATCH', '2026-12-08T00:00:00Z')
            """,
            (r_ret, v_run),
        )
    common = {
        "cfg": cfg,
        "build_id": v_build,
        "harness_mode": "shim",
        "shim_fps": 60,
        "parity_fps": 0,
        "ini_ov_dict": {},
        "expected_fp": {},
        "refresh_retail": False,
        "reuse_any_retail": True,
        "load_pause": False,
        "retail_clock": False,
    }
    orig = cli_mod._retail_oracle_matches
    cli_mod._retail_oracle_matches = lambda *_a, **_kw: True
    try:
        assert cli_mod._find_resumable_comparison(db, "s_walk", **common) is None
        hit = cli_mod._find_resumable_comparison(db, "s_walk", **common, drain_workers=True)
        assert hit is not None and hit["candidate_run_id"] == v_run
    finally:
        cli_mod._retail_oracle_matches = orig


def test_shim_source_has_opt_in_drain() -> None:
    shim_cpp = (DEFAULT_REPO_ROOT / "tools" / "vib_shim" / "vib_sdl2_shim.cpp").read_text(
        encoding="utf-8"
    )
    for token in (
        'GetEnvironmentVariableA("VIBQA_DRAIN"',
        "VIBQA_DRAIN_PROCS",
        "g_schedProcRvas[i]",
        "DrHkReleaseSemaphore",
        "DrHkSetEvent",
        "DrHkWakeCv",
        "drain: not with VIBQA_THREAD_MODE=sched",
        "VIBQA_REAL_FRAME_US",
        "InstallDrain();",
    ):
        assert token in shim_cpp
    # The per-frame drain call is gated on the opt-in flag, so the default path is unchanged.
    assert "if (g_drain && g_harnessTickLo) {" in shim_cpp
