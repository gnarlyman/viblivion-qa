"""Run `python -m vibqa ...` with scenario-free extra plugin overlay & optional seeded saves.

Uses vibqa's built-in normalize_scenario_plugins / normalize_scenario_mod_overlays / write_instance_plugins
without touching Steam Data\\, host Plugins.txt, or any vibqa source/scenario files.

Environment variables:
  SA_DATA_OVERLAY: directory containing extra files to overlay on Data\\ (e.g. E:\\ViblivionQA\\mods\\static_audit_s14\\Data)
  SA_PLUGIN:       plugin filename(s) comma-separated to append to sandbox Plugins.txt (e.g. S14EfshOverflow.esp)
  SA_SEED_SAVES:   directory whose *.ess/*.obse files are copied into the sandbox Saves\\ folder before launch
"""
import os
import shutil
import sys
from pathlib import Path

import vibqa.runners.viblivion_runner as vr

_orig_norm_plugins = vr.normalize_scenario_plugins
_orig_norm_overlays = vr.normalize_scenario_mod_overlays
_orig_write_plugins = vr.write_instance_plugins


def _norm_plugins(raw):
    out = list(_orig_norm_plugins(raw))
    extra = os.environ.get("SA_PLUGIN", "").strip()
    if extra:
        for name in extra.split(","):
            name = name.strip()
            if name and name not in out:
                out.append(name)
    return out


def _norm_overlays(raw, *, artifacts_root=None):
    out = list(_orig_norm_overlays(raw, artifacts_root=artifacts_root))
    ov = os.environ.get("SA_DATA_OVERLAY", "").strip()
    if ov:
        p = Path(ov).resolve()
        if not p.is_dir():
            raise FileNotFoundError(f"SA_DATA_OVERLAY not found: {p}")
        out.append(p)
    return out


def _write_plugins(base_plugins_path, dest_dir, extra_plugins=None):
    res = _orig_write_plugins(base_plugins_path, dest_dir, extra_plugins=extra_plugins)
    seed_dir = os.environ.get("SA_SEED_SAVES", "").strip()
    if seed_dir:
        sd = Path(seed_dir)
        dst_saves = Path(dest_dir) / "Saves"
        dst_saves.mkdir(parents=True, exist_ok=True)
        for f in sd.glob("*.ess"):
            shutil.copy2(f, dst_saves / f.name)
            print(f"static_audit: seeded save {f.name}", file=sys.stderr)
        for f in sd.glob("*.obse"):
            shutil.copy2(f, dst_saves / f.name)
    if res.is_file():
        lines = [ln.strip() for ln in res.read_text(encoding="latin-1").splitlines() if ln.strip()]
        print(f"static_audit: sandbox Plugins.txt ({len(lines)} entries): {lines}", file=sys.stderr)
    return res


vr.normalize_scenario_plugins = _norm_plugins
vr.normalize_scenario_mod_overlays = _norm_overlays
vr.write_instance_plugins = _write_plugins

from vibqa.cli import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
