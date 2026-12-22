"""H-69: plumbing of the shim's deterministic worker-thread scheduler (VIBQA_THREAD_MODE=sched)."""

from __future__ import annotations

import concurrent.futures
import json
import shutil
from pathlib import Path

from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.db import Database
from vibqa.runners.retail_oracle import capture_inputs_fingerprint
from vibqa.sandbox import compute_retail_oracle_fingerprint
from vibqa.scenarios import load_scenario_index

FAKE_RVAS = {
    "pPlayer": 0x10511F8,
    "im": 0x1053970,
    "sky": 0x1052B70,
    "get_form": 0x7B6B0,
    "thread_proc_bstask": 0x117510,
    "thread_proc_bsthread": 0x118F50,
    "thread_proc_voice": 0x3C1C30,
}


def _make_env(tmp_path: Path) -> tuple[AppConfig, Database, int]:
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", tmp_path / "scenarios")
    (tmp_path / "Data").mkdir()
    retail_exe = tmp_path / "Oblivion.exe"
    retail_exe.write_bytes(b"MZ")
    vib_dir = tmp_path / "vib_build"
    (vib_dir / "viblivion").mkdir(parents=True)
    vib_exe = vib_dir / "Oblivion64.exe"
    vib_exe.write_bytes(b"MZ")
    (vib_dir / "viblivion" / "SDL2.dll").write_bytes(b"MZ")
    shim_dll = tmp_path / "tools" / "vib_shim" / "out" / "vib_sdl2_shim.dll"
    shim_dll.parent.mkdir(parents=True, exist_ok=True)
    shim_dll.write_bytes(b"MZ")
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path,
        retail_exe=retail_exe,
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    db.sync_scenarios_from_index(load_scenario_index(cfg.scenarios_dir))
    v_build = db.create_build(engine_kind="viblivion", label="v-test", exe_path=str(vib_exe))
    return cfg, db, v_build


def test_resolve_thread_sched_and_env_payload(tmp_path: Path) -> None:
    from vibqa.runners.viblivion_runner import (
        _PDB_SYMBOL_SPECS,
        DEFAULT_THREAD_SCHED,
        pdb_rvas_env_value,
        resolve_thread_sched,
        shim_log_thread_sched_free_run,
    )

    assert DEFAULT_THREAD_SCHED is False
    keys = {k for k, _ in _PDB_SYMBOL_SPECS}
    assert {"thread_proc_bstask", "thread_proc_bsthread", "thread_proc_voice"} <= keys

    assert resolve_thread_sched(FAKE_RVAS, thread_sched=True, is_shim=True) == (True, [])
    assert resolve_thread_sched(FAKE_RVAS, thread_sched=False, is_shim=True) == (False, [])
    assert resolve_thread_sched(FAKE_RVAS, thread_sched=True, is_shim=False) == (False, [])
    no_bstask = {k: v for k, v in FAKE_RVAS.items() if k != "thread_proc_bstask"}
    assert resolve_thread_sched(no_bstask, thread_sched=True, is_shim=True) == (
        False,
        ["thread_proc_bstask"],
    )
    # Optional procs missing still schedule the IO / clone threads.
    only_bstask = {"thread_proc_bstask": 1}
    assert resolve_thread_sched(only_bstask, thread_sched=True, is_shim=True) == (True, [])

    with_procs = json.loads(pdb_rvas_env_value(FAKE_RVAS, include_thread_procs=True))
    assert with_procs["thread_proc_bstask"] == hex(0x117510)
    without = json.loads(pdb_rvas_env_value(FAKE_RVAS, include_thread_procs=False))
    assert not any(k.startswith("thread_proc_") for k in without)
    assert without["pPlayer"] == hex(0x10511F8)

    log = tmp_path / "shim.log"
    assert shim_log_thread_sched_free_run(log) is None
    log.write_text("thread_sched: init enabled=1 hooks=9/12\n", encoding="utf-8")
    assert shim_log_thread_sched_free_run(log) is False
    log.write_text("thread_sched: free_run reason=main_thread_stalled f=10\n", encoding="utf-8")
    assert shim_log_thread_sched_free_run(log) is True


