"""Generate Before / After / Retail trajectory plots (PNG) and blink GIFs for High-FPS Physics report."""

from __future__ import annotations

import argparse
import json
import sqlite3
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

from vibqa.compare.state_diff import parse_shim_state_jsonl

BG = (18, 22, 30)
PANEL_BG = (26, 32, 44)
GRID = (48, 58, 78)
TEXT = (235, 240, 248)
MUTED = (165, 176, 196)
C_60 = (86, 180, 233)       # Sky blue: 60 Hz Reference / Retail
C_BASE = (235, 87, 87)      # Coral red: Baseline 240 Hz (Buggy)
C_FIXED = (46, 204, 113)    # Emerald green: Fixed 240 Hz
C_VRR = (241, 196, 15)      # Gold: Fixed VRR


def _font(size: int, *, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        ["C:/Windows/Fonts/segoeuib.ttf", "C:/Windows/Fonts/arialbd.ttf"]
        if bold
        else ["C:/Windows/Fonts/segoeui.ttf", "C:/Windows/Fonts/arial.ttf"]
    )
    for p in candidates:
        if Path(p).is_file():
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def _artifact_dir(conn: sqlite3.Connection, run_id: int) -> Path:
    row = conn.execute("SELECT artifact_dir FROM runs WHERE id=?", (int(run_id),)).fetchone()
    if not row:
        raise KeyError(f"Run #{run_id} not found")
    return Path(str(row[0]))


