"""Generate reproducible Before/After/Retail triptychs, blink GIFs, and charts
for PR1-PR4 high-FPS physics issues (G-86, G-89, G-90, G-92, G-93, G-94, G-95, G-96).

All paths point to verified artifacts in E:\\ViblivionQA\\db\\vibqa.sqlite and
E:\\ViblivionQA\\scratch_probes\\var\\custom_probes.
"""

from __future__ import annotations

import sqlite3
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

REPO_ROOT = Path(__file__).resolve().parent.parent
DB_PATH = Path(r"E:\ViblivionQA\db\vibqa.sqlite")
CUSTOM_PROBES = Path(r"E:\ViblivionQA\scratch_probes\var\custom_probes")
ISSUES_DIR = REPO_ROOT / "docs" / "issues"

BG = (18, 22, 30)
PANEL_BG = (26, 32, 44)
TEXT = (238, 242, 248)
MUTED = (165, 176, 196)
GRID = (52, 62, 82)
C_60 = (86, 180, 233)
C_BASE = (235, 87, 87)
C_FIXED = (46, 204, 113)


def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for c in candidates:
        p = Path(c)
        if p.exists():
            return ImageFont.truetype(str(p), size=size)
    return ImageFont.load_default()


def _run_shot(run_id: int, frame: int) -> Path:
    con = sqlite3.connect(DB_PATH)
    try:
        ek, ad = con.execute(
            "SELECT engine_kind, artifact_dir FROM runs WHERE id = ?", (run_id,)
        ).fetchone()
    finally:
        con.close()
    pref = "retail" if ek == "retail" else "vib"
    p = Path(ad) / f"{pref}_f{frame:05d}.png"
    if not p.exists():
        raise FileNotFoundError(p)
    return p


def _load_with_inset(
    img_path: Path,
    *,
    crop_box: tuple[int, int, int, int] | None = None,
    inset_pos: tuple[int, int] = (14, 14),
    inset_scale: float = 2.2,
    accent: tuple[int, int, int] = C_60,
    inset_label: str = "",
    hline_y: int | None = None,
    vline_x: int | None = None,
) -> Image.Image:
    im = Image.open(img_path).convert("RGB")
    draw = ImageDraw.Draw(im)
    if hline_y is not None:
        for x in range(0, im.width, 12):
            draw.line((x, hline_y, min(im.width, x + 6), hline_y), fill=(255, 215, 0), width=2)
    if vline_x is not None:
        for y in range(0, im.height, 12):
            draw.line((vline_x, y, vline_x, min(im.height, y + 6)), fill=(255, 215, 0), width=2)
    if crop_box is not None:
        x0, y0, x1, y1 = crop_box
        crop = im.crop((x0, y0, x1, y1))
        cw = int(round((x1 - x0) * inset_scale))
        ch = int(round((y1 - y0) * inset_scale))
        zoomed = crop.resize((cw, ch), Image.Resampling.NEAREST)
        draw.rectangle((x0, y0, x1, y1), outline=accent, width=2)
        ix, iy = inset_pos
        im.paste(zoomed, (ix, iy))
        draw = ImageDraw.Draw(im)
        draw.rectangle((ix - 2, iy - 2, ix + cw + 2, iy + ch + 2), outline=accent, width=3)
        if inset_label:
            f = _font(13, bold=True)
            draw.rectangle((ix, iy, ix + cw, iy + 20), fill=(18, 22, 30))
            draw.text((ix + 6, iy + 2), inset_label, fill=accent, font=f)
    return im


def _banner_frame(
    im: Image.Image, title: str, subtitle: str, accent: tuple[int, int, int]
) -> Image.Image:
    header_h = 76
    out = Image.new("RGB", (im.width, im.height + header_h), BG)
    draw = ImageDraw.Draw(out)
    draw.rectangle((0, header_h - 4, im.width, header_h), fill=accent)
    draw.text((14, 10), title, fill=accent, font=_font(20, bold=True))
    draw.text((14, 40), subtitle, fill=TEXT, font=_font(15))
    out.paste(im, (0, header_h))
    return out


