"""Cross-engine .ess save round-trip harness between Retail 32-bit and 64-bit viblivion."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from vibqa.compare.ess_diff import compare_ess_files
from vibqa.config import AppConfig
from vibqa.crash_dumps import report_crashes
from vibqa.db import Database
from vibqa.runners.common import kill_process_tree
from vibqa.runners.retail_oracle import (
    OBLIVION_STEAM_APPID,
    STANDIN_DLLS,
    build_retail_input_with_saves,
)
from vibqa.runners.viblivion_runner import _pick_viblivion_build
from vibqa.sandbox import (
    create_junction,
    diff_host_snapshots,
    file_sha256,
    filter_retail_ini_overrides,
    host_watch_roots,
    normalize_ini_overrides,
    safe_remove_sandbox,
    snapshot_host_dirs,
    write_instance_ini,
)

DIRECTION_VIB_TO_RETAIL = "viblivion_to_retail"
DIRECTION_RETAIL_TO_VIB = "retail_to_viblivion"
VALID_DIRECTIONS = (DIRECTION_VIB_TO_RETAIL, DIRECTION_RETAIL_TO_VIB)

_ROUNDTRIP_NAME_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")

# Retail main-menu Continue -> "Continue from your last saved game?" Yes click sequence
# matching scenarios/scripts/s_walk.txt at 640x480 with only the staged seed save in Saves/.
_RETAIL_CONTINUE_PRELUDE = "\n".join(
    [
        "# Cross-save roundtrip: load staged seed save via Continue -> Yes",
        "400 mouse_move -400 400",
        "403 mouse_move -400 400",
        "406 mouse_move -400 400",
        "409 mouse_move -400 400",
        "412 mouse_move -400 400",
        "415 mouse_move -400 400",
        "428 mouse_move 118 -101",
        "439 mouse_button 0 down",
        "443 mouse_button 0 up",
        "597 mouse_move 203 -138",
        "618 mouse_button 0 down",
        "622 mouse_button 0 up",
    ]
)


def normalize_direction(direction: str) -> str:
    """Validate and canonicalize cross-save direction."""
    norm = str(direction or "").strip().lower()
    if norm not in VALID_DIRECTIONS:
        raise ValueError(
            f"Unsupported cross-save direction {direction!r}; expected one of {VALID_DIRECTIONS}"
        )
    return norm


def _validate_roundtrip_name(roundtrip_name: str) -> str:
    clean = str(roundtrip_name or "").strip()
    if not _ROUNDTRIP_NAME_RE.fullmatch(clean):
        raise ValueError(
            f"Invalid roundtrip_name {roundtrip_name!r}; must match [A-Za-z0-9_-]{{1,64}}"
        )
    return clean


def _choose_staged_seed_stem(roundtrip_name: str) -> str:
    return "qa_seed_in" if roundtrip_name.lower() == "qa_seed" else "qa_seed"


def _resolve_viblivion_exe(
    db: Database | None,
    build_id: int | None,
    viblivion_exe: Path | None,
) -> Path:
    if viblivion_exe is not None:
        exe = Path(viblivion_exe)
        if not exe.is_file():
            raise FileNotFoundError(f"viblivion executable missing: {exe}")
        return exe
    if db is None:
        raise ValueError("Either viblivion_exe or db must be provided for retail_to_viblivion")
    build = _pick_viblivion_build(db, build_id)
    exe = Path(str(build["exe_path"]))
    if not exe.is_file():
        raise FileNotFoundError(f"viblivion executable missing: {exe}")
    return exe


def _validate_retail_inputs(cfg: AppConfig) -> None:
    if not cfg.retail_exe.is_file():
        raise FileNotFoundError(f"Configured retail_exe not found: {cfg.retail_exe}")
    for dll in STANDIN_DLLS:
        dll_path = cfg.standins_dir / dll
        if not dll_path.is_file():
            raise FileNotFoundError(f"Required stand-in DLL missing: {dll_path}")


def _stage_common_sandbox(
    cfg: AppConfig,
    sandbox_dir: Path,
    src_save: Path,
    staged_stem: str,
) -> Path:
    sandbox_saves = sandbox_dir / "Saves"
    sandbox_saves.mkdir(parents=True, exist_ok=True)
    for name in ("Plugins.txt", "DLCList.txt"):
        shutil.copy2(cfg.sandbox_config_dir / name, sandbox_dir / name)
    staged_save = sandbox_saves / f"{staged_stem}.ess"
    shutil.copy2(src_save, staged_save)
    create_junction(sandbox_dir / "Data", cfg.game_dir / "Data")
    return sandbox_saves


def _build_retail_launch(
    cfg: AppConfig,
    sandbox_dir: Path,
    *,
    roundtrip_name: str,
    width: int,
    height: int,
    ini_overrides: list[tuple[str, str, str]],
    thread_mode: str,
    save_frame: int,
) -> tuple[list[str], dict[str, str], Path]:
    # Copy untouched Retail binary + stand-in DLLs (never unpack SteamStub/.bind).
    shutil.copy2(cfg.retail_exe, sandbox_dir / "Oblivion.exe")
    for dll in STANDIN_DLLS:
        shutil.copy2(cfg.standins_dir / dll, sandbox_dir / dll)
    (sandbox_dir / "steam_appid.txt").write_text(f"{OBLIVION_STEAM_APPID}\n", encoding="ascii")

    retail_ov = filter_retail_ini_overrides(ini_overrides)
    write_instance_ini(
        cfg.sandbox_config_dir,
        sandbox_dir,
        width=width,
        height=height,
        engine="retail",
        extra_overrides=retail_ov or None,
    )

    exit_frame = max(int(save_frame) + 120, 1050)
    script_txt, effective_exit_frame, _, _ = build_retail_input_with_saves(
        _RETAIL_CONTINUE_PRELUDE,
        exit_frame=exit_frame,
        shot_frames=[],
        save_checkpoints=[{"name": roundtrip_name, "frame": int(save_frame), "kind": "roundtrip"}],
    )
    input_path = sandbox_dir / "input.txt"
    input_path.write_text(script_txt, encoding="utf-8")

    env = {k: v for k, v in os.environ.items() if not k.upper().startswith("OBLIVION_")}
    env.update(
        {
            "OBLIVION_FRAME_MS": "16",
            "OBLIVION_FIXED_CLOCK": "1",
            "OBLIVION_STANDIN_EXIT_FRAME": str(effective_exit_frame),
            "OBLIVION_INPUT_SCRIPT": str(input_path),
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
        }
    )
    if str(thread_mode or "sched").strip().lower() != "free":
        env["OBLIVION_THREAD_MODE"] = "sched"

    stdout_log = sandbox_dir / "retail_stdout.log"
    return [str(sandbox_dir / "Oblivion.exe")], env, stdout_log


def _build_viblivion_launch(
    cfg: AppConfig,
    sandbox_dir: Path,
    *,
    exe_src: Path,
    staged_stem: str,
    roundtrip_name: str,
    width: int,
    height: int,
    ini_overrides: list[tuple[str, str, str]],
    load_delay_s: float,
    save_delay_s: float,
    quit_after_s: float,
    extra_env: dict[str, str] | None,
) -> tuple[list[str], dict[str, str], Path]:
    exe_dst = sandbox_dir / exe_src.name
    shutil.copy2(exe_src, exe_dst)
    for sub_name in ("viblivion", "VkShaders", "Glyphs"):
        src_sub = exe_src.parent / sub_name
        if src_sub.is_dir():
            shutil.copytree(src_sub, sandbox_dir / sub_name, dirs_exist_ok=True)

    delay_load = max(0.25, float(load_delay_s))
    delay_save = max(0.25, float(save_delay_s))
    delay_quit = max(float(quit_after_s), delay_save + 2.0)

    harness_ov: list[tuple[str, str, str]] = [
        ("General", "sHarnessLoadSave", staged_stem),
        ("General", "fHarnessLoadDelay", f"{delay_load:g}"),
        ("General", "sHarnessConsole", f"{delay_save:g}:save {roundtrip_name}"),
        ("General", "fHarnessQuitAfter", f"{delay_quit:g}"),
        ("General", "bHarnessConsoleLog", "1"),
        ("General", "bHarnessGodMode", "0"),
        ("General", "fHarnessGameHour", "-1"),
    ]
    write_instance_ini(
        cfg.sandbox_config_dir,
        sandbox_dir,
        width=width,
        height=height,
        engine="viblivion",
        extra_overrides=[*harness_ov, *ini_overrides],
    )

    strip_prefixes = ("VK_RHI_", "VIBQA_", "TES4_GUARD_HEAP", "TES4_ALLOW_MULTI")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(strip_prefixes)}
    env["TES4_USER_DIR"] = str(sandbox_dir)
    env["TES4_ALLOW_MULTI"] = "1"
    if extra_env:
        env.update(extra_env)

    stdout_log = sandbox_dir / "vib_stdout.log"
    return [str(exe_dst)], env, stdout_log


def _run_subprocess_bounded(
    cmd: list[str],
    *,
    cwd: Path,
    env: dict[str, str],
    stdout_log: Path,
    timeout_s: int,
    cancel_check: Callable[[], bool] | None = None,
) -> tuple[int | None, bool, bool, float]:
    t0 = time.monotonic()
    timed_out = False
    cancelled = False
    report_crashes()
    with stdout_log.open("wb") as out_fh:
        proc = subprocess.Popen(
            cmd,
            cwd=str(cwd),
            env=env,
            stdout=out_fh,
            stderr=subprocess.STDOUT,
        )
        while proc.poll() is None:
            if cancel_check and cancel_check():
                cancelled = True
                kill_process_tree(proc)
                break
            if (time.monotonic() - t0) > timeout_s:
                timed_out = True
                kill_process_tree(proc)
                break
            time.sleep(0.2)
        exit_code = proc.returncode
    return exit_code, timed_out, cancelled, round(time.monotonic() - t0, 2)


def _persist_roundtrip_artifacts(
    sandbox_dir: Path,
    sandbox_saves: Path,
    out_dir: Path,
    roundtrip_name: str,
) -> Path | None:
    out_dir.mkdir(parents=True, exist_ok=True)
    for log_name in ("Harness.log", "retail_stdout.log", "vib_stdout.log", "state.log", "input.log"):
        src_log = sandbox_dir / log_name
        if src_log.is_file():
            shutil.copy2(src_log, out_dir / log_name)

    produced = sandbox_saves / f"{roundtrip_name}.ess"
    if not produced.is_file():
        return None
    persisted = out_dir / f"{roundtrip_name}.ess"
    shutil.copy2(produced, persisted)
    return persisted


def _derive_roundtrip_status(
    *,
    exit_code: int | None,
    timed_out: bool,
    cancelled: bool,
    persisted_save: Path | None,
    ess_diff: dict[str, Any] | None,
    stdout_log: Path,
) -> tuple[bool, str | None]:
    if cancelled:
        return False, "cancelled"
    if timed_out:
        return False, "timeout"
    if exit_code != 0:
        tail = ""
        if stdout_log.is_file():
            tail = stdout_log.read_text(encoding="utf-8", errors="replace").strip()[-400:]
        msg = f"Process exited with code {exit_code}"
        return False, f"{msg}: {tail}" if tail else msg
    if persisted_save is None or not persisted_save.is_file():
        return False, "Round-tripped save file was not produced"
    if ess_diff is None or not ess_diff.get("comparable"):
        reason = ess_diff.get("reason") if ess_diff else "unknown"
        return False, f"ESS comparison not comparable: {reason}"
    failures = int(ess_diff.get("discrete_failures", 0))
    if failures > 0:
        return False, f"ESS round-trip reported {failures} discrete failure(s)"
    return True, None


def run_cross_save_roundtrip(
    cfg: AppConfig,
    src_save: Path,
    direction: str,
    *,
    db: Database | None = None,
    build_id: int | None = None,
    roundtrip_name: str = "qa_roundtrip",
    out_dir: Path | None = None,
    timeout_s: int = 120,
    width: int = 640,
    height: int = 480,
    ini_overrides: Any = None,
    thread_mode: str = "sched",
    save_frame: int = 900,
    load_delay_s: float = 1.5,
    save_delay_s: float = 0.5,
    quit_after_s: float = 3.0,
    keep_sandbox: bool = False,
    cancel_check: Callable[[], bool] | None = None,
    viblivion_exe: Path | None = None,
    extra_env: dict[str, str] | None = None,
) -> dict[str, Any]:
    """Stage `src_save` into an isolated target sandbox, load + save, and diff via `compare_ess_files()`."""
    norm_dir = normalize_direction(direction)
    rt_name = _validate_roundtrip_name(roundtrip_name)
    src_path = Path(src_save)
    if not src_path.is_file():
        raise FileNotFoundError(f"Seed .ess save not found: {src_path}")

    user_overrides = normalize_ini_overrides(ini_overrides)
    exe_src: Path | None = None
    if norm_dir == DIRECTION_VIB_TO_RETAIL:
        _validate_retail_inputs(cfg)
    else:
        exe_src = _resolve_viblivion_exe(db, build_id, viblivion_exe)

    cfg.ensure_runtime_dirs()
    run_tag = f"{norm_dir}_{time.time_ns()}_{os.getpid()}"
    sandbox_dir = cfg.sandboxes_dir / f"cross_save_{run_tag}"
    persist_dir = Path(out_dir) if out_dir is not None else (cfg.artifacts_dir / "cross_save" / run_tag)
    staged_stem = _choose_staged_seed_stem(rt_name)

    watch_roots = host_watch_roots(cfg.game_dir)
    before_snap = snapshot_host_dirs(watch_roots)

    exit_code: int | None = None
    timed_out = False
    cancelled = False
    wall_s = 0.0
    persisted_save: Path | None = None
    ess_diff: dict[str, Any] | None = None
    host_changed: list[str] = []
    error_msg: str | None = None

    try:
        sandbox_saves = _stage_common_sandbox(cfg, sandbox_dir, src_path, staged_stem)
        if norm_dir == DIRECTION_VIB_TO_RETAIL:
            cmd, env, stdout_log = _build_retail_launch(
                cfg,
                sandbox_dir,
                roundtrip_name=rt_name,
                width=width,
                height=height,
                ini_overrides=user_overrides,
                thread_mode=thread_mode,
                save_frame=save_frame,
            )
        else:
            assert exe_src is not None
            cmd, env, stdout_log = _build_viblivion_launch(
                cfg,
                sandbox_dir,
                exe_src=exe_src,
                staged_stem=staged_stem,
                roundtrip_name=rt_name,
                width=width,
                height=height,
                ini_overrides=user_overrides,
                load_delay_s=load_delay_s,
                save_delay_s=save_delay_s,
                quit_after_s=quit_after_s,
                extra_env=extra_env,
            )

        exit_code, timed_out, cancelled, wall_s = _run_subprocess_bounded(
            cmd,
            cwd=sandbox_dir,
            env=env,
            stdout_log=stdout_log,
            timeout_s=int(timeout_s),
            cancel_check=cancel_check,
        )
        host_changed = diff_host_snapshots(before_snap, snapshot_host_dirs(watch_roots))
        persisted_save = _persist_roundtrip_artifacts(sandbox_dir, sandbox_saves, persist_dir, rt_name)
        if persisted_save is not None:
            ess_diff = compare_ess_files(
                src_path,
                persisted_save,
                checkpoint=rt_name,
                seed_path=src_path,
            )
        ok, error_msg = _derive_roundtrip_status(
            exit_code=exit_code,
            timed_out=timed_out,
            cancelled=cancelled,
            persisted_save=persisted_save,
            ess_diff=ess_diff,
            stdout_log=persist_dir / stdout_log.name,
        )
    finally:
        if not keep_sandbox:
            safe_remove_sandbox(sandbox_dir)

    return {
        "ok": ok,
        "direction": norm_dir,
        "src_save": str(src_path),
        "roundtrip_save": str(persisted_save) if persisted_save is not None else None,
        "exit_code": exit_code,
        "ess_diff": ess_diff,
        "error": error_msg,
        "timed_out": timed_out,
        "cancelled": cancelled,
        "host_clean": len(host_changed) == 0,
        "host_changed": host_changed,
        "wall_seconds": wall_s,
        "src_sha256": file_sha256(src_path),
        "roundtrip_sha256": file_sha256(persisted_save) if persisted_save is not None else None,
    }
