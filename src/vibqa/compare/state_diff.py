"""Game state telemetry parsing and cross-engine semantic diffing."""

from __future__ import annotations

import csv
import json
import math
import re
import struct
from bisect import bisect_left, bisect_right
from collections.abc import Callable
from dataclasses import dataclass, field, replace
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
    hp: float | None = None
    mp: float | None = None
    fatigue: float | None = None
    weather_id: str | None = None
    game_hour: float | None = None


@dataclass(slots=True)
class FaceCheck:
    frame: int
    form_id: int
    ok: int
    dist: float
    yaw: float


# compare_state_tracks: a pair whose cells differ only because it straddles a cell change by at
# most this many keys (menu-transition jitter, H-31) is skipped, not counted as a cell mismatch.
CELL_EDGE_KEYS = 3

# H-225: Retail increments its Present counter before writing ST. The shim writes
# telemetry before incrementing. Input delivered at tick f can first affect ST f+1.
# Keep all raw clocks unchanged for script scheduling and screenshot lookup.
RETAIL_PRESENT_OFFSET = 1


def _hex_dword_to_float(hex_str: str) -> float:
    raw = int(hex_str, 16) & 0xFFFFFFFF
    val = struct.unpack("<f", struct.pack("<I", raw))[0]
    return float(val) if math.isfinite(val) else 0.0


def _normalize_cell_id(cid: str) -> str:
    """Normalize hex cell IDs to 8 uppercase hex chars while preserving grid tags."""
    s = cid.strip()
    if not s:
        return ""
    up = s.upper()
    if up.startswith("0X"):
        raw = up[2:]
        if raw and re.fullmatch(r"[0-9A-F]{1,8}", raw):
            return raw.zfill(8)
        return s
    if re.fullmatch(r"[0-9A-F]{8}", up):
        return up
    return s


def _normalize_optional_hex_id(val: Any) -> str | None:
    """Normalize an optional hex string or integer FormID to 8 uppercase hex chars."""
    if val is None or isinstance(val, bool):
        return None
    if isinstance(val, int):
        return f"{val & 0xFFFFFFFF:08X}"
    s = str(val).strip()
    if not s:
        return None
    up = s.upper()
    if up.startswith("0X"):
        raw = up[2:]
        if raw and re.fullmatch(r"[0-9A-F]{1,8}", raw):
            return raw.zfill(8)
    elif re.fullmatch(r"[0-9A-F]{1,8}", up):
        return up.zfill(8)
    return s


def _safe_float(val: Any, default: float = 0.0) -> float:
    try:
        f = float(val)
    except (TypeError, ValueError):
        return default
    return f if math.isfinite(f) else default


def _opt_float(val: Any) -> float | None:
    if val is None or isinstance(val, bool):
        return None
    try:
        f = float(val)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def _parse_int_or_hex(val: Any, default: int = 0) -> int:
    if val is None or isinstance(val, bool):
        return default
    if isinstance(val, int):
        return val
    s = str(val).strip()
    if not s:
        return default
    try:
        return int(s, 0)
    except ValueError:
        try:
            return int(s, 16)
        except ValueError:
            return default


def parse_retail_state_log(path: Path) -> list[StateSample]:
    """Parse frame-telemetry ST lines from retail stand-in state.log."""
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
        # Player rotation is x/y/z at +0x20/+0x24/+0x28 (position +0x2C..). Pitch is Angle.x at
        # +0x20 (`f20`), which stand-ins before it was logged never wrote; `f24` is Angle.y, not
        # pitch, so without `f20` the sample has no pitch and pitch is not compared.
        has_pitch = "f20" in fields
        pitch = _hex_dword_to_float(fields["f20"]) if has_pitch else 0.0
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
        extra: dict[str, Any] = (
            {"active_world_frame": active_wf} if world_start is not None else {}
        )
        extra["has_pitch"] = has_pitch
        extra["source"] = "retail_state_log"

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


# H-108: a load that keeps the player in the same cell (map fast travel within one exterior cell)
# has no cell change. It shows as a player position jump of at least this many units between two
# menu-mode frames, in a run that then ends through the loading fade-in (InterfaceManager mode 4).
# Must match kSameCellLoadJump in tools/vib_shim/vib_sdl2_shim.cpp. Measured on the cached goldens:
# fast travel 733 u (persuasion R#3490, g70 probe R#3539); position settling after a cell change
# 101-196 u; console SetPos/moveto in an open console run 101-2966 u, but those runs close the
# console straight back to mode 1, never through mode 4.
SAME_CELL_LOAD_JUMP = 300.0
LOADING_FADE_IN_MODE = 4
# A same-cell jump within this many frames after a cell change of its run is that load settling.
_SAME_CELL_LOAD_AFTER_CHANGE = 160


def _same_cell_load_start(changes: list[int], jumps: list[int], last_mode: int) -> int | None:
    """Frame where a same-cell load starts in a menu-mode run (H-108), or None.

    The run must end through the loading fade-in, and its last position jump must come with no
    cell change after it or shortly before it (then the cell-change rule already covers it).
    """
    if not jumps or last_mode != LOADING_FADE_IN_MODE:
        return None
    fj = jumps[-1]
    if any(fc >= fj - _SAME_CELL_LOAD_AFTER_CHANGE for fc in changes):
        return None
    return fj


