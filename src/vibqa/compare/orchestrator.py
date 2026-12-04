"""Run-to-run differential orchestrator uniting visual, state, and ledger evaluation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from vibqa.compare.image_diff import build_archive_sheet, compare_images
from vibqa.compare.state_diff import (
    compare_state_tracks,
    parse_retail_state_log,
    parse_viblivion_harness_log,
    parse_viblivion_state_jsonl,
)
from vibqa.config import AppConfig
from vibqa.db import Database


def _load_run_state(
    cfg: AppConfig,
    run: dict[str, Any],
    *,
    harness_frame_sec: float = 1.0 / 60.0,
) -> list[Any]:
    by_kind: dict[str, Path] = {}
    for art in run.get("artifacts", []):
        p = cfg.artifacts_root / art["rel_path"]
        if p.is_file() and art["kind"] not in by_kind:
            by_kind[art["kind"]] = p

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


def compare_runs(
    cfg: AppConfig,
    db: Database,
    baseline_run_id: int,
    candidate_run_id: int,
    *,
    persist_observations: bool = True,
) -> dict[str, Any]:
    """Compare two runs across paired shots and state tracks, evaluating ledger waivers."""
    base = db.get_run(baseline_run_id)
    cand = db.get_run(candidate_run_id)
    if base is None:
        raise KeyError(f"Baseline run not found: {baseline_run_id}")
    if cand is None:
        raise KeyError(f"Candidate run not found: {candidate_run_id}")

    scenario_name = cand["scenario_name"]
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
            diff_p = diff_dir / f"diff_f{fr:05d}.png"
            res = compare_images(bp, cp, diff_out_path=diff_p)
            metrics_dict = res.to_dict()
            entry["metrics"] = metrics_dict

            sig_id = db.get_or_create_signature(
                scenario_name=scenario_name,
                layer="visual",
                metric="tile_max_rmse",
                region_key=f"f{fr}",
            )
            if persist_observations:
                eff = db.record_observation(
                    run_id=candidate_run_id,
                    baseline_run_id=baseline_run_id,
                    signature_id=sig_id,
                    observed_value=res.tile_max_rmse,
                    default_threshold=default_tile_thresh,
                    detail={"frame": fr, "ssim": res.ssim, "boxes": len(res.diff_boxes)},
                )
            else:
                eff = db.evaluate_observation(sig_id, res.tile_max_rmse, default_tile_thresh)
            entry["signature_id"] = sig_id
            entry["effective_status"] = eff
            observations.append({"signature_id": sig_id, "metric": f"tile_max_rmse@f{fr}", "status": eff})

            if diff_p.is_file():
                from vibqa.sandbox import file_sha256

                entry["diff_sha256"] = file_sha256(diff_p)
                if persist_observations:
                    db.add_artifact(
                        run_id=candidate_run_id,
                        kind="diff_png",
                        frame=fr,
                        rel_path=str(diff_p.relative_to(cfg.artifacts_root)),
                        sha256=str(entry["diff_sha256"]),
                    )
        shot_comparisons.append(entry)

    if sheet_inputs and persist_observations:
        sheet_p = cfg.archive_dir / f"cmp_{baseline_run_id}_{candidate_run_id}_sheet.png"
        build_archive_sheet(sheet_inputs, sheet_p)

    harness_frame_sec = 1.0 / 60.0
    if base["engine_kind"] == "retail":
        fp_ver = base.get("summary", {}).get("oracle_fingerprint", {}).get("version", 0)
        if fp_ver >= 2:
            harness_frame_sec = 0.016

    ref_state = _load_run_state(cfg, base, harness_frame_sec=harness_frame_sec)
    cand_state = _load_run_state(cfg, cand, harness_frame_sec=harness_frame_sec)
    state_cmp = compare_state_tracks(ref_state, cand_state)
    for finding in state_cmp.get("findings", []):
        sig_id = db.get_or_create_signature(
            scenario_name=scenario_name,
            layer=finding["layer"],
            metric=finding["metric"],
            region_key=finding["region_key"],
        )
        if persist_observations:
            eff = db.record_observation(
                run_id=candidate_run_id,
                baseline_run_id=baseline_run_id,
                signature_id=sig_id,
                observed_value=float(finding["value"]),
                default_threshold=float(finding["threshold"]),
            )
        else:
            eff = db.evaluate_observation(sig_id, float(finding["value"]), float(finding["threshold"]))
        observations.append({"signature_id": sig_id, "metric": finding["metric"], "status": eff})

    return {
        "baseline_run": base,
        "candidate_run": cand,
        "is_cross_engine": is_cross_engine,
        "shots": shot_comparisons,
        "state_comparison": state_cmp,
        "observations": observations,
    }
