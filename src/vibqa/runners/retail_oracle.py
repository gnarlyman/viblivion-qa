"""Retail 32-bit Oblivion Golden Reference Pack runner with live progress streaming."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from vibqa.compare.image_diff import build_archive_sheet
from vibqa.compare.state_diff import parse_retail_input_log, parse_retail_state_log
from vibqa.config import AppConfig
from vibqa.console_errors import console_error_fields
from vibqa.db import Database
from vibqa.mods.inputs import mod_inputs
from vibqa.mods.pins import PinError
from vibqa.mods.store import ModsInvalid, scenario_packages, scenario_pins
from vibqa.perf import LiveFps
from vibqa.probe_effects import archive_snapshot
from vibqa.probes import evaluate, load_probe, read_probe
from vibqa.runners.common import kill_process_tree, try_ingest_shot
from vibqa.runners.console_autoclose import (
    console_autoclose_rule_for_script,
    strip_redundant_autoclose_keys,
)
from vibqa.sandbox import (
    cached_sha16 as _file_sha16,
)
from vibqa.sandbox import (
    compute_retail_oracle_fingerprint,
    diff_host_snapshots,
    file_sha256,
    filter_retail_ini_overrides,
    host_watch_roots,
    ini_overrides_dict,
    normalize_ini_overrides,
    normalize_scenario_mod_overlays,
    normalize_scenario_obse_plugins,
    normalize_scenario_plugins,
    resolve_retail_obse_plugin_file,
    safe_remove_sandbox,
    scenario_testfile_ini_overrides,
    snapshot_host_dirs,
    stage_retail_obse_overlay,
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
from vibqa.weather_sync import apply_weather_pin_shifts

STANDIN_DLLS = ("d3d9.dll", "dinput8.dll", "binkw32.dll", "dsound.dll")
# H-101: GetEnvironmentVariableA(OBLIVION_SHOT_FRAMES) into char[1024] in the d3d9 stand-in.
RETAIL_SHOT_FRAMES_MAX_CHARS = 1023
RETAIL_SHOT_FRAMES_MAX_COUNT = 256
OBLIVION_STEAM_APPID = "22330"

# H-34: from this time until the H-33 fix recorded capture inputs, config.toml pointed
# standins_dir at a reset oblivion-host build (d3d9.dll 3419CC71, CPU draw hash, 5-20x
# slower). Goldens from that window without recorded inputs are not reused.
LEGACY_UNTRUSTED_STANDINS_SINCE = "2026-12-06T20:43:00+00:00"
# H-40: legacy goldens record no stand-ins, so they are trusted only while the stand-ins are the
# build they were reused with when H-33 landed (out/ built 2026-12-07T16:05Z, recorded by every
# H-33-era capture R#1394..R#2036). Any stand-in change makes them stale like any other golden.
LEGACY_TRUSTED_STANDINS: tuple[dict[str, str], ...] = (
    {
        "binkw32.dll": "311c4da7a78e0da9",
        "d3d9.dll": "3e7bbbe9aa87a7b9",
        "dinput8.dll": "4a16e60fa6b837a4",
        "dsound.dll": "cd03a2e5523b4eab",
    },
)


def capture_inputs_fingerprint(
    cfg: AppConfig, scenario_name: str, *, probe: dict[str, Any] | None = None
) -> dict[str, Any]:
    """Hash what a Retail capture depends on beyond its settings: the scenario script and stand-ins (H-33)."""
    script = cfg.scenarios_dir / "scripts" / f"{scenario_name}.txt"
    out: dict[str, Any] = {
        "script_sha256": _file_sha16(script) if script.is_file() else "",
        "standins_sha256": {
            dll: (_file_sha16(cfg.standins_dir / dll) if (cfg.standins_dir / dll).is_file() else "")
            for dll in STANDIN_DLLS
        },
    }
    if probe is None:
        probe = read_probe(cfg.scenarios_dir, scenario_name)
    if probe is not None:
        out["save_sha256"] = probe["save_sha256"]
        # H-225 aligned the first post-input sample. Combat also checks the track through F5.
        # AI-222 requires the saved theft count and both bounty values on reading probes.
        out["probe_input_check"] = {"combat": 5, "skill_book": 6}.get(probe["kind"], 4)
    # H-57 / H-126: recorded only for scripts whose weather-sync injection a newer pin placement
    # changes (the newest such rule), so their older goldens stop counting as current and every
    # other golden stays valid. H-126 depends on the shot frames, which live in index.json.
    if script.is_file():
        from vibqa.weather_sync import weather_pin_rule_for_script

        text = script.read_text(encoding="utf-8", errors="replace")
        rule = weather_pin_rule_for_script(text, scenario_name, _index_shot_frames(cfg, scenario_name))
        if rule is not None:
            out["weather_pin_rule"] = rule
        # H-168: recorded only for scripts with a close key after a teleport that Retail did not
        # swallow in a load (a `moveto`); goldens of other scripts were unchanged by the removal.
        autoclose_rule = console_autoclose_rule_for_script(text)
        if autoclose_rule is not None:
            out["console_autoclose_rule"] = autoclose_rule
    # H-44: recorded only when it differs from the 16 ms every earlier golden used, so those stay valid.
    if int(getattr(cfg, "retail_frame_ms", 16)) != 16:
        out["frame_ms"] = int(cfg.retail_frame_ms)
    save_inputs = _save_checkpoint_inputs_sha(cfg, scenario_name)
    if save_inputs:
        out["save_inputs"] = save_inputs
    # H-76: opting a scenario out of the weather/GameHour pin removes typed console input from
    # Retail's stream, so goldens captured with the pin must go stale. Scenarios that were always
    # opted out are not recorded, so their goldens stay valid.
    from vibqa.weather_sync import WEATHER_PIN_OPTOUT_SCENARIOS

    if scenario_name in WEATHER_PIN_OPTOUT_SCENARIOS and scenario_name not in _OPTOUT_SINCE_FIRST_GOLDEN:
        out["weather_pin_optout"] = True
    # H-79: exit_frame decides when Retail types the end save and quits, and shot_frames which
    # shots it takes; both live in index.json, not in the script.
    schedule = _schedule_sha(cfg, scenario_name)
    if schedule:
        out["schedule"] = schedule
    # H-141: the d3d9 stand-in sets the game thread to 24-bit x87 precision at CreateDevice, as real
    # D3D9 does; the opt-out changes Retail's float results with the same DLLs, so it is recorded.
    if retail_fpu_preserve():
        out["fpu_preserve"] = True
    # H-514: the mod files themselves. Recorded only for scenarios that have some.
    mods = mod_inputs(cfg, scenario_name)
    if mods:
        out["mod_inputs"] = mods
    obse_plugins = normalize_scenario_obse_plugins(
        resolve_scenario_obse_plugins(cfg.scenarios_dir, scenario_name)
    )
    if obse_plugins:
        from_mods = _obse_from_mods(cfg, scenario_name)
        obse_hashes: dict[str, str] = {
            "obse_1_2_416.dll": _file_sha16(cfg.retail_obse_dir / "obse_1_2_416.dll"),
            "retail_obse_launch.exe": _file_sha16(cfg.retail_obse_launcher),
        }
        for plugin_name in obse_plugins:
            if plugin_name.lower() in from_mods:
                obse_hashes[plugin_name.lower()] = from_mods[plugin_name.lower()]
                continue
            try:
                p_dll = resolve_retail_obse_plugin_file(cfg.retail_obse_dir, plugin_name)
                obse_hashes[plugin_name.lower()] = _file_sha16(p_dll)
            except FileNotFoundError:
                obse_hashes[plugin_name.lower()] = ""
        out["obse_runtime_sha256"] = obse_hashes
    # H-512: only these scenarios link the archives one by one. Their older goldens ignored every
    # mod file that replaces an archived one, so they must go stale. All other goldens stay valid.
    if obse_plugins or "packages" in mods or "overlay_files_sha256" in mods:
        out["overlay_link_dates"] = "target"
    return out


def _obse_from_mods(cfg: AppConfig, scenario_name: str) -> dict[str, str]:
    """OBSE plugins that the scenario's pinned mods bring along: lowercase name -> first 16 hex digits."""
    try:
        pins = scenario_pins(cfg.scenarios_dir, scenario_name)
    except (PinError, ModsInvalid):
        return {}  # mod_inputs records the error
    return {dll.lower(): sha[:16] for pin in pins for dll, sha in pin.obse.items()}


