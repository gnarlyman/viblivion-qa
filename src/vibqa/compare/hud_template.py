"""Opaque-HUD pixel template for the strict HUD pixel gate (H-77).

The six default HUD rectangles also contain world and first-person-hand pixels: the widgets
are not rectangular and their edges are translucent. A gate over whole rectangles therefore
fails on scene differences that have nothing to do with the HUD.

The template holds, for one resolution, the Retail color of each HUD pixel that is opaque and
the same across scenarios (bar frames and full bars, compass frame, the default fist and spell
icons, crosshair). It is built from many Retail goldens by `tools/build_hud_template.py`: a
pixel is kept when it shows the same color (within `match_tol`) in at least `min_frac` of all
shots, which world pixels never do, and the mask is then eroded by one pixel to drop the
translucent fringe.

At compare time a HUD rectangle is gated only when the Retail shot shows its widget (most of
its template pixels match), and then only on the pixels that match the template.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image

HUD_TEMPLATE_DIR = Path(__file__).resolve().parent / "data"
# A Retail pixel "shows the template" when every channel is within this many levels.
HUD_TEMPLATE_MATCH_TOL = 2
# A rectangle's widget counts as visible when this share of its template pixels match.
HUD_TEMPLATE_MIN_VISIBLE_FRAC = 0.5
# Rectangles with fewer template pixels than this are not gated.
HUD_TEMPLATE_MIN_REGION_PX = 8


@dataclass(frozen=True)
class HudTemplate:
    """Retail HUD colors (`rgb`, HxWx3 uint8) and the opaque-pixel mask (`mask`, HxW bool)."""

    rgb: np.ndarray
    mask: np.ndarray

    @property
    def size(self) -> tuple[int, int]:
        h, w = self.mask.shape
        return (w, h)

    @classmethod
    def from_rgba(cls, rgba: np.ndarray) -> HudTemplate:
        return cls(rgb=np.ascontiguousarray(rgba[..., :3]), mask=rgba[..., 3] >= 128)

    def to_rgba(self) -> np.ndarray:
        out = np.zeros(self.mask.shape + (4,), dtype=np.uint8)
        out[..., :3] = np.where(self.mask[..., None], self.rgb, 0)
        out[..., 3] = np.where(self.mask, 255, 0)
        return out


def hud_template_path(width: int, height: int) -> Path:
    return HUD_TEMPLATE_DIR / f"hud_template_{int(width)}x{int(height)}.png"


@lru_cache(maxsize=8)
def load_hud_template(width: int, height: int) -> HudTemplate | None:
    """Return the shipped template for this resolution, or None if there is none."""
    p = hud_template_path(width, height)
    if not p.is_file():
        return None
    try:
        with Image.open(p) as im:
            rgba = np.asarray(im.convert("RGBA"), dtype=np.uint8)
    except OSError:
        return None
    if rgba.shape[:2] != (int(height), int(width)):
        return None
    return HudTemplate.from_rgba(rgba)


def hud_rect_mask(width: int, height: int, hud_regions: Iterable[dict[str, Any]]) -> np.ndarray:
    mask = np.zeros((int(height), int(width)), dtype=bool)
    for r in hud_regions:
        x0 = max(0, min(width, int(r.get("x", 0))))
        y0 = max(0, min(height, int(r.get("y", 0))))
        x1 = max(x0, min(width, x0 + int(r.get("w", 0))))
        y1 = max(y0, min(height, y0 + int(r.get("h", 0))))
        mask[y0:y1, x0:x1] = True
    return mask


def _erode4(mask: np.ndarray) -> np.ndarray:
    out = mask.copy()
    out[1:, :] &= mask[:-1, :]
    out[:-1, :] &= mask[1:, :]
    out[:, 1:] &= mask[:, :-1]
    out[:, :-1] &= mask[:, 1:]
    out[0, :] = False
    out[-1, :] = False
    out[:, 0] = False
    out[:, -1] = False
    return out


def build_hud_template(
    images: Iterable[np.ndarray],
    hud_regions: list[dict[str, Any]],
    *,
    match_tol: int = HUD_TEMPLATE_MATCH_TOL,
    min_frac: float = 0.5,
    erode: int = 1,
) -> HudTemplate:
    """Build a template from Retail shots (HxWx3 uint8, all the same size).

    For each HUD-rectangle pixel, take the most common color across shots; keep the pixel when
    at least `min_frac` of the shots are within `match_tol` of it, then erode `erode` times.
    """
    imgs = [np.asarray(a, dtype=np.uint8)[..., :3] for a in images]
    if not imgs:
        raise ValueError("build_hud_template needs at least one image")
    h, w = imgs[0].shape[:2]
    if any(a.shape[:2] != (h, w) for a in imgs):
        raise ValueError("build_hud_template images must share one size")
    rect = hud_rect_mask(w, h, hud_regions)
    stack = np.stack([a[rect] for a in imgs]).astype(np.int32)  # N, P, 3
    packed = (stack[..., 0] << 16) | (stack[..., 1] << 8) | stack[..., 2]
    mode = np.empty(packed.shape[1], dtype=np.int32)
    for i in range(packed.shape[1]):
        vals, counts = np.unique(packed[:, i], return_counts=True)
        mode[i] = vals[int(np.argmax(counts))]
    mode_rgb = np.stack([(mode >> 16) & 255, (mode >> 8) & 255, mode & 255], axis=1)
    near = np.max(np.abs(stack - mode_rgb[None]), axis=2) <= int(match_tol)
    keep = near.mean(axis=0) >= float(min_frac)

    rgb = np.zeros((h, w, 3), dtype=np.uint8)
    rgb[rect] = mode_rgb.astype(np.uint8)
    mask = np.zeros((h, w), dtype=bool)
    mask[rect] = keep
    for _ in range(max(0, int(erode))):
        mask = _erode4(mask)
    return HudTemplate(rgb=rgb, mask=mask)


def hud_gate_mask(
    ref: np.ndarray,
    template: HudTemplate,
    hud_regions: list[dict[str, Any]],
    *,
    match_tol: int = HUD_TEMPLATE_MATCH_TOL,
    min_visible_frac: float = HUD_TEMPLATE_MIN_VISIBLE_FRAC,
    min_region_px: int = HUD_TEMPLATE_MIN_REGION_PX,
) -> tuple[np.ndarray, list[str]]:
    """Return (pixels the HUD gate checks, ids of the regions whose widget the Retail shot shows).

    A region is gated only when at least `min_visible_frac` of its template pixels match the
    Retail shot (the widget is on screen, not hidden by a menu or a loading screen); within it,
    only the matching template pixels are checked. Checking against the Retail shot alone keeps
    a candidate whose HUD differs from failing the gate.
    """
    h, w = ref.shape[:2]
    gate = np.zeros((h, w), dtype=bool)
    if template.mask.shape != (h, w):
        return gate, []
    match = template.mask & (
        np.max(np.abs(ref[..., :3].astype(np.int16) - template.rgb.astype(np.int16)), axis=2)
        <= int(match_tol)
    )
    visible: list[str] = []
    for i, r in enumerate(hud_regions):
        reg = hud_rect_mask(w, h, [r]) & template.mask
        n = int(np.count_nonzero(reg))
        if n < int(min_region_px):
            continue
        m = reg & match
        if np.count_nonzero(m) / n >= float(min_visible_frac):
            gate |= m
            visible.append(str(r.get("id", f"hud_{i}")))
    return gate, visible
