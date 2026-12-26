"""Standalone background worker OS process claiming jobs via SQLite BEGIN IMMEDIATE."""

from __future__ import annotations

import json
import os
import signal
import threading
import time
from collections.abc import Callable
from typing import Any

from vibqa.compare.orchestrator import compare_runs
from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.doctor import run_doctor
from vibqa.mods.pins import load_pins
from vibqa.mods.store import ModsInvalid, prepare
from vibqa.runners.retail_oracle import (
    retail_inputs_current,
    run_retail_capture,
    run_retail_golden,
)
from vibqa.runners.viblivion_builder import build_viblivion_ref
from vibqa.runners.viblivion_runner import (
    DEFAULT_LOAD_PAUSE,
    fetch_viblivion_release,
    run_viblivion_scenario,
)
from vibqa.sandbox import (
    compute_retail_oracle_fingerprint,
    filter_retail_ini_overrides,
)
from vibqa.scenarios import effective_ini_overrides


def _retail_timeout_for_scenario(sc_row: dict[str, Any]) -> int:
    """Compute bounded Retail capture timeout with occlusion-window headroom."""
    exit_f = int(sc_row.get("exit_frame") or 1800)
    raw_shots = sc_row.get("shot_frames")
    if isinstance(raw_shots, list):
        shots_n = len(raw_shots)
    else:
        shots_n = len(json.loads(str(sc_row.get("shot_frames_json") or "[]")))
    return max(240, int(exit_f * 0.12) + shots_n * 30 + 120)


