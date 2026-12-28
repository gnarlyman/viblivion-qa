"""Release fetcher and Tier-0 FpsUnlock scenario runner for 64-bit viblivion."""

from __future__ import annotations

import csv
import ctypes
import hashlib
import json
import math
import os
import re
import shutil
import statistics
import subprocess
import threading
import time
import urllib.request
import zipfile
from collections.abc import Callable
from fractions import Fraction
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.compare.gpu_profiles import (
    VALID_GPU_PROFILES,
    VulkanLayerUnavailableError,
    build_gpu_profile_env,
)
from vibqa.compare.image_diff import build_archive_sheet
from vibqa.compare.orchestrator import WeatherSyncMismatchError
from vibqa.compare.pe_audit import audit_viblivion_exe
from vibqa.compare.state_diff import (
    FaceCheck,
    StateSample,
    build_shim_frame_lookup,
    build_unpaused_frame_lookup,
    parse_retail_input_log,
    parse_retail_state_log,
    parse_shim_state_jsonl,
)
from vibqa.config import AppConfig
from vibqa.crash_dumps import (
    DumpWatch,
    crash_dump_path,
    crash_place,
    dump_written_since,
    find_crash_dump,
    is_crash_exit_code,
    keep_dump,
    report_crashes,
)
from vibqa.db import Database
from vibqa.mods.inputs import mod_inputs
from vibqa.mods.store import scenario_packages
from vibqa.perf import LiveFps
from vibqa.probe_effects import archive_snapshot
from vibqa.probes import evaluate, load_probe, mapped_trigger
from vibqa.runners.common import kill_process_tree, try_ingest_shot
from vibqa.runners.console_autoclose import (
    AUTOCLOSE_CONSOLE_PREFIXES,
    find_redundant_autoclose_tilde_indices,
    is_autoclose_console_command,
)
from vibqa.runners.retail_oracle import capture_inputs_fingerprint, retail_inputs_current
from vibqa.sandbox import (
    diff_host_snapshots,
    file_sha256,
    host_watch_roots,
    ini_overrides_dict,
    normalize_ini_overrides,
    normalize_scenario_mod_overlays,
    normalize_scenario_obse_plugins,
    normalize_scenario_plugins,
    safe_remove_sandbox,
    scenario_testfile_ini_overrides,
    snapshot_host_dirs,
    stage_sandbox_data,
    write_instance_ini,
    write_instance_plugins,
    write_obse_ini_overrides,
)
from vibqa.scenarios import (
    get_current_scenario,
    load_scenario_index,
    resolve_save_checkpoints,
    resolve_scenario_mod_config,
    resolve_scenario_obse_ini_overrides,
    resolve_scenario_obse_plugins,
)
from vibqa.script_paste import expand_paste
from vibqa.weather_sync import apply_weather_pin_shifts, repro_weather_pin_skip_reason

GITHUB_REPO = "new-coke/viblivion"
RETAIL_FRAME_SEC = 1.0 / 60.0  # Matches stand-in binkw32.cpp OBLIVION_FIXED_CLOCK=1 (60.0 Hz)
# H-80: extra time past the run timeout while WER is still writing this run's crash dump.
DUMP_GRACE_S = 600.0


def _find_release_exe(root: Path) -> Path | None:
    for name in ("Oblivion64.exe", "Oblivion.exe"):
        for hit in sorted(root.rglob(name)):
            if hit.is_file():
                return hit
    return None


def _resolve_latest_release_tag() -> str:
    """Resolve the latest GitHub release tag for viblivion via gh CLI or GitHub REST API."""
    gh_res = subprocess.run(
        ["gh", "release", "view", "-R", GITHUB_REPO, "--json", "tagName", "-q", ".tagName"],
        capture_output=True,
        text=True,
    )
    if gh_res.returncode == 0 and gh_res.stdout.strip():
        return gh_res.stdout.strip()
    req = urllib.request.Request(
        f"https://api.github.com/repos/{GITHUB_REPO}/releases/latest",
        headers={"Accept": "application/vnd.github+json", "User-Agent": "viblivion-qa"},
    )
    with urllib.request.urlopen(req, timeout=20) as resp:
        payload = json.loads(resp.read().decode("utf-8"))
    resolved = str(payload.get("tag_name") or "").strip()
    if not resolved:
        raise RuntimeError(f"Could not resolve latest release tag from {GITHUB_REPO}")
    return resolved


def register_viblivion_exe(
    cfg: AppConfig,
    db: Database,
    exe_path: Path,
    *,
    label: str = "",
) -> dict[str, Any]:
    """Audit and register an existing local viblivion executable (Oblivion64.exe / Oblivion.exe)."""
    cfg.ensure_runtime_dirs()
    resolved_exe = Path(exe_path).expanduser().resolve()
    if not resolved_exe.is_file():
        raise FileNotFoundError(f"viblivion executable not found: {resolved_exe}")

    pe = audit_viblivion_exe(resolved_exe, runtime_dir=resolved_exe.parent / "viblivion")
    eff_label = (label or "").strip() or f"local-{resolved_exe.parent.name}"

    for b in db.list_builds(limit=100):
        if b["engine_kind"] == "viblivion" and Path(b["exe_path"]).resolve() == resolved_exe:
            return {
                "build_id": int(b["id"]),
                "label": str(b["label"] or eff_label),
                "exe_path": str(resolved_exe),
                "pe_audit": pe,
                "reused": True,
            }

    build_id = db.create_build(
        engine_kind="viblivion",
        branch="local",
        label=eff_label,
        exe_path=str(resolved_exe),
        status="ready" if pe["ok"] else "pe_audit_failed",
        pe_audit=pe,
        meta={"source": "local_exe"},
    )
    db.emit_event("build_finished", {"build_id": build_id, "label": eff_label, "pe_ok": pe["ok"]})
    return {
        "build_id": build_id,
        "label": eff_label,
        "exe_path": str(resolved_exe),
        "pe_audit": pe,
        "reused": False,
    }


def fetch_viblivion_release(
    cfg: AppConfig,
    db: Database,
    *,
    tag: str = "latest",
) -> dict[str, Any]:
    """Download, extract, and PE-audit an official viblivion Windows x64 release."""
    cfg.ensure_runtime_dirs()
    eff_tag = str(tag or "latest").strip()
    if eff_tag.lower() == "latest":
        eff_tag = _resolve_latest_release_tag()
    rel_dir = cfg.builds_dir / f"release-{eff_tag}"
    rel_dir.mkdir(parents=True, exist_ok=True)
    zip_name = f"viblivion-{eff_tag}-windows-x64.zip"
    zip_path = rel_dir / zip_name

    exe_path = _find_release_exe(rel_dir)
    if exe_path is None:
        if not zip_path.is_file():
            gh_res = subprocess.run(
                [
                    "gh",
                    "release",
                    "download",
                    eff_tag,
                    "-R",
                    GITHUB_REPO,
                    "-p",
                    "*windows-x64*.zip",
                    "-D",
                    str(rel_dir),
                ],
                capture_output=True,
                text=True,
            )
            zips = sorted(rel_dir.glob("*windows-x64*.zip"))
            if zips:
                zip_path = zips[0]
            elif gh_res.returncode != 0:
                url = f"https://github.com/{GITHUB_REPO}/releases/download/{eff_tag}/{zip_name}"
                urllib.request.urlretrieve(url, zip_path)

        for _ in range(3):
            with zipfile.ZipFile(zip_path) as zf:
                zf.extractall(rel_dir)
            exe_path = _find_release_exe(rel_dir)
            if exe_path is not None:
                break
            nested = [z for z in sorted(rel_dir.glob("*.zip")) if z != zip_path]
            if not nested:
                break
            zip_path = nested[0]
        if exe_path is None:
            raise FileNotFoundError(f"No Oblivion64.exe or Oblivion.exe found in {rel_dir}")

    pe = audit_viblivion_exe(exe_path, runtime_dir=exe_path.parent / "viblivion")
    label = f"release-{eff_tag}"
    for b in db.list_builds(limit=50):
        if (
            b["engine_kind"] == "viblivion"
            and b["label"] == label
            and b["exe_path"] == str(exe_path)
        ):
            return {
                "build_id": int(b["id"]),
                "label": label,
                "exe_path": str(exe_path),
                "pe_audit": pe,
                "reused": True,
            }

    build_id = db.create_build(
        engine_kind="viblivion",
        branch=eff_tag,
        label=label,
        exe_path=str(exe_path),
        status="ready" if pe["ok"] else "pe_audit_failed",
        pe_audit=pe,
        meta={"source": f"github:{GITHUB_REPO}:{eff_tag}"},
    )
    db.emit_event("build_finished", {"build_id": build_id, "label": label, "pe_ok": pe["ok"]})
    return {
        "build_id": build_id,
        "label": label,
        "exe_path": str(exe_path),
        "pe_audit": pe,
        "reused": False,
    }


def _quantize_quarter(sec: float) -> float:
    return round(sec * 4.0) / 4.0


def _fmt_sec(sec: float) -> float:
    """Format seconds to match MSVC snprintf('%g') 6-significant-digit precision."""
    return float(f"{round(sec, 4):.6g}")


def _fmt_sec_floor(sec: float) -> float:
    """Floor seconds so virtual 60 Hz frames fire on exact frame N (never N+1).

    The value is written to the INI with ``%.6g`` (6 significant digits), so it is
    floored to as many decimals as 6 significant digits can hold (at most 4).
    Flooring to 4 decimals first and then printing ``%.6g`` would round times of
    100 s or more back *up* to 3 decimals and fire one frame late (H-24).
    """
    if sec <= 0.0:
        return 0.0
    int_digits = len(str(int(sec)))
    q = 10 ** max(0, min(4, 6 - int_digits))
    return float(f"{math.floor(sec * q + 1e-6) / q:.6g}")


# H-87: viblivion reads INI string settings with a 0x100-byte buffer (XINISetting.cpp, vanilla
# `GetPrivateProfileString(..., acValue, 0x100, ...)`), so it keeps at most 255 characters of
# `sHarnessShots`. Every shot past the cut was silently lost, and a cut token (e.g. "51.3166" -> "5")
# fired a bogus shot at the wrong time.
HARNESS_INI_STRING_CAP = 255
# A compacted shot time stays at least this fraction of a frame above the previous frame boundary.
SHOT_COMPACT_MARGIN_FRAMES = Fraction(1, 4)


class HarnessShotsEncoding(NamedTuple):
    """`sHarnessShots` as written to the INI, and the file name each shot is saved under."""

    text: str
    names: list[str]  # HarnessShot_<%g>.png per shot, in order (dropped shots included)
    raw_len: int  # length of the plain `%.6g` join
    compacted: bool
    dropped: int  # shots cut because even the encoded string is longer than the cap


def _shot_fire_frame(token: str, fps: int) -> int:
    """Harness-clock frame on which a shot time fires on the shim's virtual clock.

    FpsUnlock::HarnessTick takes shot i when `fsince >= atof(token_i)`, where `fsince` is
    (QPC(now) - QPC(mark)) / QPF and the shim returns QPC(frame) = base + floor(frame * QPF / fps).
    So `fsince` at harness frame k is k / fps (within 1 QPC tick), and a time t fires on the
    first frame k with k / fps >= t: k = ceil(t * fps).
    """
    return math.ceil(Fraction(token) * fps)


def _compact_shot_token(token: str, fps: int) -> str:
    """Shortest decimal that fires on the same virtual frame as `token` (see `_shot_fire_frame`).

    The result c satisfies (k - 1 + margin) / fps <= c <= t, where t = float(token) and k is its
    firing frame: c <= t means it is reached no later than t, and c stays a quarter frame above
    frame k - 1, so it cannot fire a frame early. Among the shortest candidates the largest
    (closest to t) is chosen. A time already in the bottom quarter of its frame is kept as is.
    """
    t = Fraction(token)
    if t <= 0:
        return token
    k = _shot_fire_frame(token, fps)
    lo = (Fraction(k - 1) + SHOT_COMPACT_MARGIN_FRAMES) / fps
    if t < lo:
        return token
    for digits in range(0, 7):
        scale = 10**digits
        cand = Fraction(math.floor(t * scale), scale)
        if cand >= lo:
            out = f"{float(cand):.6g}"
            # The game names the file with %g (6 significant digits): the token must round-trip.
            if Fraction(out) == cand and len(out) <= len(token):
                return out
            break
    return token


def encode_harness_shots(
    shot_secs: list[float],
    *,
    fps: int | None,
    cap: int = HARNESS_INI_STRING_CAP,
) -> HarnessShotsEncoding:
    """Encode shot times for `sHarnessShots` so the game reads every one of them (H-87).

    - If the plain `%.6g` join fits in `cap` characters, it is used unchanged.
    - Otherwise, when `fps` is given (shim mode: a virtual fps-Hz clock), each time is replaced by
      the shortest decimal that fires on the same frame (`_compact_shot_token`).
    - If the string is still too long, only whole tokens are written (never a cut one), and the
      count of shots left out is returned as `dropped`.
    """
    plain = [f"{s:.6g}" for s in shot_secs]
    raw_len = len(",".join(plain))
    tokens = plain
    compacted = False
    if raw_len > cap and fps:
        tokens = [_compact_shot_token(tok, int(fps)) for tok in plain]
        compacted = tokens != plain
    kept = len(tokens)
    while kept and len(",".join(tokens[:kept])) > cap:
        kept -= 1
    names = [f"HarnessShot_{tok}.png" for tok in tokens]
    return HarnessShotsEncoding(
        text=",".join(tokens[:kept]),
        names=names,
        raw_len=raw_len,
        compacted=compacted,
        dropped=len(tokens) - kept,
    )


def harness_shots_message(report: dict[str, Any]) -> str:
    """One-line note on how sHarnessShots met the INI cap ("" when the plain list fits).

    Shots moved later than their labelled frame (H-100) are always reported.
    """
    retimed = (report or {}).get("retimed") or []
    retimed_msg = (
        f"WARNING: {len(retimed)} shot(s) taken later than their labelled frame "
        f"(frame, frames late: {retimed[:8]}{' ...' if len(retimed) > 8 else ''}) (H-100)"
        if retimed
        else ""
    )
    if not report or int(report.get("raw_len") or 0) <= int(report.get("ini_cap") or 0):
        return retimed_msg
    if retimed_msg:
        return f"{harness_shots_message({**report, 'retimed': []})}; {retimed_msg}"
    msg = (
        f"{report['shots']} shot times need {report['raw_len']} chars, over the game's "
        f"{report['ini_cap']}-char INI cap (H-87); "
    )
    ini_how = (
        f"INI value re-encoded to {report['encoded_len']} chars on the same frames"
        if report.get("compacted")
        else f"INI value {report['encoded_len']} chars (not re-encoded: no virtual clock)"
    )
    if report.get("shim_full_list"):
        msg += f"full list ({len(report['shim_full_list'])} chars) passed to the shim; {ini_how}"
        if report.get("ini_dropped"):
            msg += f" as the fallback, which holds {report['shots'] - report['ini_dropped']} shots"
        return msg
    msg += ini_how
    if report.get("shots_dropped_ini_cap"):
        msg += (
            f"; WARNING: {report['shots_dropped_ini_cap']} trailing shot(s) still do not fit "
            f"and will not be taken (frames {report['dropped_frames']})"
        )
    return msg


