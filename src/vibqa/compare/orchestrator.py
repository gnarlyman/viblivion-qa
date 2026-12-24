"""Run-to-run differential orchestrator uniting all parity tracks."""

from __future__ import annotations

import copy
import json
import math
from datetime import UTC, datetime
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
    parse_shim_state_jsonl,
    parse_viblivion_harness_log,
    parse_viblivion_state_jsonl,
)
from vibqa.compare.subsystem_diff import (
    compare_console_assertions,
    compare_player_stats,
    compare_renderer_info,
    evaluate_stability_and_rhi,
    parse_harness_audio_and_stats,
)
from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.probe_effects import (
    barter_measured,
    book_measured,
    book_start,
    combat_measured,
    journal_measured,
    keyed_measured,
    level_measured,
    reward_measured,
    training_measured,
)
from vibqa.probes import PREFIX as _PROBE_SCENARIO_PREFIX
from vibqa.scenarios import load_scenario_index

# 6: state compare skips cell-edge pairs (CELL_EDGE_KEYS, H-31).
# 7: a save only Retail is missing is listed but not scored (H-36).
# 8: HUD pixel gate checks only opaque HUD template pixels (H-77).
# 9: no state track when neither run reached the world (main-menu-only scenarios, H-153).
# 10: compare fixed 60 Hz Retail and shim state at the same Present boundary (H-225).
COMPARE_REPORT_CACHE_VERSION = 10


_PROBE_POLICY_VERSION = 5


def _probe_gate(
    baseline: Any, candidate: Any, *, expected_kind: str | None = None,
) -> tuple[dict[str, Any], list[str]]:
    reasons: list[str] = []
    specs: list[dict[str, Any]] = []
    book_starts = set()
    for side, evidence in (("baseline", baseline), ("candidate", candidate)):
        if evidence is None:
            reasons.append(f"Probe {side} evidence is missing")
            continue
        if (
            not isinstance(evidence, dict)
            or not isinstance(evidence.get("spec"), dict)
            or not isinstance(evidence.get("passed"), bool)
            or not isinstance(evidence.get("reason"), str)
        ):
            reasons.append(f"Probe {side} evidence is invalid")
            continue
        specs.append(evidence["spec"])
        kind = evidence["spec"].get("kind")
        if expected_kind is not None and kind != expected_kind:
            reasons.append(f"Probe {side} evidence is for the wrong interaction kind")
        elif kind == "combat" and not combat_measured(evidence):
            reasons.append(f"Probe {side} lacks consistent combat evidence")
        elif kind == "level_up" and evidence["passed"] and not level_measured(evidence):
            reasons.append(f"Probe {side} lacks consistent level-up evidence")
        elif kind == "greeting_reward" and evidence["passed"] and not reward_measured(evidence):
            reasons.append(f"Probe {side} lacks consistent greeting evidence")
        elif kind == "keyed_door" and evidence["passed"] and not keyed_measured(evidence):
            reasons.append(f"Probe {side} lacks consistent keyed door evidence")
        elif kind == "training" and evidence["passed"] and not training_measured(evidence):
            reasons.append(f"Probe {side} lacks consistent training evidence")
        elif kind == "barter" and evidence["passed"] and not barter_measured(evidence):
            reasons.append(f"Probe {side} lacks consistent barter evidence")
        elif kind == "journal_update" and evidence["passed"] and not journal_measured(evidence):
            reasons.append(f"Probe {side} lacks consistent journal update evidence")
        elif kind == "skill_book" and evidence["passed"]:
            if book_measured(evidence):
                book_starts.add(book_start(evidence))
            else:
                reasons.append(f"Probe {side} lacks consistent skill book evidence")
        elif evidence["passed"] is False:
            reasons.append(f"Probe {side} failed: {evidence['reason']}")

    if len(specs) == 2 and specs[0] != specs[1]:
        reasons.append("Probe baseline and candidate specifications differ")
    elif len(book_starts) > 1:
        reasons.append("Probe baseline and candidate disagree on the skill book checkpoint")

    passed = not reasons
    status = "verified" if passed else "unverified"
    # Delivered attacks do not prove contact. A measured survival can invalidate
    # the fixed replay without establishing that either engine malfunctioned.
    if (
        not passed
        and len(specs) == 2
        and specs[0] == specs[1]
        and expected_kind in (None, "combat")
        and specs[0].get("control") is False
        and combat_measured(baseline)
        and combat_measured(candidate)
    ):
        status = "replay_variation" if baseline["dead_after"] != candidate["dead_after"] else "unreproduced"
        reasons = []
    return {"baseline": baseline, "candidate": candidate, "passed": passed, "status": status}, reasons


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
    if "shim_state_jsonl" in by_kind:
        samples = parse_shim_state_jsonl(by_kind["shim_state_jsonl"])
        if samples:
            return samples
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


def _main_menu_only_without_world(
    cfg: AppConfig, scenario_name: str, base: dict[str, Any], cand: dict[str, Any]
) -> bool:
    """True for a `main_menu_only` scenario (index.json) when neither run entered the world (H-153)."""
    if any(r.get("world_entered_frame") is not None for r in (base, cand)):
        return False
    entry = next(
        (e for e in load_scenario_index(cfg.scenarios_dir) if e.get("name") == scenario_name), None
    )
    return bool(entry and entry.get("main_menu_only"))


def _file_sig(path: Path) -> list[int] | None:
    try:
        st = path.stat()
        return [st.st_mtime_ns, st.st_size]
    except OSError:
        return None


