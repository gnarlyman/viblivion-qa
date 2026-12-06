"""Audited non-comparable exemption manifest and HUD region definitions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def load_exemptions_manifest(path: Path) -> dict[str, Any]:
    """Load scenarios/exemptions.json with graceful fallback if missing."""
    if not path.is_file():
        return {"version": 1, "structural_exclusions": [], "visual_regions": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(data, dict):
            return {"version": 1, "structural_exclusions": [], "visual_regions": []}
        return {
            "version": int(data.get("version", 1)),
            "structural_exclusions": list(data.get("structural_exclusions") or []),
            "visual_regions": list(data.get("visual_regions") or []),
        }
    except (OSError, ValueError, TypeError):
        return {"version": 1, "structural_exclusions": [], "visual_regions": []}


def _scale_rect(
    rect: dict[str, Any],
    ref_size: tuple[int, int],
    target_size: tuple[int, int],
) -> tuple[int, int, int, int]:
    rw, rh = max(1, int(ref_size[0])), max(1, int(ref_size[1]))
    tw, th = max(1, int(target_size[0])), max(1, int(target_size[1]))
    sx = tw / float(rw)
    sy = th / float(rh)

    x0 = max(0, min(tw, int(round(float(rect.get("x", 0)) * sx))))
    y0 = max(0, min(th, int(round(float(rect.get("y", 0)) * sy))))
    w = max(0, int(round(float(rect.get("w", 0)) * sx)))
    h = max(0, int(round(float(rect.get("h", 0)) * sy)))
    w = min(w, tw - x0)
    h = min(h, th - y0)
    return x0, y0, w, h


def default_hud_regions(width: int, height: int) -> list[dict[str, Any]]:
    """Return tight opaque Oblivion HUD widget regions scaled from 640x480."""
    base_regions = [
        ("hud_status_bars", "Health/Magicka/Fatigue Bars", {"x": 42, "y": 430, "w": 98, "h": 29}),
        ("hud_weapon_icon", "Equipped Weapon Icon", {"x": 156, "y": 427, "w": 35, "h": 34}),
        ("hud_magic_icon", "Equipped Spell Icon", {"x": 204, "y": 427, "w": 34, "h": 34}),
        ("hud_compass", "Compass", {"x": 240, "y": 423, "w": 110, "h": 42}),
        ("hud_active_effects", "Active Spell Effect Icons", {"x": 574, "y": 21, "w": 38, "h": 42}),
        ("hud_crosshair", "Center Crosshair", {"x": 314, "y": 234, "w": 12, "h": 12}),
    ]
    out: list[dict[str, Any]] = []
    for rid, label, rect in base_regions:
        x, y, w, h = _scale_rect(rect, (640, 480), (width, height))
        if w > 0 and h > 0:
            out.append({"id": rid, "label": label, "x": x, "y": y, "w": w, "h": h})
    return out


def resolve_visual_exemptions(
    manifest: dict[str, Any],
    scenario_name: str,
    frame: int,
    width: int,
    height: int,
    *,
    profile: str = "62hz_parity",
) -> list[dict[str, Any]]:
    """Resolve and scale visual exemption rectangles for a specific scenario/frame/profile."""
    regions = manifest.get("visual_regions") or []
    out: list[dict[str, Any]] = []
    for item in regions:
        if not isinstance(item, dict):
            continue
        sc = item.get("scenario")
        if sc and sc != scenario_name:
            continue
        fr = item.get("frame")
        if fr is not None and int(fr) != int(frame):
            continue
        profiles = item.get("applies_profiles")
        if profiles:
            profile_matches = (profile in profiles) or (
                profile.startswith("shim_")
                and ("60hz_parity" in profiles or "shim_60hz" in profiles)
            )
            if not profile_matches:
                continue
        ref_sz_raw = item.get("ref_size") or [640, 480]
        ref_sz = (int(ref_sz_raw[0]), int(ref_sz_raw[1]))
        x, y, w, h = _scale_rect(item.get("rect") or {}, ref_sz, (width, height))
        if w <= 0 or h <= 0:
            continue
        out.append(
            {
                "id": str(item.get("id") or f"exempt_{len(out)}"),
                "category": str(item.get("category") or "STOCHASTIC_VFX"),
                "label": str(item.get("label") or item.get("id") or "Exempt region"),
                "reason": str(item.get("reason") or ""),
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "allow_hud_override": bool(item.get("allow_hud_override", False)),
            }
        )
    return out


def list_structural_exclusions(
    manifest: dict[str, Any],
    *,
    profile: str = "unlocked",
) -> list[dict[str, Any]]:
    """Return structural non-comparable exclusions active for this parity profile."""
    items = [dict(x) for x in (manifest.get("structural_exclusions") or []) if isinstance(x, dict)]
    if profile == "unlocked":
        items.append(
            {
                "id": "clock_mode_drift",
                "category": "CLOCK_MODE_DRIFT",
                "label": (
                    "Tier-0 wall-clock timer & unlocked chase-camera damping vs "
                    "Retail 60.0 Hz frame clock"
                ),
                "reason": (
                    "Tier-0 harness schedules sHarnessShots/sHarnessConsole on wall-clock seconds "
                    "while Retail runs on a deterministic 16.667 ms (60.0 Hz) frame clock; unlocked FPS "
                    "tracks Retail timing within 1-4 px (avoiding 8-10 px frame-quantization jumps "
                    "seen under iMaxFPS=62) until a Tier-2 virtual clock exists in viblivion, and is "
                    "reported transparently via Shift-Compensated %."
                ),
            }
        )
    return items
