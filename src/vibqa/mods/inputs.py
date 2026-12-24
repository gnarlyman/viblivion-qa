"""Which mod files a run used, by content (H-514). Both engines record it, and run reuse compares it."""

from __future__ import annotations

import hashlib
import os
from pathlib import Path
from typing import Any

from vibqa.config import AppConfig
from vibqa.mods.pins import PinError
from vibqa.mods.store import ModsInvalid, scenario_pins
from vibqa.sandbox import cached_sha16, normalize_scenario_plugins
from vibqa.scenarios import resolve_scenario_mod_config


def mod_inputs(cfg: AppConfig, scenario_name: str) -> dict[str, Any]:
    """`{}` for a scenario without mods or plugins, so that its older runs stay comparable."""
    out: dict[str, Any] = {}
    plugins, overlays = resolve_scenario_mod_config(cfg.scenarios_dir, scenario_name)
    try:
        pins = scenario_pins(cfg.scenarios_dir, scenario_name)
    except (PinError, ModsInvalid) as exc:
        pins = []
        out["error"] = str(exc)  # equal to nothing recorded; the runners raise it
    if pins:
        out["packages"] = [f"{pin.name}@{pin.tree}" for pin in pins]
    if overlays:
        out["overlay_files_sha256"] = [_folder_sha16(cfg.artifacts_root / rel) for rel in overlays]
    if plugins:
        out["plugins"] = [p.lower() for p in normalize_scenario_plugins(plugins)]
    return out


def _folder_sha16(folder: Path) -> str:
    """Paths, dates and bytes of a hand-made overlay. Dates decide what Retail loads (H-512)."""
    if not folder.is_dir():
        return ""
    rows = []
    for where, _dirs, names in os.walk(folder):
        for name in names:
            path = Path(where) / name
            rel = path.relative_to(folder).as_posix().lower()
            rows.append(f"{rel}\0{int(path.stat().st_mtime)}\0{cached_sha16(path)}")
    return hashlib.sha256("\n".join(sorted(rows)).encode()).hexdigest()[:16]