def compute_compare_cache_key(
    cfg: AppConfig,
    base: dict[str, Any],
    cand: dict[str, Any],
) -> dict[str, Any]:
    """Use JSON-native lists so a saved report's key still matches after reading it back."""
    ex_path = cfg.scenarios_dir / "exemptions.json"
    seed_path = cfg.sandbox_config_dir / "Saves" / "weye.ess"
    key: dict[str, Any] = {
        "v": COMPARE_REPORT_CACHE_VERSION,
        "base": {
            "id": int(base["id"]),
            "status": base.get("status"),
            "frames_run": base.get("frames_run"),
            "finished_at": base.get("finished_at"),
            "artifacts": [
                [a.get("id"), a.get("kind"), a.get("frame"), a.get("sha256")]
                for a in base.get("artifacts", [])
            ],
        },
        "cand": {
            "id": int(cand["id"]),
            "status": cand.get("status"),
            "frames_run": cand.get("frames_run"),
            "finished_at": cand.get("finished_at"),
            "artifacts": [
                [a.get("id"), a.get("kind"), a.get("frame"), a.get("sha256")]
                for a in cand.get("artifacts", [])
            ],
        },
        "exemptions_sig": _file_sig(ex_path),
        "seed_sig": _file_sig(seed_path),
    }
    if str(cand.get("scenario_name", "")).startswith(_PROBE_SCENARIO_PREFIX):
        key["probe"] = {
            "policy": _PROBE_POLICY_VERSION,
            "baseline": (base.get("summary") or {}).get("probe"),
            "candidate": (cand.get("summary") or {}).get("probe"),
        }
    return key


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


def _write_report_cache(
    path: Path, key: dict[str, Any], report: dict[str, Any], *, compared_at: str | None = None
) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(".json.tmp")
        payload = {
            "cache_key": key,
            "report": report,
            "compared_at": compared_at or datetime.now(UTC).isoformat(),
        }
        tmp.write_text(
            json.dumps(payload, separators=(",", ":")),
            encoding="utf-8",
        )
        tmp.replace(path)
    except OSError:
        pass


class ModMismatchError(ValueError):
    """Raised when comparing a Retail and a viblivion run that used different mod files."""


class WeatherSyncMismatchError(ValueError):
    """Raised when comparing or pairing runs with mismatched weather_sync settings."""


def validate_weather_sync_match(
    base: dict[str, Any],
    cand: dict[str, Any],
    *,
    allow_mismatch: bool = False,
) -> None:
    """Enforce matching weather_sync between paired runs unless explicitly overridden."""
    base_ws = bool((base.get("summary") or {}).get("weather_sync", False))
    cand_ws = bool((cand.get("summary") or {}).get("weather_sync", False))
    if base_ws != cand_ws and not allow_mismatch:
        raise WeatherSyncMismatchError(
            f"weather_sync mismatch between {base.get('engine_kind', 'baseline')} run #{base.get('id')} "
            f"(weather_sync={base_ws}) and {cand.get('engine_kind', 'candidate')} run #{cand.get('id')} "
            f"(weather_sync={cand_ws}). weather_sync shifts shot frame numbers, causing unpaired/black "
            f"frames. Re-run with matching weather_sync or pass allow_weather_sync_mismatch=True "
            f"(--allow-weather-sync-mismatch / ?allow_weather_sync_mismatch=1) to override."
        )


def validate_mod_match(base: dict[str, Any], cand: dict[str, Any]) -> None:
    """Refuse a Retail reference that was captured with other mod files than the viblivion run (H-514).

    Two viblivion runs may differ: comparing mod versions is a valid test. Runs from before the files were
    recorded cannot be checked.
    """
    if {base.get("engine_kind"), cand.get("engine_kind")} != {"retail", "viblivion"}:
        return
    ours, theirs = (_recorded_mods(run) for run in (base, cand))
    if ours and theirs and ours != theirs:
        raise ModMismatchError(
            f"Runs #{base.get('id')} and #{cand.get('id')} used different mod files ({ours} vs {theirs}). "
            "Capture both again with the current mods."
        )


def _recorded_mods(run: dict[str, Any]) -> dict[str, Any]:
    summary = run.get("summary") or {}
    return summary.get("mod_inputs") or (summary.get("capture_inputs") or {}).get("mod_inputs") or {}


