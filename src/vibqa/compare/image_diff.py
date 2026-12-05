"""Visual diff utilities: opaque RGB normalization, region-split metrics, and sheets."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

from vibqa.compare.exemptions import default_hud_regions


@dataclass(slots=True)
class ImageDiffResult:
    size_mismatch: bool
    ref_size: tuple[int, int]
    cand_size: tuple[int, int]
    ssim: float
    tile_max_rmse: float
    tile_p99_rmse: float
    mean_abs_diff: float
    max_abs_diff: int
    pct_diff_pixels: float
    diff_boxes: list[dict[str, int]]
    raw_tile_max_rmse: float = 0.0
    raw_tile_p99_rmse: float = 0.0
    raw_inlier_pct: float = 100.0
    raw_visual_match_pct: float = 100.0
    comparable_ssim: float = 1.0
    comparable_inlier_pct: float = 100.0
    comparable_visual_match_pct: float = 100.0
    comparable_coverage_pct: float = 100.0
    exempt_area_pct: float = 0.0
    scene_match_pct: float = 100.0
    hud_match_pct: float = 100.0
    hud_tile_max_rmse: float = 0.0
    diff_box_area_pct: float = 0.0
    shift_compensated_match_pct: float | None = None
    shift_best_dx: int = 0
    shift_best_dy: int = 0
    shift_gain_pct: float = 0.0
    frame_verdict: str = "CLEAN_MATCH"
    applied_exemptions: list[dict[str, Any]] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "size_mismatch": self.size_mismatch,
            "ref_size": list(self.ref_size),
            "cand_size": list(self.cand_size),
            "ssim": round(self.ssim, 6),
            "tile_max_rmse": round(self.tile_max_rmse, 4),
            "tile_p99_rmse": round(self.tile_p99_rmse, 4),
            "mean_abs_diff": round(self.mean_abs_diff, 4),
            "max_abs_diff": int(self.max_abs_diff),
            "pct_diff_pixels": round(self.pct_diff_pixels, 6),
            "diff_boxes": self.diff_boxes,
            "raw_tile_max_rmse": round(self.raw_tile_max_rmse, 4),
            "raw_tile_p99_rmse": round(self.raw_tile_p99_rmse, 4),
            "raw_inlier_pct": round(self.raw_inlier_pct, 2),
            "raw_visual_match_pct": round(self.raw_visual_match_pct, 2),
            "comparable_ssim": round(self.comparable_ssim, 6),
            "comparable_inlier_pct": round(self.comparable_inlier_pct, 2),
            "comparable_visual_match_pct": round(self.comparable_visual_match_pct, 2),
            "comparable_coverage_pct": round(self.comparable_coverage_pct, 2),
            "exempt_area_pct": round(self.exempt_area_pct, 2),
            "scene_match_pct": round(self.scene_match_pct, 2),
            "hud_match_pct": round(self.hud_match_pct, 2),
            "hud_tile_max_rmse": round(self.hud_tile_max_rmse, 4),
            "diff_box_area_pct": round(self.diff_box_area_pct, 2),
            "shift_compensated_match_pct": (
                round(self.shift_compensated_match_pct, 2)
                if self.shift_compensated_match_pct is not None
                else None
            ),
            "shift_best_dx": int(self.shift_best_dx),
            "shift_best_dy": int(self.shift_best_dy),
            "shift_gain_pct": round(self.shift_gain_pct, 2),
            "frame_verdict": self.frame_verdict,
            "applied_exemptions": self.applied_exemptions,
        }


def load_opaque_rgb(path: Path) -> np.ndarray:
    """Load BMP/PNG/etc. and drop alpha (forcing opaque RGB) so D3D9 X8R8G8B8 alpha=0 never hides pixels."""
    with Image.open(path) as img:
        rgb = img.convert("RGB")
        return np.asarray(rgb, dtype=np.uint8)


def save_opaque_png(src: Path | np.ndarray, dest_path: Path) -> tuple[str, int, int]:
    """Save an opaque RGB PNG and return (sha256, width, height)."""
    arr = load_opaque_rgb(src) if isinstance(src, Path) else np.asarray(src, dtype=np.uint8)
    if arr.ndim == 3 and arr.shape[2] == 4:
        arr = arr[:, :, :3]
    dest_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.fromarray(arr, mode="RGB")
    img.save(dest_path, format="PNG")
    digest = hashlib.sha256(dest_path.read_bytes()).hexdigest()
    h, w = arr.shape[:2]
    return digest, int(w), int(h)


def _box_mean(img: np.ndarray, win: int = 8) -> np.ndarray:
    """Fast 2D uniform box mean via integral image using float64 precision."""
    h, w = img.shape
    if h < win or w < win:
        return np.full((1, 1), float(img.mean()), dtype=np.float64)
    cs = np.pad(img, ((1, 0), (1, 0)), mode="constant", constant_values=0.0).cumsum(axis=0).cumsum(axis=1)
    total = cs[win:, win:] - cs[:-win, win:] - cs[win:, :-win] + cs[:-win, :-win]
    return total / float(win * win)


def _ssim_map(ref_rgb: np.ndarray, cand_rgb: np.ndarray, win: int = 8) -> tuple[np.ndarray, float]:
    """Compute 2D luminance SSIM window map and full-frame mean SSIM."""
    w_rgb = np.array([0.299, 0.587, 0.114], dtype=np.float64)
    x = ref_rgb.astype(np.float64) @ w_rgb
    y = cand_rgb.astype(np.float64) @ w_rgb

    mu_x = _box_mean(x, win)
    mu_y = _box_mean(y, win)
    mu_xx = _box_mean(x * x, win)
    mu_yy = _box_mean(y * y, win)
    mu_xy = _box_mean(x * y, win)

    sigma_x2 = np.maximum(0.0, mu_xx - mu_x * mu_x)
    sigma_y2 = np.maximum(0.0, mu_yy - mu_y * mu_y)
    sigma_xy = mu_xy - mu_x * mu_y

    c1 = (0.01 * 255.0) ** 2
    c2 = (0.03 * 255.0) ** 2
    num = (2.0 * mu_x * mu_y + c1) * (2.0 * sigma_xy + c2)
    den = (mu_x * mu_x + mu_y * mu_y + c1) * (sigma_x2 + sigma_y2 + c2)
    s_map = num / np.maximum(den, 1e-12)
    return s_map, float(np.mean(s_map))


def compute_ssim(ref_rgb: np.ndarray, cand_rgb: np.ndarray, win: int = 8) -> float:
    """Compute mean luminance SSIM over sliding 8x8 windows."""
    _, mean_val = _ssim_map(ref_rgb, cand_rgb, win=win)
    return mean_val


def _masked_ssim_from_map(
    s_map: np.ndarray,
    mask: np.ndarray,
    win: int = 8,
    fallback: float = 1.0,
) -> float:
    if not np.any(mask):
        return float(fallback)
    if np.all(mask):
        return float(np.mean(s_map))
    win_cov = _box_mean(mask.astype(np.float64), win)
    if win_cov.shape != s_map.shape:
        return float(fallback)
    sel = win_cov >= 0.999
    if not np.any(sel):
        sel = win_cov >= 0.5
    if not np.any(sel):
        sel = win_cov > 0.0
    if not np.any(sel):
        return float(fallback)
    return float(np.mean(s_map[sel]))


def _compute_masked_ssim(
    ref_rgb: np.ndarray,
    cand_rgb: np.ndarray,
    mask: np.ndarray,
    win: int = 8,
) -> float:
    s_map, mean_val = _ssim_map(ref_rgb, cand_rgb, win=win)
    return _masked_ssim_from_map(s_map, mask, win=win, fallback=mean_val)


def _visual_match_pct(ssim_val: float, inlier_pct: float) -> float:
    s_clamped = max(0.0, min(1.0, float(ssim_val)))
    i_clamped = max(0.0, min(1.0, float(inlier_pct) / 100.0))
    return 100.0 * (0.5 * s_clamped + 0.5 * i_clamped)


def _tile_rmse_stats(
    sq_err: np.ndarray,
    tile_size: int,
    mask: np.ndarray | None = None,
) -> tuple[float, float]:
    h, w = sq_err.shape[:2]
    rmses: list[float] = []
    for y0 in range(0, h, tile_size):
        y1 = min(h, y0 + tile_size)
        for x0 in range(0, w, tile_size):
            x1 = min(w, x0 + tile_size)
            patch = sq_err[y0:y1, x0:x1]
            if mask is not None:
                m = mask[y0:y1, x0:x1]
                if not np.any(m):
                    continue
                rmses.append(float(np.sqrt(np.mean(patch[m]))))
            else:
                rmses.append(float(np.sqrt(np.mean(patch))))
    if not rmses:
        return 0.0, 0.0
    arr = np.asarray(rmses, dtype=np.float64)
    return float(np.max(arr)), float(np.percentile(arr, 99))


def _find_diff_boxes(
    diff_mask: np.ndarray,
    max_channel_diff: np.ndarray,
    cell: int = 16,
) -> list[dict[str, int]]:
    """Group differing pixels into 16x16 grid cells and merge 8-connected components into bounding boxes."""
    h, w = diff_mask.shape
    gh = (h + cell - 1) // cell
    gw = (w + cell - 1) // cell
    active = np.zeros((gh, gw), dtype=bool)
    cell_max = np.zeros((gh, gw), dtype=np.int32)

    for gy in range(gh):
        y0, y1 = gy * cell, min(h, (gy + 1) * cell)
        for gx in range(gw):
            x0, x1 = gx * cell, min(w, (gx + 1) * cell)
            patch_m = diff_mask[y0:y1, x0:x1]
            if np.any(patch_m):
                active[gy, gx] = True
                cell_max[gy, gx] = int(np.max(max_channel_diff[y0:y1, x0:x1][patch_m]))

    visited = np.zeros_like(active)
    boxes: list[dict[str, int]] = []
    for sy in range(gh):
        for sx in range(gw):
            if not active[sy, sx] or visited[sy, sx]:
                continue
            stack = [(sy, sx)]
            visited[sy, sx] = True
            min_gx = max_gx = sx
            min_gy = max_gy = sy
            peak = 0
            while stack:
                cy, cx = stack.pop()
                min_gx = min(min_gx, cx)
                max_gx = max(max_gx, cx)
                min_gy = min(min_gy, cy)
                max_gy = max(max_gy, cy)
                peak = max(peak, int(cell_max[cy, cx]))
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        ny, nx = cy + dy, cx + dx
                        if 0 <= ny < gh and 0 <= nx < gw and active[ny, nx] and not visited[ny, nx]:
                            visited[ny, nx] = True
                            stack.append((ny, nx))
            bx0 = min_gx * cell
            by0 = min_gy * cell
            bx1 = min(w, (max_gx + 1) * cell)
            by1 = min(h, (max_gy + 1) * cell)
            boxes.append(
                {
                    "x": bx0,
                    "y": by0,
                    "w": bx1 - bx0,
                    "h": by1 - by0,
                    "max_diff": peak,
                }
            )
    boxes.sort(key=lambda b: b["w"] * b["h"], reverse=True)
    return boxes[:64]


def _search_shift_diagnostic(
    ref: np.ndarray,
    cand: np.ndarray,
    *,
    pixel_thresh: int,
    max_shift_px: int,
) -> tuple[int, int, float]:
    """Search small camera/timing offset (dx, dy) in interior scene crop."""
    h, w = ref.shape[:2]
    mx = min(20, max(4, w // 12))
    my_top = min(20, max(4, h // 16))
    my_bot = min(max(72, int(h * 0.15)), max(8, h // 4))
    y0, y1 = my_top, max(my_top + 16, h - my_bot)
    x0, x1 = mx, max(mx + 16, w - mx)
    if (y1 - y0) <= 20 or (x1 - x0) <= 20:
        return 0, 0, 0.0

    ref_i16 = ref.astype(np.int16)
    cand_i16 = cand.astype(np.int16)
    best_mad = 1e12
    best_dx = 0
    best_dy = 0
    best_slices: tuple[slice, slice, slice, slice] | None = None

    dy_range = range(-min(2, max_shift_px), min(2, max_shift_px) + 1)
    dx_range = range(-max_shift_px, max_shift_px + 1)
    for dy in dy_range:
        ay0 = y0 + max(0, -dy)
        ay1 = y1 - max(0, dy)
        by0 = y0 + max(0, dy)
        by1 = y1 - max(0, -dy)
        if ay1 - ay0 < 16:
            continue
        for dx in dx_range:
            ax0 = x0 + max(0, -dx)
            ax1 = x1 - max(0, dx)
            bx0 = x0 + max(0, dx)
            bx1 = x1 - max(0, -dx)
            if ax1 - ax0 < 16:
                continue
            mad = float(np.mean(np.abs(ref_i16[ay0:ay1, ax0:ax1] - cand_i16[by0:by1, bx0:bx1])))
            if mad < best_mad:
                best_mad = mad
                best_dx = dx
                best_dy = dy
                best_slices = (slice(ay0, ay1), slice(ax0, ax1), slice(by0, by1), slice(bx0, bx1))

    if best_slices is None:
        return 0, 0, 0.0
    sy_a, sx_a, sy_b, sx_b = best_slices
    sub_a = ref[sy_a, sx_a]
    sub_b = cand[sy_b, sx_b]
    diff_sub = np.max(np.abs(sub_a.astype(np.int16) - sub_b.astype(np.int16)), axis=2)
    inlier_pct = 100.0 * float(np.mean(diff_sub <= pixel_thresh))
    sh_ssim = compute_ssim(sub_a, sub_b)
    return best_dx, best_dy, _visual_match_pct(sh_ssim, inlier_pct)


def compare_images(
    ref_path: Path,
    cand_path: Path,
    *,
    diff_out_path: Path | None = None,
    heatmap_out_path: Path | None = None,
    tile_size: int = 32,
    pixel_thresh: int = 8,
    exempt_regions: list[dict[str, Any]] | None = None,
    hud_regions: list[dict[str, Any]] | None = None,
    is_cross_engine: bool = True,
    shift_search_px: int = 6,
) -> ImageDiffResult:
    """Compare images with opaque normalization, region splits, exemptions, and shifts."""
    ref = load_opaque_rgb(ref_path)
    cand = load_opaque_rgb(cand_path)
    rh, rw = ref.shape[:2]
    ch, cw = cand.shape[:2]

    if (rw, rh) != (cw, ch):
        return ImageDiffResult(
            size_mismatch=True,
            ref_size=(rw, rh),
            cand_size=(cw, ch),
            ssim=0.0,
            tile_max_rmse=255.0,
            tile_p99_rmse=255.0,
            mean_abs_diff=255.0,
            max_abs_diff=255,
            pct_diff_pixels=1.0,
            diff_boxes=[{"x": 0, "y": 0, "w": max(rw, cw), "h": max(rh, ch), "max_diff": 255}],
            raw_tile_max_rmse=255.0,
            raw_tile_p99_rmse=255.0,
            raw_inlier_pct=0.0,
            raw_visual_match_pct=0.0,
            comparable_ssim=0.0,
            comparable_inlier_pct=0.0,
            comparable_visual_match_pct=0.0,
            comparable_coverage_pct=100.0,
            exempt_area_pct=0.0,
            scene_match_pct=0.0,
            hud_match_pct=0.0,
            hud_tile_max_rmse=255.0,
            diff_box_area_pct=100.0,
            frame_verdict="VISUAL_REGRESSION",
        )

    diff_f = np.abs(ref.astype(np.int16) - cand.astype(np.int16))
    max_ch_diff = np.max(diff_f, axis=2)
    sq_err = np.square(diff_f.astype(np.float64))

    hud_defs = default_hud_regions(rw, rh) if hud_regions is None else list(hud_regions)
    hud_mask = np.zeros((rh, rw), dtype=bool)
    for r in hud_defs:
        rx0 = max(0, min(rw, int(r.get("x", 0))))
        ry0 = max(0, min(rh, int(r.get("y", 0))))
        rx1 = max(rx0, min(rw, rx0 + int(r.get("w", 0))))
        ry1 = max(ry0, min(rh, ry0 + int(r.get("h", 0))))
        if rx1 > rx0 and ry1 > ry0:
            hud_mask[ry0:ry1, rx0:rx1] = True

    exempt_mask = np.zeros((rh, rw), dtype=bool)
    applied_exemptions: list[dict[str, Any]] = []
    for ex in exempt_regions or []:
        ex0 = max(0, min(rw, int(ex.get("x", 0))))
        ey0 = max(0, min(rh, int(ex.get("y", 0))))
        ex1 = max(ex0, min(rw, ex0 + int(ex.get("w", 0))))
        ey1 = max(ey0, min(rh, ey0 + int(ex.get("h", 0))))
        if ex1 <= ex0 or ey1 <= ey0:
            continue
        reg_m = np.zeros((rh, rw), dtype=bool)
        reg_m[ey0:ey1, ex0:ex1] = True
        allow_hud = bool(ex.get("allow_hud_override", False))
        hud_overlap_blocked = bool(not allow_hud and np.any(reg_m & hud_mask))
        eff_m = reg_m if allow_hud else (reg_m & ~hud_mask)
        px_cnt = int(np.sum(eff_m))
        if px_cnt <= 0:
            continue
        exempt_mask |= eff_m
        applied_exemptions.append(
            {
                "id": str(ex.get("id", "exempt")),
                "category": str(ex.get("category", "STOCHASTIC_VFX")),
                "label": str(ex.get("label", "")),
                "reason": str(ex.get("reason", "")),
                "x": ex0,
                "y": ey0,
                "w": ex1 - ex0,
                "h": ey1 - ey0,
                "pixels": px_cnt,
                "hud_overlap_blocked": hud_overlap_blocked,
            }
        )

    comp_mask = ~exempt_mask
    if not np.any(comp_mask):
        comp_mask = np.ones((rh, rw), dtype=bool)
        exempt_mask = np.zeros((rh, rw), dtype=bool)

    scene_mask = comp_mask & ~hud_mask
    hud_comp_mask = comp_mask & hud_mask

    raw_tile_max, raw_tile_p99 = _tile_rmse_stats(sq_err, tile_size=tile_size, mask=None)
    comp_tile_max, comp_tile_p99 = _tile_rmse_stats(sq_err, tile_size=tile_size, mask=comp_mask)
    hud_tile_max, _ = (
        _tile_rmse_stats(sq_err, tile_size=tile_size, mask=hud_comp_mask)
        if np.any(hud_comp_mask)
        else (0.0, 0.0)
    )

    s_map, raw_ssim = _ssim_map(ref, cand, win=8)
    raw_inlier_mask = max_ch_diff <= pixel_thresh
    raw_inlier_pct = 100.0 * float(np.mean(raw_inlier_mask))
    raw_match_pct = _visual_match_pct(raw_ssim, raw_inlier_pct)

    comp_ssim = _masked_ssim_from_map(s_map, comp_mask, win=8, fallback=raw_ssim)
    comp_inlier_pct = 100.0 * float(np.mean(raw_inlier_mask[comp_mask]))
    comp_match_pct = _visual_match_pct(comp_ssim, comp_inlier_pct)

    coverage_pct = 100.0 * float(np.mean(comp_mask))
    exempt_area_pct = 100.0 - coverage_pct

    if np.any(scene_mask):
        scene_ssim = _masked_ssim_from_map(s_map, scene_mask, win=8, fallback=comp_ssim)
        scene_inlier_pct = 100.0 * float(np.mean(raw_inlier_mask[scene_mask]))
        scene_match_pct = _visual_match_pct(scene_ssim, scene_inlier_pct)
    else:
        scene_match_pct = comp_match_pct

    if np.any(hud_comp_mask):
        hud_ssim = _masked_ssim_from_map(s_map, hud_comp_mask, win=8, fallback=comp_ssim)
        hud_inlier_pct = 100.0 * float(np.mean(raw_inlier_mask[hud_comp_mask]))
        hud_match_pct = _visual_match_pct(hud_ssim, hud_inlier_pct)
    else:
        hud_match_pct = 100.0

    comp_diff_mask = (~raw_inlier_mask) & comp_mask
    boxes = _find_diff_boxes(comp_diff_mask, max_ch_diff)
    severe_thresh = max(16, int(pixel_thresh) * 2)
    severe_diff_mask = (max_ch_diff > severe_thresh) & comp_mask
    diff_box_area_pct = (
        100.0 * float(np.sum(severe_diff_mask)) / max(1, int(np.sum(comp_mask)))
    )

    shift_pct: float | None = None
    best_dx = 0
    best_dy = 0
    shift_gain = 0.0
    if shift_search_px > 0 and comp_match_pct < 95.0:
        best_dx, best_dy, shift_pct = _search_shift_diagnostic(
            ref,
            cand,
            pixel_thresh=pixel_thresh,
            max_shift_px=shift_search_px,
        )
        shift_gain = shift_pct - comp_match_pct

    tile_clean_thresh = 18.0 if is_cross_engine else 2.0
    if (
        comp_match_pct >= 98.0
        and hud_match_pct >= 99.7
        and comp_tile_max <= tile_clean_thresh
        and hud_tile_max <= tile_clean_thresh
    ):
        verdict = "CLEAN_MATCH"
    elif comp_match_pct >= 95.0 and diff_box_area_pct < 3.0:
        verdict = "LOCALIZED_DIFF"
    elif (
        comp_match_pct < 95.0
        and shift_pct is not None
        and shift_pct >= 85.0
        and shift_gain >= 6.0
    ):
        verdict = "TIMING_DRIFT"
    else:
        verdict = "VISUAL_REGRESSION"

    if diff_out_path is not None:
        amp = np.clip(diff_f * 4, 0, 255).astype(np.uint8)
        save_opaque_png(amp, diff_out_path)

    if heatmap_out_path is not None:
        heat = np.zeros_like(ref)
        mag = np.clip(max_ch_diff * 4, 0, 255).astype(np.uint8)
        heat[:, :, 0] = mag
        heat[:, :, 1] = np.clip(255 - np.abs(mag.astype(np.int16) - 128) * 2, 0, 255).astype(np.uint8)
        heat[:, :, 2] = (255 - mag) // 2
        save_opaque_png(heat, heatmap_out_path)

    return ImageDiffResult(
        size_mismatch=False,
        ref_size=(rw, rh),
        cand_size=(cw, ch),
        ssim=raw_ssim,
        tile_max_rmse=comp_tile_max,
        tile_p99_rmse=comp_tile_p99,
        mean_abs_diff=float(np.mean(diff_f)),
        max_abs_diff=int(np.max(max_ch_diff[comp_mask])),
        pct_diff_pixels=float(np.mean(comp_diff_mask)),
        diff_boxes=boxes,
        raw_tile_max_rmse=raw_tile_max,
        raw_tile_p99_rmse=raw_tile_p99,
        raw_inlier_pct=raw_inlier_pct,
        raw_visual_match_pct=raw_match_pct,
        comparable_ssim=comp_ssim,
        comparable_inlier_pct=comp_inlier_pct,
        comparable_visual_match_pct=comp_match_pct,
        comparable_coverage_pct=coverage_pct,
        exempt_area_pct=exempt_area_pct,
        scene_match_pct=scene_match_pct,
        hud_match_pct=hud_match_pct,
        hud_tile_max_rmse=hud_tile_max,
        diff_box_area_pct=diff_box_area_pct,
        shift_compensated_match_pct=shift_pct,
        shift_best_dx=best_dx,
        shift_best_dy=best_dy,
        shift_gain_pct=shift_gain,
        frame_verdict=verdict,
        applied_exemptions=applied_exemptions,
    )


def build_archive_sheet(
    shots: list[tuple[int, Path | None, Path | None]],
    out_path: Path,
    *,
    thumb_size: tuple[int, int] = (160, 120),
) -> dict[str, Any]:
    """Build a compact stacked-strip visual archive contact sheet (Ref top / Cand bottom per shot)."""
    tw, th = thumb_size
    cols = max(1, min(6, len(shots)))
    rows = (len(shots) + cols - 1) // cols
    cell_h = th * 2
    canvas = Image.new("RGB", (cols * tw, rows * cell_h), (12, 16, 24))

    for idx, (_frame, ref_p, cand_p) in enumerate(shots):
        r, c = divmod(idx, cols)
        x0, y0 = c * tw, r * cell_h
        if ref_p is not None and ref_p.is_file():
            im_ref = Image.fromarray(load_opaque_rgb(ref_p), mode="RGB").resize(
                (tw, th), Image.Resampling.BILINEAR
            )
            canvas.paste(im_ref, (x0, y0))
        if cand_p is not None and cand_p.is_file():
            im_cand = Image.fromarray(load_opaque_rgb(cand_p), mode="RGB").resize(
                (tw, th), Image.Resampling.BILINEAR
            )
            canvas.paste(im_cand, (x0, y0 + th))

    sha, w, h = save_opaque_png(np.asarray(canvas, dtype=np.uint8), out_path)
    return {"sha256": sha, "width": w, "height": h, "shots": len(shots)}