def test_run_viblivion_thread_sched_env_and_summary(tmp_path: Path, monkeypatch) -> None:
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
                "thread_sched: init enabled=1\nthread_sched: free_run reason=x\n", encoding="utf-8"
            )
            self.returncode = 0

        def poll(self) -> int:
            return 0

    monkeypatch.setattr(vr_mod, "_resolve_pdb_rvas_for_exe", lambda _p: dict(FAKE_RVAS))
    monkeypatch.setattr(
        "vibqa.sandbox.create_junction", lambda link, _t: Path(link).mkdir(parents=True, exist_ok=True)
    )
    monkeypatch.setattr(vr_mod.subprocess, "Popen", _FakeProc)
    # A stale value from the caller's environment must never leak into a run.
    monkeypatch.setenv("VIBQA_THREAD_MODE", "sched")
    monkeypatch.setenv("VIBQA_THREAD_ROUNDS", "7")

    # Default: off, nothing scheduled, thread procs not passed to the shim.
    run_off = run_viblivion_scenario(cfg, db, "s_walk", build_id=v_build, harness_mode="shim")
    env = captured["env"]
    assert isinstance(env, dict)
    assert "VIBQA_THREAD_MODE" not in env
    assert "VIBQA_THREAD_ROUNDS" not in env
    assert "thread_proc_" not in env["VIBQA_PDB_RVAS"]
    s_off = run_off["summary"]
    assert s_off["thread_sched"] is False
    assert s_off["thread_sched_active"] is False
    assert s_off["thread_sched_missing_symbols"] == []
    assert s_off["thread_sched_free_run"] is None

    # On: env var set, thread procs passed, summary records the request, activity and fallback.
    run_on = run_viblivion_scenario(
        cfg, db, "s_walk", build_id=v_build, harness_mode="shim", thread_sched=True
    )
    env = captured["env"]
    assert isinstance(env, dict)
    assert env["VIBQA_THREAD_MODE"] == "sched"
    rvas = json.loads(env["VIBQA_PDB_RVAS"])
    assert rvas["thread_proc_bstask"] == hex(FAKE_RVAS["thread_proc_bstask"])
    assert rvas["thread_proc_voice"] == hex(FAKE_RVAS["thread_proc_voice"])
    s_on = run_on["summary"]
    assert s_on["thread_sched"] is True
    assert s_on["thread_sched_active"] is True
    assert s_on["thread_sched_free_run"] is True

    # Requested on a build without the PDB symbol: recorded as inactive, env var not set.
    monkeypatch.setattr(
        vr_mod,
        "_resolve_pdb_rvas_for_exe",
        lambda _p: {k: v for k, v in FAKE_RVAS.items() if not k.startswith("thread_proc_")},
    )
    run_miss = run_viblivion_scenario(
        cfg, db, "s_walk", build_id=v_build, harness_mode="shim", thread_sched=True
    )
    env = captured["env"]
    assert isinstance(env, dict)
    assert "VIBQA_THREAD_MODE" not in env
    s_miss = run_miss["summary"]
    assert s_miss["thread_sched"] is True
    assert s_miss["thread_sched_active"] is False
    assert s_miss["thread_sched_missing_symbols"] == ["thread_proc_bstask"]

    # tier0 never schedules, whatever was requested.
    run_t0 = run_viblivion_scenario(cfg, db, "s_walk", build_id=v_build, thread_sched=True)
    env = captured["env"]
    assert isinstance(env, dict)
    assert "VIBQA_THREAD_MODE" not in env
    assert run_t0["summary"]["thread_sched"] is False


