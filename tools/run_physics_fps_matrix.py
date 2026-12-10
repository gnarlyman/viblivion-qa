"""Multi-FPS + VRR physics regression matrix runner across bPhysicsInterpolation=0 and 1."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import re
import time
from pathlib import Path
from typing import Any

from vibqa.compare.orchestrator import compare_runs, find_matching_vib_run
from vibqa.compare.state_diff import (
    compare_multi_fps_trajectories,
    parse_shim_state_jsonl,
)
from vibqa.compare.subsystem_diff import parse_harness_audio_and_stats
from vibqa.config import AppConfig, load_config
from vibqa.db import Database
from vibqa.runners.retail_oracle import (
    retail_inputs_current,
    run_retail_capture,
    run_retail_golden,
)
from vibqa.runners.viblivion_runner import (
    DEFAULT_LOAD_PAUSE,
    DEFAULT_RETAIL_CLOCK,
    effective_retail_clock,
    normalize_shim_jitter,
    parse_shim_jitter_rates,
    run_viblivion_scenario,
    shim_dll_match_sha,
    shim_jitter_mean_fps,
)
from vibqa.sandbox import compute_retail_oracle_fingerprint, ini_overrides_dict
from vibqa.scenarios import load_scenario_index

DEFAULT_PHYSICS_MATRIX_SCENARIOS: tuple[str, ...] = (
    # Domain 1: Ground locomotion & geometry
    "s_walk",
    "s_strafe",
    "s_g54_warehouse_moveto_probe",
    "s_g60_roxey_hearth_probe",
    # Domains 1 & 2: Sprint, sneak, jumping, steep slopes & fall damage
    "s_unlocked_fps_240hz_simulation_parity",
    "s_phys_jump_slope_fall_damage",
    # Domains 3 & 4: Water swimming, cliff plunge, buoyancy, underwater drag & mounted horse physics
    "s_water_swim_horse",
    "s_phys_water_plunge_bob_arrow",
    "s_phys_mounted_horse_gallop_turn_jump_slope",
    # Domain 5: World rigid bodies, traps, continuous DPS/pushback, ragdoll & Z-grab spring
    "s_havok_alchemy_traps",
    "s_phys_traps_dps_pushback_ragdoll",
    # Domains 6 & 7: Combat, knockback, ballistic arrows, spells, actor pushing, broadphase & camera
    "s_combat_knockback_ragdoll_block",
    "s_bow_staves",
    "s_spells_ranged_summon",
    "s_phys_ballistic_arrow_drop_push_cam",
    "s_broadphase_transition_crash",
    "s_triangle_pick_distance_scaling",
)

CORE_PROBE_SCENARIOS: tuple[str, ...] = (
    "s_unlocked_fps_240hz_simulation_parity",
    "s_phys_jump_slope_fall_damage",
    "s_water_swim_horse",
    "s_phys_water_plunge_bob_arrow",
    "s_phys_traps_dps_pushback_ragdoll",
    "s_phys_ballistic_arrow_drop_push_cam",
    "s_combat_knockback_ragdoll_block",
    "s_g54_warehouse_moveto_probe",
)

CON_VAL_RE = re.compile(r">> (-?\d+(?:\.\d+)?)")


def _extract_console_floats(harness_log: Path) -> list[tuple[str, float]]:
    """Extract (prompt_or_tag, value) pairs from Harness.log `con:` output lines."""
    if not harness_log.is_file():
        return []
    out: list[tuple[str, float]] = []
    for raw in harness_log.read_text(encoding="utf-8", errors="replace").splitlines():
        if " con: " not in raw:
            continue
        msg = raw.split(" con: ", 1)[1].strip()
        m = CON_VAL_RE.search(msg)
        if m:
            prefix = msg[: m.start()].strip()
            out.append((prefix, float(m.group(1))))
    return out


def _extract_domain_probes(scenario_name: str, art_dir: Path) -> dict[str, Any]:
    """Extract scenario-specific discrete/continuous physics indicators from run artifacts."""
    shim_p = art_dir / "shim_state.jsonl"
    harness_p = art_dir / "Harness.log"
    samples = parse_shim_state_jsonl(shim_p) if shim_p.is_file() else []
    active = [s for s in samples if s.world_frame is not None and s.mode == 1]
    con_vals = _extract_console_floats(harness_p)
    probes: dict[str, Any] = {
        "console_values": [[k, round(v, 3)] for k, v in con_vals],
    }
    if not active:
        return probes

    zs = [s.pos[2] for s in active]
    xs = [s.pos[0] for s in active]
    ys = [s.pos[1] for s in active]
    hps = [s.hp for s in active if s.hp is not None]
    probes["end_pos"] = [round(v, 3) for v in active[-1].pos]
    probes["min_z"] = round(min(zs), 3)
    probes["max_z"] = round(max(zs), 3)
    if hps:
        probes["min_hp"] = round(min(hps), 3)
        probes["end_hp"] = round(hps[-1], 3)

    if scenario_name == "s_phys_water_plunge_bob_arrow":
        # Minimum Z reached during the Z=1100 cliff plunge into deep Lake Rumare (after Z>1080 teleport)
        i_cliff = next((i for i, z in enumerate(zs) if z > 1080.0), 0)
        underwater = [
            s.pos[2]
            for s in active[i_cliff:]
            if abs(s.pos[1] - 65500.0) < 40.0 and s.pos[2] < 20.0
        ]
        probes["plunge_min_z"] = round(min(underwater), 3) if underwater else round(min(zs[i_cliff:]), 3)
    elif scenario_name == "s_phys_traps_dps_pushback_ragdoll":
        # Continuous gas trap HP loss & MQ09 barrier pushback min_y
        probes["min_y"] = round(min(ys), 3)
        probes["max_y"] = round(max(ys), 3)
    elif scenario_name == "s_phys_ballistic_arrow_drop_push_cam":
        # Minimum X reached while pushing TestMage West along Talos Bridge from X=6800
        bridge_xs = [x for x in xs if 4000.0 <= x <= 7000.0]
        if bridge_xs:
            probes["min_bridge_x"] = round(min(bridge_xs), 3)
    elif scenario_name == "s_phys_jump_slope_fall_damage":
        # Standing jump apex on Talos Bridge (bridge deck ~1025..1120 before Z=1950 fall)
        jump_zs = [z for z in zs if 1020.0 <= z <= 1250.0]
        if jump_zs:
            probes["jump_apex_z"] = round(max(jump_zs), 3)
    return probes


def _retail_timeout_for(sc_row: dict[str, Any]) -> int:
    exit_f = int(sc_row.get("exit_frame") or 1800)
    return min(2400, max(360, int(exit_f * 0.20) + 180))


def _ensure_retail_golden(
    cfg: AppConfig,
    db: Database,
    sc_row: dict[str, Any],
    *,
    expected_fp: dict[str, Any],
) -> dict[str, Any] | None:
    sc_name = str(sc_row["name"])
    existing = [
        r
        for r in db.list_runs(scenario_name=sc_name, engine_kind="retail", limit=25)
        if r.get("status") == "ok" and retail_inputs_current(cfg, r)
    ]
    matched = next(
        (r for r in existing if (r.get("summary") or {}).get("oracle_fingerprint") == expected_fp),
        existing[0] if existing else None,
    )
    if matched is not None:
        return db.get_run(int(matched["id"]))
    return run_retail_golden(
        cfg,
        db,
        sc_name,
        capture=run_retail_capture,
        timeout_s=_retail_timeout_for(sc_row),
        ini_overrides=None,
        weather_sync=False,
    )


def run_matrix(
    cfg: AppConfig,
    *,
    build_id: int,
    scenarios: list[str],
    fps_rates: list[int],
    include_vrr: bool,
    interp_modes: list[int],
    parallel: int,
    rerun: bool,
    capture_missing_retail: bool,
    out_json: Path,
) -> dict[str, Any]:
    db = Database(cfg.db_path)
    db.init_schema()
    idx_entries = load_scenario_index(cfg.scenarios_dir)
    db.sync_scenarios_from_index(idx_entries)
    sc_by_name = {str(e["name"]): e for e in idx_entries}

    missing_sc = [s for s in scenarios if s not in sc_by_name]
    if missing_sc:
        raise KeyError(f"Unknown scenario(s): {missing_sc}")

    builds = db.list_builds(limit=100)
    build_row = next((b for b in builds if int(b["id"]) == int(build_id)), None)
    if build_row is None:
        raise KeyError(f"Build #{build_id} not found")

    expected_fp = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir,
        width=640,
        height=480,
        ffdup=0,
        state_every=1,
        ini_overrides=None,
        weather_sync=False,
    )

    # Step 1: Resolve or capture Retail goldens sequentially/parallel-4 BEFORE viblivion runs (H-38).
    retail_runs: dict[str, dict[str, Any] | None] = {}
    stale_retail_scenarios: set[str] = set()
    need_capture: list[dict[str, Any]] = []
    for sc_name in scenarios:
        all_ret = db.list_runs(scenario_name=sc_name, engine_kind="retail", limit=25)
        existing = [
            r
            for r in all_ret
            if r.get("status") == "ok" and retail_inputs_current(cfg, r)
        ]
        if all_ret and not existing:
            stale_retail_scenarios.add(sc_name)
        matched = next(
            (r for r in existing if (r.get("summary") or {}).get("oracle_fingerprint") == expected_fp),
            existing[0] if existing else None,
        )
        if matched is not None:
            retail_runs[sc_name] = db.get_run(int(matched["id"]))
        elif capture_missing_retail:
            need_capture.append(sc_by_name[sc_name])
        else:
            retail_runs[sc_name] = None

    if need_capture:
        print(f"[matrix] Capturing {len(need_capture)} missing Retail golden(s) first...", flush=True)
        with concurrent.futures.ThreadPoolExecutor(max_workers=min(4, parallel)) as r_pool:
            futs = {
                r_pool.submit(_ensure_retail_golden, cfg, db, sc_row, expected_fp=expected_fp): str(
                    sc_row["name"]
                )
                for sc_row in need_capture
            }
            for fut in concurrent.futures.as_completed(futs):
                sc_name = futs[fut]
                r_run = fut.result()
                retail_runs[sc_name] = r_run
                st = r_run.get("status") if r_run else "none"
                rid = r_run.get("id") if r_run else None
                print(f"  [Retail] {sc_name}: status={st} run_id={rid}", flush=True)

    # Step 2: Build (scenario, interp, rate_label, shim_fps, shim_jitter) job table.
    rate_specs: list[tuple[str, int, str]] = [(f"{r}hz", int(r), "") for r in fps_rates]
    if include_vrr:
        rate_specs.append(("vrr", 60, normalize_shim_jitter("1")))

    shim_sha = shim_dll_match_sha(cfg)
    existing_runs: dict[tuple[str, int, str], dict[str, Any]] = {}
    pending_jobs: list[tuple[str, int, str, int, str]] = []

    for interp in interp_modes:
        ini_list = [("HAVOK", "bPhysicsInterpolation", str(int(interp)))] if int(interp) == 1 else []
        ini_dict = ini_overrides_dict(ini_list)
        for sc_name in scenarios:
            r_ref = retail_runs.get(sc_name)
            sc_ws = bool(((r_ref or {}).get("summary") or {}).get("weather_sync", False))
            for rate_label, fps_val, jit_spec in rate_specs:
                eff_rc = effective_retail_clock(
                    DEFAULT_RETAIL_CLOCK,
                    is_shim=True,
                    shim_fps=fps_val,
                    shim_jitter=jit_spec,
                )
                found = None
                if not rerun:
                    found = find_matching_vib_run(
                        db,
                        sc_name,
                        build_id=build_id,
                        harness_mode="shim",
                        shim_fps=fps_val,
                        ini_ov_dict=ini_dict,
                        weather_sync=sc_ws,
                        force_high_va=False,
                        load_pause=DEFAULT_LOAD_PAUSE,
                        guard_heap=0,
                        gpu_profile="default",
                        retail_clock=eff_rc,
                        shim_dll_sha=shim_sha,
                        preworld_sync="",
                        drain_workers=False,
                        shim_jitter=jit_spec,
                    )
                    if found is not None and (
                        sc_name in stale_retail_scenarios
                        or (
                            r_ref is not None
                            and str(found.get("started_at") or "") < str(r_ref.get("started_at") or "")
                        )
                    ):
                        found = None
                if found is not None:
                    existing_runs[(sc_name, interp, rate_label)] = found
                else:
                    pending_jobs.append((sc_name, interp, rate_label, fps_val, jit_spec))

    # Longest scenario * highest FPS first (LPT scheduling)
    pending_jobs.sort(
        key=lambda j: (
            -int(sc_by_name[j[0]].get("exit_frame") or 1800) * (120 if j[4] else j[3]),
            j[0],
        )
    )
    print(
        f"[matrix] Build #{build_id} ({build_row.get('label')}): "
        f"reused={len(existing_runs)} pending={len(pending_jobs)} parallel={parallel}",
        flush=True,
    )

    def _run_job(job: tuple[str, int, str, int, str]) -> tuple[tuple[str, int, str], dict[str, Any]]:
        sc_name, interp, rate_label, fps_val, jit_spec = job
        sc_row = sc_by_name[sc_name]
        exit_f = int(sc_row.get("exit_frame") or 1800)
        eff_rate = (
            shim_jitter_mean_fps(parse_shim_jitter_rates(jit_spec)) if jit_spec else float(fps_val)
        )
        timeout_s = min(1800, max(180, int(exit_f * 0.06 * max(1.0, eff_rate / 60.0)) + 180))
        ini_list = [("HAVOK", "bPhysicsInterpolation", "1")] if int(interp) == 1 else None
        r_ref = retail_runs.get(sc_name)
        r_id = int(r_ref["id"]) if (r_ref and r_ref.get("status") == "ok") else None
        sc_ws = bool(((r_ref or {}).get("summary") or {}).get("weather_sync", False))
        local_db = Database(cfg.db_path)
        t0 = time.monotonic()
        run = run_viblivion_scenario(
            cfg,
            local_db,
            sc_name,
            build_id=build_id,
            timeout_s=timeout_s,
            harness_mode="shim",
            shim_fps=fps_val,
            shim_jitter=jit_spec,
            ini_overrides=ini_list,
            weather_sync=sc_ws,
            load_pause=DEFAULT_LOAD_PAUSE,
            retail_clock=DEFAULT_RETAIL_CLOCK,
            retail_run_id=r_id,
        )
        dt_s = round(time.monotonic() - t0, 1)
        print(
            f"  [done] {sc_name} interp={interp} {rate_label}: "
            f"status={run.get('status')} V#{run.get('id')} ({dt_s}s)",
            flush=True,
        )
        return (sc_name, interp, rate_label), run

    if pending_jobs:
        with concurrent.futures.ThreadPoolExecutor(max_workers=max(1, min(12, parallel))) as pool:
            futs_v = [pool.submit(_run_job, job) for job in pending_jobs]
            for fut_v in concurrent.futures.as_completed(futs_v):
                key, run_obj = fut_v.result()
                existing_runs[key] = run_obj

    # Step 3: Score multi-FPS trajectories (vs 60 Hz Viblivion AND vs Retail 60 Hz oracle).
    matrix_results: dict[str, Any] = {}
    for interp in interp_modes:
        interp_key = f"interp_{interp}"
        interp_out: dict[str, Any] = {}
        for sc_name in scenarios:
            ref_run = existing_runs.get((sc_name, interp, "60hz"))
            if ref_run is None or ref_run.get("status") != "ok":
                interp_out[sc_name] = {
                    "status": "ref_60hz_failed",
                    "ref_run_id": ref_run.get("id") if ref_run else None,
                }
                continue
            ref_dir = Path(str(ref_run["artifact_dir"]))
            cand_dirs: dict[str, tuple[Path, float]] = {}
            run_ids: dict[str, int | None] = {"60hz": int(ref_run["id"])}
            run_statuses: dict[str, str] = {"60hz": str(ref_run.get("status"))}
            probes_by_rate: dict[str, Any] = {
                "60hz": _extract_domain_probes(sc_name, ref_dir),
            }

            for rate_label, fps_val, jit_spec in rate_specs:
                if rate_label == "60hz":
                    continue
                c_run = existing_runs.get((sc_name, interp, rate_label))
                run_ids[rate_label] = int(c_run["id"]) if c_run else None
                run_statuses[rate_label] = str(c_run.get("status")) if c_run else "missing"
                if c_run and c_run.get("status") == "ok":
                    c_dir = Path(str(c_run["artifact_dir"]))
                    eff_fps = (
                        shim_jitter_mean_fps(parse_shim_jitter_rates(jit_spec))
                        if jit_spec
                        else float(fps_val)
                    )
                    cand_dirs[rate_label] = (c_dir, round(eff_fps, 3))
                    probes_by_rate[rate_label] = _extract_domain_probes(sc_name, c_dir)

            traj = compare_multi_fps_trajectories(
                ref_dir,
                cand_dirs,
                ref_fps=60.0,
                pos_eps=2.0,
                rel_travel_eps=0.01,
                hp_eps=1.5,
            )

            retail_parity: dict[str, Any] | None = None
            r_run = retail_runs.get(sc_name)
            if r_run and r_run.get("status") == "ok":
                cmp_ret = compare_runs(
                    cfg,
                    db,
                    int(r_run["id"]),
                    int(ref_run["id"]),
                    persist_observations=False,
                )
                card = cmp_ret.get("scorecard") or {}
                st_m = (cmp_ret.get("state_comparison") or {}).get("metrics") or {}
                r_dir = Path(str(r_run["artifact_dir"]))
                r_harness = parse_harness_audio_and_stats(r_dir / "Harness.log")
                retail_parity = {
                    "retail_run_id": int(r_run["id"]),
                    "headline_pct": card.get("headline_pct"),
                    "verdict_label": card.get("verdict_label"),
                    "hard_gate_failed": card.get("hard_gate_failed"),
                    "max_pos_drift_vs_retail": st_m.get("max_pos_drift"),
                    "end_pos_drift_vs_retail": st_m.get("end_pos_drift"),
                    "retail_stats": r_harness.get("player_stats"),
                }

            all_runs_ok = all(st == "ok" for st in run_statuses.values())
            interp_out[sc_name] = {
                "status": "ok" if all_runs_ok else "partial_failure",
                "run_ids": run_ids,
                "run_statuses": run_statuses,
                "all_rates_passed": bool(all_runs_ok and traj["all_passed"]),
                "trajectory_comparison": traj,
                "domain_probes": probes_by_rate,
                "retail_60hz_parity": retail_parity,
            }
        matrix_results[interp_key] = interp_out

    report = {
        "build_id": int(build_id),
        "build_label": build_row.get("label", ""),
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "scenarios": scenarios,
        "fps_rates": fps_rates,
        "include_vrr": include_vrr,
        "interp_modes": interp_modes,
        "results": matrix_results,
    }
    out_json.parent.mkdir(parents=True, exist_ok=True)
    out_json.write_text(json.dumps(report, indent=2), encoding="utf-8")
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Run multi-FPS + VRR physics regression matrix")
    ap.add_argument("--config", default=None, help="Path to config.toml")
    ap.add_argument("--build-id", type=int, required=True, help="Target viblivion build ID")
    ap.add_argument(
        "--preset",
        choices=("full", "core"),
        default="full",
        help="Scenario preset ('full' = all 16 scenarios across 7 domains, 'core' = 8 fast probes)",
    )
    ap.add_argument("--scenarios", default="", help="Explicit comma-separated scenario override")
    ap.add_argument("--fps-list", default="60,90,120,144,240", help="Comma-separated constant FPS rates")
    ap.add_argument("--no-vrr", action="store_true", help="Skip VRR variable-dt jitter runs")
    ap.add_argument("--interp-modes", default="0,1", help="Comma-separated bPhysicsInterpolation values")
    ap.add_argument("--parallel", type=int, default=8, help="Concurrent viblivion instances (1..12)")
    ap.add_argument("--rerun", action="store_true", help="Force fresh runs without reusing DB matches")
    ap.add_argument("--no-capture-retail", action="store_true", help="Skip capturing missing Retail goldens")
    ap.add_argument("--out", type=Path, required=True, help="Output JSON report path")
    args = ap.parse_args(argv)

    cfg = load_config(args.config)
    if args.scenarios.strip():
        scenarios = [s.strip() for s in args.scenarios.split(",") if s.strip()]
    elif args.preset == "core":
        scenarios = list(CORE_PROBE_SCENARIOS)
    else:
        scenarios = list(DEFAULT_PHYSICS_MATRIX_SCENARIOS)

    fps_rates = [int(x.strip()) for x in args.fps_list.split(",") if x.strip()]
    if 60 not in fps_rates:
        fps_rates = [60, *fps_rates]
    interp_modes = [int(x.strip()) for x in args.interp_modes.split(",") if x.strip()]

    rep = run_matrix(
        cfg,
        build_id=int(args.build_id),
        scenarios=scenarios,
        fps_rates=fps_rates,
        include_vrr=not bool(args.no_vrr),
        interp_modes=interp_modes,
        parallel=max(1, min(12, int(args.parallel))),
        rerun=bool(args.rerun),
        capture_missing_retail=not bool(args.no_capture_retail),
        out_json=Path(args.out),
    )

    for interp_key, sc_map in rep["results"].items():
        passed_n = sum(1 for v in sc_map.values() if v.get("all_rates_passed"))
        print(f"[summary] {interp_key}: {passed_n}/{len(sc_map)} scenarios passed all FPS/VRR gates")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