def build_shim_frame_lookup(
    samples: list[StateSample],
    console_intervals: list[tuple[int, int]] | None = None,
    save_frames: dict[str, int] | None = None,
    *,
    loading_fade_frames: int = 0,
    load_from_cell_change: bool = False,
) -> tuple[int | None, Callable[[int], int]]:
    """Map Retail frames to 0-based Tier-2 shim frames, preserving interactive menu duration.

    `load_from_cell_change=True` (used with the shim's load-paused clock, H-23) starts each
    load exclusion at the cell change itself, never at the start of the menu-mode span, so
    it matches exactly the frames the shim pauses on (`UpdateLoadPause` in vib_sdl2_shim.cpp).

    Excludes only:
      1. Console typing spans (and any immediately trailing coc/moveto loading screen),
      2. Injected Retail `save qa_*` console blocks, and
      3. Cell-changing loading screens (where `cell_id` changes during `mode != 1`), and
         same-cell loads (H-108: a position jump >= `SAME_CELL_LOAD_JUMP` during `mode != 1`
         in a run that ends through the fade-in, e.g. fast travel within one exterior cell).
    Interactive gameplay menus (`mode != 1` within the same cell, e.g. Inventory, Dialogue,
    Persuasion, Barter, Lockpick, Wait) advance 1:1 alongside rendered shim frames.

    If `loading_fade_frames > 0`, retain up to that many frames at the end of each
    cell-changing load span so post-`coc` Retail timestamps track Viblivion's rendered
    `LoadingMenu` + `FADER_TO_BLACK` interval (default `0` preserves full exclusion).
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
    # H-108: same-cell player jumps inside the current menu-mode run, and the run's last mode.
    run_jumps: list[int] = []
    prev_s: StateSample | None = None
    # Frames where a same-cell load (H-108) starts; they get a load mark like a cell change.
    jump_load_starts: set[int] = set()

    def _close_run(start: int, end: int, changes: list[int], jumps: list[int], last_mode: int) -> None:
        fj = _same_cell_load_start(changes, jumps, last_mode)
        if fj is not None:
            changes = sorted([*changes, fj])
            jump_load_starts.add(fj)
        non1_runs.append((start, end, changes))

    for s in ordered:
        if s.frame <= world_start:
            if _cell_populated(s.cell_id):
                prev_pop = s.cell_id
            prev_s = s
            continue
        is_pop = _cell_populated(s.cell_id)
        cell_changed = is_pop and _cell_populated(prev_pop) and s.cell_id != prev_pop
        if cur_start is None:
            if s.mode != 1:
                cur_start = s.frame
                cell_changes = []
                run_jumps = []
                if cell_changed:
                    cell_changes.append(s.frame)
                elif last_mode1_cell_change is not None and (s.frame - last_mode1_cell_change) <= 3:
                    cell_changes.append(s.frame)
            elif cell_changed:
                last_mode1_cell_change = s.frame
        else:
            if cell_changed:
                cell_changes.append(s.frame)
            elif (
                s.mode != 1
                and is_pop
                and prev_s is not None
                and prev_s.mode != 1
                and prev_s.cell_id == s.cell_id
                and math.dist(prev_s.pos, s.pos) >= SAME_CELL_LOAD_JUMP
            ):
                run_jumps.append(s.frame)
            if s.mode == 1:
                _close_run(cur_start, s.frame, cell_changes, run_jumps, prev_s.mode if prev_s else 1)
                cur_start = None
                cell_changes = []
                run_jumps = []
                # A cell change on the one gameplay frame that ends a console run belongs to the
                # load that follows (`coc` typed in the console): carry it to the next run.
                last_mode1_cell_change = s.frame if cell_changed else None
        if is_pop:
            prev_pop = s.cell_id
        prev_s = s
    if cur_start is not None:
        # A run cut off by the end of the log never reached its fade-in: no same-cell load.
        _close_run(cur_start, ordered[-1].frame + 1, cell_changes, run_jumps, 0)

    con_ivs = sorted(
        (min(int(cs), int(ce)), max(int(cs), int(ce))) for cs, ce in (console_intervals or [])
    )
    sv_vals = sorted(int(v) for v in (save_frames or {}).values() if v is not None)
    fade_keep = max(0, int(loading_fade_frames))
    raw_excluded: list[tuple[int, int]] = []
    # Cell-changing load spans in Retail frames, one per menu-mode run: (first start, last end).
    load_spans: list[tuple[int, int]] = []
    for r_start, r_end, run_cell_changes in non1_runs:
        for cs, ce in con_ivs:
            if cs <= r_end + 2 and ce >= r_start - 2:
                ex_s = r_start if (cs - r_start) <= 8 else max(r_start, cs)
                has_later_cell_change = any(
                    (fc > ce) or (fade_keep > 0 and fc >= cs) for fc in run_cell_changes
                )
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
            # A same-cell load (H-108) starts at the jump: the run before it is the map menu.
            ld_s = fc if load_from_cell_change or (fc - r_start) > 30 or fc in jump_load_starts else r_start
            next_fc = run_cell_changes[idx + 1] if (idx + 1) < len(run_cell_changes) else r_end
            if (r_end - fc) <= 160 and (idx + 1) == len(run_cell_changes):
                ld_e = r_end
            else:
                ld_e = min(next_fc, fc + 120)
            if fade_keep > 0:
                ld_e = max(ld_s, ld_e - fade_keep)
            if ld_e > ld_s:
                raw_excluded.append((ld_s, ld_e))
                if idx > 0 and load_spans and load_spans[-1][1] >= ld_s:
                    load_spans[-1] = (load_spans[-1][0], max(load_spans[-1][1], ld_e))
                else:
                    load_spans.append((ld_s, ld_e))

    excluded_runs: list[tuple[int, int]] = []
    for ex_rs, ex_re in sorted(raw_excluded):
        if excluded_runs and ex_rs <= excluded_runs[-1][1]:
            excluded_runs[-1] = (excluded_runs[-1][0], max(excluded_runs[-1][1], ex_re))
        else:
            excluded_runs.append((ex_rs, ex_re))

    def _is_excluded(fr: int) -> bool:
        return any(ex_s <= fr < ex_e for ex_s, ex_e in excluded_runs)

    def _excluded_overlap(a: int, b: int) -> int:
        if b <= a or not excluded_runs:
            return 0
        ov = 0
        for ex_s, ex_e in excluded_runs:
            if ex_e <= a:
                continue
            if ex_s >= b:
                break
            ov += min(b, ex_e) - max(a, ex_s)
        return ov

    cum: dict[int, int] = {world_start: 0}
    acc = 0
    prev_f = world_start
    prev_m = by_f[world_start].mode
    for s in ordered:
        if s.frame <= world_start:
            continue
        span = s.frame - prev_f
        if prev_m == 1:
            acc += span
        else:
            acc += span - _excluded_overlap(prev_f, s.frame)
        cum[s.frame] = acc
        prev_f, prev_m = s.frame, s.mode
    keys = sorted(cum)
    last_f = ordered[-1].frame

    def _shim_at(fr: int) -> int:
        if fr <= world_start:
            return 0
        if fr in cum:
            return cum[fr]
        pos = bisect_right(keys, fr) - 1
        k = keys[max(0, pos)]
        if by_f[k].mode == 1:
            return cum[k] + (fr - k)
        if k == last_f and _is_excluded(k):
            return cum[k]
        return cum[k] + (fr - k) - _excluded_overlap(k, fr)

    # Exposed for the load-paused shim (H-23): extract_shim_script_from_retail_script moves
    # events that fall inside a Retail load to just after it and emits a load_mark per span.
    _shim_at.load_spans = load_spans  # type: ignore[attr-defined]
    # Starts of the spans above that are same-cell loads (H-108): their load_mark carries `jump`,
    # because the shim must detect them by the position jump instead of a cell change.
    _shim_at.jump_load_starts = frozenset(  # type: ignore[attr-defined]
        ld_s for ld_s, _ld_e in load_spans if ld_s in jump_load_starts
    )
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


def parse_shim_state_jsonl(path: Path) -> list[StateSample]:
    """Parse per-frame PDB telemetry JSONL emitted by vib_sdl2_shim (VIBQA_STATE_LOG)."""
    samples: list[StateSample] = []
    if not path.is_file():
        return samples

    world_start: int | None = None
    prev_frame: int | None = None
    prev_mode = 1
    active_wf = 0
    active_us: int | None = None

    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        s = line.strip()
        if not s:
            continue
        try:
            obj = json.loads(s)
        except json.JSONDecodeError:
            continue
        if not isinstance(obj, dict) or "frame" not in obj:
            continue
        try:
            frame = int(obj["frame"])
        except (TypeError, ValueError):
            continue

        mode = _parse_int_or_hex(obj.get("mode"), 0)
        raw_cid = obj.get("cell_id", "00000000")
        if isinstance(raw_cid, int) and not isinstance(raw_cid, bool):
            cell_id = f"{raw_cid & 0xFFFFFFFF:08X}"
        else:
            cell_id = _normalize_cell_id(str(raw_cid or "00000000")) or "00000000"
        cflags = _parse_int_or_hex(obj.get("cflags"), 0)

        raw_pos = obj.get("pos") or (0.0, 0.0, 0.0)
        pos_list = list(raw_pos) if isinstance(raw_pos, (list, tuple)) else [0.0, 0.0, 0.0]
        while len(pos_list) < 3:
            pos_list.append(0.0)
        pos = (
            _safe_float(pos_list[0]),
            _safe_float(pos_list[1]),
            _safe_float(pos_list[2]),
        )

        raw_rot = obj.get("rot")
        if isinstance(raw_rot, (list, tuple)):
            rot_list = list(raw_rot)
            has_pitch = len(rot_list) >= 2
            pitch = _safe_float(rot_list[0]) if len(rot_list) >= 1 else 0.0
            yaw = _safe_float(rot_list[1]) if len(rot_list) >= 2 else pitch
            if len(rot_list) == 1 and "pitch" not in obj:
                pitch = 0.0
                has_pitch = False
        else:
            has_pitch = "pitch" in obj and obj["pitch"] is not None
            pitch = _safe_float(obj.get("pitch"), 0.0)
            yaw = _safe_float(obj.get("yaw"), 0.0)

        wf_raw = obj.get("world_frame")
        explicit_wf = int(wf_raw) if wf_raw is not None else None
        in_world = (explicit_wf == 0) or (mode == 1 and _cell_populated(cell_id))

        raw_dt_us = obj.get("dt_us")
        dt_us_val: int | None = None
        if raw_dt_us is not None and not isinstance(raw_dt_us, bool):
            try:
                dt_us_val = int(raw_dt_us)
            except (TypeError, ValueError):
                dt_us_val = None

        if in_world and world_start is None:
            world_start = (frame - explicit_wf) if explicit_wf is not None else frame
            prev_frame = frame
            prev_mode = mode
            active_wf = explicit_wf if explicit_wf is not None else 0
            if dt_us_val is not None:
                active_us = 0
        elif world_start is not None and prev_frame is not None:
            if frame > prev_frame:
                span_f = frame - prev_frame
                if prev_mode == 1:
                    active_wf += span_f
                if mode == 1 and dt_us_val is not None:
                    active_steps = span_f if prev_mode == 1 else 1
                    active_us = (0 if active_us is None else active_us) + dt_us_val * active_steps
                prev_frame = frame
                prev_mode = mode
            elif frame == prev_frame:
                prev_mode = mode

        wf = (
            explicit_wf
            if explicit_wf is not None
            else ((frame - world_start) if world_start is not None else None)
        )

        hp = _opt_float(obj.get("hp"))
        mp = _opt_float(obj.get("mp"))
        fatigue = _opt_float(obj.get("fatigue"))
        weather_id = _normalize_optional_hex_id(obj.get("weather_id"))
        game_hour = _opt_float(obj.get("game_hour"))

        extra = dict(obj.get("extra", {})) if isinstance(obj.get("extra"), dict) else {}
        extra["source"] = "shim_state_jsonl"
        if type(obj.get("script_frame")) is int:
            extra["script_frame"] = obj["script_frame"]
        extra.setdefault("has_pitch", has_pitch)
        if world_start is not None:
            extra.setdefault("active_world_frame", active_wf)
            if active_us is not None:
                extra.setdefault("active_t_sec", round(active_us / 1_000_000.0, 6))

        raw_menus = obj.get("menus", [])
        menus = [str(m) for m in raw_menus] if isinstance(raw_menus, list) else []

        samples.append(
            StateSample(
                frame=frame,
                world_frame=wf,
                mode=mode,
                cell_id=cell_id,
                cflags=cflags,
                pos=pos,
                rot=(pitch, yaw),
                menus=menus,
                extra=extra,
                hp=hp,
                mp=mp,
                fatigue=fatigue,
                weather_id=weather_id,
                game_hour=game_hour,
            )
        )

    return samples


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
                hp=_opt_float(obj.get("hp")),
                mp=_opt_float(obj.get("mp")),
                fatigue=_opt_float(obj.get("fatigue")),
                weather_id=_normalize_optional_hex_id(obj.get("weather_id")),
                game_hour=_opt_float(obj.get("game_hour")),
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
    norm = _normalize_cell_id(cid)
    return bool(norm) and norm != "00000000"


def _is_hex_cell(cid: str) -> bool:
    s = cid.strip().upper()
    if not s:
        return False
    if s.startswith("0X"):
        raw = s[2:]
        return bool(raw) and bool(re.fullmatch(r"[0-9A-F]{1,8}", raw))
    return bool(re.fullmatch(r"[0-9A-F]{8}", s))


def _cells_compatible(ref_cell: str, cand_cell: str) -> bool | None:
    """Compare two cell identifiers.

    When both sides have hex cell IDs (with or without ``0x`` prefix), enforce
    strict equality (never wildcard). Retain coarse ``cell:...`` fallback only
    when ``cand_cell`` is a ``cell:`` coordinate tag without a hex cell ID
    while ``ref_cell`` is populated (e.g. Retail FormID vs Tier-0 Harness.log).
    """
    r_raw = (ref_cell or "").strip()
    c_raw = (cand_cell or "").strip()
    if not r_raw or not c_raw:
        return None
    r_norm = _normalize_cell_id(r_raw)
    c_norm = _normalize_cell_id(c_raw)
    r_pop = _cell_populated(r_norm)
    c_pop = _cell_populated(c_norm)
    if r_pop != c_pop:
        return False
    if not r_pop and not c_pop:
        return True
    r_hex = _is_hex_cell(r_raw)
    c_hex = _is_hex_cell(c_raw)
    if r_hex and c_hex:
        return r_norm == c_norm
    if r_hex and not c_hex and c_norm.lower().startswith("cell:") and len(c_norm) > 5:
        return True
    return r_norm == c_norm


_cells_match = _cells_compatible


def _pos_dist(a: StateSample, b: StateSample) -> float:
    dx = a.pos[0] - b.pos[0]
    dy = a.pos[1] - b.pos[1]
    dz = a.pos[2] - b.pos[2]
    return math.sqrt(dx * dx + dy * dy + dz * dz)


def _near_samples(
    kmap: dict[int, StateSample], keys: list[int], k: int, span: int = CELL_EDGE_KEYS
) -> list[StateSample]:
    """Samples of one track within ``span`` keys of ``k`` (always includes ``k`` itself)."""
    lo = bisect_left(keys, k - span)
    out: list[StateSample] = []
    for kk in keys[lo:]:
        if kk > k + span:
            break
        out.append(kmap[kk])
    return out or [kmap[k]]


def _has_teleport_near(kmap: dict[int, StateSample], keys: list[int], k: int, span: int = 8) -> bool:
    """True when consecutive samples within ``span`` keys of ``k`` jump > 100 u (same-cell SetPos)."""
    lo = bisect_left(keys, k - span)
    prev_s: StateSample | None = None
    for kk in keys[lo:]:
        if kk > k + span:
            break
        cur_s = kmap[kk]
        if prev_s is not None and _pos_dist(prev_s, cur_s) > 100.0:
            return True
        prev_s = cur_s
    return False


def _cell_changes(kmap: dict[int, StateSample]) -> list[tuple[int, Any]]:
    """(key, new cell) for each sample whose cell differs from the previous sample's."""
    out: list[tuple[int, Any]] = []
    prev: Any = None
    for k in sorted(kmap):
        cell = kmap[k].cell_id
        if prev is not None and _cells_compatible(prev, cell) is False:
            out.append((k, cell))
        prev = cell
    return out


