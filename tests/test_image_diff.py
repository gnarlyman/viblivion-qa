"""Tests for opaque RGB normalization, tile RMSE catching localized diffs, and archive sheets."""

from __future__ import annotations

import json
import math
from pathlib import Path

import numpy as np
from PIL import Image

from vibqa.compare.image_diff import (
    build_archive_sheet,
    compare_images,
    compute_temporal_flicker,
    load_opaque_rgb,
    save_opaque_png,
)


def test_alpha_zero_d3d9_normalized_opaque(tmp_path: Path) -> None:
    arr = np.zeros((32, 32, 4), dtype=np.uint8)
    arr[:, :, 0] = 120
    arr[:, :, 1] = 200
    arr[:, :, 2] = 40
    arr[:, :, 3] = 0  # X8R8G8B8 alpha=0 trap

    src = tmp_path / "raw.png"
    Image.fromarray(arr, mode="RGBA").save(src)

    dst = tmp_path / "opaque.png"
    sha, w, h = save_opaque_png(src, dst)
    assert len(sha) == 64
    assert (w, h) == (32, 32)

    loaded = load_opaque_rgb(dst)
    assert loaded.shape == (32, 32, 3)
    assert int(loaded[0, 0, 1]) == 200
    with Image.open(dst) as im:
        assert im.mode == "RGB"


def test_local_tile_rmse_catches_small_hud_icon_change(tmp_path: Path) -> None:
    h, w = 480, 640
    y_grad = np.linspace(20, 220, h, dtype=np.uint8)[:, None]
    base = np.repeat(np.repeat(y_grad, w, axis=1)[:, :, None], 3, axis=2)
    cand = base.copy()
    # Alter a single 16x16 HUD icon (<0.1% of pixels)
    cand[440:456, 20:36] = [255, 20, 20]

    p_ref = tmp_path / "ref.png"
    p_cand = tmp_path / "cand.png"
    p_diff = tmp_path / "diff.png"
    save_opaque_png(base, p_ref)
    save_opaque_png(cand, p_cand)

    res = compare_images(p_ref, p_cand, diff_out_path=p_diff)
    assert not res.size_mismatch
    # Global SSIM stays high despite missing/changed icon, while tile_max_rmse and diff_boxes catch it cleanly
    assert res.ssim > 0.98
    assert res.mean_abs_diff < 0.2
    assert res.tile_max_rmse > 40.0
    assert len(res.diff_boxes) >= 1
    assert p_diff.is_file()

    sheet = tmp_path / "sheet.png"
    meta = build_archive_sheet([(800, p_ref, p_cand)], sheet)
    assert sheet.is_file()
    assert meta["width"] == 160
    assert meta["height"] == 240


def _make_textured_scene(h: int = 240, w: int = 320) -> np.ndarray:
    yy = np.linspace(25.0, 215.0, h)[:, None]
    xx = np.linspace(15.0, 210.0, w)[None, :]
    img = np.zeros((h, w, 3), dtype=np.float64)
    img[:, :, 0] = np.clip(0.55 * yy + 0.40 * xx, 0, 255)
    img[:, :, 1] = np.clip(0.75 * yy + 0.20 * xx, 0, 255)
    img[:, :, 2] = np.clip(0.30 * yy + 0.65 * xx, 0, 255)
    img[50:120, 70:190] = [190, 95, 45]
    img[140:195, 160:270] = [55, 165, 210]
    img[210:230, 10:70] = [30, 35, 40]
    return np.rint(img).astype(np.uint8)


