"""Generate reproducible Before/After/Retail triptychs, blink GIFs, and charts
for PR1-PR4 high-FPS physics issues (G-86, G-89, G-90, G-92, G-93, G-94, G-95, G-96).

All paths point to verified artifacts in E:\\ViblivionQA\\db\\vibqa.sqlite and
E:\\ViblivionQA\\scratch_probes\\var\\custom_probes.
"""

from __future__ import annotations

import json
import math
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


def make_g94_animated_gif(out_gif: Path, crop_g94: tuple[int, int, int, int]) -> None:
    times = [
        "32.547", "32.607", "32.667", "32.727", "32.787", "32.847",
        "32.907", "32.967", "33.027", "33.087", "33.147", "33.207",
        "33.267", "33.327", "33.387",
    ]
    frames: list[Image.Image] = []
    gap = 6
    for t in times:
        fn = f"HarnessShot_{t}.png"
        p60 = CUSTOM_PROBES / "g94_v7_60" / fn
        pb = CUSTOM_PROBES / "g94_v7_240_before" / fn
        pa = CUSTOM_PROBES / "g94_v7_240_after" / fn
        if not (p60.exists() and pb.exists() and pa.exists()):
            continue
        panels = [
            _banner_frame(
                _load_with_inset(
                    p60,
                    crop_box=crop_g94,
                    inset_pos=(14, 152),
                    inset_scale=2.2,
                    accent=C_60,
                    inset_label="2.2x Legs & Sandals",
                ),
                f"60 Hz Baseline (t={t}s)",
                "Full turning step cycle (clean PR #88 shadows)",
                C_60,
            ),
            _banner_frame(
                _load_with_inset(
                    pb,
                    crop_box=crop_g94,
                    inset_pos=(14, 152),
                    inset_scale=2.2,
                    accent=C_BASE,
                    inset_label="2.2x Legs & Sandals",
                ),
                f"240 Hz BEFORE Fix (t={t}s)",
                "fPCTurnScale 4x too small -> legs lag 4x behind",
                C_BASE,
            ),
            _banner_frame(
                _load_with_inset(
                    pa,
                    crop_box=crop_g94,
                    inset_pos=(14, 152),
                    inset_scale=2.2,
                    accent=C_FIXED,
                    inset_label="2.2x Legs & Sandals",
                ),
                f"240 Hz AFTER Fix (t={t}s)",
                "Full footwork stride restored matching 60 Hz",
                C_FIXED,
            ),
        ]
        w = sum(b.width for b in panels) + gap * 2
        h = max(b.height for b in panels)
        canvas = Image.new("RGB", (w, h), BG)
        x = 0
        for b in panels:
            canvas.paste(b, (x, 0))
            x += b.width + gap
        scaled = canvas.resize((int(round(w * 0.62)), int(round(h * 0.62))), Image.Resampling.LANCZOS)
        frames.append(scaled.quantize(colors=256, method=Image.Quantize.MEDIANCUT))
    if not frames:
        raise RuntimeError("No frames assembled for G-94 animated GIF")
    out_gif.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        out_gif,
        save_all=True,
        append_images=frames[1:],
        duration=110,
        loop=0,
        optimize=False,
    )
    size_kb = out_gif.stat().st_size // 1024
    print(f"Wrote {out_gif.relative_to(REPO_ROOT)} ({len(frames)} frames, {size_kb} KB)")


