"""Game state telemetry parsing and cross-engine semantic diffing."""

from __future__ import annotations

import csv
import json
import math
import re
import struct
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass(slots=True)
class StateSample:
    frame: int
    world_frame: int | None
    mode: int
    cell_id: str
    cflags: int
    pos: tuple[float, float, float]
    rot: tuple[float, float]
    menus: list[str] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)


@dataclass(slots=True)
class FaceCheck:
    frame: int
    form_id: int
    ok: int
    dist: float
    yaw: float


def _hex_dword_to_float(hex_str: str) -> float:
    raw = int(hex_str, 16) & 0xFFFFFFFF
    val = struct.unpack("<f", struct.pack("<I", raw))[0]
    return float(val) if math.isfinite(val) else 0.0


def parse_retail_state_log(path: Path) -> list[StateSample]:
    """Parse oblivion-host style ST lines from retail stand-in state.log."""
    samples: list[StateSample] = []
    if not path.is_file():
        return samples

    world_start: int | None = None
    prev_frame: int | None = None
    prev_mode = 1
    active_wf = 0
    kv_re = re.compile(r"(\w+)=([^\s]+)")
    for line in path.read_text(encoding="latin-1", errors="replace").splitlines():
        if not line.startswith("ST "):
            continue
        fields = dict(kv_re.findall(line))
        if "frame" not in fields:
            continue
        frame = int(fields["frame"])
        mode = int(fields.get("mode", "0"))
        cell_id = fields.get("cellid", "00000000").upper().zfill(8)
        cflags = int(fields.get("cflags", "0"), 16)
        pitch = _hex_dword_to_float(fields.get("f24", "0"))
        yaw = _hex_dword_to_float(fields.get("f28", "0"))
        px = _hex_dword_to_float(fields.get("f2c", "0"))
        py = _hex_dword_to_float(fields.get("f30", "0"))
        pz = _hex_dword_to_float(fields.get("f34", "0"))

        in_world = mode == 1 and int(cell_id, 16) != 0
        if in_world and world_start is None:
            world_start = frame
            prev_frame = frame
            prev_mode = mode
            active_wf = 0
        elif world_start is not None and prev_frame is not None:
            if frame > prev_frame:
                if prev_mode == 1:
                    active_wf += frame - prev_frame
                prev_frame = frame
                prev_mode = mode
            elif frame == prev_frame:
                prev_mode = mode
        world_frame = (frame - world_start) if world_start is not None else None
        extra = {"active_world_frame": active_wf} if world_start is not None else {}

        samples.append(
            StateSample(
                frame=frame,
                world_frame=world_frame,
                mode=mode,
                cell_id=cell_id,
                cflags=cflags,
                pos=(px, py, pz),
                rot=(pitch, yaw),
                extra=extra,
            )
        )
    return samples


def build_unpaused_frame_lookup(
    samples: list[StateSample],
) -> tuple[int | None, Callable[[int], int]]:
    """Return (world_start, fn(frame) -> cumulative unpaused mode==1 frames since world_start)."""
    if not samples:
        return None, lambda _fr: 0
    by_f: dict[int, StateSample] = {s.frame: s for s in samples}
    ordered = [by_f[k] for k in sorted(by_f)]
    world_start = next((s.frame for s in ordered if s.world_frame == 0), None)
    if world_start is None:
        world_start = next(
            (s.frame for s in ordered if s.mode == 1 and _cell_populated(s.cell_id)),
            None,
        )
    if world_start is None:
        return None, lambda _fr: 0

    cum: dict[int, int] = {world_start: 0}
    acc = 0
    prev_f = world_start
    prev_m = 1
    for s in ordered:
        if s.frame <= world_start:
            continue
        if prev_m == 1:
            acc += s.frame - prev_f
        cum[s.frame] = acc
        prev_f, prev_m = s.frame, s.mode
    keys = sorted(cum)

    def _unpaused_at(fr: int) -> int:
        if fr <= world_start:
            return 0
        if fr in cum:
            return cum[fr]
        pos = bisect_right(keys, fr) - 1
        k = keys[max(0, pos)]
        return cum[k] + ((fr - k) if by_f[k].mode == 1 else 0)

    return world_start, _unpaused_at