VALID_HARNESS_MODES = ("tier0", "shim")


def _parse_raw_script_events(
    script_text: str, *, min_frame: int = 701
) -> list[tuple[int, str, str]]:
    """Parse `<frame> <op> [arg]` script lines at or above `min_frame`."""
    events: list[tuple[int, str, str]] = []
    for raw in script_text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split(None, 2)
        if len(parts) < 2:
            continue
        try:
            fr = int(parts[0])
        except ValueError:
            continue
        if fr < min_frame:
            continue
        op = parts[1].lower()
        arg = parts[2].strip() if len(parts) >= 3 else ""
        events.append((fr, op, arg))
    return events


def _find_console_block_indices(
    events: list[tuple[int, str, str]],
) -> tuple[set[int], list[tuple[int, int]]]:
    """Identify console open/type/enter/close spans in post-world Retail events.

    Handles both toggle-closed blocks (`0x29 ... text ... 0x1C ... 0x29`) and auto-closing
    commands (`coc` / `player.moveto`) where `0x1C` closes the console without a trailing `0x29`.
    Returns `(console_event_indices, console_frame_intervals)`.
    """
    n = len(events)
    console_indices: set[int] = set()
    intervals: list[tuple[int, int]] = []
    i = 0
    while i < n:
        fr, op, arg = events[i]
        if op == "key_down" and arg.lower() == "0x29":
            open_fr = fr
            after_open = i + 1
            if (
                after_open < n
                and events[after_open][1] == "key_up"
                and events[after_open][2].lower() == "0x29"
            ):
                after_open += 1
            k = after_open
            if k < n and events[k][1] == "text":
                for idx in range(i, after_open):
                    console_indices.add(idx)
                last_fr = events[after_open - 1][0]
                while k < n:
                    k_fr, k_op, k_arg = events[k]
                    if k_op == "text" or (
                        k_op in ("key_down", "key_up") and k_arg.lower() == "0x1c"
                    ):
                        console_indices.add(k)
                        last_fr = k_fr
                        k += 1
                    else:
                        break
                if k < n and events[k][1] == "key_down" and events[k][2].lower() == "0x29":
                    after_close = k + 1
                    if (
                        after_close < n
                        and events[after_close][1] == "key_up"
                        and events[after_close][2].lower() == "0x29"
                    ):
                        after_close += 1
                    if after_close >= n or events[after_close][1] != "text":
                        for idx in range(k, after_close):
                            console_indices.add(idx)
                        last_fr = events[after_close - 1][0]
                        k = after_close
                intervals.append((open_fr, last_fr))
                i = k
                continue
            # Orphan closing/stray 0x29 not opening a text block
            for idx in range(i, after_open):
                console_indices.add(idx)
            i = after_open
            continue
        if op == "text":
            # Synthetic or snippet console line without leading 0x29: console iff paired with 0x1C Enter
            k = i + 1
            saw_enter = False
            while k < n:
                _, k_op, k_arg = events[k]
                if k_op == "text" or (k_op in ("key_down", "key_up") and k_arg.lower() == "0x1c"):
                    if k_op in ("key_down", "key_up") and k_arg.lower() == "0x1c":
                        saw_enter = True
                    k += 1
                else:
                    break
            if saw_enter:
                open_fr = fr
                last_fr = events[k - 1][0]
                for idx in range(i, k):
                    console_indices.add(idx)
                if k < n and events[k][1] == "key_down" and events[k][2].lower() == "0x29":
                    after_close = k + 1
                    if (
                        after_close < n
                        and events[after_close][1] == "key_up"
                        and events[after_close][2].lower() == "0x29"
                    ):
                        after_close += 1
                    for idx in range(k, after_close):
                        console_indices.add(idx)
                    last_fr = events[after_close - 1][0]
                    k = after_close
                intervals.append((open_fr, last_fr))
                i = k
                continue
        i += 1
    return console_indices, intervals


# H-168: shared with the Retail input builder, so both engines drop the same close keys.
_AUTOCLOSE_CONSOLE_PREFIXES = AUTOCLOSE_CONSOLE_PREFIXES
_is_autoclose_console_command = is_autoclose_console_command
_find_redundant_autoclose_tilde_indices = find_redundant_autoclose_tilde_indices


def extract_shim_script_from_retail_script(
    script_text: str,
    *,
    world_anchor_frame: int = 750,
    retail_state_samples: list[StateSample] | None = None,
    retail_save_frames: dict[str, int] | None = None,
    shim_fps: int = 60,
    shim_jitter: str = "",
    scenario_name: str | None = None,
    emit_shim_face: bool = False,
    load_pause: bool = False,
    retail_clock: bool = False,
) -> str:
    """Extract post-world raw gameplay & console input from a Retail script, mapped to 0-based shim frames.

    `retail_clock=True` (H-109) adds `<frame> clock_offset <n>` lines: the Retail frames the mapping
    excluded before that script frame, so the shim's Retail clock follows Retail's frame phase.

    Excludes pre-world main-menu clicks (handled by sHarnessLoadSave), harness-only
    `face` meta-commands (handled by `Heading` in `sHarnessConsole` unless
    `emit_shim_face=True` forwards `face <FormID>` directly to the shim), and
    redundant trailing `0x29` closes after auto-closing teleports (`coc`/`coe`/`cow`/`player.moveto`),
    while keeping all console typing (`0x29`/`text`/`0x1C`), popup-dismiss clicks,
    non-console UI text, and gameplay key/mouse events so `MenuConsole` executes
    blocks paused and preserves `prid` / `pPickRef`.
    """
    raw_events = _parse_raw_script_events(script_text, min_frame=701)
    redundant_tildes = _find_redundant_autoclose_tilde_indices(raw_events)

    shim_ws: int | None = None
    shim_at: Callable[[int], int] | None = None
    if retail_state_samples:
        shim_ws, shim_at = build_shim_frame_lookup(
            retail_state_samples,
            console_intervals=None,
            save_frames=retail_save_frames,
            load_from_cell_change=load_pause,
        )
    anchor = shim_ws if shim_ws is not None else int(world_anchor_frame)
    min_world_frame = max(701, anchor)

    fps_val = max(1, int(shim_fps))
    jitter_rates = parse_shim_jitter_rates(shim_jitter)
    rewrite_controls_return = scenario_name in (None, "s_menus_tour")

    def _map_60hz_frame(fr60: int) -> int:
        if jitter_rates:
            return shim_jitter_frame_for_us(jitter_rates, float(fr60) * 1_000_000.0 / 60.0)
        if fps_val == 60:
            return fr60
        return int(round(fr60 * fps_val / 60.0))

    # H-23 load-paused clock: each Retail load gets a load_mark (its start, in shim frames) that
    # the shim snaps its held clock to, so a +/-1 frame jitter in when this run's load starts
    # cannot shift every later input. Events Retail had *inside* its load keep their mapping
    # (collapsed onto the mark): Retail delivers them in one burst late in its load (H-21 #2),
    # which neither placement reproduces; moving them after the load was measured to be worse
    # (s_dialogue_barter 87% -> 36%: the burst is a typed `fw ...` pin that then hits gameplay).
    load_spans: list[tuple[int, int]] = (
        list(getattr(shim_at, "load_spans", [])) if (load_pause and shim_at is not None) else []
    )
    # H-108: a same-cell load (fast travel within one cell) has no cell change for the shim to
    # see; its mark says `jump`, so the shim starts the pause on the player's position jump.
    jump_starts: frozenset[int] = (
        frozenset(getattr(shim_at, "jump_load_starts", frozenset())) if load_spans else frozenset()
    )
    load_marks: list[tuple[int, int, int]] = []  # (retail ld_s, retail ld_e, shim mark)
    for ld_s, ld_e in load_spans:
        if ld_e > min_world_frame and shim_at is not None:
            load_marks.append((ld_s, ld_e, shim_at(ld_s)))

    out_events: list[tuple[int, int, str]] = []  # (shim frame, order, line)
    for ld_s, _ld_e, mark in load_marks:
        mark_fr = _map_60hz_frame(mark)
        suffix = " jump" if ld_s in jump_starts else ""
        out_events.append((mark_fr, -1, f"{mark_fr} load_mark{suffix}"))
    for idx, (fr, op, arg) in enumerate(raw_events):
        if fr < min_world_frame or idx in redundant_tildes:
            continue
        if op == "face" and (not emit_shim_face or not arg):
            continue
        if rewrite_controls_return and op == "mouse_move" and arg == "416 -120" and fr >= 3645:
            # ControlsMenu Page 1 Return button center is (530, 405) in 640x480 from (0, 480).
            # Use fr >= 3645 (shift-safe) so upstream frame shifts cannot bypass the rewrite.
            arg = "530 -75"
        base_fr = shim_at(fr) if shim_at is not None else max(0, fr - anchor)
        rel_fr = _map_60hz_frame(base_fr)
        out_events.append((rel_fr, idx, f"{rel_fr} {op} {arg}".rstrip()))

    clock_steps = (
        retail_clock_offsets(retail_state_samples, shim_at, shim_ws)
        if (retail_clock and fps_val == 60 and not jitter_rates)
        else []
    )
    for rel, off in clock_steps:
        out_events.append((rel, -2, f"{rel} clock_offset {off}"))

    if load_marks or clock_steps:
        # Stable by frame; clock_offset (-2) and load_mark (-1) lines precede inputs on the same frame.
        out_events.sort(key=lambda e: (e[0], e[1]))
    out_lines = ["# Auto-generated 0-based in-world shim input script"]
    out_lines.extend(line for _f, _o, line in out_events)
    return "\n".join(out_lines) + "\n"


def _extract_yaw_transitions(
    samples: list[StateSample],
    *,
    min_delta_rad: float = 0.005,
    render_latch_frames: int = 0,
) -> tuple[int | None, list[tuple[int, float]]]:
    """Extract Retail world-start frame and discrete heading transitions (frame, deg)."""
    world_start = next((s.frame for s in samples if s.world_frame == 0), None)
    if world_start is None:
        return None, []
    in_world = [s for s in samples if s.world_frame is not None and s.mode == 1]
    if not in_world:
        return world_start, []

    transitions: list[tuple[int, float]] = []
    prev_yaw = in_world[0].rot[1]
    for s in in_world[1:]:
        cur_yaw = s.rot[1]
        diff = abs((cur_yaw - prev_yaw + math.pi) % (2.0 * math.pi) - math.pi)
        if diff >= min_delta_rad:
            deg = math.degrees(cur_yaw) % 360.0
            transitions.append((s.frame + render_latch_frames, round(deg, 3)))
            prev_yaw = cur_yaw
    return world_start, transitions


def _extract_retail_run_reference(
    cfg: AppConfig,
    full: dict[str, Any],
) -> tuple[list[StateSample], dict[str, int], list[FaceCheck]]:
    save_frames: dict[str, int] = {}
    for cp in (full.get("summary") or {}).get("save_checkpoints") or []:
        if isinstance(cp, dict) and cp.get("name") and cp.get("frame") is not None:
            save_frames[str(cp["name"])] = int(cp["frame"])
    samples: list[StateSample] = []
    face_checks: list[FaceCheck] = []
    for art in full.get("artifacts", []):
        kind = art.get("kind")
        p = cfg.artifacts_root / art["rel_path"]
        if kind == "save_ess" and art.get("frame") is not None:
            meta = art.get("meta") or {}
            cp_name = str(meta.get("checkpoint") or Path(art["rel_path"]).stem)
            save_frames[cp_name] = int(art["frame"])
        elif kind == "state_log" and p.is_file() and not samples:
            samples = parse_retail_state_log(p)
        elif kind == "input_log" and p.is_file() and not face_checks:
            face_checks = parse_retail_input_log(p)
    return samples, save_frames, face_checks


def _validate_retail_weather_sync_baseline(
    db: Database,
    scenario_name: str,
    *,
    retail_run_id: int | None = None,
    weather_sync: bool = False,
    allow_weather_sync_mismatch: bool = False,
) -> None:
    """Enforce matching weather_sync against the scenario's Retail baseline unless overridden."""
    if allow_weather_sync_mismatch:
        return
    req_ws = bool(weather_sync)
    if retail_run_id is not None:
        ref = db.get_run(int(retail_run_id))
        if ref and ref.get("status") == "ok":
            ref_ws = bool((ref.get("summary") or {}).get("weather_sync", False))
            if ref_ws != req_ws:
                raise WeatherSyncMismatchError(
                    f"weather_sync mismatch for {scenario_name}: Retail baseline run #{ref['id']} "
                    f"used weather_sync={ref_ws}, but viblivion run requested weather_sync={req_ws}. "
                    f"Pass {'--weather-sync' if ref_ws else 'without --weather-sync'} to match, or "
                    f"--allow-weather-sync-mismatch (allow_weather_sync_mismatch=True) to override."
                )
        return

    ok_runs = [
        r
        for r in db.list_runs(scenario_name=scenario_name, engine_kind="retail", limit=20)
        if r.get("status") == "ok"
    ]
    if not ok_runs:
        return
    matching = [
        r for r in ok_runs if bool((r.get("summary") or {}).get("weather_sync", False)) == req_ws
    ]
    if not matching:
        latest = ok_runs[0]
        ref_ws = bool((latest.get("summary") or {}).get("weather_sync", False))
        raise WeatherSyncMismatchError(
            f"weather_sync mismatch for {scenario_name}: latest Retail baseline run #{latest['id']} "
            f"used weather_sync={ref_ws} (and no matching Retail run with weather_sync={req_ws} exists). "
            f"Pass {'--weather-sync' if ref_ws else 'without --weather-sync'} to match, or "
            f"--allow-weather-sync-mismatch (allow_weather_sync_mismatch=True) to override."
        )


