"""Standalone background worker OS process claiming jobs via SQLite BEGIN IMMEDIATE."""

from __future__ import annotations

import os
import signal
import time
from typing import Any

from vibqa.compare.orchestrator import compare_runs
from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.doctor import run_doctor
from vibqa.runners.retail_oracle import run_retail_capture
from vibqa.runners.viblivion_builder import build_viblivion_ref


def execute_job(cfg: AppConfig, db: Database, job: dict[str, Any]) -> None:
    """Execute one claimed job payload cleanly."""
    kind = job["kind"]
    payload = job["payload"]

    if kind == "doctor":
        rep = run_doctor(cfg)
        db.save_doctor_snapshot(rep["ok"], rep["checks"])
    elif kind == "retail_capture":
        scenario = str(payload["scenario"])
        timeout_s = int(payload.get("timeout_s", 300))
        run_retail_capture(cfg, db, scenario, timeout_s=timeout_s)
    elif kind == "compare_runs":
        compare_runs(
            cfg,
            db,
            int(payload["baseline_run_id"]),
            int(payload["candidate_run_id"]),
            persist_observations=True,
        )
    elif kind == "viblivion_build":
        build_viblivion_ref(
            cfg,
            db,
            ref=str(payload.get("ref", "HEAD")),
            pr_number=payload.get("pr_number"),
            clean=bool(payload.get("clean", False)),
        )
    else:
        raise ValueError(f"Unsupported job kind: {kind}")


def run_worker_loop(
    cfg: AppConfig,
    *,
    once: bool = False,
    poll_interval: float = 1.0,
) -> int:
    """Run the background job worker loop until stopped (or one iteration with --once)."""
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    recovered = db.recover_orphaned_jobs()
    if recovered:
        db.emit_event("worker_recovered", {"orphaned_jobs": recovered, "pid": os.getpid()})

    stop_requested = False

    def _handle_sig(_signum: int, _frame: Any) -> None:
        nonlocal stop_requested
        stop_requested = True

    signal.signal(signal.SIGINT, _handle_sig)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_sig)

    pid = os.getpid()
    db.emit_event("worker_started", {"pid": pid})

    while not stop_requested:
        job = db.claim_next_job(pid)
        if job is None:
            if once:
                return 0
            time.sleep(poll_interval)
            continue

        try:
            execute_job(cfg, db, job)
            db.finish_job(job["id"], status="done")
        except Exception as exc:
            db.finish_job(job["id"], status="failed", error=f"{type(exc).__name__}: {exc}")

        if once:
            return 0
    return 0
