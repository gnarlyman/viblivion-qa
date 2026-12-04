"""Release fetcher and Tier-0 FpsUnlock scenario runner for 64-bit viblivion."""

from __future__ import annotations

import csv
import hashlib
import json
import os
import shutil
import statistics
import subprocess
import time
import urllib.request
import zipfile
from collections.abc import Callable
from pathlib import Path
from typing import Any

from vibqa.compare.image_diff import build_archive_sheet
from vibqa.compare.pe_audit import audit_viblivion_exe
from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.runners.common import kill_process_tree, try_ingest_shot
from vibqa.sandbox import (
    create_junction,
    diff_host_snapshots,
    host_watch_roots,
    safe_remove_sandbox,
    snapshot_host_dirs,
    write_instance_ini,
)

GITHUB_REPO = "new-coke/viblivion"


def _find_release_exe(root: Path) -> Path | None:
    for name in ("Oblivion64.exe", "Oblivion.exe"):
        for hit in sorted(root.rglob(name)):
            if hit.is_file():
                return hit
    return None


def fetch_viblivion_release(
    cfg: AppConfig,
    db: Database,
    *,
    tag: str = "v0.0.2",
) -> dict[str, Any]:
    """Download, extract, and PE-audit an official viblivion Windows x64 release."""
    cfg.ensure_runtime_dirs()
    rel_dir = cfg.builds_dir / f"release-{tag}"
    rel_dir.mkdir(parents=True, exist_ok=True)
    zip_name = f"viblivion-{tag}-windows-x64.zip"
    zip_path = rel_dir / zip_name

    exe_path = _find_release_exe(rel_dir)
    if exe_path is None:
        if not zip_path.is_file():
            gh_res = subprocess.run(
                [
                    "gh",
                    "release",
                    "download",
                    tag,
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
                url = f"https://github.com/{GITHUB_REPO}/releases/download/{tag}/{zip_name}"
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
    label = f"release-{tag}"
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
        branch=tag,
        label=label,
        exe_path=str(exe_path),
        status="ready" if pe["ok"] else "pe_audit_failed",
        pe_audit=pe,
        meta={"source": f"github:{GITHUB_REPO}:{tag}"},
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


def build_tier0_harness_overrides(
    scenario: dict[str, Any],
) -> tuple[list[tuple[str, str, str]], dict[str, int]]:
    """Map scenario shot_frames/exit_frame into viblivion Tier-0 FpsUnlock INI keys."""
    name = str(scenario["name"])
    anchor = int(scenario.get("world_anchor_frame") or 0)
    exit_frame = int(scenario.get("exit_frame") or 1800)
    raw_shots = [int(f) for f in (scenario.get("shot_frames") or [])]

    shot_secs: list[float] = []
    shot_map: dict[str, int] = {}
    prev_sec = 0.0
    for fr in raw_shots:
        raw_sec = max(0.5, (fr - anchor) / 60.0)
        sec = max(prev_sec + 0.5, _quantize_quarter(raw_sec))
        prev_sec = sec
        shot_secs.append(sec)
        shot_map[f"HarnessShot_{sec:g}.png"] = fr

    if not shot_secs:
        shot_secs = [1.0]
        shot_map["HarnessShot_1.png"] = anchor + 60

    quit_after = max(shot_secs[-1] + 1.5, round(max(10.0, (exit_frame - anchor) / 60.0), 2))
    quit_after = min(quit_after, 90.0)

    overrides: list[tuple[str, str, str]] = [
        ("General", "sHarnessLoadSave", "weye"),
        ("General", "fHarnessLoadDelay", "1.5"),
        ("General", "fHarnessQuitAfter", f"{quit_after:g}"),
        ("General", "iHarnessShotMethod", "1"),
        ("General", "bHarnessConsoleLog", "1"),
        ("General", "bHarnessGodMode", "1"),
        ("General", "fHarnessGameHour", "12"),
        ("General", "sHarnessShots", ",".join(f"{s:g}" for s in shot_secs)),
    ]

    if name == "s_look_around":
        cmds: list[str] = []
        # Turn 45 deg before shots 2..9 (index 1..8)
        for idx in range(1, min(9, len(shot_secs))):
            turn_at = max(0.5, _quantize_quarter(shot_secs[idx] - 0.25))
            deg = idx * 45
            cmds.append(f"{turn_at:g}:Heading {deg}")
        if cmds:
            overrides.append(("General", "sHarnessConsole", ";".join(cmds)))
    elif name == "s_walk":
        overrides.append(("General", "fHarnessMoveSpeed", "180"))
    elif name == "s_fight":
        overrides.append(("General", "sHarnessConsole", "1:tgm;1.5:player.placeatme 0006E912 1 90 0"))

    return overrides, shot_map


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
            # Fallback if float formatting differed slightly
            suffix = raw_p.stem.removeprefix("HarnessShot_")
            try:
                sec = float(suffix)
                frame_num = int(round(sec * 60.0))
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


def _pick_viblivion_build(db: Database, build_id: int | None) -> dict[str, Any]:
    builds = db.list_builds(limit=100)
    if build_id is not None:
        for b in builds:
            if int(b["id"]) == build_id:
                return b
        raise KeyError(f"Build #{build_id} not found")
    for b in builds:
        if b["engine_kind"] == "viblivion" and b["status"] == "ready":
            return b
    raise RuntimeError("No ready viblivion build registered. Run `vibqa fetch-release` first.")


def run_viblivion_scenario(
    cfg: AppConfig,
    db: Database,
    scenario_name: str,
    *,
    build_id: int | None = None,
    timeout_s: int = 180,
    width: int = 640,
    height: int = 480,
    validation_mode: str = "",
    keep_sandbox: bool = False,
    cancel_check: Callable[[], bool] | None = None,
) -> dict[str, Any]:
    """Run a confirmed scenario on 64-bit viblivion using Tier-0 FpsUnlock hooks."""
    scenario = db.get_scenario(scenario_name)
    if scenario is None:
        raise KeyError(f"Unknown scenario: {scenario_name}")

    build = _pick_viblivion_build(db, build_id)
    exe_src = Path(str(build["exe_path"]))
    if not exe_src.is_file():
        raise FileNotFoundError(f"viblivion executable missing: {exe_src}")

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

        for name in ("Plugins.txt", "DLCList.txt"):
            shutil.copy2(cfg.sandbox_config_dir / name, sandbox_dir / name)
        shutil.copy2(cfg.sandbox_config_dir / "Saves" / "weye.ess", sandbox_saves / "weye.ess")

        overrides, shot_map = build_tier0_harness_overrides(scenario)
        write_instance_ini(
            cfg.sandbox_config_dir,
            sandbox_dir,
            width=width,
            height=height,
            engine="viblivion",
            extra_overrides=overrides,
        )
        create_junction(sandbox_dir / "Data", cfg.game_dir / "Data")

        env = {k: v for k, v in os.environ.items() if not k.upper().startswith("VK_RHI_")}
        env["TES4_USER_DIR"] = str(sandbox_dir)
        if validation_mode:
            env["VK_RHI_VALIDATION"] = validation_mode

        expected_shots = len(shot_map)
        exit_frame = int(scenario["exit_frame"])
        stdout_log = sandbox_dir / "vib_stdout.log"
        t0 = time.monotonic()

        with stdout_log.open("wb") as out_fh:
            proc = subprocess.Popen(
                [str(exe_dst)],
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

                live_frames, live_world, _ = _parse_fps_frames(sandbox_dir / "FPSFrames.csv")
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
                    },
                )
                time.sleep(1.0)

            exit_code = proc.returncode

        wall_s = round(time.monotonic() - t0, 2)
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
        harness_txt = ""
        harness_log = sandbox_dir / "Harness.log"
        if harness_log.is_file():
            harness_txt = harness_log.read_text(encoding="utf-8", errors="replace")

        log_specs = (
            ("Harness.log", "harness_log"),
            ("FPSFrames.csv", "fps_frames"),
            ("FPSPhases.csv", "fps_phases"),
            ("RHI.log", "rhi_log"),
            ("VkValidation.log", "vk_validation"),
        )
        for log_name, kind in log_specs:
            src_log = sandbox_dir / log_name
            if src_log.is_file():
                dst_log = art_out_dir / log_name
                shutil.copy2(src_log, dst_log)
                sha = hashlib.sha256(dst_log.read_bytes()).hexdigest()
                db.add_artifact(
                    run_id=run_id,
                    kind=kind,
                    rel_path=str(dst_log.relative_to(cfg.artifacts_root)),
                    sha256=sha,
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
        clean_quit = "quit" in harness_txt
        premise_ok = reached_world and len(captured_pairs) > 0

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

        summary: dict[str, Any] = {
            "wall_seconds": wall_s,
            "reached_world": reached_world,
            "clean_quit": clean_quit,
            "shots_captured": len(captured_pairs),
            "shots_expected": expected_shots,
            "perf": perf,
            "host_changed": host_changed,
            "diagnostic": diag_note,
        }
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
    finally:
        if not keep_sandbox:
            safe_remove_sandbox(sandbox_dir)