def retail_fpu_preserve() -> bool:
    """True if VIBQA_RETAIL_FPU_PRESERVE opts Retail out of D3D9's 24-bit x87 precision (H-141 A/B)."""
    return os.environ.get("VIBQA_RETAIL_FPU_PRESERVE", "").strip() not in ("", "0")


# Scenarios whose exit_frame/shot_frames changed after goldens were captured without the
# "schedule" key (H-79); for every other scenario such goldens still count as current.
_SCHEDULE_CHANGED_SINCE_LEGACY = frozenset({"s_water_swim_horse"})


def _index_shot_frames(cfg: AppConfig, scenario_name: str) -> list[int]:
    """The scenario's shot_frames from index.json, or [] if not listed."""
    for entry in load_scenario_index(cfg.scenarios_dir):
        if str(entry.get("name", "")) == scenario_name:
            return [int(f) for f in (entry.get("shot_frames") or [])]
    return []


def _schedule_sha(cfg: AppConfig, scenario_name: str) -> str:
    """Hash of the scenario's exit_frame and shot_frames from index.json, or "" if not listed."""
    for entry in load_scenario_index(cfg.scenarios_dir):
        if str(entry.get("name", "")) == scenario_name:
            shots = [int(f) for f in (entry.get("shot_frames") or [])]
            blob = json.dumps([int(entry.get("exit_frame") or 0), shots])
            return hashlib.sha256(blob.encode("utf-8")).hexdigest()[:16]
    return ""


# Opted out of the weather pin before any of their goldens were captured (H-76).
_OPTOUT_SINCE_FIRST_GOLDEN = frozenset(
    {
        "s_world_weather_cmds",
        "s_console_world_cmds",
        "s_wave3_particles_magic_effects",
        "s_weather_dawn_cloudy_overcast_audio",
        "s_menus_tour",
    }
)


