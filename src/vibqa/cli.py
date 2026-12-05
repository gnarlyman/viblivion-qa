"""Unified CLI for viblivion-qa (`vibqa`)."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import sys
import time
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


def _write_json_atomic(path: Path, payload: dict[str, object]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(payload, indent=2, default=str), encoding="utf-8")
    tmp.replace(path)


def _retail_oracle_matches(
    retail_run: dict[str, object],
    expected_fp: dict[str, object],
    *,
    reuse_any_retail: bool = False,
) -> bool:
    if retail_run.get("status") != "ok":
        return False
    summary = retail_run.get("summary")
    base_fp = summary.get("oracle_fingerprint") if isinstance(summary, dict) else None
    if not isinstance(base_fp, dict):
        return False
    if not reuse_any_retail:
        return base_fp == expected_fp
    return (
        base_fp.get("width") == expected_fp.get("width")
        and base_fp.get("height") == expected_fp.get("height")
        and base_fp.get("ini_sha256") == expected_fp.get("ini_sha256")
        and base_fp.get("ini_overrides_sha256") == expected_fp.get("ini_overrides_sha256")
    )


def _find_resumable_comparison(
    db: Database,
    scenario_name: str,
    *,
    build_id: int,
    harness_mode: str,
    shim_fps: int,
    parity_fps: int,
    ini_ov_dict: dict[str, str],
    expected_fp: dict[str, object],
    refresh_retail: bool,
    reuse_any_retail: bool = False,
) -> dict[str, object] | None:
    if refresh_retail:
        return None
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT baseline_run_id, candidate_run_id, headline_pct, visual_pct, state_memory_pct,
                   audio_config_pct, stability_rhi_pct, hard_gate_failed, verdict_label
            FROM comparison_summaries
            WHERE scenario_name = ?
            ORDER BY updated_at DESC
            """,
            (scenario_name,),
        ).fetchall()
    for row in rows:
        cand = db.get_run(int(row["candidate_run_id"]))
        base = db.get_run(int(row["baseline_run_id"]))
        if not cand or not base:
            continue
        if cand.get("status") != "ok" or base.get("status") != "ok":
            continue
        if cand.get("build_id") != build_id or base.get("engine_kind") != "retail":
            continue
        cs = cand.get("summary") or {}
        if str(cs.get("harness_mode") or "tier0") != harness_mode:
            continue
        if harness_mode == "shim":
            if int(cs.get("shim_fps") or 60) != int(shim_fps):
                continue
        elif int(cs.get("parity_fps") or 0) != int(parity_fps):
            continue
        if dict(cs.get("ini_overrides") or {}) != ini_ov_dict:
            continue
        if not _retail_oracle_matches(base, expected_fp, reuse_any_retail=reuse_any_retail):
            continue
        return {
            "baseline_run_id": int(row["baseline_run_id"]),
            "candidate_run_id": int(row["candidate_run_id"]),
            "headline_pct": row["headline_pct"],
            "visual_pct": row["visual_pct"],
            "state_memory_pct": row["state_memory_pct"],
            "audio_config_pct": row["audio_config_pct"],
            "stability_rhi_pct": row["stability_rhi_pct"],
            "hard_gate_failed": bool(row["hard_gate_failed"]),
            "verdict_label": row["verdict_label"],
        }
    return None


