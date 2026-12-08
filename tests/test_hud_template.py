"""H-77: the strict HUD pixel gate checks only opaque HUD pixels, not world seen through the HUD."""

from __future__ import annotations

from pathlib import Path

import numpy as np

from vibqa.compare.exemptions import default_hud_regions
from vibqa.compare.hud_template import (
    HudTemplate,
    build_hud_template,
    hud_gate_mask,
    hud_rect_mask,
    load_hud_template,
)
from vibqa.compare.image_diff import compare_images, save_opaque_png

W, H = 160, 120
BAR = {"id": "hud_bar", "x": 20, "y": 90, "w": 60, "h": 12}


def _world(seed: int) -> np.ndarray:
    return np.random.default_rng(seed).integers(0, 256, size=(H, W, 3), dtype=np.uint8)


def _bar_template() -> HudTemplate:
    """A bar frame (opaque, rows 92..99, cols 22..77) with a red fill inside it."""
    rgb = np.zeros((H, W, 3), dtype=np.uint8)
    mask = np.zeros((H, W), dtype=bool)
    rgb[92:100, 22:78] = (200, 180, 120)
    rgb[94:98, 24:76] = (220, 40, 40)
    mask[92:100, 22:78] = True
    return HudTemplate(rgb=rgb, mask=mask)


def _with_hud(world: np.ndarray, tmpl: HudTemplate) -> np.ndarray:
    out = world.copy()
    out[tmpl.mask] = tmpl.rgb[tmpl.mask]
    return out


def _save(tmp_path: Path, name: str, arr: np.ndarray) -> Path:
    p = tmp_path / f"{name}.png"
    save_opaque_png(arr, p)
    return p


def test_build_hud_template_keeps_constant_hud_and_drops_world_and_fringe() -> None:
    tmpl_true = _bar_template()
    shots = [_with_hud(_world(i), tmpl_true) for i in range(6)]
    # Two shots with the HUD hidden (menu): the constant pixels are still the majority.
    shots += [_world(100), _world(101)]
    built = build_hud_template(shots, [BAR], min_frac=0.5, erode=1)
    assert built.mask.shape == (H, W)
    # Inner bar pixels are kept with the Retail color; the 1-px edge is eroded away.
    assert built.mask[95, 40] and tuple(built.rgb[95, 40]) == (220, 40, 40)
    assert built.mask[93, 23]
    assert not built.mask[92, 40] and not built.mask[95, 22]
    # World pixels inside the rectangle (outside the bar) never agree across shots.
    rect = hud_rect_mask(W, H, [BAR])
    assert not np.any(built.mask & rect & ~tmpl_true.mask)
    # Nothing outside the HUD rectangles.
    assert not np.any(built.mask & ~rect)
    # Round-trip through the RGBA asset format.
    again = HudTemplate.from_rgba(built.to_rgba())
    assert np.array_equal(again.mask, built.mask)
    assert np.array_equal(again.rgb[again.mask], built.rgb[built.mask])


def test_hud_gate_mask_only_where_retail_shows_the_widget() -> None:
    tmpl = _bar_template()
    shown = _with_hud(_world(1), tmpl)
    gate, visible = hud_gate_mask(shown, tmpl, [BAR])
    assert visible == ["hud_bar"]
    assert np.array_equal(gate, tmpl.mask)

    # Retail health lower: the empty part of the bar no longer matches and is not gated,
    # but the region still counts as shown.
    lower = shown.copy()
    lower[94:98, 60:76] = (30, 10, 10)
    gate_low, visible_low = hud_gate_mask(lower, tmpl, [BAR])
    assert visible_low == ["hud_bar"]
    assert not gate_low[95, 65] and gate_low[95, 40]

    # HUD hidden in the Retail shot (menu / loading screen): nothing is gated, even where the
    # world happens to match a template pixel.
    hidden = _world(2)
    hidden[95, 40] = tmpl.rgb[95, 40]
    gate_hidden, visible_hidden = hud_gate_mask(hidden, tmpl, [BAR])
    assert visible_hidden == [] and not gate_hidden.any()