# Scenarios whose checkpoints once changed Retail input and now are the plain end save: their old
# goldens recorded no checkpoint hash either, so the hash is always recorded to make them stale (H-61).
_SAVE_INPUTS_ALWAYS = frozenset({"s_quest_stages"})


def _save_checkpoint_inputs_sha(cfg: AppConfig, scenario_name: str) -> str:
    """Hash of the save checkpoints that change Retail's input, or "" for the plain end save.

    Mid-run saves, `dismiss_modal` clicks and a disabled end save are typed into Retail's input
    stream (H-61), so editing them in save_checkpoints.json must make the golden stale. Recorded
    only for such scenarios, so goldens of scenarios with just the default end save stay valid.
    """
    path = cfg.scenarios_dir / "save_checkpoints.json"
    try:
        cps = resolve_save_checkpoints({"name": scenario_name}, config_path=path)
    except (OSError, ValueError):
        return ""
    plain = len(cps) == 1 and cps[0].get("kind") == "end" and cps[0].get("frame") is None
    if plain and not cps[0].get("dismiss_modal") and scenario_name not in _SAVE_INPUTS_ALWAYS:
        return ""
    key = [
        [str(c.get("name")), c.get("frame"), str(c.get("kind")), bool(c.get("dismiss_modal"))]
        for c in cps
    ]
    return hashlib.sha256(json.dumps(key, sort_keys=True).encode("utf-8")).hexdigest()[:16]


def retail_inputs_current(
    cfg: AppConfig,
    retail_run: dict[str, Any],
    current: dict[str, Any] | None = None,
) -> bool:
    """True if a Retail golden was captured from the current scenario script and stand-ins (H-33).

    Goldens captured before inputs were recorded are accepted only if they started before
    the untrusted stand-in window (H-34), the stand-ins are still the trusted legacy build
    (H-40), and their script file has not been modified since.
    """
    name = str(retail_run.get("scenario_name") or "")
    summary = retail_run.get("summary")
    recorded = summary.get("capture_inputs") if isinstance(summary, dict) else None
    if isinstance(recorded, dict):
        cur = current if current is not None else capture_inputs_fingerprint(cfg, name)
        if "schedule" not in recorded and name not in _SCHEDULE_CHANGED_SINCE_LEGACY:
            # Captured before H-79 recorded the schedule.
            cur = {k: v for k, v in cur.items() if k != "schedule"}
        return recorded == cur
    started = str(retail_run.get("started_at") or "")
    if not started or started >= LEGACY_UNTRUSTED_STANDINS_SINCE:
        return False
    cur = current if current is not None else capture_inputs_fingerprint(cfg, name)
    if (
        cur.get("standins_sha256") not in LEGACY_TRUSTED_STANDINS
        or "frame_ms" in cur
        or "weather_pin_rule" in cur
        or "console_autoclose_rule" in cur
        or "save_inputs" in cur
        or "weather_pin_optout" in cur
        or "save_sha256" in cur
        or "overlay_link_dates" in cur
        or "mod_inputs" in cur
        or name in _SCHEDULE_CHANGED_SINCE_LEGACY
    ):
        return False
    script = cfg.scenarios_dir / "scripts" / f"{name}.txt"
    if not script.is_file():
        return False
    from datetime import UTC, datetime

    try:
        started_ts = datetime.fromisoformat(started).astimezone(UTC).timestamp()
    except ValueError:
        return False
    return script.stat().st_mtime <= started_ts


def _ensure_retail_build(db: Database, cfg: AppConfig) -> int:
    for b in db.list_builds(limit=20):
        if b["engine_kind"] == "retail" and b["exe_path"] == str(cfg.retail_exe):
            return int(b["id"])
    return db.create_build(
        engine_kind="retail",
        label="retail-1.2.0416",
        exe_path=str(cfg.retail_exe),
        status="ready",
    )


def _count_fh_frames(fh_path: Path) -> int:
    if not fh_path.is_file():
        return 0
    try:
        with fh_path.open("rb") as fh:
            return fh.read().count(b"\n")
    except OSError:
        return 0