def _run_sweep_cmd(cfg: AppConfig, args: argparse.Namespace) -> int:
    db = _sync_db(cfg)
    builds = db.list_builds(limit=100)
    if args.build_id is not None:
        target_build = next((b for b in builds if int(b["id"]) == int(args.build_id)), None)
        if target_build is None:
            print(json.dumps({"error": f"Build #{args.build_id} not found"}))
            return 1
    else:
        target_build = next(
            (b for b in builds if b["engine_kind"] == "viblivion" and b["status"] == "ready"),
            None,
        )
        if target_build is None:
            print(json.dumps({"error": "No ready viblivion build registered."}))
            return 1
    build_id = int(target_build["id"])

    mode_norm = "shim" if args.shim else "tier0"
    shim_fps_i = int(args.shim_fps)
    if mode_norm == "shim" and (shim_fps_i < 1 or shim_fps_i > 1000):
        print(json.dumps({"error": f"--shim-fps must be 1..1000, got {shim_fps_i}"}))
        return 1
    parallel_retail = max(1, min(3, int(args.parallel_retail)))

    ini_ov = normalize_ini_overrides(args.ini)
    retail_ov = filter_retail_ini_overrides(ini_ov)
    ini_ov_dict = ini_overrides_dict(ini_ov)
    expected_fp = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir,
        width=640,
        height=480,
        ffdup=0,
        state_every=1,
        ini_overrides=retail_ov or None,
    )

    all_confirmed = db.list_scenarios(status="confirmed")
    by_name = {s["name"]: s for s in all_confirmed}
    if args.scenarios.strip():
        req_names = [n.strip() for n in args.scenarios.split(",") if n.strip()]
        scenarios: list[dict[str, object]] = []
        for req in req_names:
            sc = by_name.get(req) or db.get_scenario(req)
            if sc is None:
                print(json.dumps({"error": f"Scenario not found: {req}"}))
                return 1
            scenarios.append(sc)
    else:
        scenarios = sorted(all_confirmed, key=lambda s: (int(s["exit_frame"]), str(s["name"])))

    report_out: Path | None = args.report_out
    results: dict[str, dict[str, object]] = {}
    need_retail: list[dict[str, object]] = []
    retail_cache: dict[str, dict[str, object]] = {}
    active_list: list[dict[str, object]] = []

    for sc in scenarios:
        sc_name = str(sc["name"])
        if args.resume:
            resumed = _find_resumable_comparison(
                db,
                sc_name,
                build_id=build_id,
                harness_mode=mode_norm,
                shim_fps=shim_fps_i,
                parity_fps=int(args.fps),
                ini_ov_dict=ini_ov_dict,
                expected_fp=expected_fp,
                refresh_retail=bool(args.refresh_retail),
                reuse_any_retail=bool(args.reuse_any_retail),
            )
            if resumed is not None:
                results[sc_name] = {"scenario": sc_name, "status": "resumed", **resumed}
                continue
        active_list.append(sc)
        if not args.refresh_retail:
            retail_runs = db.list_runs(scenario_name=sc_name, engine_kind="retail", limit=25)
            r_match = next(
                (r for r in retail_runs if _retail_oracle_matches(r, expected_fp, reuse_any_retail=False)),
                None,
            )
            if r_match is None and bool(args.reuse_any_retail):
                r_match = next(
                    (r for r in retail_runs if _retail_oracle_matches(r, expected_fp, reuse_any_retail=True)),
                    None,
                )
            if r_match is not None:
                retail_cache[sc_name] = r_match
                continue
        need_retail.append(sc)

    report_state: dict[str, object] = {
        "build_id": build_id,
        "build_label": target_build.get("label", ""),
        "harness_mode": mode_norm,
        "shim_fps": shim_fps_i if mode_norm == "shim" else None,
        "parity_fps": int(args.fps),
        "total_scenarios": len(scenarios),
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "results": results,
    }
    if report_out is not None:
        _write_json_atomic(report_out, report_state)

    total_n = len(scenarios)
    print(
        f"Sweep build=#{build_id} ({target_build.get('label')}) mode={mode_norm} "
        f"scenarios={total_n} resumed={len(results)} missing_retail={len(need_retail)} "
        f"parallel_retail={parallel_retail}",
        flush=True,
    )

    # Phase 1: Capture missing Retail Golden runs (bounded concurrency <= 3)
    if need_retail:
        def _cap_one(sc_obj: dict[str, object]) -> tuple[str, dict[str, object] | None, str]:
            sc_name = str(sc_obj["name"])
            exit_f = int(sc_obj.get("exit_frame") or 1800)
            r_timeout = min(2400, max(360, int(exit_f * 0.20) + 180))
            try:
                run = run_retail_capture(
                    cfg,
                    db,
                    sc_name,
                    timeout_s=r_timeout,
                    ini_overrides=retail_ov or None,
                )
                return sc_name, run, ""
            except Exception as exc:
                return sc_name, None, f"{type(exc).__name__}: {exc}"

        with concurrent.futures.ThreadPoolExecutor(max_workers=parallel_retail) as pool:
            futs = [pool.submit(_cap_one, sc_obj) for sc_obj in need_retail]
            for idx, fut in enumerate(concurrent.futures.as_completed(futs), start=1):
                sc_name, run, err = fut.result()
                if run is not None and run.get("status") == "ok":
                    retail_cache[sc_name] = run
                    print(
                        f"  [Retail {idx}/{len(need_retail)}] {sc_name}: ok run=#{run['id']} "
                        f"({run.get('summary', {}).get('wall_seconds')}s)",
                        flush=True,
                    )
                else:
                    msg = err or (run.get("summary", {}).get("diagnostic") if run else "failed")
                    retail_cache[sc_name] = run or {"status": "error", "diagnostic": msg}
                    print(
                        f"  [Retail {idx}/{len(need_retail)}] {sc_name}: FAILED ({msg[:120]})",
                        flush=True,
                    )

    # Phase 2: Sequential viblivion runs + differential scoring
    for idx, sc_obj in enumerate(active_list, start=1):
        sc_name = str(sc_obj["name"])
        exit_f = int(sc_obj.get("exit_frame") or 1800)
        v_timeout = min(900, max(180, int(exit_f * 0.06) + 180))
        r_run = retail_cache.get(sc_name)
        if r_run is None or r_run.get("status") != "ok":
            err_msg = (
                (r_run.get("summary") or {}).get("diagnostic")
                if isinstance(r_run, dict) and isinstance(r_run.get("summary"), dict)
                else (r_run.get("diagnostic") if isinstance(r_run, dict) else "Retail missing")
            )
            results[sc_name] = {
                "scenario": sc_name,
                "status": "retail_failed",
                "baseline_run_id": r_run.get("id") if isinstance(r_run, dict) else None,
                "error": str(err_msg or "Retail capture failed"),
            }
            print(f"[{idx}/{len(active_list)}] {sc_name}: RETAIL_FAILED", flush=True)
            if report_out is not None:
                _write_json_atomic(report_out, report_state)
            continue

        base_id = int(r_run["id"])
        try:
            v_run = run_viblivion_scenario(
                cfg,
                db,
                sc_name,
                build_id=build_id,
                timeout_s=v_timeout,
                parity_fps=int(args.fps),
                harness_mode=mode_norm,
                shim_fps=shim_fps_i,
                ini_overrides=ini_ov or None,
                validation_mode=args.validation,
            )
        except Exception as exc:
            results[sc_name] = {
                "scenario": sc_name,
                "status": "viblivion_exception",
                "baseline_run_id": base_id,
                "error": f"{type(exc).__name__}: {exc}",
            }
            print(
                f"[{idx}/{len(active_list)}] {sc_name}: EXCEPTION {type(exc).__name__}: {exc}",
                flush=True,
            )
            if report_out is not None:
                _write_json_atomic(report_out, report_state)
            continue

        vs = v_run.get("summary") or {}
        cand_id = int(v_run["id"])
        if v_run.get("status") != "ok":
            results[sc_name] = {
                "scenario": sc_name,
                "status": f"vib_{v_run.get('status')}",
                "baseline_run_id": base_id,
                "candidate_run_id": cand_id,
                "exit_code": v_run.get("exit_code"),
                "frames_run": v_run.get("frames_run"),
                "shots_captured": vs.get("shots_captured"),
                "shots_expected": vs.get("shots_expected"),
                "wall_seconds": vs.get("wall_seconds"),
                "host_changed": vs.get("host_changed", []),
                "diagnostic": vs.get("diagnostic", ""),
            }
            print(
                f"[{idx}/{len(active_list)}] {sc_name}: VIB_{str(v_run.get('status')).upper()} "
                f"rc={v_run.get('exit_code')} frames={v_run.get('frames_run')} "
                f"shots={vs.get('shots_captured')}/{vs.get('shots_expected')}",
                flush=True,
            )
            if report_out is not None:
                _write_json_atomic(report_out, report_state)
            continue

        cmp_res = compare_runs(cfg, db, base_id, cand_id, persist_observations=True)
        card = cmp_res.get("scorecard") or {}
        tracks = card.get("tracks") or {}
        results[sc_name] = {
            "scenario": sc_name,
            "status": "ok",
            "baseline_run_id": base_id,
            "candidate_run_id": cand_id,
            "wall_seconds": vs.get("wall_seconds"),
            "avg_fps": (vs.get("perf") or {}).get("avg_fps"),
            "shots_captured": vs.get("shots_captured"),
            "shots_expected": vs.get("shots_expected"),
            "saves_captured": vs.get("saves_captured"),
            "host_changed": vs.get("host_changed", []),
            "headline_pct": card.get("headline_pct"),
            "visual_pct": (tracks.get("visual") or {}).get("pct"),
            "state_memory_pct": (tracks.get("state_memory") or {}).get("pct"),
            "audio_config_pct": (tracks.get("audio_config") or {}).get("pct"),
            "stability_rhi_pct": (tracks.get("stability_rhi") or {}).get("pct"),
            "hard_gate_failed": card.get("hard_gate_failed"),
            "verdict_label": card.get("verdict_label"),
        }
        print(
            f"[{idx}/{len(active_list)}] {sc_name}: {card.get('verdict_label')} "
            f"head={card.get('headline_pct')}% vis={(tracks.get('visual') or {}).get('pct')}% "
            f"state={(tracks.get('state_memory') or {}).get('pct')}% "
            f"({vs.get('wall_seconds')}s)",
            flush=True,
        )
        if report_out is not None:
            _write_json_atomic(report_out, report_state)

    report_state["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if report_out is not None:
        _write_json_atomic(report_out, report_state)
    print(json.dumps({"build_id": build_id, "completed": len(results)}, indent=2))
    return 0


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
    rv.add_argument(
        "--shim",
        action="store_true",
        help="Use Tier-2 SDL2 proxy shim (virtual fixed clock + raw input replay)",
    )
    rv.add_argument(
        "--shim-fps",
        type=int,
        default=60,
        help="Virtual FPS rate in Hz when --shim is enabled (1..1000, default: 60)",
    )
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
    rab.add_argument(
        "--shim",
        action="store_true",
        help="Use Tier-2 SDL2 proxy shim (virtual fixed clock + raw input replay)",
    )
    rab.add_argument(
        "--shim-fps",
        type=int,
        default=60,
        help="Virtual FPS rate in Hz when --shim is enabled (1..1000, default: 60)",
    )
    rab.add_argument("--ini", action="append", default=[], metavar="SECTION:KEY=VALUE")
    rab.add_argument("--refresh-retail", action="store_true")
    rab.add_argument("--validation", default="", help="VK_RHI_VALIDATION mode (core|sync|gpuav|bp)")
    rab.add_argument("--timeout", type=int, default=180)
    rab.add_argument("--retail-timeout", type=int, default=240)
    rab.add_argument("--keep-sandbox", action="store_true")

    swp = sub.add_parser(
        "sweep",
        help="Run a full differential sweep across confirmed scenarios (Retail Golden vs viblivion)",
    )
    swp.add_argument("--build-id", type=int, default=None)
    swp.add_argument(
        "--shim",
        action="store_true",
        help="Use Tier-2 SDL2 proxy shim (virtual fixed clock + raw input replay)",
    )
    swp.add_argument(
        "--shim-fps",
        type=int,
        default=60,
        help="Virtual FPS rate in Hz when --shim is enabled (1..1000, default: 60)",
    )
    swp.add_argument(
        "--fps", type=int, default=0, help="Frame cap for Display:iMaxFPS (0 = unlocked default)"
    )
    swp.add_argument("--ini", action="append", default=[], metavar="SECTION:KEY=VALUE")
    swp.add_argument("--refresh-retail", action="store_true")
    swp.add_argument(
        "--reuse-any-retail",
        action="store_true",
        help=(
            "Reuse latest OK Retail Golden (preferring current oracle_fingerprint, "
            "else matching resolution/INI) instead of recapturing stale v4/v5 oracles"
        ),
    )
    swp.add_argument(
        "--scenarios",
        default="",
        help="Optional comma-separated subset of scenario names (default: all confirmed)",
    )
    swp.add_argument(
        "--resume",
        action="store_true",
        help="Skip scenarios already compared for this build/mode/oracle fingerprint",
    )
    swp.add_argument(
        "--parallel-retail",
        type=int,
        default=1,
        help="Concurrent missing Retail Golden captures before sequential viblivion (1..3, default: 1)",
    )
    swp.add_argument("--validation", default="", help="VK_RHI_VALIDATION mode (core|sync|gpuav|bp)")
    swp.add_argument(
        "--report-out",
        type=Path,
        default=None,
        help="Optional incremental JSON report output path updated after each scenario",
    )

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
            harness_mode="shim" if args.shim else "tier0",
            shim_fps=args.shim_fps,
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
            harness_mode="shim" if args.shim else "tier0",
            shim_fps=args.shim_fps,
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
            "harness_mode": vib_run.get("summary", {}).get("harness_mode", "tier0"),
            "parity_fps": vib_run.get("summary", {}).get("parity_fps", args.fps),
            "parity_profile": vib_run.get("summary", {}).get("parity_profile"),
            "ini_overrides": ini_overrides_dict(ini_ov),
            "perf": vib_run.get("summary", {}).get("perf", {}),
            "scorecard": cmp_res.get("scorecard"),
        }
        print(json.dumps(out, indent=2, default=str))
        return 0

    if args.cmd == "sweep":
        return _run_sweep_cmd(cfg, args)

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