def test_photometric_fit_edge_iou_hud_diff_and_edge_guards(tmp_path: Path) -> None:
    ref = _make_textured_scene()
    hud = [{"id": "hud_bar", "x": 10, "y": 210, "w": 60, "h": 20}]

    # 1. Pure affine gain + offset shift on scene while HUD matches exactly
    cand_aff = np.clip(np.rint(0.60 * ref.astype(np.float64) + 25.0), 0, 255).astype(np.uint8)
    cand_aff[210:230, 10:70] = ref[210:230, 10:70]
    p_ref = tmp_path / "ref.png"
    p_aff = tmp_path / "cand_aff.png"
    save_opaque_png(ref, p_ref)
    save_opaque_png(cand_aff, p_aff)

    res_aff = compare_images(p_ref, p_aff, hud_regions=hud, shift_search_px=0)
    assert res_aff.color_bias_rgb is not None
    assert res_aff.color_bias_rgb[0] < 0.0
    assert res_aff.photometric_gain is not None and abs(res_aff.photometric_gain - 0.60) < 0.03
    assert res_aff.photometric_offset is not None and abs(res_aff.photometric_offset - 25.0) < 4.0
    assert res_aff.comparable_visual_match_pct < 80.0
    assert (
        res_aff.photometric_compensated_match_pct is not None
        and res_aff.photometric_compensated_match_pct > 97.0
    )
    assert res_aff.edge_iou is not None and res_aff.edge_iou > 0.90
    assert res_aff.hud_max_abs_diff == 0
    # Serializable JSON output includes all new fields
    as_json = json.dumps(res_aff.to_dict())
    assert "photometric_compensated_match_pct" in as_json
    assert "edge_iou" in as_json

    # 2. Pure power-law gamma shift + 42-intensity HUD diff
    cand_gam = np.clip(
        np.rint(255.0 * np.power(ref.astype(np.float64) / 255.0, 1.6)), 0, 255
    ).astype(np.uint8)
    cand_gam[210:230, 10:70] = ref[210:230, 10:70]
    cand_gam[215, 20, 1] = min(255, int(ref[215, 20, 1]) + 42)
    p_gam = tmp_path / "cand_gam.png"
    save_opaque_png(cand_gam, p_gam)

    res_gam = compare_images(p_ref, p_gam, hud_regions=hud, shift_search_px=0)
    assert res_gam.photometric_gamma_ratio is not None
    assert abs(res_gam.photometric_gamma_ratio - 1.6) < 0.06
    assert (
        res_gam.photometric_compensated_match_pct is not None
        and res_gam.photometric_compensated_match_pct > 97.0
    )
    assert res_gam.edge_iou is not None and res_gam.edge_iou > 0.75
    assert res_gam.hud_max_abs_diff == 42

    # 2b. Spatial geometry shift drops edge_iou sharply while photometric match cannot rescue it
    p_shift = tmp_path / "shifted.png"
    save_opaque_png(np.roll(ref, shift=-4, axis=1), p_shift)
    res_shift = compare_images(p_ref, p_shift, hud_regions=[], shift_search_px=0)
    assert res_shift.edge_iou is not None and res_shift.edge_iou < 0.50

    # 3. Real black-screen regression must NOT produce NaN or cheat photometric score
    p_black = tmp_path / "black.png"
    save_opaque_png(np.zeros_like(ref), p_black)
    res_blk = compare_images(p_ref, p_black, hud_regions=[], shift_search_px=0)
    assert res_blk.photometric_gain is not None and math.isfinite(res_blk.photometric_gain)
    assert res_blk.photometric_offset is not None and math.isfinite(res_blk.photometric_offset)
    assert (
        res_blk.photometric_compensated_match_pct is not None
        and res_blk.photometric_compensated_match_pct < 35.0
    )
    assert res_blk.hud_max_abs_diff is None
    assert res_blk.edge_iou is not None and res_blk.edge_iou == 0.0

    # 4. Uniform black vs uniform black edge guard
    res_zero = compare_images(p_black, p_black, hud_regions=[], shift_search_px=0)
    assert res_zero.edge_iou == 1.0
    assert res_zero.photometric_compensated_match_pct == 100.0
    assert res_zero.photometric_gamma_ratio is None
    assert res_zero.hud_max_abs_diff is None
    assert res_zero.color_bias_rgb == (0.0, 0.0, 0.0)