def _anchor_cell_segments(
    ref_map: dict[int, StateSample], cand_map: dict[int, StateSample], max_shift: int
) -> tuple[dict[int, StateSample], list[int]]:
    """Re-key the candidate so each stretch between cell changes starts on Retail's change key (H-67).

    Each load can shift the unpaused key count by a frame, so over several loads the tracks drift
    further apart than the edge rule absorbs. Only when both tracks change cell the same number of
    times into the same cells, and no shift exceeds ``max_shift``; otherwise the keys are kept.
    """
    r_ch, c_ch = _cell_changes(ref_map), _cell_changes(cand_map)
    if not c_ch or len(r_ch) != len(c_ch):
        return cand_map, []
    if any(_cells_compatible(rc, cc) is False for (_, rc), (_, cc) in zip(r_ch, c_ch, strict=True)):
        return cand_map, []
    offsets = [rk - ck for (rk, _), (ck, _) in zip(r_ch, c_ch, strict=True)]
    if not any(offsets) or any(abs(o) > max_shift for o in offsets):
        return cand_map, []
    starts = [ck for ck, _ in c_ch]
    out: dict[int, StateSample] = {}
    for k in sorted(cand_map):
        j = bisect_right(starts, k) - 1
        nk = k + (offsets[j] if j >= 0 else 0)
        out.setdefault(nk, cand_map[k])
    return out, offsets


