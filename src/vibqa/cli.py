"""Unified CLI for viblivion-qa (`vibqa`)."""

from __future__ import annotations

import argparse
import concurrent.futures
import contextlib
import faulthandler
import importlib.util
import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path

import uvicorn

from vibqa import crashes
from vibqa.compare.coverage_audit import format_coverage_audit_report, run_coverage_audit
from vibqa.compare.gpu_profiles import VALID_GPU_PROFILES, VulkanLayerUnavailableError
from vibqa.compare.image_diff import compare_images
from vibqa.compare.orchestrator import (
    classify_build_pair_scenario,
    compare_runs,
    compute_retail_delta,
    find_matching_vib_run,
    find_retail_comparison_summary,
    get_build_by_id,
    get_cached_or_compare_runs,
    shim_variant_matches,
)
from vibqa.compare.pe_audit import audit_viblivion_exe
from vibqa.compare.x64_audit import format_x64_audit_report, scan_viblivion_source
from vibqa.config import (
    SHIM_DLL_ENV,
    AppConfig,
    find_config_file,
    load_config,
    write_default_config,
)
from vibqa.db import Database
from vibqa.doctor import REQUIRED_STANDINS, detect_vs2022, run_doctor
from vibqa.mods.inputs import mod_inputs
from vibqa.mods.store import ModsInvalid, ModsMissing, fetch_for
from vibqa.probes import PREFIX as PROBE_PREFIX
from vibqa.runners.cross_save import (
    DIRECTION_RETAIL_TO_VIB,
    DIRECTION_VIB_TO_RETAIL,
    VALID_DIRECTIONS,
    run_cross_save_roundtrip,
)
from vibqa.runners.micro_fuzz import (
    MICRO_FUZZ_CATEGORIES,
    check_script_opcodes_safe,
    generate_micro_fuzz_script,
    run_micro_fuzz_batch,
)
from vibqa.runners.retail_oracle import (
    retail_inputs_current,
    run_retail_capture,
    run_retail_golden,
)
from vibqa.runners.viblivion_builder import build_viblivion_pr_stack, fetch_open_pr_numbers
from vibqa.runners.viblivion_runner import (
    DEFAULT_DRAIN_WORKERS,
    DEFAULT_LOAD_PAUSE,
    DEFAULT_RETAIL_CLOCK,
    DEFAULT_THREAD_SCHED,
    check_drain_workers_conflict,
    effective_retail_clock,
    fetch_viblivion_release,
    h121_preworld_sync_spec,
    normalize_shim_jitter,
    parse_shim_jitter_rates,
    register_viblivion_exe,
    retail_clock_phase,
    run_viblivion_scenario,
    shim_dll_match_sha,
    shim_headless,
    shim_jitter_mean_fps,
)
from vibqa.sandbox import (
    compute_retail_oracle_fingerprint,
    filter_retail_ini_overrides,
    ini_overrides_dict,
    normalize_ini_overrides,
    normalize_scenario_mod_overlays,
    normalize_scenario_obse_plugins,
    normalize_scenario_plugins,
)
from vibqa.scenarios import (
    effective_ini_overrides,
    import_confirmed_scenarios,
    load_scenario_index,
    resolve_scenario_mod_config,
    resolve_scenario_obse_plugins,
)
from vibqa.web.app import create_app
from vibqa.web.protocol import PromptHTTPProtocol
from vibqa.worker import run_worker_loop


def _confirmed_with_scripts(
    cfg: AppConfig, confirmed: list[dict[str, object]], *, shim: bool = True
) -> list[dict[str, object]]:
    """H-149: the default sweep set skips confirmed DB scenarios whose script file is gone."""
    kept: list[dict[str, object]] = []
    for sc in confirmed:
        if not shim and str(sc["name"]).startswith(PROBE_PREFIX):
            print(f"[sweep] skipping {sc['name']}: physical interaction requires --shim", flush=True)
            continue
        if (cfg.scenarios_dir / "scripts" / f"{sc['name']}.txt").is_file():
            kept.append(sc)
        else:
            print(f"[sweep] skipping {sc['name']}: confirmed in the DB but its script is missing", flush=True)
    return kept


