"""Tests for opaque RGB normalization, tile RMSE catching localized diffs, and archive sheets."""

from __future__ import annotations

from pathlib import Path

import numpy as np
from PIL import Image

from vibqa.compare.image_diff import build_archive_sheet, compare_images, load_opaque_rgb, save_opaque_png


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