def test_compute_temporal_flicker(tmp_path: Path) -> None:
    empty = compute_temporal_flicker([])
    assert empty["pair_count"] == 0
    assert empty["flicker_pixel_pct"] == 0.0

    base = np.full((100, 100, 3), 40, dtype=np.uint8)
    alt = base.copy()
    # Flip exactly 10% (10x100) of pixels by +100
    alt[:10, :, :] = 140

    f0 = tmp_path / "f0.png"
    f1 = tmp_path / "f1.png"
    f2 = tmp_path / "f2.png"
    save_opaque_png(base, f0)
    save_opaque_png(alt, f1)
    save_opaque_png(base, f2)

    stable = compute_temporal_flicker([f0, f0, f0])
    assert stable["pair_count"] == 2
    assert stable["mean_abs_diff"] == 0.0
    assert stable["max_p99_abs_diff"] == 0.0
    assert stable["flicker_pixel_pct"] == 0.0

    flicker = compute_temporal_flicker([f0, f1, f2])
    assert flicker["frame_count"] == 3
    assert flicker["pair_count"] == 2
    assert abs(flicker["mean_abs_diff"] - 10.0) < 0.01
    assert flicker["max_p99_abs_diff"] == 100.0
    assert abs(flicker["flicker_pixel_pct"] - 10.0) < 0.01
    assert flicker["triplet_count"] == 1
    assert abs(flicker["oscillation_mad"] - 10.0) < 0.01
    assert abs(flicker["reversal_pixel_pct"] - 10.0) < 0.01
    assert flicker["flicker_delta_mad"] is None
    assert flicker["flicker_regression"] is None


def test_semantic_4region_partitioning_and_isolation(tmp_path: Path) -> None:
    from vibqa.compare.exemptions import default_hud_regions

    h, w = 240, 320
    ref = np.zeros((h, w, 3), dtype=np.uint8)
    # Smooth blue sky in upper band
    ref[:80, :] = [95, 155, 230]
    # Textured static ground/walls below
    yy = np.linspace(40.0, 150.0, h - 80)[:, None]
    xx = np.linspace(30.0, 110.0, w)[None, :]
    ref[80:, :, 0] = np.rint(np.clip(0.6 * yy + 0.3 * xx, 0, 255)).astype(np.uint8)
    ref[80:, :, 1] = np.rint(np.clip(0.7 * yy + 0.2 * xx, 0, 255)).astype(np.uint8)
    ref[80:, :, 2] = np.rint(np.clip(0.3 * yy + 0.1 * xx, 0, 255)).astype(np.uint8)
    # High-contrast static props outside HUD and dynamic box
    ref[140:190, 160:250] = [180, 90, 45]

    hud_regs = default_hud_regions(w, h)
    dyn_ex = [{"id": "candle", "x": 40, "y": 110, "w": 32, "h": 32}]

    p_ref = tmp_path / "ref.png"
    save_opaque_png(ref, p_ref)

    # 1. Exact self-comparison populates all 4 disjoint regions summing to W*H
    res_id = compare_images(p_ref, p_ref, hud_regions=hud_regs, exempt_regions=dyn_ex)
    assert set(res_id.region_scores.keys()) == {"hud", "sky", "static_world", "dynamic"}
    assert sum(r["pixel_count"] for r in res_id.region_scores.values()) == w * h
    for name in ("hud", "sky", "static_world", "dynamic"):
        reg = res_id.region_scores[name]
        assert reg["present"] is True
        assert reg["pixel_count"] > 0
        assert reg["match_pct"] == 100.0
        assert reg["color_bias_rgb"] == [0.0, 0.0, 0.0]

    # 2. Sky-only tint shift isolates bias and match drop to 'sky'
    cand_sky = ref.copy()
    cand_sky[:60, :260, 0] = np.clip(cand_sky[:60, :260, 0].astype(np.int16) - 12, 0, 255).astype(np.uint8)
    cand_sky[:60, :260, 2] = np.clip(cand_sky[:60, :260, 2].astype(np.int16) + 20, 0, 255).astype(np.uint8)
    p_sky = tmp_path / "cand_sky.png"
    save_opaque_png(cand_sky, p_sky)
    res_sky = compare_images(
        p_ref, p_sky, hud_regions=hud_regs, exempt_regions=dyn_ex, shift_search_px=0
    )
    assert res_sky.region_scores["sky"]["match_pct"] < 80.0
    assert res_sky.region_scores["sky"]["color_bias_rgb"][0] < -5.0
    assert res_sky.region_scores["sky"]["color_bias_rgb"][2] > 10.0
    assert res_sky.region_scores["static_world"]["match_pct"] == 100.0
    assert res_sky.region_scores["hud"]["match_pct"] == 100.0
    assert res_sky.region_scores["dynamic"]["match_pct"] == 100.0

    # 3. Dynamic exemption flicker isolates drop to 'dynamic' without hurting comparable_visual_match_pct
    cand_dyn = ref.copy()
    cand_dyn[110:142, 40:72] = [255, 220, 40]
    p_dyn = tmp_path / "cand_dyn.png"
    save_opaque_png(cand_dyn, p_dyn)
    res_dyn = compare_images(
        p_ref, p_dyn, hud_regions=hud_regs, exempt_regions=dyn_ex, shift_search_px=0
    )
    assert abs(res_dyn.comparable_visual_match_pct - 100.0) < 1e-6
    assert res_dyn.region_scores["dynamic"]["match_pct"] < 75.0
    assert res_dyn.region_scores["static_world"]["match_pct"] == 100.0
    assert res_dyn.region_scores["sky"]["match_pct"] == 100.0
    assert res_dyn.region_scores["hud"]["match_pct"] == 100.0

    # 4. Static world regression isolates drop to 'static_world'
    cand_stat = ref.copy()
    cand_stat[145:185, 170:240] = [20, 230, 220]
    p_stat = tmp_path / "cand_stat.png"
    save_opaque_png(cand_stat, p_stat)
    res_stat = compare_images(
        p_ref, p_stat, hud_regions=hud_regs, exempt_regions=dyn_ex, shift_search_px=0
    )
    assert res_stat.region_scores["static_world"]["match_pct"] < 97.0
    assert res_stat.region_scores["sky"]["match_pct"] == 100.0
    assert res_stat.region_scores["dynamic"]["match_pct"] == 100.0
    assert res_stat.region_scores["hud"]["match_pct"] == 100.0

    # 5. Dark interior with no sky and no dynamic exemptions reports absent sky/dynamic cleanly
    interior = np.full((h, w, 3), [40, 28, 18], dtype=np.uint8)
    p_int = tmp_path / "interior.png"
    save_opaque_png(interior, p_int)
    res_int = compare_images(p_int, p_int, hud_regions=hud_regs)
    assert res_int.region_scores["sky"]["present"] is False
    assert res_int.region_scores["sky"]["pixel_count"] == 0
    assert res_int.region_scores["sky"]["match_pct"] is None
    assert res_int.region_scores["dynamic"]["present"] is False
    assert res_int.region_scores["dynamic"]["pixel_count"] == 0
    assert sum(r["pixel_count"] for r in res_int.region_scores.values()) == w * h

    # 6. Size mismatch returns empty region_scores and None hud_pixel_gate_passed
    p_small = tmp_path / "small.png"
    save_opaque_png(np.zeros((64, 64, 3), dtype=np.uint8), p_small)
    res_mm = compare_images(p_ref, p_small)
    assert res_mm.size_mismatch is True
    assert res_mm.region_scores == {}
    assert res_mm.hud_pixel_gate_passed is None