def build_shim_frame_lookup(
    samples: list[StateSample],
    console_intervals: list[tuple[int, int]] | None = None,
    save_frames: dict[str, int] | None = None,
) -> tuple[int | None, Callable[[int], int]]:
    """Map Retail frames to 0-based Tier-2 shim frames, preserving interactive menu duration.

    Excludes only:
      1. Console typing spans (and any immediately trailing coc/moveto loading screen),
      2. Injected Retail `save qa_*` console blocks, and
      3. Cell-changing loading screens (where `cell_id` changes during `mode != 1`).
    Interactive gameplay menus (`mode != 1` within the same cell, e.g. Inventory, Dialogue,
    Persuasion, Barter, Lockpick, Wait) advance 1:1 alongside rendered shim frames.
    """
    if not samples:
        return None, lambda _fr: 0
    by_f: dict[int, StateSample] = {s.frame: s for s in samples}
    ordered = [by_f[k] for k in sorted(by_f)]
    world_start = next((s.frame for s in ordered if s.world_frame == 0), None)
    if world_start is None:
        world_start = next(
            (s.frame for s in ordered if s.mode == 1 and _cell_populated(s.cell_id)),
            None,
        )
    if world_start is None:
        return None, lambda _fr: 0

    non1_runs: list[tuple[int, int, list[int]]] = []
    cur_start: int | None = None
    cell_changes: list[int] = []
    prev_pop = ""
    last_mode1_cell_change: int | None = None
    for s in ordered:
        if s.frame <= world_start:
            if _cell_populated(s.cell_id):
                prev_pop = s.cell_id
            continue
        is_pop = _cell_populated(s.cell_id)
        cell_changed = is_pop and _cell_populated(prev_pop) and s.cell_id != prev_pop
        if cur_start is None:
            if s.mode != 1:
                cur_start = s.frame
                cell_changes = []
                if cell_changed:
                    cell_changes.append(s.frame)
                elif last_mode1_cell_change is not None and (s.frame - last_mode1_cell_change) <= 3:
                    cell_changes.append(s.frame)
            elif cell_changed:
                last_mode1_cell_change = s.frame
        else:
            if cell_changed:
                cell_changes.append(s.frame)
            if s.mode == 1:
                non1_runs.append((cur_start, s.frame, cell_changes))
                cur_start = None
                cell_changes = []
                last_mode1_cell_change = None
        if is_pop:
            prev_pop = s.cell_id
    if cur_start is not None:
        non1_runs.append((cur_start, ordered[-1].frame + 1, cell_changes))

    con_ivs = list(console_intervals or [])
    sv_vals = [int(v) for v in (save_frames or {}).values() if v is not None]
    raw_excluded: list[tuple[int, int]] = []
    for r_start, r_end, run_cell_changes in non1_runs:
        for cs, ce in con_ivs:
            if cs <= r_end + 2 and ce >= r_start - 2:
                ex_s = r_start if (cs - r_start) <= 8 else max(r_start, cs)
                has_later_cell_change = any(fc > ce for fc in run_cell_changes)
                ex_e = (
                    r_end
                    if ((r_end - ce) <= 16 and not has_later_cell_change)
                    else min(r_end, ce + 1)
                )
                if ex_e > ex_s:
                    raw_excluded.append((ex_s, ex_e))

        for sf in sv_vals:
            if (r_start - 5) <= sf <= r_end:
                if (r_end - r_start) <= 120 and sf <= (r_start + 15):
                    ex_s, ex_e = r_start, r_end
                else:
                    ex_s = max(r_start, sf - 2)
                    ex_e = min(r_end, sf + 68)
                if ex_e > ex_s:
                    raw_excluded.append((ex_s, ex_e))

        for idx, fc in enumerate(run_cell_changes):
            ld_s = r_start if (fc - r_start) <= 30 else fc
            next_fc = run_cell_changes[idx + 1] if (idx + 1) < len(run_cell_changes) else r_end
            if (r_end - fc) <= 160 and (idx + 1) == len(run_cell_changes):
                ld_e = r_end
            else:
                ld_e = min(next_fc, fc + 120)
            if ld_e > ld_s:
                raw_excluded.append((ld_s, ld_e))

    excluded_runs: list[tuple[int, int]] = []
    for ex_rs, ex_re in sorted(raw_excluded):
        if excluded_runs and ex_rs <= excluded_runs[-1][1]:
            excluded_runs[-1] = (excluded_runs[-1][0], max(excluded_runs[-1][1], ex_re))
        else:
            excluded_runs.append((ex_rs, ex_re))

    def _is_excluded(fr: int) -> bool:
        return any(rs <= fr < re for rs, re in excluded_runs)

    cum: dict[int, int] = {world_start: 0}
    acc = 0
    prev_f = world_start
    prev_m = 1
    for s in ordered:
        if s.frame <= world_start:
            continue
        if prev_m == 1 or not _is_excluded(prev_f):
            acc += s.frame - prev_f
        cum[s.frame] = acc
        prev_f, prev_m = s.frame, s.mode
    keys = sorted(cum)

    def _shim_at(fr: int) -> int:
        if fr <= world_start:
            return 0
        if fr in cum:
            return cum[fr]
        pos = bisect_right(keys, fr) - 1
        k = keys[max(0, pos)]
        in_tail = by_f[k].mode == 1 or not _is_excluded(k)
        return cum[k] + ((fr - k) if in_tail else 0)

    return world_start, _shim_at


