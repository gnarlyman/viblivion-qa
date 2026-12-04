"""Retail 32-bit Oblivion Golden Reference Pack runner."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path
from typing import Any

from vibqa.compare.image_diff import build_archive_sheet, save_opaque_png
from vibqa.compare.state_diff import parse_retail_input_log, parse_retail_state_log
from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.sandbox import (
    create_junction,
    diff_host_snapshots,
    host_watch_roots,
    safe_remove_sandbox,
    snapshot_host_dirs,
    write_instance_ini,
)

STANDIN_DLLS = ("d3d9.dll", "dinput8.dll", "binkw32.dll", "dsound.dll")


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


def run_retail_capture(
    cfg: AppConfig,
    db: Database,
    scenario_name: str,
    *,
    timeout_s: int = 300,
    width: int = 640,
    height: int = 480,
    keep_sandbox: bool = False,
) -> dict[str, Any]:
    """Run a single confirmed scenario on Retail 32-bit Oblivion in an isolated sandbox."""
    scenario = db.get_scenario(scenario_name)
    if scenario is None:
        raise KeyError(f"Unknown scenario: {scenario_name}")
    if not cfg.retail_exe.is_file():
        raise FileNotFoundError(f"Configured retail_exe not found: {cfg.retail_exe}")
    for dll in STANDIN_DLLS:
        if not (cfg.standins_dir / dll).is_file():
            raise FileNotFoundError(f"Required stand-in DLL missing: {cfg.standins_dir / dll}")

    script_path = cfg.scenarios_dir / "scripts" / f"{scenario_name}.txt"
    if not script_path.is_file():
        raise FileNotFoundError(f"Scenario script missing: {script_path}")

    cfg.ensure_runtime_dirs()
    build_id = _ensure_retail_build(db, cfg)
    golden_dir = cfg.golden_dir / scenario_name
    golden_dir.mkdir(parents=True, exist_ok=True)
    run_id = db.create_run(
        build_id=build_id,
        engine_kind="retail",
        scenario_name=scenario_name,
        mode="render",
        status="running",
        artifact_dir=str(golden_dir),
    )

    sandbox_dir = cfg.sandboxes_dir / f"retail_run_{run_id}"
    shots_raw_dir = sandbox_dir / "shots_raw"
    sandbox_saves = sandbox_dir / "Saves"
    sandbox_saves.mkdir(parents=True, exist_ok=True)
    shots_raw_dir.mkdir(parents=True, exist_ok=True)

    watch_roots = host_watch_roots(cfg.game_dir)
    before_snap = snapshot_host_dirs(watch_roots)

    exit_code: int | None = None
    timed_out = False
    host_changed: list[str] = []
    try:
        shutil.copy2(cfg.retail_exe, sandbox_dir / "Oblivion.exe")
        for dll in STANDIN_DLLS:
            shutil.copy2(cfg.standins_dir / dll, sandbox_dir / dll)
        for name in ("Plugins.txt", "DLCList.txt"):
            shutil.copy2(cfg.sandbox_config_dir / name, sandbox_dir / name)
        shutil.copy2(cfg.sandbox_config_dir / "Saves" / "weye.ess", sandbox_saves / "weye.ess")
        shutil.copy2(script_path, sandbox_dir / "input.txt")
        write_instance_ini(cfg.sandbox_config_dir, sandbox_dir, width=width, height=height, engine="retail")
        create_junction(sandbox_dir / "Data", cfg.game_dir / "Data")

        shot_frames = [int(f) for f in scenario["shot_frames"]]
        shots_csv = ",".join(str(f) for f in shot_frames)
        exit_frame = int(scenario["exit_frame"])

        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("OBLIVION_")}
        env.update(
            {
                "OBLIVION_FRAME_MS": "16",
                "OBLIVION_FIXED_CLOCK": "1",
                "OBLIVION_THREAD_MODE": "sched",
                "OBLIVION_STANDIN_EXIT_FRAME": str(exit_frame),
                "OBLIVION_INPUT_SCRIPT": str(sandbox_dir / "input.txt"),
                "OBLIVION_INPUT_LOG": str(sandbox_dir / "input.log"),
                "OBLIVION_STATE_LOG": str(sandbox_dir / "state.log"),
                "OBLIVION_STATE_EVERY": "10",
                "OBLIVION_D3D_LOG_LEVEL": "1",
                "OBLIVION_D3D_FRAMEHASH": str(sandbox_dir / "fh.txt"),
                "OBLIVION_D3D_RENDER": "1",
                "OBLIVION_SHOT_DIR": str(shots_raw_dir),
                "OBLIVION_SHOT_FRAMES": shots_csv,
                "OBLIVION_SHOT_TAG": "retail",
            }
        )

        t0 = time.monotonic()
        try:
            proc = subprocess.run(
                [str(sandbox_dir / "Oblivion.exe")],
                cwd=str(sandbox_dir),
                env=env,
                capture_output=True,
                timeout=timeout_s,
            )
            exit_code = proc.returncode
        except subprocess.TimeoutExpired:
            timed_out = True
        wall_s = round(time.monotonic() - t0, 2)

        after_snap = snapshot_host_dirs(watch_roots)
        host_changed = diff_host_snapshots(before_snap, after_snap)

        state_samples = parse_retail_state_log(sandbox_dir / "state.log")
        face_checks = parse_retail_input_log(sandbox_dir / "input.log")
        frames_run = state_samples[-1].frame if state_samples else 0
        world_entered = next((s.frame for s in state_samples if s.world_frame == 0), None)

        # Normalize captured shots to opaque RGB PNGs (forcing A=0xFF) in content-addressed storage
        captured_pairs: list[tuple[int, Path | None, Path | None]] = []
        raw_shots = sorted(shots_raw_dir.glob("*"))
        for raw_p in raw_shots:
            digits = "".join(ch for ch in raw_p.stem.split("_f")[-1] if ch.isdigit())
            frame_num = int(digits) if digits else None
            dest_name = f"retail_f{frame_num:05d}.png" if frame_num is not None else f"{raw_p.stem}.png"
            dest_p = golden_dir / dest_name
            sha, sw, sh = save_opaque_png(raw_p, dest_p)
            db.add_artifact(
                run_id=run_id,
                kind="shot_png",
                frame=frame_num,
                rel_path=str(dest_p.relative_to(cfg.artifacts_root)),
                sha256=sha,
                width=sw,
                height=sh,
            )
            if frame_num is not None:
                captured_pairs.append((frame_num, dest_p, None))

        log_specs = (
            ("state.log", "state_log"),
            ("input.log", "input_log"),
            ("fh.txt", "frame_hash"),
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

        if captured_pairs:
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

        premise_ok = (len(captured_pairs) > 0) and (
            world_entered is not None or "menu" in scenario_name
        ) and all(fc.ok == 1 for fc in face_checks)
        if timed_out:
            status = "timeout"
        elif exit_code == 0 and len(captured_pairs) > 0:
            status = "ok"
        else:
            status = "failed"

        summary = {
            "wall_seconds": wall_s,
            "shots_captured": len(captured_pairs),
            "shots_expected": len(shot_frames),
            "face_checks": [{"frame": f.frame, "ok": f.ok, "dist": f.dist} for f in face_checks],
            "host_changed": host_changed,
        }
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