def _interp_opt_float(a: float | None, b: float | None, alpha: float) -> float | None:
    if a is not None and b is not None:
        return a + (b - a) * alpha
    return a if alpha <= 0.5 else b


def _interp_angle(a: float, b: float, alpha: float) -> float:
    delta = (b - a + math.pi) % (2.0 * math.pi) - math.pi
    return a + delta * alpha


def _build_time_track(
    samples: list[StateSample],
    *,
    fps: float,
    align_unpaused: bool,
    use_world: bool,
) -> list[tuple[float, StateSample]]:
    eff_fps = max(1e-3, float(fps))
    unpaused_at: Any = None
    if align_unpaused and use_world:
        _ws, unpaused_at = build_unpaused_frame_lookup(samples)
    has_mode1_world = any(s.world_frame is not None and s.mode == 1 for s in samples)
    by_t: dict[int, tuple[float, StateSample]] = {}
    for s in samples:
        if align_unpaused and use_world and has_mode1_world:
            if s.world_frame is None or s.mode != 1:
                continue
        elif use_world and s.world_frame is None:
            continue

        if "active_t_sec" in s.extra:
            t_sec = float(s.extra["active_t_sec"])
        elif align_unpaused and use_world:
            if "active_world_frame" in s.extra:
                t_sec = float(s.extra["active_world_frame"]) / eff_fps
            elif unpaused_at is not None:
                t_sec = float(unpaused_at(s.frame)) / eff_fps
            else:
                t_sec = float(s.world_frame or 0) / eff_fps
        elif use_world:
            t_sec = float(s.world_frame or 0) / eff_fps
        else:
            t_sec = float(s.frame) / eff_fps
        us_key = int(round(t_sec * 1_000_000.0))
        by_t[us_key] = (t_sec, s)
    return [by_t[k] for k in sorted(by_t)]