def get_cached_or_compare_runs(
    cfg: AppConfig,
    db: Database,
    baseline_run_id: int,
    candidate_run_id: int,
    *,
    force_recompute: bool = False,
    persist_observations: bool = False,
    allow_weather_sync_mismatch: bool = False,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Load cached comparison report if inputs match, else compute and cache it."""
    base = db.get_run(baseline_run_id)
    cand = db.get_run(candidate_run_id)
    if base is None:
        raise KeyError(f"Baseline run not found: {baseline_run_id}")
    if cand is None:
        raise KeyError(f"Candidate run not found: {candidate_run_id}")
    validate_weather_sync_match(base, cand, allow_mismatch=allow_weather_sync_mismatch)
    validate_mod_match(base, cand)

    key = compute_compare_cache_key(cfg, base, cand)
    cache_path = _report_cache_path(cfg, baseline_run_id, candidate_run_id)
    compared_at = None
    if not force_recompute and not persist_observations and cache_path.is_file():
        try:
            payload = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(payload, dict) and isinstance(payload.get("report"), dict):
                if payload.get("cache_key") == key:
                    return refresh_report_classifications(db, payload["report"]), key
                # Reading an old pair may refresh its cache. Keep its place in Compare history.
                compared_at = payload.get("compared_at") or datetime.fromtimestamp(
                    cache_path.stat().st_mtime, UTC
                ).isoformat()
        except (OSError, ValueError, TypeError):
            pass

    report = compare_runs(
        cfg,
        db,
        baseline_run_id,
        candidate_run_id,
        persist_observations=persist_observations,
        allow_weather_sync_mismatch=allow_weather_sync_mismatch,
    )
    refreshed_base = db.get_run(baseline_run_id) or base
    refreshed_cand = db.get_run(candidate_run_id) or cand
    report["baseline_run"] = refreshed_base
    report["candidate_run"] = refreshed_cand
    fresh_key = compute_compare_cache_key(cfg, refreshed_base, refreshed_cand)
    _write_report_cache(cache_path, fresh_key, report, compared_at=compared_at)
    return refresh_report_classifications(db, report), fresh_key


def compare_runs(
    cfg: AppConfig,
    db: Database,
    baseline_run_id: int,
    candidate_run_id: int,
    *,
    persist_observations: bool = True,
    allow_weather_sync_mismatch: bool = False,
) -> dict[str, Any]:
    """Compare two runs across Visual, State & Save-Memory, Audio/Config, and Stability/RHI."""
    base = db.get_run(baseline_run_id)
    cand = db.get_run(candidate_run_id)
    if base is None:
        raise KeyError(f"Baseline run not found: {baseline_run_id}")
    if cand is None:
        raise KeyError(f"Candidate run not found: {candidate_run_id}")
    validate_weather_sync_match(base, cand, allow_mismatch=allow_weather_sync_mismatch)
    validate_mod_match(base, cand)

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
    hud_pixel_gate_checked_shots = 0
    hud_pixel_gate_failed_shots = 0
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
            if res.hud_pixel_gate_passed is not None:
                hud_pixel_gate_checked_shots += 1
                if not res.hud_pixel_gate_passed:
                    hud_pixel_gate_failed_shots += 1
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
                    "color_bias_rgb": (
                        [round(float(c), 4) for c in res.color_bias_rgb]
                        if res.color_bias_rgb is not None
                        else None
                    ),
                    "photometric_gain": (
                        round(float(res.photometric_gain), 6)
                        if res.photometric_gain is not None
                        else None
                    ),
                    "photometric_offset": (
                        round(float(res.photometric_offset), 4)
                        if res.photometric_offset is not None
                        else None
                    ),
                    "photometric_gamma_ratio": (
                        round(float(res.photometric_gamma_ratio), 6)
                        if res.photometric_gamma_ratio is not None
                        else None
                    ),
                    "photometric_compensated_match_pct": (
                        round(float(res.photometric_compensated_match_pct), 2)
                        if res.photometric_compensated_match_pct is not None
                        else None
                    ),
                    "edge_iou": round(float(res.edge_iou), 6) if res.edge_iou is not None else None,
                    "hud_max_abs_diff": (
                        int(res.hud_max_abs_diff) if res.hud_max_abs_diff is not None else None
                    ),
                    "hud_pixel_gate_passed": res.hud_pixel_gate_passed,
                    "hud_gate_mode": res.hud_gate_mode,
                    "hud_gate_pixels": res.hud_gate_pixels,
                    "hud_gate_max_abs_diff": res.hud_gate_max_abs_diff,
                    "region_scores": res.region_scores,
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
    base_summary = base.get("summary") or {}
    base_is_shim = (
        base.get("engine_kind") == "viblivion"
        and str(base_summary.get("harness_mode") or "") == "shim"
    )
    cand_is_shim = (
        cand.get("engine_kind") == "viblivion"
        and str(cand_summary.get("harness_mode") or "") == "shim"
    )
    ref_fps = float(base_summary.get("shim_fps") or 60.0) if base_is_shim else 60.0
    cand_fps = float(cand_summary.get("shim_fps") or 60.0) if cand_is_shim else 60.0
    has_jitter = bool(base_summary.get("shim_jitter") or cand_summary.get("shim_jitter"))
    if _main_menu_only_without_world(cfg, scenario_name, base, cand):
        # H-153: a main-menu-only scenario has no player to track. Its only state rows are the
        # boot frames before the main menu, where the engines set the player's default position and
        # main-loop mode a few frames apart, which scored every such scenario 50% plus a hard gate.
        state_cmp = {
            "comparable": False,
            "reason": "neither_run_reached_world",
            "ref_count": len(ref_state),
            "cand_count": len(cand_state),
            "metrics": {},
            "matched_samples": [],
            "findings": [],
        }
    else:
        state_cmp = compare_state_tracks(
            ref_state,
            cand_state,
            align_unpaused=is_unpaused_60hz,
            ref_fps=ref_fps,
            cand_fps=cand_fps,
            align_time=(has_jitter or abs(ref_fps - cand_fps) > 1e-6),
        )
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
        # Pitch is scored only when both tracks carry it (Retail state.log before `f20` does not).
        if any(s.extra.get("has_pitch", True) for s in cand_state) and any(
            s.extra.get("has_pitch", True) for s in ref_state
        ):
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
    env_checkpoints: list[dict[str, Any]] = []
    any_weather_mismatch = False
    hour_deltas: list[float] = []
    tick_deltas: list[int] = []
    last_ref_weather: str | None = None
    last_cand_weather: str | None = None
    all_skill_usage_diffs: list[dict[str, Any]] = []
    all_skill_level_diffs: list[dict[str, Any]] = []
    all_attribute_bonus_diffs: list[dict[str, Any]] = []
    all_active_effect_diffs: list[dict[str, Any]] = []
    all_world_record_payload_diffs: list[dict[str, Any]] = []
    all_created_form_diffs: list[dict[str, Any]] = []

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
            env_raw = scmp.get("environment_drift")
            if isinstance(env_raw, dict):
                wm = bool(env_raw.get("weather_mismatch"))
                if wm:
                    any_weather_mismatch = True
                rw = env_raw.get("ref_weather")
                cw = env_raw.get("cand_weather")
                if rw is not None:
                    last_ref_weather = str(rw)
                if cw is not None:
                    last_cand_weather = str(cw)
                gh_raw = env_raw.get("game_hour_delta")
                gh_num = (
                    float(gh_raw)
                    if isinstance(gh_raw, (int, float))
                    and not isinstance(gh_raw, bool)
                    and math.isfinite(float(gh_raw))
                    else None
                )
                if gh_num is not None:
                    hour_deltas.append(gh_num)
                gt_raw = env_raw.get("game_ticks_delta_ms")
                gt_num = (
                    int(gt_raw)
                    if isinstance(gt_raw, (int, float)) and not isinstance(gt_raw, bool)
                    else None
                )
                if gt_num is not None:
                    tick_deltas.append(gt_num)
                env_checkpoints.append({"checkpoint": cp_name, **env_raw})
                hour_drift = gh_num is not None and abs(gh_num) > 0.02
                tick_drift = gt_num is not None and abs(gt_num) > 500
                drift_count = (1 if wm else 0) + (1 if hour_drift else 0) + (1 if tick_drift else 0)
                if drift_count > 0:
                    drift_parts: list[str] = []
                    if wm:
                        drift_parts.append(f"weather {rw} vs {cw}")
                    if hour_drift and gh_num is not None:
                        drift_parts.append(f"GameHour delta={gh_num:+.3f}")
                    if tick_drift and gt_num is not None:
                        drift_parts.append(f"ticks delta={gt_num:+d}ms")
                    _emit_obs(
                        layer="save",
                        metric="environment_drift",
                        region_key=cp_name,
                        observed_value=float(drift_count),
                        default_threshold=0.0,
                        detail={
                            "checkpoint": cp_name,
                            **env_raw,
                            "summary_text": f"Save '{cp_name}' drift: {', '.join(drift_parts)}",
                        },
                    )

            for diff_key, metric_name, bucket, label, emit_obs in (
                ("skill_usage_diffs", "skill_usage_diffs", all_skill_usage_diffs, "skill usage", True),
                ("skill_level_diffs", "skill_level_diffs", all_skill_level_diffs, "skill level", True),
                (
                    "attribute_bonus_diffs",
                    "attribute_bonus_diffs",
                    all_attribute_bonus_diffs,
                    "attribute bonus",
                    True,
                ),
                (
                    "active_effect_diffs",
                    "active_effect_diffs",
                    all_active_effect_diffs,
                    "active effect",
                    True,
                ),
                (
                    "world_record_payload_diffs",
                    "world_record_payload_diffs",
                    all_world_record_payload_diffs,
                    "world record payload",
                    False,
                ),
                ("created_form_diffs", "created_form_diffs", all_created_form_diffs, "created form", True),
            ):
                diffs_raw = scmp.get(diff_key)
                if isinstance(diffs_raw, list) and diffs_raw:
                    for item in diffs_raw:
                        if isinstance(item, dict):
                            bucket.append({"checkpoint": cp_name, **item})
                        else:
                            bucket.append({"checkpoint": cp_name, "value": item})
                    if emit_obs:
                        _emit_obs(
                            layer="save",
                            metric=metric_name,
                            region_key=cp_name,
                            observed_value=float(len(diffs_raw)),
                            default_threshold=0.0,
                            detail={
                                "checkpoint": cp_name,
                                "count": len(diffs_raw),
                                "diffs": diffs_raw[:20],
                                "summary_text": f"Save '{cp_name}': {len(diffs_raw)} {label} diff(s)",
                            },
                        )
        else:
            if is_cross_engine and c_item is not None:
                # Retail golden lacks a save viblivion made. Known Retail-harness defect (H-21: the
                # weather-sync injections trap Retail in a menu, "You cannot save right now"), so it
                # is listed but not scored: no hard gate, excluded from the save track (H-36).
                save_comparisons.append(
                    {
                        "checkpoint": cp_name,
                        "comparable": False,
                        "scored": False,
                        "reason": "missing_in_retail",
                        "save_match_pct": None,
                        "discrete_failures": 0,
                        "core_checks": [],
                        "globals_summary": {"matched": 0, "total": 0, "diffs": []},
                        "records_summary": {},
                        "excluded_metadata": EXCLUDED_ESS_METADATA,
                    }
                )
                continue
            save_discrete_failures += 1
            if is_cross_engine:
                miss_side = "viblivion" if c_item is None else "Retail"
            else:
                miss_side = "candidate" if c_item is None else "baseline"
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

    scored_saves = [s for s in save_comparisons if s.get("scored", True)]
    save_track_pct: float | None = (
        round(sum(float(s["save_match_pct"]) for s in scored_saves) / len(scored_saves), 2)
        if scored_saves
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
    base_hlog = base_arts.get("harness_log")
    cand_hlog = cand_arts.get("harness_log")
    audio_cmp = parse_harness_audio_and_stats(
        cand_hlog,
        scenario_name=scenario_name,
    )
    if base_hlog is not None and cand_hlog is not None:
        player_stats_diff: dict[str, Any] | None = compare_player_stats(base_hlog, cand_hlog)
        console_assertions_diff: dict[str, Any] | None = compare_console_assertions(
            base_hlog, cand_hlog
        )
    else:
        player_stats_diff = None
        console_assertions_diff = None
    console_errors: list[str] = [str(e) for e in (audio_cmp.get("console_errors") or [])]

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
    if console_errors:
        _emit_obs(
            layer="audio",
            metric="console_errors",
            region_key="global",
            observed_value=float(len(console_errors)),
            default_threshold=0.0,
            detail={
                "count": len(console_errors),
                "errors": console_errors[:20],
                "summary_text": f"{len(console_errors)} console error(s): {console_errors[0]}",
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
    probe: dict[str, Any] | None = None
    if scenario_name.startswith(_PROBE_SCENARIO_PREFIX):
        expected_kind = next(
            (k for k in (
                "skill_book", "level_up", "greeting_reward", "keyed_door", "journal_update", "training",
            )
             if scenario_name.startswith(f"{_PROBE_SCENARIO_PREFIX}{k}_")),
            None,
        )
        probe, probe_failures = _probe_gate(
            base_summary.get("probe"), cand_summary.get("probe"),
            expected_kind=expected_kind,
        )
        hard_gate_reasons.extend(probe_failures)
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
    elif probe and not probe["passed"]:
        verdict_label = "DIVERGED" if probe["status"] == "replay_variation" else "INCONCLUSIVE"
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
        else ("FAIL" if save_discrete_failures else ("CHECKED" if scored_saves else "NOT CAPTURED"))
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
                "hud_pixel_gate_checked_shots": hud_pixel_gate_checked_shots,
                "hud_pixel_gate_failed_shots": hud_pixel_gate_failed_shots,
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
    if probe is not None:
        scorecard["probe"] = probe

    if persist_observations:
        db.upsert_comparison_summary(
            baseline_run_id=baseline_run_id,
            candidate_run_id=candidate_run_id,
            scenario_name=scenario_name,
            scorecard=scorecard,
        )

    max_hour_delta = round(max(hour_deltas, key=abs), 5) if hour_deltas else None
    max_ticks_delta_ms = max(tick_deltas, key=abs) if tick_deltas else None
    environment_drift_summary: dict[str, Any] = {
        "weather_mismatch": any_weather_mismatch,
        "ref_weather": last_ref_weather,
        "cand_weather": last_cand_weather,
        "game_hour_delta": max_hour_delta,
        "game_ticks_delta_ms": max_ticks_delta_ms,
        "checkpoints": env_checkpoints,
        "skill_usage_diff_count": len(all_skill_usage_diffs),
        "skill_level_diff_count": len(all_skill_level_diffs),
        "attribute_bonus_diff_count": len(all_attribute_bonus_diffs),
        "active_effect_diff_count": len(all_active_effect_diffs),
        "world_record_payload_diff_count": len(all_world_record_payload_diffs),
        "created_form_diff_count": len(all_created_form_diffs),
        "skill_usage_diffs": all_skill_usage_diffs[:50],
        "skill_level_diffs": all_skill_level_diffs[:50],
        "attribute_bonus_diffs": all_attribute_bonus_diffs[:50],
        "active_effect_diffs": all_active_effect_diffs[:50],
        "world_record_payload_diffs": all_world_record_payload_diffs[:50],
        "created_form_diffs": all_created_form_diffs[:50],
    }

    report_out = {
        "baseline_run": base,
        "candidate_run": cand,
        "is_cross_engine": is_cross_engine,
        "shots": shot_comparisons,
        "state_comparison": state_cmp,
        "save_comparisons": save_comparisons,
        "environment_drift": environment_drift_summary,
        "console_errors": console_errors,
        "subsystem_checks": {
            "renderer_info": renderer_cmp,
            "audio_and_stats": audio_cmp,
            "player_stats_diff": player_stats_diff,
            "console_assertions_diff": console_assertions_diff,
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


_VERDICT_RANK: dict[str, int] = {
    "STATE/SYSTEM FAILURE": 0,
    "DIVERGED": 1,
    "PARTIAL_MATCH": 2,
    "LEGACY": 2,
    "NEAR_MATCH": 3,
    "CLEAN_MATCH": 4,
    "MATCH": 4,
    "EXACT_MATCH": 5,
}


def get_build_by_id(db: Database, build_id: int) -> dict[str, Any] | None:
    """Return a single build record from SQLite by primary key, or None."""
    with db.connect() as conn:
        row = conn.execute("SELECT * FROM builds WHERE id = ?", (int(build_id),)).fetchone()
    if row is None:
        return None
    return {
        "id": int(row["id"]),
        "engine_kind": str(row["engine_kind"]),
        "git_sha": str(row["git_sha"] or ""),
        "branch": str(row["branch"] or ""),
        "pr_number": row["pr_number"],
        "label": str(row["label"] or ""),
        "exe_path": str(row["exe_path"] or ""),
        "status": str(row["status"] or ""),
        "pe_audit": json.loads(row["pe_audit_json"] or "{}"),
        "meta": json.loads(row["meta_json"] or "{}"),
        "created_at": str(row["created_at"] or ""),
    }


def run_shim_dll_key(summary: dict[str, Any]) -> str:
    """H-152: the shim DLL sha a run recorded (default or custom DLL); "" for runs before H-109."""
    return str(summary.get("shim_dll_sha256") or "").lower()


def shim_variant_matches(
    summary: dict[str, Any],
    *,
    harness_mode: str | None,
    retail_clock: bool | None = False,
    shim_dll_sha: str | None = "",
    headless: bool | None = None,
    retail_clock_phase: int | None = 0,
    preworld_sync: str | None = "",
    drain_workers: bool | None = False,
    shim_jitter: str | None = "",
) -> bool:
    """H-109: does a viblivion run's shim DLL and game clock match the requested ones?

    `shim_dll_sha` is the sha256 of the DLL (default or `VIBQA_SHIM_DLL`; H-152), or "" to match only
    runs from before H-109, which recorded no sha and used the default DLL and the exact 1/60 s clock.
    `preworld_sync` is the H-121 shim spec (`h121_preworld_sync` in the run summary), "" when off: the
    same DLL runs with or without it, so the DLL sha alone does not tell the two apart.
    `drain_workers` is the H-170 worker drain (`drain_workers` in the run summary; absent = off), for the
    same reason: drained and undrained runs are never reused or paired for each other.
    `None` ignores the setting.
    """
    eff_mode = harness_mode if harness_mode is not None else str(summary.get("harness_mode") or "tier0")
    if eff_mode != "shim":
        return True
    if headless is not None and bool(summary.get("headless", False)) != headless:
        return False
    if retail_clock is not None and bool(summary.get("retail_clock", False)) != bool(retail_clock):
        return False
    if retail_clock and retail_clock_phase is not None:
        if int(summary.get("retail_clock_phase") or 0) != int(retail_clock_phase):
            return False
    if shim_dll_sha is not None:
        run_sha = run_shim_dll_key(summary)
        if run_sha.lower() != str(shim_dll_sha).lower():
            return False
    if preworld_sync is not None:
        if str(summary.get("h121_preworld_sync") or "") != str(preworld_sync or ""):
            return False
    if drain_workers is not None and bool(summary.get("drain_workers", False)) != bool(drain_workers):
        return False
    if shim_jitter is not None and str(summary.get("shim_jitter") or "") != str(shim_jitter or ""):
        return False
    return True


def _vib_run_matches_config(
    summary: dict[str, Any],
    *,
    harness_mode: str | None = "tier0",
    shim_fps: int | None = 60,
    parity_fps: int | None = 0,
    ini_ov_dict: dict[str, str] | None = None,
    weather_sync: bool | None = False,
    force_high_va: bool | None = False,
    load_pause: bool | None = False,
    guard_heap: int | None = 0,
    gpu_profile: str | None = "default",
    thread_sched: bool | None = None,
    retail_clock: bool | None = False,
    shim_dll_sha: str | None = "",
    headless: bool | None = None,
    preworld_sync: str | None = "",
    drain_workers: bool | None = False,
    shim_jitter: str | None = "",
) -> bool:
    if not shim_variant_matches(
        summary,
        harness_mode=harness_mode,
        retail_clock=retail_clock,
        shim_dll_sha=shim_dll_sha,
        headless=headless,
        preworld_sync=preworld_sync,
        drain_workers=drain_workers,
        shim_jitter=shim_jitter,
    ):
        return False
    if harness_mode is not None:
        if str(summary.get("harness_mode") or "tier0") != harness_mode:
            return False
        if harness_mode == "shim":
            if shim_fps is not None and int(summary.get("shim_fps") or 60) != int(shim_fps):
                return False
        elif parity_fps is not None and int(summary.get("parity_fps") or 0) != int(parity_fps):
            return False
    if ini_ov_dict is not None and dict(summary.get("ini_overrides") or {}) != ini_ov_dict:
        return False
    if weather_sync is not None and bool(summary.get("weather_sync", False)) != bool(weather_sync):
        return False
    if force_high_va is not None:
        eff_mode = harness_mode if harness_mode is not None else str(summary.get("harness_mode") or "tier0")
        if bool(summary.get("force_high_va", False)) != bool(force_high_va and eff_mode == "shim"):
            return False
    if load_pause is not None:
        # Shim-only, like force_high_va: a tier0 run never pauses, whatever was requested.
        eff_mode = harness_mode if harness_mode is not None else str(summary.get("harness_mode") or "tier0")
        if bool(summary.get("load_pause", False)) != bool(load_pause and eff_mode == "shim"):
            return False
    if thread_sched is not None:
        # H-69 shim worker-thread scheduler; None (the default) ignores it.
        eff_mode = harness_mode if harness_mode is not None else str(summary.get("harness_mode") or "tier0")
        if bool(summary.get("thread_sched", False)) != bool(thread_sched and eff_mode == "shim"):
            return False
    if guard_heap is not None and int(summary.get("guard_heap") or 0) != int(guard_heap):
        return False
    if gpu_profile is not None:
        if str(summary.get("gpu_profile") or "default").lower() != str(gpu_profile or "default").lower():
            return False
    return True


def find_matching_vib_run(
    db: Database,
    scenario_name: str,
    *,
    build_id: int,
    harness_mode: str | None = "tier0",
    shim_fps: int | None = 60,
    parity_fps: int | None = 0,
    ini_ov_dict: dict[str, str] | None = None,
    weather_sync: bool | None = False,
    force_high_va: bool | None = False,
    load_pause: bool | None = False,
    guard_heap: int | None = 0,
    gpu_profile: str | None = "default",
    include_failed: bool = False,
    thread_sched: bool | None = None,
    retail_clock: bool | None = False,
    shim_dll_sha: str | None = "",
    headless: bool | None = None,
    preworld_sync: str | None = "",
    drain_workers: bool | None = False,
    shim_jitter: str | None = "",
    mods: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Find newest matching viblivion run for (build_id, scenario_name, config), preferring ok runs."""
    with db.connect() as conn:
        rows = conn.execute(
            """
            SELECT * FROM runs
            WHERE build_id = ? AND scenario_name = ? AND engine_kind = 'viblivion'
            ORDER BY id DESC
            """,
            (int(build_id), scenario_name),
        ).fetchall()

    first_finished_non_ok: int | None = None
    for row in rows:
        status = str(row["status"] or "")
        if status in ("running", "pending"):
            continue
        summary = json.loads(row["summary_json"] or "{}")
        if mods is not None and (summary.get("mod_inputs") or {}) != mods:
            continue  # H-514: `mods` is mod_inputs(cfg, scenario); None does not check
        if not _vib_run_matches_config(
            summary,
            harness_mode=harness_mode,
            shim_fps=shim_fps,
            parity_fps=parity_fps,
            ini_ov_dict=ini_ov_dict,
            weather_sync=weather_sync,
            force_high_va=force_high_va,
            load_pause=load_pause,
            guard_heap=guard_heap,
            gpu_profile=gpu_profile,
            thread_sched=thread_sched,
            retail_clock=retail_clock,
            shim_dll_sha=shim_dll_sha,
            headless=headless,
            preworld_sync=preworld_sync,
            drain_workers=drain_workers,
            shim_jitter=shim_jitter,
        ):
            continue
        if status == "ok":
            return db.get_run(int(row["id"]))
        if include_failed and first_finished_non_ok is None:
            first_finished_non_ok = int(row["id"])

    if include_failed and first_finished_non_ok is not None:
        return db.get_run(first_finished_non_ok)
    return None


def _summary_row_to_dict(row: Any) -> dict[str, Any]:
    return {
        "baseline_run_id": int(row["baseline_run_id"]),
        "candidate_run_id": int(row["candidate_run_id"]),
        "headline_pct": float(row["headline_pct"]) if row["headline_pct"] is not None else None,
        "visual_pct": float(row["visual_pct"]) if row["visual_pct"] is not None else None,
        "state_memory_pct": (
            float(row["state_memory_pct"]) if row["state_memory_pct"] is not None else None
        ),
        "audio_config_pct": (
            float(row["audio_config_pct"]) if row["audio_config_pct"] is not None else None
        ),
        "stability_rhi_pct": (
            float(row["stability_rhi_pct"]) if row["stability_rhi_pct"] is not None else None
        ),
        "hard_gate_failed": bool(row["hard_gate_failed"]),
        "verdict_label": str(row["verdict_label"] or ""),
        "updated_at": str(row["updated_at"] or ""),
    }


def find_retail_comparison_summary(
    db: Database,
    scenario_name: str,
    *,
    build_id: int,
    run_id: int | None = None,
    harness_mode: str | None = None,
    shim_fps: int | None = None,
    parity_fps: int | None = None,
    weather_sync: bool | None = None,
) -> dict[str, Any] | None:
    """Look up direct Retail comparison for run_id, else latest matching Retail summary for build_id."""
    with db.connect() as conn:
        if run_id is not None:
            direct = conn.execute(
                """
                SELECT cs.*
                FROM comparison_summaries cs
                JOIN runs base ON base.id = cs.baseline_run_id
                WHERE cs.candidate_run_id = ?
                  AND base.engine_kind = 'retail'
                ORDER BY cs.updated_at DESC, cs.baseline_run_id DESC
                LIMIT 1
                """,
                (int(run_id),),
            ).fetchone()
            if direct is not None:
                return _summary_row_to_dict(direct)

        rows = conn.execute(
            """
            SELECT cs.*, cand.summary_json AS cand_summary_json
            FROM comparison_summaries cs
            JOIN runs base ON base.id = cs.baseline_run_id
            JOIN runs cand ON cand.id = cs.candidate_run_id
            WHERE cs.scenario_name = ?
              AND base.engine_kind = 'retail'
              AND cand.engine_kind = 'viblivion'
              AND cand.build_id = ?
              AND base.status = 'ok'
              AND cand.status = 'ok'
            ORDER BY cs.updated_at DESC, cs.candidate_run_id DESC
            """,
            (scenario_name, int(build_id)),
        ).fetchall()

    best_fps_match: dict[str, Any] | None = None
    best_mode_match: dict[str, Any] | None = None
    for row in rows:
        cs = json.loads(row["cand_summary_json"] or "{}")
        row_mode = str(cs.get("harness_mode") or "tier0")
        row_ws = bool(cs.get("weather_sync", False))
        if harness_mode is not None and row_mode != harness_mode:
            continue
        if weather_sync is not None and row_ws != bool(weather_sync):
            continue
        item = _summary_row_to_dict(row)
        if best_mode_match is None:
            best_mode_match = item
        fps_ok = True
        if harness_mode == "shim" and shim_fps is not None:
            fps_ok = int(cs.get("shim_fps") or 60) == int(shim_fps)
        elif harness_mode == "tier0" and parity_fps is not None:
            fps_ok = int(cs.get("parity_fps") or 0) == int(parity_fps)
        if fps_ok:
            best_fps_match = item
            break
    return best_fps_match or best_mode_match


def compute_retail_delta(
    base_ret: dict[str, Any] | None,
    cand_ret: dict[str, Any] | None,
) -> dict[str, Any]:
    """Compute Retail-parity delta metrics between Build A and Build B summaries."""
    base_h = base_ret.get("headline_pct") if base_ret else None
    cand_h = cand_ret.get("headline_pct") if cand_ret else None
    base_v = str(base_ret.get("verdict_label") or "") if base_ret else None
    cand_v = str(cand_ret.get("verdict_label") or "") if cand_ret else None

    if base_ret is None or cand_ret is None:
        return {
            "base_vs_retail_headline": base_h,
            "cand_vs_retail_headline": cand_h,
            "base_vs_retail_verdict": base_v,
            "cand_vs_retail_verdict": cand_v,
            "headline_delta_pp": None,
            "visual_delta_pp": None,
            "state_delta_pp": None,
            "verdict_change": None,
        }

    def _diff_pp(key: str) -> float | None:
        bv = base_ret.get(key)
        cv = cand_ret.get(key)
        if bv is None or cv is None:
            return None
        return round(float(cv) - float(bv), 2)

    verdict_change = (
        f"{base_v} -> {cand_v}" if (base_v and cand_v and base_v != cand_v) else None
    )
    return {
        "base_vs_retail_headline": base_h,
        "cand_vs_retail_headline": cand_h,
        "base_vs_retail_verdict": base_v,
        "cand_vs_retail_verdict": cand_v,
        "headline_delta_pp": _diff_pp("headline_pct"),
        "visual_delta_pp": _diff_pp("visual_pct"),
        "state_delta_pp": _diff_pp("state_memory_pct"),
        "verdict_change": verdict_change,
    }


def extract_direct_compare_metrics(report: dict[str, Any]) -> dict[str, Any]:
    """Extract compact direct Build A vs Build B metrics from a compare_runs report."""
    scorecard = report.get("scorecard") or {}
    tracks = scorecard.get("tracks") or {}
    vis_track = tracks.get("visual") or {}
    state_track = tracks.get("state_memory") or {}
    subs = report.get("subsystem_checks") or {}
    ps_diff = subs.get("player_stats_diff")
    ca_diff = subs.get("console_assertions_diff")
    shared_samples = state_track.get("shared_samples")
    if shared_samples is None:
        shared_samples = (report.get("state_comparison") or {}).get("shared_samples", 0)
    return {
        "direct_headline_pct": scorecard.get("headline_pct"),
        "direct_visual_pct": vis_track.get("pct"),
        "direct_state_memory_pct": state_track.get("pct"),
        "direct_save_pct": state_track.get("save_pct"),
        "direct_verdict": scorecard.get("verdict_label"),
        "shared_samples": int(shared_samples or 0),
        "discrete_failures": int(state_track.get("discrete_failures") or 0),
        "hard_gate_failed": bool(scorecard.get("hard_gate_failed", False)),
        "player_stats_diff_ok": bool(ps_diff.get("match", True)) if isinstance(ps_diff, dict) else None,
        "console_assertions_diff_ok": (
            bool(ca_diff.get("match", True)) if isinstance(ca_diff, dict) else None
        ),
    }


def classify_build_pair_scenario(
    *,
    run_a: dict[str, Any] | None,
    run_b: dict[str, Any] | None,
    direct_report: dict[str, Any] | None,
    retail_delta: dict[str, Any],
    allow_undiffed: bool = False,
) -> tuple[str, dict[str, Any] | None]:
    """Classify a single scenario across Build A vs Build B into a clear parity status."""
    if run_a is None or run_b is None:
        return "MISSING_RUNS", None

    a_ok = run_a.get("status") == "ok"
    b_ok = run_b.get("status") == "ok"
    if not a_ok and not b_ok:
        return "BOTH_FAILED", None
    if not a_ok and b_ok:
        return "CRASH_FIXED", None
    if a_ok and not b_ok:
        return "NEW_CRASH", None

    if direct_report is None:
        return ("UNDIFFED" if allow_undiffed else "MISSING_RUNS"), None

    metrics = extract_direct_compare_metrics(direct_report)
    headline = metrics["direct_headline_pct"]
    verdict = metrics["direct_verdict"]
    is_identical = (verdict == "EXACT_MATCH") or (
        headline is not None
        and float(headline) >= 99.9
        and metrics["discrete_failures"] == 0
        and not metrics["hard_gate_failed"]
        and metrics["player_stats_diff_ok"] is not False
        and metrics["console_assertions_diff_ok"] is not False
    )
    if is_identical and (direct_report.get("scorecard", {}).get("probe") or {}).get("passed", True):
        return "IDENTICAL", metrics

    hd = retail_delta.get("headline_delta_pp")
    bv = str(retail_delta.get("base_vs_retail_verdict") or "")
    cv = str(retail_delta.get("cand_vs_retail_verdict") or "")
    verdict_improved = bool(
        bv and cv and _VERDICT_RANK.get(cv, -1) > _VERDICT_RANK.get(bv, -1)
    )
    if (hd is not None and float(hd) >= 1.0) or (verdict_improved and verdict != "EXACT_MATCH"):
        return "IMPROVED_VS_RETAIL", metrics
    if hd is not None and float(hd) <= -1.0:
        return "REGRESSED_VS_RETAIL", metrics
    return "CHANGED", metrics


def read_cached_compare_report(
    cfg: AppConfig, baseline_run_id: int, candidate_run_id: int
) -> dict[str, Any] | None:
    """Read cached compare_report_cache.json report dict if present and valid."""
    cache_path = _report_cache_path(cfg, baseline_run_id, candidate_run_id)
    if not cache_path.is_file():
        return None
    try:
        payload = json.loads(cache_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        return None
    report = payload.get("report") if isinstance(payload, dict) else None
    if not isinstance(report, dict):
        return None
    scenario_name = (report.get("candidate_run") or {}).get("scenario_name", "")
    if str(scenario_name).startswith(_PROBE_SCENARIO_PREFIX):
        cache_key = payload.get("cache_key") or {}
        scorecard = report.get("scorecard") or {}
        if (cache_key.get("probe") or {}).get("policy") != _PROBE_POLICY_VERSION or "probe" not in scorecard:
            return None
    return report