def build_retail_input_with_saves(
    script_text: str,
    *,
    exit_frame: int,
    shot_frames: list[int],
    save_checkpoints: list[dict[str, Any]],
    strip_autoclose_keys: bool = True,
) -> tuple[str, int, dict[str, int | None], dict[str, str]]:
    """Inject chronological console save blocks into a Retail stand-in input script.

    H-168: first drops the console close keys that a teleport already made redundant, the same
    ones the viblivion shim input drops, so both engines get the same input.
    """
    if strip_autoclose_keys:
        script_text = strip_redundant_autoclose_keys(script_text)
    header_comments: list[str] = []
    events: list[tuple[int, int, str]] = []
    seq = 0
    saw_event = False
    last_frame = 0

    for raw_line in script_text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        if line.startswith("#"):
            if not saw_event:
                header_comments.append(line)
            continue
        parts = line.split(None, 1)
        try:
            fr = int(parts[0])
        except ValueError:
            continue
        saw_event = True
        last_frame = fr
        events.append((fr, seq, line))
        seq += 1

    last_shot = max(shot_frames) if shot_frames else 0
    next_end_frame = max(exit_frame, last_shot + 20, last_frame + 10) + 10
    cp_frames: dict[str, int | None] = {}
    cp_kinds: dict[str, str] = {}
    max_close_frame = exit_frame

    for cp in save_checkpoints:
        cp_name = str(cp["name"])
        cp_kind = str(cp.get("kind") or "end")
        raw_f = cp.get("frame")
        if raw_f is not None:
            base_f = int(raw_f)
            cp_frames[cp_name] = base_f
        else:
            clear_f = next_end_frame
            if cp.get("dismiss_modal"):
                modal_events: list[tuple[int, str]] = []
                for round_idx in range(4):
                    r_f = clear_f + (round_idx * 38)
                    modal_events.extend(
                        [
                            (r_f, f"{r_f} mouse_move -400 400"),
                            (r_f + 2, f"{r_f + 2} mouse_move -400 400"),
                            (r_f + 4, f"{r_f + 4} mouse_move -400 400"),
                            (r_f + 7, f"{r_f + 7} mouse_move 320 -167"),
                            (r_f + 10, f"{r_f + 10} mouse_button 0 down"),
                            (r_f + 13, f"{r_f + 13} mouse_button 0 up"),
                            (r_f + 16, f"{r_f + 16} mouse_move 0 -20"),
                            (r_f + 19, f"{r_f + 19} mouse_button 0 down"),
                            (r_f + 22, f"{r_f + 22} mouse_button 0 up"),
                        ]
                    )
                for ev_fr, ev_txt in modal_events:
                    events.append((ev_fr, seq, ev_txt))
                    seq += 1
                base_f = clear_f + (4 * 38) + 20
            else:
                base_f = clear_f
            cp_frames[cp_name] = base_f
        cp_kinds[cp_name] = cp_kind

        save_cmd = f"save {cp_name}"
        # Wait 24 frames after opening console (`0x29`): Oblivion's InterfaceManager keeps
        # bLockMenuModeForFade=1 in mode=3 for 16 frames after equip/item HUD messages and
        # calls ClearKeystrokes() on frame 17, which truncated `save qa_end` at +16 (H-06).
        settle_frames = 24
        type_f = base_f + settle_frames
        # Retail dinput8 `text` takes 2 frames per character (key_down + key_up).
        enter_f = type_f + max(28, (len(save_cmd) * 2) + 6)
        close_f = enter_f + 20
        max_close_frame = max(max_close_frame, close_f + 4)
        if raw_f is None or cp_kind == "end":
            next_end_frame = max(next_end_frame, base_f + 95, close_f + 20)

        for ev_fr, ev_txt in (
            (base_f, f"{base_f} key_down 0x29"),
            (base_f + 4, f"{base_f + 4} key_up 0x29"),
            (type_f, f"{type_f} text {save_cmd}"),
            (enter_f, f"{enter_f} key_down 0x1C"),
            (enter_f + 3, f"{enter_f + 3} key_up 0x1C"),
            (close_f, f"{close_f} key_down 0x29"),
            (close_f + 4, f"{close_f + 4} key_up 0x29"),
        ):
            events.append((ev_fr, seq, ev_txt))
            seq += 1

    events.sort(key=lambda item: (item[0], item[1]))
    effective_exit = max(exit_frame, max_close_frame + 60) if save_checkpoints else exit_frame
    out_lines = [*header_comments, *(item[2] for item in events)]
    return "\n".join(out_lines) + "\n", effective_exit, cp_frames, cp_kinds


_MENU_OPEN_DIK_CODES = frozenset({"0x0F", "0x01", "0x3B", "0x3C", "0x3D", "0x3E", "0x14"})
_UI_TAB_DIK_CODES = frozenset({"0xCB", "0xCD"})


def extract_retail_extra_render_frames(script_text: str, *, max_frames: int = 512) -> list[int]:
    """Identify non-shot frames where menu/UI inputs can trigger persistent offscreen RTs.

    Under ``OBLIVION_D3D_RENDER_WINDOW=1``, non-shot frames drop Clear/Draw* calls.
    Oblivion renders persistent offscreen targets (``Main::spMenuBGTexture`` on menu open,
    ``TESObjectCELL::TakeLocalMapPicture`` on Local Map tab switch) once on the triggering
    frame. Returning those trigger frames for ``OBLIVION_D3D_RENDER_FRAMES`` ensures pooled
    offscreen targets are rendered even when ``CreateTexture`` is not called again.
    """
    frames: set[int] = set()
    for raw_line in script_text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        parts = line.split()
        if len(parts) < 3:
            continue
        try:
            fr = int(parts[0])
        except ValueError:
            continue
        if fr <= 0:
            continue
        kind = parts[1].lower()
        if kind == "key_down":
            code = parts[2].upper().replace("0X", "0x")
            if code in _MENU_OPEN_DIK_CODES:
                frames.add(fr + 1)
                frames.add(fr + 2)
            elif code in _UI_TAB_DIK_CODES:
                frames.add(fr + 1)
        elif kind == "mouse_button" and len(parts) >= 4 and parts[2] == "0" and parts[3].lower() == "up":
            frames.add(fr + 1)
    ordered = sorted(frames)
    return ordered[:max_frames]