def _sample_track_at_time(
    track: list[tuple[float, StateSample]],
    times: list[float],
    target_t: float,
    *,
    max_time_gap: float,
) -> StateSample | None:
    if not track:
        return None
    pos = bisect_left(times, target_t)
    for idx in (pos - 1, pos):
        if 0 <= idx < len(times) and abs(times[idx] - target_t) <= 1e-5:
            return track[idx][1]
    if 0 < pos < len(times):
        t0, s0 = track[pos - 1]
        t1, s1 = track[pos]
        dt = t1 - t0
        if (target_t - t0) <= max_time_gap and (t1 - target_t) <= max_time_gap and dt > 1e-9:
            alpha = (target_t - t0) / dt
            near = s0 if alpha <= 0.5 else s1
            # Never interpolate across discrete teleports or cell transitions.
            if _cells_compatible(s0.cell_id, s1.cell_id) is False or _pos_dist(s0, s1) > 100.0:
                return near
            pos_i = (
                s0.pos[0] + (s1.pos[0] - s0.pos[0]) * alpha,
                s0.pos[1] + (s1.pos[1] - s0.pos[1]) * alpha,
                s0.pos[2] + (s1.pos[2] - s0.pos[2]) * alpha,
            )
            pitch_ok = s0.extra.get("has_pitch", True) and s1.extra.get("has_pitch", True)
            pitch_i = _interp_angle(s0.rot[0], s1.rot[0], alpha) if pitch_ok else near.rot[0]
            yaw_i = _interp_angle(s0.rot[1], s1.rot[1], alpha)
            hr_i: float | None = None
            if s0.game_hour is not None and s1.game_hour is not None:
                d_hr = s1.game_hour - s0.game_hour
                if d_hr > 12.0:
                    d_hr -= 24.0
                elif d_hr < -12.0:
                    d_hr += 24.0
                hr_i = (s0.game_hour + d_hr * alpha) % 24.0
            else:
                hr_i = near.game_hour
            return replace(
                near,
                pos=pos_i,
                rot=(pitch_i, yaw_i),
                hp=_interp_opt_float(s0.hp, s1.hp, alpha),
                mp=_interp_opt_float(s0.mp, s1.mp, alpha),
                fatigue=_interp_opt_float(s0.fatigue, s1.fatigue, alpha),
                game_hour=hr_i,
            )
    best_idx: int | None = None
    best_dt = max_time_gap + 1.0
    for idx in (pos - 1, pos):
        if 0 <= idx < len(times):
            d = abs(times[idx] - target_t)
            if d < best_dt:
                best_dt = d
                best_idx = idx
    if best_idx is not None and best_dt <= max_time_gap:
        return track[best_idx][1]
    return None