def _draw_line_chart(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    *,
    title: str,
    x_label: str,
    y_label: str,
    series: list[tuple[str, list[tuple[float, float]], tuple[int, int, int], int]],
    y_range: tuple[float, float] | None = None,
) -> None:
    x0, y0, x1, y1 = box
    draw.rounded_rectangle(box, radius=14, fill=PANEL_BG, outline=GRID, width=2)
    f_title = _font(28, bold=True)
    f_lbl = _font(21)
    f_tick = _font(19)

    draw.text((x0 + 28, y0 + 18), title, fill=TEXT, font=f_title)

    px0, py0 = x0 + 115, y0 + 78
    px1, py1 = x1 - 36, y1 - 78
    draw.rectangle((px0, py0, px1, py1), outline=GRID, width=2)

    all_pts = [pt for _, pts, _, _ in series for pt in pts]
    if not all_pts:
        return
    xmin = min(p[0] for p in all_pts)
    xmax = max(p[0] for p in all_pts)
    if xmax <= xmin:
        xmax = xmin + 1.0
    if y_range is not None:
        ymin, ymax = y_range
    else:
        ymin = min(p[1] for p in all_pts)
        ymax = max(p[1] for p in all_pts)
        pad = max(1.0, (ymax - ymin) * 0.08)
        ymin -= pad
        ymax += pad

    for i in range(6):
        frac = i / 5.0
        gy = int(round(py1 - frac * (py1 - py0)))
        yv = ymin + frac * (ymax - ymin)
        draw.line((px0, gy, px1, gy), fill=GRID, width=1)
        draw.text((x0 + 18, gy - 11), f"{yv:7.1f}", fill=MUTED, font=f_tick)

        gx = int(round(px0 + frac * (px1 - px0)))
        xv = xmin + frac * (xmax - xmin)
        draw.line((gx, py0, gx, py1), fill=GRID, width=1)
        draw.text((gx - 18, py1 + 10), f"{xv:.2f}s", fill=MUTED, font=f_tick)

    draw.text(((px0 + px1) // 2 - 90, y1 - 38), x_label, fill=MUTED, font=f_lbl)
    draw.text((x0 + 24, py0 - 30), y_label, fill=MUTED, font=f_tick)

    def to_px(xv: float, yv: float) -> tuple[int, int]:
        tx = (xv - xmin) / (xmax - xmin)
        ty = (yv - ymin) / (ymax - ymin)
        return (
            int(round(px0 + tx * (px1 - px0))),
            int(round(py1 - ty * (py1 - py0))),
        )

    for _, pts, color, width in series:
        if len(pts) >= 2:
            coords = [to_px(px, py) for px, py in pts]
            draw.line(coords, fill=color, width=width, joint="curve")

    # Legend inside top-right of plot
    lx = px1 - 450
    ly = py0 + 16
    draw.rounded_rectangle(
        (lx - 14, ly - 10, px1 - 14, ly + 34 * len(series) + 4),
        radius=10,
        fill=(20, 25, 35),
        outline=GRID,
        width=2,
    )
    for idx, (name, _, color, _) in enumerate(series):
        cy = ly + idx * 34 + 12
        draw.line((lx, cy, lx + 36, cy), fill=color, width=6)
        draw.text((lx + 48, cy - 13), name, fill=TEXT, font=f_tick)


def _extract_trap_hp_loss(sc_entry: dict[str, Any], rate: str) -> tuple[float, float]:
    """Return (gas_hp_lost, barrier_hp_lost) from 560.0 max HP."""
    con = ((sc_entry.get("domain_probes") or {}).get(rate) or {}).get("console_values") or []
    hp_vals = [float(v) for k, v in con if "Health" in str(k)]
    gas_loss = round(560.0 - hp_vals[0], 2) if len(hp_vals) >= 1 else 0.0
    bar_loss = round(560.0 - hp_vals[1], 2) if len(hp_vals) >= 2 else 0.0
    return gas_loss, bar_loss


def generate_traps_bar_chart(
    base_rep: dict[str, Any],
    fixed_rep: dict[str, Any],
    out_png: Path,
) -> None:
    W, H = 2200, 1150
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    f_h1 = _font(36, bold=True)
    f_sub = _font(23)
    f_lbl = _font(21, bold=True)
    f_val = _font(20, bold=True)

    draw.text(
        (48, 30),
        "Bug A-1: Continuous Trap DPS & Barrier Damage Across Framerates (Before vs After)",
        fill=TEXT,
        font=f_h1,
    )
    draw.text(
        (48, 78),
        (
            "TESTrapListener steps with Havok while Actor::DoTrap previously multiplied "
            "continuous damage/pushback by per-frame appTimer.GetSeconds() (25% DPS at 240 Hz)."
        ),
        fill=MUTED,
        font=f_sub,
    )

    for col, (ikey, title_sfx) in enumerate(
        [
            ("interp_1", "Shipping Default (bPhysicsInterpolation = 1)"),
            ("interp_0", "Raw Step Mode (bPhysicsInterpolation = 0)"),
        ]
    ):
        x0 = 48 + col * 1068
        y0 = 135
        x1 = x0 + 1036
        y1 = H - 48
        draw.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=PANEL_BG, outline=GRID, width=2)
        draw.text(
            (x0 + 28, y0 + 20),
            f"ARTrapGasCloud01 Damage — {title_sfx}",
            fill=TEXT,
            font=_font(26, bold=True),
        )

        b_sc = base_rep["results"][ikey]["s_phys_traps_dps_pushback_ragdoll"]
        f_sc = fixed_rep["results"][ikey]["s_phys_traps_dps_pushback_ragdoll"]

        rates = ["60hz", "90hz", "120hz", "144hz", "240hz", "vrr"]
        px0, py0 = x0 + 100, y0 + 95
        px1, py1 = x1 - 40, y1 - 95
        ymax = 7.5
        for i in range(6):
            yv = i * 1.5
            gy = int(round(py1 - (yv / ymax) * (py1 - py0)))
            draw.line((px0, gy, px1, gy), fill=GRID, width=1)
            draw.text((x0 + 24, gy - 12), f"{yv:.1f} HP", fill=MUTED, font=_font(19))

        ref_gas, _ = _extract_trap_hp_loss(f_sc, "60hz")
        gy_ref = int(round(py1 - (ref_gas / ymax) * (py1 - py0)))
        draw.line((px0, gy_ref, px1, gy_ref), fill=C_60, width=3)

        slot_w = (px1 - px0) / len(rates)
        for idx, r in enumerate(rates):
            b_gas, _ = _extract_trap_hp_loss(b_sc, r)
            f_gas, _ = _extract_trap_hp_loss(f_sc, r)
            cx = px0 + (idx + 0.5) * slot_w
            bw = slot_w * 0.30

            by_top = int(round(py1 - (b_gas / ymax) * (py1 - py0)))
            fy_top = int(round(py1 - (f_gas / ymax) * (py1 - py0)))
            b_col = C_60 if r == "60hz" else C_BASE
            f_col = C_60 if r == "60hz" else C_FIXED

            draw.rectangle((int(cx - bw - 4), by_top, int(cx - 4), py1), fill=b_col)
            draw.rectangle((int(cx + 4), fy_top, int(cx + bw + 4), py1), fill=f_col)
            draw.text((int(cx - bw - 6), by_top - 28), f"{b_gas:.2f}", fill=b_col, font=f_val)
            draw.text((int(cx + 4), fy_top - 28), f"{f_gas:.2f}", fill=f_col, font=f_val)
            lbl = r.upper().replace("HZ", " Hz")
            draw.text((int(cx - 32), py1 + 16), lbl, fill=TEXT, font=f_lbl)

        # Legend
        lx = px0 + 18
        ly = py0 + 10
        for j, (nm, cl) in enumerate(
            [
                ("60 Hz Parity Target (~6.06 HP)", C_60),
                ("Baseline (Before Fix)", C_BASE),
                ("Fixed Build (After Fix)", C_FIXED),
            ]
        ):
            draw.rectangle((lx + j * 305, ly, lx + j * 305 + 24, ly + 22), fill=cl)
            draw.text((lx + j * 305 + 32, ly - 2), nm, fill=TEXT, font=_font(19))

    out = img.resize((W // 2, H // 2), Image.Resampling.LANCZOS)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_png)


def generate_water_trajectory_plot(
    conn: sqlite3.Connection,
    base_rep: dict[str, Any],
    fixed_rep: dict[str, Any],
    out_png: Path,
) -> None:
    W, H = 2200, 1100
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw.text(
        (48, 28),
        "Bug A-3: Water Surface Buoyancy Settle & Underwater Dive Trajectory (60 Hz vs 240 Hz vs VRR)",
        fill=TEXT,
        font=_font(35, bold=True),
    )
    draw.text(
        (48, 76),
        (
            "Baseline 240 Hz settled 4x slower while treading water above float equilibrium "
            "(+10.08 u drift in 1.33s); Fixed 240 Hz & VRR match 60 Hz within 0.08 u."
        ),
        fill=MUTED,
        font=_font(23),
    )

    f_runs = fixed_rep["results"]["interp_1"]["s_water_swim_horse"]["run_ids"]
    b_runs = base_rep["results"]["interp_1"]["s_water_swim_horse"]["run_ids"]

    def _active_samples(rid: int) -> list[Any]:
        p = _artifact_dir(conn, rid) / "shim_state.jsonl"
        return [s for s in parse_shim_state_jsonl(p) if s.mode == 1]

    s60 = _active_samples(f_runs["60hz"])
    sb240 = _active_samples(b_runs["240hz"])
    sf240 = _active_samples(f_runs["240hz"])

    # Left panel: Surface buoyancy settle zoom (k=710..805 -> t=0..1.58s)
    k0, k1 = 710, 805
    t0_60 = k0 / 60.0
    pts_60_zoom = [((k / 60.0) - t0_60, s60[k].pos[2]) for k in range(k0, min(k1, len(s60)))]
    pts_b240_zoom = [
        ((i / 240.0) - t0_60, sb240[i].pos[2]) for i in range(4 * k0, min(4 * k1, len(sb240)), 2)
    ]
    pts_f240_zoom = [
        ((i / 240.0) - t0_60, sf240[i].pos[2]) for i in range(4 * k0, min(4 * k1, len(sf240)), 2)
    ]

    _draw_line_chart(
        draw,
        (48, 132, 1084, H - 48),
        title="Hands-Off Surface Settle (Z = -20 -> Float Equilibrium)",
        x_label="Elapsed Water Settle Time (s)",
        y_label="Player Z (u)",
        series=[
            ("60 Hz Reference", pts_60_zoom, C_60, 7),
            ("Baseline 240 Hz (+10.08 u drift)", pts_b240_zoom, C_BASE, 5),
            ("Fixed 240 Hz (-0.08 u error)", pts_f240_zoom, C_FIXED, 4),
        ],
    )

    # Right panel: Full water settle + underwater dive + resurface (before shore SetPos Z > 0)
    k2 = 1030
    pts_60_full = [
        ((k / 60.0) - t0_60, s60[k].pos[2])
        for k in range(k0, min(k2, len(s60)))
        if s60[k].pos[2] < 20.0
    ]
    pts_b240_full = [
        ((i / 240.0) - t0_60, sb240[i].pos[2])
        for i in range(4 * k0, min(4 * k2, len(sb240)), 4)
        if sb240[i].pos[2] < 20.0
    ]
    pts_f240_full = [
        ((i / 240.0) - t0_60, sf240[i].pos[2])
        for i in range(4 * k0, min(4 * k2, len(sf240)), 4)
        if sf240[i].pos[2] < 20.0
    ]

    _draw_line_chart(
        draw,
        (1116, 132, W - 48, H - 48),
        title="Full Settle -> Underwater Dive -> Jump Resurface",
        x_label="Elapsed Water Phase Time (s)",
        y_label="Player Z (u)",
        series=[
            ("60 Hz Reference", pts_60_full, C_60, 7),
            ("Baseline 240 Hz (Before)", pts_b240_full, C_BASE, 5),
            ("Fixed 240 Hz (After)", pts_f240_full, C_FIXED, 4),
        ],
    )

    out = img.resize((W // 2, H // 2), Image.Resampling.LANCZOS)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_png)


def generate_push_and_arrow_plot(
    conn: sqlite3.Connection,
    base_rep: dict[str, Any],
    fixed_rep: dict[str, Any],
    out_png: Path,
) -> None:
    W, H = 2200, 1100
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw.text(
        (48, 28),
        "Bug A-4: Head-On Actor-vs-Actor Pushing Trajectory Across Framerates (Before vs After)",
        fill=TEXT,
        font=_font(35, bold=True),
    )
    draw.text(
        (48, 76),
        (
            "characterInteractionCallback passed a fixed 0.01s VelocityMod duration that rejected "
            "refreshes for 2-3 frames above 100 FPS (~42% slower NPC pushing)."
        ),
        fill=MUTED,
        font=_font(23),
    )

    f_sc = fixed_rep["results"]["interp_1"]["s_phys_ballistic_arrow_drop_push_cam"]
    b_sc = base_rep["results"]["interp_1"]["s_phys_ballistic_arrow_drop_push_cam"]

    def _push_curve(run_id: int, fps: float) -> list[tuple[float, float]]:
        p = _artifact_dir(conn, run_id) / "shim_state.jsonl"
        samples = [s for s in parse_shim_state_jsonl(p) if s.mode == 1]
        # Locate start of X=6797..6800 pushing phase
        candidates = [
            i
            for i, s in enumerate(samples)
            if 6795.5 <= s.pos[0] <= 6801.0 and abs(s.pos[1] - 63424.0) < 5.0
        ]
        if not candidates:
            return []
        i0 = candidates[0]
        x_start = samples[i0].pos[0]
        for idx in candidates:
            if idx + int(fps * 0.35) < len(samples) and samples[idx + int(fps * 0.35)].pos[0] < 6755.0:
                i0 = idx
                x_start = samples[i0].pos[0]
                break
        n_frames = int(round(fps * 0.98))
        out_pts: list[tuple[float, float]] = []
        t_base = float(samples[i0].extra.get("active_t_sec", i0 / fps))
        for j in range(0, min(n_frames, len(samples) - i0), max(1, int(fps // 60))):
            s = samples[i0 + j]
            if s.pos[0] < 6200.0:
                break
            t_cur = float(s.extra.get("active_t_sec", (i0 + j) / fps)) - t_base
            out_pts.append((t_cur, max(0.0, x_start - s.pos[0])))
        return out_pts

    def _npc_pushed(entry: dict[str, Any], r: str) -> float:
        con = ((entry.get("domain_probes") or {}).get(r) or {}).get("console_values") or []
        xs = [float(v) for k, v in con if "GetPos: X" in str(k)]
        return round(6725.0 - xs[-1], 1) if xs else 0.0

    pts_60 = _push_curve(f_sc["run_ids"]["60hz"], 60.0)
    pts_b120 = _push_curve(b_sc["run_ids"]["120hz"], 120.0)
    pts_b240 = _push_curve(b_sc["run_ids"]["240hz"], 240.0)
    pts_f240 = _push_curve(f_sc["run_ids"]["240hz"], 240.0)
    d60 = _npc_pushed(f_sc, "60hz")
    db120 = _npc_pushed(b_sc, "120hz")
    db240 = _npc_pushed(b_sc, "240hz")
    df240 = _npc_pushed(f_sc, "240hz")

    _draw_line_chart(
        draw,
        (48, 132, 1290, H - 48),
        title="0.90s Head-On NPC Pushing Distance Along Talos Bridge (6797 -> West)",
        x_label="Push Duration (s)",
        y_label="Player Travel While Pushing (u)",
        y_range=(0.0, 275.0),
        series=[
            (f"60 Hz Reference ({d60:.1f} u NPC pushed)", pts_60, C_60, 7),
            (f"Baseline 120 Hz ({db120:.1f} u NPC pushed)", pts_b120, C_VRR, 4),
            (f"Baseline 240 Hz ({db240:.1f} u NPC pushed)", pts_b240, C_BASE, 5),
            (f"Fixed 240 Hz ({df240:.1f} u NPC pushed)", pts_f240, C_FIXED, 4),
        ],
    )

    # Right panel: NPC final pushed distance bar comparison across all 6 rates (60..240 Hz + VRR)
    x0, y0, x1, y1 = 1322, 132, W - 48, H - 48
    draw.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=PANEL_BG, outline=GRID, width=2)
    draw.text(
        (x0 + 26, y0 + 20),
        "NPC (00185fe1) Pushed Distance (incl. VRR)",
        fill=TEXT,
        font=_font(25, bold=True),
    )

    rates = ["60hz", "90hz", "120hz", "144hz", "240hz", "vrr"]
    px0, py0 = x0 + 92, y0 + 95
    px1, py1 = x1 - 28, y1 - 95
    ymax = 260.0
    for i in range(6):
        yv = i * 52.0
        gy = int(round(py1 - (yv / ymax) * (py1 - py0)))
        draw.line((px0, gy, px1, gy), fill=GRID, width=1)
        draw.text((x0 + 18, gy - 11), f"{yv:5.0f}u", fill=MUTED, font=_font(18))

    slot_w = (px1 - px0) / len(rates)
    for idx, r in enumerate(rates):
        bd = max(0.0, _npc_pushed(b_sc, r))
        fd = max(0.0, _npc_pushed(f_sc, r))
        cx = px0 + (idx + 0.5) * slot_w
        bw = slot_w * 0.30
        by_t = int(round(py1 - min(ymax, bd) / ymax * (py1 - py0)))
        fy_t = int(round(py1 - min(ymax, fd) / ymax * (py1 - py0)))
        b_cl = C_60 if r == "60hz" else C_BASE
        f_cl = C_60 if r == "60hz" else C_FIXED
        draw.rectangle((int(cx - bw - 3), by_t, int(cx - 3), py1), fill=b_cl)
        draw.rectangle((int(cx + 3), fy_t, int(cx + bw + 3), py1), fill=f_cl)
        draw.text((int(cx - bw - 8), by_t - 26), f"{bd:.0f}", fill=b_cl, font=_font(17, bold=True))
        draw.text((int(cx + 2), fy_t - 26), f"{fd:.0f}", fill=f_cl, font=_font(17, bold=True))
        lbl = r.upper().replace("HZ", "")
        draw.text((int(cx - 24), py1 + 14), lbl, fill=TEXT, font=_font(18, bold=True))

    out = img.resize((W // 2, H // 2), Image.Resampling.LANCZOS)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_png)


def generate_landing_and_slope_plot(
    conn: sqlite3.Connection,
    base_rep: dict[str, Any],
    fixed_rep: dict[str, Any],
    out_png: Path,
) -> None:
    W, H = 2200, 1100
    img = Image.new("RGB", (W, H), BG)
    draw = ImageDraw.Draw(img)
    draw.text(
        (48, 28),
        "Bug A-9: High-FPS Midair Landing Hover-Ooze & Walkable Slope Speed Drift (Before vs After)",
        fill=TEXT,
        font=_font(34, bold=True),
    )
    draw.text(
        (48, 76),
        (
            "SUPPORT2 transitions previously braked falls 8.7u in midair for ~1.05s at 240 Hz, and "
            "OnGround slope gravity drifted uphill speed by 11.6u."
        ),
        fill=MUTED,
        font=_font(23),
    )

    b_jmp = base_rep["results"]["interp_1"]["s_phys_jump_slope_fall_damage"]
    f_jmp = fixed_rep["results"]["interp_1"]["s_phys_jump_slope_fall_damage"]

    def _fall_touchdown_curve(run_id: int, fps: float) -> list[tuple[float, float]]:
        p = _artifact_dir(conn, run_id) / "shim_state.jsonl"
        samples = [s for s in parse_shim_state_jsonl(p) if s.mode == 1]
        i_peak = next((i for i, s in enumerate(samples) if s.pos[2] > 1900.0), 0)
        t0 = (
            float(samples[i_peak].extra["active_t_sec"])
            if "active_t_sec" in samples[i_peak].extra
            else (i_peak / fps)
        )
        pts: list[tuple[float, float]] = []
        for idx, s in enumerate(samples[i_peak:], start=i_peak):
            t_cur = float(s.extra["active_t_sec"]) if "active_t_sec" in s.extra else (idx / fps)
            t_rel = t_cur - t0
            if 1.65 <= t_rel <= 3.15 and 1022.0 <= s.pos[2] <= 1054.5:
                pts.append((t_rel, s.pos[2]))
        return pts

    pts_60 = _fall_touchdown_curve(f_jmp["run_ids"]["60hz"], 60.0)
    pts_b240 = _fall_touchdown_curve(b_jmp["run_ids"]["240hz"], 240.0)
    pts_f240 = _fall_touchdown_curve(f_jmp["run_ids"]["240hz"], 240.0)

    _draw_line_chart(
        draw,
        (48, 132, 1180, H - 48),
        title="Cliff Fall Touchdown Zoom (Z = 1950 -> 1023.90 Deck)",
        x_label="Time Since Fall Release (s)",
        y_label="Player Z (u)",
        y_range=(1022.5, 1055.0),
        series=[
            ("60 Hz Touchdown (1023.90 u at t=1.90s)", pts_60, C_60, 7),
            ("Baseline 240 Hz (1.05s hover-ooze at 1032.6 u)", pts_b240, C_BASE, 5),
            ("Fixed 240 Hz (clean touchdown 1023.90 u)", pts_f240, C_FIXED, 4),
        ],
    )

    # Right panel: Walkable slope climb drift on s_phys_mounted_horse_gallop_turn_jump_slope
    x0, y0, x1, y1 = 1212, 132, W - 48, H - 48
    draw.rounded_rectangle((x0, y0, x1, y1), radius=14, fill=PANEL_BG, outline=GRID, width=2)
    draw.text(
        (x0 + 26, y0 + 20),
        "Mounted Walkable Slope Climb Drift vs 60 Hz",
        fill=TEXT,
        font=_font(26, bold=True),
    )

    b_hrs = base_rep["results"]["interp_1"]["s_phys_mounted_horse_gallop_turn_jump_slope"]
    f_hrs = fixed_rep["results"]["interp_1"]["s_phys_mounted_horse_gallop_turn_jump_slope"]
    rates = ["90hz", "120hz", "144hz", "240hz", "vrr"]
    px0, py0 = x0 + 92, y0 + 95
    px1, py1 = x1 - 32, y1 - 95
    ymax = 14.0
    for i in range(6):
        yv = i * 2.8
        gy = int(round(py1 - (yv / ymax) * (py1 - py0)))
        draw.line((px0, gy, px1, gy), fill=GRID, width=1)
        draw.text((x0 + 18, gy - 11), f"{yv:4.1f}u", fill=MUTED, font=_font(18))

    slot_w = (px1 - px0) / len(rates)
    for idx, r in enumerate(rates):
        bd = float(
            (((b_hrs.get("trajectory_comparison") or {}).get("rates") or {}).get(r) or {}).get(
                "end_pos_drift", 0.0
            )
        )
        fd = float(
            (((f_hrs.get("trajectory_comparison") or {}).get("rates") or {}).get(r) or {}).get(
                "end_pos_drift", 0.0
            )
        )
        cx = px0 + (idx + 0.5) * slot_w
        bw = slot_w * 0.30
        by_t = int(round(py1 - min(ymax, bd) / ymax * (py1 - py0)))
        fy_t = int(round(py1 - min(ymax, fd) / ymax * (py1 - py0)))
        draw.rectangle((int(cx - bw - 3), by_t, int(cx - 3), py1), fill=C_BASE)
        draw.rectangle((int(cx + 3), fy_t, int(cx + bw + 3), py1), fill=C_FIXED)
        draw.text((int(cx - bw - 8), by_t - 26), f"{bd:.2f}", fill=C_BASE, font=_font(18, bold=True))
        draw.text((int(cx + 2), fy_t - 26), f"{fd:.2f}", fill=C_FIXED, font=_font(18, bold=True))
        lbl = r.upper().replace("HZ", " Hz")
        draw.text((int(cx - 30), py1 + 14), lbl, fill=TEXT, font=_font(19, bold=True))

    lx, ly = px0 + 16, py0 + 10
    for j, (nm, cl) in enumerate([("Baseline (Before Fix)", C_BASE), ("Fixed Build (After Fix)", C_FIXED)]):
        draw.rectangle((lx + j * 340, ly, lx + j * 340 + 24, ly + 22), fill=cl)
        draw.text((lx + j * 340 + 32, ly - 2), nm, fill=TEXT, font=_font(19))

    out = img.resize((W // 2, H // 2), Image.Resampling.LANCZOS)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    out.save(out_png)


def _banner_frame(img_path: Path, title: str, subtitle: str, accent: tuple[int, int, int]) -> Image.Image:
    im = Image.open(img_path).convert("RGB")
    w, h = im.size
    canvas = Image.new("RGB", (w, h + 76), BG)
    canvas.paste(im, (0, 76))
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 0, w, 74), fill=(20, 24, 34))
    draw.rectangle((0, 70, w, 76), fill=accent)
    draw.text((14, 10), title, fill=accent, font=_font(19, bold=True))
    draw.text((14, 39), subtitle, fill=TEXT, font=_font(16))
    return canvas


def generate_blink_and_triptych_gif(
    retail_png: Path,
    base_png: Path,
    fixed_png: Path,
    *,
    bug_tag: str,
    retail_sub: str,
    base_sub: str,
    fixed_sub: str,
    out_gif: Path,
    out_triptych_png: Path,
) -> None:
    f_ret = _banner_frame(retail_png, f"{bug_tag} — Retail 60 Hz Oracle", retail_sub, C_60)
    f_bas = _banner_frame(base_png, f"{bug_tag} — Baseline 240 Hz (BEFORE)", base_sub, C_BASE)
    f_fix = _banner_frame(fixed_png, f"{bug_tag} — Fixed 240 Hz (AFTER)", fixed_sub, C_FIXED)

    # Save side-by-side 3-way PNG
    fw, fh = f_ret.size
    trip = Image.new("RGB", (fw * 3 + 24, fh + 16), BG)
    trip.paste(f_ret, (6, 8))
    trip.paste(f_bas, (fw + 12, 8))
    trip.paste(f_fix, (fw * 2 + 18, 8))
    out_triptych_png.parent.mkdir(parents=True, exist_ok=True)
    trip.save(out_triptych_png)

    # Save animated blink GIF alternating Baseline 240 Hz -> Fixed 240 Hz -> Retail 60 Hz
    frames = [
        f_bas.quantize(colors=256, method=Image.Quantize.MEDIANCUT),
        f_fix.quantize(colors=256, method=Image.Quantize.MEDIANCUT),
        f_ret.quantize(colors=256, method=Image.Quantize.MEDIANCUT),
    ]
    out_gif.parent.mkdir(parents=True, exist_ok=True)
    frames[0].save(
        out_gif,
        save_all=True,
        append_images=frames[1:],
        duration=[950, 950, 950],
        loop=0,
    )


def _asset_path(out_dir: Path | None, issues_dir: Path, issue_id: str, filename: str) -> Path:
    if out_dir is not None:
        return out_dir / filename
    return issues_dir / issue_id / filename


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Generate Phase 4 high-FPS physics plots & blink GIFs")
    ap.add_argument("--db", type=Path, required=True)
    ap.add_argument("--baseline-json", type=Path, required=True)
    ap.add_argument("--fixed-json", type=Path, required=True)
    ap.add_argument(
        "--issues-dir",
        type=Path,
        default=Path("docs/issues"),
        help="Root per-issue dossier directory (default: docs/issues); used when --out-dir is omitted.",
    )
    ap.add_argument(
        "--out-dir",
        type=Path,
        default=None,
        help=(
            "Optional flat output directory for all assets "
            "(overrides per-issue placement under --issues-dir)."
        ),
    )
    args = ap.parse_args(argv)

    base_rep = json.loads(args.baseline_json.read_text(encoding="utf-8"))
    fixed_rep = json.loads(args.fixed_json.read_text(encoding="utf-8"))
    out_dir: Path | None = Path(args.out_dir) if args.out_dir is not None else None
    issues_dir = Path(args.issues_dir)
    if out_dir is not None:
        out_dir.mkdir(parents=True, exist_ok=True)
    else:
        issues_dir.mkdir(parents=True, exist_ok=True)

    conn = sqlite3.connect(args.db)
    try:
        generate_traps_bar_chart(
            base_rep,
            fixed_rep,
            _asset_path(out_dir, issues_dir, "G-85", "plot_continuous_traps_dps.png"),
        )
        generate_water_trajectory_plot(
            conn,
            base_rep,
            fixed_rep,
            _asset_path(out_dir, issues_dir, "G-87", "plot_water_surface_settle_dive.png"),
        )
        generate_push_and_arrow_plot(
            conn,
            base_rep,
            fixed_rep,
            _asset_path(out_dir, issues_dir, "G-88", "plot_actor_pushing_distance.png"),
        )
        generate_landing_and_slope_plot(
            conn,
            base_rep,
            fixed_rep,
            _asset_path(out_dir, issues_dir, "G-93", "plot_landing_hover_ooze_and_slope.png"),
        )

        # 1. Continuous Gas Trap HUD HP Drain Blink GIF + Triptych
        trp_b = base_rep["results"]["interp_1"]["s_phys_traps_dps_pushback_ragdoll"]
        trp_f = fixed_rep["results"]["interp_1"]["s_phys_traps_dps_pushback_ragdoll"]
        r_trp_dir = _artifact_dir(conn, trp_f["retail_60hz_parity"]["retail_run_id"])
        b_trp_dir = _artifact_dir(conn, trp_b["run_ids"]["240hz"])
        f_trp_dir = _artifact_dir(conn, trp_f["run_ids"]["240hz"])
        ret_shot = sorted(r_trp_dir.glob("retail_f*.png"))[0]
        bas_shot = sorted(b_trp_dir.glob("vib_f*.png"))[0]
        fix_shot = sorted(f_trp_dir.glob("vib_f*.png"))[0]
        b_gas, _ = _extract_trap_hp_loss(trp_b, "240hz")
        f_gas, _ = _extract_trap_hp_loss(trp_f, "240hz")
        r_gas, _ = _extract_trap_hp_loss(trp_f, "60hz")
        generate_blink_and_triptych_gif(
            ret_shot,
            bas_shot,
            fix_shot,
            bug_tag="Bug A-1 (Gas Trap DPS)",
            retail_sub=f"60 Hz damage: {r_gas:.2f} HP (visible HUD health drain)",
            base_sub=f"240 Hz damage: {b_gas:.2f} HP (only 25% DPS — health bar barely moves)",
            fixed_sub=f"240 Hz damage: {f_gas:.2f} HP (100% parity with 60 Hz Retail)",
            out_gif=_asset_path(out_dir, issues_dir, "G-85", "blink_gas_trap_dps_240hz.gif"),
            out_triptych_png=_asset_path(
                out_dir, issues_dir, "G-85", "triptych_gas_trap_dps_240hz.png"
            ),
        )

        # 2. Actor Pushing / Talos Bridge Blink GIF + Triptych
        bal_b = base_rep["results"]["interp_1"]["s_phys_ballistic_arrow_drop_push_cam"]
        bal_f = fixed_rep["results"]["interp_1"]["s_phys_ballistic_arrow_drop_push_cam"]
        r_bal_dir = _artifact_dir(conn, bal_f["retail_60hz_parity"]["retail_run_id"])
        b_bal_dir = _artifact_dir(conn, bal_b["run_ids"]["240hz"])
        f_bal_dir = _artifact_dir(conn, bal_f["run_ids"]["240hz"])
        # Shot index 3 is `after_actor_push`
        generate_blink_and_triptych_gif(
            sorted(r_bal_dir.glob("retail_f*.png"))[3],
            sorted(b_bal_dir.glob("vib_f*.png"))[3],
            sorted(f_bal_dir.glob("vib_f*.png"))[3],
            bug_tag="Bug A-4 (NPC Pushing)",
            retail_sub="After 0.90s head-on push along Talos Bridge (Retail 60 Hz)",
            base_sub="Baseline 240 Hz (~39% slower NPC push due to 0.01s modifier carry-over)",
            fixed_sub="Fixed 240 Hz (matches 60 Hz & VRR pushed distance within ~2 u)",
            out_gif=_asset_path(out_dir, issues_dir, "G-88", "blink_actor_push_240hz.gif"),
            out_triptych_png=_asset_path(
                out_dir, issues_dir, "G-88", "triptych_actor_push_240hz.png"
            ),
        )

        # 3. Water Surface Buoyancy Settle Blink GIF + Triptych
        wat_b = base_rep["results"]["interp_1"]["s_water_swim_horse"]
        wat_f = fixed_rep["results"]["interp_1"]["s_water_swim_horse"]
        r_wat_dir = _artifact_dir(conn, wat_f["retail_60hz_parity"]["retail_run_id"])
        b_wat_dir = _artifact_dir(conn, wat_b["run_ids"]["240hz"])
        f_wat_dir = _artifact_dir(conn, wat_f["run_ids"]["240hz"])
        # Shot index 1 is `water_swimming_surface`
        generate_blink_and_triptych_gif(
            sorted(r_wat_dir.glob("retail_f*.png"))[1],
            sorted(b_wat_dir.glob("vib_f*.png"))[1],
            sorted(f_wat_dir.glob("vib_f*.png"))[1],
            bug_tag="Bug A-3 (Water Surface Buoyancy)",
            retail_sub="Surface treading equilibrium Z = -34.27 u (Retail 60 Hz)",
            base_sub="Baseline 240 Hz Z = -24.19 u (+10.08 u too high — 4x slower settle)",
            fixed_sub="Fixed 240 Hz Z = -34.35 u (-0.08 u parity with 60 Hz Retail)",
            out_gif=_asset_path(out_dir, issues_dir, "G-87", "blink_water_surface_settle_240hz.gif"),
            out_triptych_png=_asset_path(
                out_dir, issues_dir, "G-87", "triptych_water_surface_settle_240hz.png"
            ),
        )
    finally:
        conn.close()
    dest_desc = str(out_dir) if out_dir is not None else f"{issues_dir}/{{G-85,G-87,G-88,G-93}}"
    print(f"Generated visual evidence in {dest_desc}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