def _load_retail_reference_for_scenario(
    cfg: AppConfig,
    db: Database,
    scenario_name: str,
    *,
    retail_run_id: int | None = None,
    weather_sync: bool = False,
    allow_weather_sync_mismatch: bool = False,
    probe: dict[str, Any] | None = None,
) -> tuple[list[StateSample], dict[str, int], list[FaceCheck]]:
    """Load Retail StateSamples, save checkpoints, and FaceChecks for scenario alignment."""
    inputs = capture_inputs_fingerprint(cfg, scenario_name, probe=probe) if probe is not None else None
    if retail_run_id is not None:
        full = db.get_run(int(retail_run_id))
        if inputs is not None and (
            not full
            or full.get("status") != "ok"
            or full.get("scenario_name") != scenario_name
            or full.get("engine_kind") != "retail"
            or not retail_inputs_current(cfg, full, inputs)
        ):
            raise ValueError(f"Retail reference run #{retail_run_id} does not match probe {scenario_name}")
        if full and full.get("status") == "ok":
            samples, save_frames, face_checks = _extract_retail_run_reference(cfg, full)
            if samples:
                return samples, save_frames, face_checks
            # H-144: never fall back silently to another golden (or none) when the named
            # Retail run's state log is unreadable; the shim would skip its load pause.
            logs = [
                str(cfg.artifacts_root / a["rel_path"])
                for a in full.get("artifacts", [])
                if a.get("kind") == "state_log"
            ]
            raise FileNotFoundError(
                f"Retail reference run #{retail_run_id} for {scenario_name} has no readable "
                f"state log under artifacts_root {cfg.artifacts_root} "
                f"(looked for: {', '.join(logs) or 'no state_log artifact'})"
            )

    ok_runs = [
        r
        for r in db.list_runs(scenario_name=scenario_name, engine_kind="retail", limit=20)
        if r.get("status") == "ok"
    ]
    preferred = [
        r
        for r in ok_runs
        if bool((r.get("summary") or {}).get("weather_sync", False)) == bool(weather_sync)
    ]
    candidates = preferred if not allow_weather_sync_mismatch else (preferred or ok_runs)
    for r in candidates:
        full = db.get_run(int(r["id"]))
        if not full or (inputs is not None and not retail_inputs_current(cfg, full, inputs)):
            continue
        samples, save_frames, face_checks = _extract_retail_run_reference(cfg, full)
        if samples:
            return samples, save_frames, face_checks

    if not weather_sync and probe is None:
        fallback = cfg.golden_dir / scenario_name / "state.log"
        fallback_in = cfg.golden_dir / scenario_name / "input.log"
        if fallback.is_file():
            return (
                parse_retail_state_log(fallback),
                {},
                parse_retail_input_log(fallback_in) if fallback_in.is_file() else [],
            )
    return [], {}, []


def extract_tier0_actions_from_retail_script(script_text: str) -> dict[str, Any]:
    """Translate a Retail stand-in input script into Tier-0 console commands & options."""
    events = _parse_raw_script_events(script_text, min_frame=701)
    console_indices, _ = _find_console_block_indices(events)

    wants_first_person = any(
        op == "key_down" and arg.lower() == "0x13" for _, op, arg in events
    )
    face_events = [(fr, arg) for fr, op, arg in events if op == "face" and arg]

    text_indices = [
        i for i, (_, op, _) in enumerate(events) if op == "text" and i in console_indices
    ]
    console_commands: list[tuple[int, str]] = []
    popup_dismiss_frames: list[int] = []
    seen_dismiss: set[int] = set()

    for pos_idx, t_idx in enumerate(text_indices):
        fr, _, cmd = events[t_idx]
        if not cmd:
            continue
        next_t_idx = text_indices[pos_idx + 1] if pos_idx + 1 < len(text_indices) else len(events)
        window = events[t_idx + 1 : next_t_idx]

        enter_f: int | None = None
        close_f: int | None = None
        for ev_fr, ev_op, ev_arg in window:
            ev_arg_l = ev_arg.lower()
            if enter_f is None and ev_op == "key_down" and ev_arg_l == "0x1c":
                enter_f = ev_fr
            elif (
                close_f is None
                and ev_op == "key_down"
                and ev_arg_l == "0x29"
                and (enter_f is None or ev_fr >= enter_f)
            ):
                close_f = ev_fr

        low_cmd = cmd.lower()
        is_deferred = low_cmd.startswith(("startquest ", "setstage ", "player.cast "))
        if is_deferred and close_f is not None:
            sched_f = close_f
        elif enter_f is not None:
            sched_f = enter_f
        else:
            sched_f = fr
        console_commands.append((sched_f, cmd))

        if low_cmd.startswith(("startquest ", "setstage ")):
            min_f = close_f if close_f is not None else (enter_f if enter_f is not None else fr)
            for ev_fr, ev_op, ev_arg in window:
                if (
                    ev_op == "mouse_button"
                    and ev_arg.lower().startswith("0 down")
                    and min_f < ev_fr <= min_f + 120
                    and ev_fr not in seen_dismiss
                ):
                    seen_dismiss.add(ev_fr)
                    popup_dismiss_frames.append(ev_fr)
                    break

    return {
        "console_commands": console_commands,
        "popup_dismiss_frames": popup_dismiss_frames,
        "wants_first_person": wants_first_person,
        "face_events": face_events,
    }


def _resolve_face_heading_deg(
    face_fr: int,
    retail_face_checks: list[FaceCheck] | None,
    retail_state_samples: list[StateSample] | None,
) -> float | None:
    if retail_face_checks:
        best_fc: FaceCheck | None = None
        best_dist = 999
        for fc in retail_face_checks:
            if fc.ok == 1:
                d = abs(int(fc.frame) - int(face_fr))
                if d <= 5 and d < best_dist:
                    best_dist = d
                    best_fc = fc
        if best_fc is not None:
            return round(math.degrees(best_fc.yaw) % 360.0, 3)
    if retail_state_samples:
        for s in retail_state_samples:
            if s.frame >= face_fr and s.mode == 1:
                return round(math.degrees(s.rot[1]) % 360.0, 3)
    return None


def build_tier0_harness_overrides(
    scenario: dict[str, Any],
    *,
    retail_state_samples: list[StateSample] | None = None,
    retail_save_frames: dict[str, int] | None = None,
    retail_face_checks: list[FaceCheck] | None = None,
    script_text: str | None = None,
    render_latch_frames: int = 0,
    frame_sec: float = RETAIL_FRAME_SEC,
    heading_lead_sec: float = RETAIL_FRAME_SEC,
    save_checkpoints: list[dict[str, Any]] | None = None,
    parity_fps: int = 0,
    harness_mode: str = "tier0",
    shim_fps: int = 60,
    shim_jitter: str = "",
    emit_shim_face: bool = False,
    load_pause: bool = False,
    shots_report: dict[str, Any] | None = None,
    shim_full_shots: bool = False,
) -> tuple[list[tuple[str, str, str]], dict[str, int]]:
    """Map scenario shot_frames/exit_frame + optional Retail state into viblivion harness INI keys.

    `shots_report`, if given, is filled with how `sHarnessShots` was encoded against the game's
    255-character INI cap (H-87), including `shots_dropped_ini_cap`. `shim_full_shots` (shim
    mode, sHarnessShots PDB RVA known) puts the full list in `shots_report["shim_full_list"]`
    for the shim (VIBQA_HARNESS_SHOTS) when the INI value cannot hold it.
    """
    if harness_mode not in VALID_HARNESS_MODES:
        raise ValueError(f"Unsupported harness_mode: {harness_mode!r}")
    is_shim = harness_mode == "shim"
    if is_shim and (int(shim_fps) < 1 or int(shim_fps) > 1000):
        raise ValueError(f"shim_fps must be 1..1000, got {shim_fps!r}")
    jitter_rates = parse_shim_jitter_rates(shim_jitter) if is_shim else []
    shim_frame_sec = (
        (1.0 / shim_jitter_mean_fps(jitter_rates))
        if jitter_rates
        else ((1.0 / int(shim_fps)) if (is_shim and int(shim_fps) != 60) else frame_sec)
    )
    shim_min_gap = (
        (1.0 / min(jitter_rates))
        if jitter_rates
        else (shim_frame_sec if is_shim else 0.05)
    )
    fmt_t = _fmt_sec_floor if is_shim else _fmt_sec
    name = str(scenario["name"])
    anchor = int(scenario.get("world_anchor_frame") or 0)
    exit_frame = int(scenario.get("exit_frame") or 1800)
    raw_shots = [int(f) for f in (scenario.get("shot_frames") or [])]

    unpaused_ws: int | None = None
    unpaused_at: Callable[[int], int] | None = None
    retail_world_start: int | None = None
    yaw_transitions: list[tuple[int, float]] = []
    if retail_state_samples:
        if is_shim:
            unpaused_ws, unpaused_at = build_shim_frame_lookup(
                retail_state_samples,
                console_intervals=None,
                save_frames=retail_save_frames,
                load_from_cell_change=load_pause,
            )
        else:
            unpaused_ws, unpaused_at = build_unpaused_frame_lookup(retail_state_samples)
        retail_world_start, yaw_transitions = _extract_yaw_transitions(
            retail_state_samples,
            render_latch_frames=render_latch_frames,
        )
        if retail_world_start is None and unpaused_ws is not None:
            retail_world_start = unpaused_ws
        if retail_world_start is not None:
            anchor = retail_world_start

    main_menu_only = bool(scenario.get("main_menu_only"))
    exact_timing = retail_world_start is not None and unpaused_at is not None
    dt_step = frame_sec if exact_timing else (1.0 / 60.0)

    def _frame_to_sec(fr: int) -> float:
        if exact_timing and unpaused_at is not None:
            return unpaused_at(int(fr)) * frame_sec
        return max(0, int(fr) - anchor) * dt_step

    shot_secs: list[float] = []
    shot_frame_times: list[tuple[int, float]] = []
    # H-100: shots that had to be moved later than their requested frame (frame, frames late).
    retimed_shots: list[tuple[int, int]] = []
    prev_sec = 0.0
    for fr in raw_shots:
        if exact_timing:
            # H-74: Retail shoots Present N (1-based, d3d9 stand-in `g_frame+1 == shot`), which is
            # rendered at clock frame N-1; the harness requests the shot at the next Present after
            # `fsince >= fAt`, so in shim mode the request time is one frame earlier.
            raw_sec = max(0.25, _frame_to_sec(fr) - (shim_frame_sec if is_shim else 0.0))
            # H-100: the game takes at most one shot per frame (FpsUnlock HarnessTick `break`s
            # after a shot) and the request is written at that frame's Present, so on the shim's
            # exact virtual clock consecutive frames are fine. The old 0.05 s (3-frame) minimum
            # moved close shots later while their files kept the requested frame label.
            min_gap = shim_min_gap if is_shim else 0.05
            sec = fmt_t(max(prev_sec + min_gap, raw_sec))
            if is_shim and sec > raw_sec + shim_min_gap / 2:
                retimed_shots.append((int(fr), round((sec - raw_sec) / shim_frame_sec)))
        elif main_menu_only:
            raw_sec = max(0.0, _frame_to_sec(fr))
            min_gap = shim_min_gap if is_shim else 0.05
            sec = fmt_t(raw_sec if not shot_secs else max(prev_sec + min_gap, raw_sec))
        elif is_shim:
            raw_sec = max(0.25, _frame_to_sec(fr) - shim_frame_sec)
            sec = fmt_t(max(prev_sec + shim_min_gap, raw_sec))
        else:
            raw_sec = max(0.5, _frame_to_sec(fr))
            sec = max(prev_sec + 0.5, _quantize_quarter(raw_sec))
        prev_sec = sec
        shot_secs.append(sec)
        shot_frame_times.append((fr, sec))
    shot_frames_out = [fr for fr, _ in shot_frame_times]

    if not shot_secs:
        shot_secs = [1.0]
        shot_frames_out = [anchor + 60]

    # H-87: the game keeps only 255 characters of sHarnessShots. A string that fits is written
    # unchanged; a longer one is re-encoded (shim: same frames, shorter decimals) and never cut
    # mid-token. The shot times used below (commands, quit) stay the unencoded ones.
    # With `shim_full_shots` the shim also gets the full plain list (VIBQA_HARNESS_SHOTS) and points
    # the setting at it, so every shot keeps its usual time and file name; the INI value is the
    # fallback for a shim that cannot.
    shots_enc = encode_harness_shots(
        shot_secs, fps=(int(shim_fps) if (is_shim and not jitter_rates) else None)
    )
    plain_tokens = [f"{s:.6g}" for s in shot_secs]
    use_full = bool(is_shim and shim_full_shots and shots_enc.raw_len > HARNESS_INI_STRING_CAP)
    shot_names = [f"HarnessShot_{tok}.png" for tok in plain_tokens] if use_full else shots_enc.names
    shot_map: dict[str, int] = dict(zip(shot_names, shot_frames_out, strict=True))
    if shots_report is not None:
        dropped_frames = (
            shot_frames_out[len(shot_secs) - shots_enc.dropped :] if shots_enc.dropped else []
        )
        shots_report.update(
            {
                "ini_cap": HARNESS_INI_STRING_CAP,
                "shots": len(shot_secs),
                "raw_len": shots_enc.raw_len,
                "encoded_len": len(shots_enc.text),
                "compacted": shots_enc.compacted,
                # Shots the INI value alone cannot carry; the shim's full list covers them.
                "ini_dropped": shots_enc.dropped,
                "ini_dropped_frames": dropped_frames,
                "shim_full_list": ",".join(plain_tokens) if use_full else "",
                "shots_dropped_ini_cap": 0 if use_full else shots_enc.dropped,
                "dropped_frames": [] if use_full else dropped_frames,
                # H-100: shots taken later than their labelled frame (two requested on one frame).
                "retimed": [list(x) for x in retimed_shots],
            }
        )

    def _apply_pause_guard(src_fr: int, t_val: float) -> float:
        for sh_fr, sh_sec in shot_frame_times:
            if src_fr > sh_fr and t_val <= sh_sec + 0.005:
                t_val = fmt_t(max(t_val, sh_sec + 0.02))
        return t_val

    cmd_items: list[tuple[float, str]] = []
    wants_first_person = False
    if name == "s_look_around" and not is_shim:
        if yaw_transitions:
            prev_t = 0.0
            for turn_fr, deg in yaw_transitions:
                raw_t = max(0.05, _frame_to_sec(turn_fr) - heading_lead_sec)
                turn_t = fmt_t(max(prev_t + 0.01, raw_t))
                prev_t = turn_t
                cmd_items.append((turn_t, f"Heading {deg:.3f}"))
        else:
            # Fallback when Retail state.log is not yet available
            for idx in range(1, min(9, len(shot_secs))):
                turn_at = max(0.5, _quantize_quarter(shot_secs[idx] - 0.25))
                deg = idx * 45
                cmd_items.append((turn_at, f"Heading {deg}"))
    elif script_text is not None:
        parsed_script = extract_tier0_actions_from_retail_script(script_text)
        wants_first_person = (not is_shim) and bool(parsed_script["wants_first_person"])
        if not is_shim:
            for cmd_fr, cmd_str in parsed_script["console_commands"]:
                t_cmd = _apply_pause_guard(
                    int(cmd_fr), fmt_t(max(0.25, _frame_to_sec(int(cmd_fr))))
                )
                cmd_items.append((t_cmd, cmd_str))
            for dis_fr in parsed_script["popup_dismiss_frames"]:
                t_dis = _apply_pause_guard(
                    int(dis_fr), fmt_t(max(0.25, _frame_to_sec(int(dis_fr))))
                )
                cmd_items.append((t_dis, "CloseMenus"))
        if not (is_shim and emit_shim_face):
            for face_fr, _fid in parsed_script["face_events"]:
                deg = _resolve_face_heading_deg(
                    int(face_fr), retail_face_checks, retail_state_samples
                )
                if deg is not None:
                    t_face = _apply_pause_guard(
                        int(face_fr), fmt_t(max(0.25, _frame_to_sec(int(face_fr))))
                    )
                    cmd_items.append((t_face, f"Heading {deg:.3f}"))
    elif name == "s_fight":
        cmd_items.append((1.0, "tgm"))
        cmd_items.append((1.5, "player.placeatme 0006E912 1 90 0"))

    checkpoints = (
        list(save_checkpoints)
        if save_checkpoints is not None
        else [{"name": "qa_end", "frame": None, "kind": "end", "label": "End of scenario"}]
    )
    next_end_sec = fmt_t(max(shot_secs[-1] + 0.50, _frame_to_sec(exit_frame)))
    end_logged = False
    for cp in checkpoints:
        cp_name = str(cp["name"])
        raw_fr = cp.get("frame")
        if raw_fr is not None:
            t_cp = _apply_pause_guard(int(raw_fr), fmt_t(max(0.25, _frame_to_sec(int(raw_fr)))))
        elif retail_save_frames and cp_name in retail_save_frames:
            t_cp = fmt_t(
                max(
                    shot_secs[-1] + 0.25,
                    _frame_to_sec(int(retail_save_frames[cp_name])),
                )
            )
            next_end_sec = fmt_t(max(next_end_sec, t_cp + 0.50))
        else:
            t_cp = next_end_sec
            next_end_sec = fmt_t(t_cp + 0.50)
        if raw_fr is None and not end_logged:
            cmd_items.append((fmt_t(max(0.25, t_cp - 0.10)), "LogPlayerStats"))
            end_logged = True
        cmd_items.append((t_cp, f"save {cp_name}"))

    cmd_items.sort(key=lambda item: item[0])
    sorted_cmds: list[str] = []
    last_t = 0.0
    max_cmd_t = 0.0
    for t_val, cmd_str in cmd_items:
        t_clean = fmt_t(t_val)
        if sorted_cmds and t_clean <= last_t:
            t_clean = fmt_t(last_t + 0.01)
        last_t = t_clean
        max_cmd_t = max(max_cmd_t, t_clean)
        sorted_cmds.append(f"{t_clean:.6g}:{cmd_str}")

    quit_after = max(shot_secs[-1] + 1.5, round(max(10.0, _frame_to_sec(exit_frame)), 2))
    if max_cmd_t > 0.0:
        quit_after = max(quit_after, round(max_cmd_t + 2.5, 3))
    quit_after = min(max(shot_secs[-1] + 1.5, quit_after), 600.0)

    overrides: list[tuple[str, str, str]] = [
        ("General", "sHarnessLoadSave", "" if main_menu_only else "weye"),
        ("General", "fHarnessLoadDelay", "0" if main_menu_only else "1.5"),
        ("General", "fHarnessQuitAfter", f"{quit_after:.6g}"),
        ("General", "iHarnessShotMethod", "1"),
        ("General", "bHarnessConsoleLog", "1"),
        ("General", "bHarnessGodMode", "0"),
        ("General", "fHarnessGameHour", "-1"),
        ("General", "sHarnessShots", shots_enc.text),
        (
            "Display",
            "iMaxFPS",
            ("1001" if (int(shim_fps) > 120 or bool(jitter_rates)) else "0")
            if is_shim
            else str(int(parity_fps)),
        ),
    ]
    if sorted_cmds:
        overrides.append(("General", "sHarnessConsole", ";".join(sorted_cmds)))
    if wants_first_person:
        overrides.append(("General", "sHarnessPadScript", "key:13"))
    if name == "s_walk" and not is_shim:
        overrides.append(("General", "fHarnessMoveSpeed", "180"))

    return overrides, shot_map