def _scan_retail_shots(
    *,
    shots_raw_dir: Path,
    golden_dir: Path,
    cfg: AppConfig,
    db: Database,
    run_id: int,
    seen_shots: set[str],
    captured_pairs: list[tuple[int, Path | None, Path | None]],
) -> str | None:
    latest_sha: str | None = None
    if not shots_raw_dir.is_dir():
        return None
    for raw_p in sorted(shots_raw_dir.glob("*")):
        if raw_p.name in seen_shots:
            continue
        digits = "".join(ch for ch in raw_p.stem.split("_f")[-1] if ch.isdigit())
        frame_num = int(digits) if digits else None
        dest_name = f"retail_f{frame_num:05d}.png" if frame_num is not None else f"{raw_p.stem}.png"
        dest_p = golden_dir / dest_name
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
        )
        latest_sha = sha
        if frame_num is not None:
            captured_pairs.append((frame_num, dest_p, None))
    return latest_sha


def _resolve_retail_thread_mode(
    cfg: AppConfig, scenario_name: str, override: str | None = None
) -> str:
    if override is not None:
        mode = str(override).strip().lower()
        return "free" if mode == "free" else "sched"
    index_path = cfg.scenarios_dir / "index.json"
    if index_path.is_file():
        for entry in load_scenario_index(cfg.scenarios_dir):
            if str(entry.get("name", "")) == scenario_name:
                mode = str(entry.get("retail_thread_mode") or "sched").strip().lower()
                return "free" if mode == "free" else "sched"
    return "sched"