def make_g96_facegen_chart(out_png: Path) -> None:
    bef_raw = json.loads(
        (CUSTOM_PROBES / "g96_curve_before_b103" / "facegen_trace.json").read_text(encoding="utf-8")
    )
    aft_raw = json.loads(
        (CUSTOM_PROBES / "g96_curve_after_pr4" / "facegen_trace.json").read_text(encoding="utf-8")
    )

    def extract_sweep(rows: list[dict], ptr: str) -> list[dict]:
        sub = [r for r in rows if r["fg_ptr"] == ptr]
        return [r for r in sub if -44.99 < r["cur_head_h"] * 180.0 / math.pi < -12.0]

    bef = extract_sweep(bef_raw, "0x1fd8dc0e2d0")
    aft = extract_sweep(aft_raw, "0x241f66ad060")
    bef_deg = [r["cur_head_h"] * 180.0 / math.pi for r in bef]
    aft_deg = [r["cur_head_h"] * 180.0 / math.pi for r in aft]
    bef_t = [r["t_ms"] - bef[0]["t_ms"] for r in bef]
    aft_t = [r["t_ms"] - aft[0]["t_ms"] for r in aft]
    bef_step = [0.0] + [abs(bef_deg[i] - bef_deg[i - 1]) for i in range(1, len(bef_deg))]
    aft_step = [0.0] + [abs(aft_deg[i] - aft_deg[i - 1]) for i in range(1, len(aft_deg))]

    W, H = 1920, 920
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    draw.text(
        (48, 28),
        "Bug G-96: NPC Head & Eye Tracking 64 Hz Stutter vs Smooth 240 FPS (Real Tier-0 Trace)",
        fill=TEXT,
        font=_font(33, bold=True),
    )
    draw.text(
        (48, 74),
        (
            "Skingrad Guard (0002937e) tracking player strafing past at 240.0 FPS"
            " (no shim, no PNG stalls; 34 frames = 138 ms)"
        ),
        fill=MUTED,
        font=_font(20),
    )

    # Panel A (Left): Head Yaw Curve
    p1 = (48, 126, 940, 815)
    p2 = (980, 126, 1872, 815)
    for box, heading in [
        (p1, "A. NPC Head Yaw Angle (fCurrentHeadHeading) While Player Strafes Past"),
        (p2, "B. Frame-to-Frame Head Movement Step (|Delta Yaw| per 4.17 ms Frame)"),
    ]:
        draw.rounded_rectangle(box, radius=14, fill=PANEL_BG, outline=GRID, width=2)
        draw.text((box[0] + 24, box[1] + 18), heading, fill=TEXT, font=_font(22, bold=True))

    # Plot A coordinates
    ax0, ay0, ax1, ay1 = p1[0] + 92, p1[1] + 76, p1[2] - 36, p1[3] - 74
    max_t = 145.0
    y_min_a, y_max_a = -46.0, -10.0

    def pt_a(t_val: float, deg: float) -> tuple[float, float]:
        px = ax0 + (t_val / max_t) * (ax1 - ax0)
        py = ay0 + ((y_max_a - deg) / (y_max_a - y_min_a)) * (ay1 - ay0)
        return px, py

    for deg_tick in (-10, -15, -20, -25, -30, -35, -40, -45):
        _, gy = pt_a(0.0, float(deg_tick))
        draw.line((ax0, gy, ax1, gy), fill=GRID, width=1)
        draw.text((p1[0] + 18, gy - 10), f"{deg_tick:3d}°", fill=MUTED, font=_font(16))
    for t_tick in (0, 25, 50, 75, 100, 125):
        gx, _ = pt_a(float(t_tick), y_min_a)
        draw.line((gx, ay0, gx, ay1), fill=GRID, width=1)
        draw.text((gx - 18, ay1 + 10), f"{t_tick} ms", fill=MUTED, font=_font(16))
    draw.text(((ax0 + ax1) // 2 - 58, ay1 + 36), "Elapsed Time (ms)", fill=MUTED, font=_font(16))
    draw.rectangle((ax0, ay0, ax1, ay1), outline=(95, 110, 138), width=2)

    pts_bef = [pt_a(t, d) for t, d in zip(bef_t, bef_deg, strict=True)]
    pts_aft = [pt_a(t, d) for t, d in zip(aft_t, aft_deg, strict=True)]
    draw.line(pts_aft, fill=C_FIXED, width=4)
    draw.line(pts_bef, fill=C_BASE, width=4)
    for px, py in pts_aft:
        draw.ellipse((px - 4, py - 4, px + 4, py + 4), fill=C_FIXED)
    for px, py in pts_bef:
        draw.ellipse((px - 4, py - 4, px + 4, py + 4), fill=C_BASE)

    draw.rounded_rectangle(
        (ax0 + 18, ay1 - 92, ax0 + 496, ay1 - 14),
        radius=8,
        fill=BG,
        outline=GRID,
        width=1,
    )
    draw.line((ax0 + 32, ay1 - 68, ax0 + 70, ay1 - 68), fill=C_BASE, width=4)
    draw.text(
        (ax0 + 82, ay1 - 78),
        "Before: 64 Hz staircase (freezes 3 frames, snaps 3.7°)",
        fill=C_BASE,
        font=_font(15, bold=True),
    )
    draw.line((ax0 + 32, ay1 - 36, ax0 + 70, ay1 - 36), fill=C_FIXED, width=4)
    draw.text(
        (ax0 + 82, ay1 - 46),
        "After: Smooth every 4.17 ms (~0.96°/frame)",
        fill=C_FIXED,
        font=_font(15, bold=True),
    )

    # Plot B coordinates (per-frame step delta)
    bx0, by0, bx1, by1 = p2[0] + 92, p2[1] + 76, p2[2] - 36, p2[3] - 74
    n_steps = max(len(bef_step), len(aft_step)) - 1
    y_max_b = 5.0

    def pt_b(idx: int, step_val: float) -> tuple[float, float]:
        px = bx0 + ((idx - 0.5) / max(1, n_steps)) * (bx1 - bx0)
        py = by1 - (step_val / y_max_b) * (by1 - by0)
        return px, py

    for s_tick in (0.0, 1.0, 2.0, 3.0, 4.0):
        _, gy = pt_b(1, s_tick)
        draw.line((bx0, gy, bx1, gy), fill=GRID, width=1)
        draw.text((p2[0] + 22, gy - 10), f"{s_tick:.1f}°", fill=MUTED, font=_font(16))
    for i_tick in (5, 10, 15, 20, 25, 30):
        gx, _ = pt_b(i_tick, 0.0)
        draw.line((gx, by0, gx, by1), fill=GRID, width=1)
        draw.text((gx - 10, by1 + 10), str(i_tick), fill=MUTED, font=_font(16))
    draw.text(((bx0 + bx1) // 2 - 58, by1 + 36), "240 FPS Frame Index", fill=MUTED, font=_font(16))
    draw.rectangle((bx0, by0, bx1, by1), outline=(95, 110, 138), width=2)

    bar_w = max(4, int((bx1 - bx0) / max(1, n_steps) * 0.42))
    for idx in range(1, len(bef_step)):
        cx, top_y = pt_b(idx, bef_step[idx])
        draw.rectangle((cx - bar_w, top_y, cx, by1), fill=C_BASE)
    for idx in range(1, len(aft_step)):
        cx, top_y = pt_b(idx, aft_step[idx])
        draw.rectangle((cx, top_y, cx + bar_w, by1), fill=C_FIXED)

    zero_bef = sum(1 for x in bef_step[1:] if x == 0.0)
    zero_aft = sum(1 for x in aft_step[1:] if x == 0.0)
    draw.rounded_rectangle((bx0 + 18, by0 + 14, bx1 - 18, by0 + 96), radius=8, fill=BG, outline=GRID, width=1)
    n_bef = len(bef_step) - 1
    n_aft = len(aft_step) - 1
    draw.text(
        (bx0 + 34, by0 + 26),
        (
            f"Before Fix: {zero_bef}/{n_bef} frames frozen (0.00°) ->"
            f" snaps up to {max(bef_step):.2f}°/frame"
        ),
        fill=C_BASE,
        font=_font(17, bold=True),
    )
    draw.text(
        (bx0 + 34, by0 + 58),
        (
            f"After Fix:  {zero_aft}/{n_aft} frames frozen ->"
            f" steady ~0.96° every 4.17 ms (max {max(aft_step):.2f}°)"
        ),
        fill=C_FIXED,
        font=_font(17, bold=True),
    )

    draw.text(
        (48, 845),
        (
            "GetTickCount() freezes NPC head/eye rotation for 3 of every 4 frames at 240 FPS;"
            " appTimer.GetSeconds() restores smooth per-frame tracking."
        ),
        fill=TEXT,
        font=_font(20),
    )
    draw.text(
        (48, 878),
        (
            "Source: Win32 DebugActiveProcess on base-main-0b778b1 (est. 240.1 FPS)"
            " vs fix/high-fps-facegen-frustum-cache (est. 240.0 FPS)."
        ),
        fill=MUTED,
        font=_font(16),
    )
    out_png.parent.mkdir(parents=True, exist_ok=True)
    img.save(out_png)
    print(f"Wrote {out_png.relative_to(REPO_ROOT)}")


def make_g96_chart(out_png: Path) -> None:
    W, H = 1920, 960
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)

    draw.text(
        (48, 28),
        "Bug G-96: NodeInFrustum GetTickCount() Stale Culling (240 FPS Tier-0)",
        fill=TEXT,
        font=_font(33, bold=True),
    )
    draw.text(
        (48, 74),
        "player.GetLOS vs spawned Skingrad Guard (0002937e, d=250 u) after "
        "'Heading 270 -> Heading 90' (main vs PR #101).",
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
            "Baseline main 240 Hz (BEFORE — 3/5 snaps fail at +8 ms)",
            snaps_before,
            C_BASE,
            (48, 136, 940, H - 52),
        ),
        (
            "PR #101 240 Hz (AFTER — 5/5 snaps pass at +8 ms, 25/25)",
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
    # 1. G-86: Long-range high-arc arrow drop (Base #107 vs unified PR #92 #108, Retail #7717)
    crop_g86 = (290, 94, 372, 312)
    make_triptych_and_blink(
        ISSUES_DIR / "G-86" / "triptych_arrow_long_drop_240hz.png",
        ISSUES_DIR / "G-86" / "blink_arrow_long_drop_240hz.gif",
        [
            (
                _load_with_inset(
                    _run_shot(7717, 5468),
                    crop_box=crop_g86,
                    inset_pos=(12, 12),
                    inset_scale=1.65,
                    accent=C_60,
                    inset_label="1.65x Target & Gap",
                    hline_y=272,
                ),
                "Bug G-86 (Arrow Drop) — Retail 60 Hz",
                "Pins center of top beam cleanly above y=272 (7,288 u, R#7717)",
                C_60,
            ),
            (
                _load_with_inset(
                    _run_shot(7718, 5468),
                    crop_box=crop_g86,
                    inset_pos=(12, 12),
                    inset_scale=1.65,
                    accent=C_BASE,
                    inset_label="1.65x Target & Gap",
                    hline_y=272,
                ),
                "Bug G-86 — Base 240 Hz (BEFORE)",
                "Misses top beam -> drops onto bridge below y=272 (V#7718)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    _run_shot(7719, 5468),
                    crop_box=crop_g86,
                    inset_pos=(12, 12),
                    inset_scale=1.65,
                    accent=C_FIXED,
                    inset_label="1.65x Target & Gap",
                    hline_y=272,
                ),
                "Bug G-86 — PR #92 240 Hz (AFTER Fix)",
                "Restored onto top beam at 60 Hz parity (841 px diff, V#7719)",
                C_FIXED,
            ),
        ],
    )

    # 1b. G-87: Water surface settle (Base #107 vs unified PR #92 #108, Retail #6171)
    crop_g87 = (35, 315, 200, 395)
    make_triptych_and_blink(
        ISSUES_DIR / "G-87" / "triptych_water_surface_settle_240hz.png",
        ISSUES_DIR / "G-87" / "blink_water_surface_settle_240hz.gif",
        [
            (
                _load_with_inset(
                    _run_shot(6171, 2296),
                    crop_box=crop_g87,
                    inset_pos=(14, 14),
                    inset_scale=1.65,
                    accent=C_60,
                    inset_label="1.65x Shoreline Level",
                    hline_y=325,
                ),
                "Bug G-87 (Water Settle) — Retail 60 Hz",
                "Surface treading equilibrium Z = -33.09 u @ 1.47 s (R#6171)",
                C_60,
            ),
            (
                _load_with_inset(
                    _run_shot(7588, 2296),
                    crop_box=crop_g87,
                    inset_pos=(14, 14),
                    inset_scale=1.65,
                    accent=C_BASE,
                    inset_label="1.65x Shoreline Level",
                    hline_y=325,
                ),
                "Bug G-87 — Base 240 Hz (BEFORE)",
                "4x slower settle: Z = -23.87 u (+9.22 u too high, V#7588)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    _run_shot(7590, 2296),
                    crop_box=crop_g87,
                    inset_pos=(14, 14),
                    inset_scale=1.65,
                    accent=C_FIXED,
                    inset_label="1.65x Shoreline Level",
                    hline_y=325,
                ),
                "Bug G-87 — PR #92 240 Hz (AFTER Fix)",
                "Z = -33.19 u parity with 60 Hz Retail (31,777 vs 59,478 px, V#7590)",
                C_FIXED,
            ),
        ],
    )

    # 1c. G-88: Head-on actor pushing (Base #107 vs unified PR #92 #108, Retail #7185)
    make_triptych_and_blink(
        ISSUES_DIR / "G-88" / "triptych_actor_push_240hz.png",
        ISSUES_DIR / "G-88" / "blink_actor_push_240hz.gif",
        [
            (
                _load_with_inset(_run_shot(7185, 5220), hline_y=53),
                "Bug G-88 (NPC Pushing) — Retail 60 Hz",
                "Full 0.90s push along Talos Bridge (tower top at Y=53, R#7185)",
                C_60,
            ),
            (
                _load_with_inset(_run_shot(7577, 5220), hline_y=53),
                "Bug G-88 — Base 240 Hz (BEFORE)",
                "42% shorter push (123.05 u; tower smaller below Y=53, V#7577)",
                C_BASE,
            ),
            (
                _load_with_inset(_run_shot(7581, 5220), hline_y=53),
                "Bug G-88 — PR #92 240 Hz (AFTER Fix)",
                "Restored 209.90 u push matching 60 Hz & Retail at Y=53 (V#7581)",
                C_FIXED,
            ),
        ],
    )

    # 2. G-89: Slow creep stillness trap (Base #107 vs unified PR #92 #108, Retail #7522)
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
                "Bug G-89 — Base 240 Hz (BEFORE)",
                "bStill freezes slow speed (dX = -4.99 u, 85% stuck, V#7543)",
                C_BASE,
            ),
            (
                _load_with_inset(_run_shot(7547, 3640)),
                "Bug G-89 — PR #92 240 Hz (AFTER Fix)",
                "Full forward creep restored (dX = -33.98 u vs 60 Hz, V#7547)",
                C_FIXED,
            ),
        ],
    )

    # 3. G-90: Knockdown ragdoll & weapon force (main #103 vs Fixed #109, Retail #7527)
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
                "Bug G-90 — main 240 Hz (BEFORE)",
                "Weapon force skipped -> flung midair (27,139 px vs R, V#7531)",
                C_BASE,
            ),
            (
                _load_with_inset(_run_shot(7534, 2503)),
                "Bug G-90 — Fixed 240 Hz (AFTER)",
                "Clean knee collapse matching 60 Hz (27,634 px vs Before, V#7534)",
                C_FIXED,
            ),
        ],
    )

    # 4. G-92: Telekinesis / Z-Grab spring stiffness (main #103 vs Fixed #109, Retail #7523)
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
                    inset_label="1.65x Iron Cuirass Hold",
                ),
                "Bug G-92 (Z-Grab Spring) — Retail 60 Hz",
                "Iron Cuirass held high near crosshair (R#7523)",
                C_60,
            ),
            (
                _load_with_inset(
                    _run_shot(7539, 2990),
                    crop_box=crop_g92,
                    inset_scale=1.65,
                    accent=C_BASE,
                    inset_label="1.65x Iron Cuirass Hold",
                ),
                "Bug G-92 — main 240 Hz bInterp=0 (BEFORE)",
                "Unscaled spring sags low (5,372 px vs Retail, V#7539)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    _run_shot(7545, 2990),
                    crop_box=crop_g92,
                    inset_scale=1.65,
                    accent=C_FIXED,
                    inset_label="1.65x Iron Cuirass Hold",
                ),
                "Bug G-92 — Fixed 240 Hz bInterp=0 (AFTER)",
                "Lifted back to Retail parity (0 px vs bInterp=1, V#7545)",
                C_FIXED,
            ),
        ],
    )

    # 5a. G-93: Midair landing hover-ooze (Base #107 vs unified PR #92 #108, Retail #7524)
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
                "Bug G-93a — Base 240 Hz (BEFORE)",
                "Still hovering +6.26 u mid-1.04s ooze (tower lower, V#7553)",
                C_BASE,
            ),
            (
                _load_with_inset(_run_shot(7555, 2477), hline_y=127),
                "Bug G-93a — PR #92 240 Hz (AFTER Fix)",
                "Clean touchdown dZ = 0.00 u matching Retail (V#7555)",
                C_FIXED,
            ),
        ],
    )

    # 5b. G-93: Walkable uphill slope drift (Base #107 vs unified PR #92 #108, Retail #7741, unobstructed Weye hillside)
    make_triptych_and_blink(
        ISSUES_DIR / "G-93" / "triptych_slope_uphill_240hz.png",
        ISSUES_DIR / "G-93" / "blink_slope_uphill_240hz.gif",
        [
            (
                _load_with_inset(_run_shot(7741, 3174), hline_y=168),
                "Bug G-93b (Uphill Slope) — Retail 60 Hz",
                "Open Weye hillside climb after 4.0 s: X=1953.33, Z=431.18 (R#7741)",
                C_60,
            ),
            (
                _load_with_inset(_run_shot(7743, 3174), hline_y=168),
                "Bug G-93b — Base 240 Hz (BEFORE)",
                "Overshoots +18.08 u uphill (+13.21 u Z, rock drops below line, V#7743)",
                C_BASE,
            ),
            (
                _load_with_inset(_run_shot(7745, 3174), hline_y=168),
                "Bug G-93b — PR #92 240 Hz (AFTER Fix)",
                "93.1% X / 95.6% Z drift removed (X=1952.08, Z=431.76, V#7745)",
                C_FIXED,
            ),
        ],
    )

    # 6. G-94: 3rd-person turn-in-place footwork (PR #88 shadow-clean, g94_v7 + 2.2x footwork zoom)
    crop_g94 = (275, 326, 365, 466)
    g94_trip_panels = [
        (
            _load_with_inset(
                CUSTOM_PROBES / "g94_v7_60" / "HarnessShot_32.967.png",
                crop_box=crop_g94,
                inset_pos=(14, 152),
                inset_scale=2.2,
                accent=C_60,
                inset_label="2.2x Legs & Sandals",
            ),
            "Bug G-94 (3rd-Person Turn) — Viblivion 60 Hz",
            "dx=32 px/frame -> left heel lifted mid-stride (PR #88 shadows)",
            C_60,
        ),
        (
            _load_with_inset(
                CUSTOM_PROBES / "g94_v7_240_before" / "HarnessShot_32.967.png",
                crop_box=crop_g94,
                inset_pos=(14, 152),
                inset_scale=2.2,
                accent=C_BASE,
                inset_label="2.2x Legs & Sandals",
            ),
            "Bug G-94 — 240 Hz (BEFORE)",
            "dx=8 px/frame -> stride lags 4x behind (6,340 px crop delta)",
            C_BASE,
        ),
        (
            _load_with_inset(
                CUSTOM_PROBES / "g94_v7_240_after" / "HarnessShot_32.967.png",
                crop_box=crop_g94,
                inset_pos=(14, 152),
                inset_scale=2.2,
                accent=C_FIXED,
                inset_label="2.2x Legs & Sandals",
            ),
            "Bug G-94 — Fixed 240 Hz (AFTER)",
            "Full stepping pose restored: left foot raised matching 60 Hz",
            C_FIXED,
        ),
    ]
    # Write static peak-stride triptych, plus multi-frame animated turn sequence GIF
    g94_dummy_gif = ISSUES_DIR / "G-94" / "_tmp_blink.gif"
    make_triptych_and_blink(
        ISSUES_DIR / "G-94" / "triptych_3p_turn_in_place_240hz.png",
        g94_dummy_gif,
        g94_trip_panels,
    )
    g94_dummy_gif.unlink(missing_ok=True)
    make_g94_animated_gif(
        ISSUES_DIR / "G-94" / "blink_3p_turn_in_place_240hz.gif",
        crop_g94,
    )

    # 7. G-95: UpdateChaseCamera exponential follow lag (PR #88 shadow-clean, 21 px lag vs -1 px parity)
    crop_g95 = (225, 225, 345, 345)
    make_triptych_and_blink(
        ISSUES_DIR / "G-95" / "triptych_chase_camera_lag_240hz.png",
        ISSUES_DIR / "G-95" / "blink_chase_camera_lag_240hz.gif",
        [
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g95_pr88_60" / "HarnessShot_23.613.png",
                    crop_box=crop_g95,
                    inset_pos=(14, 14),
                    inset_scale=1.8,
                    accent=C_60,
                    inset_label="1.8x Brazier X=263",
                    vline_x=263,
                ),
                "Bug G-95 (Chase Camera) — Viblivion 60 Hz",
                "Brazier flame centered on dashed X=263 px (clean PR #88 shadows)",
                C_60,
            ),
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g95_pr88_240_before" / "HarnessShot_23.613.png",
                    crop_box=crop_g95,
                    inset_pos=(14, 14),
                    inset_scale=1.8,
                    accent=C_BASE,
                    inset_label="1.8x Brazier X=263",
                    vline_x=263,
                ),
                "Bug G-95 — 240 Hz (BEFORE)",
                "Linear k*dt lags behind: brazier shifted +17 px (+21 px scene lag)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g95_pr88_240_after" / "HarnessShot_23.613.png",
                    crop_box=crop_g95,
                    inset_pos=(14, 14),
                    inset_scale=1.8,
                    accent=C_FIXED,
                    inset_label="1.8x Brazier X=263",
                    vline_x=263,
                ),
                "Bug G-95 — Fixed 240 Hz (AFTER)",
                "1 - exp(-k*dt): brazier back on X=263 px (-0.3 px / -1 px scene)",
                C_FIXED,
            ),
        ],
    )

    # 8. G-85: Gas Trap continuous DPS with low max HP (10 HP) & 2.8x HUD health-bar zoom
    crop_g85 = (36, 412, 152, 468)
    make_triptych_and_blink(
        ISSUES_DIR / "G-85" / "triptych_gas_trap_dps_240hz.png",
        ISSUES_DIR / "G-85" / "blink_gas_trap_dps_240hz.gif",
        [
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g85_vis7_60" / "HarnessShot_19.563.png",
                    crop_box=crop_g85,
                    inset_pos=(14, 240),
                    inset_scale=2.8,
                    accent=C_60,
                    inset_label="2.8x HUD Health Bar",
                ),
                "Bug G-85 (Gas Trap DPS) — Viblivion 60 Hz",
                "70.5% drained (2.95 / 10.00 HP left, 23 px red bar)",
                C_60,
            ),
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g85_vis7_240_before" / "HarnessShot_19.563.png",
                    crop_box=crop_g85,
                    inset_pos=(14, 240),
                    inset_scale=2.8,
                    accent=C_BASE,
                    inset_label="2.8x HUD Health Bar",
                ),
                "Bug G-85 — 240 Hz (BEFORE)",
                "Only 23.5% drained (7.65 / 10.00 HP left — 3x too weak, 56 px bar)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g85_vis7_240_after" / "HarnessShot_19.563.png",
                    crop_box=crop_g85,
                    inset_pos=(14, 240),
                    inset_scale=2.8,
                    accent=C_FIXED,
                    inset_label="2.8x HUD Health Bar",
                ),
                "Bug G-85 — Fixed 240 Hz (AFTER)",
                "70.4% drained (2.96 / 10.00 HP left — 23 px bar matches 60 Hz)",
                C_FIXED,
            ),
        ],
    )

    # 9. G-96: NodeInFrustum chart + FaceGen 240 FPS head-tracking staircase chart + pinned NPC snap visual
    make_g96_chart(ISSUES_DIR / "G-96" / "chart_frustum_stale_los_240hz.png")
    make_g96_facegen_chart(ISSUES_DIR / "G-96" / "chart_facegen_head_tracking_240hz.png")
    make_triptych_and_blink(
        ISSUES_DIR / "G-96" / "triptych_frustum_stale_los_240hz.png",
        ISSUES_DIR / "G-96" / "blink_frustum_stale_los_240hz.gif",
        [
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g96_ael_pin_240_b103" / "HarnessShot_49.404.png",
                ),
                "Bug G-96 — main 240 Hz (+4 ms After 180° Snap, BEFORE)",
                "Aelwin (00185fe1) pinned dead-center yet GetLOS = FALSE (5/5 snaps fail)",
                C_BASE,
            ),
            (
                _load_with_inset(
                    CUSTOM_PROBES / "g96_ael_pin_240_pr4" / "HarnessShot_49.404.png",
                ),
                "Bug G-96 — Fixed 240 Hz (+4 ms After 180° Snap, AFTER)",
                "Frustum updated on snap frame: GetLOS = TRUE immediately (PR #101, 5/5 snaps)",
                C_FIXED,
            ),
        ],
        gif_indices=(0, 1),
    )


if __name__ == "__main__":
    main()