def _load_tool_module(mod_name: str, file_path: Path) -> object:
    spec = importlib.util.spec_from_file_location(mod_name, file_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Could not load build helper at {file_path}")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def build_retail_standins_cmd(cfg: AppConfig, *, out_dir: Path | None = None, quiet: bool = False) -> int:
    helper_path = cfg.repo_root / "tools" / "retail_standins" / "build_standins.py"
    if not helper_path.is_file():
        print(f"error: Missing {helper_path}", file=sys.stderr)
        return 1
    mod = _load_tool_module("vibqa_build_standins", helper_path)
    default_out = cfg.repo_root / "tools" / "retail_standins" / "out"
    if out_dir is not None:
        target_dir = Path(out_dir)
    else:
        try:
            cfg.standins_dir.resolve().relative_to(cfg.repo_root.resolve())
            target_dir = cfg.standins_dir
        except ValueError:
            target_dir = default_out
    try:
        mod.build_standins(target_dir, quiet=quiet)  # type: ignore[attr-defined]
        return 0
    except Exception as exc:
        if not quiet:
            print(f"error: {exc}", file=sys.stderr)
        return 1


def build_sdl2_shim_cmd(cfg: AppConfig, *, sdl2_dll: Path | None = None, quiet: bool = False) -> int:
    helper_path = cfg.repo_root / "tools" / "vib_shim" / "build_shim.py"
    if not helper_path.is_file():
        print(f"error: Missing {helper_path}", file=sys.stderr)
        return 1
    mod = _load_tool_module("vibqa_build_shim", helper_path)
    try:
        mod.build_shim(  # type: ignore[attr-defined]
            sdl2_dll=sdl2_dll,
            search_roots=[
                cfg.builds_dir,
                cfg.viblivion_repo / "toolchain" / "deps",
                cfg.viblivion_repo / "build",
            ],
            quiet=quiet,
        )
        return 0
    except Exception as exc:
        if not quiet:
            print(f"error: {exc}", file=sys.stderr)
        return 1


def init_workspace(cfg: AppConfig, *, config_arg: str | None = None, skip_dlls: bool = False) -> int:
    """Create config.toml if missing, build helper DLLs if MSVC is present, init DB, and run doctor."""
    if config_arg is None and find_config_file() is None:
        written = write_default_config(cfg.repo_root / "config.toml")
        print(f"Created {written} (edit game_dir / retail_exe if needed)")
        cfg = load_config(written)

    cfg.ensure_runtime_dirs()

    if not skip_dlls and os.name == "nt":
        need_standins = any(not (cfg.standins_dir / d).is_file() for d in REQUIRED_STANDINS)
        need_shim = not cfg.default_shim_dll.is_file()
        if (need_standins or need_shim) and detect_vs2022().get("found"):
            standins_helper = cfg.repo_root / "tools" / "retail_standins" / "build_standins.py"
            if need_standins and standins_helper.is_file():
                if build_retail_standins_cmd(cfg, quiet=True) == 0:
                    print(f"Built 32-bit Retail stand-in DLLs in {cfg.standins_dir}")
            if need_shim and (cfg.repo_root / "tools" / "vib_shim" / "build_shim.py").is_file():
                if build_sdl2_shim_cmd(cfg, quiet=True) == 0:
                    print(f"Built 64-bit SDL2 proxy shim at {cfg.default_shim_dll}")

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


def _missing_shim_dll_error(cfg: AppConfig) -> str | None:
    """H-165: why a --shim batch cannot start (the shim DLL is missing), or None when it exists.

    Each run raises on its own when the DLL is missing, but a batch then records every scenario as
    failed (after capturing goldens), and its run-reuse key (the DLL sha, H-152) is "" and matches
    the wrong runs. So batches check once, before doing anything.
    """
    path = cfg.shim_dll
    if path.is_file():
        return None
    src = SHIM_DLL_ENV if os.environ.get(SHIM_DLL_ENV, "").strip() else "default"
    return (
        f"SDL2 proxy shim DLL missing ({src}): {path}. Build it with "
        "`python tools/vib_shim/build_shim.py`, or set "
        f"{SHIM_DLL_ENV} to an existing DLL (repo_root={cfg.repo_root}, config_dir={cfg.config_dir})."
    )


def _retail_oracle_matches(
    retail_run: dict[str, object],
    expected_fp: dict[str, object],
    *,
    reuse_any_retail: bool = False,
    cfg: AppConfig | None = None,
) -> bool:
    if retail_run.get("status") != "ok":
        return False
    # H-33: a golden from an older scenario script or other stand-ins is not comparable.
    if cfg is not None and not retail_inputs_current(cfg, retail_run):
        return False
    summary = retail_run.get("summary")
    base_fp = summary.get("oracle_fingerprint") if isinstance(summary, dict) else None
    if not isinstance(base_fp, dict):
        return False
    eff_expected = dict(expected_fp)
    if cfg is not None:
        sc_name = str(retail_run.get("scenario_name") or "")
        if sc_name:
            raw_plugins, raw_overlays = resolve_scenario_mod_config(cfg.scenarios_dir, sc_name)
            norm_plugins = normalize_scenario_plugins(raw_plugins)
            if norm_plugins:
                eff_expected.setdefault("extra_plugins", [p.lower() for p in norm_plugins])
            try:
                norm_overlays = normalize_scenario_mod_overlays(
                    raw_overlays, artifacts_root=cfg.artifacts_root
                )
            except FileNotFoundError:
                norm_overlays = []
            if norm_overlays:
                eff_expected.setdefault("mod_overlays", [str(p) for p in norm_overlays])
            norm_obse = normalize_scenario_obse_plugins(
                resolve_scenario_obse_plugins(cfg.scenarios_dir, sc_name)
            )
            if norm_obse:
                eff_expected.setdefault("obse_plugins", [p.lower() for p in norm_obse])
    if not reuse_any_retail:
        return base_fp == eff_expected
    return (
        base_fp.get("width") == eff_expected.get("width")
        and base_fp.get("height") == eff_expected.get("height")
        and base_fp.get("ini_sha256") == eff_expected.get("ini_sha256")
        and base_fp.get("ini_overrides_sha256") == eff_expected.get("ini_overrides_sha256")
        and base_fp.get("extra_plugins") == eff_expected.get("extra_plugins")
        and base_fp.get("mod_overlays") == eff_expected.get("mod_overlays")
        and base_fp.get("obse_plugins") == eff_expected.get("obse_plugins")
    )


def load_golden_pins(report_path: Path) -> dict[str, int]:
    """H-166: scenario -> golden (Retail run id) from a previous sweep report's `baseline_run_id`s.

    Also reads a compare-builds report, whose results carry the golden as `retail_b.baseline_run_id`
    (or `retail_a`). Scenarios with no recorded golden are left out.
    """
    data = json.loads(report_path.read_text(encoding="utf-8"))
    results = data.get("results") if isinstance(data, dict) else None
    if not isinstance(results, dict):
        raise ValueError("not a sweep report (no 'results' object)")
    pins: dict[str, int] = {}
    for sc_name, entry in results.items():
        if not isinstance(entry, dict):
            continue
        candidates = [entry.get("baseline_run_id")]
        for side in ("retail_b", "retail_a"):
            sub = entry.get(side)
            if isinstance(sub, dict):
                candidates.append(sub.get("baseline_run_id"))
        for cand in candidates:
            if isinstance(cand, int) and not isinstance(cand, bool):
                pins[str(sc_name)] = cand
                break
    return pins


def _pinned_golden(
    db: Database,
    cfg: AppConfig,
    sc_name: str,
    run_id: int,
    expected_fp: dict[str, object],
    *,
    reuse_any_retail: bool = False,
) -> tuple[dict[str, object] | None, str]:
    """H-166: the pinned golden run when it is still usable for this sweep, else (None, reason).

    Usable means the sweep's own reuse rule would accept it: an ok Retail capture of this scenario,
    current inputs (H-33), and a matching oracle fingerprint.
    """
    run = db.get_run(int(run_id))
    if run is None:
        return None, "run not found"
    if run.get("engine_kind") != "retail":
        return None, f"engine_kind={run.get('engine_kind')!r}"
    if str(run.get("scenario_name") or "") != sc_name:
        return None, f"run is for {run.get('scenario_name')!r}"
    if run.get("status") != "ok":
        return None, f"status={run.get('status')!r}"
    if not _retail_oracle_matches(run, expected_fp, reuse_any_retail=reuse_any_retail, cfg=cfg):
        return None, "not current (scenario inputs, stand-ins or oracle fingerprint changed)"
    return run, ""


def retail_comparisons_needed(
    db: Database,
    cfg: AppConfig,
    scenario_runs: list[tuple[str, dict[str, object]]],
    expected_fp: dict[str, object],
) -> list[tuple[int, int]]:
    """(golden Retail run, viblivion run) pairs to compare: ok runs with no stored Retail comparison.

    The golden is the newest ok Retail capture of the scenario whose oracle fingerprint and
    inputs match (the rule sweeps use). Runs with no such golden are left out.
    """
    with db.connect() as conn:
        compared = {
            int(r[0])
            for r in conn.execute(
                "SELECT cs.candidate_run_id FROM comparison_summaries cs "
                "JOIN runs base ON base.id = cs.baseline_run_id WHERE base.engine_kind = 'retail'"
            )
        }
    goldens: dict[str, int | None] = {}
    jobs: list[tuple[int, int]] = []
    seen: set[int] = set()
    for sc_name, run in scenario_runs:
        run_id = run.get("id")
        if run_id is None or run.get("status") != "ok":
            continue
        rid = int(run_id)  # type: ignore[arg-type]
        if rid in compared or rid in seen:
            continue
        if sc_name not in goldens:
            golden = next(
                (
                    r
                    for r in db.list_runs(scenario_name=sc_name, engine_kind="retail", limit=50)
                    if _retail_oracle_matches(r, expected_fp, cfg=cfg)
                ),
                None,
            )
            goldens[sc_name] = int(golden["id"]) if golden is not None else None
        golden_id = goldens[sc_name]
        if golden_id is None:
            continue
        seen.add(rid)
        jobs.append((golden_id, rid))
    return jobs


def _from_other_run(retail_summary: dict[str, object] | None, run_id: int | None) -> bool:
    """True when a "vs Retail" summary belongs to a different viblivion run than run_id."""
    if retail_summary is None or run_id is None:
        return False
    cand = retail_summary.get("candidate_run_id")
    return cand is not None and int(cand) != int(run_id)  # type: ignore[arg-type]


def _find_resumable_comparison(
    db: Database,
    scenario_name: str,
    *,
    cfg: AppConfig | None = None,
    build_id: int,
    harness_mode: str,
    shim_fps: int,
    parity_fps: int,
    ini_ov_dict: dict[str, str],
    expected_fp: dict[str, object],
    refresh_retail: bool,
    reuse_any_retail: bool = False,
    weather_sync: bool = False,
    force_high_va: bool = False,
    load_pause: bool = DEFAULT_LOAD_PAUSE,
    guard_heap: int = 0,
    gpu_profile: str = "default",
    thread_sched: bool = DEFAULT_THREAD_SCHED,
    retail_clock: bool = DEFAULT_RETAIL_CLOCK,
    shim_dll_sha: str = "",
    golden_id: int | None = None,
    drain_workers: bool = DEFAULT_DRAIN_WORKERS,
    shim_jitter: str = "",
) -> dict[str, object] | None:
    """The newest stored comparison a resumed sweep can keep, or None.

    `golden_id` (H-166, `--golden-from`) keeps only comparisons against that Retail golden.
    """
    if refresh_retail:
        return None
    eff_rc = effective_retail_clock(
        retail_clock,
        is_shim=(harness_mode == "shim"),
        shim_fps=shim_fps,
        shim_jitter=shim_jitter,
    )
    eff_jitter = normalize_shim_jitter(shim_jitter) if harness_mode == "shim" else ""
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
        if golden_id is not None and int(row["baseline_run_id"]) != int(golden_id):
            continue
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
        if bool(cs.get("weather_sync", False)) != bool(weather_sync):
            continue
        if bool(cs.get("force_high_va", False)) != bool(force_high_va and harness_mode == "shim"):
            continue
        if bool(cs.get("load_pause", False)) != bool(load_pause and harness_mode == "shim"):
            continue
        if int(cs.get("guard_heap") or 0) != int(guard_heap):
            continue
        if bool(cs.get("thread_sched", False)) != bool(thread_sched and harness_mode == "shim"):
            continue
        if str(cs.get("gpu_profile") or "default").lower() != str(gpu_profile or "default").lower():
            continue
        if not shim_variant_matches(
            cs,
            harness_mode=harness_mode,
            retail_clock=eff_rc,
            shim_dll_sha=shim_dll_sha,
            headless=shim_headless(),
            retail_clock_phase=retail_clock_phase(),
            preworld_sync=_preworld_match_spec(harness_mode, eff_rc),
            drain_workers=bool(drain_workers and harness_mode == "shim"),
            shim_jitter=eff_jitter,
        ):
            continue
        if not _retail_oracle_matches(base, expected_fp, reuse_any_retail=reuse_any_retail, cfg=cfg):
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


def _preworld_match_spec(harness_mode: str, retail_clock: bool) -> str:
    """H-121 run-reuse key: the pre-world sync spec this process's runs get ("" when off).

    Mirrors `run_viblivion_scenario`, which applies it only to shim runs on the Retail clock.
    """
    if harness_mode != "shim" or not retail_clock:
        return ""
    return h121_preworld_sync_spec() or ""


def _find_matching_vib_run(
    db: Database,
    scenario_name: str,
    *,
    build_id: int,
    harness_mode: str = "tier0",
    shim_fps: int = 60,
    parity_fps: int = 0,
    ini_ov_dict: dict[str, str] | None = None,
    weather_sync: bool = False,
    force_high_va: bool = False,
    load_pause: bool = DEFAULT_LOAD_PAUSE,
    guard_heap: int = 0,
    gpu_profile: str = "default",
    include_failed: bool = False,
    thread_sched: bool = DEFAULT_THREAD_SCHED,
    retail_clock: bool = DEFAULT_RETAIL_CLOCK,
    shim_dll_sha: str = "",
    drain_workers: bool = DEFAULT_DRAIN_WORKERS,
    shim_jitter: str = "",
    mods: dict[str, object] | None = None,
) -> dict[str, object] | None:
    eff_rc = effective_retail_clock(
        retail_clock,
        is_shim=(harness_mode == "shim"),
        shim_fps=shim_fps,
        shim_jitter=shim_jitter,
    )
    eff_jitter = normalize_shim_jitter(shim_jitter) if harness_mode == "shim" else ""
    return find_matching_vib_run(
        db,
        scenario_name,
        build_id=build_id,
        harness_mode=harness_mode,
        shim_fps=shim_fps,
        parity_fps=parity_fps,
        ini_ov_dict=ini_ov_dict if ini_ov_dict is not None else {},
        weather_sync=weather_sync,
        force_high_va=force_high_va,
        load_pause=load_pause,
        guard_heap=guard_heap,
        gpu_profile=gpu_profile,
        include_failed=include_failed,
        thread_sched=thread_sched,
        retail_clock=eff_rc,
        shim_dll_sha=shim_dll_sha,
        headless=shim_headless(),
        preworld_sync=_preworld_match_spec(harness_mode, eff_rc),
        drain_workers=bool(drain_workers and harness_mode == "shim"),
        shim_jitter=eff_jitter,
        mods=mods,
    )


def _run_compare_builds_cmd(cfg: AppConfig, args: argparse.Namespace) -> int:
    """Run compare-builds, finishing its batch record (H-32) however the command ends."""
    holder: list[_BatchTracker] = []
    try:
        rc = _compare_builds_impl(cfg, args, holder)
    except BaseException as exc:
        if holder:
            holder[0].__exit__(type(exc), exc, None)
        raise
    if holder:
        holder[0].__exit__(None, None, None)
    return rc


def _fetch_mods(cfg: AppConfig, scenarios: list[dict[str, object]]) -> None:
    """Download missing mods before games start. A scenario that still has none fails with the same reason."""
    for problem in fetch_for(cfg, (str(sc["name"]) for sc in scenarios)):
        print(f"[mods] {problem}")


def _compare_builds_impl(
    cfg: AppConfig, args: argparse.Namespace, tracker_holder: list[_BatchTracker]
) -> int:
    db = _sync_db(cfg)
    base_build_id = int(args.baseline_build_id)
    cand_build_id = int(args.candidate_build_id)

    build_a = get_build_by_id(db, base_build_id)
    if build_a is None:
        print(json.dumps({"error": f"Baseline build #{base_build_id} not found"}))
        return 1
    build_b = get_build_by_id(db, cand_build_id)
    if build_b is None:
        print(json.dumps({"error": f"Candidate build #{cand_build_id} not found"}))
        return 1
    if build_a.get("engine_kind") != "viblivion":
        print(
            json.dumps(
                {
                    "error": (
                        f"Baseline build #{base_build_id} has engine_kind="
                        f"{build_a.get('engine_kind')!r}, expected 'viblivion'"
                    )
                }
            )
        )
        return 1
    if build_b.get("engine_kind") != "viblivion":
        print(
            json.dumps(
                {
                    "error": (
                        f"Candidate build #{cand_build_id} has engine_kind="
                        f"{build_b.get('engine_kind')!r}, expected 'viblivion'"
                    )
                }
            )
        )
        return 1

    mode_norm = "shim" if args.shim else "tier0"
    shim_fps_i = int(args.shim_fps)
    if mode_norm == "shim" and (shim_fps_i < 1 or shim_fps_i > 1000):
        print(json.dumps({"error": f"--shim-fps must be 1..1000, got {shim_fps_i}"}))
        return 1
    shim_err = _missing_shim_dll_error(cfg) if mode_norm == "shim" else None
    if shim_err:
        print(json.dumps({"error": shim_err}))
        return 1
    try:
        ini_ov = normalize_ini_overrides(args.ini)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}))
        return 1

    eff_parity_fps = 0 if mode_norm == "shim" else int(args.fps)
    if mode_norm == "shim":
        eff_ini_ov = [
            (sec, key, val)
            for sec, key, val in ini_ov
            if (sec.lower(), key.lower()) != ("display", "imaxfps")
        ]
    else:
        eff_ini_ov = ini_ov
        for sec, key, val in eff_ini_ov:
            if (sec.lower(), key.lower()) == ("display", "imaxfps"):
                try:
                    eff_parity_fps = int(val)
                except ValueError:
                    print(json.dumps({"error": f"Display:iMaxFPS must be an integer, got {val!r}"}))
                    return 1
    if eff_parity_fps < 0:
        print(json.dumps({"error": f"--fps must be >= 0, got {eff_parity_fps}"}))
        return 1

    ini_ov_dict = ini_overrides_dict(eff_ini_ov)

    def _sc_ini(sc_name: str) -> tuple[list[tuple[str, str, str]], dict[str, str]]:
        """Scenario `ini_overrides` (index.json) under CLI `--ini`: (as run, as matched in DB)."""
        s_ini = effective_ini_overrides(cfg.scenarios_dir, sc_name, args.ini)
        s_eff = (
            [(s, k, v) for s, k, v in s_ini if (s.lower(), k.lower()) != ("display", "imaxfps")]
            if mode_norm == "shim"
            else s_ini
        )
        return s_ini, ini_overrides_dict(s_eff)
    weather_sync = bool(args.weather_sync)
    allow_weather_sync_mismatch = bool(getattr(args, "allow_weather_sync_mismatch", False))
    force_high_va = bool(args.high_va)
    load_pause = bool(getattr(args, "load_pause", False))
    thread_sched = bool(getattr(args, "thread_sched", False))
    drain_workers = bool(getattr(args, "drain_workers", False))
    drain_err = check_drain_workers_conflict(
        drain_workers=drain_workers and mode_norm == "shim", thread_sched=thread_sched and mode_norm == "shim"
    )
    if drain_err:
        print(json.dumps({"error": drain_err}))
        return 1
    try:
        shim_jitter_norm = (
            normalize_shim_jitter(getattr(args, "shim_jitter", "")) if mode_norm == "shim" else ""
        )
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    retail_clock = effective_retail_clock(
        bool(getattr(args, "retail_clock", False)),
        is_shim=(mode_norm == "shim"),
        shim_fps=shim_fps_i,
        shim_jitter=shim_jitter_norm,
    )
    shim_sha = shim_dll_match_sha(cfg) if mode_norm == "shim" else ""
    guard_heap = int(args.guard_heap)
    gpu_profile = str(args.gpu_profile or "default")
    parallel = max(
        1,
        min(16, int((8 if mode_norm == "shim" else 1) if args.parallel is None else args.parallel)),
    )

    all_confirmed = db.list_scenarios(status="confirmed")
    by_name = {s["name"]: s for s in all_confirmed}
    if str(args.scenarios or "").strip():
        req_names = [n.strip() for n in str(args.scenarios).split(",") if n.strip()]
        scenarios: list[dict[str, object]] = []
        for req in req_names:
            sc = by_name.get(req) or db.get_scenario(req)
            if sc is None:
                print(json.dumps({"error": f"Scenario not found: {req}"}))
                return 1
            scenarios.append(sc)
    else:
        scenarios = _confirmed_with_scripts(cfg, all_confirmed, shim=mode_norm == "shim")
    # Longest first (LPT): long scenarios started last leave one instance running alone at the end (H-27).
    scenarios.sort(key=lambda s: (-int(s.get("exit_frame") or 1800), str(s["name"])))

    runs_a: dict[str, dict[str, object] | None] = {}
    runs_b: dict[str, dict[str, object] | None] = {}
    missing_jobs: list[tuple[dict[str, object], str, int]] = []
    for sc in scenarios:
        sc_name = str(sc["name"])
        ra: dict[str, object] | None = None
        rb: dict[str, object] | None = None
        if not args.rerun:
            mods = mod_inputs(cfg, sc_name)
            ra = _find_matching_vib_run(
                db,
                sc_name,
                build_id=base_build_id,
                harness_mode=mode_norm,
                shim_fps=shim_fps_i,
                parity_fps=eff_parity_fps,
                ini_ov_dict=_sc_ini(sc_name)[1],
                weather_sync=weather_sync,
                force_high_va=force_high_va,
                load_pause=load_pause,
                guard_heap=guard_heap,
                gpu_profile=gpu_profile,
                include_failed=bool(args.no_run),
                thread_sched=thread_sched,
                retail_clock=retail_clock,
                shim_dll_sha=shim_sha,
                drain_workers=drain_workers,
                shim_jitter=shim_jitter_norm,
                mods=mods,
            )
            rb = _find_matching_vib_run(
                db,
                sc_name,
                build_id=cand_build_id,
                harness_mode=mode_norm,
                shim_fps=shim_fps_i,
                parity_fps=eff_parity_fps,
                ini_ov_dict=_sc_ini(sc_name)[1],
                weather_sync=weather_sync,
                force_high_va=force_high_va,
                load_pause=load_pause,
                guard_heap=guard_heap,
                gpu_profile=gpu_profile,
                include_failed=bool(args.no_run),
                thread_sched=thread_sched,
                retail_clock=retail_clock,
                shim_dll_sha=shim_sha,
                drain_workers=drain_workers,
                shim_jitter=shim_jitter_norm,
                mods=mods,
            )
        runs_a[sc_name] = ra
        runs_b[sc_name] = rb
        if not args.no_run:
            if ra is None:
                missing_jobs.append((sc, "a", base_build_id))
            if rb is None:
                missing_jobs.append((sc, "b", cand_build_id))
    _fetch_mods(cfg, [sc for sc, _side, _build in missing_jobs])

    counts: dict[str, int] = {
        "IDENTICAL": 0,
        "IMPROVED_VS_RETAIL": 0,
        "REGRESSED_VS_RETAIL": 0,
        "CRASH_FIXED": 0,
        "NEW_CRASH": 0,
        "BOTH_FAILED": 0,
        "MISSING_RUNS": 0,
        "CHANGED": 0,
    }
    results: dict[str, dict[str, object]] = {}
    report_out: Path | None = args.report_out
    report_state: dict[str, object] = {
        "baseline_build_id": base_build_id,
        "candidate_build_id": cand_build_id,
        "baseline_build": {
            "id": int(build_a["id"]),
            "label": build_a.get("label", ""),
            "branch": build_a.get("branch", ""),
            "git_sha": build_a.get("git_sha", ""),
        },
        "candidate_build": {
            "id": int(build_b["id"]),
            "label": build_b.get("label", ""),
            "branch": build_b.get("branch", ""),
            "git_sha": build_b.get("git_sha", ""),
        },
        "harness_mode": mode_norm,
        "shim_fps": shim_fps_i if mode_norm == "shim" else None,
        "parity_fps": eff_parity_fps,
        "weather_sync": weather_sync,
        "force_high_va": bool(force_high_va and mode_norm == "shim"),
        "load_pause": bool(load_pause and mode_norm == "shim"),
        "thread_sched": bool(thread_sched and mode_norm == "shim"),
        "drain_workers": bool(drain_workers and mode_norm == "shim"),
        "retail_clock": bool(retail_clock and mode_norm == "shim"),
        "shim_dll": str(cfg.shim_dll) if mode_norm == "shim" else "",
        "shim_dll_sha256": shim_sha,
        "guard_heap": guard_heap,
        "gpu_profile": gpu_profile,
        "ini_overrides": ini_ov_dict,
        "parallel": parallel,
        "total_scenarios": len(scenarios),
        "counts": counts,
        "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "results": results,
    }
    if report_out is not None:
        _write_json_atomic(report_out, report_state)

    if not args.json:
        print(
            f"Compare builds #{base_build_id} ({build_a.get('label')}) vs "
            f"#{cand_build_id} ({build_b.get('label')}) mode={mode_norm} "
            f"scenarios={len(scenarios)} missing_runs={len(missing_jobs)} parallel={parallel}",
            flush=True,
        )

    tracker = _BatchTracker(
        db,
        "compare_builds",
        (
            f"Build #{base_build_id} ({build_a.get('label', '')}) "
            f"vs #{cand_build_id} ({build_b.get('label', '')})"
        ),
        len(missing_jobs) + len(scenarios),
        {
            "baseline_build_id": base_build_id,
            "candidate_build_id": cand_build_id,
            "harness_mode": mode_norm,
            "weather_sync": weather_sync,
            "parallel": parallel,
            "runs_needed": len(missing_jobs),
            "scenarios": len(scenarios),
            "steps": "runs needed + scenarios compared",
            "report_out": str(report_out) if report_out is not None else "",
        },
    )
    tracker.__enter__()
    tracker_holder.append(tracker)

    if missing_jobs:
        def _exec_one(
            sc_obj: dict[str, object], side: str, b_id: int
        ) -> tuple[str, str, dict[str, object]]:
            sc_name = str(sc_obj["name"])
            exit_f = int(sc_obj.get("exit_frame") or 1800)
            jit_rates = parse_shim_jitter_rates(shim_jitter_norm)
            eff_rate = (
                (shim_jitter_mean_fps(jit_rates) if jit_rates else float(shim_fps_i))
                if mode_norm == "shim"
                else 60.0
            )
            fps_scale = max(1.0, eff_rate / 60.0)
            v_timeout = min(1800, max(180, int(exit_f * 0.06 * fps_scale) + 180))
            try:
                run_obj = run_viblivion_scenario(
                    cfg,
                    db,
                    sc_name,
                    build_id=b_id,
                    timeout_s=v_timeout,
                    parity_fps=int(args.fps),
                    harness_mode=mode_norm,
                    shim_fps=shim_fps_i,
                    shim_jitter=shim_jitter_norm,
                    ini_overrides=_sc_ini(sc_name)[0] or None,
                    weather_sync=weather_sync,
                    allow_weather_sync_mismatch=allow_weather_sync_mismatch,
                    force_high_va=force_high_va,
                    load_pause=load_pause,
                    thread_sched=thread_sched,
                    retail_clock=retail_clock,
                    drain_workers=drain_workers,
                    guard_heap=guard_heap,
                    gpu_profile=gpu_profile,
                )
                return sc_name, side, run_obj
            except Exception as exc:
                failed_db = _find_matching_vib_run(
                    db,
                    sc_name,
                    build_id=b_id,
                    harness_mode=mode_norm,
                    shim_fps=shim_fps_i,
                    parity_fps=eff_parity_fps,
                    ini_ov_dict=_sc_ini(sc_name)[1],
                    weather_sync=weather_sync,
                    force_high_va=force_high_va,
                    load_pause=load_pause,
                    guard_heap=guard_heap,
                    gpu_profile=gpu_profile,
                    include_failed=True,
                    thread_sched=thread_sched,
                    retail_clock=retail_clock,
                    shim_dll_sha=shim_sha,
                    drain_workers=drain_workers,
                )
                if failed_db is not None and failed_db.get("status") != "ok":
                    return sc_name, side, failed_db
                return (
                    sc_name,
                    side,
                    {
                        "id": None,
                        "build_id": b_id,
                        "scenario_name": sc_name,
                        "status": "failed",
                        "exit_code": None,
                        "frames_run": 0,
                        "summary": {"diagnostic": f"{type(exc).__name__}: {exc}"},
                    },
                )

        with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as pool:
            futs = [pool.submit(_exec_one, sc_obj, side, b_id) for sc_obj, side, b_id in missing_jobs]
            for fut in concurrent.futures.as_completed(futs):
                sc_name, side, run_obj = fut.result()
                if side == "a":
                    runs_a[sc_name] = run_obj
                else:
                    runs_b[sc_name] = run_obj
                tracker.item_finished(f"{sc_name} ({side})", ok=run_obj.get("status") == "ok")

    def _ok_pair(sc_name: str) -> tuple[int, int] | None:
        ra = runs_a.get(sc_name)
        rb = runs_b.get(sc_name)
        if ra is None or rb is None or ra.get("status") != "ok" or rb.get("status") != "ok":
            return None
        if ra.get("id") is None or rb.get("id") is None:
            return None
        return int(ra["id"]), int(rb["id"])

    # Direct A-vs-B reports are CPU-bound and independent, so compute them concurrently (H-27).
    # Before this they ran one at a time (208s for 63 scenarios).
    pairs = {p for p in (_ok_pair(str(sc["name"])) for sc in scenarios) if p is not None}
    direct_reports: dict[tuple[int, int], dict[str, object]] = {}
    if pairs:
        with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as cmp_pool:
            cmp_futs = {
                cmp_pool.submit(get_cached_or_compare_runs, cfg, db, a, b, persist_observations=False): (a, b)
                for a, b in pairs
            }
            for fut in concurrent.futures.as_completed(cmp_futs):
                direct_reports[cmp_futs[fut]] = fut.result()[0]

    # H-52: compare each run used here against a current Retail golden and store it, like a sweep.
    # Without this, runs started by --rerun were never compared to Retail: the report's "vs Retail"
    # columns silently showed the latest stored score of an older run of the build, and the Board
    # listed the new runs as pending.
    # Scenarios whose index.json `ini_overrides` differ need a golden captured with them.
    _fp_groups: dict[str, tuple[dict[str, object], list[tuple[str, dict[str, object]]]]] = {}
    for sc in scenarios:
        _n = str(sc["name"])
        _ov = filter_retail_ini_overrides(_sc_ini(_n)[0])
        _fp = compute_retail_oracle_fingerprint(
            cfg.sandbox_config_dir,
            width=640,
            height=480,
            ffdup=0,
            state_every=1,
            ini_overrides=_ov or None,
            weather_sync=weather_sync,
        )
        _key = json.dumps(_fp, sort_keys=True, default=str)
        _grp = _fp_groups.setdefault(_key, (_fp, []))[1]
        _grp.extend((_n, run) for run in (runs_a.get(_n), runs_b.get(_n)) if run is not None)
    retail_jobs = [
        job
        for _fp, _runs in _fp_groups.values()
        for job in retail_comparisons_needed(db, cfg, _runs, _fp)
    ]
    if retail_jobs:
        with concurrent.futures.ThreadPoolExecutor(max_workers=parallel) as ret_pool:
            ret_futs = {
                ret_pool.submit(
                    get_cached_or_compare_runs,
                    cfg,
                    db,
                    golden_id,
                    run_id,
                    persist_observations=True,
                    allow_weather_sync_mismatch=allow_weather_sync_mismatch,
                ): (golden_id, run_id)
                for golden_id, run_id in retail_jobs
            }
            for fut in concurrent.futures.as_completed(ret_futs):
                try:
                    fut.result()
                except Exception as exc:  # report it; the scenario falls back below
                    golden_id, run_id = ret_futs[fut]
                    print(f"Retail comparison R#{golden_id} vs V#{run_id} failed: {exc}", file=sys.stderr)

    for idx, sc in enumerate(scenarios, start=1):
        sc_name = str(sc["name"])
        ra = runs_a.get(sc_name)
        rb = runs_b.get(sc_name)
        run_a_id = int(ra["id"]) if (ra is not None and ra.get("id") is not None) else None
        run_b_id = int(rb["id"]) if (rb is not None and rb.get("id") is not None) else None
        ok_pair = _ok_pair(sc_name)

        direct_report: dict[str, object] | None = None
        diff_dir: str | None = None
        if ok_pair is not None:
            direct_report = direct_reports[ok_pair]
            diff_dir = str(cfg.artifacts_dir / f"cmp_{ok_pair[0]}_{ok_pair[1]}")

        retail_a = find_retail_comparison_summary(
            db,
            sc_name,
            build_id=base_build_id,
            run_id=run_a_id,
            harness_mode=mode_norm,
            shim_fps=shim_fps_i if mode_norm == "shim" else None,
            parity_fps=eff_parity_fps if mode_norm == "tier0" else None,
            weather_sync=weather_sync,
        )
        retail_b = find_retail_comparison_summary(
            db,
            sc_name,
            build_id=cand_build_id,
            run_id=run_b_id,
            harness_mode=mode_norm,
            shim_fps=shim_fps_i if mode_norm == "shim" else None,
            parity_fps=eff_parity_fps if mode_norm == "tier0" else None,
            weather_sync=weather_sync,
        )
        retail_delta = compute_retail_delta(retail_a, retail_b)
        status, metrics = classify_build_pair_scenario(
            run_a=ra,
            run_b=rb,
            direct_report=direct_report,
            retail_delta=retail_delta,
            allow_undiffed=False,
        )
        counts[status] = counts.get(status, 0) + 1
        entry: dict[str, object] = {
            "scenario": sc_name,
            "scenario_name": sc_name,
            "subsystem": sc.get("subsystem", ""),
            "exit_frame": sc.get("exit_frame"),
            "status": status,
            "run_a_id": run_a_id,
            "run_b_id": run_b_id,
            "run_a_status": ra.get("status") if ra is not None else None,
            "run_b_status": rb.get("status") if rb is not None else None,
            "direct_headline_pct": metrics["direct_headline_pct"] if metrics else None,
            "direct_visual_pct": metrics["direct_visual_pct"] if metrics else None,
            "direct_state_memory_pct": metrics["direct_state_memory_pct"] if metrics else None,
            "direct_save_pct": metrics["direct_save_pct"] if metrics else None,
            "direct_verdict": metrics["direct_verdict"] if metrics else None,
            "shared_samples": metrics["shared_samples"] if metrics else 0,
            "player_stats_diff_ok": metrics["player_stats_diff_ok"] if metrics else None,
            "console_assertions_diff_ok": metrics["console_assertions_diff_ok"] if metrics else None,
            "diff_dir": diff_dir,
            "retail_a": retail_a,
            "retail_b": retail_b,
            "retail_delta": retail_delta,
            # True when the "vs Retail" score is not this run's own (no golden to compare it with).
            "retail_a_from_other_run": _from_other_run(retail_a, run_a_id),
            "retail_b_from_other_run": _from_other_run(retail_b, run_b_id),
        }
        results[sc_name] = entry
        tracker.item_finished(sc_name, ok=status != "MISSING_RUNS")
        if report_out is not None:
            _write_json_atomic(report_out, report_state)
        if not args.json:
            hd = retail_delta.get("headline_delta_pp")
            hd_str = f" retail_delta={hd:+.2f}pp" if isinstance(hd, (int, float)) else ""
            head_str = (
                f" direct={metrics['direct_headline_pct']}%"
                if metrics and metrics["direct_headline_pct"] is not None
                else ""
            )
            print(f"[{idx}/{len(scenarios)}] {sc_name}: {status}{head_str}{hd_str}", flush=True)

    report_state["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if report_out is not None:
        _write_json_atomic(report_out, report_state)

    if args.json:
        print(json.dumps(report_state, indent=2, default=str))
    else:
        print(
            json.dumps(
                {
                    "baseline_build_id": base_build_id,
                    "candidate_build_id": cand_build_id,
                    "total_scenarios": len(scenarios),
                    "counts": counts,
                },
                indent=2,
            )
        )
    return 0


class _BatchTracker:
    """Record a CLI batch (sweep / compare-builds) in the `batches` table so the Queue page shows it (H-32).

    A background thread refreshes updated_at every 10s, so a killed process shows as 'stalled'.
    On exit the batch is marked done, failed (exception), or interrupted (Ctrl+C).
    """

    def __init__(self, db: Database, kind: str, label: str, total: int, params: dict[str, object]) -> None:
        self.db = db
        self.kind = kind
        self.label = label
        self.total = total
        self.params = params
        self.done = 0
        self.failed = 0
        self.batch_id = 0
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._hb: threading.Thread | None = None

    def __enter__(self) -> _BatchTracker:
        try:
            self.db.reap_orphaned_runs()  # H-127: clear runs a dead process left 'running'
        except Exception:
            pass
        try:
            self.batch_id = self.db.create_batch(
                self.kind, label=self.label, total=self.total, params=self.params
            )
        except Exception:
            self.batch_id = 0  # tracking must never break the batch itself
            return self
        self._hb = threading.Thread(target=self._beat, name="vibqa-batch-heartbeat", daemon=True)
        self._hb.start()
        return self

    def _beat(self) -> None:
        while not self._stop.wait(10.0):
            try:
                self.db.update_batch(self.batch_id, emit=False)
            except Exception:
                pass

    def item_finished(self, name: str, *, ok: bool) -> None:
        if not self.batch_id:
            return
        with self._lock:
            if ok:
                self.done += 1
            else:
                self.failed += 1
            # Write under the lock: two items finishing together must not land out of order.
            try:
                self.db.update_batch(self.batch_id, done=self.done, failed=self.failed, last_item=name)
            except Exception:
                pass  # a missed progress write is repaired by the final write in __exit__

    def __exit__(self, exc_type: object, exc: object, tb: object) -> None:
        self._stop.set()
        if not self.batch_id:
            return
        if exc_type is None:
            status = "done"
        else:
            status = "interrupted" if exc_type is KeyboardInterrupt else "failed"
        with self._lock:
            done, failed = self.done, self.failed
        try:
            self.db.update_batch(self.batch_id, done=done, failed=failed, emit=False)
        except Exception:
            pass
        try:
            self.db.finish_batch(self.batch_id, status=status)
        except Exception:
            pass


# Sweep comparisons are CPU-bound pure Python/numpy (about 5–8 s CPU each, wall equal to CPU),
# so they run in worker processes instead of viblivion slot threads (H-27).
# Tests swap this for ThreadPoolExecutor so monkeypatched `compare_runs` still applies.
_SWEEP_COMPARE_EXECUTOR: type[concurrent.futures.Executor] = concurrent.futures.ProcessPoolExecutor


def _sweep_compare_job(cfg: AppConfig, base_id: int, cand_id: int) -> dict[str, object]:
    """Run one sweep comparison (in a worker process) and return only its scorecard."""
    db = Database(cfg.db_path)
    res = compare_runs(cfg, db, base_id, cand_id, persist_observations=True)
    return {"scorecard": res.get("scorecard") or {}}


def _run_sweep_cmd(cfg: AppConfig, args: argparse.Namespace) -> int:
    db = _sync_db(cfg)
    builds = db.list_builds(limit=100)
    if args.build_id is not None:
        # H-506: look the build up by id, not within the newest 100 builds.
        target_build = get_build_by_id(db, int(args.build_id))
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
    shim_err = _missing_shim_dll_error(cfg) if mode_norm == "shim" else None
    if shim_err:
        print(json.dumps({"error": shim_err}))
        return 1
    golden_pins: dict[str, int] = {}
    golden_from = getattr(args, "golden_from", None)
    if golden_from is not None:
        if args.refresh_retail:
            print(json.dumps({"error": "--golden-from and --refresh-retail cannot be combined"}))
            return 1
        try:
            golden_pins = load_golden_pins(Path(golden_from))
        except (OSError, ValueError) as exc:
            print(json.dumps({"error": f"--golden-from {golden_from}: {exc}"}))
            return 1
    parallel_retail = max(1, min(16, int(args.parallel_retail)))
    raw_pv = args.parallel_viblivion
    # H-28 width benchmark (24 scenarios, build 16): total throughput 370/490/591/625/596 frames/s
    # at widths 1/4/8/12/16, with GPU p90 94% at 8 and 100% at 12+. 8 reaches 95% of peak.
    default_pv = 8 if mode_norm == "shim" else 1
    if raw_pv is None and mode_norm == "shim":
        # Leave room for running AI play sessions under the host ceiling (AGENTS.md section 3); an explicit
        # --parallel-viblivion is taken as given.
        from vibqa.play import store as play_store

        plays = len(play_store.active_sessions(cfg.artifacts_root / "ai_sessions"))
        if plays:
            default_pv = max(1, min(default_pv, int(cfg.play.max_total_games) - plays))
            print(f"[sweep] {plays} AI play session(s) running: viblivion width {default_pv}", flush=True)
    parallel_viblivion = max(1, min(16, int(default_pv if raw_pv is None else raw_pv)))
    raw_pc = getattr(args, "parallel_compare", None)
    parallel_compare = max(
        1, min(16, int(max(2, (parallel_viblivion + 1) // 2) if raw_pc is None else raw_pc))
    )

    ini_ov = normalize_ini_overrides(args.ini)
    retail_ov = filter_retail_ini_overrides(ini_ov)
    ini_ov_dict = ini_overrides_dict(ini_ov)
    weather_sync = bool(args.weather_sync)
    force_high_va = bool(args.high_va)
    load_pause = bool(getattr(args, "load_pause", False))
    thread_sched = bool(getattr(args, "thread_sched", False))
    drain_workers = bool(getattr(args, "drain_workers", False))
    drain_err = check_drain_workers_conflict(
        drain_workers=drain_workers and mode_norm == "shim", thread_sched=thread_sched and mode_norm == "shim"
    )
    if drain_err:
        print(json.dumps({"error": drain_err}))
        return 1
    try:
        shim_jitter_norm = (
            normalize_shim_jitter(getattr(args, "shim_jitter", "")) if mode_norm == "shim" else ""
        )
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}))
        return 1
    retail_clock = effective_retail_clock(
        bool(getattr(args, "retail_clock", False)),
        is_shim=(mode_norm == "shim"),
        shim_fps=shim_fps_i,
        shim_jitter=shim_jitter_norm,
    )
    shim_sha = shim_dll_match_sha(cfg) if mode_norm == "shim" else ""
    guard_heap = int(args.guard_heap)
    gpu_profile = str(args.gpu_profile or "default")
    expected_fp = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir,
        width=640,
        height=480,
        ffdup=0,
        state_every=1,
        ini_overrides=retail_ov or None,
        weather_sync=weather_sync,
    )

    _sc_ini_cache: dict[
        str,
        tuple[
            list[tuple[str, str, str]],
            list[tuple[str, str, str]],
            dict[str, str],
            dict[str, object],
        ],
    ] = {}

    def _sc_ini(
        sc_name: str,
    ) -> tuple[
        list[tuple[str, str, str]],
        list[tuple[str, str, str]],
        dict[str, str],
        dict[str, object],
    ]:
        """Per scenario: (as run, Retail-filtered, dict, Retail fp) incl. index.json."""
        hit = _sc_ini_cache.get(sc_name)
        if hit is None:
            s_ini = effective_ini_overrides(cfg.scenarios_dir, sc_name, args.ini)
            s_retail = filter_retail_ini_overrides(s_ini)
            s_fp = (
                expected_fp
                if s_ini == ini_ov
                else compute_retail_oracle_fingerprint(
                    cfg.sandbox_config_dir,
                    width=640,
                    height=480,
                    ffdup=0,
                    state_every=1,
                    ini_overrides=s_retail or None,
                    weather_sync=weather_sync,
                )
            )
            hit = (s_ini, s_retail, ini_ov_dict if s_ini == ini_ov else ini_overrides_dict(s_ini), s_fp)
            _sc_ini_cache[sc_name] = hit
        return hit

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
        scenarios = _confirmed_with_scripts(cfg, all_confirmed, shim=mode_norm == "shim")
    # Longest first (LPT): long scenarios started last leave one instance running alone at the end (H-27).
    scenarios.sort(key=lambda s: (-int(s.get("exit_frame") or 1800), str(s["name"])))
    _fetch_mods(cfg, scenarios)

    report_out: Path | None = args.report_out
    results: dict[str, dict[str, object]] = {}
    need_retail: list[dict[str, object]] = []
    cached_list: list[dict[str, object]] = []
    retail_cache: dict[str, dict[str, object]] = {}
    active_list: list[dict[str, object]] = []
    pinned_ids: dict[str, int] = {}  # H-166: scenarios whose golden came from --golden-from
    golden_fallbacks: dict[str, str] = {}  # pinned goldens that could not be used, and why

    for sc in scenarios:
        sc_name = str(sc["name"])
        # H-166: a --golden-from pin that is still current replaces the newest-golden rule
        # (and limits --resume to comparisons against it); one that is not warns and falls back.
        pinned: dict[str, object] | None = None
        if sc_name in golden_pins:
            pinned, why = _pinned_golden(
                db,
                cfg,
                sc_name,
                golden_pins[sc_name],
                _sc_ini(sc_name)[3],
                reuse_any_retail=bool(args.reuse_any_retail),
            )
            if pinned is not None:
                pinned_ids[sc_name] = int(pinned["id"])  # type: ignore[arg-type]
            else:
                print(
                    f"warning: {sc_name}: pinned golden R#{golden_pins[sc_name]} from {golden_from} "
                    f"is not usable ({why}); using the newest current golden instead",
                    file=sys.stderr,
                    flush=True,
                )
                golden_fallbacks[sc_name] = why
        # Legacy compact comparison rows do not contain per-engine probe evidence.
        if args.resume and not sc_name.startswith(PROBE_PREFIX):
            resumed = _find_resumable_comparison(
                db,
                sc_name,
                cfg=cfg,
                build_id=build_id,
                harness_mode=mode_norm,
                shim_fps=shim_fps_i,
                parity_fps=int(args.fps),
                ini_ov_dict=_sc_ini(sc_name)[2],
                expected_fp=_sc_ini(sc_name)[3],
                refresh_retail=bool(args.refresh_retail),
                reuse_any_retail=bool(args.reuse_any_retail),
                weather_sync=weather_sync,
                force_high_va=force_high_va,
                load_pause=load_pause,
                guard_heap=guard_heap,
                gpu_profile=gpu_profile,
                thread_sched=thread_sched,
                retail_clock=retail_clock,
                shim_dll_sha=shim_sha,
                drain_workers=drain_workers,
                shim_jitter=shim_jitter_norm,
                golden_id=pinned_ids.get(sc_name),
            )
            if resumed is not None:
                results[sc_name] = {"scenario": sc_name, "status": "resumed", **resumed}
                continue
        active_list.append(sc)
        if pinned is not None:
            retail_cache[sc_name] = pinned
            cached_list.append(sc)
            continue
        if not args.refresh_retail:
            retail_runs = db.list_runs(scenario_name=sc_name, engine_kind="retail", limit=25)
            r_match = next(
                (
                    r
                    for r in retail_runs
                    if _retail_oracle_matches(r, _sc_ini(sc_name)[3], reuse_any_retail=False, cfg=cfg)
                ),
                None,
            )
            if r_match is None and bool(args.reuse_any_retail):
                r_match = next(
                    (
                    r
                    for r in retail_runs
                    if _retail_oracle_matches(r, _sc_ini(sc_name)[3], reuse_any_retail=True, cfg=cfg)
                ),
                    None,
                )
            if r_match is not None:
                retail_cache[sc_name] = r_match
                cached_list.append(sc)
                continue
        need_retail.append(sc)

    report_state: dict[str, object] = {
        "build_id": build_id,
        "build_label": target_build.get("label", ""),
        "harness_mode": mode_norm,
        "shim_fps": shim_fps_i if mode_norm == "shim" else None,
        "parity_fps": int(args.fps),
        "parallel_retail": parallel_retail,
        "parallel_viblivion": parallel_viblivion,
        "parallel_compare": parallel_compare,
        "gpu_profile": gpu_profile,
        "weather_sync": weather_sync,
        "load_pause": bool(load_pause and mode_norm == "shim"),
        "thread_sched": bool(thread_sched and mode_norm == "shim"),
        "drain_workers": bool(drain_workers and mode_norm == "shim"),
        "retail_clock": bool(retail_clock and mode_norm == "shim"),
        "shim_dll": str(cfg.shim_dll) if mode_norm == "shim" else "",
        "shim_dll_sha256": shim_sha,
        # H-166: each result's baseline_run_id is the golden it was scored against. With
        # --golden-from, these say which goldens were pinned and which pins fell back.
        "golden_from": str(golden_from) if golden_from is not None else "",
        "golden_pinned": pinned_ids,
        "golden_pin_fallbacks": golden_fallbacks,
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
        f"parallel_retail={parallel_retail} parallel_viblivion={parallel_viblivion} "
        f"parallel_compare={parallel_compare}"
        + (
            f" golden_pinned={len(pinned_ids)} golden_pin_fallbacks={len(golden_fallbacks)}"
            if golden_from is not None
            else ""
        ),
        flush=True,
    )

    report_lock = threading.Lock()
    active_total = len(active_list)
    done_count = 0

    tracker = _BatchTracker(
        db,
        "sweep",
        f"Sweep build #{build_id} ({target_build.get('label', '')}) · {mode_norm}",
        active_total,
        {
            "build_id": build_id,
            "build_label": target_build.get("label", ""),
            "harness_mode": mode_norm,
            "weather_sync": weather_sync,
            "load_pause": bool(load_pause and mode_norm == "shim"),
            "thread_sched": bool(thread_sched and mode_norm == "shim"),
            "drain_workers": bool(drain_workers and mode_norm == "shim"),
            "retail_clock": bool(retail_clock and mode_norm == "shim"),
            "shim_dll_sha256": shim_sha,
            "parallel_retail": parallel_retail,
            "parallel_viblivion": parallel_viblivion,
            "parallel_compare": parallel_compare,
            "missing_retail": len(need_retail),
            "resumed": len(results),
            "report_out": str(report_out) if report_out is not None else "",
        },
    )

    def _record_result(sc_name: str, entry: dict[str, object], log_line: str) -> None:
        nonlocal done_count
        with report_lock:
            results[sc_name] = entry
            done_count += 1
            if report_out is not None:
                _write_json_atomic(report_out, report_state)
            print(f"[{done_count}/{active_total}] {log_line}", flush=True)
        tracker.item_finished(sc_name, ok=entry.get("status") == "ok")

    def _retail_failed_entry(
        sc_name: str, r_run: dict[str, object] | None, err: str = ""
    ) -> dict[str, object]:
        err_msg = (
            (r_run.get("summary") or {}).get("diagnostic")
            if isinstance(r_run, dict) and isinstance(r_run.get("summary"), dict)
            else (r_run.get("diagnostic") if isinstance(r_run, dict) else None)
        )
        return {
            "scenario": sc_name,
            "status": "retail_failed",
            "baseline_run_id": r_run.get("id") if isinstance(r_run, dict) else None,
            "error": str(err or err_msg or "Retail capture failed"),
        }

    def _cap_one(
        sc_obj: dict[str, object],
    ) -> tuple[dict[str, object], dict[str, object] | None, str]:
        sc_name = str(sc_obj["name"])
        r_timeout = _retail_timeout_for(sc_obj)
        try:
            run = run_retail_golden(
                cfg,
                db,
                sc_name,
                capture=run_retail_capture,
                timeout_s=r_timeout,
                ini_overrides=_sc_ini(sc_name)[1] or None,
                weather_sync=weather_sync,
            )
            return sc_obj, run, ""
        except Exception as exc:
            return sc_obj, None, f"{type(exc).__name__}: {exc}"

    def _run_vib_and_compare(
        sc_obj: dict[str, object], r_run: dict[str, object] | None
    ) -> None:
        sc_name = str(sc_obj["name"])
        exit_f = int(sc_obj.get("exit_frame") or 1800)
        jit_rates = parse_shim_jitter_rates(shim_jitter_norm)
        eff_rate = (
            (shim_jitter_mean_fps(jit_rates) if jit_rates else float(shim_fps_i))
            if mode_norm == "shim"
            else 60.0
        )
        fps_scale = max(1.0, eff_rate / 60.0)
        v_timeout = min(1800, max(180, int(exit_f * 0.06 * fps_scale) + 180))
        if r_run is None or r_run.get("status") != "ok":
            _record_result(
                sc_name,
                _retail_failed_entry(sc_name, r_run),
                f"{sc_name}: RETAIL_FAILED",
            )
            return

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
                shim_jitter=shim_jitter_norm,
                ini_overrides=_sc_ini(sc_name)[0] or None,
                validation_mode=args.validation,
                weather_sync=weather_sync,
                allow_weather_sync_mismatch=bool(getattr(args, "allow_weather_sync_mismatch", False)),
                force_high_va=force_high_va,
                load_pause=load_pause,
                thread_sched=thread_sched,
                retail_clock=retail_clock,
                drain_workers=drain_workers,
                guard_heap=guard_heap,
                gpu_profile=gpu_profile,
                retail_run_id=base_id,
            )
        except Exception as exc:
            _record_result(
                sc_name,
                {
                    "scenario": sc_name,
                    "status": "viblivion_exception",
                    "baseline_run_id": base_id,
                    "error": f"{type(exc).__name__}: {exc}",
                },
                f"{sc_name}: EXCEPTION {type(exc).__name__}: {exc}",
            )
            return

        vs = v_run.get("summary") or {}
        cand_id = int(v_run["id"])
        if v_run.get("status") != "ok":
            _record_result(
                sc_name,
                {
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
                },
                (
                    f"{sc_name}: VIB_{str(v_run.get('status')).upper()} "
                    f"rc={v_run.get('exit_code')} frames={v_run.get('frames_run')} "
                    f"shots={vs.get('shots_captured')}/{vs.get('shots_expected')}"
                ),
            )
            return

        # Hand the comparison to the compare pool so this viblivion slot can start its next game now.
        c_fut = compare_pool.submit(_sweep_compare_job, cfg, base_id, cand_id)
        with report_lock:
            compare_futs.append(c_fut)
        c_fut.add_done_callback(
            lambda f, _sc=sc_name, _b=base_id, _c=cand_id, _vs=vs: _finish_compare(f, _sc, _b, _c, _vs)
        )

    def _finish_compare(
        c_fut: concurrent.futures.Future[dict[str, object]],
        sc_name: str,
        base_id: int,
        cand_id: int,
        vs: dict[str, object],
    ) -> None:
        try:
            cmp_res = c_fut.result()
        except Exception as exc:
            _record_result(
                sc_name,
                {
                    "scenario": sc_name,
                    "status": "compare_exception",
                    "baseline_run_id": base_id,
                    "candidate_run_id": cand_id,
                    "error": f"{type(exc).__name__}: {exc}",
                },
                f"{sc_name}: COMPARE_EXCEPTION {type(exc).__name__}: {exc}",
            )
            return
        db.emit_event(
            "compare_finished",
            {
                "baseline_run_id": base_id,
                "candidate_run_id": cand_id,
                "scenario": sc_name,
            },
        )
        card = cmp_res.get("scorecard") or {}
        tracks = card.get("tracks") or {}
        _record_result(
            sc_name,
            {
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
                **({"probe": card["probe"]} if "probe" in card else {}),
                "verdict_label": card.get("verdict_label"),
            },
            (
                f"{sc_name}: {card.get('verdict_label')} "
                f"{'interaction=' + card['probe']['status'] + ' ' if 'probe' in card else ''}"
                f"head={card.get('headline_pct')}% vis={(tracks.get('visual') or {}).get('pct')}% "
                f"state={(tracks.get('state_memory') or {}).get('pct')}% "
                f"R#{base_id} V#{cand_id} ({vs.get('wall_seconds')}s)"
            ),
        )

    compare_futs: list[concurrent.futures.Future[dict[str, object]]] = []
    if active_list:
        with (
            tracker,
            _SWEEP_COMPARE_EXECUTOR(max_workers=parallel_compare) as compare_pool,
            concurrent.futures.ThreadPoolExecutor(max_workers=parallel_retail) as retail_pool,
            concurrent.futures.ThreadPoolExecutor(max_workers=parallel_viblivion) as vib_pool,
        ):
            # Retail-first (H-38): any concurrent viblivion instance slows Retail captures about 5x
            # (s_menus_tour 49.9 fps alone, 10.6 with one viblivion game, ~3 with eight), so by
            # default the viblivion pool waits until the missing goldens are captured.
            overlap_retail = bool(getattr(args, "overlap_retail", False))
            vib_futs: list[concurrent.futures.Future[None]] = []
            if overlap_retail or not need_retail:
                vib_futs.extend(
                    vib_pool.submit(_run_vib_and_compare, sc_obj, retail_cache[str(sc_obj["name"])])
                    for sc_obj in cached_list
                )
            fresh_goldens: list[tuple[dict[str, object], dict[str, object]]] = []
            if need_retail:
                retail_futs = [retail_pool.submit(_cap_one, sc_obj) for sc_obj in need_retail]
                for idx, r_fut in enumerate(concurrent.futures.as_completed(retail_futs), start=1):
                    sc_obj, run, err = r_fut.result()
                    sc_name = str(sc_obj["name"])
                    if run is not None and run.get("status") == "ok":
                        wall_s = (run.get("summary") or {}).get("wall_seconds")
                        with report_lock:
                            print(
                                f"  [Retail {idx}/{len(need_retail)}] {sc_name}: ok "
                                f"run=#{run['id']} ({wall_s}s)",
                                flush=True,
                            )
                        if overlap_retail:
                            vib_futs.append(vib_pool.submit(_run_vib_and_compare, sc_obj, run))
                        else:
                            fresh_goldens.append((sc_obj, run))
                    else:
                        entry = _retail_failed_entry(sc_name, run, err)
                        with report_lock:
                            print(
                                f"  [Retail {idx}/{len(need_retail)}] {sc_name}: "
                                f"FAILED ({str(entry['error'])[:120]})",
                                flush=True,
                            )
                        _record_result(sc_name, entry, f"{sc_name}: RETAIL_FAILED")
                if not overlap_retail:
                    # All captures are done: start every viblivion run, keeping the
                    # longest-first order of cached_list and then the fresh goldens.
                    vib_futs.extend(
                        vib_pool.submit(_run_vib_and_compare, sc_obj, retail_cache[str(sc_obj["name"])])
                        for sc_obj in cached_list
                    )
                    vib_futs.extend(
                        vib_pool.submit(_run_vib_and_compare, sc_obj, run) for sc_obj, run in fresh_goldens
                    )

            for v_fut in concurrent.futures.as_completed(vib_futs):
                v_fut.result()
            # Every viblivion future has finished, so no more comparisons will be submitted.
            # Leaving the `with` block calls compare_pool.shutdown(wait=True), which joins the
            # thread that runs the _finish_compare callbacks, so every result is recorded
            # before finished_at is written.
            concurrent.futures.wait(list(compare_futs))

    report_state["finished_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    if report_out is not None:
        _write_json_atomic(report_out, report_state)
    print(json.dumps({"build_id": build_id, "completed": len(results)}, indent=2))
    return 0


def _retail_timeout_for(sc_row: dict[str, object] | None) -> int:
    """Retail capture timeout sized to the scenario (H-41): ~5 s per 1,000 frames plus start-up."""
    exit_f = int((sc_row or {}).get("exit_frame") or 1800)
    return min(2400, max(360, int(exit_f * 0.20) + 180))


def _parse_micro_fuzz_categories(raw: str) -> list[str]:
    clean = str(raw or "all").strip()
    if not clean or clean.lower() == "all":
        return list(MICRO_FUZZ_CATEGORIES)
    out: list[str] = []
    seen: set[str] = set()
    for tok in clean.split(","):
        cat = tok.strip().lower()
        if not cat:
            continue
        if cat not in MICRO_FUZZ_CATEGORIES:
            raise ValueError(
                f"Unsupported micro-fuzz category {cat!r}; expected 'all' or {MICRO_FUZZ_CATEGORIES}"
            )
        if cat not in seen:
            seen.add(cat)
            out.append(cat)
    if not out:
        raise ValueError("micro-fuzz --category must not be empty")
    return out


def _parse_micro_fuzz_seeds(raw: object) -> list[int]:
    s = str(3 if raw is None else raw).strip()
    if not s:
        raise ValueError("micro-fuzz --seeds must not be empty")
    if "," in s:
        seeds = [int(tok.strip()) for tok in s.split(",") if tok.strip()]
        if not seeds:
            raise ValueError("micro-fuzz --seeds must contain at least one seed integer")
        return seeds
    count = int(s)
    if count < 1:
        raise ValueError(f"micro-fuzz --seeds must be >= 1, got {count}")
    return list(range(1, count + 1))


def _parse_micro_fuzz_fps(raw: str) -> list[int]:
    fps_vals = [int(tok.strip()) for tok in str(raw or "").split(",") if tok.strip()]
    if not fps_vals:
        raise ValueError("micro-fuzz --fps-list must not be empty")
    for fps in fps_vals:
        if fps < 1 or fps > 1000:
            raise ValueError(f"micro-fuzz FPS values must be 1..1000, got {fps}")
    return fps_vals


def _parse_pr_numbers(raw_values: list[str]) -> list[int]:
    """Parse `--pr` arguments (repeatable or comma-separated) into deduplicated positive ints."""
    out: list[int] = []
    seen: set[int] = set()
    for raw in raw_values:
        parts = [tok.strip() for tok in str(raw).split(",") if tok.strip()]
        if not parts:
            raise ValueError(f"Empty --pr specification: {raw!r}")
        for tok in parts:
            try:
                pr = int(tok)
            except ValueError as exc:
                raise ValueError(f"Invalid PR number: {tok!r}") from exc
            if pr <= 0:
                raise ValueError(f"PR number must be positive, got {pr}")
            if pr not in seen:
                seen.add(pr)
                out.append(pr)
    return out


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="vibqa", description="viblivion differential QA harness")
    parser.add_argument("--config", help="Path to config.toml", default=None)
    sub = parser.add_subparsers(dest="cmd", required=True)

    init_p = sub.add_parser(
        "init",
        aliases=["setup"],
        help="Generate config.toml, compile helper DLLs, initialize SQLite, and sync scenarios",
    )
    init_p.add_argument("--no-build-dlls", action="store_true", help="Skip compiling stand-in/shim DLLs")

    doc = sub.add_parser("doctor", help="Run environment & dependency preflight checks")
    doc.add_argument("--json", action="store_true", help="Output raw JSON")

    cr = sub.add_parser("crashes", help="List the game's crashes: where each happened, its dump, its issue")
    cr.add_argument("--limit", type=int, default=20, help="How many to show, the newest first (default 20)")
    cr.add_argument("--json", action="store_true", help="Print all of them as JSON")
    cr.add_argument(
        "--sync",
        action="store_true",
        help="Preserve unclaimed dumps, enqueue tickets, and check Event 1000",
    )
    cr.add_argument(
        "--notify-agy",
        action="store_true",
        help="With --sync, send deduplicated alerts to @agy-lead",
    )

    bs = sub.add_parser("build-standins", help="Compile the 32-bit Retail Oblivion stand-in DLLs")
    bs.add_argument("--out-dir", type=Path, default=None, help="Optional output directory")

    bsh = sub.add_parser("build-shim", help="Compile the 64-bit SDL2 virtual-clock proxy shim DLL")
    bsh.add_argument("--sdl2-dll", type=Path, default=None, help="Optional reference 64-bit SDL2.dll")

    rb = sub.add_parser("register-build", help="Audit and register a local viblivion executable")
    rb.add_argument("exe", type=Path, help="Path to Oblivion64.exe or Oblivion.exe")
    rb.add_argument("--label", default="", help="Display label (default: local-<folder>)")

    bld = sub.add_parser(
        "build",
        help="Build viblivion from a base git ref plus zero or more GitHub PRs in an isolated worktree",
    )
    bld.add_argument("--ref", default="origin/main", help="Base git ref (default: origin/main)")
    bld.add_argument(
        "--pr",
        action="append",
        default=[],
        help="PR number or comma-separated PR numbers to merge onto --ref (repeatable)",
    )
    bld.add_argument(
        "--all-open-prs",
        action="store_true",
        help="Fetch all non-draft open PRs from GitHub and merge them onto --ref",
    )
    bld.add_argument("--label", default="", help="Optional build label and staging folder name")
    bld.add_argument(
        "--no-fetch",
        action="store_true",
        help="Skip `git fetch origin --prune` and `pull/<pr>/head` fetches",
    )
    bld.add_argument("--clean", action="store_true", help="Perform a clean build")
    bld.add_argument("--json", action="store_true", help="Output raw JSON")

    sub.add_parser(
        "sync-scenarios",
        help="Load scenarios/index.json into the database. Changes no scenario files",
    )
    imp = sub.add_parser(
        "import-scenarios",
        help="Copy missing scenarios from another repository (oblivion_host_repo) into scenarios/",
    )
    imp.add_argument(
        "--replace", action="append", default=[], metavar="NAME",
        help="Overwrite this scenario with the other repository's version. Can be repeated",
    )

    pe = sub.add_parser("pe-audit", help="Audit an executable's PE imports and runtime DLL isolation")
    pe.add_argument("exe", help="Path to PE executable")

    ax = sub.add_parser("audit-x64", help="Scan viblivion C++ sources for x64, Vulkan, and FPS hazards")
    ax.add_argument(
        "--src-dir",
        type=Path,
        default=None,
        help="Path to viblivion src/ directory (default: <viblivion_repo>/src)",
    )
    ax.add_argument("--json", action="store_true", help="Output raw JSON")

    ac = sub.add_parser(
        "audit-coverage",
        help="Audit QA scenario coverage across Menus, ObScript commands, weather/time, and C++ macros",
    )
    ac.add_argument(
        "--src-dir",
        type=Path,
        default=None,
        help="Path to viblivion src/ directory (default: <viblivion_repo>/src)",
    )
    ac.add_argument(
        "--top",
        type=int,
        default=25,
        help="Number of top hotspot files to include in results (default: 25)",
    )
    ac.add_argument("--json", action="store_true", help="Output raw JSON")

    di = sub.add_parser("diff-images", help="Compare two screenshots using SSIM, tile RMSE, and diff boxes")
    di.add_argument("ref", help="Reference screenshot path")
    di.add_argument("cand", help="Candidate screenshot path")
    di.add_argument("--out", help="Optional output directory for diff_x4.png and heatmap.png", default=None)

    fr = sub.add_parser("fetch-release", help="Download and audit an official viblivion Windows release")
    fr.add_argument("--tag", default="latest", help="Release tag (e.g. latest, v0.0.3)")

    cap = sub.add_parser("capture-retail", help="Capture a confirmed scenario on Retail 32-bit Oblivion")
    cap.add_argument("scenario", help="Scenario name (e.g. s_fight)")
    cap.add_argument("--timeout", type=int, default=0, help="Seconds (default: sized to the scenario length)")
    cap.add_argument("--ini", action="append", default=[], metavar="SECTION:KEY=VALUE")
    cap.add_argument(
        "--weather-sync",
        action="store_true",
        help="Pin deterministic weather (fw) and noon GameHour",
    )
    cap.add_argument("--keep-sandbox", action="store_true")

    rv = sub.add_parser("run-viblivion", help="Run a confirmed scenario on 64-bit viblivion")
    rv.add_argument("scenario", help="Scenario name (e.g. s_look_around)")
    rv.add_argument("--build-id", type=int, default=None)
    rv.add_argument("--timeout", type=int, default=180)
    rv.add_argument("--fps", type=int, default=0, help="Frame cap for Display:iMaxFPS (0 = unlocked default)")
    rv.add_argument(
        "--shim",
        action="store_true",
        help="Run headless with virtual clock and input replay (set VIBQA_HEADLESS=0 to show the window)",
    )
    rv.add_argument(
        "--shim-fps",
        type=int,
        default=60,
        help="Virtual FPS rate in Hz when --shim is enabled (1..1000, default: 60)",
    )
    rv.add_argument("--ini", action="append", default=[], metavar="SECTION:KEY=VALUE")
    rv.add_argument("--validation", default="", help="VK_RHI_VALIDATION mode (core|sync|gpuav|bp)")
    rv.add_argument(
        "--weather-sync",
        action="store_true",
        help="Pin deterministic weather (fw) and noon GameHour",
    )
    rv.add_argument(
        "--allow-weather-sync-mismatch",
        action="store_true",
        help="Override weather_sync parity enforcement against the scenario's Retail baseline",
    )
    rv.add_argument(
        "--high-va",
        action="store_true",
        help="Reserve <4 GB VA space via shim (VIBQA_FORCE_HIGH_VA=1)",
    )
    rv.add_argument(
        "--load-pause",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_LOAD_PAUSE,
        help="--shim: pause scripted input + harness timing during loads Retail also had (H-23; default on)",
    )
    rv.add_argument(
        "--retail-clock",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_RETAIL_CLOCK,
        help=(
            "--shim: step the game's QPC / GetTickCount in whole ms with Retail's 16, 17, 17 pattern "
            "(H-109, VIBQA_RETAIL_CLOCK=1; default on; --no-retail-clock gives the exact 1/60 s clock)"
        ),
    )
    rv.add_argument(
        "--thread-sched",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_THREAD_SCHED,
        help=(
            "--shim: run the game's worker threads one at a time, at each present and when the main "
            "thread would block, like the Retail stand-in (H-69, VIBQA_THREAD_MODE=sched; default off)"
        ),
    )
    rv.add_argument(
        "--drain-workers",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_DRAIN_WORKERS,
        help=(
            "--shim: once per frame, wait until the game's worker threads are idle, so loads land on the "
            "same frame however loaded the host is (H-170, VIBQA_DRAIN=1; needs a shim DLL with the drain; "
            "not with --thread-sched; default off)"
        ),
    )
    rv.add_argument(
        "--guard-heap",
        type=int,
        choices=(0, 1, 2),
        default=0,
        help="Enable TES4_GUARD_HEAP (0/1/2)",
    )
    rv.add_argument(
        "--gpu-profile",
        choices=VALID_GPU_PROFILES,
        default="default",
        help="Vulkan GPU capability/validation layer profile (default: default)",
    )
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
    rab.add_argument(
        "--weather-sync",
        action="store_true",
        help="Pin deterministic weather (fw) and noon GameHour",
    )
    rab.add_argument(
        "--allow-weather-sync-mismatch",
        action="store_true",
        help="Override weather_sync parity enforcement against the scenario's Retail baseline",
    )
    rab.add_argument(
        "--high-va",
        action="store_true",
        help="Reserve <4 GB VA space via shim (VIBQA_FORCE_HIGH_VA=1)",
    )
    rab.add_argument(
        "--load-pause",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_LOAD_PAUSE,
        help="--shim: pause scripted input + harness timing during loads Retail also had (H-23; default on)",
    )
    rab.add_argument(
        "--retail-clock",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_RETAIL_CLOCK,
        help=(
            "--shim: step the game's QPC / GetTickCount in whole ms with Retail's 16, 17, 17 pattern "
            "(H-109, VIBQA_RETAIL_CLOCK=1; default on; --no-retail-clock gives the exact 1/60 s clock)"
        ),
    )
    rab.add_argument(
        "--thread-sched",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_THREAD_SCHED,
        help=(
            "--shim: run the game's worker threads one at a time, at each present and when the main "
            "thread would block, like the Retail stand-in (H-69, VIBQA_THREAD_MODE=sched; default off)"
        ),
    )
    rab.add_argument(
        "--drain-workers",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_DRAIN_WORKERS,
        help=(
            "--shim: once per frame, wait until the game's worker threads are idle, so loads land on the "
            "same frame however loaded the host is (H-170, VIBQA_DRAIN=1; needs a shim DLL with the drain; "
            "not with --thread-sched; default off)"
        ),
    )
    rab.add_argument(
        "--guard-heap",
        type=int,
        choices=(0, 1, 2),
        default=0,
        help="Enable TES4_GUARD_HEAP (0/1/2)",
    )
    rab.add_argument(
        "--gpu-profile",
        choices=VALID_GPU_PROFILES,
        default="default",
        help="Vulkan GPU capability/validation layer profile (default: default)",
    )
    rab.add_argument("--timeout", type=int, default=180)
    rab.add_argument(
        "--retail-timeout", type=int, default=0, help="Seconds (default: sized to the scenario length)"
    )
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
        "--golden-from",
        type=Path,
        default=None,
        metavar="REPORT_JSON",
        help=(
            "Pin each scenario's Retail golden to the one a previous sweep report used "
            "(its baseline_run_id), when that golden is still current; otherwise warn and use the "
            "newest current golden (H-166)"
        ),
    )
    swp.add_argument(
        "--parallel-retail",
        type=int,
        default=4,
        help="Concurrent Retail Golden captures (1..16, default: 4)",
    )
    swp.add_argument(
        "--overlap-retail",
        action="store_true",
        help="Run viblivion alongside missing Retail captures (default: capture first; overlap slows "
        "Retail ~5x, H-38)",
    )
    swp.add_argument(
        "--parallel-viblivion",
        type=int,
        default=None,
        help=(
            "Concurrent viblivion + compare workers pipelined with Retail "
            "(1..16, default: 8 for --shim, 1 for tier0)"
        ),
    )
    swp.add_argument(
        "--parallel-compare",
        type=int,
        default=None,
        help=(
            "Comparison worker processes, separate from viblivion slots "
            "(1..16, default: max(2, ceil(parallel_viblivion / 2)))"
        ),
    )
    swp.add_argument("--validation", default="", help="VK_RHI_VALIDATION mode (core|sync|gpuav|bp)")
    swp.add_argument(
        "--weather-sync",
        action="store_true",
        help="Pin deterministic weather (fw) and noon GameHour",
    )
    swp.add_argument(
        "--allow-weather-sync-mismatch",
        action="store_true",
        help="Override weather_sync parity enforcement against the scenario's Retail baseline",
    )
    swp.add_argument(
        "--high-va",
        action="store_true",
        help="Reserve <4 GB VA space via shim (VIBQA_FORCE_HIGH_VA=1)",
    )
    swp.add_argument(
        "--load-pause",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_LOAD_PAUSE,
        help="--shim: pause scripted input + harness timing during loads Retail also had (H-23; default on)",
    )
    swp.add_argument(
        "--retail-clock",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_RETAIL_CLOCK,
        help=(
            "--shim: step the game's QPC / GetTickCount in whole ms with Retail's 16, 17, 17 pattern "
            "(H-109, VIBQA_RETAIL_CLOCK=1; default on; --no-retail-clock gives the exact 1/60 s clock)"
        ),
    )
    swp.add_argument(
        "--thread-sched",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_THREAD_SCHED,
        help=(
            "--shim: run the game's worker threads one at a time, at each present and when the main "
            "thread would block, like the Retail stand-in (H-69, VIBQA_THREAD_MODE=sched; default off)"
        ),
    )
    swp.add_argument(
        "--drain-workers",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_DRAIN_WORKERS,
        help=(
            "--shim: once per frame, wait until the game's worker threads are idle, so loads land on the "
            "same frame however loaded the host is (H-170, VIBQA_DRAIN=1; needs a shim DLL with the drain; "
            "not with --thread-sched; default off)"
        ),
    )
    swp.add_argument(
        "--guard-heap",
        type=int,
        choices=(0, 1, 2),
        default=0,
        help="Enable TES4_GUARD_HEAP (0/1/2)",
    )
    swp.add_argument(
        "--gpu-profile",
        choices=VALID_GPU_PROFILES,
        default="default",
        help="Vulkan GPU capability/validation layer profile (default: default)",
    )
    swp.add_argument(
        "--report-out",
        type=Path,
        default=None,
        help="Optional incremental JSON report output path updated after each scenario",
    )

    cb = sub.add_parser(
        "compare-builds",
        help="Run/reuse matching runs for two viblivion builds (A vs B) and diff them directly",
    )
    cb.add_argument("baseline_build_id", type=int, help="Baseline viblivion build ID (A)")
    cb.add_argument("candidate_build_id", type=int, help="Candidate viblivion build ID (B)")
    cb.add_argument(
        "--scenarios",
        default="",
        help="Optional comma-separated subset of scenario names (default: all confirmed)",
    )
    cb.add_argument(
        "--shim",
        action="store_true",
        help="Use Tier-2 SDL2 proxy shim (virtual fixed clock + raw input replay)",
    )
    cb.add_argument(
        "--shim-fps",
        type=int,
        default=60,
        help="Virtual FPS rate in Hz when --shim is enabled (1..1000, default: 60)",
    )
    cb.add_argument(
        "--fps",
        type=int,
        default=0,
        help="Frame cap for Display:iMaxFPS (0 = unlocked default)",
    )
    cb.add_argument("--ini", action="append", default=[], metavar="SECTION:KEY=VALUE")
    cb.add_argument(
        "--weather-sync",
        action="store_true",
        help="Pin deterministic weather (fw) and noon GameHour",
    )
    cb.add_argument(
        "--allow-weather-sync-mismatch",
        action="store_true",
        help="Override weather_sync parity enforcement against the scenario's Retail baseline",
    )
    cb.add_argument(
        "--high-va",
        action="store_true",
        help="Reserve <4 GB VA space via shim (VIBQA_FORCE_HIGH_VA=1)",
    )
    cb.add_argument(
        "--load-pause",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_LOAD_PAUSE,
        help="--shim: pause scripted input + harness timing during loads Retail also had (H-23; default on)",
    )
    cb.add_argument(
        "--retail-clock",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_RETAIL_CLOCK,
        help=(
            "--shim: step the game's QPC / GetTickCount in whole ms with Retail's 16, 17, 17 pattern "
            "(H-109, VIBQA_RETAIL_CLOCK=1; default on; --no-retail-clock gives the exact 1/60 s clock)"
        ),
    )
    cb.add_argument(
        "--thread-sched",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_THREAD_SCHED,
        help=(
            "--shim: run the game's worker threads one at a time, at each present and when the main "
            "thread would block, like the Retail stand-in (H-69, VIBQA_THREAD_MODE=sched; default off)"
        ),
    )
    cb.add_argument(
        "--drain-workers",
        action=argparse.BooleanOptionalAction,
        default=DEFAULT_DRAIN_WORKERS,
        help=(
            "--shim: once per frame, wait until the game's worker threads are idle, so loads land on the "
            "same frame however loaded the host is (H-170, VIBQA_DRAIN=1; needs a shim DLL with the drain; "
            "not with --thread-sched; default off)"
        ),
    )
    cb.add_argument(
        "--guard-heap",
        type=int,
        choices=(0, 1, 2),
        default=0,
        help="Enable TES4_GUARD_HEAP (0/1/2)",
    )
    cb.add_argument(
        "--gpu-profile",
        choices=VALID_GPU_PROFILES,
        default="default",
        help="Vulkan GPU capability/validation layer profile (default: default)",
    )
    cb.add_argument(
        "--parallel",
        type=int,
        default=None,
        help="Concurrent viblivion workers (1..16, default: 8 for --shim, 1 for tier0)",
    )
    cb.add_argument(
        "--rerun",
        action="store_true",
        help="Force fresh runs even when matching runs already exist",
    )
    cb.add_argument(
        "--no-run",
        action="store_true",
        help="Reuse latest matching runs only; do not launch games",
    )
    cb.add_argument(
        "--report-out",
        type=Path,
        default=None,
        help="Optional incremental JSON report output path updated after each scenario",
    )
    cb.add_argument("--json", action="store_true", help="Output raw JSON summary")

    for _p in (rv, rab, swp, cb):
        _p.add_argument(
            "--shim-jitter",
            default="",
            help=(
                "--shim: deterministic variable-dt VRR cycle in Hz "
                "('1'/'default' or comma-separated rates like '60,144,240,90')"
            ),
        )

    cs = sub.add_parser(
        "cross-save",
        help="Run a cross-engine .ess save round-trip between Retail 32-bit and 64-bit viblivion",
    )
    cs.add_argument("save_path", type=Path, help="Path to source .ess save file")
    cs.add_argument(
        "--direction",
        choices=VALID_DIRECTIONS,
        default=DIRECTION_VIB_TO_RETAIL,
        help="Round-trip engine direction (default: viblivion_to_retail)",
    )
    cs.add_argument("--build-id", type=int, default=None)
    cs.add_argument("--timeout", type=int, default=180)
    cs.add_argument("--keep-sandbox", action="store_true")
    cs.add_argument("--json", action="store_true", help="Output raw JSON")

    mf = sub.add_parser(
        "micro-fuzz",
        help="Generate or execute differential console/ObScript micro-fuzz batches",
    )
    mf.add_argument(
        "--category",
        default="all",
        help=f"Category ('all' or comma-separated from {', '.join(MICRO_FUZZ_CATEGORIES)}; default: all)",
    )
    mf.add_argument(
        "--seeds",
        default=3,
        help="Number of seeds 1..N (or comma-separated seed integers, default: 3)",
    )
    mf.add_argument(
        "--fps-list",
        default="60,240",
        help="Comma-separated virtual FPS values in Hz (default: 60,240)",
    )
    mf.add_argument("--build-id", type=int, default=None)
    mf.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate and opcode-audit micro-fuzz scripts without launching game processes",
    )
    mf.add_argument("--json", action="store_true", help="Output raw JSON")

    srv = sub.add_parser("serve", help="Run the WebUI server (and background worker unless --no-worker)")
    srv.add_argument("--host", default=None)
    srv.add_argument("--port", type=int, default=None)
    srv.add_argument(
        "--no-worker",
        action="store_true",
        help="Serve only HTTP/SSE without auto-starting a background job worker",
    )
    srv.add_argument(
        "--workers",
        type=int,
        default=1,
        help="Worker processes to keep for the job queue; each runs one job at a time (0..16, default: 1)",
    )

    sce = sub.add_parser(
        "scan-console-errors",
        help="H-136: scan finished runs' console logs for failed references (Invalid reference, ...)",
    )
    sce.add_argument("--scenario", default=None, help="Only this scenario")
    sce.add_argument(
        "--backfill",
        action="store_true",
        help="Store the scan in each finished run's summary so the WebUI shows its badge",
    )
    sce.add_argument("--json-out", type=Path, default=None, help="Write the full scan as JSON")

    wrk = sub.add_parser("worker", help="Run the background job worker")
    wrk.add_argument("--once", action="store_true", help="Process at most one queued job and exit")
    wrk.add_argument("--poll-interval", type=float, default=1.0)

    from vibqa.mods.cli import add_mods_parser
    from vibqa.ops.cli_handlers import register_ops_subparsers
    from vibqa.play.cli import add_play_parser
    from vibqa.rt_play.runner import add_rt_play_parser

    add_mods_parser(sub)
    add_play_parser(sub)
    add_rt_play_parser(sub)
    register_ops_subparsers(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    try:
        return _main(argv)
    except (ModsMissing, ModsInvalid) as exc:  # says what to download or delete; a traceback would hide it
        print(json.dumps({"error": str(exc)}, indent=2))
        return 1


def _main(argv: list[str] | None = None) -> int:
    if sys.stderr is not None and hasattr(sys.stderr, "fileno"):
        with contextlib.suppress(OSError, ValueError):  # captured or closed streams have no descriptor
            faulthandler.enable()  # AI-372: a crash in native code otherwise leaves no trace
    from vibqa.play.cli import play_main

    parser = _parser()
    args = parser.parse_args(argv)
    cfg = load_config(args.config)

    if args.cmd == "play":
        return play_main(cfg, args)

    if args.cmd == "rt-play":
        from vibqa.rt_play.runner import rt_play_main

        return rt_play_main(cfg, args)

    if args.cmd == "mods":
        from vibqa.mods.cli import mods_main

        return mods_main(cfg, args)

    if args.cmd in ("init", "setup"):
        return init_workspace(cfg, config_arg=args.config, skip_dlls=bool(args.no_build_dlls))

    if args.cmd == "build-standins":
        return build_retail_standins_cmd(cfg, out_dir=args.out_dir)

    if args.cmd == "build-shim":
        return build_sdl2_shim_cmd(cfg, sdl2_dll=args.sdl2_dll)

    if args.cmd == "register-build":
        db = _sync_db(cfg)
        try:
            res = register_viblivion_exe(cfg, db, Path(args.exe), label=args.label)
        except (FileNotFoundError, ValueError) as exc:
            print(json.dumps({"error": str(exc)}, indent=2))
            return 1
        print(json.dumps(res, indent=2))
        return 0 if res["pe_audit"]["ok"] else 1

    if args.cmd == "build":
        try:
            pr_nums = _parse_pr_numbers(list(args.pr or []))
            if args.all_open_prs:
                open_prs = fetch_open_pr_numbers()
                seen_prs = set(pr_nums)
                for pr in open_prs:
                    if pr not in seen_prs:
                        seen_prs.add(pr)
                        pr_nums.append(pr)
            db = _sync_db(cfg)
            res = build_viblivion_pr_stack(
                cfg,
                db,
                base_ref=str(args.ref),
                pr_numbers=pr_nums,
                label=str(args.label or ""),
                fetch=not bool(args.no_fetch),
                clean=bool(args.clean),
            )
        except (ValueError, FileNotFoundError, RuntimeError, subprocess.CalledProcessError) as exc:
            if args.json:
                print(json.dumps({"ok": False, "error": str(exc)}, indent=2))
            else:
                print(f"error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(res, indent=2, default=str))
        else:
            pe = res.get("pe_audit") or {}
            pdb_rvas = res.get("pdb_rvas") or {}
            merged = res.get("merged_prs") or []
            prs_str = ", ".join(f"#{p}" for p in merged) if merged else "none"
            missing_rt = len(pe.get("missing_runtime_dlls") or [])
            pe_str = (
                f"ok (arch={pe.get('arch', '?')}, missing_runtime={missing_rt})"
                if pe.get("ok")
                else (
                    f"FAILED (arch={pe.get('arch', '?')}, "
                    f"forbidden={pe.get('forbidden_imports')}, "
                    f"unisolated={pe.get('unisolated_direct_imports')})"
                )
            )
            rva_str = ", ".join(sorted(pdb_rvas)) if pdb_rvas else "none"
            print(
                f"Built viblivion #{res['build_id']} ({res['label']}) [{res.get('status', 'ready')}]\n"
                f"  exe:        {res['exe_path']}\n"
                f"  base:       {res['base_ref']} @ {str(res['base_sha'])[:10]}\n"
                f"  merged PRs: {prs_str}\n"
                f"  PE audit:   {pe_str}\n"
                f"  PDB RVAs:   {len(pdb_rvas)} ({rva_str})"
            )
        return 0 if bool((res.get("pe_audit") or {}).get("ok")) else 1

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
        try:
            result = import_confirmed_scenarios(
                cfg.oblivion_host_repo, cfg.scenarios_dir, replace=args.replace
            )
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        _sync_db(cfg)
        print(f"Added {len(result.added)}, replaced {len(result.replaced)} in {cfg.scenarios_dir}")
        for name in (*result.added, *result.replaced):
            print(f"    {name}")
        if result.kept:
            print(f"Kept {len(result.kept)} that differ from {cfg.oblivion_host_repo}:")
            print(f"    {', '.join(result.kept)}")
        return 0

    if args.cmd == "sync-scenarios":
        _sync_db(cfg)
        print(f"Loaded {len(load_scenario_index(cfg.scenarios_dir))} scenarios into {cfg.db_path}")
        return 0

    if args.cmd == "pe-audit":
        rep = audit_viblivion_exe(Path(args.exe))
        print(json.dumps(rep, indent=2))
        return 0 if rep["ok"] else 1

    if args.cmd == "crashes":
        sync_res = None
        if args.sync:
            from vibqa.ops.crash_dispatch import sync_crashes

            sync_res = sync_crashes(cfg, notify_agy=bool(args.notify_agy))
        found = crashes.listing(cfg, cfg.repo_root / "docs")
        if args.json:
            out = {"sync": sync_res, "crashes": found} if sync_res is not None else found
            print(json.dumps(out, indent=2))
        else:
            if sync_res is not None:
                print(
                    f"sync: min_build={sync_res['min_build_id']} preserved={sync_res['preserved_count']} "
                    f"dispatched={sync_res['dispatched_count']} event1000={sync_res['event1000_checked']} "
                    f"unmatched={len(sync_res['unmatched_event1000'])}"
                )
            print(crashes.report(found, args.limit))
        return 0

    if args.cmd == "audit-x64":
        src_dir = Path(args.src_dir) if args.src_dir is not None else (cfg.viblivion_repo / "src")
        if not src_dir.is_dir():
            err = {"error": f"Source directory not found: {src_dir}"}
            if args.json:
                print(json.dumps(err, indent=2))
            else:
                print(f"error: Source directory not found: {src_dir}", file=sys.stderr)
            return 1
        rep = scan_viblivion_source(src_dir)
        if args.json:
            print(json.dumps(rep, indent=2))
        else:
            print(format_x64_audit_report(rep))
        return 0

    if args.cmd == "audit-coverage":
        src_dir = Path(args.src_dir) if args.src_dir is not None else (cfg.viblivion_repo / "src")
        try:
            rep = run_coverage_audit(cfg.scenarios_dir, src_dir, top_n=int(args.top))
        except (FileNotFoundError, ValueError) as exc:
            err = {"error": str(exc)}
            if args.json:
                print(json.dumps(err, indent=2))
            else:
                print(f"error: {exc}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(rep, indent=2))
        else:
            print(format_coverage_audit_report(rep))
        return 0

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
        retail_ov = filter_retail_ini_overrides(
            effective_ini_overrides(cfg.scenarios_dir, args.scenario, args.ini)
        )
        run = run_retail_capture(
            cfg,
            db,
            args.scenario,
            timeout_s=args.timeout or _retail_timeout_for(db.get_scenario(args.scenario)),
            ini_overrides=retail_ov or None,
            weather_sync=bool(args.weather_sync),
            keep_sandbox=args.keep_sandbox,
        )
        print(json.dumps(run, indent=2))
        return 0 if run.get("status") == "ok" else 1

    if args.cmd == "run-viblivion":
        db = _sync_db(cfg)
        ini_ov = effective_ini_overrides(cfg.scenarios_dir, args.scenario, args.ini)
        try:
            run = run_viblivion_scenario(
                cfg,
                db,
                args.scenario,
                build_id=args.build_id,
                timeout_s=args.timeout,
                parity_fps=args.fps,
                harness_mode="shim" if args.shim else "tier0",
                shim_fps=args.shim_fps,
                shim_jitter=str(getattr(args, "shim_jitter", "") or ""),
                ini_overrides=ini_ov or None,
                validation_mode=args.validation,
                weather_sync=bool(args.weather_sync),
                allow_weather_sync_mismatch=bool(args.allow_weather_sync_mismatch),
                force_high_va=bool(args.high_va),
                load_pause=bool(getattr(args, "load_pause", False)),
                thread_sched=bool(getattr(args, "thread_sched", False)),
                drain_workers=bool(getattr(args, "drain_workers", False)),
                retail_clock=bool(getattr(args, "retail_clock", False)),
                guard_heap=int(args.guard_heap),
                gpu_profile=str(args.gpu_profile or "default"),
                keep_sandbox=args.keep_sandbox,
            )
        except (VulkanLayerUnavailableError, ValueError, FileNotFoundError) as exc:
            print(json.dumps({"error": str(exc)}, indent=2))
            return 1
        print(json.dumps(run, indent=2))
        return 0 if run.get("status") == "ok" else 1

    if args.cmd == "run-ab":
        shim_err = _missing_shim_dll_error(cfg) if args.shim else None
        if shim_err:  # before capturing a golden the viblivion run cannot use (H-165)
            print(json.dumps({"error": shim_err}))
            return 1
        drain_err = check_drain_workers_conflict(
            drain_workers=bool(args.shim and getattr(args, "drain_workers", False)),
            thread_sched=bool(args.shim and getattr(args, "thread_sched", False)),
        )
        if drain_err:
            print(json.dumps({"error": drain_err}))
            return 1
        db = _sync_db(cfg)
        ini_ov = effective_ini_overrides(cfg.scenarios_dir, args.scenario, args.ini)
        retail_ov = filter_retail_ini_overrides(ini_ov)
        weather_sync = bool(args.weather_sync)
        force_high_va = bool(args.high_va)
        load_pause = bool(getattr(args, "load_pause", False))
        guard_heap = int(args.guard_heap)
        gpu_profile = str(args.gpu_profile or "default")
        expected_fp = compute_retail_oracle_fingerprint(
            cfg.sandbox_config_dir,
            width=640,
            height=480,
            ffdup=0,
            state_every=1,
            ini_overrides=retail_ov or None,
            weather_sync=weather_sync,
        )
        retail_runs = [
            r
            for r in db.list_runs(scenario_name=args.scenario, engine_kind="retail", limit=25)
            if r["status"] == "ok" and retail_inputs_current(cfg, r)
        ]
        retail_run = next(
            (r for r in retail_runs if _retail_oracle_matches(r, expected_fp, cfg=cfg)),
            None,
        )
        reused_retail = False
        if args.refresh_retail or retail_run is None:
            retail_run = run_retail_golden(
                cfg,
                db,
                args.scenario,
                capture=run_retail_capture,
                timeout_s=args.retail_timeout or _retail_timeout_for(db.get_scenario(args.scenario)),
                ini_overrides=retail_ov or None,
                weather_sync=weather_sync,
                keep_sandbox=args.keep_sandbox,
            )
            if retail_run.get("status") != "ok":
                print(json.dumps({"error": "Retail capture failed", "retail_run": retail_run}, indent=2))
                return 1
        else:
            reused_retail = True

        try:
            vib_run = run_viblivion_scenario(
                cfg,
                db,
                args.scenario,
                build_id=args.build_id,
                timeout_s=args.timeout,
                parity_fps=args.fps,
                harness_mode="shim" if args.shim else "tier0",
                shim_fps=args.shim_fps,
                shim_jitter=str(getattr(args, "shim_jitter", "") or ""),
                ini_overrides=ini_ov or None,
                validation_mode=args.validation,
                weather_sync=weather_sync,
                allow_weather_sync_mismatch=bool(args.allow_weather_sync_mismatch),
                force_high_va=force_high_va,
                load_pause=load_pause,
                thread_sched=bool(getattr(args, "thread_sched", False)),
                drain_workers=bool(getattr(args, "drain_workers", False)),
                retail_clock=bool(getattr(args, "retail_clock", False)),
                guard_heap=guard_heap,
                gpu_profile=gpu_profile,
                retail_run_id=int(retail_run["id"]),
                keep_sandbox=args.keep_sandbox,
            )
        except (VulkanLayerUnavailableError, ValueError, FileNotFoundError) as exc:
            print(json.dumps({"error": str(exc), "retail_run": retail_run}, indent=2))
            return 1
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
        db.emit_event(
            "compare_finished",
            {
                "baseline_run_id": int(retail_run["id"]),
                "candidate_run_id": int(vib_run["id"]),
                "scenario": args.scenario,
            },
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

    if args.cmd == "compare-builds":
        return _run_compare_builds_cmd(cfg, args)

    if args.cmd == "cross-save":
        db = _sync_db(cfg) if args.direction == DIRECTION_RETAIL_TO_VIB else None
        try:
            res = run_cross_save_roundtrip(
                cfg,
                Path(args.save_path),
                args.direction,
                db=db,
                build_id=args.build_id,
                timeout_s=int(args.timeout),
                keep_sandbox=bool(args.keep_sandbox),
            )
        except Exception as exc:
            err = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            if args.json:
                print(json.dumps(err, indent=2))
            else:
                print(f"error: {err['error']}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(res, indent=2, default=str))
        else:
            ess = res.get("ess_diff") or {}
            tag = "PASS" if res.get("ok") else "FAIL"
            print(
                f"vibqa cross-save [{tag}] {res.get('direction')}: "
                f"ess={ess.get('save_match_pct')}% "
                f"failures={ess.get('discrete_failures')} "
                f"wall={res.get('wall_seconds')}s "
                f"save={res.get('roundtrip_save')}"
            )
            if res.get("error"):
                print(f"error: {res['error']}", file=sys.stderr)
        return 0 if res.get("ok") else 1

    if args.cmd == "micro-fuzz":
        try:
            categories = _parse_micro_fuzz_categories(args.category)
            seeds = _parse_micro_fuzz_seeds(args.seeds)
            fps_list = _parse_micro_fuzz_fps(args.fps_list)
        except ValueError as exc:
            err = {"ok": False, "error": str(exc)}
            if args.json:
                print(json.dumps(err, indent=2))
            else:
                print(f"error: {exc}", file=sys.stderr)
            return 1

        if args.dry_run:
            cases = [generate_micro_fuzz_script(s, cat) for s in seeds for cat in categories]
            case_entries = []
            all_safe = True
            for case in cases:
                violations = check_script_opcodes_safe(case["script_text"])
                if violations:
                    all_safe = False
                case_entries.append(
                    {
                        "seed": case["seed"],
                        "category": case["category"],
                        "cell": case["cell"],
                        "exit_frame": case["exit_frame"],
                        "shot_frames": case["shot_frames"],
                        "command_count": len(case["commands"]),
                        "probe_count": len(case["expected_probes"]),
                        "opcode_violations": violations,
                        "script_text": case["script_text"],
                    }
                )
            payload = {
                "ok": all_safe,
                "dry_run": True,
                "seeds": seeds,
                "categories": categories,
                "fps_list": fps_list,
                "case_count": len(case_entries),
                "run_count": len(case_entries) * len(fps_list),
                "cases": case_entries,
            }
            if args.json:
                print(json.dumps(payload, indent=2))
            else:
                print(
                    f"vibqa micro-fuzz dry-run: {len(case_entries)} case(s), "
                    f"{len(case_entries) * len(fps_list)} batch pair(s), safe={all_safe}"
                )
                for item in case_entries:
                    print(
                        f"  - {item['category']} seed={item['seed']} exit={item['exit_frame']} "
                        f"cmds={item['command_count']} probes={item['probe_count']} "
                        f"violations={len(item['opcode_violations'])}"
                    )
            return 0 if all_safe else 1

        db = _sync_db(cfg)
        try:
            batch = run_micro_fuzz_batch(
                seeds=seeds,
                categories=categories,
                fps_list=fps_list,
                cfg=cfg,
                db=db,
                build_id=args.build_id,
            )
        except Exception as exc:
            err = {"ok": False, "error": f"{type(exc).__name__}: {exc}"}
            if args.json:
                print(json.dumps(err, indent=2))
            else:
                print(f"error: {err['error']}", file=sys.stderr)
            return 1
        if args.json:
            print(json.dumps(batch, indent=2, default=str))
        else:
            tag = "PASS" if batch.get("ok") else "FAIL"
            print(
                f"vibqa micro-fuzz [{tag}]: {batch.get('passed_count')}/{batch.get('total_count')} passed "
                f"(categories={','.join(categories)} seeds={seeds} fps={fps_list})"
            )
            for fail in batch.get("failures", [])[:10]:
                print(
                    f"  - FAIL {fail.get('category')} seed={fail.get('seed')} "
                    f"fps={fail.get('fps')}: {fail.get('error') or fail.get('status')}"
                )
        return 0 if batch.get("ok") else 1

    if args.cmd == "scan-console-errors":
        from vibqa.console_errors import ref_error_warning, scan_runs

        db = Database(cfg.db_path)
        db.init_schema()
        runs = db.list_runs(scenario_name=args.scenario, limit=1_000_000)
        res = scan_runs(runs)
        stored = 0
        if args.backfill:
            for r in runs:
                scan = r.get("_console_scan")
                if scan is None:
                    continue
                fields = {"console_errors": scan, "ref_error_warning": ref_error_warning(scan)}
                stored += int(db.merge_run_summary(int(r["id"]), fields))
        res["backfilled"] = stored
        if args.json_out:
            args.json_out.write_text(json.dumps(res, indent=2), encoding="utf-8")
        for a in res["per_scenario_engine"]:
            if a["affected"]:
                print(
                    f"{a['scenario']:<44} {a['engine']:<9} {a['affected']:>3}/{a['scanned']:<3} "
                    f"runs {a['run_ids'][-8:]}"
                )
        print(f"{len(res['affected_runs'])} affected run(s); backfilled {stored}")
        return 0

    if args.cmd == "serve":
        db = _sync_db(cfg)
        worker_procs: list[subprocess.Popen[bytes]] = []
        # Top up to --workers live worker processes. They share the queue through the
        # atomic BEGIN IMMEDIATE claim, so N workers run up to N jobs concurrently (H-27).
        want = max(0, min(16, int(args.workers))) if not args.no_worker else 0
        missing = max(0, want - int(db.get_worker_status().get("online_count") or 0))
        if missing:
            worker_cmd = [sys.executable, "-m", "vibqa"]
            if args.config:
                worker_cmd.extend(["--config", str(args.config)])
            worker_cmd.append("worker")
            log_out = (cfg.logs_dir / "worker.log").open("ab")
            for _ in range(missing):
                worker_procs.append(
                    subprocess.Popen(
                        worker_cmd,
                        cwd=str(cfg.repo_root),
                        stdout=log_out,
                        stderr=subprocess.STDOUT,
                    )
                )
        app = create_app(cfg)
        host = args.host or cfg.web_host
        port = args.port or cfg.web_port
        print(f"viblivion-qa WebUI: http://{'127.0.0.1' if host == '0.0.0.0' else host}:{port}/", flush=True)
        try:
            uvicorn.run(
                app,
                host=host,
                port=port,
                log_level="info",
                ws_per_message_deflate=False,  # live video is compressed already
                http=PromptHTTPProtocol,
            )
        finally:
            for worker_proc in worker_procs:
                if worker_proc.poll() is None:
                    worker_proc.terminate()
            for worker_proc in worker_procs:
                try:
                    worker_proc.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    worker_proc.kill()
        return 0

    if args.cmd == "worker":
        return run_worker_loop(cfg, once=args.once, poll_interval=args.poll_interval)

    if args.cmd == "tracker":
        from vibqa.ops.cli_handlers import handle_tracker_cmd

        return handle_tracker_cmd(cfg, args)

    if args.cmd == "lease":
        from vibqa.ops.cli_handlers import handle_lease_cmd

        return handle_lease_cmd(cfg, args)

    if args.cmd == "ops":
        from vibqa.ops.cli_handlers import handle_ops_cmd

        return handle_ops_cmd(cfg, args)

    return 2


if __name__ == "__main__":
    sys.exit(main())
