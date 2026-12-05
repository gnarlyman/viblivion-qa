"""Run-to-run differential orchestrator uniting all parity tracks."""

from __future__ import annotations

import copy
import json
import math
from pathlib import Path
from typing import Any

from PIL import Image

from vibqa.compare.ess_diff import EXCLUDED_ESS_METADATA, compare_ess_files
from vibqa.compare.exemptions import (
    default_hud_regions,
    list_structural_exclusions,
    load_exemptions_manifest,
    resolve_visual_exemptions,
)
from vibqa.compare.image_diff import build_archive_sheet, compare_images
from vibqa.compare.state_diff import (
    compare_state_tracks,
    parse_retail_state_log,
    parse_viblivion_harness_log,
    parse_viblivion_state_jsonl,
)
from vibqa.compare.subsystem_diff import (
    compare_renderer_info,
    evaluate_stability_and_rhi,
    parse_harness_audio_and_stats,
)
from vibqa.config import AppConfig
from vibqa.db import Database

COMPARE_REPORT_CACHE_VERSION = 3


def _banded_score(delta: float, pass_tol: float, fail_tol: float) -> float:
    if delta <= pass_tol:
        return 1.0
    if delta >= fail_tol:
        return 0.0
    return 1.0 - (delta - pass_tol) / max(1e-12, fail_tol - pass_tol)


def _artifact_by_kind(cfg: AppConfig, run: dict[str, Any]) -> dict[str, Path]:
    by_kind: dict[str, Path] = {}
    for art in run.get("artifacts", []):
        p = cfg.artifacts_root / art["rel_path"]
        if p.is_file() and art["kind"] not in by_kind:
            by_kind[art["kind"]] = p
    return by_kind


def _save_artifacts_by_checkpoint(
    cfg: AppConfig, run: dict[str, Any]
) -> dict[str, tuple[Path, dict[str, Any]]]:
    saves: dict[str, tuple[Path, dict[str, Any]]] = {}
    for art in run.get("artifacts", []):
        if art.get("kind") != "save_ess":
            continue
        p = cfg.artifacts_root / art["rel_path"]
        if not p.is_file():
            continue
        meta = dict(art.get("meta") or {})
        meta.setdefault("frame", art.get("frame"))
        cp_name = str(meta.get("checkpoint") or p.stem)
        saves[cp_name] = (p, meta)
    return saves


def _load_run_state(
    cfg: AppConfig,
    run: dict[str, Any],
    *,
    harness_frame_sec: float = 1.0 / 60.0,
) -> list[Any]:
    by_kind = _artifact_by_kind(cfg, run)
    if "state_jsonl" in by_kind:
        samples = parse_viblivion_state_jsonl(by_kind["state_jsonl"])
        if samples:
            return samples
    if "state_log" in by_kind:
        samples = parse_retail_state_log(by_kind["state_log"])
        if samples:
            return samples
    if "harness_log" in by_kind:
        return parse_viblivion_harness_log(
            by_kind["harness_log"],
            fps_frames_path=by_kind.get("fps_frames"),
            frame_sec=harness_frame_sec,
        )
    return []


def _file_sig(path: Path) -> tuple[int, int] | None:
    try:
        st = path.stat()
        return (st.st_mtime_ns, st.st_size)
    except OSError:
        return None


def compute_compare_cache_key(
    cfg: AppConfig,
    base: dict[str, Any],
    cand: dict[str, Any],
) -> dict[str, Any]:
    """Build a deterministic cache fingerprint from run metadata, artifacts, and exemptions."""
    ex_path = cfg.scenarios_dir / "exemptions.json"
    seed_path = cfg.sandbox_config_dir / "Saves" / "weye.ess"
    return {
        "v": COMPARE_REPORT_CACHE_VERSION,
        "base": {
            "id": int(base["id"]),
            "status": base.get("status"),
            "frames_run": base.get("frames_run"),
            "finished_at": base.get("finished_at"),
            "artifacts": [
                (a.get("id"), a.get("kind"), a.get("frame"), a.get("sha256"))
                for a in base.get("artifacts", [])
            ],
        },
        "cand": {
            "id": int(cand["id"]),
            "status": cand.get("status"),
            "frames_run": cand.get("frames_run"),
            "finished_at": cand.get("finished_at"),
            "artifacts": [
                (a.get("id"), a.get("kind"), a.get("frame"), a.get("sha256"))
                for a in cand.get("artifacts", [])
            ],
        },
        "exemptions_sig": _file_sig(ex_path),
        "seed_sig": _file_sig(seed_path),
    }


def _eval_with_cls_map(
    observed_value: float,
    default_threshold: float,
    cls_row: dict[str, Any] | None,
) -> str:
    if observed_value <= default_threshold:
        return "MATCH"
    if cls_row is None:
        return "NEW_DIFF"
    status = str(cls_row["status"])
    max_delta = cls_row.get("max_delta")
    if status in ("INTENTIONAL", "KNOWN_BUG"):
        if max_delta is not None and observed_value > float(max_delta):
            return "REGRESSION"
        return status
    if status == "REGRESSION":
        return "REGRESSION"
    return "NEW_DIFF"


