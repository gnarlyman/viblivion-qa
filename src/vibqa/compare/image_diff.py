"""Visual comparison utilities: opaque RGB normalization, tile RMSE, SSIM, diff boxes, sheets."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image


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


def compute_ssim(ref_rgb: np.ndarray, cand_rgb: np.ndarray, win: int = 8) -> float:
    """Compute mean luminance SSIM over non-overlapping/sliding 8x8 windows."""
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
    return float(np.mean(num / np.maximum(den, 1e-12)))


def _tile_rmse_stats(sq_err: np.ndarray, tile_size: int) -> tuple[float, float]:
    h, w = sq_err.shape[:2]
    rmses: list[float] = []
    for y0 in range(0, h, tile_size):
        y1 = min(h, y0 + tile_size)
        for x0 in range(0, w, tile_size):
            x1 = min(w, x0 + tile_size)
            patch = sq_err[y0:y1, x0:x1]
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
            if np.any(diff_mask[y0:y1, x0:x1]):
                active[gy, gx] = True
                cell_max[gy, gx] = int(np.max(max_channel_diff[y0:y1, x0:x1]))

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


def compare_images(
    ref_path: Path,
    cand_path: Path,
    *,
    diff_out_path: Path | None = None,
    heatmap_out_path: Path | None = None,
    tile_size: int = 32,
    pixel_thresh: int = 8,
) -> ImageDiffResult:
    """Compare two images with opaque RGB normalization, SSIM, local tile RMSE, and diff boxes."""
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
        )

    diff_f = np.abs(ref.astype(np.int16) - cand.astype(np.int16))
    max_ch_diff = np.max(diff_f, axis=2)
    sq_err = np.square(diff_f.astype(np.float64))

    tile_max_rmse, tile_p99_rmse = _tile_rmse_stats(sq_err, tile_size=tile_size)
    ssim = compute_ssim(ref, cand)
    mask = max_ch_diff > pixel_thresh
    boxes = _find_diff_boxes(mask, max_ch_diff)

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
        ssim=ssim,
        tile_max_rmse=tile_max_rmse,
        tile_p99_rmse=tile_p99_rmse,
        mean_abs_diff=float(np.mean(diff_f)),
        max_abs_diff=int(np.max(max_ch_diff)),
        pct_diff_pixels=float(np.mean(mask)),
        diff_boxes=boxes,
    )


def build_archive_sheet(
    shot_pairs: list[tuple[int, Path | None, Path | None]],
    out_path: Path,
    thumb_size: tuple[int, int] = (160, 120),
) -> dict[str, Any]:
    """Build a compact 2-row sprite sheet (row 0 = ref, row 1 = cand) for fast history browsing."""
    tw, th = thumb_size
    cols = max(1, len(shot_pairs))
    sheet = Image.new("RGB", (cols * tw, 2 * th), (15, 23, 42))
    frames: list[int] = []

    for idx, (frame, ref_p, cand_p) in enumerate(shot_pairs):
        frames.append(int(frame))
        if ref_p is not None and ref_p.is_file():
            ref_img = Image.fromarray(load_opaque_rgb(ref_p), mode="RGB").resize(
                (tw, th), Image.Resampling.BILINEAR
            )
            sheet.paste(ref_img, (idx * tw, 0))
        if cand_p is not None and cand_p.is_file():
            cand_img = Image.fromarray(load_opaque_rgb(cand_p), mode="RGB").resize(
                (tw, th), Image.Resampling.BILINEAR
            )
            sheet.paste(cand_img, (idx * tw, th))

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, format="PNG", optimize=True)
    sha = hashlib.sha256(out_path.read_bytes()).hexdigest()
    return {
        "frames": frames,
        "thumb_width": tw,
        "thumb_height": th,
        "width": cols * tw,
        "height": 2 * th,
        "sha256": sha,
    }
