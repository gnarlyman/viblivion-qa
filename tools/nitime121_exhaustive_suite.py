"""Exhaustive live stress suite for PR #121 NiTime codebase-wide timing audit.

Stages the built Viblivion worktree into E:\\ViblivionQA\\builds (never modifying the
viblivion git worktree), executes the full multi-FPS, extreme-uptime, rollover,
and two-way 32-bit Retail .ess round-trip scenario matrix, and writes a JSON
summary report.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import struct
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from PIL import Image, ImageChops

from vibqa.cli import _sync_db
from vibqa.compare.ess_diff import parse_ess
from vibqa.config import AppConfig, load_config
from vibqa.runners import viblivion_builder as builder
from vibqa.runners.retail_oracle import run_retail_capture
from vibqa.runners.viblivion_runner import run_viblivion_scenario


def image_mad(a_path: Path, b_path: Path) -> float:
    with Image.open(a_path) as ia, Image.open(b_path) as ib:
        ra = ia.convert("RGB")
        rb = ib.convert("RGB")
        if ra.size != rb.size:
            rb = rb.resize(ra.size)
        diff = ImageChops.difference(ra, rb)
        hist = diff.histogram()
        total_pixels = ra.size[0] * ra.size[1] * 3
        weighted = sum((i % 256) * count for i, count in enumerate(hist))
        return weighted / max(1, total_pixels)


def image_luma_mean(p: Path) -> float:
    with Image.open(p) as im:
        g = im.convert("L")
        hist = g.histogram()
        total = g.size[0] * g.size[1]
        return sum(i * c for i, c in enumerate(hist)) / max(1, total)


def make_seeded_config(cfg: AppConfig, sandbox_dir: Path) -> AppConfig:
    class SeedConfig(AppConfig):
        @property
        def sandbox_config_dir(self) -> Path:
            return sandbox_dir

    return SeedConfig(**{k: getattr(cfg, k) for k in AppConfig.__slots__})


def inspect_bravil_ess(ess_path: Path) -> dict[str, Any]:
    parsed = parse_ess(ess_path)
    raw = ess_path.read_bytes()
    idles = {0x85AE6, 0x85AEA}
    prefix = bytes.fromhex("00001d0001000449646c65")
    rec_hdr = struct.Struct("<IBIBH")
    idle_offsets: dict[str, float] = {}
    for rec in parsed.change_records:
        if rec.form_id in idles and rec.data_size == 33 and rec.data.startswith(prefix):
            val = struct.unpack_from("<f", rec.data, len(prefix))[0]
            idle_offsets[f"0x{rec.form_id:08X}"] = float(val)
    return {
        "path": str(ess_path),
        "size_bytes": len(raw),
        "sha256": hashlib.sha256(raw).hexdigest(),
        "idle_offsets_s": idle_offsets,
    }


def collect_shots_metrics(artifact_dir: Path) -> dict[str, Any]:
    shots = sorted((artifact_dir / "shots").glob("*.png")) if (artifact_dir / "shots").is_dir() else []
    if not shots:
        shots = sorted(artifact_dir.glob("*.png"))
    lumas = [round(image_luma_mean(p), 2) for p in shots]
    mads = [round(image_mad(shots[i], shots[i + 1]), 3) for i in range(len(shots) - 1)]
    return {
        "shot_count": len(shots),
        "min_luma": min(lumas) if lumas else 0.0,
        "max_luma": max(lumas) if lumas else 0.0,
        "consecutive_mads": mads,
        "max_mad": max(mads) if mads else 0.0,
        "shots": [str(p) for p in shots],
    }


def stage_worktree_build(cfg: AppConfig, db: Any, worktree: Path, label_prefix: str) -> tuple[int, Path]:
    sha = subprocess.check_output(["git", "-C", str(worktree), "rev-parse", "HEAD"], text=True).strip()
    ts = int(time.time())
    label = f"{label_prefix}_{sha[:7]}_{ts}"
    stage_dir = cfg.builds_dir / label
    exe = builder._stage_built_viblivion(cfg, worktree, stage_dir)
    audit = builder.audit_viblivion_exe(exe)
    if not audit["ok"]:
        raise RuntimeError(f"PE audit failed: {audit}")
    build_id = db.create_build(
        engine_kind="viblivion",
        git_sha=sha,
        branch="fix/cell-apptime-float32-precision",
        label=label,
        exe_path=str(exe),
        status="ready",
        pe_audit=audit,
        meta={"suite": "nitime121_exhaustive_suite", "worktree": str(worktree)},
    )
    return int(build_id), exe


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--worktree",
        type=Path,
        default=Path(r"C:\Users\mschon\.codex\worktrees\fix-cell-apptime\viblivion"),
    )
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    cfg = load_config()
    db = _sync_db(cfg)
    build_id, exe_path = stage_worktree_build(cfg, db, args.worktree, "nitime121_exhaustive")
    print(f"[STAGE] build_id={build_id} exe={exe_path}", flush=True)

    report: dict[str, Any] = {
        "build_id": build_id,
        "exe_path": str(exe_path),
        "worktree": str(args.worktree),
        "runs": [],
    }

    def run_vib(
        name: str,
        fps: int,
        *,
        custom_cfg: AppConfig | None = None,
        timeout_s: int = 150,
        tag: str = "",
    ) -> dict[str, Any]:
        t0 = time.time()
        use_cfg = custom_cfg or cfg
        sc = next(s for s in json.loads((cfg.scenarios_dir / "index.json").read_text(encoding="utf-8"))["scenarios"] if s["name"] == name)
        overrides = sc.get("viblivion_ini_overrides")
        res = run_viblivion_scenario(
            use_cfg,
            db,
            name,
            build_id=build_id,
            harness_mode="shim",
            shim_fps=fps,
            ini_overrides=overrides,
            weather_sync=False,
            timeout_s=timeout_s,
        )
        elapsed = round(time.time() - t0, 2)
        art = cfg.artifacts_dir / f"vib_run_{res['id']}"
        metrics = collect_shots_metrics(art)
        entry = {
            "tag": tag or f"{name}@{fps}Hz",
            "engine": "viblivion",
            "scenario": name,
            "fps": fps,
            "run_id": res["id"],
            "status": res.get("status"),
            "wall_s": elapsed,
            "artifact_dir": str(art),
            "shots": metrics,
        }
        print(
            f"[VIB] {entry['tag']} -> run={entry['run_id']} status={entry['status']} "
            f"wall={elapsed}s shots={metrics['shot_count']} max_mad={metrics['max_mad']}",
            flush=True,
        )
        report["runs"].append(entry)
        return entry

    # 1. Bravil 10,000-hour door + particle checkpoint + F5/F9 (produces qa_rb.ess for Retail G-138 test!)
    r_bravil = run_vib("s_nitime_door_aged", 60, timeout_s=180, tag="bravil_10kh_60Hz")
    bravil_art = Path(r_bravil["artifact_dir"])
    qa_rb_candidates = list(bravil_art.rglob("qa_rb.ess"))
    if not qa_rb_candidates:
        raise RuntimeError(f"qa_rb.ess not found under {bravil_art}")
    qa_rb_path = qa_rb_candidates[0]
    report["bravil_qa_rb_ess"] = inspect_bravil_ess(qa_rb_path)
    print(f"[ESS] qa_rb.ess -> {report['bravil_qa_rb_ess']}", flush=True)

    # 2. G-138 LIVE TWO-WAY ROUND-TRIP: Load Viblivion's 10,000h Bravil qa_rb.ess in REAL 32-bit Retail Oblivion.exe!
    with tempfile.TemporaryDirectory(dir=cfg.artifacts_root) as tmp_ret:
        sb_ret = Path(tmp_ret) / "sandbox_config"
        shutil.copytree(cfg.sandbox_config_dir, sb_ret)
        (sb_ret / "Saves" / "weye.ess").write_bytes(qa_rb_path.read_bytes())
        ret_cfg = make_seeded_config(cfg, sb_ret)
        t0 = time.time()
        ret_res = run_retail_capture(
            ret_cfg,
            db,
            "s_nitime_resume",
            weather_sync=False,
            timeout_s=150,
        )
        ret_wall = round(time.time() - t0, 2)
        ret_art = Path(ret_res["artifact_dir"]) if ret_res.get("artifact_dir") else (cfg.golden_dir / "s_nitime_resume" / f"run_{ret_res['id']}")
        ret_metrics = collect_shots_metrics(ret_art)
        ret_entry = {
            "tag": "G138_retail_load_aged_viblivion_ess",
            "engine": "retail_x86",
            "scenario": "s_nitime_resume",
            "fps": 60,
            "run_id": ret_res["id"],
            "status": ret_res.get("status"),
            "wall_s": ret_wall,
            "artifact_dir": str(ret_art),
            "shots": ret_metrics,
        }
        print(
            f"[RETAIL G-138] run={ret_entry['run_id']} status={ret_entry['status']} "
            f"wall={ret_wall}s shots={ret_metrics['shot_count']} max_mad={ret_metrics['max_mad']}",
            flush=True,
        )
        report["runs"].append(ret_entry)

        # Return leg: load Retail's re-saved end checkpoint (or qa_rb.ess) back in Viblivion at 240 Hz!
        retail_saves = list(ret_art.rglob("*.ess"))
        return_seed = retail_saves[0] if retail_saves else qa_rb_path
        sb_back = Path(tmp_ret) / "sandbox_back"
        shutil.copytree(cfg.sandbox_config_dir, sb_back)
        (sb_back / "Saves" / "weye.ess").write_bytes(return_seed.read_bytes())
        back_cfg = make_seeded_config(cfg, sb_back)
        run_vib(
            "s_nitime_resume",
            240,
            custom_cfg=back_cfg,
            timeout_s=150,
            tag=f"return_viblivion_240Hz_from_{return_seed.name}",
        )

    # 3. Extreme refresh-rate sweep at 50,000-100,000 hours: 1,000 Hz, 240 Hz, and 30 Hz!
    run_vib("s_nitime_door_fast", 1000, timeout_s=150, tag="bravil_fast_1000Hz")
    run_vib("s_nitime_door_fast", 240, timeout_s=150, tag="bravil_fast_240Hz")
    run_vib("s_nitime_door_30", 30, timeout_s=150, tag="bravil_30Hz")

    # 4. Blackwood pump looping particle emitter pre-roll across F5/F9 at 240 Hz
    run_vib("s_nitime_pump", 240, timeout_s=180, tag="blackwood_pump_240Hz")

    # 5. Lake Rumare dry-to-rain WaterShaderDisplacement + diagonal storm + magic hit shaders at 10,000h (240 Hz)
    run_vib("s_nitime_water_rain_10kh", 240, timeout_s=180, tag="water_rain_storm_10kh_240Hz")

    # 6. AI ProcessLists 100,000 s clock wrap + MagicBoltProjectile shock/fire/fog + summon cap eviction (240 Hz)
    run_vib("s_nitime_combat_proj_100ks", 240, timeout_s=180, tag="combat_projectiles_100ks_wrap_240Hz")

    # 7. Oblivion plane lava + storm + NiPSysUpdateCtlr + GPU ParticleShaderProperty at 10,000h & 100,000h (240 Hz)
    run_vib("s_nitime_oblivion_particles_10kh", 240, timeout_s=180, tag="oblivion_particles_10kh_100kh_240Hz")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"[DONE] Wrote report to {args.out}", flush=True)


if __name__ == "__main__":
    main()