def _shim_live_frame(state_path: Path) -> int:
    """Frame of the last complete line of the shim's per-frame state log (0 if none yet)."""
    try:
        with state_path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            fh.seek(max(0, size - 4096))
            tail = fh.read().split(b"\n")
    except OSError:
        return 0
    for raw in reversed(tail[:-1] if tail and tail[-1] else tail):
        try:
            return int(json.loads(raw).get("frame") or 0)
        except (ValueError, AttributeError):
            continue
    return 0


def early_stop_note(
    status: str, clean_quit: bool, expected_shots: int, captured: int, frames_run: int, harness_txt: str
) -> str:
    """Diagnostic for a run whose game exited with code 0 before the script's end, else "".

    Such a run is kept as `ok` and compared, but its missing shots must be explained (G-01: a console
    command that runs QuitGame ended `s_world_weather_cmds` at frame ~4750 with 7/12 shots).
    """
    if status != "ok" or clean_quit or not expected_shots or captured >= int(expected_shots):
        return ""
    last_con = [ln for ln in harness_txt.splitlines() if " con: " in ln][-1:]
    note = f"game exited (code 0) at frame {frames_run} before the scenario's end"
    note += f": {captured}/{expected_shots} shots"
    if last_con:
        note += f"; last console line: {last_con[0].split(' con: ', 1)[1].strip()}"
    return note


def _parse_fps_frames(csv_path: Path) -> tuple[int, int | None, dict[str, Any]]:
    if not csv_path.is_file():
        return 0, None, {}
    try:
        with csv_path.open(encoding="utf-8", errors="replace") as fh:
            rows = list(csv.DictReader(fh))
    except OSError:
        return 0, None, {}
    if not rows:
        return 0, None, {}

    frames_run = len(rows)
    world_entry: int | None = None
    world_times: list[float] = []
    for idx, r in enumerate(rows, start=1):
        in_w = r.get("in_world", "0")
        if in_w not in ("0", "", None):
            if world_entry is None:
                world_entry = idx
            try:
                world_times.append(float(r["frame_ms"]))
            except (KeyError, ValueError):
                pass

    perf: dict[str, Any] = {}
    if world_times:
        ft = sorted(world_times)
        n = len(ft)
        mean_ms = statistics.fmean(ft)
        perf = {
            "in_world_frames": n,
            "avg_fps": round(1000.0 / mean_ms, 1) if mean_ms > 0 else None,
            "median_fps": round(1000.0 / statistics.median(ft), 1),
            "p99_frame_ms": round(ft[min(n - 1, int(0.99 * n))], 2),
            "max_frame_ms": round(ft[-1], 2),
        }
    return frames_run, world_entry, perf


def _scan_viblivion_shots(
    *,
    sandbox_dir: Path,
    art_out_dir: Path,
    shot_map: dict[str, int],
    cfg: AppConfig,
    db: Database,
    run_id: int,
    seen_shots: set[str],
    captured_pairs: list[tuple[int, Path | None, Path | None]],
) -> str | None:
    latest_sha: str | None = None
    for raw_p in sorted(sandbox_dir.glob("HarnessShot_*.png")):
        if raw_p.name in seen_shots:
            continue
        frame_num = shot_map.get(raw_p.name)
        if frame_num is None:
            # Tolerant timestamp match if C %g rounding differs subtly from shot_map key
            suffix = raw_p.stem.removeprefix("HarnessShot_")
            try:
                sec = float(suffix)
                best_fr: int | None = None
                best_err = 0.025
                for expected_name, expected_fr in shot_map.items():
                    exp_s = expected_name.removeprefix("HarnessShot_").removesuffix(".png")
                    try:
                        err = abs(sec - float(exp_s))
                    except ValueError:
                        continue
                    if err < best_err:
                        best_err = err
                        best_fr = expected_fr
                frame_num = best_fr if best_fr is not None else int(round(sec * 60.0))
            except ValueError:
                frame_num = None
        dest_name = f"vib_f{frame_num:05d}.png" if frame_num is not None else raw_p.name
        dest_p = art_out_dir / dest_name
        ingested = try_ingest_shot(raw_p, dest_p)
        if ingested is None:
            continue
        sha, sw, sh = ingested
        seen_shots.add(raw_p.name)
        db.add_artifact(
            run_id=run_id,
            kind="shot_png",
            frame=frame_num,
            rel_path=str(dest_p.relative_to(cfg.artifacts_root)),
            sha256=sha,
            width=sw,
            height=sh,
            meta={"source_name": raw_p.name},
        )
        latest_sha = sha
        if frame_num is not None:
            captured_pairs.append((frame_num, None, dest_p))
    return latest_sha


def _resolve_scenario_viblivion_ini_overrides(
    cfg: AppConfig, scenario_name: str
) -> list[tuple[str, str, str]]:
    """Return scenario-specific viblivion INI overrides declared in scenarios/index.json."""
    for entry in load_scenario_index(cfg.scenarios_dir):
        if str(entry.get("name", "")) == scenario_name:
            raw = entry.get("viblivion_ini_overrides")
            return normalize_ini_overrides(raw) if raw else []
    return []


def _resolve_scenario_main_menu_only(cfg: AppConfig, scenario_name: str) -> bool:
    """Return True if scenarios/index.json marks this scenario as main_menu_only."""
    for entry in load_scenario_index(cfg.scenarios_dir):
        if str(entry.get("name", "")) == scenario_name:
            return bool(entry.get("main_menu_only"))
    return False


def is_default_build(build: dict[str, Any]) -> bool:
    """False for builds that must only be used when named explicitly (H-120).

    Instrumented trace builds are labelled ``...-INSTRUMENTED-no-sweeps``; being the
    newest ready build must not make them the implicit default for runs and jobs.
    """
    return "INSTRUMENTED" not in str(build.get("label") or "").upper()


def _pick_viblivion_build(db: Database, build_id: int | None) -> dict[str, Any]:
    if build_id is not None:
        from vibqa.compare.orchestrator import get_build_by_id

        build = get_build_by_id(db, build_id)
        if build is None:
            raise KeyError(f"Build #{build_id} not found")
        return build
    for b in db.list_builds(limit=100):
        if b["engine_kind"] == "viblivion" and b["status"] == "ready" and is_default_build(b):
            return b
    raise RuntimeError("No ready viblivion build registered. Run `vibqa fetch-release` first.")


_DBGHELP_LOCK = threading.Lock()
_DBGHELP_HANDLE_SEQ = 0x51B00000

_PDB_SYMBOL_SPECS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("pPlayer", ("pPlayer", "PlayerCharacter::pPlayer")),
    ("im", ("InterfaceManager::pInstance",)),
    ("sky", ("Sky::pInstance",)),
    ("get_form", ("TESForm::GetFormByNumericID",)),
    # H-23: the shim serves load-paused time to clock reads made from inside this function.
    ("harness_tick", ("FpsUnlock::HarnessTick",)),
    # H-87: the sHarnessShots setting; the shim points it at the full list past the INI cap.
    ("harness_shots", ("sHarnessShots",)),
    # H-69: start routines of the worker threads the shim's VIBQA_THREAD_MODE=sched schedules.
    ("thread_proc_bstask", ("BSTaskThreadProc",)),  # IOManager x2 + BackgroundCloneThread
    ("thread_proc_bsthread", ("cThreadProc",)),  # BSThread (background loader)
    ("thread_proc_voice", ("VoiceDecoder::Run",)),  # voice decode worker
    # H-280: the main loop. On render-thread builds (#113) the shim ends each frame at the main loop's
    # SDL_PumpEvents, told apart from in-frame pumps by a return address inside WinMain.
    ("main_loop", ("WinMain",)),
)
# H-69 thread scheduler: allowlisted thread start routines, and the one it cannot run without.
_THREAD_SCHED_PROC_KEYS = ("thread_proc_bstask", "thread_proc_bsthread", "thread_proc_voice")
_THREAD_SCHED_REQUIRED = ("thread_proc_bstask",)
# Default for `--thread-sched` (off until validated by repeated runs).
DEFAULT_THREAD_SCHED = False
# H-170 worker drain (`--drain-workers`, VIBQA_DRAIN=1): the shim waits once per frame, at HarnessTick,
# until the worker threads (the same thread_proc_* start routines) are idle. It needs these symbols.
_DRAIN_REQUIRED = ("thread_proc_bstask", "harness_tick", "harness_tick_size")
# Default for `--drain-workers` (opt-in; off by default).
DEFAULT_DRAIN_WORKERS = False
# Symbols the shim's load-paused clock needs (mode + cell sampling and HarnessTick's range).
_LOAD_PAUSE_SYMBOLS = ("pPlayer", "im", "harness_tick", "harness_tick_size")
# Matches the Retail-side cap in build_shim_frame_lookup (min(next change, change + 120)).
LOAD_PAUSE_CAP_FRAMES = 120
# Default for `--load-pause` in the CLI, queue jobs and WebUI-launched runs (H-23 Layer 1).
DEFAULT_LOAD_PAUSE = True
# Function symbols whose byte size is also passed to the shim (as "<key>_size").
_PDB_SIZED_SYMBOLS = frozenset({"harness_tick", "main_loop"})
# H-109 Retail game clock (VIBQA_RETAIL_CLOCK=1): the game's QPC / GetTickCount step in whole ms like
# Retail's stand-in clock, while HarnessTick keeps the exact 1/60 s clock; it needs HarnessTick's range.
_RETAIL_CLOCK_SYMBOLS = ("harness_tick", "harness_tick_size")
# Default for `--retail-clock` (off until validated by repeated runs).
DEFAULT_RETAIL_CLOCK = True
DEFAULT_SHIM_JITTER_SPEC = "60,144,240,90,120,200,75,165"