def run_retail_capture(
    cfg: AppConfig,
    db: Database,
    scenario_name: str,
    *,
    timeout_s: int = 240,
    width: int = 640,
    height: int = 480,
    ini_overrides: Any = None,
    thread_mode: str | None = None,
    weather_sync: bool = False,
    keep_sandbox: bool = False,
    cancel_check: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Run a single confirmed scenario on Retail 32-bit Oblivion in an isolated sandbox."""
    scenario = get_current_scenario(db, cfg.scenarios_dir, scenario_name)
    if scenario is None:
        raise KeyError(f"Unknown scenario: {scenario_name}")
    probe, probe_save = load_probe(cfg.scenarios_dir, scenario_name)
    if not cfg.retail_exe.is_file():
        raise FileNotFoundError(f"Configured retail_exe not found: {cfg.retail_exe}")
    for dll in STANDIN_DLLS:
        if not (cfg.standins_dir / dll).is_file():
            raise FileNotFoundError(f"Required stand-in DLL missing: {cfg.standins_dir / dll}")
    obse_wanted = resolve_scenario_obse_plugins(cfg.scenarios_dir, scenario_name)
    if (obse_wanted or scenario.get("obse_plugins")) and not cfg.retail_obse_launcher.is_file():
        raise FileNotFoundError(
            f"Retail OBSE launcher missing: {cfg.retail_obse_launcher}. "
            "Build it with `python tools/retail_standins/build_standins.py --launcher-only`."
        )
    capture_inputs = capture_inputs_fingerprint(cfg, scenario_name, probe=probe)

    script_path = cfg.scenarios_dir / "scripts" / f"{scenario_name}.txt"
    if not script_path.is_file():
        raise FileNotFoundError(f"Scenario script missing: {script_path}")

    retail_overrides = filter_retail_ini_overrides(normalize_ini_overrides(ini_overrides))
    packages = scenario_packages(cfg, scenario_name)

    cfg.ensure_runtime_dirs()
    build_id = _ensure_retail_build(db, cfg)
    run_id = db.create_run(
        build_id=build_id,
        engine_kind="retail",
        scenario_name=scenario_name,
        mode="render",
        status="running",
        artifact_dir="",
    )
    golden_dir = cfg.golden_dir / scenario_name / f"run_{run_id}"
    golden_dir.mkdir(parents=True, exist_ok=True)
    with db.connect() as conn:
        conn.execute("UPDATE runs SET artifact_dir = ? WHERE id = ?", (str(golden_dir), run_id))

    sandbox_dir = cfg.sandboxes_dir / f"retail_run_{run_id}"
    shots_raw_dir = sandbox_dir / "shots_raw"
    sandbox_saves = sandbox_dir / "Saves"
    sandbox_saves.mkdir(parents=True, exist_ok=True)
    shots_raw_dir.mkdir(parents=True, exist_ok=True)

    watch_roots = host_watch_roots(cfg.game_dir)
    before_snap = snapshot_host_dirs(watch_roots)

    exit_code: int | None = None
    timed_out = False
    cancelled = False
    host_changed: list[str] = []
    seen_shots: set[str] = set()
    captured_pairs: list[tuple[int, Path | None, Path | None]] = []
    latest_shot_sha: str | None = None

    try:
        shutil.copy2(cfg.retail_exe, sandbox_dir / "Oblivion.exe")
        for dll in STANDIN_DLLS:
            shutil.copy2(cfg.standins_dir / dll, sandbox_dir / dll)
        raw_plugins, raw_overlays = resolve_scenario_mod_config(cfg.scenarios_dir, scenario_name)
        raw_obse_plugins = resolve_scenario_obse_plugins(cfg.scenarios_dir, scenario_name)
        obse_ini_overrides = resolve_scenario_obse_ini_overrides(cfg.scenarios_dir, scenario_name)
        extra_plugins = normalize_scenario_plugins(raw_plugins or scenario.get("plugins"))
        mod_overlays = normalize_scenario_mod_overlays(
            raw_overlays or scenario.get("mod_overlays"), artifacts_root=cfg.artifacts_root
        )
        obse_plugins = normalize_scenario_obse_plugins(
            raw_obse_plugins or scenario.get("obse_plugins")
        )
        obse_overlay: Path | None = None
        launch_exe = sandbox_dir / "Oblivion.exe"
        if obse_plugins:
            launch_exe = sandbox_dir / "retail_obse_launch.exe"
            shutil.copy2(cfg.retail_obse_launcher, launch_exe)
            obse_overlay = stage_retail_obse_overlay(
                sandbox_dir, cfg.retail_obse_dir, obse_plugins, mod_dirs=[p.obse for p in packages]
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
        (sandbox_dir / "steam_appid.txt").write_text(f"{OBLIVION_STEAM_APPID}\n", encoding="ascii")
        write_instance_ini(
            cfg.sandbox_config_dir,
            sandbox_dir,
            width=width,
            height=height,
            engine="retail",
            extra_overrides=[*retail_overrides, *scenario_testfile_ini_overrides(extra_plugins)] or None,
        )
        staged_overlays = [*(p.data for p in packages), *mod_overlays]
        if obse_overlay is not None:
            staged_overlays.append(obse_overlay)
        stage_sandbox_data(
            sandbox_dir / "Data",
            cfg.game_dir / "Data",
            mod_overlays=staged_overlays,
            plugin_order=extra_plugins,
        )
        write_obse_ini_overrides(sandbox_dir / "Data", obse_ini_overrides)

        shot_frames = [int(f) for f in scenario["shot_frames"]]
        shots_csv = ",".join(str(f) for f in shot_frames)
        exit_frame = int(scenario["exit_frame"])

        save_checkpoints = resolve_save_checkpoints(
            scenario,
            config_path=cfg.scenarios_dir / "save_checkpoints.json",
        )
        raw_script_txt = expand_paste(script_path.read_text(encoding="utf-8"), name=scenario_name)
        pin_events: list[dict[str, Any]] = []
        if weather_sync:
            ws = apply_weather_pin_shifts(
                raw_script_txt,
                scenario_name=scenario_name,
                world_anchor_frame=int(scenario.get("world_anchor_frame") or 750),
                shot_frames=shot_frames,
                exit_frame=exit_frame,
                save_checkpoints=save_checkpoints,
            )
            raw_script_txt = str(ws["script_text"])
            shot_frames = list(ws["shot_frames"])
            shots_csv = ",".join(str(f) for f in shot_frames)
            exit_frame = int(ws["exit_frame"])
            save_checkpoints = list(ws["save_checkpoints"])
            pin_events = list(ws["pin_events"])
        if len(shots_csv) > RETAIL_SHOT_FRAMES_MAX_CHARS or len(shot_frames) > RETAIL_SHOT_FRAMES_MAX_COUNT:
            # H-101: the d3d9 stand-in reads OBLIVION_SHOT_FRAMES into a 1024-byte buffer
            # (tools/retail_standins/d3d9.cpp); a longer list fails the read and no shot is taken.
            raise ValueError(
                f"{scenario_name}: {len(shot_frames)} shot frames need {len(shots_csv)} characters; "
                f"the Retail d3d9 stand-in reads at most {RETAIL_SHOT_FRAMES_MAX_CHARS} characters "
                f"and {RETAIL_SHOT_FRAMES_MAX_COUNT} shots (H-101)"
            )
        injected_script_txt, effective_exit_frame, cp_frames, cp_kinds = build_retail_input_with_saves(
            raw_script_txt,
            exit_frame=exit_frame,
            shot_frames=shot_frames,
            save_checkpoints=save_checkpoints,
        )
        (sandbox_dir / "input.txt").write_text(injected_script_txt, encoding="utf-8")

        effective_thread_mode = _resolve_retail_thread_mode(cfg, scenario_name, thread_mode)

        extra_render_frames = extract_retail_extra_render_frames(raw_script_txt)
        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("OBLIVION_")}
        env.update(
            {
                "OBLIVION_FRAME_MS": str(int(getattr(cfg, "retail_frame_ms", 16))),
                "OBLIVION_FIXED_CLOCK": "1",
                "OBLIVION_STANDIN_EXIT_FRAME": str(effective_exit_frame),
                "OBLIVION_INPUT_SCRIPT": str(sandbox_dir / "input.txt"),
                "OBLIVION_INPUT_LOG": str(sandbox_dir / "input.log"),
                "OBLIVION_STATE_LOG": str(sandbox_dir / "state.log"),
                "OBLIVION_STATE_EVERY": "1",
                "OBLIVION_D3D_LOG_LEVEL": "1",
                "OBLIVION_D3D_FFDUP": "0",
                "OBLIVION_D3D_DRAWHASH": "0",
                "OBLIVION_D3D_FRAMEHASH": str(sandbox_dir / "fh.txt"),
                "OBLIVION_D3D_RENDER": "1",
                "OBLIVION_D3D_DEVTYPE": "hal",
                "OBLIVION_D3D_RENDER_WINDOW": "0",
                "OBLIVION_D3D_RENDER_OCCLUSION_WINDOW": "18",
                "OBLIVION_D3D_RENDER_RT_CREATE": "1",
                "OBLIVION_SHOT_DIR": str(shots_raw_dir),
                "OBLIVION_SHOT_FRAMES": shots_csv,
                "OBLIVION_SHOT_TAG": "retail",
            }
        )
        if extra_render_frames:
            env["OBLIVION_D3D_RENDER_FRAMES"] = ",".join(str(f) for f in extra_render_frames)
        if effective_thread_mode != "free":
            env["OBLIVION_THREAD_MODE"] = "sched"
        if os.environ.get("VIBQA_RETAIL_DSOUND_LOG", "").strip() not in ("", "0"):
            # Diagnostic opt-in: the dsound stand-in logs every buffer call with its frame.
            env["OBLIVION_DSOUND_LOG"] = str(sandbox_dir / "dsound.log")
        if retail_fpu_preserve():
            # H-141 A/B opt-out: keep the game thread's x87 control word as the process started it.
            env["OBLIVION_D3D_FPU_PRESERVE"] = "1"

        stdout_log = sandbox_dir / "retail_stdout.log"
        t0 = time.monotonic()
        meter = LiveFps()
        with stdout_log.open("wb") as out_fh:
            proc = subprocess.Popen(
                [str(launch_exe)],
                cwd=str(sandbox_dir),
                env=env,
                stdout=out_fh,
                stderr=subprocess.STDOUT,
            )

            while proc.poll() is None:
                if cancel_check and cancel_check():
                    cancelled = True
                    kill_process_tree(proc)
                    break
                elapsed = time.monotonic() - t0
                if elapsed > timeout_s:
                    timed_out = True
                    kill_process_tree(proc)
                    break

                live_states = parse_retail_state_log(sandbox_dir / "state.log")
                live_frames = max(
                    live_states[-1].frame if live_states else 0,
                    _count_fh_frames(sandbox_dir / "fh.txt"),
                )
                live_world = next((s.frame for s in live_states if s.world_frame == 0), None)
                new_sha = _scan_retail_shots(
                    shots_raw_dir=shots_raw_dir,
                    golden_dir=golden_dir,
                    cfg=cfg,
                    db=db,
                    run_id=run_id,
                    seen_shots=seen_shots,
                    captured_pairs=captured_pairs,
                )
                if new_sha:
                    latest_shot_sha = new_sha

                pct = min(99.0, round(100.0 * live_frames / max(1, effective_exit_frame), 1))
                live_fps = meter.update(elapsed, live_frames)
                db.update_run_progress(
                    run_id,
                    frames_run=live_frames,
                    world_entered_frame=live_world,
                    summary={
                        "elapsed_s": round(elapsed, 1),
                        "shots_captured": len(captured_pairs),
                        "shots_expected": len(shot_frames),
                        "fps": live_fps,
                    },
                )
                db.emit_event(
                    "run_progress",
                    {
                        "run_id": run_id,
                        "scenario": scenario_name,
                        "engine": "retail",
                        "frame": live_frames,
                        "exit_frame": effective_exit_frame,
                        "pct": pct,
                        "shots_captured": len(captured_pairs),
                        "shots_expected": len(shot_frames),
                        "latest_shot_sha": latest_shot_sha,
                        "elapsed_s": round(elapsed, 1),
                        "fps": live_fps,
                    },
                )
                time.sleep(1.0)

            exit_code = proc.returncode

        wall_s = round(time.monotonic() - t0, 2)
        after_snap = snapshot_host_dirs(watch_roots)
        host_changed = diff_host_snapshots(before_snap, after_snap)

        # Final sweep of shots and logs after exit
        new_sha = _scan_retail_shots(
            shots_raw_dir=shots_raw_dir,
            golden_dir=golden_dir,
            cfg=cfg,
            db=db,
            run_id=run_id,
            seen_shots=seen_shots,
            captured_pairs=captured_pairs,
        )
        if new_sha:
            latest_shot_sha = new_sha

        state_samples = parse_retail_state_log(sandbox_dir / "state.log")
        face_checks = parse_retail_input_log(sandbox_dir / "input.log")
        frames_run = max(
            state_samples[-1].frame if state_samples else 0,
            _count_fh_frames(sandbox_dir / "fh.txt"),
        )
        world_entered = next((s.frame for s in state_samples if s.world_frame == 0), None)

        log_specs = (
            ("state.log", "state_log"),
            ("input.log", "input_log"),
            ("fh.txt", "frame_hash"),
            ("RendererInfo.txt", "renderer_info"),
            ("dsound.log", "dsound_log"),
            ("obse.log", "obse_log"),
        )
        for log_name, kind in log_specs:
            src_log = sandbox_dir / log_name
            if src_log.is_file():
                dst_log = golden_dir / log_name
                shutil.copy2(src_log, dst_log)
                sha = hashlib.sha256(dst_log.read_bytes()).hexdigest()
                db.add_artifact(
                    run_id=run_id,
                    kind=kind,
                    rel_path=str(dst_log.relative_to(cfg.artifacts_root)),
                    sha256=sha,
                )

        saves_captured: list[dict[str, Any]] = []
        saves_out_dir = golden_dir / "saves"
        for src_save in sorted(sandbox_saves.glob("qa_*.ess")):
            saves_out_dir.mkdir(parents=True, exist_ok=True)
            dst_save = saves_out_dir / src_save.name
            shutil.copy2(src_save, dst_save)
            sha_save = file_sha256(dst_save)
            cp_name = src_save.stem
            cp_fr = cp_frames.get(cp_name)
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

        premise_ok = (
            (len(captured_pairs) > 0)
            and (world_entered is not None or "menu" in scenario_name)
            and all(fc.ok == 1 for fc in face_checks)
        )
        diag_note = ""
        if cancelled:
            status = "cancelled"
        elif timed_out:
            status = "timeout"
        elif exit_code == 0 and len(captured_pairs) > 0:
            status = "ok"
        else:
            status = "failed"
            if stdout_log.is_file():
                diag_note = stdout_log.read_text(encoding="utf-8", errors="replace").strip()[-1000:]
            if not diag_note and frames_run == 0:
                diag_note = (
                    f"Retail process exited early with code {exit_code} before frame 1 "
                    "(check Steam DRM/SteamStub or stand-in initialization)."
                )

        summary = {
            "wall_seconds": wall_s,
            "throughput": meter.summary(wall_s, frames_run),
            "shots_captured": len(captured_pairs),
            "shots_expected": len(shot_frames),
            "saves_captured": len(saves_captured),
            "save_checkpoints": saves_captured,
            "face_checks": [{"frame": f.frame, "ok": f.ok, "dist": f.dist} for f in face_checks],
            "ini_overrides": ini_overrides_dict(retail_overrides),
            "thread_mode": effective_thread_mode,
            "render_devtype": "hal",
            "weather_sync": bool(weather_sync),
            "weather_pin_events": pin_events,
            **({"obse_plugins": obse_plugins} if obse_plugins else {}),
            "oracle_fingerprint": compute_retail_oracle_fingerprint(
                cfg.sandbox_config_dir,
                width=width,
                height=height,
                ffdup=0,
                state_every=1,
                ini_overrides=retail_overrides,
                weather_sync=weather_sync,
                extra_plugins=extra_plugins,
                mod_overlays=mod_overlays,
                obse_plugins=obse_plugins,
            ),
            "capture_inputs": capture_inputs,
            "host_changed": host_changed,
            "diagnostic": diag_note,
        }
        if probe is not None:
            snapshot = archive_snapshot(probe,sandbox_saves,golden_dir)
            if snapshot:
                db.add_artifact(run_id=run_id,kind="probe_save",
                    rel_path=str(snapshot.relative_to(cfg.artifacts_root)),sha256=file_sha256(snapshot))
            summary["probe"] = evaluate(
                probe, state_samples, shim=False, input_log=sandbox_dir / "input.log",
                seed=staged_save,output=golden_dir,
            )
        # H-136: failed console references (Retail's stand-ins write no console log yet: not scanned).
        summary.update(console_error_fields(golden_dir))
        (golden_dir / "manifest.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")

        db.finish_run(
            run_id,
            status=status,
            exit_code=exit_code,
            frames_run=frames_run,
            world_entered_frame=world_entered,
            premise_ok=premise_ok,
            host_clean=(len(host_changed) == 0),
            summary=summary,
        )
        db.emit_event("run_finished", {"run_id": run_id, "scenario": scenario_name, "status": status})
        return db.get_run(run_id) or {"id": run_id, "status": status}
    finally:
        if not keep_sandbox:
            safe_remove_sandbox(sandbox_dir)


def missed_usual_end_save(db: Database, run: dict[str, Any]) -> bool:
    """True when an ok Retail capture made no save although an earlier golden of its scenario did.

    H-58: some scenarios race (a guard arrest, a tutorial popup) and a capture can end stuck in a
    menu where the end save cannot be made. Scenarios that never produce a save do not count.
    """
    if run.get("status") != "ok" or int((run.get("summary") or {}).get("saves_captured") or 0) > 0:
        return False
    prior = db.list_runs(scenario_name=run.get("scenario_name"), engine_kind="retail", limit=25)
    return any(
        r["id"] != run.get("id")
        and r["status"] == "ok"
        and int((r.get("summary") or {}).get("saves_captured") or 0) > 0
        for r in prior
    )


def run_retail_golden(
    cfg: AppConfig,
    db: Database,
    scenario_name: str,
    *,
    capture: Callable[..., dict[str, Any]] | None = None,
    **kwargs: Any,
) -> dict[str, Any]:
    """Capture a golden; capture once more if it missed an end save its scenario normally makes.

    The newer capture becomes the golden (goldens are picked newest first), so a capture that
    landed on a scenario's rare stuck outcome is not used when a retry reaches the end save.
    ``capture`` defaults to :func:`run_retail_capture` (callers pass their own reference).
    """
    run_capture = capture or run_retail_capture
    run = run_capture(cfg, db, scenario_name, **kwargs)
    cancel_check = kwargs.get("cancel_check")
    if missed_usual_end_save(db, run) and not (cancel_check and cancel_check()):
        print(
            f"Retail R#{run.get('id')} {scenario_name}: no end save, unlike earlier goldens; "
            "capturing once more (H-58)",
            flush=True,
        )
        run = run_capture(cfg, db, scenario_name, **kwargs)
    return run