def test_strict_hud_pixel_gate_threshold(tmp_path: Path) -> None:
    ref = _make_textured_scene()
    hud = [{"id": "hud_bar", "x": 10, "y": 210, "w": 60, "h": 20}]
    p_ref = tmp_path / "ref.png"
    save_opaque_png(ref, p_ref)

    # diff == 0 -> pass
    res_zero = compare_images(p_ref, p_ref, hud_regions=hud, shift_search_px=0)
    assert res_zero.hud_max_abs_diff == 0
    assert res_zero.hud_pixel_gate_passed is True

    # diff == 4 (boundary) -> pass
    cand_4 = ref.copy()
    cand_4[215, 20, 0] = min(255, int(ref[215, 20, 0]) + 4)
    p_4 = tmp_path / "cand_4.png"
    save_opaque_png(cand_4, p_4)
    res_4 = compare_images(p_ref, p_4, hud_regions=hud, shift_search_px=0)
    assert res_4.hud_max_abs_diff == 4
    assert res_4.hud_pixel_gate_passed is True

    # diff == 5 (just above strict <= 4 threshold) -> fail
    cand_5 = ref.copy()
    cand_5[215, 20, 0] = min(255, int(ref[215, 20, 0]) + 5)
    p_5 = tmp_path / "cand_5.png"
    save_opaque_png(cand_5, p_5)
    res_5 = compare_images(p_ref, p_5, hud_regions=hud, shift_search_px=0)
    assert res_5.hud_max_abs_diff == 5
    assert res_5.hud_pixel_gate_passed is False

    # Empty HUD -> None
    res_nohud = compare_images(p_ref, p_ref, hud_regions=[], shift_search_px=0)
    assert res_nohud.hud_max_abs_diff is None
    assert res_nohud.hud_pixel_gate_passed is None

    # JSON serialization includes hud_pixel_gate_passed and region_scores
    d5 = json.loads(json.dumps(res_5.to_dict()))
    assert d5["hud_pixel_gate_passed"] is False
    assert set(d5["region_scores"].keys()) == {"hud", "sky", "static_world", "dynamic"}