def compare_state_tracks(
    ref_samples: list[StateSample],
    cand_samples: list[StateSample],
    *,
    pos_eps: float = 1.0,
    angle_eps: float = 0.02,
    max_frame_gap: int = 15,
    align_unpaused: bool = False,
    ref_fps: float = 60.0,
    cand_fps: float = 60.0,
    align_time: bool = False,
) -> dict[str, Any]:
    """Compare two StateSample tracks aligned by world_frame, frame, or normalized active seconds."""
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
    use_time_align = bool(
        align_time
        or abs(float(ref_fps) - float(cand_fps)) > 1e-6
        or any("active_t_sec" in s.extra for s in ref_samples)
        or any("active_t_sec" in s.extra for s in cand_samples)
    )
    key_fn = (lambda s: s.world_frame) if use_world else (lambda s: s.frame)

    retail_offset = 0
    cell_anchor_offsets: list[int] = []
    paired: list[tuple[int, int, StateSample, StateSample]] = []
    cand_track: list[tuple[float, StateSample]] = []
    cand_times: list[float] = []
    ref_time_by_key: dict[int, float] = {}

    if use_time_align:
        ref_track = _build_time_track(
            ref_samples, fps=ref_fps, align_unpaused=align_unpaused, use_world=use_world
        )
        cand_track = _build_time_track(
            cand_samples, fps=cand_fps, align_unpaused=align_unpaused, use_world=use_world
        )
        cand_times = [t for t, _ in cand_track]
        min_fps = max(1.0, min(float(ref_fps), float(cand_fps)))
        max_time_gap = max(0.0, float(max_frame_gap)) / min_fps
        ref_map = {}
        for t_ref, s_ref in ref_track:
            rk = int(round(t_ref * 60.0))
            ref_map[rk] = s_ref
            ref_time_by_key[rk] = t_ref
        cand_map = {}
        if cand_track:
            max_cand_k = int(math.ceil(cand_times[-1] * 60.0))
            sample_keys = set(ref_map.keys()) | set(range(0, max_cand_k + 1))
            for k in sorted(sample_keys):
                t_q = ref_time_by_key.get(k, k / 60.0)
                cs = _sample_track_at_time(
                    cand_track, cand_times, t_q, max_time_gap=max(max_time_gap, 1.0 / 60.0)
                )
                if cs is not None:
                    cand_map[k] = cs
        if align_unpaused and use_world:
            cand_map, cell_anchor_offsets = _anchor_cell_segments(ref_map, cand_map, max_frame_gap)
        ref_keys = sorted(ref_map)
        cand_keys = sorted(cand_map)
        for rk in ref_keys:
            if rk in cand_map:
                paired.append((rk, rk, ref_map[rk], cand_map[rk]))
    else:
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
            has_cand_pause_meta = any(
                "active_world_frame" in s.extra or (s.world_frame is not None and s.mode != 1)
                for s in cand_samples
            )
            if has_cand_pause_meta:
                _cws, cand_unpaused_at = build_unpaused_frame_lookup(cand_samples)
                cand_map = {
                    (
                        int(s.extra["active_world_frame"])
                        if "active_world_frame" in s.extra
                        else cand_unpaused_at(s.frame)
                    ): s
                    for s in cand_samples
                    if s.world_frame is not None and s.mode == 1
                }
            else:
                cand_map = {int(k): s for s in cand_samples if (k := key_fn(s)) is not None}
        else:
            ref_map = {int(k): s for s in ref_samples if (k := key_fn(s)) is not None}
            cand_map = {int(k): s for s in cand_samples if (k := key_fn(s)) is not None}
        # Only correct the known counter convention of fixed-rate, clocked
        # Retail/shim pairs. Do this before anchoring cell transitions. The raw
        # frame numbers stay on each sample for diagnosis (including frame 0).
        if (
            use_world
            and ref_fps == cand_fps == 60
            and ref_samples[0].extra.get("source") == "retail_state_log"
            and cand_samples[0].extra.get("source") == "shim_state_jsonl"
            and "script_frame" in cand_samples[0].extra
        ):
            retail_offset = RETAIL_PRESENT_OFFSET
            ref_map = {k - retail_offset: s for k, s in ref_map.items() if k >= retail_offset}
        if align_unpaused and use_world:
            cand_map, cell_anchor_offsets = _anchor_cell_segments(ref_map, cand_map, max_frame_gap)
        ref_keys = sorted(ref_map)
        cand_keys = sorted(cand_map)

        if ref_keys and cand_keys:
            for ck in cand_keys:
                if ck in ref_map:
                    paired.append((ck, ck, ref_map[ck], cand_map[ck]))
                    continue
                # The last shim update may have no corresponding Retail Present.
                # Do not duplicate an endpoint to fill that missing observation.
                if retail_offset and not ref_keys[0] <= ck <= ref_keys[-1]:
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
    max_paired_pos_drift = 0.0
    start_pos_drift: float | None = None
    max_yaw_drift = 0.0
    max_pitch_drift = 0.0
    first_cell_mismatch: int | None = None
    first_pos_drift_frame: int | None = None
    max_gap_used = 0
    max_hp_drift: float | None = None
    max_mp_drift: float | None = None
    max_fatigue_drift: float | None = None
    max_game_hour_drift: float | None = None
    weather_mismatches = 0
    weather_pairs = 0
    all_rows: list[dict[str, Any]] = []

    # A pair that straddles a cell change only because one track's key count is off by a frame or
    # two (menu-transition jitter shifts every later unpaused key, H-31) is not a cell mismatch:
    # skip it when the candidate's cell occurs in Retail within CELL_EDGE_KEYS keys of the pair,
    # and Retail's cell occurs in the candidate within the same window. A real divergence keeps
    # mismatching on the following samples and is still counted there.
    def _cell_near(kmap: dict[int, StateSample], keys: list[int], k: int, cell: Any) -> bool:
        lo = bisect_left(keys, k - CELL_EDGE_KEYS)
        for kk in keys[lo:]:
            if kk > k + CELL_EDGE_KEYS:
                break
            if _cells_compatible(kmap[kk].cell_id, cell) is True:
                return True
        return False

    cell_edge_pairs = 0
    motion_edge_pairs = 0
    for rk, ck, r, c in paired:
        if (
            _cells_compatible(r.cell_id, c.cell_id) is False
            and _cell_near(ref_map, ref_keys, rk, c.cell_id)
            and _cell_near(cand_map, cand_keys, ck, r.cell_id)
        ):
            cell_edge_pairs += 1
            continue
        gap = abs(ck - rk)
        if gap > max_gap_used:
            max_gap_used = gap
        c_match = _cells_compatible(r.cell_id, c.cell_id)
        if c_match is False:
            cell_mismatches += 1
            if first_cell_mismatch is None:
                first_cell_mismatch = int(ck)
        if r.mode != c.mode:
            mode_mismatches += 1
        if r.hp is not None and c.hp is not None:
            d_hp = abs(r.hp - c.hp)
            max_hp_drift = d_hp if max_hp_drift is None else max(max_hp_drift, d_hp)
        if r.mp is not None and c.mp is not None:
            d_mp = abs(r.mp - c.mp)
            max_mp_drift = d_mp if max_mp_drift is None else max(max_mp_drift, d_mp)
        if r.fatigue is not None and c.fatigue is not None:
            d_fat = abs(r.fatigue - c.fatigue)
            max_fatigue_drift = d_fat if max_fatigue_drift is None else max(max_fatigue_drift, d_fat)
        if r.game_hour is not None and c.game_hour is not None:
            d_hr = abs(r.game_hour - c.game_hour)
            if d_hr > 12.0:
                d_hr = abs(24.0 - d_hr)
            max_game_hour_drift = d_hr if max_game_hour_drift is None else max(max_game_hour_drift, d_hr)
        if r.weather_id is not None and c.weather_id is not None:
            weather_pairs += 1
            rw = _normalize_optional_hex_id(r.weather_id)
            cw = _normalize_optional_hex_id(c.weather_id)
            if rw != cw:
                weather_mismatches += 1
        raw_dist = _pos_dist(r, c)
        max_paired_pos_drift = max(max_paired_pos_drift, raw_dist)
        raw_yaw_d = _angle_diff(r.rot[1], c.rot[1])
        pitch_ok = r.extra.get("has_pitch", True) and c.extra.get("has_pitch", True)
        raw_pitch_d = _angle_diff(r.rot[0], c.rot[0]) if pitch_ok else 0.0
        # Same edge rule as cells, for continuous values: when the tracks' keys are 1..3 apart
        # (H-31 jitter), a step change (scripted 45.8 deg mouse turn, teleport) would otherwise
        # score its full size on one sample. Take the closest sample within CELL_EDGE_KEYS on
        # each side and keep the larger of the two; a lasting divergence still counts in full.
        edge_span = (
            8
            if (
                use_time_align
                and raw_dist > 100.0
                and (_has_teleport_near(ref_map, ref_keys, rk) or _has_teleport_near(cand_map, cand_keys, ck))
            )
            else CELL_EDGE_KEYS
        )
        r_near = _near_samples(ref_map, ref_keys, rk, span=edge_span)
        c_near = _near_samples(cand_map, cand_keys, ck, span=edge_span)
        if use_time_align and cand_track:
            t_center = ref_time_by_key.get(rk, ck / 60.0)
            t_win = edge_span / 60.0 + 1e-6
            lo_t = bisect_left(cand_times, t_center - t_win)
            for idx_t in range(lo_t, len(cand_times)):
                if cand_times[idx_t] > t_center + t_win:
                    break
                c_near.append(cand_track[idx_t][1])
        dist = max(
            min(_pos_dist(rr, c) for rr in r_near), min(_pos_dist(r, cc) for cc in c_near)
        )
        yaw_d = max(
            min(_angle_diff(rr.rot[1], c.rot[1]) for rr in r_near),
            min(_angle_diff(r.rot[1], cc.rot[1]) for cc in c_near),
        )
        pitch_d = (
            max(
                min(_angle_diff(rr.rot[0], c.rot[0]) for rr in r_near),
                min(_angle_diff(r.rot[0], cc.rot[0]) for cc in c_near),
            )
            if pitch_ok
            else 0.0
        )
        if dist + 1e-6 < raw_dist and raw_dist > pos_eps:
            motion_edge_pairs += 1
        elif yaw_d + 1e-9 < raw_yaw_d and raw_yaw_d > angle_eps:
            motion_edge_pairs += 1
        elif pitch_d + 1e-9 < raw_pitch_d and raw_pitch_d > angle_eps:
            motion_edge_pairs += 1
        if start_pos_drift is None:
            start_pos_drift = dist
        if dist > max_pos_drift:
            max_pos_drift = dist
        if dist > pos_eps and first_pos_drift_frame is None:
            first_pos_drift_frame = int(ck)
        if pitch_ok:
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
                "paired_pos_drift": round(raw_dist, 4),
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
        "time_sec"
        if use_time_align
        else (
            "unpaused_world_frame"
            if (align_unpaused and use_world)
            else ("world_frame" if use_world else "frame")
        )
    )
    end_pos_drift = float(all_rows[-1]["pos_drift"]) if all_rows else None
    rms_pos_drift = (
        math.sqrt(sum(float(r["pos_drift"]) ** 2 for r in all_rows) / len(all_rows))
        if all_rows
        else None
    )
    metrics: dict[str, Any] = {
        "cell_mismatches": cell_mismatches,
        "mode_mismatches": mode_mismatches,
        "start_pos_drift": round(start_pos_drift, 4) if start_pos_drift is not None else None,
        "end_pos_drift": round(end_pos_drift, 4) if end_pos_drift is not None else None,
        "rms_pos_drift": round(rms_pos_drift, 4) if rms_pos_drift is not None else None,
        "max_pos_drift": round(max_pos_drift, 4),
        "max_paired_pos_drift": round(max_paired_pos_drift, 4),
        "retail_present_offset": retail_offset,
        "max_yaw_drift": round(max_yaw_drift, 5),
        "max_pitch_drift": round(max_pitch_drift, 5),
        "max_frame_gap_used": max_gap_used,
        "first_cell_mismatch": first_cell_mismatch,
        "first_pos_drift_frame": first_pos_drift_frame,
        "cell_edge_pairs_skipped": cell_edge_pairs,
        "motion_edge_pairs_adjusted": motion_edge_pairs,
        "cell_anchor_offsets": cell_anchor_offsets,
    }
    if max_hp_drift is not None:
        metrics["max_hp_drift"] = round(max_hp_drift, 4)
    if max_mp_drift is not None:
        metrics["max_mp_drift"] = round(max_mp_drift, 4)
    if max_fatigue_drift is not None:
        metrics["max_fatigue_drift"] = round(max_fatigue_drift, 4)
    if max_game_hour_drift is not None:
        metrics["max_game_hour_drift"] = round(max_game_hour_drift, 5)
    if weather_pairs > 0:
        metrics["weather_mismatches"] = weather_mismatches

    return {
        "comparable": len(paired) > 0,
        "aligned_by": aligned_by,
        "cand_source": next(iter(cand_sources), "state_jsonl"),
        "shared_samples": len(paired),
        "ref_count": len(ref_samples),
        "cand_count": len(cand_samples),
        "ref_world_entry": ref_world_entry,
        "cand_world_entry": cand_world_entry,
        "metrics": metrics,
        "matched_samples": matched_samples,
        "findings": findings,
    }