def parse_retail_input_log(path: Path) -> list[FaceCheck]:
    """Parse FACE lines from stand-in dinput8 input.log."""
    if not path.is_file():
        return []
    checks: dict[int, dict[str, int]] = {}
    for line in path.read_text(encoding="latin-1", errors="replace").splitlines():
        if not line.startswith("FACE "):
            continue
        kv = dict(re.findall(r"(\w+)=([^\s]+)", line))
        if "frame" not in kv:
            continue
        fr = int(kv["frame"])
        entry = checks.setdefault(fr, {"frame": fr, "ok": 0, "id": 0, "dist_milli": 0, "yaw_milli": 0})
        for key in ("ok", "id", "dist_milli", "yaw_milli"):
            if key in kv:
                entry[key] = int(kv[key])
    return [
        FaceCheck(
            frame=v["frame"],
            form_id=v["id"],
            ok=v["ok"],
            dist=v["dist_milli"] / 1000.0,
            yaw=v["yaw_milli"] / 1000.0,
        )
        for v in sorted(checks.values(), key=lambda x: x["frame"])
    ]


def parse_viblivion_state_jsonl(path: Path) -> list[StateSample]:
    """Parse structured state.jsonl emitted by viblivion QA telemetry (Phase 2)."""
    samples: list[StateSample] = []
    if not path.is_file():
        return samples
    world_start: int | None = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s:
            continue
        obj = json.loads(s)
        frame = int(obj["frame"])
        mode = int(obj.get("mode", 0))
        cell_id = str(obj.get("cell_id", "00000000")).upper().removeprefix("0X").zfill(8)
        if mode == 1 and int(cell_id, 16) != 0 and world_start is None:
            world_start = frame
        wf = obj.get("world_frame")
        if wf is None and world_start is not None:
            wf = frame - world_start
        pos = tuple(float(v) for v in obj.get("pos", (0.0, 0.0, 0.0)))
        rot = tuple(float(v) for v in obj.get("rot", (0.0, 0.0)))
        samples.append(
            StateSample(
                frame=frame,
                world_frame=int(wf) if wf is not None else None,
                mode=mode,
                cell_id=cell_id,
                cflags=int(obj.get("cflags", 0)),
                pos=(pos[0], pos[1], pos[2]),
                rot=(rot[0], rot[1]),
                menus=[str(m) for m in obj.get("menus", [])],
                extra=dict(obj.get("extra", {})),
            )
        )
    return samples