def execute_job(
    cfg: AppConfig,
    db: Database,
    job: dict[str, Any],
    *,
    phase_cb: Callable[[str], None] | None = None,
) -> None:
    """Execute one claimed job payload cleanly."""
    kind = job["kind"]
    payload = job["payload"]
    job_id = int(job["id"])
    cancel_check = lambda: db.is_job_cancelled(job_id)  # noqa: E731

    def _set_phase(phase: str) -> None:
        if phase_cb:
            phase_cb(phase)
        db.emit_event(
            "job_stage",
            {
                "job_id": job_id,
                "kind": kind,
                "phase": phase,
                "scenario": payload.get("scenario", ""),
            },
        )

    if kind == "doctor":
        _set_phase("Preflight checks")
        rep = run_doctor(cfg)
        db.save_doctor_snapshot(rep["ok"], rep["checks"])
    elif kind == "retail_capture":
        scenario = str(payload["scenario"])
        sc_row = db.get_scenario(scenario) or {}
        timeout_s = int(payload.get("timeout_s") or _retail_timeout_for_scenario(sc_row))
        ini_overrides = filter_retail_ini_overrides(
            effective_ini_overrides(cfg.scenarios_dir, scenario, payload.get("ini_overrides"))
        )
        weather_sync = bool(payload.get("weather_sync", False))
        _set_phase("Retail Golden")
        run_retail_capture(
            cfg,
            db,
            scenario,
            timeout_s=timeout_s,
            ini_overrides=ini_overrides or None,
            weather_sync=weather_sync,
            cancel_check=cancel_check,
        )
    elif kind == "viblivion_run":
        scenario = str(payload["scenario"])
        sc_row = db.get_scenario(scenario) or {}
        exit_f = int(sc_row.get("exit_frame") or 1800)
        timeout_s = int(payload.get("timeout_s") or max(180, int(exit_f * 0.04) + 120))
        build_id = int(payload["build_id"]) if payload.get("build_id") is not None else None
        validation = str(payload.get("validation_mode", ""))
        parity_fps = int(payload.get("parity_fps", 0))
        harness_mode = str(payload.get("harness_mode", "tier0") or "tier0")
        shim_fps = int(payload.get("shim_fps", 60) or 60)
        shim_jitter = str(payload.get("shim_jitter", "") or "")
        if not payload.get("timeout_s") and harness_mode == "shim" and shim_fps > 60:
            timeout_s = max(timeout_s, int(exit_f * 0.04 * (shim_fps / 60.0)) + 120)
        weather_sync = bool(payload.get("weather_sync", False))
        allow_weather_sync_mismatch = bool(payload.get("allow_weather_sync_mismatch", False))
        force_high_va = bool(payload.get("force_high_va", False))
        load_pause = bool(payload.get("load_pause", DEFAULT_LOAD_PAUSE))
        guard_heap = int(payload.get("guard_heap") or 0)
        gpu_profile = str(payload.get("gpu_profile") or "default")
        ini_overrides = effective_ini_overrides(cfg.scenarios_dir, scenario, payload.get("ini_overrides"))
        retail_ini = filter_retail_ini_overrides(ini_overrides)
        expected_fp = compute_retail_oracle_fingerprint(
            cfg.sandbox_config_dir,
            width=640,
            height=480,
            ffdup=0,
            state_every=1,
            ini_overrides=retail_ini or None,
            weather_sync=weather_sync,
        )
        retail_runs = [
            r
            for r in db.list_runs(scenario_name=scenario, engine_kind="retail", limit=25)
            if r["status"] == "ok"
        ]
        ws_matching_retail = [
            r
            for r in retail_runs
            if bool((r.get("summary") or {}).get("weather_sync", False)) == weather_sync
        ]
        retail_pool = retail_runs if allow_weather_sync_mismatch else ws_matching_retail
        # Only goldens captured from the current script and stand-ins are comparable (H-33). Prefer
        # an exact settings fingerprint; never fall back to a stale golden (that comparison would be
        # invalid). With none current, the run still happens but is not auto-compared.
        current_pool = [r for r in retail_pool if retail_inputs_current(cfg, r)]
        matched_retail = next(
            (
                r
                for r in current_pool
                if r.get("summary", {}).get("oracle_fingerprint") == expected_fp
            ),
            current_pool[0] if current_pool else None,
        )
        if matched_retail is None and retail_pool:
            print(
                f"[worker] {scenario}: no Retail golden captured from the current script/stand-ins; "
                "skipping auto-compare (run capture-retail or a sweep to refresh it)",
                flush=True,
            )
        _set_phase("viblivion")
        run = run_viblivion_scenario(
            cfg,
            db,
            scenario,
            build_id=build_id,
            timeout_s=timeout_s,
            parity_fps=parity_fps,
            harness_mode=harness_mode,
            shim_fps=shim_fps,
            **({"shim_jitter": shim_jitter} if shim_jitter else {}),
            ini_overrides=ini_overrides or None,
            validation_mode=validation,
            weather_sync=weather_sync,
            allow_weather_sync_mismatch=allow_weather_sync_mismatch,
            force_high_va=force_high_va,
            load_pause=load_pause,
            guard_heap=guard_heap,
            gpu_profile=gpu_profile,
            retail_run_id=int(matched_retail["id"]) if matched_retail is not None else None,
            cancel_check=cancel_check,
        )
        if (
            payload.get("auto_compare", True)
            and run.get("status") == "ok"
            and matched_retail is not None
            and not cancel_check()
        ):
            _set_phase("Diffing")
            base_id = int(matched_retail["id"])
            cand_id = int(run["id"])
            compare_runs(
                cfg,
                db,
                base_id,
                cand_id,
                persist_observations=True,
                allow_weather_sync_mismatch=allow_weather_sync_mismatch,
            )
            db.emit_event(
                "compare_finished",
                {
                    "baseline_run_id": base_id,
                    "candidate_run_id": cand_id,
                    "scenario": scenario,
                    "job_id": job_id,
                },
            )
    elif kind == "scenario_ab_test":
        scenario = str(payload["scenario"])
        sc_row = db.get_scenario(scenario) or {}
        exit_f = int(sc_row.get("exit_frame") or 1800)
        build_id = int(payload["build_id"]) if payload.get("build_id") is not None else None
        refresh_retail = bool(payload.get("refresh_retail", False))
        width = int(payload.get("width", 640))
        height = int(payload.get("height", 480))
        retail_timeout = int(
            payload.get("retail_timeout_s") or _retail_timeout_for_scenario(sc_row)
        )
        vib_timeout = int(
            payload.get("vib_timeout_s") or max(180, int(exit_f * 0.04) + 120)
        )
        validation = str(payload.get("validation_mode", ""))
        parity_fps = int(payload.get("parity_fps", 0))
        harness_mode = str(payload.get("harness_mode", "tier0") or "tier0")
        shim_fps = int(payload.get("shim_fps", 60) or 60)
        shim_jitter = str(payload.get("shim_jitter", "") or "")
        if not payload.get("vib_timeout_s") and harness_mode == "shim" and shim_fps > 60:
            vib_timeout = max(vib_timeout, int(exit_f * 0.04 * (shim_fps / 60.0)) + 120)
        weather_sync = bool(payload.get("weather_sync", False))
        force_high_va = bool(payload.get("force_high_va", False))
        load_pause = bool(payload.get("load_pause", DEFAULT_LOAD_PAUSE))
        guard_heap = int(payload.get("guard_heap") or 0)
        gpu_profile = str(payload.get("gpu_profile") or "default")
        ini_overrides = effective_ini_overrides(cfg.scenarios_dir, scenario, payload.get("ini_overrides"))
        retail_ini = filter_retail_ini_overrides(ini_overrides)

        expected_fp = compute_retail_oracle_fingerprint(
            cfg.sandbox_config_dir,
            width=width,
            height=height,
            ffdup=0,
            state_every=1,
            ini_overrides=retail_ini or None,
            weather_sync=weather_sync,
        )
        retail_runs = [
            r
            for r in db.list_runs(scenario_name=scenario, engine_kind="retail", limit=25)
            if r["status"] == "ok" and retail_inputs_current(cfg, r)
        ]
        retail_run = next(
            (r for r in retail_runs if r.get("summary", {}).get("oracle_fingerprint") == expected_fp),
            None,
        )
        need_retail = refresh_retail or retail_run is None

        if need_retail:
            _set_phase("1/3 Retail Golden")
            retail_run = run_retail_golden(
                cfg,
                db,
                scenario,
                capture=run_retail_capture,
                timeout_s=retail_timeout,
                width=width,
                height=height,
                ini_overrides=retail_ini or None,
                weather_sync=weather_sync,
                cancel_check=cancel_check,
            )
            if cancel_check():
                return
            if retail_run.get("status") != "ok":
                raise RuntimeError(f"Retail capture ended with status={retail_run.get('status')}")

        if cancel_check():
            return
        assert retail_run is not None
        _set_phase("2/3 viblivion")
        vib_run = run_viblivion_scenario(
            cfg,
            db,
            scenario,
            build_id=build_id,
            timeout_s=vib_timeout,
            width=width,
            height=height,
            parity_fps=parity_fps,
            harness_mode=harness_mode,
            shim_fps=shim_fps,
            **({"shim_jitter": shim_jitter} if shim_jitter else {}),
            ini_overrides=ini_overrides or None,
            validation_mode=validation,
            weather_sync=weather_sync,
            force_high_va=force_high_va,
            load_pause=load_pause,
            guard_heap=guard_heap,
            gpu_profile=gpu_profile,
            retail_run_id=int(retail_run["id"]),
            cancel_check=cancel_check,
        )
        if cancel_check():
            return
        if vib_run.get("status") != "ok":
            raise RuntimeError(f"viblivion run ended with status={vib_run.get('status')}")

        _set_phase("3/3 Diffing")
        assert retail_run is not None
        base_id = int(retail_run["id"])
        cand_id = int(vib_run["id"])
        compare_runs(cfg, db, base_id, cand_id, persist_observations=True)
        db.emit_event(
            "compare_finished",
            {
                "baseline_run_id": base_id,
                "candidate_run_id": cand_id,
                "scenario": scenario,
                "job_id": job_id,
            },
        )
    elif kind == "compare_runs":
        _set_phase("Re-diffing")
        base_id = int(payload["baseline_run_id"])
        cand_id = int(payload["candidate_run_id"])
        cmp_res = compare_runs(cfg, db, base_id, cand_id, persist_observations=True)
        db.emit_event(
            "compare_finished",
            {
                "baseline_run_id": base_id,
                "candidate_run_id": cand_id,
                "scenario": cmp_res["candidate_run"]["scenario_name"],
                "job_id": job_id,
            },
        )
    elif kind == "viblivion_build":
        _set_phase("Building viblivion")
        build_viblivion_ref(
            cfg,
            db,
            ref=str(payload.get("ref", "HEAD")),
            pr_number=payload.get("pr_number"),
            clean=bool(payload.get("clean", False)),
        )
    elif kind == "fetch_release":
        _set_phase("Fetching release")
        fetch_viblivion_release(cfg, db, tag=str(payload.get("tag", "latest") or "latest"))
    elif kind == "mod_fetch":
        _fetch_mod(cfg, str(payload["mod"]), _set_phase, cancel_check)
    else:
        raise ValueError(f"Unsupported job kind: {kind}")