def compare_run_state(
    retail_state_path: Path | None = None,
    shim_state_path: Path | None = None,
    harness_log_path: Path | None = None,
    state_jsonl_path: Path | None = None,
    fps_frames_path: Path | None = None,
    *,
    ref_samples: list[StateSample] | None = None,
    cand_samples: list[StateSample] | None = None,
    harness_frame_sec: float = 1.0 / 60.0,
    pos_eps: float = 1.0,
    angle_eps: float = 0.02,
    max_frame_gap: int = 15,
    align_unpaused: bool = False,
    console_intervals: list[tuple[int, int]] | None = None,
    save_frames: dict[str, int] | None = None,
    align_shim: bool = False,
    loading_fade_frames: int = 0,
    ref_fps: float = 60.0,
    cand_fps: float = 60.0,
    align_time: bool = False,
) -> dict[str, Any]:
    """Compare a Retail run against a Viblivion run using best available candidate telemetry.

    Candidate telemetry priority:
      1. ``shim_state_path`` (VIBQA_STATE_LOG JSONL) when present, non-empty, and non-empty parse
      2. ``state_jsonl_path`` (native state.jsonl) when present and non-empty
      3. ``harness_log_path`` (+ optional ``fps_frames_path``) as seamless Tier-0 fallback
    """
    if ref_samples is None:
        ref = parse_retail_state_log(Path(retail_state_path)) if retail_state_path is not None else []
    else:
        ref = list(ref_samples)

    cand: list[StateSample] = []
    selected_source: str | None = None
    if cand_samples is not None:
        cand = list(cand_samples)
    else:
        if shim_state_path is not None:
            sp = Path(shim_state_path)
            if sp.is_file() and sp.stat().st_size > 0:
                parsed_shim = parse_shim_state_jsonl(sp)
                if parsed_shim:
                    cand = parsed_shim
                    selected_source = "shim_state_jsonl"
        if not cand and state_jsonl_path is not None:
            sjp = Path(state_jsonl_path)
            if sjp.is_file() and sjp.stat().st_size > 0:
                parsed_jsonl = parse_viblivion_state_jsonl(sjp)
                if parsed_jsonl:
                    cand = parsed_jsonl
                    selected_source = "state_jsonl"
        if not cand and harness_log_path is not None:
            cand = parse_viblivion_harness_log(
                Path(harness_log_path),
                fps_frames_path=Path(fps_frames_path) if fps_frames_path is not None else None,
                frame_sec=harness_frame_sec,
            )
            if cand:
                selected_source = "harness_log"

    used_shim_align = False
    if (
        ref
        and not align_unpaused
        and (align_shim or console_intervals is not None or save_frames is not None)
    ):
        ws, shim_at = build_shim_frame_lookup(
            ref,
            console_intervals=console_intervals,
            save_frames=save_frames,
            loading_fade_frames=loading_fade_frames,
        )
        if ws is not None:
            ref = [
                replace(s, world_frame=shim_at(s.frame)) if s.frame >= ws else s
                for s in ref
            ]
            used_shim_align = True

    res = compare_state_tracks(
        ref,
        cand,
        pos_eps=pos_eps,
        angle_eps=angle_eps,
        max_frame_gap=max_frame_gap,
        align_unpaused=align_unpaused,
        ref_fps=ref_fps,
        cand_fps=cand_fps,
        align_time=align_time,
    )
    if selected_source is not None:
        res["cand_source"] = selected_source
    else:
        res.setdefault("cand_source", None)
    if used_shim_align and res.get("comparable") and res.get("aligned_by") == "world_frame":
        res["aligned_by"] = "shim_world_frame"
    return res