def refresh_report_classifications(db: Database, report: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of report with live Ledger classifications applied in one DB query."""
    out = copy.deepcopy(report)
    sig_ids: set[int] = set()
    for s in out.get("shots", []):
        if s.get("signature_id") is not None:
            sig_ids.add(int(s["signature_id"]))
    for obs in out.get("observations", []):
        if obs.get("signature_id") is not None:
            sig_ids.add(int(obs["signature_id"]))
    if not sig_ids:
        return out

    cls_map = db.get_classifications_map(sig_ids)
    for s in out.get("shots", []):
        sid = s.get("signature_id")
        if sid is None:
            continue
        cls_row = cls_map.get(int(sid))
        if s.get("observed_value") is not None and s.get("default_threshold") is not None:
            s["effective_status"] = _eval_with_cls_map(
                float(s["observed_value"]),
                float(s["default_threshold"]),
                cls_row,
            )
        if cls_row:
            s["classification_status"] = cls_row["status"]
            s["classification_note"] = cls_row["note"]
            s["classification_pr_url"] = cls_row["pr_url"]
            s["classification_max_delta"] = cls_row["max_delta"]
        else:
            s["classification_status"] = None
            s["classification_note"] = ""
            s["classification_pr_url"] = ""
            s["classification_max_delta"] = None

    for obs in out.get("observations", []):
        sid = obs.get("signature_id")
        if sid is None:
            continue
        cls_row = cls_map.get(int(sid))
        if obs.get("observed_value") is not None and obs.get("default_threshold") is not None:
            eff = _eval_with_cls_map(
                float(obs["observed_value"]),
                float(obs["default_threshold"]),
                cls_row,
            )
            obs["status"] = eff
            obs["effective_status"] = eff
        if cls_row:
            obs["classification_status"] = cls_row["status"]
            obs["note"] = cls_row["note"]
            obs["pr_url"] = cls_row["pr_url"]
            obs["max_delta"] = cls_row["max_delta"]
        else:
            obs["classification_status"] = None
            obs["note"] = ""
            obs["pr_url"] = ""
            obs["max_delta"] = None
    return out


def _report_cache_path(cfg: AppConfig, baseline_run_id: int, candidate_run_id: int) -> Path:
    return (
        cfg.artifacts_dir
        / f"cmp_{baseline_run_id}_{candidate_run_id}"
        / "compare_report_cache.json"
    )


def _write_report_cache(path: Path, key: dict[str, Any], report: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        tmp.write_text(
            json.dumps({"cache_key": key, "report": report}, separators=(",", ":")),
            encoding="utf-8",
        )
        tmp.replace(path)
    except OSError:
        pass


def get_cached_or_compare_runs(
    cfg: AppConfig,
    db: Database,
    baseline_run_id: int,
    candidate_run_id: int,
    *,
    force_recompute: bool = False,
    persist_observations: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load cached comparison report if inputs match, else compute and cache it."""
    base = db.get_run(baseline_run_id)
    cand = db.get_run(candidate_run_id)
    if base is None:
        raise KeyError(f"Baseline run not found: {baseline_run_id}")
    if cand is None:
        raise KeyError(f"Candidate run not found: {candidate_run_id}")

    key = compute_compare_cache_key(cfg, base, cand)
    cache_path = _report_cache_path(cfg, baseline_run_id, candidate_run_id)
    if not force_recompute and not persist_observations and cache_path.is_file():
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
            if payload.get("cache_key") == key and isinstance(payload.get("report"), dict):
                return refresh_report_classifications(db, payload["report"]), key
        except (OSError, ValueError, TypeError):
            pass

    report = compare_runs(
        cfg,
        db,
        baseline_run_id,
        candidate_run_id,
        persist_observations=persist_observations,
    )
    refreshed_base = db.get_run(baseline_run_id) or base
    refreshed_cand = db.get_run(candidate_run_id) or cand
    fresh_key = compute_compare_cache_key(cfg, refreshed_base, refreshed_cand)
    _write_report_cache(cache_path, fresh_key, report)
    return refresh_report_classifications(db, report), fresh_key


def compare_runs(
    cfg: AppConfig,
    db: Database,
    baseline_run_id: int,
    candidate_run_id: int,
    *,
    persist_observations: bool = True,
) -> dict[str, Any]:
    """Compare two runs across Visual, State & Save-Memory, Audio/Config, and Stability/RHI."""
    base = db.get_run(baseline_run_id)
    cand = db.get_run(candidate_run_id)
    if base is None:
        raise KeyError(f"Baseline run not found: {baseline_run_id}")
    if cand is None:
        raise KeyError(f"Candidate run not found: {candidate_run_id}")

    scenario_name = cand["scenario_name"]
    cand_summary = cand.get("summary") or {}
    max_fps_ov = cand_summary.get("harness_overrides", {}).get("Display:iMaxFPS")
    parity_profile = str(
        cand_summary.get("parity_profile")
        or (
            "60hz_parity"
            if max_fps_ov == "60"
            else ("62hz_parity" if max_fps_ov == "62" else "unlocked")
        )
    )
    manifest = load_exemptions_manifest(cfg.scenarios_dir / "exemptions.json")

    base_shots = {
        int(a["frame"]): a
        for a in base["artifacts"]
        if a["kind"] == "shot_png" and a["frame"] is not None
    }
    cand_shots = {
        int(a["frame"]): a
        for a in cand["artifacts"]
        if a["kind"] == "shot_png" and a["frame"] is not None
    }

    frames = sorted(set(base_shots) | set(cand_shots))
    diff_dir = cfg.artifacts_dir / f"cmp_{baseline_run_id}_{candidate_run_id}"
    shot_comparisons: list[dict[str, Any]] = []
    sheet_inputs: list[tuple[int, Path | None, Path | None]] = []
    observations: list[dict[str, Any]] = []

    is_cross_engine = base["engine_kind"] != cand["engine_kind"]
    default_tile_thresh = 18.0 if is_cross_engine else 2.0

    visual_scores: list[float] = []
    visual_raw_scores: list[float] = []
    scene_scores: list[float] = []
    hud_scores: list[float] = []
    coverage_scores: list[float] = []
    shift_scores: list[float] = []
    verdict_counts = {
        "CLEAN_MATCH": 0,
        "LOCALIZED_DIFF": 0,
        "TIMING_DRIFT": 0,
        "VISUAL_REGRESSION": 0,
    }
    all_applied_exemptions: list[dict[str, Any]] = []

    def _emit_obs(
        *,
        layer: str,
        metric: str,
        region_key: str,
        observed_value: float,
        default_threshold: float,
        detail: dict[str, Any] | None = None,
    ) -> tuple[int, str]:
        sig_id = db.get_or_create_signature(
            scenario_name=scenario_name,
            layer=layer,
            metric=metric,
            region_key=region_key,
        )
        if persist_observations:
            eff = db.record_observation(
                run_id=candidate_run_id,
                baseline_run_id=baseline_run_id,
                signature_id=sig_id,
                observed_value=observed_value,
                default_threshold=default_threshold,
                detail=detail,
            )
        else:
            eff = db.evaluate_observation(sig_id, observed_value, default_threshold)
        observations.append(
            {
                "signature_id": sig_id,
                "metric": f"{layer}.{metric}@{region_key}",
                "layer": layer,
                "metric_name": metric,
                "region_key": region_key,
                "observed_value": round(float(observed_value), 4),
                "default_threshold": round(float(default_threshold), 4),
                "status": eff,
                "effective_status": eff,
                "detail": detail or {},
            }
        )
        return sig_id, eff

    for fr in frames:
        ba = base_shots.get(fr)
        ca = cand_shots.get(fr)
        bp = (cfg.artifacts_root / ba["rel_path"]) if ba else None
        cp = (cfg.artifacts_root / ca["rel_path"]) if ca else None
        sheet_inputs.append((fr, bp, cp))

        entry: dict[str, Any] = {
            "frame": fr,
            "ref_sha256": ba["sha256"] if ba else None,
            "cand_sha256": ca["sha256"] if ca else None,
            "diff_sha256": None,
            "metrics": None,
            "effective_status": "NEW_DIFF" if (ba is None or ca is None) else "MATCH",
        }

        if bp is not None and cp is not None and bp.is_file() and cp.is_file():
            with Image.open(bp) as im_probe:
                iw, ih = im_probe.size
            ex_regions = resolve_visual_exemptions(
                manifest, scenario_name, fr, iw, ih, profile=parity_profile
            )
            hud_regions = default_hud_regions(iw, ih)
            diff_p = diff_dir / f"diff_f{fr:05d}.png"
            res = compare_images(
                bp,
                cp,
                diff_out_path=diff_p,
                exempt_regions=ex_regions,
                hud_regions=hud_regions,
                is_cross_engine=is_cross_engine,
            )
            metrics_dict = res.to_dict()
            entry["metrics"] = metrics_dict

            visual_scores.append(res.comparable_visual_match_pct)
            visual_raw_scores.append(res.raw_visual_match_pct)
            scene_scores.append(res.scene_match_pct)
            hud_scores.append(res.hud_match_pct)
            coverage_scores.append(res.comparable_coverage_pct)
            if res.shift_compensated_match_pct is not None:
                shift_scores.append(res.shift_compensated_match_pct)
            verdict_counts[res.frame_verdict] = verdict_counts.get(res.frame_verdict, 0) + 1
            for ex in res.applied_exemptions:
                all_applied_exemptions.append({"frame": fr, **ex})

            summary_txt = (
                f"{res.frame_verdict}: {res.comparable_visual_match_pct:.1f}% "
                f"(Scene {res.scene_match_pct:.1f}% · HUD {res.hud_match_pct:.1f}%)"
            )
            obs_thr = (
                default_tile_thresh
                if res.frame_verdict == "CLEAN_MATCH"
                else min(default_tile_thresh, max(0.0, res.tile_max_rmse - 0.05))
            )
            sig_id, eff = _emit_obs(
                layer="visual",
                metric="tile_max_rmse",
                region_key=f"f{fr}",
                observed_value=res.tile_max_rmse,
                default_threshold=obs_thr,
                detail={
                    "frame": fr,
                    "ssim": res.ssim,
                    "comparable_ssim": res.comparable_ssim,
                    "boxes": len(res.diff_boxes),
                    "comparable_visual_match_pct": round(res.comparable_visual_match_pct, 2),
                    "raw_visual_match_pct": round(res.raw_visual_match_pct, 2),
                    "scene_match_pct": round(res.scene_match_pct, 2),
                    "hud_match_pct": round(res.hud_match_pct, 2),
                    "comparable_coverage_pct": round(res.comparable_coverage_pct, 2),
                    "shift_compensated_match_pct": (
                        round(res.shift_compensated_match_pct, 2)
                        if res.shift_compensated_match_pct is not None
                        else None
                    ),
                    "shift_best_dx": res.shift_best_dx,
                    "frame_verdict": res.frame_verdict,
                    "match_pct": round(res.comparable_visual_match_pct, 2),
                    "summary_text": summary_txt,
                },
            )
            entry["signature_id"] = sig_id
            entry["observed_value"] = round(float(res.tile_max_rmse), 4)
            entry["default_threshold"] = round(float(obs_thr), 4)
            entry["effective_status"] = eff

            if diff_p.is_file():
                from vibqa.sandbox import file_sha256

                diff_sha = file_sha256(diff_p)
                entry["diff_sha256"] = diff_sha
                has_diff_art = any(
                    a.get("sha256") == diff_sha for a in cand.get("artifacts", [])
                )
                if persist_observations or not has_diff_art:
                    db.add_artifact(
                        run_id=candidate_run_id,
                        kind="diff_png",
                        frame=fr,
                        rel_path=str(diff_p.relative_to(cfg.artifacts_root)),
                        sha256=diff_sha,
                    )
        shot_comparisons.append(entry)

    if sheet_inputs and persist_observations:
        sheet_p = cfg.archive_dir / f"cmp_{baseline_run_id}_{candidate_run_id}_sheet.png"
        build_archive_sheet(sheet_inputs, sheet_p)

    # Track 2A: Continuous Semantic Game-State Track
    t_mode = str(cand_summary.get("timing_mode") or "")
    is_unpaused_60hz = t_mode == "unpaused_60hz" or t_mode.startswith("shim_virtual_")
    harness_frame_sec = 1.0 / 60.0
    if not is_unpaused_60hz and base["engine_kind"] == "retail":
        fp_ver = base.get("summary", {}).get("oracle_fingerprint", {}).get("version", 0)
        if fp_ver >= 2:
            harness_frame_sec = 0.016

    ref_state = _load_run_state(cfg, base, harness_frame_sec=harness_frame_sec)
    cand_state = _load_run_state(cfg, cand, harness_frame_sec=harness_frame_sec)
    state_cmp = compare_state_tracks(ref_state, cand_state, align_unpaused=is_unpaused_60hz)
    state_track_pct: float | None = None
    state_discrete_failures = 0

    if state_cmp.get("comparable"):
        m_st = state_cmp["metrics"]
        cell_ok = int(m_st["cell_mismatches"]) == 0
        mode_ok = int(m_st["mode_mismatches"]) == 0
        state_discrete_failures = (0 if cell_ok else 1) + (0 if mode_ok else 1)
        pos_sc = _banded_score(float(m_st["max_pos_drift"]), 0.5, 5.0)
        yaw_deg = math.degrees(float(m_st["max_yaw_drift"] or 0.0))
        yaw_sc = _banded_score(yaw_deg, 0.6, 5.0)
        comp_scores = [1.0 if cell_ok else 0.0, 1.0 if mode_ok else 0.0, pos_sc, yaw_sc]
        if any(s.extra.get("has_pitch", True) for s in cand_state):
            pitch_deg = math.degrees(float(m_st["max_pitch_drift"] or 0.0))
            comp_scores.append(_banded_score(pitch_deg, 0.6, 5.0))
        state_track_pct = round(100.0 * sum(comp_scores) / len(comp_scores), 2)
        state_cmp["track_match_pct"] = state_track_pct
        state_cmp["discrete_failures"] = state_discrete_failures

        _emit_obs(
            layer="state",
            metric="track_parity",
            region_key="continuous",
            observed_value=round(100.0 - state_track_pct, 4),
            default_threshold=0.5 if state_discrete_failures == 0 else -1.0,
            detail={
                "match_pct": state_track_pct,
                "shared_samples": state_cmp["shared_samples"],
                "cell_mismatches": m_st["cell_mismatches"],
                "mode_mismatches": m_st["mode_mismatches"],
                "max_pos_drift": m_st["max_pos_drift"],
                "max_yaw_drift_deg": round(yaw_deg, 2),
                "summary_text": (
                    f"{state_track_pct:.1f}% across {state_cmp['shared_samples']} samples "
                    f"(pos Δ={m_st['max_pos_drift']:.2f}u · yaw Δ={yaw_deg:.2f}° · "
                    f"{m_st['cell_mismatches']} cell / {m_st['mode_mismatches']} mode diffs)"
                ),
            },
        )

    for finding in state_cmp.get("findings", []):
        _emit_obs(
            layer=str(finding["layer"]),
            metric=str(finding["metric"]),
            region_key=str(finding["region_key"]),
            observed_value=float(finding["value"]),
            default_threshold=float(finding["threshold"]),
            detail={"summary_text": f"{finding['metric']}={finding['value']} (thr {finding['threshold']})"},
        )

    # Track 2B: End-of-Run & Situational .ess Save-State Diffs
    base_saves = _save_artifacts_by_checkpoint(cfg, base)
    cand_saves = _save_artifacts_by_checkpoint(cfg, cand)
    seed_cand = cfg.sandbox_config_dir / "Saves" / "weye.ess"
    seed_path = seed_cand if seed_cand.is_file() else None
    save_comparisons: list[dict[str, Any]] = []
    save_discrete_failures = 0

    def _cp_sort_key(k: str) -> tuple[int, int, str]:
        if k == "qa_start":
            return (0, 0, k)
        if k == "qa_end":
            return (2, 10**9, k)
        b_fr = base_saves.get(k, (None, {}))[1].get("frame")
        c_fr = cand_saves.get(k, (None, {}))[1].get("frame")
        fr_val = int(b_fr) if b_fr is not None else (int(c_fr) if c_fr is not None else 10**8)
        return (1, fr_val, k)

    all_checkpoints = sorted(set(base_saves) | set(cand_saves), key=_cp_sort_key)
    for cp_name in all_checkpoints:
        b_item = base_saves.get(cp_name)
        c_item = cand_saves.get(cp_name)
        if b_item and c_item:
            scmp = compare_ess_files(b_item[0], c_item[0], checkpoint=cp_name, seed_path=seed_path)
            save_comparisons.append(scmp)
            save_discrete_failures += int(scmp.get("discrete_failures", 0))
            gl = scmp.get("globals_summary") or {}
            rc = scmp.get("records_summary") or {}
            ds = scmp.get("delta_summary") or {}
            dyn_cnt = rc.get("dynamic_ref_count") or {}
            sky_w = scmp.get("sky_weather") or {}
            sky_status = sky_w.get("status")
            lvlc_exempt = bool(dyn_cnt.get("lvlc_stochastic_exempt"))
            extra_notes: list[str] = []
            if lvlc_exempt:
                r_l = dyn_cnt.get("ref_lvlc_acre", 0)
                c_l = dyn_cnt.get("cand_lvlc_acre", 0)
                extra_notes.append(f"LVLC {r_l}v{c_l} exempt (tol={dyn_cnt.get('lvlc_tolerance')})")
            if sky_status == "stochastic_coc_weather":
                r_cw = (sky_w.get("ref") or {}).get("cur_weather", "")
                c_cw = (sky_w.get("cand") or {}).get("cur_weather", "")
                extra_notes.append(f"stochastic coc weather ({r_cw} vs {c_cw})")
            elif sky_status == "weather_mismatch":
                extra_notes.append("sky_weather mismatch")
            delta_pct = ds.get("delta_match_pct")
            delta_mut = ds.get("total_mutated")
            _emit_obs(
                layer="save",
                metric="ess_parity",
                region_key=cp_name,
                observed_value=round(100.0 - float(scmp["save_match_pct"]), 4),
                default_threshold=0.5 if scmp.get("discrete_failures", 0) == 0 else -1.0,
                detail={
                    "checkpoint": cp_name,
                    "match_pct": scmp["save_match_pct"],
                    "delta_match_pct": delta_pct,
                    "delta_mutated_count": delta_mut,
                    "discrete_failures": scmp.get("discrete_failures", 0),
                    "globals_matched": f"{gl.get('matched', 0)}/{gl.get('total', 0)}",
                    "records_matched": f"{rc.get('matched', 0)}/{rc.get('total', 0)}",
                    "lvlc_stochastic_exempt": lvlc_exempt,
                    "sky_weather_status": sky_status,
                    "summary_text": (
                        f"Save '{cp_name}': {scmp['save_match_pct']:.1f}% "
                        + (f"(Delta {delta_pct:.1f}%/{delta_mut} mut) · " if delta_pct is not None else "")
                        + f"({gl.get('matched', 0)}/{gl.get('total', 0)} globals · "
                        f"{rc.get('matched', 0)}/{rc.get('total', 0)} records · "
                        f"{scmp.get('discrete_failures', 0)} discrete fail)"
                        + (f" · [{'; '.join(extra_notes)}]" if extra_notes else "")
                    ),
                },
            )
        else:
            save_discrete_failures += 1
            miss_side = "viblivion" if c_item is None else "Retail"
            save_comparisons.append(
                {
                    "checkpoint": cp_name,
                    "comparable": False,
                    "reason": f"missing_in_{miss_side.lower()}",
                    "save_match_pct": 0.0,
                    "discrete_failures": 1,
                    "core_checks": [],
                    "globals_summary": {"matched": 0, "total": 0, "diffs": []},
                    "records_summary": {},
                    "excluded_metadata": EXCLUDED_ESS_METADATA,
                }
            )
            _emit_obs(
                layer="save",
                metric="ess_parity",
                region_key=cp_name,
                observed_value=100.0,
                default_threshold=0.0,
                detail={
                    "checkpoint": cp_name,
                    "match_pct": 0.0,
                    "summary_text": f"Missing {cp_name}.ess in {miss_side}",
                },
            )

    save_track_pct: float | None = (
        round(sum(float(s["save_match_pct"]) for s in save_comparisons) / len(save_comparisons), 2)
        if save_comparisons
        else None
    )

    if state_track_pct is not None and save_track_pct is not None:
        state_memory_pct: float | None = round(0.40 * state_track_pct + 0.60 * save_track_pct, 2)
    elif state_track_pct is not None:
        state_memory_pct = state_track_pct
    elif save_track_pct is not None:
        state_memory_pct = save_track_pct
    else:
        state_memory_pct = None

    # Track 3: Audio & Config Parity
    base_arts = _artifact_by_kind(cfg, base)
    cand_arts = _artifact_by_kind(cfg, cand)
    renderer_cmp = compare_renderer_info(
        base_arts.get("renderer_info"), cand_arts.get("renderer_info")
    )
    audio_cmp = parse_harness_audio_and_stats(cand_arts.get("harness_log"))

    if renderer_cmp["comparable"]:
        ri_matched = renderer_cmp["matched_keys"]
        ri_total = renderer_cmp["total_keys"]
        _emit_obs(
            layer="config",
            metric="renderer_info",
            region_key="global",
            observed_value=float(len(renderer_cmp["diffs"])),
            default_threshold=0.0,
            detail={
                "match_pct": renderer_cmp["match_pct"],
                "summary_text": f"RendererInfo {ri_matched}/{ri_total} capabilities match",
            },
        )
    if audio_cmp["available"]:
        cnt = audio_cmp["counters"]
        _emit_obs(
            layer="audio",
            metric="audio_health",
            region_key="global",
            observed_value=float(audio_cmp["error_count"]),
            default_threshold=0.0,
            detail={
                "match_pct": audio_cmp["match_pct"],
                "counters": cnt,
                "summary_text": (
                    f"Audio {audio_cmp['error_count']} failures "
                    f"(created={cnt.get('created', 0)}, played={cnt.get('played', 0)}, "
                    f"music={cnt.get('music', 0)})"
                ),
            },
        )

    ac_parts = [
        p for p in (renderer_cmp.get("match_pct"), audio_cmp.get("match_pct")) if p is not None
    ]
    audio_config_pct: float | None = (
        round(sum(float(p) for p in ac_parts) / len(ac_parts), 2) if ac_parts else None
    )

    # Track 4: Stability & RHI
    stability_cmp = evaluate_stability_and_rhi(
        base, cand, cand_arts.get("rhi_log"), cand_arts.get("vk_validation")
    )
    stability_rhi_pct = float(stability_cmp["match_pct"])
    st_total = len(stability_cmp["checks"])
    st_passed = st_total - int(stability_cmp["failed_count"])
    _emit_obs(
        layer="stability",
        metric="process_rhi",
        region_key="global",
        observed_value=float(stability_cmp["failed_count"]),
        default_threshold=0.0,
        detail={
            "match_pct": stability_rhi_pct,
            "summary_text": f"Stability & RHI {stability_rhi_pct:.0f}% ({st_passed}/{st_total} passed)",
        },
    )

    # Headline Rollup & Hard Gates
    visual_pct: float | None = (
        round(sum(visual_scores) / len(visual_scores), 2) if visual_scores else None
    )
    visual_raw_pct: float | None = (
        round(sum(visual_raw_scores) / len(visual_raw_scores), 2) if visual_raw_scores else None
    )
    scene_pct: float | None = (
        round(sum(scene_scores) / len(scene_scores), 2) if scene_scores else None
    )
    hud_pct: float | None = (
        round(sum(hud_scores) / len(hud_scores), 2) if hud_scores else None
    )
    worst_visual_pct: float | None = round(min(visual_scores), 2) if visual_scores else None
    coverage_pct: float | None = (
        round(sum(coverage_scores) / len(coverage_scores), 2) if coverage_scores else None
    )

    weighted_terms = [
        (0.50, visual_pct),
        (0.35, state_memory_pct),
        (0.15, audio_config_pct),
    ]
    active_terms = [(w, v) for w, v in weighted_terms if v is not None]
    if active_terms:
        w_sum = sum(w for w, _ in active_terms)
        headline_pct = round(sum(w * float(v) for w, v in active_terms) / w_sum, 2)
    else:
        headline_pct = stability_rhi_pct

    hard_gate_reasons: list[str] = []
    if stability_cmp["failed_count"] > 0:
        hard_gate_reasons.append(
            f"Stability/RHI gate failed ({stability_cmp['failed_count']} check(s))"
        )
    if state_discrete_failures > 0:
        hard_gate_reasons.append(
            f"Discrete game-state mismatch ({state_discrete_failures} invariant(s))"
        )
    if save_discrete_failures > 0:
        hard_gate_reasons.append(
            f"Save-state (.ess) discrete failure ({save_discrete_failures} invariant(s))"
        )
    if int(audio_cmp.get("error_count") or 0) > 0:
        hard_gate_reasons.append(f"Audio failure ({audio_cmp['error_count']} error(s))")
    if len(renderer_cmp.get("diffs") or []) > 0:
        hard_gate_reasons.append(
            f"RendererInfo capability mismatch ({len(renderer_cmp['diffs'])} key(s))"
        )

    hard_gate_failed = len(hard_gate_reasons) > 0
    if hard_gate_failed:
        verdict_label = "STATE/SYSTEM FAILURE"
    elif (
        headline_pct >= 98.0
        and verdict_counts["VISUAL_REGRESSION"] == 0
        and verdict_counts["LOCALIZED_DIFF"] == 0
        and verdict_counts["TIMING_DRIFT"] == 0
    ):
        verdict_label = "CLEAN_MATCH"
    elif headline_pct >= 92.0 and verdict_counts["VISUAL_REGRESSION"] == 0:
        verdict_label = "NEAR_MATCH"
    elif headline_pct >= 80.0:
        verdict_label = "PARTIAL_MATCH"
    else:
        verdict_label = "DIVERGED"

    state_status = (
        "PASS"
        if (state_track_pct is not None and state_track_pct >= 99.5 and state_discrete_failures == 0)
        else (
            "FAIL"
            if state_discrete_failures
            else ("WARN" if state_track_pct is not None else "UNAVAILABLE")
        )
    )
    save_status = (
        "PASS"
        if (save_track_pct is not None and save_discrete_failures == 0 and save_track_pct >= 99.5)
        else ("FAIL" if save_discrete_failures else ("CHECKED" if save_comparisons else "NOT CAPTURED"))
    )
    ri_status = (
        "PASS"
        if renderer_cmp.get("comparable") and not renderer_cmp.get("diffs")
        else ("FAIL" if renderer_cmp.get("diffs") else "UNAVAILABLE")
    )
    au_status = (
        "PASS"
        if audio_cmp.get("available") and audio_cmp["error_count"] == 0
        else ("FAIL" if audio_cmp.get("error_count") else "UNAVAILABLE")
    )
    vis_detail = (
        f"{len(visual_scores)} shots · Scene {scene_pct:.1f}% · "
        f"HUD {hud_pct:.1f}% · Worst {worst_visual_pct:.1f}%"
        if visual_pct is not None
        else "No paired screenshots"
    )
    state_detail = (
        f"{state_cmp['shared_samples']} aligned checkpoints · Cell/Mode/Pos/Yaw"
        if state_cmp.get("comparable")
        else "No aligned telemetry"
    )
    delta_vals = [
        float(s["delta_summary"]["delta_match_pct"])
        for s in save_comparisons
        if isinstance(s.get("delta_summary"), dict)
        and s["delta_summary"].get("delta_match_pct") is not None
    ]
    delta_suffix = f" · Delta {sum(delta_vals) / len(delta_vals):.1f}%" if delta_vals else ""
    save_detail = (
        f"{len(save_comparisons)} checkpoint(s): "
        f"{', '.join(s['checkpoint'] for s in save_comparisons)}"
        f"{delta_suffix}"
        if save_comparisons
        else "Legacy runs prior to save capture"
    )
    ri_detail = (
        f"{renderer_cmp['matched_keys']}/{renderer_cmp['total_keys']} shader/render caps match"
        if renderer_cmp.get("comparable")
        else "Missing RendererInfo.txt"
    )
    au_detail = (
        f"{audio_cmp['counters'].get('played', 0)} played · 0 failures"
        if audio_cmp.get("available")
        else "No audio counters"
    )
    sr_detail = f"{st_passed}/{st_total} passed · {stability_cmp['rhi_error_count']} RHI errors"

    what_was_compared = [
        {
            "id": "visual",
            "label": "Visual Frame Parity",
            "status": "CHECKED" if visual_pct is not None else "MISSING",
            "pct": visual_pct,
            "detail": vis_detail,
        },
        {
            "id": "state_track",
            "label": "Moment-by-Moment Game State",
            "status": state_status,
            "pct": state_track_pct,
            "detail": state_detail,
        },
        {
            "id": "save_ess",
            "label": "Save-State (.ess) Memory Diff",
            "status": save_status,
            "pct": save_track_pct,
            "detail": save_detail,
        },
        {
            "id": "renderer_info",
            "label": "RendererInfo Capabilities",
            "status": ri_status,
            "pct": renderer_cmp.get("match_pct"),
            "detail": ri_detail,
        },
        {
            "id": "audio_health",
            "label": "Audio Subsystem Health",
            "status": au_status,
            "pct": audio_cmp.get("match_pct"),
            "detail": au_detail,
        },
        {
            "id": "stability_rhi",
            "label": "Process Stability & Vulkan RHI",
            "status": "PASS" if stability_cmp["hard_gate_ok"] else "FAIL",
            "pct": stability_rhi_pct,
            "detail": sr_detail,
        },
    ]

    excluded_non_comparable = {
        "structural": list_structural_exclusions(manifest, profile=parity_profile),
        "visual_exemptions": all_applied_exemptions,
        "comparable_coverage_pct": coverage_pct,
    }

    scorecard: dict[str, Any] = {
        "headline_pct": headline_pct,
        "verdict_label": verdict_label,
        "hard_gate_failed": hard_gate_failed,
        "hard_gate_reasons": hard_gate_reasons,
        "parity_profile": parity_profile,
        "comparable_coverage_pct": coverage_pct,
        "verdict_counts": verdict_counts,
        "save_count": len(save_comparisons),
        "tracks": {
            "visual": {
                "pct": visual_pct,
                "raw_pct": visual_raw_pct,
                "scene_pct": scene_pct,
                "hud_pct": hud_pct,
                "worst_pct": worst_visual_pct,
                "shots": len(visual_scores),
                "shift_pct": round(sum(shift_scores) / len(shift_scores), 2) if shift_scores else None,
            },
            "state_memory": {
                "pct": state_memory_pct,
                "track_pct": state_track_pct,
                "save_pct": save_track_pct,
                "shared_samples": int(state_cmp.get("shared_samples") or 0),
                "save_checkpoints": len(save_comparisons),
                "discrete_failures": state_discrete_failures + save_discrete_failures,
            },
            "audio_config": {
                "pct": audio_config_pct,
                "renderer_pct": renderer_cmp.get("match_pct"),
                "audio_pct": audio_cmp.get("match_pct"),
                "audio_errors": int(audio_cmp.get("error_count") or 0),
                "renderer_diffs": len(renderer_cmp.get("diffs") or []),
            },
            "stability_rhi": {
                "pct": stability_rhi_pct,
                "hard_gate_ok": bool(stability_cmp["hard_gate_ok"]),
                "rhi_errors": int(stability_cmp["rhi_error_count"]),
                "vk_errors": int(stability_cmp["vk_error_count"]),
            },
        },
    }

    if persist_observations:
        db.upsert_comparison_summary(
            baseline_run_id=baseline_run_id,
            candidate_run_id=candidate_run_id,
            scenario_name=scenario_name,
            scorecard=scorecard,
        )

    report_out = {
        "baseline_run": base,
        "candidate_run": cand,
        "is_cross_engine": is_cross_engine,
        "shots": shot_comparisons,
        "state_comparison": state_cmp,
        "save_comparisons": save_comparisons,
        "subsystem_checks": {
            "renderer_info": renderer_cmp,
            "audio_and_stats": audio_cmp,
            "stability_rhi": stability_cmp,
        },
        "scorecard": scorecard,
        "what_was_compared": what_was_compared,
        "excluded_non_comparable": excluded_non_comparable,
        "observations": observations,
    }
    if persist_observations:
        refreshed_cand = db.get_run(candidate_run_id) or cand
        report_out["candidate_run"] = refreshed_cand
        cache_key = compute_compare_cache_key(cfg, base, refreshed_cand)
        _write_report_cache(
            _report_cache_path(cfg, baseline_run_id, candidate_run_id),
            cache_key,
            report_out,
        )
    return report_out