def parse_viblivion_harness_log(
    path: Path,
    fps_frames_path: Path | None = None,
    *,
    frame_sec: float = 1.0 / 60.0,
) -> list[StateSample]:
    """Parse Tier-0 viblivion Harness.log (+ optional FPSFrames.csv) into StateSamples."""
    if not path.is_file():
        return []

    fps_t_ms: list[float] = []
    fps_world_idx: int | None = None
    fps_world_t_ms: float | None = None
    if fps_frames_path is not None and fps_frames_path.is_file():
        try:
            with fps_frames_path.open(encoding="utf-8", errors="replace") as fh:
                for idx, row in enumerate(csv.DictReader(fh), start=1):
                    t_val = row.get("t_ms")
                    if t_val is None:
                        continue
                    t_ms = float(t_val)
                    fps_t_ms.append(t_ms)
                    in_w = row.get("in_world", "0")
                    if fps_world_idx is None and in_w not in ("0", "", None):
                        fps_world_idx = idx
                        fps_world_t_ms = t_ms
        except (OSError, ValueError):
            fps_t_ms = []
            fps_world_idx = None
            fps_world_t_ms = None

    def _render_frame(ts: float, ts_start: float, ts_world: float | None) -> int:
        if fps_t_ms:
            if ts_world is not None and fps_world_t_ms is not None:
                target_ms = fps_world_t_ms + max(0.0, ts - ts_world) * 1000.0
            else:
                target_ms = max(0.0, ts - ts_start) * 1000.0
            pos = bisect_left(fps_t_ms, target_ms)
            if pos <= 0:
                return 1
            if pos >= len(fps_t_ms):
                return len(fps_t_ms)
            if abs(fps_t_ms[pos] - target_ms) < abs(fps_t_ms[pos - 1] - target_ms):
                return pos + 1
            return pos
        return max(1, round((ts - ts_start) * 60.0) + 1)

    ts_re = re.compile(r"^(\d+(?:\.\d+)?)\s+(.*)$")
    player_re = re.compile(
        r"^player at\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)\s+([+-]?\d+(?:\.\d+)?)"
        r"\s+\(([^)]+)\)\s+heading\s+([+-]?\d+(?:\.\d+)?)"
    )

    samples: list[StateSample] = []
    ts_start: float | None = None
    ts_world: float | None = None
    world_samples_by_wf: dict[int, StateSample] = {}
    pre_world_samples: list[StateSample] = []

    parsed_lines: list[tuple[float, str]] = []
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        m_ts = ts_re.match(line.strip())
        if m_ts:
            parsed_lines.append((float(m_ts.group(1)), m_ts.group(2).strip()))

    for idx, (ts, msg) in enumerate(parsed_lines):
        if ts_start is None:
            ts_start = ts

        if msg == "main menu up" and ts_world is None:
            pre_world_samples.append(
                StateSample(
                    frame=_render_frame(ts, ts_start, None),
                    world_frame=None,
                    mode=3,
                    cell_id="00000000",
                    cflags=0,
                    pos=(0.0, 0.0, 0.0),
                    rot=(0.0, 0.0),
                    extra={"source": "harness_log", "event": "main_menu"},
                )
            )
            continue

        if msg == "in world" and ts_world is None:
            ts_world = ts
            continue

        m_pl = player_re.match(msg)
        if not m_pl:
            continue

        px, py, pz = float(m_pl.group(1)), float(m_pl.group(2)), float(m_pl.group(3))
        raw_cell = m_pl.group(4).strip()
        if raw_cell.lower().startswith("cell "):
            coord = raw_cell[5:].strip().replace(" ", "")
            if re.fullmatch(r"(?:0[xX])?[0-9a-fA-F]{6,8}", coord):
                cell_id = coord.lower().removeprefix("0x").upper().zfill(8)
            else:
                cell_id = f"cell:{coord}"
        elif raw_cell.lower().startswith("interior "):
            cell_id = f"interior:{raw_cell[9:].strip()}"
        else:
            cell_id = raw_cell or "00000000"

        heading_deg = float(m_pl.group(5))
        yaw_rad = math.radians(heading_deg % 360.0)
        if ts_world is None:
            ts_world = ts
        dt_world = max(0.0, ts - ts_world)
        # Harness.log emits player state immediately before `console: Heading ...` at (turn_fr - 1),
        # while Retail state.log logs pre-input and first reflects the new yaw at `turn_fr`.
        post_heading_turn = (
            idx + 1 < len(parsed_lines)
            and parsed_lines[idx + 1][1].startswith("console: Heading ")
            and abs(parsed_lines[idx + 1][0] - ts) <= 0.005
        )
        world_frame = round(dt_world / frame_sec) + (1 if post_heading_turn else 0)
        sample = StateSample(
            frame=_render_frame(ts, ts_start, ts_world),
            world_frame=world_frame,
            mode=1,
            cell_id=cell_id,
            cflags=0,
            pos=(px, py, pz),
            rot=(0.0, yaw_rad),
            extra={
                "source": "harness_log",
                "has_pitch": False,
                "heading_deg": heading_deg,
                "t_sec": round(dt_world, 3),
            },
        )
        world_samples_by_wf[world_frame] = sample

    samples.extend(pre_world_samples)
    samples.extend(world_samples_by_wf[k] for k in sorted(world_samples_by_wf))
    return samples


