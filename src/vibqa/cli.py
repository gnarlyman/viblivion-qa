"""Unified CLI for viblivion-qa (`vibqa`)."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import uvicorn

from vibqa.compare.image_diff import compare_images
from vibqa.compare.orchestrator import compare_runs
from vibqa.compare.pe_audit import audit_viblivion_exe
from vibqa.config import AppConfig, load_config
from vibqa.db import Database
from vibqa.doctor import run_doctor
from vibqa.runners.retail_oracle import run_retail_capture
from vibqa.runners.viblivion_runner import fetch_viblivion_release, run_viblivion_scenario
from vibqa.sandbox import (
    compute_retail_oracle_fingerprint,
    filter_retail_ini_overrides,
    ini_overrides_dict,
    normalize_ini_overrides,
)
from vibqa.scenarios import import_confirmed_scenarios, load_scenario_index
from vibqa.web.app import create_app
from vibqa.worker import run_worker_loop


def init_workspace(cfg: AppConfig) -> int:
    """Ensure runtime directories, initialize SQLite schema, and sync scenarios."""
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    entries = load_scenario_index(cfg.scenarios_dir)
    if entries:
        db.sync_scenarios_from_index(entries)
    rep = run_doctor(cfg)
    db.save_doctor_snapshot(rep["ok"], rep["checks"])
    print(f"Initialized database at {cfg.db_path} ({len(entries)} scenarios synced)")
    return 0


def _sync_db(cfg: AppConfig) -> Database:
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    entries = load_scenario_index(cfg.scenarios_dir)
    if entries:
        db.sync_scenarios_from_index(entries)
    return db


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="vibqa", description="viblivion differential QA harness")
    parser.add_argument("--config", help="Path to config.toml", default=None)
    sub = parser.add_subparsers(dest="cmd", required=True)

    sub.add_parser("init", help="Initialize runtime dirs, SQLite schema, and sync scenarios")

    doc = sub.add_parser("doctor", help="Run environment & dependency preflight checks")
    doc.add_argument("--json", action="store_true", help="Output raw JSON")

    sub.add_parser("import-scenarios", help="Import confirmed scenarios from oblivion-host")

    pe = sub.add_parser("pe-audit", help="Audit an executable's PE imports and runtime DLL isolation")
    pe.add_argument("exe", help="Path to PE executable")

    di = sub.add_parser("diff-images", help="Compare two screenshots using SSIM, tile RMSE, and diff boxes")
    di.add_argument("ref", help="Reference screenshot path")
    di.add_argument("cand", help="Candidate screenshot path")
    di.add_argument("--out", help="Optional output directory for diff_x4.png and heatmap.png", default=None)

    fr = sub.add_parser("fetch-release", help="Download and audit an official viblivion Windows release")
    fr.add_argument("--tag", default="v0.0.2")

    cap = sub.add_parser("capture-retail", help="Capture a confirmed scenario on Retail 32-bit Oblivion")
    cap.add_argument("scenario", help="Scenario name (e.g. s_fight)")
    cap.add_argument("--timeout", type=int, default=240)
    cap.add_argument("--ini", action="append", default=[], metavar="SECTION:KEY=VALUE")
    cap.add_argument("--keep-sandbox", action="store_true")

    rv = sub.add_parser("run-viblivion", help="Run a confirmed scenario on 64-bit viblivion")
    rv.add_argument("scenario", help="Scenario name (e.g. s_look_around)")
    rv.add_argument("--build-id", type=int, default=None)
    rv.add_argument("--timeout", type=int, default=180)
    rv.add_argument("--fps", type=int, default=0, help="Frame cap for Display:iMaxFPS (0 = unlocked default)")
    rv.add_argument("--ini", action="append", default=[], metavar="SECTION:KEY=VALUE")
    rv.add_argument("--validation", default="", help="VK_RHI_VALIDATION mode (core|sync|gpuav|bp)")
    rv.add_argument("--keep-sandbox", action="store_true")

    rab = sub.add_parser(
        "run-ab",
        help="Run or reuse Retail Golden + run viblivion + persist differential scorecard JSON",
    )
    rab.add_argument("scenario", help="Scenario name (e.g. s_look_around)")
    rab.add_argument("--build-id", type=int, default=None)
    rab.add_argument(
        "--fps", type=int, default=0, help="Frame cap for Display:iMaxFPS (0 = unlocked default)"
    )
    rab.add_argument("--ini", action="append", default=[], metavar="SECTION:KEY=VALUE")
    rab.add_argument("--refresh-retail", action="store_true")
    rab.add_argument("--validation", default="", help="VK_RHI_VALIDATION mode (core|sync|gpuav|bp)")
    rab.add_argument("--timeout", type=int, default=180)
    rab.add_argument("--retail-timeout", type=int, default=240)
    rab.add_argument("--keep-sandbox", action="store_true")

    srv = sub.add_parser("serve", help="Run the background WebUI HTTP + SSE server")
    srv.add_argument("--host", default=None)
    srv.add_argument("--port", type=int, default=None)

    wrk = sub.add_parser("worker", help="Run the background job worker")
    wrk.add_argument("--once", action="store_true", help="Process at most one queued job and exit")
    wrk.add_argument("--poll-interval", type=float, default=1.0)

    args = parser.parse_args(argv)
    cfg = load_config(args.config)

    if args.cmd == "init":
        return init_workspace(cfg)

    if args.cmd == "doctor":
        rep = run_doctor(cfg)
        if cfg.db_path.parent.exists():
            db = Database(cfg.db_path)
            db.init_schema()
            db.save_doctor_snapshot(rep["ok"], rep["checks"])
        if args.json:
            print(json.dumps(rep, indent=2))
        else:
            print(f"vibqa doctor: {'PASS' if rep['ok'] else 'ISSUES FOUND'}")
            for chk in rep["checks"]:
                tag = chk["status"].upper().ljust(4)
                print(f"  [{tag}] {chk['name']:<24} {chk['summary']}")
                if chk["status"] != "ok" and chk.get("fix_hint"):
                    print(f"         hint: {chk['fix_hint']}")
        return 0 if rep["ok"] else 1

    if args.cmd == "import-scenarios":
        entries = import_confirmed_scenarios(cfg.oblivion_host_repo, cfg.scenarios_dir)
        db = Database(cfg.db_path)
        db.init_schema()
        db.sync_scenarios_from_index(entries)
        print(f"Imported and synced {len(entries)} confirmed scenarios into {cfg.scenarios_dir}")
        return 0

    if args.cmd == "pe-audit":
        rep = audit_viblivion_exe(Path(args.exe))
        print(json.dumps(rep, indent=2))
        return 0 if rep["ok"] else 1

    if args.cmd == "diff-images":
        out_dir = Path(args.out) if args.out else None
        res = compare_images(
            Path(args.ref),
            Path(args.cand),
            diff_out_path=(out_dir / "diff_x4.png") if out_dir else None,
            heatmap_out_path=(out_dir / "heatmap.png") if out_dir else None,
        )
        print(json.dumps(res.to_dict(), indent=2))
        return 0

    if args.cmd == "fetch-release":
        db = _sync_db(cfg)
        res = fetch_viblivion_release(cfg, db, tag=args.tag)
        print(json.dumps(res, indent=2))
        return 0 if res["pe_audit"]["ok"] else 1

    if args.cmd == "capture-retail":
        db = _sync_db(cfg)
        retail_ov = filter_retail_ini_overrides(normalize_ini_overrides(args.ini))
        run = run_retail_capture(
            cfg,
            db,
            args.scenario,
            timeout_s=args.timeout,
            ini_overrides=retail_ov or None,
            keep_sandbox=args.keep_sandbox,
        )
        print(json.dumps(run, indent=2))
        return 0 if run.get("status") == "ok" else 1

    if args.cmd == "run-viblivion":
        db = _sync_db(cfg)
        ini_ov = normalize_ini_overrides(args.ini)
        run = run_viblivion_scenario(
            cfg,
            db,
            args.scenario,
            build_id=args.build_id,
            timeout_s=args.timeout,
            parity_fps=args.fps,
            ini_overrides=ini_ov or None,
            validation_mode=args.validation,
            keep_sandbox=args.keep_sandbox,
        )
        print(json.dumps(run, indent=2))
        return 0 if run.get("status") == "ok" else 1

    if args.cmd == "run-ab":
        db = _sync_db(cfg)
        ini_ov = normalize_ini_overrides(args.ini)
        retail_ov = filter_retail_ini_overrides(ini_ov)
        expected_fp = compute_retail_oracle_fingerprint(
            cfg.sandbox_config_dir,
            width=640,
            height=480,
            ffdup=0,
            state_every=1,
            ini_overrides=retail_ov or None,
        )
        retail_runs = [
            r
            for r in db.list_runs(scenario_name=args.scenario, engine_kind="retail", limit=25)
            if r["status"] == "ok"
        ]
        retail_run = next(
            (r for r in retail_runs if r.get("summary", {}).get("oracle_fingerprint") == expected_fp),
            None,
        )
        reused_retail = False
        if args.refresh_retail or retail_run is None:
            retail_run = run_retail_capture(
                cfg,
                db,
                args.scenario,
                timeout_s=args.retail_timeout,
                ini_overrides=retail_ov or None,
                keep_sandbox=args.keep_sandbox,
            )
            if retail_run.get("status") != "ok":
                print(json.dumps({"error": "Retail capture failed", "retail_run": retail_run}, indent=2))
                return 1
        else:
            reused_retail = True

        vib_run = run_viblivion_scenario(
            cfg,
            db,
            args.scenario,
            build_id=args.build_id,
            timeout_s=args.timeout,
            parity_fps=args.fps,
            ini_overrides=ini_ov or None,
            validation_mode=args.validation,
            keep_sandbox=args.keep_sandbox,
        )
        if vib_run.get("status") != "ok":
            print(
                json.dumps(
                    {"error": "viblivion run failed", "retail_run": retail_run, "viblivion_run": vib_run},
                    indent=2,
                )
            )
            return 1

        cmp_res = compare_runs(
            cfg, db, int(retail_run["id"]), int(vib_run["id"]), persist_observations=True
        )
        out = {
            "scenario": args.scenario,
            "retail_run_id": int(retail_run["id"]),
            "reused_retail": reused_retail,
            "viblivion_run_id": int(vib_run["id"]),
            "parity_fps": vib_run.get("summary", {}).get("parity_fps", args.fps),
            "parity_profile": vib_run.get("summary", {}).get("parity_profile"),
            "ini_overrides": ini_overrides_dict(ini_ov),
            "perf": vib_run.get("summary", {}).get("perf", {}),
            "scorecard": cmp_res.get("scorecard"),
        }
        print(json.dumps(out, indent=2, default=str))
        return 0

    if args.cmd == "serve":
        _sync_db(cfg)
        app = create_app(cfg)
        uvicorn.run(
            app,
            host=args.host or cfg.web_host,
            port=args.port or cfg.web_port,
            log_level="info",
        )
        return 0

    if args.cmd == "worker":
        return run_worker_loop(cfg, once=args.once, poll_interval=args.poll_interval)

    return 2


if __name__ == "__main__":
    sys.exit(main())
