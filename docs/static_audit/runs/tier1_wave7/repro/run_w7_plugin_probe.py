"""Run a single Wave 7 generated-.esp probe via viblivion_runner without editing scenarios/index.json.

Usage:
    python run_w7_plugin_probe.py <S-ID> <plugin_filename> <overlay_data_dir> [--guard-heap 0] [--timeout 90]
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import vibqa.runners.viblivion_runner as vr
from vibqa.config import load_config
from vibqa.db import Database


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("sid")
    ap.add_argument("plugin")
    ap.add_argument("overlay_data_dir")
    ap.add_argument("--guard-heap", type=int, default=0)
    ap.add_argument("--timeout", type=int, default=90)
    ap.add_argument("--build-id", type=int, default=1)
    args = ap.parse_args()

    overlay = Path(args.overlay_data_dir)
    if not (overlay / args.plugin).is_file():
        raise FileNotFoundError(f"Missing plugin: {overlay / args.plugin}")

    cfg = load_config()
    db = Database(cfg.db_path)

    plugins = [args.plugin]
    overlays = [str(overlay)]
    vr.resolve_scenario_mod_config = lambda scenarios_dir, name: (plugins, overlays)

    repro_path = r"c:\Users\mschon\repos\viblivion-qa\docs\static_audit\runs\tier1_wave7\repro\s_noop.txt"
    result = vr.run_viblivion_scenario(
        cfg,
        db,
        "s_repro_idle_long",
        build_id=args.build_id,
        timeout_s=args.timeout,
        harness_mode="shim",
        guard_heap=args.guard_heap,
        ini_overrides=[
            ("General", "sHarnessConsole", f"0.5:repro {repro_path}"),
            ("General", "fHarnessQuitAfter", "6.0"),
        ],
    )
    print(json.dumps(result, indent=2))
    print(f"{args.sid} exit_code={result.get('exit_code')} status={result.get('status')}")
    return 0 if result.get("status") == "ok" else 1


if __name__ == "__main__":
    sys.exit(main())