def _angle_diff(a: float, b: float) -> float:
    d = (a - b + math.pi) % (2.0 * math.pi) - math.pi
    return abs(d)


def _cell_populated(cid: str) -> bool:
    return bool(cid) and cid != "00000000"


def _is_hex_cell(cid: str) -> bool:
    return bool(re.fullmatch(r"[0-9A-F]{8}", cid))


def _cells_match(rc: str, cc: str) -> bool | None:
    """Compare two cell identifiers, tolerating Retail FormID hex vs Harness grid."""
    if not rc or not cc:
        return None
    r_pop = _cell_populated(rc)
    c_pop = _cell_populated(cc)
    if r_pop != c_pop:
        return False
    if not r_pop and not c_pop:
        return True
    if _is_hex_cell(rc) == _is_hex_cell(cc):
        return rc == cc
    # One engine reports FormID hex (e.g. 000313B2) and the other grid coords (cell:-1,-1)
    return True


def compare_state_tracks(
    ref_samples: list[StateSample],
    cand_samples: list[StateSample],
    *,
    pos_eps: float = 1.0,
    angle_eps: float = 0.02,
    max_frame_gap: int = 15,
    align_unpaused: bool = False,
) -> dict[str, Any]:
    """Compare two StateSample tracks aligned by world_frame (falling back to frame)."""
    if not ref_samples or not cand_samples:
        return {
            "comparable": False,
            "reason": "missing_samples",
            "ref_count": len(ref_samples),
            "cand_count": len(cand_samples),
            "metrics": {},
            "matched_samples": [],
            "findings": [],
        }

    use_world = any(s.world_frame is not None for s in ref_samples) and any(
        s.world_frame is not None for s in cand_samples
    )
    key_fn = (lambda s: s.world_frame) if use_world else (lambda s: s.frame)

    if align_unpaused and use_world:
        _ws, unpaused_at = build_unpaused_frame_lookup(ref_samples)
        ref_map = {
            (
                int(s.extra["active_world_frame"])
                if "active_world_frame" in s.extra
                else unpaused_at(s.frame)
            ): s
            for s in ref_samples
            if s.world_frame is not None and s.mode == 1
        }
    else:
        ref_map = {int(k): s for s in ref_samples if (k := key_fn(s)) is not None}
    cand_map = {int(k): s for s in cand_samples if (k := key_fn(s)) is not None}
    ref_keys = sorted(ref_map)
    cand_keys = sorted(cand_map)

    paired: list[tuple[int, int, StateSample, StateSample]] = []
    if ref_keys and cand_keys:
        for ck in cand_keys:
            if ck in ref_map:
                paired.append((ck, ck, ref_map[ck], cand_map[ck]))
                continue
            if max_frame_gap <= 0:
                continue
            pos = bisect_left(ref_keys, ck)
            best_rk: int | None = None
            best_gap = max_frame_gap + 1
            for idx in (pos - 1, pos):
                if 0 <= idx < len(ref_keys):
                    rk = ref_keys[idx]
                    gap = abs(rk - ck)
                    if gap < best_gap:
                        best_gap = gap
                        best_rk = rk
            if best_rk is not None and best_gap <= max_frame_gap:
                paired.append((best_rk, ck, ref_map[best_rk], cand_map[ck]))

    ref_world_entry = next((s.frame for s in ref_samples if s.world_frame == 0), None)
    cand_world_entry = next((s.frame for s in cand_samples if s.world_frame == 0), None)

    cell_mismatches = 0
    mode_mismatches = 0
    max_pos_drift = 0.0
    start_pos_drift: float | None = None
    max_yaw_drift = 0.0
    max_pitch_drift = 0.0
    first_cell_mismatch: int | None = None
    first_pos_drift_frame: int | None = None
    max_gap_used = 0
    all_rows: list[dict[str, Any]] = []

    for rk, ck, r, c in paired:
        gap = abs(ck - rk)
        if gap > max_gap_used:
            max_gap_used = gap
        c_match = _cells_match(r.cell_id, c.cell_id)
        if c_match is False:
            cell_mismatches += 1
            if first_cell_mismatch is None:
                first_cell_mismatch = int(ck)
        if r.mode != c.mode:
            mode_mismatches += 1
        dx = r.pos[0] - c.pos[0]
        dy = r.pos[1] - c.pos[1]
        dz = r.pos[2] - c.pos[2]
        dist = math.sqrt(dx * dx + dy * dy + dz * dz)
        if start_pos_drift is None:
            start_pos_drift = dist
        if dist > max_pos_drift:
            max_pos_drift = dist
        if dist > pos_eps and first_pos_drift_frame is None:
            first_pos_drift_frame = int(ck)
        yaw_d = _angle_diff(r.rot[1], c.rot[1])
        pitch_d = _angle_diff(r.rot[0], c.rot[0])
        if c.extra.get("has_pitch", True):
            max_pitch_drift = max(max_pitch_drift, pitch_d)
        max_yaw_drift = max(max_yaw_drift, yaw_d)
        all_rows.append(
            {
                "key": int(ck),
                "ref_key": int(rk),
                "frame_gap": int(ck - rk),
                "ref_frame": r.frame,
                "cand_frame": c.frame,
                "ref_cell": r.cell_id,
                "cand_cell": c.cell_id,
                "cell_ok": c_match,
                "ref_mode": r.mode,
                "cand_mode": c.mode,
                "ref_pos": [round(v, 3) for v in r.pos],
                "cand_pos": [round(v, 3) for v in c.pos],
                "pos_drift": round(dist, 4),
                "ref_yaw_deg": round(math.degrees(r.rot[1]) % 360.0, 2),
                "cand_yaw_deg": round(math.degrees(c.rot[1]) % 360.0, 2),
                "yaw_drift_deg": round(math.degrees(yaw_d), 2),
            }
        )

    if len(all_rows) <= 20:
        matched_samples = all_rows
    else:
        idxs = {round(i * (len(all_rows) - 1) / 19) for i in range(20)}
        matched_samples = [all_rows[i] for i in sorted(idxs)]

    findings: list[dict[str, Any]] = []
    if cell_mismatches > 0:
        findings.append(
            {
                "layer": "state",
                "metric": "cell_mismatch_count",
                "region_key": f"first_{first_cell_mismatch}",
                "value": float(cell_mismatches),
                "threshold": 0.0,
            }
        )
    if mode_mismatches > 0:
        findings.append(
            {
                "layer": "state",
                "metric": "mode_mismatch_count",
                "region_key": "global",
                "value": float(mode_mismatches),
                "threshold": 0.0,
            }
        )
    if max_pos_drift > pos_eps:
        findings.append(
            {
                "layer": "state",
                "metric": "max_pos_drift",
                "region_key": "global",
                "value": round(max_pos_drift, 4),
                "threshold": pos_eps,
            }
        )
    if max_yaw_drift > angle_eps:
        findings.append(
            {
                "layer": "state",
                "metric": "max_yaw_drift",
                "region_key": "global",
                "value": round(max_yaw_drift, 5),
                "threshold": angle_eps,
            }
        )

    cand_sources = {str(s.extra.get("source")) for s in cand_samples if s.extra.get("source")}
    aligned_by = (
        "unpaused_world_frame"
        if (align_unpaused and use_world)
        else ("world_frame" if use_world else "frame")
    )
    return {
        "comparable": len(paired) > 0,
        "aligned_by": aligned_by,
        "cand_source": next(iter(cand_sources), "state_jsonl"),
        "shared_samples": len(paired),
        "ref_count": len(ref_samples),
        "cand_count": len(cand_samples),
        "ref_world_entry": ref_world_entry,
        "cand_world_entry": cand_world_entry,
        "metrics": {
            "cell_mismatches": cell_mismatches,
            "mode_mismatches": mode_mismatches,
            "start_pos_drift": round(start_pos_drift, 4) if start_pos_drift is not None else None,
            "max_pos_drift": round(max_pos_drift, 4),
            "max_yaw_drift": round(max_yaw_drift, 5),
            "max_pitch_drift": round(max_pitch_drift, 5),
            "max_frame_gap_used": max_gap_used,
            "first_cell_mismatch": first_cell_mismatch,
            "first_pos_drift_frame": first_pos_drift_frame,
        },
        "matched_samples": matched_samples,
        "findings": findings,
    }