def normalize_shim_jitter(raw: str | None) -> str:
    """Normalize a VIBQA_SHIM_JITTER specification ('' when disabled)."""
    s = str(raw or "").strip()
    if not s or s.lower() in ("0", "off", "false", "none"):
        return ""
    if s.lower() in ("1", "default", "true", "on"):
        return DEFAULT_SHIM_JITTER_SPEC
    rates: list[int] = []
    for tok in s.split(","):
        clean = tok.strip()
        if not clean:
            continue
        try:
            r = int(clean)
        except ValueError as exc:
            raise ValueError(f"Invalid shim_jitter rate {clean!r} in {raw!r}") from exc
        if r < 1 or r > 1000:
            raise ValueError(f"shim_jitter rates must be 1..1000 Hz, got {r}")
        rates.append(r)
    if not rates:
        raise ValueError(f"shim_jitter specification has no valid rates: {raw!r}")
    return ",".join(str(r) for r in rates)


def parse_shim_jitter_rates(raw: str | None) -> list[int]:
    norm = normalize_shim_jitter(raw)
    return [int(tok) for tok in norm.split(",")] if norm else []


def shim_jitter_mean_fps(rates: list[int]) -> float:
    if not rates:
        return 60.0
    cycle_us = sum((1_000_000 + r // 2) // r for r in rates)
    return (len(rates) * 1_000_000.0 / cycle_us) if cycle_us > 0 else 60.0


def shim_jitter_frame_for_us(rates: list[int], target_us: float) -> int:
    """Exact inverse of JitterCumUs(n) in vib_sdl2_shim.cpp."""
    if not rates or target_us <= 0.0:
        return 0
    prefix = [0]
    for r in rates:
        prefix.append(prefix[-1] + (1_000_000 + r // 2) // r)
    cycle_us = prefix[-1]
    if cycle_us <= 0:
        return 0
    k = len(rates)
    cycles = int(target_us // cycle_us)
    rem = target_us - cycles * cycle_us
    best_j = 0
    best_err = abs(prefix[0] - rem)
    for j in range(1, k + 1):
        err = abs(prefix[j] - rem)
        if err < best_err:
            best_err = err
            best_j = j
    return cycles * k + best_j


def effective_retail_clock(
    retail_clock: bool,
    *,
    is_shim: bool,
    shim_fps: int = 60,
    shim_jitter: str = "",
) -> bool:
    """Auto-gate Retail 16/17 ms clock off whenever shim_fps != 60 or VRR jitter is active."""
    return bool(is_shim and retail_clock and int(shim_fps) == 60 and not normalize_shim_jitter(shim_jitter))


RETAIL_CLOCK_PHASE_ENV = "VIBQA_RETAIL_CLOCK_PHASE"

# H-121 prototype (opt-in, VIBQA_H121_PREWORLD=1 in the runner's environment): match Retail's pre-world
# game-frame count and frame deltas, so quest timers (fQuestDelayTime) have Retail's phase at world entry.
# Retail's fixed main-menu path (clicks at script frames 439 / 618 in every script, world at present 742):
# game frames 3..638 step 16/17 ms, 639 and 640 are clamped load frames (0.166), then game frame G reads
# tick RetailMs(G + 100). viblivion's harness load (fHarnessLoadDelay 1.5) runs in game frame 92 and its
# events trail Retail's by 539 game frames, so the load moves to game frame 631 (629 frames after
# "main menu up" at frame 2).
H121_PREWORLD_ENV = "VIBQA_H121_PREWORLD"
H121_PREWORLD_SHIFT_FRAMES = 539
H121_LOAD_DELAY = "10.475"  # 628.5 / 60 s: HarnessTick fires on the 629th frame after "main menu up"
H121_SHIM_SPEC = "631,638,2,100"


def h121_preworld_sync_spec() -> str | None:
    """H-121 prototype: the shim's VIBQA_PREWORLD_SYNC value when VIBQA_H121_PREWORLD=1, else None."""
    if os.environ.get(H121_PREWORLD_ENV, "").strip() == "1":
        ft = os.environ.get("VIBQA_H121_FT_OFFSET", "").strip()
        # The shim reads only the first four numbers; the suffix keys run reuse on the FILETIME experiment.
        return f"{H121_SHIM_SPEC},ft{int(ft)}" if ft else H121_SHIM_SPEC
    return None


def retail_clock_phase() -> int:
    """H-109 experiments: Retail-clock frame phase from `VIBQA_RETAIL_CLOCK_PHASE` (default 0)."""
    try:
        return int(os.environ.get(RETAIL_CLOCK_PHASE_ENV, "0").strip() or 0)
    except ValueError:
        return 0


def shim_dll_identity(cfg: AppConfig) -> dict[str, Any]:
    """The shim DLL a --shim run uses (H-109): path, sha256, and whether it is not the default DLL."""
    path = cfg.shim_dll
    sha = ""
    if path.is_file():
        sha = hashlib.sha256(path.read_bytes()).hexdigest()
    return {"shim_dll": str(path), "shim_dll_sha256": sha, "shim_dll_custom": bool(cfg.shim_dll_is_custom)}


def shim_headless() -> bool:
    """Default to hidden Vulkan windows for shim runs, including workers and sweeps."""
    return os.environ.get("VIBQA_HEADLESS", "1").strip() != "0"


def shim_log_headless(shim_log: Path) -> bool | None:
    """Old/custom proxies may ignore the request and omit the window mode."""
    try:
        with shim_log.open(encoding="utf-8", errors="replace") as stream:
            for line in stream:
                if line.startswith("window: headless="):
                    return line.strip().endswith("=1")
    except OSError:
        return None
    return None


def shim_log_retail_clock_enabled(shim_log: Path) -> bool | None:
    """H-109: the shim's `retail_clock: enabled=<0|1>` init line, or None if it never logged one."""
    try:
        text = shim_log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m = re.search(r"retail_clock: enabled=(\d)", text)
    return None if m is None else m.group(1) == "1"


def shim_dll_match_sha(cfg: AppConfig) -> str:
    """Run-reuse key for the shim DLL: its sha256, for the default DLL too (H-152).

    Keying the default DLL on "" let runs from different builds of `tools/vib_shim/out` be reused and
    paired as if they were the same harness.
    """
    return str(shim_dll_identity(cfg)["shim_dll_sha256"])


def retail_clock_offsets(
    retail_state_samples: list[StateSample] | None,
    shim_at: Callable[[int], int] | None,
    world_start: int | None,
) -> list[tuple[int, int]]:
    """H-109: (script frame, Retail frames excluded before it) steps for the shim's Retail clock.

    The shim script numbers frames with Retail's loads and save blocks taken out (build_shim_frame_lookup),
    so Retail's frame for script frame `rel` is `world_start + rel + offset(rel)`. Each gameplay frame
    after an excluded span gets the full offset (the largest one mapped to its script frame).
    """
    if not retail_state_samples or shim_at is None or world_start is None:
        return []
    best: dict[int, int] = {}
    for fr in sorted({s.frame for s in retail_state_samples}):
        if fr <= world_start:
            continue
        rel = int(shim_at(fr))
        off = fr - world_start - rel
        if off > best.get(rel, -1):
            best[rel] = off
    steps: list[tuple[int, int]] = []
    cur = 0
    for rel in sorted(best):
        off = best[rel]
        if off > cur:
            steps.append((rel, off))
            cur = off
    return steps


def _resolve_pdb_rvas_for_exe(exe_path: Path) -> dict[str, int]:
    """Resolve opt-in PDB RVAs via dbghelp.dll only when a sibling .pdb exists."""
    if os.name != "nt":
        return {}
    exe_p = Path(exe_path)
    if not exe_p.is_file():
        return {}

    pdb_candidates = [exe_p.with_suffix(".pdb")]
    if exe_p.stem.lower() != "oblivion":
        pdb_candidates.append(exe_p.parent / "Oblivion.pdb")
    pdb_path = next((p for p in pdb_candidates if p.is_file()), None)
    if pdb_path is None:
        return {}

    try:
        from ctypes import wintypes

        dbghelp = ctypes.WinDLL("dbghelp")
        max_sym_name = 2000

        def _sym_fields(name_len: int) -> list[tuple[str, Any]]:
            return [
                ("SizeOfStruct", wintypes.ULONG),
                ("TypeIndex", wintypes.ULONG),
                ("Reserved", ctypes.c_uint64 * 2),
                ("Index", wintypes.ULONG),
                ("Size", wintypes.ULONG),
                ("ModBase", ctypes.c_uint64),
                ("Flags", wintypes.ULONG),
                ("Value", ctypes.c_uint64),
                ("Address", ctypes.c_uint64),
                ("Register", wintypes.ULONG),
                ("Scope", wintypes.ULONG),
                ("Tag", wintypes.ULONG),
                ("NameLen", wintypes.ULONG),
                ("MaxNameLen", wintypes.ULONG),
                ("Name", ctypes.c_wchar * name_len),
            ]

        class _SymbolInfoW(ctypes.Structure):
            _fields_ = _sym_fields(max_sym_name)

        class _SymbolInfoWHeader(ctypes.Structure):
            _fields_ = _sym_fields(1)

        sym_info_size = ctypes.sizeof(_SymbolInfoWHeader)

        dbghelp.SymInitializeW.argtypes = [wintypes.HANDLE, wintypes.LPCWSTR, wintypes.BOOL]
        dbghelp.SymInitializeW.restype = wintypes.BOOL
        dbghelp.SymLoadModuleExW.argtypes = [
            wintypes.HANDLE,
            wintypes.HANDLE,
            wintypes.LPCWSTR,
            wintypes.LPCWSTR,
            ctypes.c_uint64,
            wintypes.DWORD,
            ctypes.c_void_p,
            wintypes.DWORD,
        ]
        dbghelp.SymLoadModuleExW.restype = ctypes.c_uint64
        dbghelp.SymFromNameW.argtypes = [
            wintypes.HANDLE,
            wintypes.LPCWSTR,
            ctypes.POINTER(_SymbolInfoW),
        ]
        dbghelp.SymFromNameW.restype = wintypes.BOOL
        dbghelp.SymCleanup.argtypes = [wintypes.HANDLE]
        dbghelp.SymCleanup.restype = wintypes.BOOL

        global _DBGHELP_HANDLE_SEQ
        with _DBGHELP_LOCK:
            _DBGHELP_HANDLE_SEQ += 1
            h_proc = wintypes.HANDLE(_DBGHELP_HANDLE_SEQ)
            if not dbghelp.SymInitializeW(h_proc, str(pdb_path.parent), False):
                return {}
            try:
                base_addr = 0x140000000
                mod_base = int(
                    dbghelp.SymLoadModuleExW(
                        h_proc,
                        None,
                        str(pdb_path),
                        None,
                        base_addr,
                        0,
                        None,
                        0,
                    )
                )
                if not mod_base:
                    return {}
                resolved: dict[str, int] = {}
                for out_key, sym_names in _PDB_SYMBOL_SPECS:
                    for sym_name in sym_names:
                        info = _SymbolInfoW()
                        info.SizeOfStruct = sym_info_size
                        info.MaxNameLen = max_sym_name
                        if dbghelp.SymFromNameW(h_proc, sym_name, ctypes.byref(info)):
                            rva = int(info.Address) - mod_base
                            if rva > 0:
                                resolved[out_key] = rva
                                if out_key in _PDB_SIZED_SYMBOLS and int(info.Size) > 0:
                                    resolved[f"{out_key}_size"] = int(info.Size)
                                break
                return resolved
            finally:
                dbghelp.SymCleanup(h_proc)
    except Exception:
        return {}


def resolve_thread_sched(
    pdb_rvas: dict[str, int], *, thread_sched: bool, is_shim: bool
) -> tuple[bool, list[str]]:
    """Return (active, missing required symbols) for the shim's H-69 worker-thread scheduler."""
    if not (thread_sched and is_shim):
        return False, []
    missing = sorted(k for k in _THREAD_SCHED_REQUIRED if k not in pdb_rvas)
    return not missing, missing


def resolve_drain_workers(
    pdb_rvas: dict[str, int], *, drain_workers: bool, is_shim: bool
) -> tuple[bool, list[str]]:
    """Return (active, missing required symbols) for the shim's H-170 worker drain."""
    if not (drain_workers and is_shim):
        return False, []
    missing = sorted(k for k in _DRAIN_REQUIRED if k not in pdb_rvas)
    return not missing, missing


def check_drain_workers_conflict(*, drain_workers: bool, thread_sched: bool) -> str | None:
    """Error text when `--drain-workers` is combined with `--thread-sched` (the shim runs only one)."""
    if drain_workers and thread_sched:
        return (
            "--drain-workers cannot be combined with --thread-sched "
            "(H-170 / H-69 both control the worker threads)"
        )
    return None


_DRAIN_INIT_RE = re.compile(r"drain: init enabled=(\d)")
_DRAIN_WINDOW_RE = re.compile(
    r"drain: f=-?\d+ presents=(\d+) avg_us=([\d.]+) max_us=(\d+) timeouts=(\d+) spins=(\d+) workers=(\d+)"
)


def shim_log_drain_stats(shim_log: Path) -> dict[str, Any] | None:
    """What the shim's H-170 drain reported (None when no log or no `drain: init` line).

    The shim logs one line per 1000 drained frames (that window's mean / max wait), so `avg_us` is the mean
    over full windows; `timeouts` counts every `drain: timeout` line (each hit the safety timeout).
    """
    if not shim_log.is_file():
        return None
    try:
        txt = shim_log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m_init = _DRAIN_INIT_RE.search(txt)
    if m_init is None:
        return None
    windows = [tuple(float(x) for x in m.groups()) for m in _DRAIN_WINDOW_RE.finditer(txt)]
    workers = re.findall(r"drain: (?:worker \d+ rva=|existing thread .* ADOPTED)", txt)
    return {
        "enabled": m_init.group(1) == "1",
        "workers": len(workers),
        "frames_in_windows": int(windows[-1][0]) if windows else 0,
        "avg_us": round(sum(w[1] for w in windows) / len(windows), 1) if windows else None,
        "max_us": int(max(w[2] for w in windows)) if windows else None,
        "timeouts": txt.count("drain: timeout f="),
    }


def pdb_rvas_env_value(pdb_rvas: dict[str, int], *, include_thread_procs: bool) -> str:
    """Compact JSON for VIBQA_PDB_RVAS; thread_proc_* keys only when the scheduler or the drain is active."""
    keep = {
        k: hex(v)
        for k, v in pdb_rvas.items()
        if include_thread_procs or not k.startswith("thread_proc_")
    }
    return json.dumps(keep, separators=(",", ":"))


def shim_log_thread_sched_free_run(shim_log: Path) -> bool | None:
    """True when the shim scheduler fell back to free-running threads (None when no log)."""
    if not shim_log.is_file():
        return None
    try:
        txt = shim_log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    return "thread_sched: free_run" in txt


_MT_CLOCK_INIT_RE = re.compile(r"main_thread_clock: enabled=(\d)")
_MT_CLOCK_RT_RE = re.compile(r"main_thread_clock: rt mode from f=(-?\d+) rel=(-?\d+)")


def shim_log_main_thread_clock(shim_log: Path) -> dict[str, Any] | None:
    """What the shim's H-280 main-thread frame clock reported (None: no log or a DLL without it).

    `rt_mode` is True when frames ended on the main thread because the build presents gameplay frames
    from its render thread (#113); `rt_from_rel` is the world-relative frame it latched at (-1: before
    the world anchor). In rt mode the shim also holds HarnessTick until the render thread's previous
    present, so a harness screenshot shows the frame that requested it; `shot_sync_timeouts` counts the
    holds that gave up.
    """
    if not shim_log.is_file():
        return None
    try:
        txt = shim_log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    m_init = _MT_CLOCK_INIT_RE.search(txt)
    if m_init is None:
        return None
    m_rt = _MT_CLOCK_RT_RE.search(txt)
    return {
        "enabled": m_init.group(1) == "1",
        "rt_mode": m_rt is not None,
        "rt_from_rel": int(m_rt.group(2)) if m_rt else None,
        # Waits for the render thread's present at HarnessTick that timed out (image pairing gave up there).
        "shot_sync_timeouts": txt.count("main_thread_clock: shot sync timeout"),
    }


def shim_log_harness_shots_applied(shim_log: Path) -> bool:
    """True when the shim pointed sHarnessShots at the full list (H-87)."""
    try:
        txt = shim_log.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return False
    return (
        re.search(r"harness_shots: f=-?\d+ replaced the \d+-char INI value with the \d+-char full list", txt)
        is not None
    )


def run_viblivion_scenario(
    cfg: AppConfig,
    db: Database,
    scenario_name: str,
    *,
    build_id: int | None = None,
    timeout_s: int = 180,
    width: int = 640,
    height: int = 480,
    parity_fps: int = 0,
    harness_mode: str = "tier0",
    shim_fps: int = 60,
    shim_jitter: str = "",
    ini_overrides: Any = None,
    validation_mode: str = "",
    weather_sync: bool = False,
    allow_weather_sync_mismatch: bool = False,
    force_high_va: bool = False,
    guard_heap: int = 0,
    gpu_profile: str = "default",
    retail_run_id: int | None = None,
    keep_sandbox: bool = False,
    cancel_check: Callable[[], bool] | None = None,
    load_pause: bool = DEFAULT_LOAD_PAUSE,
    thread_sched: bool = DEFAULT_THREAD_SCHED,
    retail_clock: bool = DEFAULT_RETAIL_CLOCK,
    drain_workers: bool = DEFAULT_DRAIN_WORKERS,
) -> dict[str, Any]:
    """Run a confirmed scenario on 64-bit viblivion using Tier-0 or Tier-2 SDL2 shim hooks.

    `drain_workers=True` (shim only, H-170) sets VIBQA_DRAIN=1 and passes the worker start routines
    (`thread_proc_*` from the build's PDB): once per frame, at HarnessTick, the main thread waits until the
    worker threads are idle, so the frame a background load lands on no longer depends on host load. It
    needs a shim DLL with the H-170 drain and cannot be combined with `thread_sched`.

    `retail_clock=True` (shim only, H-109) sets VIBQA_RETAIL_CLOCK=1: the game's QPC / GetTickCount
    step in whole milliseconds with Retail's 16, 17, 17 pattern; HarnessTick keeps exact 1/60 s steps.
    The shim DLL is `cfg.shim_dll` (`VIBQA_SHIM_DLL` selects another one); the summary records its sha.

    `load_pause=True` (shim only, H-23/H-31) pauses the scripted-input and harness clock
    during cell-changing loads; it needs the PDB symbols listed in `_LOAD_PAUSE_SYMBOLS`.
    `thread_sched=True` (shim only, H-69) sets VIBQA_THREAD_MODE=sched: the game's worker
    threads (allowlisted by start routine, `_THREAD_SCHED_PROC_KEYS`) run one at a time, at
    each present and whenever the main thread would block, like the Retail stand-in.
    """
    scenario = get_current_scenario(db, cfg.scenarios_dir, scenario_name)
    if scenario is None:
        raise KeyError(f"Unknown scenario: {scenario_name}")
    probe, probe_save = load_probe(cfg.scenarios_dir, scenario_name)

    _validate_retail_weather_sync_baseline(
        db,
        scenario_name,
        retail_run_id=retail_run_id,
        weather_sync=weather_sync,
        allow_weather_sync_mismatch=allow_weather_sync_mismatch,
    )

    mode_norm = str(harness_mode or "tier0").strip().lower()
    if mode_norm not in VALID_HARNESS_MODES:
        raise ValueError(f"Unsupported harness_mode: {harness_mode!r}")
    gpu_profile_norm = str(gpu_profile or "default").strip().lower() or "default"
    if gpu_profile_norm not in VALID_GPU_PROFILES:
        raise ValueError(
            f"Unsupported gpu_profile {gpu_profile!r}; expected one of {VALID_GPU_PROFILES}"
        )
    is_shim = mode_norm == "shim"
    if probe is not None and not is_shim:
        raise ValueError(f"Probe {scenario_name} requires --shim for physical input and telemetry")
    drain_conflict = check_drain_workers_conflict(
        drain_workers=bool(drain_workers and is_shim), thread_sched=bool(thread_sched and is_shim)
    )
    if drain_conflict:
        raise ValueError(drain_conflict)
    shim_fps_i = int(shim_fps)
    if is_shim and (shim_fps_i < 1 or shim_fps_i > 1000):
        raise ValueError(f"shim_fps must be 1..1000, got {shim_fps!r}")
    shim_jitter_norm = normalize_shim_jitter(shim_jitter) if is_shim else ""
    jitter_rates = parse_shim_jitter_rates(shim_jitter_norm)
    eff_retail_clock = effective_retail_clock(
        retail_clock, is_shim=is_shim, shim_fps=shim_fps_i, shim_jitter=shim_jitter_norm
    )
    eff_fps_for_timeout = shim_jitter_mean_fps(jitter_rates) if jitter_rates else float(shim_fps_i)
    eff_timeout_s = (
        max(int(timeout_s), min(900, int(math.ceil(int(timeout_s) * (eff_fps_for_timeout / 60.0)))))
        if (is_shim and int(timeout_s) <= 180 and eff_fps_for_timeout > 60.0)
        else int(timeout_s)
    )
    if is_shim and not cfg.shim_dll.is_file():
        raise FileNotFoundError(
            f"SDL2 proxy shim DLL missing: {cfg.shim_dll}. "
            "Build it with `python tools/vib_shim/build_shim.py`."
        )

    user_overrides = normalize_ini_overrides(ini_overrides)
    preworld_sync: str | None = None
    effective_parity_fps = 0 if is_shim else int(parity_fps)
    if effective_parity_fps < 0:
        raise ValueError(f"parity_fps must be >= 0, got {effective_parity_fps}")
    if is_shim:
        user_overrides = [
            (sec, key, val)
            for sec, key, val in user_overrides
            if (sec.lower(), key.lower()) != ("display", "imaxfps")
        ]
    else:
        for sec, key, val in user_overrides:
            if (sec.lower(), key.lower()) == ("display", "imaxfps"):
                try:
                    effective_parity_fps = int(val)
                except ValueError as exc:
                    raise ValueError(f"Display:iMaxFPS must be an integer, got {val!r}") from exc
                if effective_parity_fps < 0:
                    raise ValueError(f"Display:iMaxFPS must be >= 0, got {val!r}")

    build = _pick_viblivion_build(db, build_id)
    exe_src = Path(str(build["exe_path"]))
    if not exe_src.is_file():
        raise FileNotFoundError(f"viblivion executable missing: {exe_src}")

    packages = scenario_packages(cfg, scenario_name)
    mods = mod_inputs(cfg, scenario_name)

    cfg.ensure_runtime_dirs()
    run_id = db.create_run(
        build_id=int(build["id"]),
        engine_kind="viblivion",
        scenario_name=scenario_name,
        mode="render",
        status="running",
        artifact_dir="",
    )
    art_out_dir = cfg.artifacts_dir / f"vib_run_{run_id}"
    art_out_dir.mkdir(parents=True, exist_ok=True)
    sandbox_dir = cfg.sandboxes_dir / f"vib_run_{run_id}"
    sandbox_saves = sandbox_dir / "Saves"
    sandbox_saves.mkdir(parents=True, exist_ok=True)

    watch_roots = host_watch_roots(cfg.game_dir)
    before_snap = snapshot_host_dirs(watch_roots)

    exit_code: int | None = None
    timed_out = False
    cancelled = False
    seen_shots: set[str] = set()
    captured_pairs: list[tuple[int, Path | None, Path | None]] = []
    latest_shot_sha: str | None = None

    try:
        exe_dst = sandbox_dir / exe_src.name
        shutil.copy2(exe_src, exe_dst)
        for sub_name in ("viblivion", "VkShaders", "Glyphs"):
            src_sub = exe_src.parent / sub_name
            if src_sub.is_dir():
                shutil.copytree(src_sub, sandbox_dir / sub_name, dirs_exist_ok=True)

        if is_shim:
            sdl_dst = sandbox_dir / "viblivion" / "SDL2.dll"
            sdl_real_dst = sandbox_dir / "viblivion" / "SDL2_real.dll"
            if not sdl_dst.is_file():
                raise FileNotFoundError(f"Expected viblivion runtime SDL2.dll missing: {sdl_dst}")
            sdl_dst.replace(sdl_real_dst)
            shutil.copy2(cfg.shim_dll, sdl_dst)

        raw_plugins, raw_overlays = resolve_scenario_mod_config(cfg.scenarios_dir, scenario_name)
        raw_obse_plugins = resolve_scenario_obse_plugins(cfg.scenarios_dir, scenario_name)
        obse_ini_overrides = resolve_scenario_obse_ini_overrides(cfg.scenarios_dir, scenario_name)
        extra_plugins = normalize_scenario_plugins(raw_plugins or scenario.get("plugins"))
        mod_overlays = normalize_scenario_mod_overlays(
            raw_overlays or scenario.get("mod_overlays"), artifacts_root=cfg.artifacts_root
        )
        # 64-bit viblivion implements OBSE extensions natively inside Oblivion64.exe, so
        # scenario-declared 32-bit obse_plugins stage zero DLLs here and are recorded as metadata.
        obse_plugins = normalize_scenario_obse_plugins(
            raw_obse_plugins or scenario.get("obse_plugins")
        )
        write_instance_plugins(
            cfg.sandbox_config_dir / "Plugins.txt",
            sandbox_dir,
            extra_plugins=extra_plugins,
        )
        shutil.copy2(cfg.sandbox_config_dir / "DLCList.txt", sandbox_dir / "DLCList.txt")
        staged_save = sandbox_saves / "weye.ess"
        if probe_save is None:
            shutil.copy2(cfg.sandbox_config_dir / "Saves" / "weye.ess", staged_save)
        else:
            staged_save.write_bytes(probe_save)

        retail_samples, retail_save_frames, retail_face_checks = _load_retail_reference_for_scenario(
            cfg,
            db,
            scenario_name,
            retail_run_id=retail_run_id,
            weather_sync=weather_sync,
            allow_weather_sync_mismatch=allow_weather_sync_mismatch,
            probe=probe,
        )
        script_path = cfg.scenarios_dir / "scripts" / f"{scenario_name}.txt"
        script_txt = (
            expand_paste(script_path.read_text(encoding="utf-8", errors="replace"), name=scenario_name)
            if script_path.is_file()
            else None
        )
        save_checkpoints = resolve_save_checkpoints(
            scenario,
            config_path=cfg.scenarios_dir / "save_checkpoints.json",
        )
        scenario_eff: dict[str, Any] = dict(scenario)
        if _resolve_scenario_main_menu_only(cfg, scenario_name):
            scenario_eff["main_menu_only"] = True
        pin_events: list[dict[str, Any]] = []
        # H-500: an in-engine `@repro` run owns its weather; runtime pins would stall its `@wait`.
        weather_pin_skipped = (
            repro_weather_pin_skip_reason(
                [*_resolve_scenario_viblivion_ini_overrides(cfg, scenario_name), *user_overrides]
            )
            if weather_sync
            else None
        )
        if weather_pin_skipped:
            print(
                f"[weather_sync] runtime weather pins skipped for {scenario_name}: "
                f"{weather_pin_skipped} (H-500)",
                flush=True,
            )
        if weather_sync and script_txt is not None and not weather_pin_skipped:
            ws = apply_weather_pin_shifts(
                script_txt,
                scenario_name=scenario_name,
                world_anchor_frame=int(scenario.get("world_anchor_frame") or 750),
                shot_frames=[int(f) for f in (scenario.get("shot_frames") or [])],
                exit_frame=int(scenario.get("exit_frame") or 1800),
                save_checkpoints=save_checkpoints,
            )
            script_txt = str(ws["script_text"])
            scenario_eff["shot_frames"] = list(ws["shot_frames"])
            scenario_eff["exit_frame"] = int(ws["exit_frame"])
            save_checkpoints = list(ws["save_checkpoints"])
            pin_events = list(ws["pin_events"])

        cp_frames = {str(cp["name"]): cp.get("frame") for cp in save_checkpoints}
        cp_kinds = {str(cp["name"]): str(cp.get("kind") or "end") for cp in save_checkpoints}
        pdb_rvas = _resolve_pdb_rvas_for_exe(exe_src) if is_shim else {}
        use_shim_face = bool(is_shim and "pPlayer" in pdb_rvas and "get_form" in pdb_rvas)
        use_load_pause = bool(is_shim and load_pause and all(k in pdb_rvas for k in _LOAD_PAUSE_SYMBOLS))
        load_pause_missing = (
            sorted(k for k in _LOAD_PAUSE_SYMBOLS if k not in pdb_rvas) if (is_shim and load_pause) else []
        )
        if load_pause_missing:
            # On by default, so a build without these PDB symbols runs unpaused instead of failing;
            # the summary records why (load_pause_active / load_pause_missing_symbols).
            print(
                f"[load_pause] inactive for {scenario_name}: PDB symbols {load_pause_missing} "
                f"not resolved next to {exe_src}",
                flush=True,
            )
        use_thread_sched, thread_sched_missing = resolve_thread_sched(
            pdb_rvas, thread_sched=thread_sched, is_shim=is_shim
        )
        if thread_sched_missing:
            print(
                f"[thread_sched] inactive for {scenario_name}: PDB symbols {thread_sched_missing} "
                f"not resolved next to {exe_src}",
                flush=True,
            )
        use_drain, drain_missing = resolve_drain_workers(
            pdb_rvas, drain_workers=drain_workers, is_shim=is_shim
        )
        if drain_missing:
            print(
                f"[drain_workers] inactive for {scenario_name}: PDB symbols {drain_missing} "
                f"not resolved next to {exe_src}",
                flush=True,
            )
        if is_shim and retail_clock and not eff_retail_clock:
            jit_label = shim_jitter_norm or "off"
            print(
                f"[retail_clock] auto-disabled for {scenario_name}: "
                f"shim_fps={shim_fps_i} shim_jitter={jit_label} (Retail ms clock is 60 Hz only)",
                flush=True,
            )
        use_retail_clock = bool(
            eff_retail_clock and all(k in pdb_rvas for k in _RETAIL_CLOCK_SYMBOLS)
        )
        if eff_retail_clock and not use_retail_clock:
            print(
                f"[retail_clock] inactive for {scenario_name}: PDB symbols {list(_RETAIL_CLOCK_SYMBOLS)} "
                f"not resolved next to {exe_src}",
                flush=True,
            )
        shim_ident = shim_dll_identity(cfg) if is_shim else {}
        shots_encoding: dict[str, Any] = {}
        overrides, shot_map = build_tier0_harness_overrides(
            scenario_eff,
            retail_state_samples=retail_samples,
            retail_save_frames=retail_save_frames,
            retail_face_checks=retail_face_checks,
            script_text=script_txt,
            save_checkpoints=save_checkpoints,
            parity_fps=effective_parity_fps,
            harness_mode=mode_norm,
            shim_fps=shim_fps_i,
            shim_jitter=shim_jitter_norm,
            emit_shim_face=use_shim_face,
            load_pause=use_load_pause,
            shots_report=shots_encoding,
            shim_full_shots=bool(is_shim and "harness_shots" in pdb_rvas),
        )
        shots_msg = harness_shots_message(shots_encoding)
        if shots_msg:
            print(f"[harness_shots] {scenario_name}: {shots_msg}", flush=True)
        # Keep viblivion's player-default threading enabled (RenderThread=1, Display:iRHIWorkerThreads=1)
        # under main_thread_clock (H-280). Per-scenario overrides (e.g. s_alt_f4_quit_flash) and explicit
        # --ini Display:iRHIWorkerThreads=0 overrides still apply below.
        scenario_ini_overrides = _resolve_scenario_viblivion_ini_overrides(cfg, scenario_name)
        if scenario_ini_overrides or user_overrides:
            overrides = [*overrides, *scenario_ini_overrides, *user_overrides]
        main_menu_only = bool(scenario_eff.get("main_menu_only"))
        if probe is not None:
            if main_menu_only:
                raise ValueError(f"Probe {scenario_name} requires a loaded save")
            overrides = [
                *overrides,
                ("General", "sHarnessLoadSave", "weye"),
                ("General", "fHarnessLoadDelay", "1.5"),
                ("General", "sHarnessConsole", ""),
                ("General", "sHarnessPadScript", ""),
            ]
        preworld_sync = (
            h121_preworld_sync_spec()
            if (eff_retail_clock and not main_menu_only)
            else None
        )
        if preworld_sync:
            # H-121 prototype: start the harness load PREWORLD_SHIFT_FRAMES frames later (game frame 631
            # instead of 92), so this run reaches the world on Retail's game frame.
            overrides = [*overrides, ("General", "fHarnessLoadDelay", H121_LOAD_DELAY)]
        write_instance_ini(
            cfg.sandbox_config_dir,
            sandbox_dir,
            width=width,
            height=height,
            engine="viblivion",
            extra_overrides=[*overrides, *scenario_testfile_ini_overrides(extra_plugins)],
        )
        stage_sandbox_data(
            sandbox_dir / "Data",
            cfg.game_dir / "Data",
            mod_overlays=[*(p.data for p in packages), *mod_overlays],
            plugin_order=extra_plugins,
        )
        write_obse_ini_overrides(sandbox_dir / "Data", obse_ini_overrides)

        strip_prefixes = (
            "VK_RHI_",
            "VIBQA_SHIM_",
            "VIBQA_INPUT_",
            "VIBQA_ANCHOR_",
            "VIBQA_EXIT_",
            "VIBQA_RETAIL_WORLD_",
            "VIBQA_FORCE_HIGH_VA",
            "VIBQA_FILETIME_FRAME_OFFSET",
            "VIBQA_FILETIME_WORLD_FRAME",
            "VIBQA_STATE_LOG",
            "VIBQA_PDB_RVAS",
            "VIBQA_THREAD_",
            # H-170: VIBQA_DRAIN / _PROCS / _TIMEOUT_MS belong to --drain-workers (a stale _PROCS would
            # override this build's PDB RVAs). VIBQA_REAL_FRAME_* (debug knob) passes through; see summary.
            "VIBQA_DRAIN",
            "VIBQA_HARNESS_SHOTS",
            "VIBQA_RETAIL_CLOCK",
            "VIBQA_PREWORLD_SYNC",
            "TES4_GUARD_HEAP",
            "TES4_ALLOW_MULTI",
        )
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith(strip_prefixes)}
        env["TES4_USER_DIR"] = str(sandbox_dir)
        env["TES4_ALLOW_MULTI"] = "1"
        if validation_mode:
            env["VK_RHI_VALIDATION"] = validation_mode
        if gpu_profile_norm != "default":
            env = build_gpu_profile_env(
                gpu_profile_norm,
                sandbox_dir,
                base_env=env,
                validation_mode=validation_mode or "core",
            )
            if validation_mode:
                env["VK_RHI_VALIDATION"] = validation_mode
        if int(guard_heap) in (1, 2):
            env["TES4_GUARD_HEAP"] = str(int(guard_heap))
        probe_trigger_frame = None
        if is_shim:
            shim_script_path = sandbox_dir / "shim_input.txt"

            def translate(text: str) -> str:
                return extract_shim_script_from_retail_script(
                    text,
                    world_anchor_frame=int(scenario_eff.get("world_anchor_frame") or 750),
                    retail_state_samples=retail_samples,
                    retail_save_frames=retail_save_frames,
                    shim_fps=shim_fps_i,
                    shim_jitter=shim_jitter_norm,
                    scenario_name=scenario_name,
                    emit_shim_face=use_shim_face,
                    load_pause=use_load_pause,
                    retail_clock=use_retail_clock,
                )

            shim_script_txt = (
                translate(script_txt) if script_txt is not None else "# empty shim input script\n"
            )
            if probe is not None:
                probe_trigger_frame = mapped_trigger(probe, shim_script_txt, translate)
            shim_script_path.write_text(shim_script_txt, encoding="utf-8")
            quit_str = next(
                (v for s, k, v in overrides if s == "General" and k == "fHarnessQuitAfter"),
                "300",
            )
            safety_exit_frames = (
                shim_jitter_frame_for_us(jitter_rates, float(quit_str) * 1_000_000.0) + 600
                if jitter_rates
                else int(math.ceil(float(quit_str) * shim_fps_i)) + 600
            )
            retail_world_frame = next(
                (s.frame for s in retail_samples if s.world_frame == 0), None
            )
            if retail_world_frame is None:
                retail_world_frame = int(scenario_eff.get("world_anchor_frame") or 750)
            env["VIBQA_SHIM_ENABLED"] = "1"
            env["VIBQA_HEADLESS"] = "1" if shim_headless() else "0"
            env["VIBQA_SHIM_FPS"] = str(shim_fps_i)
            if shim_jitter_norm:
                env["VIBQA_SHIM_JITTER"] = shim_jitter_norm
            env["VIBQA_ANCHOR_MODE"] = "boot" if main_menu_only else "world"
            env["VIBQA_FILETIME_WORLD_FRAME"] = str(int(retail_world_frame))
            ft_shift = H121_PREWORLD_SHIFT_FRAMES if preworld_sync else 0
            env["VIBQA_FILETIME_FRAME_OFFSET"] = str(max(0, int(retail_world_frame) - 113 - ft_shift))
            ft_override = os.environ.get("VIBQA_H121_FT_OFFSET", "").strip()
            if preworld_sync and ft_override:
                # H-121 experiment: pre-world FILETIME offset (sets the srand(time(0)) seed at game frame 1).
                env["VIBQA_FILETIME_FRAME_OFFSET"] = str(int(ft_override))
            env["VIBQA_INPUT_SCRIPT"] = str(shim_script_path)
            env["VIBQA_EXIT_FRAME"] = str(safety_exit_frames)
            env["VIBQA_SHIM_LOG"] = str(sandbox_dir / "shim.log")
            if use_load_pause:
                env["VIBQA_LOAD_PAUSE"] = "1"
                env["VIBQA_LOAD_PAUSE_CAP"] = str(LOAD_PAUSE_CAP_FRAMES)
            if use_thread_sched:
                env["VIBQA_THREAD_MODE"] = "sched"
            if use_drain:
                env["VIBQA_DRAIN"] = "1"
            if use_retail_clock:
                env["VIBQA_RETAIL_CLOCK"] = "1"
                if retail_clock_phase():
                    env[RETAIL_CLOCK_PHASE_ENV] = str(retail_clock_phase())
                if preworld_sync:
                    env["VIBQA_PREWORLD_SYNC"] = preworld_sync
            full_shots = str(shots_encoding.get("shim_full_list") or "")
            if pdb_rvas:
                # H-87: the sHarnessShots RVA goes to the shim only with a full list to apply.
                env_rvas = {k: v for k, v in pdb_rvas.items() if full_shots or k != "harness_shots"}
                env["VIBQA_PDB_RVAS"] = pdb_rvas_env_value(
                    env_rvas, include_thread_procs=use_thread_sched or use_drain
                )
                env["VIBQA_STATE_LOG"] = str(sandbox_dir / "shim_state.jsonl")
                if probe is not None:
                    env["VIBQA_STATE_EVERY"] = "1"
            if full_shots:
                env["VIBQA_HARNESS_SHOTS"] = full_shots
            if force_high_va:
                env["VIBQA_FORCE_HIGH_VA"] = "1"

        expected_shots = len(shot_map)
        exit_frame = int(scenario_eff["exit_frame"])
        stdout_log = sandbox_dir / "vib_stdout.log"
        t0 = time.monotonic()
        meter = LiveFps()

        report_crashes()
        with stdout_log.open("wb") as out_fh:
            proc = subprocess.Popen(
                [str(exe_dst)],
                cwd=str(sandbox_dir),
                env=env,
                stdout=out_fh,
                stderr=subprocess.STDOUT,
            )

            # H-80: a crashed process stays alive while WER writes its dump (7-8 GB under the guard
            # heap); hold the timeout while this process's own dump is still growing.
            proc_pid = getattr(proc, "pid", None)
            dump_watch = DumpWatch(crash_dump_path(exe_dst.name, proc_pid) if proc_pid else None)
            run_started_epoch = time.time()
            while proc.poll() is None:
                if cancel_check and cancel_check():
                    cancelled = True
                    kill_process_tree(proc)
                    break
                elapsed = time.monotonic() - t0
                if elapsed > eff_timeout_s and not (
                    elapsed < eff_timeout_s + DUMP_GRACE_S and dump_watch.writing()
                ):
                    timed_out = True
                    kill_process_tree(proc)
                    break

                live_frames, live_world, _ = _parse_fps_frames(sandbox_dir / "FPSFrames.csv")
                # FPSFrames.csv is only written at exit; the shim state log has a line per frame (H-42).
                live_frames = max(live_frames, _shim_live_frame(sandbox_dir / "shim_state.jsonl"))
                live_fps = meter.update(elapsed, live_frames)
                new_sha = _scan_viblivion_shots(
                    sandbox_dir=sandbox_dir,
                    art_out_dir=art_out_dir,
                    shot_map=shot_map,
                    cfg=cfg,
                    db=db,
                    run_id=run_id,
                    seen_shots=seen_shots,
                    captured_pairs=captured_pairs,
                )
                if new_sha:
                    latest_shot_sha = new_sha

                shot_pct = (100.0 * len(captured_pairs) / max(1, expected_shots)) if expected_shots else 0.0
                frame_pct = 100.0 * live_frames / max(1, exit_frame)
                pct = min(99.0, round(max(shot_pct * 0.9, frame_pct), 1))

                db.update_run_progress(
                    run_id,
                    frames_run=live_frames,
                    world_entered_frame=live_world,
                    summary={
                        "elapsed_s": round(elapsed, 1),
                        "shots_captured": len(captured_pairs),
                        "shots_expected": expected_shots,
                        "fps": live_fps,
                    },
                )
                db.emit_event(
                    "run_progress",
                    {
                        "run_id": run_id,
                        "scenario": scenario_name,
                        "engine": "viblivion",
                        "frame": live_frames,
                        "exit_frame": exit_frame,
                        "pct": pct,
                        "shots_captured": len(captured_pairs),
                        "shots_expected": expected_shots,
                        "latest_shot_sha": latest_shot_sha,
                        "elapsed_s": round(elapsed, 1),
                        "fps": live_fps,
                    },
                )
                time.sleep(1.0)

            exit_code = proc.returncode

        wall_s = round(time.monotonic() - t0, 2)
        # G-33: if the user enabled WER LocalDumps for the game, link the crash dump to this run.
        # H-80: also on a timeout, if this PID's dump exists (WER was still writing when we gave up).
        crash_dump, crash = "", {}
        if is_crash_exit_code(exit_code) or dump_written_since(dump_watch.path, run_started_epoch):
            dump = find_crash_dump(
                exe_dst.name,
                proc.pid,
                wait_s=DUMP_GRACE_S if int(guard_heap) else 10.0,
                stable_s=3.0 if int(guard_heap) else 0.5,
            )
            if dump:  # H-517: WER's folder keeps the newest 100, and 154 runs had lost theirs to that
                dump = keep_dump(dump, exe_dst.name, proc.pid, art_out_dir / "crash", f"vib_run_{run_id}")
                crash_dump, crash = str(dump), crash_place(dump)

        if (
            (is_crash_exit_code(exit_code) or crash_dump)
            and "repro " not in json.dumps(user_overrides)
            and (exit_code is None or (int(exit_code) & 0xFFFFFFFF) != 0xFFFFFFFF or crash_dump)
        ):
            try:
                from vibqa.ops.crash_dispatch import notify_and_enqueue_crash
                from vibqa.ops.store import certified_build_file

                cert_file = certified_build_file(cfg)
                cert_bid = (
                    json.loads(cert_file.read_text(encoding="utf-8")).get("build_id")
                    if cert_file.is_file()
                    else None
                )
                if cert_bid is not None and int(build_id) == int(cert_bid):
                    notify_and_enqueue_crash(
                        cfg,
                        who=f"V#{run_id}",
                        build_id=int(build_id),
                        exit_code=exit_code,
                        crash_at=str(crash.get("at") or ""),
                        dump_path=crash_dump,
                        phase=scenario_name,
                        source="qa-runner",
                        evidence_path=str(art_out_dir),
                        auto_message_agy=True,
                    )
            except Exception:
                pass

        after_snap = snapshot_host_dirs(watch_roots)
        host_changed = diff_host_snapshots(before_snap, after_snap)

        new_sha = _scan_viblivion_shots(
            sandbox_dir=sandbox_dir,
            art_out_dir=art_out_dir,
            shot_map=shot_map,
            cfg=cfg,
            db=db,
            run_id=run_id,
            seen_shots=seen_shots,
            captured_pairs=captured_pairs,
        )
        if new_sha:
            latest_shot_sha = new_sha

        frames_run, world_entered, perf = _parse_fps_frames(sandbox_dir / "FPSFrames.csv")
        # FPSFrames.csv is written only at a clean exit; a crashed run still has the shim's per-frame log.
        frames_run = max(frames_run, _shim_live_frame(sandbox_dir / "shim_state.jsonl"))
        harness_txt = ""
        harness_log = sandbox_dir / "Harness.log"
        if harness_log.is_file():
            harness_txt = harness_log.read_text(encoding="utf-8", errors="replace")

        log_specs = (
            ("Harness.log", "harness_log"),
            ("shim.log", "shim_log"),
            ("shim_state.jsonl", "shim_state_jsonl"),
            ("FPSFrames.csv", "fps_frames"),
            ("FPSPhases.csv", "fps_phases"),
            ("RHI.log", "rhi_log"),
            ("VkValidation.log", "vk_validation"),
            ("RendererInfo.txt", "renderer_info"),
            ("GuardHeap.log", "guard_heap_log"),
            ("Repro.log", "repro_log"),
            # Named in-engine captures have no harness frame number. Keep them
            # separate from shot_png so they cannot shift paired comparisons.
            *((p.name, "repro_png") for p in sorted(sandbox_dir.glob("Repro_*.png"))),
        )
        for log_name, kind in log_specs:
            src_log = sandbox_dir / log_name
            if not src_log.is_file():
                continue
            if kind == "shim_state_jsonl" and (
                src_log.stat().st_size == 0 or not src_log.read_bytes().strip()
            ):
                continue
            dst_log = art_out_dir / log_name
            shutil.copy2(src_log, dst_log)
            sha = hashlib.sha256(dst_log.read_bytes()).hexdigest()
            db.add_artifact(
                run_id=run_id,
                kind=kind,
                rel_path=str(dst_log.relative_to(cfg.artifacts_root)),
                sha256=sha,
            )

        saves_captured: list[dict[str, Any]] = []
        saves_out_dir = art_out_dir / "saves"
        for src_save in sorted(sandbox_saves.glob("qa_*.ess")):
            saves_out_dir.mkdir(parents=True, exist_ok=True)
            dst_save = saves_out_dir / src_save.name
            shutil.copy2(src_save, dst_save)
            sha_save = file_sha256(dst_save)
            cp_name = src_save.stem
            cp_fr_raw = cp_frames.get(cp_name)
            cp_fr = int(cp_fr_raw) if cp_fr_raw is not None else None
            cp_kind = cp_kinds.get(cp_name, "end")
            size_b = int(dst_save.stat().st_size)
            db.add_artifact(
                run_id=run_id,
                kind="save_ess",
                frame=cp_fr,
                rel_path=str(dst_save.relative_to(cfg.artifacts_root)),
                sha256=sha_save,
                meta={"checkpoint": cp_name, "kind": cp_kind, "size_bytes": size_b},
            )
            saves_captured.append(
                {"checkpoint": cp_name, "kind": cp_kind, "frame": cp_fr, "size_bytes": size_b}
            )

        if captured_pairs:
            captured_pairs.sort(key=lambda item: item[0])
            sheet_path = cfg.archive_dir / f"run_{run_id}_sheet.png"
            sheet_meta = build_archive_sheet(captured_pairs, sheet_path)
            db.add_artifact(
                run_id=run_id,
                kind="archive_sheet",
                rel_path=str(sheet_path.relative_to(cfg.artifacts_root)),
                sha256=sheet_meta["sha256"],
                width=sheet_meta["width"],
                height=sheet_meta["height"],
                meta=sheet_meta,
            )

        reached_world = ("in world" in harness_txt) or (world_entered is not None)
        reached_main_menu = "main menu up" in harness_txt
        clean_quit = "quit" in harness_txt
        premise_ok = (reached_main_menu if main_menu_only else reached_world) and len(captured_pairs) > 0

        if cancelled:
            status = "cancelled"
        elif timed_out:
            status = "timeout"
        elif exit_code == 0 and (clean_quit or len(captured_pairs) > 0):
            status = "ok"
        else:
            status = "failed"

        diag_note = ""
        if status != "ok" and stdout_log.is_file():
            diag_note = stdout_log.read_text(encoding="utf-8", errors="replace").strip()[-1000:]
        # The game can exit with code 0 before the script ends (e.g. G-01: a console command ran QuitGame).
        # Such a run is still compared, but its missing shots must not look like black frames.
        early_note = early_stop_note(
            status, clean_quit, expected_shots, len(captured_pairs), frames_run, harness_txt
        )
        stopped_early = bool(early_note)
        if stopped_early:
            diag_note = early_note
        if shots_encoding.get("shim_full_list"):
            applied = shim_log_harness_shots_applied(sandbox_dir / "shim.log")
            shots_encoding["shim_full_list_applied"] = applied
            if not applied:
                # The game ran on the INI value alone: its tail shots were not requested.
                shots_encoding["shots_dropped_ini_cap"] = int(shots_encoding.get("ini_dropped") or 0)
                shots_encoding["dropped_frames"] = list(shots_encoding.get("ini_dropped_frames") or [])
        dropped_ini = int(shots_encoding.get("shots_dropped_ini_cap") or 0)
        if dropped_ini:
            cap_note = (
                f"H-87: {dropped_ini}/{expected_shots} shot(s) not requested: sHarnessShots "
                f"needs {shots_encoding.get('raw_len')} chars, over the game's "
                f"{HARNESS_INI_STRING_CAP}-char INI cap (frames {shots_encoding.get('dropped_frames')})"
            )
            diag_note = f"{diag_note}; {cap_note}" if diag_note else cap_note

        parity_fps_i = int(effective_parity_fps)
        parity_profile = (
            ("shim_vrr" if shim_jitter_norm else f"shim_{shim_fps_i}hz")
            if is_shim
            else (
                "60hz_parity"
                if parity_fps_i == 60
                else (
                    "62hz_parity"
                    if parity_fps_i == 62
                    else ("unlocked" if parity_fps_i == 0 else f"{parity_fps_i}hz")
                )
            )
        )
        timing_mode_str = (
            (f"shim_virtual_vrr_{shim_jitter_norm}" if shim_jitter_norm else f"shim_virtual_{shim_fps_i}hz")
            if is_shim
            else "unpaused_60hz"
        )
        summary: dict[str, Any] = {
            "scenario_name": scenario_name,
            "wall_seconds": wall_s,
            "throughput": meter.summary(wall_s, frames_run),
            "reached_world": reached_world,
            "clean_quit": clean_quit,
            "shots_captured": len(captured_pairs),
            "shots_expected": expected_shots,
            # H-87: shots the game cannot read (sHarnessShots past its 255-char INI cap).
            "shots_dropped_ini_cap": int(shots_encoding.get("shots_dropped_ini_cap") or 0),
            "harness_shots_encoding": shots_encoding,
            "saves_captured": len(saves_captured),
            "save_checkpoints": saves_captured,
            "harness_mode": mode_norm,
            "shim_fps": shim_fps_i if is_shim else None,
            "headless": is_shim and env["VIBQA_HEADLESS"] == "1",
            "headless_active": shim_log_headless(sandbox_dir / "shim.log") if is_shim else False,
            **({"shim_jitter": shim_jitter_norm} if shim_jitter_norm else {}),
            "parity_fps": parity_fps_i,
            "parity_profile": parity_profile,
            "timing_mode": timing_mode_str,
            "weather_sync": bool(weather_sync),
            "weather_pin_events": pin_events,
            **({"obse_plugins": obse_plugins} if obse_plugins else {}),
            **({"mod_inputs": mods} if mods else {}),
            **({"weather_pin_skipped": weather_pin_skipped} if weather_pin_skipped else {}),
            "force_high_va": bool(force_high_va and is_shim),
            # Requested setting (a run-config identity used for matching) and what actually ran.
        "load_pause": bool(load_pause and is_shim),
        "load_pause_active": use_load_pause,
        "load_pause_missing_symbols": load_pause_missing,
            "thread_sched": bool(thread_sched and is_shim),
            "thread_sched_active": use_thread_sched,
            "thread_sched_missing_symbols": thread_sched_missing,
            "thread_sched_free_run": (
                shim_log_thread_sched_free_run(sandbox_dir / "shim.log") if use_thread_sched else None
            ),
            # H-170: requested worker drain (run-config identity) and whether it ran; `drain_workers_shim`
            # is what the shim reported (None: no `drain: init` line, e.g. a DLL without the drain).
            "drain_workers": bool(drain_workers and is_shim),
            "drain_workers_active": use_drain,
            "drain_workers_missing_symbols": drain_missing,
            "drain_workers_shim": (
                shim_log_drain_stats(sandbox_dir / "shim.log") if use_drain else None
            ),
            # H-170 debug knob from the caller's environment (a real frame-time floor); {} when unset.
            "debug_real_frame_env": (
                {k: v for k, v in env.items() if k.upper().startswith("VIBQA_REAL_FRAME_")} if is_shim else {}
            ),
            # H-109: requested Retail ms game clock (run-config identity) and whether it ran.
            "retail_clock": eff_retail_clock,
            "retail_clock_active": use_retail_clock,
            "retail_clock_phase": retail_clock_phase() if use_retail_clock else 0,
            # H-121 prototype: pre-world sync spec passed to the shim (None when off).
            "h121_preworld_sync": preworld_sync if use_retail_clock else None,
            # What the shim reported (None: no `retail_clock:` line, e.g. a DLL without H-109).
            "retail_clock_shim_enabled": (
                shim_log_retail_clock_enabled(sandbox_dir / "shim.log") if use_retail_clock else None
            ),
            # H-280: whether frames ended on the main thread (render-thread builds); None without the report.
            "shim_main_thread_clock": (
                shim_log_main_thread_clock(sandbox_dir / "shim.log") if is_shim else None
            ),
            # Which shim DLL ran (path, sha256, not the default DLL); runs are reused by this sha.
            **shim_ident,
            "guard_heap": int(guard_heap),
            "gpu_profile": gpu_profile_norm,
            "ini_overrides": ini_overrides_dict(user_overrides),
            **({"obse_ini_overrides": ini_overrides_dict(obse_ini_overrides)} if obse_ini_overrides else {}),
            "harness_overrides": {f"{s}:{k}": v for s, k, v in overrides},
            "perf": perf,
            "host_changed": host_changed,
            "diagnostic": diag_note,
            "stopped_early": stopped_early,
            "crash_dump": crash_dump,
            **({"crash_at": crash["at"]} if crash else {}),
        }
        if probe is not None:
            snapshot = archive_snapshot(probe,sandbox_saves,art_out_dir)
            if snapshot:
                db.add_artifact(run_id=run_id,kind="probe_save",
                    rel_path=str(snapshot.relative_to(cfg.artifacts_root)),sha256=file_sha256(snapshot))
            summary["probe"] = evaluate(
                probe,
                parse_shim_state_jsonl(sandbox_dir / "shim_state.jsonl"),
                shim=True,
                trigger_frame=probe_trigger_frame,
                input_log=sandbox_dir / "shim.log",
                seed=staged_save,output=art_out_dir,
            )
        from vibqa.console_errors import console_error_fields  # H-136: failed console references

        summary.update(console_error_fields(art_out_dir))
        (art_out_dir / "manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

        db.finish_run(
            run_id,
            status=status,
            exit_code=exit_code,
            frames_run=frames_run,
            world_entered_frame=world_entered,
            premise_ok=premise_ok,
            host_clean=(len(host_changed) == 0),
            summary=summary,
            artifact_dir=str(art_out_dir),
        )
        db.emit_event("run_finished", {"run_id": run_id, "scenario": scenario_name, "status": status})
        return db.get_run(run_id) or {"id": run_id, "status": status}
    except (VulkanLayerUnavailableError, ValueError, FileNotFoundError, OSError) as exc:
        err_summary = {
            "scenario_name": scenario_name,
            "harness_mode": mode_norm,
            "gpu_profile": gpu_profile_norm,
            "diagnostic": f"{type(exc).__name__}: {exc}",
        }
        (art_out_dir / "manifest.json").write_text(json.dumps(err_summary, indent=2), encoding="utf-8")
        db.finish_run(
            run_id,
            status="failed",
            exit_code=exit_code,
            premise_ok=False,
            host_clean=True,
            summary=err_summary,
            artifact_dir=str(art_out_dir),
        )
        db.emit_event(
            "run_finished", {"run_id": run_id, "scenario": scenario_name, "status": "failed"}
        )
        raise
    finally:
        if not keep_sandbox:
            safe_remove_sandbox(sandbox_dir)