def test_temporal_flicker_3frame_and_retail_vs_candidate(tmp_path: Path) -> None:
    p_static = tmp_path / "s.png"
    save_opaque_png(np.full((80, 80, 3), 40, dtype=np.uint8), p_static)

    # Smooth monotonic pan [40, 50, 60, 70]: pair MAD=10, but 3-frame oscillation_mad=0!
    pan_paths: list[Path] = []
    for idx, val in enumerate((40, 50, 60, 70)):
        p = tmp_path / f"pan_{idx}.png"
        save_opaque_png(np.full((80, 80, 3), val, dtype=np.uint8), p)
        pan_paths.append(p)

    pan_res = compute_temporal_flicker(pan_paths)
    assert pan_res["frame_count"] == 4
    assert pan_res["pair_count"] == 3
    assert pan_res["triplet_count"] == 2
    assert pan_res["mean_abs_diff"] == 10.0
    assert pan_res["oscillation_mad"] == 0.0
    assert pan_res["reversal_pixel_pct"] == 0.0
    assert [t["indices"] for t in pan_res["triplets"]] == [[0, 1, 2], [1, 2, 3]]

    # Matching monotonic pan on Retail & Candidate -> zero delta, no regression
    pan_same = compute_temporal_flicker(pan_paths[:3], ref_frame_paths=pan_paths[:3])
    assert pan_same["flicker_delta_mad"] == 0.0
    assert pan_same["oscillation_delta_mad"] == 0.0
    assert pan_same["flicker_regression"] is False

    # Candidate oscillates [40, 50, 40] vs Retail smooth pan [40, 50, 60] -> caught by oscillation_delta_mad!
    osc_paths = [pan_paths[0], pan_paths[1], pan_paths[0]]
    osc_cmp = compute_temporal_flicker(osc_paths, ref_frame_paths=pan_paths[:3])
    assert osc_cmp["flicker_delta_mad"] == 0.0
    assert osc_cmp["oscillation_delta_mad"] == 10.0
    assert osc_cmp["flicker_regression"] is True

    # Localized alternating flicker on 10% pixels vs static Retail
    alt = np.full((80, 80, 3), 40, dtype=np.uint8)
    alt[:8, :, :] = 140
    p_alt = tmp_path / "alt.png"
    save_opaque_png(alt, p_alt)
    flk_cmp = compute_temporal_flicker(
        [p_static, p_alt, p_static],
        ref_frame_paths=[p_static, p_static, p_static],
    )
    assert abs(flk_cmp["flicker_delta_mad"] - 10.0) < 0.01
    assert abs(flk_cmp["oscillation_delta_mad"] - 10.0) < 0.01
    assert flk_cmp["flicker_regression"] is True

    # Candidate cleaner than noisy Retail -> negative delta, no regression
    cleaner = compute_temporal_flicker(
        [p_static, p_static, p_static],
        ref_frame_paths=[p_static, p_alt, p_static],
    )
    assert cleaner["flicker_delta_mad"] < 0.0
    assert cleaner["flicker_regression"] is False

    # Missing/insufficient Retail sequence -> None comparison fields
    short_ref = compute_temporal_flicker([p_static, p_alt, p_static], ref_frame_paths=[p_static])
    assert short_ref["flicker_delta_mad"] is None
    assert short_ref["flicker_regression"] is None