def _summarize_fps_frames_csv(csv_path: Path | None) -> dict[str, Any]:
    if csv_path is None or not csv_path.is_file():
        return {"present": False, "total_frames": 0, "in_world_frames": 0}
    total = 0
    in_world = 0
    first_world_t_ms: float | None = None
    last_world_t_ms: float | None = None
    try:
        with csv_path.open(encoding="utf-8", errors="replace") as fh:
            for row in csv.DictReader(fh):
                total += 1
                in_w = row.get("in_world", "0")
                t_raw = row.get("t_ms")
                if in_w not in ("0", "", None):
                    in_world += 1
                    if t_raw is not None:
                        t_ms = float(t_raw)
                        if first_world_t_ms is None:
                            first_world_t_ms = t_ms
                        last_world_t_ms = t_ms
    except (OSError, ValueError):
        return {"present": False, "total_frames": total, "in_world_frames": in_world}
    world_span_s = (
        round((last_world_t_ms - first_world_t_ms) / 1000.0, 4)
        if (first_world_t_ms is not None and last_world_t_ms is not None)
        else None
    )
    return {
        "present": True,
        "total_frames": total,
        "in_world_frames": in_world,
        "world_span_s": world_span_s,
    }


def _travel_distance(samples: list[StateSample]) -> float:
    active = [s for s in samples if s.world_frame is not None and s.mode == 1]
    if len(active) < 2:
        return 0.0
    total = 0.0
    prev = active[0]
    for cur in active[1:]:
        step = _pos_dist(prev, cur)
        # Exclude discrete teleports (> 100 u in a single frame) from continuous locomotion distance.
        if step <= 100.0 and _cells_compatible(prev.cell_id, cur.cell_id) is not False:
            total += step
        prev = cur
    return round(total, 4)


def compare_multi_fps_trajectories(
    ref_dir: Path,
    cand_dirs: dict[str, tuple[Path, float]],
    *,
    ref_fps: float = 60.0,
    ref_is_retail: bool = False,
    pos_eps: float = 2.0,
    rel_travel_eps: float = 0.01,
    hp_eps: float = 1.0,
) -> dict[str, Any]:
    """Compare a 60 Hz reference run directory against multiple high-FPS / VRR run directories.

    Checks ``shim_state.jsonl`` (or ``state.log`` / ``Harness.log`` fallback), ``Harness.log``
    ``LogPlayerStats`` / console lines, and ``FPSFrames.csv`` frame counts across framerates.
    """
    from vibqa.compare.subsystem_diff import compare_console_assertions, parse_harness_audio_and_stats

    if ref_is_retail and (ref_dir / "state.log").is_file():
        ref_samples = parse_retail_state_log(ref_dir / "state.log")
    elif (ref_dir / "shim_state.jsonl").is_file():
        ref_samples = parse_shim_state_jsonl(ref_dir / "shim_state.jsonl")
    else:
        ref_samples = parse_viblivion_harness_log(
            ref_dir / "Harness.log",
            fps_frames_path=(ref_dir / "FPSFrames.csv") if (ref_dir / "FPSFrames.csv").is_file() else None,
        )

    travel_u = _travel_distance(ref_samples)
    eff_pos_gate = max(float(pos_eps), travel_u * float(rel_travel_eps))
    ref_harness = parse_harness_audio_and_stats(ref_dir / "Harness.log")
    ref_fps_csv = _summarize_fps_frames_csv(ref_dir / "FPSFrames.csv")

    per_rate: dict[str, Any] = {}
    all_passed = True
    for label, (c_dir, c_fps) in cand_dirs.items():
        if (c_dir / "shim_state.jsonl").is_file():
            c_samples = parse_shim_state_jsonl(c_dir / "shim_state.jsonl")
        else:
            c_samples = parse_viblivion_harness_log(
                c_dir / "Harness.log",
                fps_frames_path=(c_dir / "FPSFrames.csv") if (c_dir / "FPSFrames.csv").is_file() else None,
                frame_sec=1.0 / max(1.0, float(c_fps)),
            )
        track_cmp = compare_state_tracks(
            ref_samples,
            c_samples,
            pos_eps=eff_pos_gate,
            align_unpaused=True,
            ref_fps=ref_fps,
            cand_fps=c_fps,
            align_time=True,
        )
        c_harness = parse_harness_audio_and_stats(c_dir / "Harness.log")
        ref_con = ref_harness.get("console_lines", [])
        cand_con = c_harness.get("console_lines", [])
        con_cmp = (
            compare_console_assertions(ref_con, cand_con)
            if (ref_con or cand_con)
            else {"match": True}
        )
        c_fps_csv = _summarize_fps_frames_csv(c_dir / "FPSFrames.csv")
        m = track_cmp.get("metrics") or {}
        max_pos = float(m.get("max_pos_drift") or 0.0)
        end_pos = float(m.get("end_pos_drift") or 0.0)
        rms_pos = float(m.get("rms_pos_drift") or 0.0)
        max_hp = float(m.get("max_hp_drift") or 0.0)
        cell_mm = int(m.get("cell_mismatches") or 0)
        pos_ok = max_pos <= eff_pos_gate or (
            end_pos <= eff_pos_gate and rms_pos <= max(eff_pos_gate, 5.0)
        )
        passed = (
            bool(track_cmp.get("comparable"))
            and cell_mm == 0
            and pos_ok
            and max_hp <= hp_eps
        )
        if not passed:
            all_passed = False
        per_rate[label] = {
            "cand_fps": c_fps,
            "passed": passed,
            "pos_gate_u": round(eff_pos_gate, 4),
            "max_pos_drift": round(max_pos, 4),
            "end_pos_drift": round(end_pos, 4),
            "rms_pos_drift": m.get("rms_pos_drift"),
            "max_yaw_drift_deg": round(math.degrees(float(m.get("max_yaw_drift") or 0.0)), 3),
            "max_hp_drift": round(max_hp, 4) if m.get("max_hp_drift") is not None else None,
            "cell_mismatches": cell_mm,
            "shared_samples": track_cmp.get("shared_samples", 0),
            "aligned_by": track_cmp.get("aligned_by"),
            "console_match": bool(con_cmp.get("match", True)),
            "fps_frames": c_fps_csv,
            "player_stats": c_harness.get("player_stats"),
        }

    return {
        "ref_fps": ref_fps,
        "ref_travel_distance_u": travel_u,
        "effective_pos_gate_u": round(eff_pos_gate, 4),
        "ref_fps_frames": ref_fps_csv,
        "ref_player_stats": ref_harness.get("player_stats"),
        "all_passed": all_passed,
        "rates": per_rate,
    }