def test_compare_images_template_gate_ignores_world_and_catches_hud_change(tmp_path: Path) -> None:
    tmpl = _bar_template()
    ref = _with_hud(_world(1), tmpl)
    p_ref = _save(tmp_path, "ref", ref)

    # World behind/around the bar differs (hands, sky): old rect gate fails, template gate passes.
    cand_world = _with_hud(_world(7), tmpl)
    p_world = _save(tmp_path, "world", cand_world)
    res = compare_images(p_ref, p_world, hud_regions=[BAR], hud_template=tmpl, shift_search_px=0)
    assert res.hud_gate_mode == "template"
    assert res.hud_gate_pixels == int(tmpl.mask.sum())
    assert res.hud_gate_regions == ["hud_bar"]
    assert res.hud_gate_max_abs_diff == 0
    assert res.hud_pixel_gate_passed is True
    assert res.hud_max_abs_diff is not None and res.hud_max_abs_diff > 4
    old = compare_images(p_ref, p_world, hud_regions=[BAR], hud_template=None, shift_search_px=0)
    assert old.hud_gate_mode == "rect"
    assert old.hud_pixel_gate_passed is False

    # A real HUD difference: the candidate's health bar is shorter.
    cand_bar = cand_world.copy()
    cand_bar[94:98, 60:76] = (30, 10, 10)
    p_bar = _save(tmp_path, "bar", cand_bar)
    res_bar = compare_images(p_ref, p_bar, hud_regions=[BAR], hud_template=tmpl, shift_search_px=0)
    assert res_bar.hud_pixel_gate_passed is False
    assert res_bar.hud_gate_max_abs_diff is not None and res_bar.hud_gate_max_abs_diff > 100

    # The 4-level tolerance is kept on gated pixels.
    cand_4 = cand_world.copy()
    cand_4[95, 40, 0] -= 4
    res_4 = compare_images(
        p_ref, _save(tmp_path, "c4", cand_4), hud_regions=[BAR], hud_template=tmpl, shift_search_px=0
    )
    assert res_4.hud_gate_max_abs_diff == 4 and res_4.hud_pixel_gate_passed is True
    cand_5 = cand_world.copy()
    cand_5[95, 40, 0] -= 5
    res_5 = compare_images(
        p_ref, _save(tmp_path, "c5", cand_5), hud_regions=[BAR], hud_template=tmpl, shift_search_px=0
    )
    assert res_5.hud_pixel_gate_passed is False
    assert res_5.to_dict()["hud_gate_mode"] == "template"

    # HUD hidden in Retail: the shot is not gated (None), whatever the candidate shows.
    p_hidden = _save(tmp_path, "hidden", _world(3))
    res_hidden = compare_images(p_hidden, p_bar, hud_regions=[BAR], hud_template=tmpl, shift_search_px=0)
    assert res_hidden.hud_pixel_gate_passed is None
    assert res_hidden.hud_gate_pixels == 0


def test_auto_template_falls_back_to_rect_without_an_asset(tmp_path: Path) -> None:
    assert load_hud_template(W, H) is None
    ref = _world(1)
    p_ref = _save(tmp_path, "ref", ref)
    res = compare_images(p_ref, p_ref, hud_regions=[BAR], shift_search_px=0)
    assert res.hud_gate_mode == "rect"
    assert res.hud_gate_pixels == BAR["w"] * BAR["h"]
    assert res.hud_pixel_gate_passed is True


def test_shipped_640x480_template_gate_on_pasted_health_bar(tmp_path: Path) -> None:
    tmpl = load_hud_template(640, 480)
    assert tmpl is not None
    regions = default_hud_regions(640, 480)
    per_region = {r["id"]: int(np.count_nonzero(hud_rect_mask(640, 480, [r]) & tmpl.mask)) for r in regions}
    for rid in ("hud_status_bars", "hud_compass"):
        assert per_region[rid] >= 100, per_region

    rng = np.random.default_rng(5)
    ref = _with_hud(rng.integers(0, 256, size=(480, 640, 3), dtype=np.uint8), tmpl)
    p_ref = _save(tmp_path, "ref", ref)

    # Only the world differs: auto-loaded template gate passes, the old rect gate fails.
    cand = _with_hud(rng.integers(0, 256, size=(480, 640, 3), dtype=np.uint8), tmpl)
    p_cand = _save(tmp_path, "cand", cand)
    res = compare_images(p_ref, p_cand, shift_search_px=0)
    assert res.hud_gate_mode == "template"
    assert "hud_status_bars" in res.hud_gate_regions
    assert res.hud_pixel_gate_passed is True
    assert compare_images(p_ref, p_cand, shift_search_px=0, hud_template=None).hud_pixel_gate_passed is False

    # Paste a shorter health bar: the right part of the top (red) bar, rows 431..437, turns dark.
    bars = hud_rect_mask(640, 480, [r for r in regions if r["id"] == "hud_status_bars"]) & tmpl.mask
    cut = np.zeros_like(bars)
    cut[431:438, 100:135] = True
    cut &= bars
    assert np.count_nonzero(cut) >= 20
    cand_hp = cand.copy()
    cand_hp[cut] = (40, 20, 20)
    res_hp = compare_images(p_ref, _save(tmp_path, "hp", cand_hp), shift_search_px=0)
    assert res_hp.hud_pixel_gate_passed is False