def make_triptych_and_blink(
    out_triptych: Path,
    out_gif: Path,
    panels: list[tuple[Image.Image, str, str, tuple[int, int, int]]],
    *,
    gif_indices: tuple[int, ...] = (1, 2, 0),
    duration_ms: int = 950,
) -> None:
    banners = [_banner_frame(im, title, sub, col) for im, title, sub, col in panels]
    gap = 6
    w = sum(b.width for b in banners) + gap * (len(banners) - 1)
    h = max(b.height for b in banners)
    trip = Image.new("RGB", (w, h), BG)
    x = 0
    for b in banners:
        trip.paste(b, (x, 0))
        x += b.width + gap
    out_triptych.parent.mkdir(parents=True, exist_ok=True)
    trip.save(out_triptych)

    gif_frames = [
        banners[idx].quantize(colors=256, method=Image.Quantize.MEDIANCUT)
        for idx in gif_indices
    ]
    gif_frames[0].save(
        out_gif,
        save_all=True,
        append_images=gif_frames[1:],
        duration=duration_ms,
        loop=0,
        optimize=False,
    )
    print(f"Wrote {out_triptych.relative_to(REPO_ROOT)} & {out_gif.name}")


def make_g96_chart(out_png: Path) -> None:
    W, H = 1920, 960
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    draw.text(
        (48, 28),
        "Bug G-96 / B-3: NodeInFrustum GetTickCount() Stale Culling (240 FPS Tier-0)",
        fill=TEXT,
        font=_font(33, bold=True),
    )
    draw.text(
        (48, 74),
        "player.GetLOS vs spawned Skingrad Guard (0002937e, d=250 u) after "
        "'Heading 270 -> Heading 90' on isolated #103 vs PR4 #111.",
        fill=MUTED,
        font=_font(22),
    )

    def parse_snaps(name: str) -> list[list[tuple[float, bool]]]:
        lines = (CUSTOM_PROBES / name / "Harness.log").read_text(errors="replace").splitlines()
        snaps: list[list[tuple[float, bool]]] = []
        t_snap = None
        cur: list[tuple[float, bool]] = []
        armed = False
        for ln in lines:
            parts = ln.strip().split(None, 2)
            if len(parts) < 3:
                continue
            try:
                ts = float(parts[0])
            except ValueError:
                continue
            body = parts[2]
            if body == "Heading 90":
                if armed and cur:
                    snaps.append(cur)
                if armed:
                    t_snap = ts
                    cur = []
            elif body == "Heading 270":
                armed = True
                if cur:
                    snaps.append(cur)
                    cur = []
                t_snap = None
            elif t_snap is not None and (
                "sees Skingrad Guard" in body or "can't see Skingrad Guard" in body
            ):
                dt_ms = (ts - t_snap) * 1000.0
                if 0.0 <= dt_ms <= 80.0 and (not cur or abs(cur[-1][0] - dt_ms) > 1.0):
                    cur.append((round(dt_ms, 1), "sees Skingrad Guard" in body))
        if cur:
            snaps.append(cur)
        return snaps[:5]

    snaps_before = parse_snaps("g96_pr4f2_240_b103")
    snaps_after = parse_snaps("g96_pr4f2_240_pr4")

    panels = [
        (
            "Baseline main #103 (BEFORE PR4 — 3/5 snaps fail at +8 ms)",
            snaps_before,
            C_BASE,
            (48, 136, 940, H - 52),
        ),
        (
            "PR4 #111 (AFTER — 5/5 snaps pass immediately at +8 ms, 25/25)",
            snaps_after,
            C_FIXED,
            (980, 136, W - 48, H - 52),
        ),
    ]

    for title, snaps, accent, (x0, y0, x1, y1) in panels:
        draw.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=PANEL_BG, outline=GRID, width=2)
        draw.text((x0 + 26, y0 + 22), title, fill=accent, font=_font(25, bold=True))

        px0, py0 = x0 + 135, y0 + 96
        px1, py1 = x1 - 56, y1 - 110
        row_h = (py1 - py0) / 5.0
        for ms in (0, 10, 20, 30, 40, 50, 60, 70):
            gx = int(round(px0 + (ms / 76.0) * (px1 - px0)))
            draw.line((gx, py0, gx, py1), fill=GRID, width=2)
            draw.text((gx - 18, py1 + 14), f"+{ms}ms", fill=MUTED, font=_font(18))
        draw.text(
            (int((px0 + px1) / 2 - 170), py1 + 52),
            "Elapsed Time After 'Heading 90' Snap (ms)",
            fill=TEXT,
            font=_font(20, bold=True),
        )

        for i, pts in enumerate(snaps):
            cy = int(round(py0 + (i + 0.5) * row_h))
            draw.text((x0 + 24, cy - 14), f"Snap #{i+1}", fill=TEXT, font=_font(21, bold=True))
            draw.line((px0, cy, px1, cy), fill=(44, 52, 70), width=3)
            for dt_ms, ok in pts:
                gx = int(round(px0 + (min(dt_ms, 74.0) / 76.0) * (px1 - px0)))
                col = C_FIXED if ok else C_BASE
                r = 16
                draw.ellipse(
                    (gx - r, cy - r, gx + r, cy + r),
                    fill=col,
                    outline=(245, 248, 252),
                    width=2,
                )
                tag = "OK" if ok else "MISS"
                draw.text(
                    (gx - (26 if ok else 32), cy + 22),
                    f"{tag} ({dt_ms:.0f}ms)",
                    fill=col,
                    font=_font(15, bold=True),
                )

    draw.text(
        (48, H - 36),
        "At 240 FPS (4.17 ms/frame), GetTickCount() (~15.6 ms) freezes frustum planes 1-3 frames "
        "(60% fail at +8ms above; 80% fail at +4..+12ms dense burst).",
        fill=MUTED,
        font=_font(17),
    )

    out = img.resize((W // 2, H // 2), Image.Resampling.LANCZOS)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_png)
    print(f"Wrote {out_png.relative_to(REPO_ROOT)}")


def main() -> None:
    # 1. G-86: Long-range arrow drop (PR1 #107 vs #108, Retail #7521)
    crop_g86 = (290, 275, 435, 445)
    make_triptych_and_blink(
        ISSUES_DIR / "G-86" / "triptych_arrow_long_drop_240hz.png",
        ISSUES_DIR / "G-86" / "blink_arrow_long_drop_240hz.gif",
        [
            (
                _load_with_inset(
                    _run_shot(7521, 4645),
                    crop_box=crop_g86,
                    inset_scale=1.55,
                    accent=C_60,
                    inset_label="2x Torso Pin",
                ),
                "Bug G-86 (Arrow Drop) — Retail 60 Hz",
                "Pinned at chest/strap height after ~1,600 u shot (R#7521)",
                C_60,
            ),
            (
                _load_with_inset(
                    _run_shot(7529, 4645),
                    crop_box=crop_g86,
                    inset_scale=1.55,
                    accent=C_BASE,
                    inset_label="2x Torso Pin",
                ),
                "Bug G-86 — PR92 Base 240 Hz (BEFORE PR1)",
                "Skipped Frame-1 gravity -> shaft lands lower (V#7529)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    _run_shot(7538, 4645),
                    crop_box=crop_g86,
                    inset_scale=1.55,
                    accent=C_FIXED,
                    inset_label="2x Torso Pin",
                ),
                "Bug G-86 — PR1 240 Hz (AFTER Fix)",
                "Restored onto chest/strap parity (941 px shaft lift, V#7538)",
                C_FIXED,
            ),
        ],
    )

    # 2. G-89: Slow creep stillness trap (PR1 #107 vs #108, Retail #7522)
    make_triptych_and_blink(
        ISSUES_DIR / "G-89" / "triptych_slow_creep_240hz.png",
        ISSUES_DIR / "G-89" / "blink_slow_creep_240hz.gif",
        [
            (
                _load_with_inset(_run_shot(7522, 3640)),
                "Bug G-89 (Slow Creep) — Retail 60 Hz",
                "Smooth forward creep across bridge (dX = -33.33 u, R#7522)",
                C_60,
            ),
            (
                _load_with_inset(_run_shot(7543, 3640)),
                "Bug G-89 — PR92 Base 240 Hz (BEFORE PR1)",
                "bStill freezes slow speed (dX = -4.99 u, 85% stuck, V#7543)",
                C_BASE,
            ),
            (
                _load_with_inset(_run_shot(7547, 3640)),
                "Bug G-89 — PR1 240 Hz (AFTER Fix)",
                "Full forward creep restored (dX = -33.98 u vs 60 Hz, V#7547)",
                C_FIXED,
            ),
        ],
    )

    # 3. G-90: Knockdown ragdoll & weapon force (PR2 #103 vs #109, Retail #7527)
    make_triptych_and_blink(
        ISSUES_DIR / "G-90" / "triptych_knockdown_ragdoll_240hz.png",
        ISSUES_DIR / "G-90" / "blink_knockdown_ragdoll_240hz.gif",
        [
            (
                _load_with_inset(_run_shot(7527, 2503)),
                "Bug G-90 (Knockdown Ragdoll) — Retail 60 Hz",
                "Clean in-place knee collapse on fatigue < 0 (R#7527, f02503)",
                C_60,
            ),
            (
                _load_with_inset(_run_shot(7531, 2503)),
                "Bug G-90 — main 240 Hz (BEFORE PR2)",
                "Weapon force skipped -> flung midair (27,139 px vs R, V#7531)",
                C_BASE,
            ),
            (
                _load_with_inset(_run_shot(7534, 2503)),
                "Bug G-90 — PR2 240 Hz (AFTER Fix)",
                "Clean knee collapse matching 60 Hz (27,634 px vs Before, V#7534)",
                C_FIXED,
            ),
        ],
    )

    # 4. G-92: Telekinesis / Z-Grab spring stiffness (PR2 #103 vs #109, Retail #7523)
    crop_g92 = (260, 270, 390, 405)
    make_triptych_and_blink(
        ISSUES_DIR / "G-92" / "triptych_zgrab_spring_240hz.png",
        ISSUES_DIR / "G-92" / "blink_zgrab_spring_240hz.gif",
        [
            (
                _load_with_inset(
                    _run_shot(7523, 2990),
                    crop_box=crop_g92,
                    inset_scale=1.65,
                    accent=C_60,
                    inset_label="1.65x Helmet Hold",
                ),
                "Bug G-92 (Z-Grab Spring) — Retail 60 Hz",
                "Steel Helmet held high near crosshair (R#7523)",
                C_60,
            ),
            (
                _load_with_inset(
                    _run_shot(7539, 2990),
                    crop_box=crop_g92,
                    inset_scale=1.65,
                    accent=C_BASE,
                    inset_label="1.65x Helmet Hold",
                ),
                "Bug G-92 — main 240 Hz bInterp=0 (BEFORE PR2)",
                "Unscaled spring sags low (5,372 px vs Retail, V#7539)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    _run_shot(7545, 2990),
                    crop_box=crop_g92,
                    inset_scale=1.65,
                    accent=C_FIXED,
                    inset_label="1.65x Helmet Hold",
                ),
                "Bug G-92 — PR2 240 Hz bInterp=0 (AFTER Fix)",
                "Lifted back to Retail parity (0 px vs bInterp=1, V#7545)",
                C_FIXED,
            ),
        ],
    )

    # 5a. G-93: Midair landing hover-ooze (PR1 #107 vs #108, Retail #7524)
    make_triptych_and_blink(
        ISSUES_DIR / "G-93" / "triptych_hover_ooze_240hz.png",
        ISSUES_DIR / "G-93" / "blink_hover_ooze_240hz.gif",
        [
            (
                _load_with_inset(_run_shot(7524, 2477), hline_y=127),
                "Bug G-93a (Landing Hover) — Retail 60 Hz",
                "Already landed on bridge cobblestones (dZ = 0.00 u, R#7524)",
                C_60,
            ),
            (
                _load_with_inset(_run_shot(7553, 2477), hline_y=127),
                "Bug G-93a — PR92 Base 240 Hz (BEFORE PR1)",
                "Still hovering +6.26 u mid-1.04s ooze (tower lower, V#7553)",
                C_BASE,
            ),
            (
                _load_with_inset(_run_shot(7555, 2477), hline_y=127),
                "Bug G-93a — PR1 240 Hz (AFTER Fix)",
                "Clean touchdown dZ = 0.00 u matching Retail (V#7555)",
                C_FIXED,
            ),
        ],
    )

    # 5b. G-93: Walkable uphill slope drift (PR1 #107 vs #108, Retail #7525)
    make_triptych_and_blink(
        ISSUES_DIR / "G-93" / "triptych_slope_uphill_240hz.png",
        ISSUES_DIR / "G-93" / "blink_slope_uphill_240hz.gif",
        [
            (
                _load_with_inset(_run_shot(7525, 2384)),
                "Bug G-93b (Uphill Slope) — Retail 60 Hz",
                "Baseline hill climb position below boulder (R#7525)",
                C_60,
            ),
            (
                _load_with_inset(_run_shot(7562, 2384)),
                "Bug G-93b — PR92 Base 240 Hz (BEFORE PR1)",
                "Overshoots +69.4 u uphill (+27.0 u higher Z, V#7562)",
                C_BASE,
            ),
            (
                _load_with_inset(_run_shot(7565, 2384)),
                "Bug G-93b — PR1 240 Hz (AFTER Fix)",
                "72% drift removed (within ~19 u / +8.3 u Z, V#7565)",
                C_FIXED,
            ),
        ],
    )

    # 6. G-94: 3rd-person turn-in-place footwork (PR3 isolated #103 vs #110)
    crop_g94 = (250, 275, 395, 445)
    make_triptych_and_blink(
        ISSUES_DIR / "G-94" / "triptych_3p_turn_in_place_240hz.png",
        ISSUES_DIR / "G-94" / "blink_3p_turn_in_place_240hz.gif",
        [
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g94_pr3_60_b103" / "HarnessShot_25.933.png",
                    crop_box=crop_g94,
                    inset_scale=1.5,
                    accent=C_60,
                    inset_label="1.5x Footwork Stride",
                ),
                "Bug G-94 (3rd-Person Turn) — Viblivion 60 Hz",
                "dx=16 px/frame -> wide turning footwork stride (main #103)",
                C_60,
            ),
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g94_pr3_240_b103" / "HarnessShot_25.933.png",
                    crop_box=crop_g94,
                    inset_scale=1.5,
                    accent=C_BASE,
                    inset_label="1.5x Footwork Stride",
                ),
                "Bug G-94 — main 240 Hz (BEFORE PR3)",
                "dx=4 px/frame -> fPCTurnScale 4x small, narrow stance (#103)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g94_pr3_240_pr3" / "HarnessShot_25.933.png",
                    crop_box=crop_g94,
                    inset_scale=1.5,
                    accent=C_FIXED,
                    inset_label="1.5x Footwork Stride",
                ),
                "Bug G-94 — PR3 240 Hz (AFTER Fix)",
                "Wide footwork stride restored (6,121 px crop diff, #110)",
                C_FIXED,
            ),
        ],
    )

    # 7. G-95: UpdateChaseCamera exponential follow lag (PR3 isolated #103 vs #110)
    make_triptych_and_blink(
        ISSUES_DIR / "G-95" / "triptych_chase_camera_lag_240hz.png",
        ISSUES_DIR / "G-95" / "blink_chase_camera_lag_240hz.gif",
        [
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g95_pr3_60_b103" / "HarnessShot_26.313.png",
                    vline_x=50,
                ),
                "Bug G-95 (Chase Camera) — Viblivion 60 Hz",
                "Brazier flame aligned at dashed marker X=50 px (main #103)",
                C_60,
            ),
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g95_pr3_240_b103" / "HarnessShot_26.313.png",
                    vline_x=50,
                ),
                "Bug G-95 — main 240 Hz (BEFORE PR3)",
                "Linear k*dt lags -4 px right (38,451 px top-half diff, #103)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g95_pr3_240_pr3" / "HarnessShot_26.313.png",
                    vline_x=50,
                ),
                "Bug G-95 — PR3 240 Hz (AFTER Fix)",
                "0 px shift on marker (12,706 px top-half vs 60 Hz, #110)",
                C_FIXED,
            ),
        ],
    )

    # 8. G-96: NodeInFrustum stale GetTickCount() chart + persistent-NPC +4ms snap visual (#103 vs #111)
    make_g96_chart(ISSUES_DIR / "G-96" / "chart_frustum_stale_los_240hz.png")
    make_triptych_and_blink(
        ISSUES_DIR / "G-96" / "triptych_frustum_stale_los_240hz.png",
        ISSUES_DIR / "G-96" / "blink_frustum_stale_los_240hz.gif",
        [
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g96_ael_snap_240_b103" / "HarnessShot_11.004.png",
                ),
                "Bug G-96 — main 240 Hz (+4 ms After 180° Snap, BEFORE)",
                "Aelwin (00185fe1) in plain sight yet GetLOS = FALSE (3/5 snaps stale, #103)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g96_ael_snap_240_pr4" / "HarnessShot_11.004.png",
                ),
                "Bug G-96 — PR4 240 Hz (+4 ms After 180° Snap, AFTER)",
                "Frustum updated on snap frame: GetLOS = TRUE immediately (5/5 snaps, #111)",
                C_FIXED,
            ),
        ],
        gif_indices=(0, 1),
    )


if __name__ == "__main__":
    main()