class _Cancelled(Exception):
    pass


def _fetch_mod(
    cfg: AppConfig, name: str, set_phase: Callable[[str], None], cancelled: Callable[[], bool]
) -> None:
    pin = load_pins(cfg.scenarios_dir).get(name)
    if pin is None:
        raise ModsInvalid(f"{name} is not in scenarios/mods.json")
    last, shown = 0.0, ""

    def progress(done: int, total: int) -> None:
        nonlocal last, shown
        now = time.monotonic()
        if done < total and now - last < 1.0:
            return
        last = now
        if cancelled():
            raise _Cancelled
        text = "Unpacking" if done >= total else f"Downloading {done * 100 // total}%"
        if text != shown:
            shown = text
            set_phase(text)

    set_phase("Preparing")
    try:
        prepare(cfg, pin, progress)
    except _Cancelled:
        pass


def run_worker_loop(
    cfg: AppConfig,
    *,
    once: bool = False,
    poll_interval: float = 1.0,
) -> int:
    """Run the background job worker loop with a non-blocking heartbeat thread."""
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    recovered = db.recover_orphaned_jobs(own_pid=os.getpid())
    if recovered:
        db.emit_event("worker_recovered", {"orphaned_jobs": recovered, "pid": os.getpid()})
    try:
        db.reap_orphaned_runs()  # H-127: runs left 'running' by a process that died
    except Exception:
        pass

    stop_requested = False

    def _handle_sig(_signum: int, _frame: Any) -> None:
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, _handle_sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_sig)

    pid = os.getpid()
    hb_lock = threading.Lock()
    hb_state: dict[str, Any] = {"state": "idle", "current_job_id": None, "phase": ""}
    stop_hb = threading.Event()

    def _set_hb(state: str, current_job_id: int | None = None, phase: str = "") -> None:
        with hb_lock:
            hb_state["state"] = state
            hb_state["current_job_id"] = current_job_id
            hb_state["phase"] = phase
        try:
            db.upsert_worker_heartbeat(pid, state=state, current_job_id=current_job_id, phase=phase)
        except Exception:
            pass

    def _hb_loop() -> None:
        while not stop_hb.wait(5.0):
            with hb_lock:
                snap = dict(hb_state)
            try:
                db.upsert_worker_heartbeat(pid, **snap)
            except Exception:
                pass

    _set_hb("idle")
    hb_thread = threading.Thread(target=_hb_loop, name="vibqa-heartbeat", daemon=True)
    hb_thread.start()
    db.emit_event("worker_started", {"pid": pid})

    try:
        while not stop_requested:
            job = db.claim_next_job(pid)
            if job is None:
                if once:
                    return 0
                time.sleep(poll_interval)
                continue

            jid = int(job["id"])
            _set_hb("running", jid, str(job["kind"]))
            try:
                execute_job(
                    cfg,
                    db,
                    job,
                    phase_cb=lambda p, _jid=jid: _set_hb("running", _jid, p),
                )
                if not db.is_job_cancelled(jid):
                    db.finish_job(jid, status="done")
            except Exception as exc:
                db.finish_job(jid, status="failed", error=f"{type(exc).__name__}: {exc}")
            finally:
                _set_hb("idle")

            if once:
                return 0
        return 0
    finally:
        stop_hb.set()
        hb_thread.join(timeout=2.0)
        try:
            db.upsert_worker_heartbeat(pid, state="stopped")
        except Exception:
            pass