def test_cli_thread_sched_flag_forwarding(tmp_path: Path, monkeypatch, capsys) -> None:
    import vibqa.cli as cli_mod

    cfg, db, _v_build = _make_env(tmp_path)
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

    # run-viblivion: default off, --thread-sched on.
    assert cli_mod.main(["run-viblivion", "s_walk", "--shim"]) == 0
    assert calls[-1]["thread_sched"] is False
    assert cli_mod.main(["run-viblivion", "s_walk", "--shim", "--thread-sched"]) == 0
    assert calls[-1]["thread_sched"] is True

    # run-ab
    monkeypatch.setattr(cli_mod, "run_retail_capture", lambda *_a, **_kw: {"id": 10, "status": "ok"})
    monkeypatch.setattr(cli_mod, "compare_runs", lambda *_a, **_kw: {"scorecard": {}})
    assert cli_mod.main(["run-ab", "s_walk", "--shim", "--refresh-retail", "--thread-sched"]) == 0
    assert calls[-1]["thread_sched"] is True

    # Parser defaults for sweep / compare-builds
    parsed: list[object] = []
    monkeypatch.setattr(cli_mod, "_run_sweep_cmd", lambda _c, a: parsed.append(a) or 0)
    assert cli_mod.main(["sweep", "--shim"]) == 0
    assert parsed[-1].thread_sched is False
    assert cli_mod.main(["sweep", "--shim", "--thread-sched"]) == 0
    assert parsed[-1].thread_sched is True
    monkeypatch.setattr(cli_mod, "_run_compare_builds_cmd", lambda _c, a: parsed.append(a) or 0)
    assert cli_mod.main(["compare-builds", "1", "2", "--shim", "--thread-sched"]) == 0
    assert parsed[-1].thread_sched is True


def test_sweep_forwards_thread_sched_and_reports_it(tmp_path: Path, monkeypatch, capsys) -> None:
    import vibqa.cli as cli_mod

    cfg, db, _v_build = _make_env(tmp_path)
    ret_b = db.create_build(engine_kind="retail", label="retail")
    fp = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir,
        width=640,
        height=480,
        ffdup=0,
        state_every=1,
        ini_overrides=None,
        weather_sync=False,
    )
    r_ret = db.create_run(build_id=ret_b, engine_kind="retail", scenario_name="s_walk")
    db.finish_run(
        r_ret,
        status="ok",
        summary={"oracle_fingerprint": fp, "capture_inputs": capture_inputs_fingerprint(cfg, "s_walk")},
    )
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
    monkeypatch.setattr(
        cli_mod,
        "compare_runs",
        lambda *_a, **_kw: {
            "scorecard": {
                "headline_pct": 100.0,
                "verdict_label": "MATCH",
                "hard_gate_failed": False,
                "tracks": {
                    "visual": {"pct": 100.0},
                    "state_memory": {"pct": 100.0},
                    "audio_config": {"pct": 100.0},
                    "stability_rhi": {"pct": 100.0},
                },
            }
        },
    )
    monkeypatch.setattr(cli_mod, "_SWEEP_COMPARE_EXECUTOR", concurrent.futures.ThreadPoolExecutor)

    rep_path = tmp_path / "rep.json"
    rc = cli_mod.main(
        ["sweep", "--shim", "--scenarios", "s_walk", "--thread-sched", "--report-out", str(rep_path)]
    )
    assert rc == 0
    assert calls[-1]["thread_sched"] is True
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert rep["thread_sched"] is True


def test_resume_and_run_matching_respect_thread_sched() -> None:
    from vibqa.compare.orchestrator import _vib_run_matches_config

    sched = {"harness_mode": "shim", "shim_fps": 60, "thread_sched": True}
    legacy = {"harness_mode": "shim", "shim_fps": 60}
    kw = {"harness_mode": "shim", "shim_fps": 60, "load_pause": None, "guard_heap": None}
    # Default (None) ignores the setting, so WebUI lookups still see every run.
    assert _vib_run_matches_config(sched, **kw)
    assert _vib_run_matches_config(legacy, **kw)
    assert _vib_run_matches_config(sched, **kw, thread_sched=True)
    assert not _vib_run_matches_config(sched, **kw, thread_sched=False)
    assert _vib_run_matches_config(legacy, **kw, thread_sched=False)
    assert not _vib_run_matches_config(legacy, **kw, thread_sched=True)


def test_shim_source_has_thread_scheduler() -> None:
    shim_cpp = (DEFAULT_REPO_ROOT / "tools" / "vib_shim" / "vib_sdl2_shim.cpp").read_text(
        encoding="utf-8"
    )
    for token in (
        "VIBQA_THREAD_MODE",
        "thread_proc_",
        "HkCreateThread",
        "HkResumeThread",
        "HkWaitForSingleObject",
        "HkEnterCriticalSection",
        "HkSleepConditionVariableSRW",
        "SchedOnPresent();",
        "thread_sched: free_run",
    ):
        assert token in shim_cpp
