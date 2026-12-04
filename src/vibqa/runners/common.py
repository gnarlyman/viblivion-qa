"""Shared runner utilities for process termination and incremental shot stabilization."""

from __future__ import annotations

import os
import subprocess
import time
from pathlib import Path

from vibqa.compare.image_diff import save_opaque_png


def kill_process_tree(proc: subprocess.Popen[bytes] | subprocess.Popen[str]) -> None:
    """Forcefully kill a subprocess and any child processes so sandbox locks release cleanly."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/F", "/T", "/PID", str(proc.pid)],
            capture_output=True,
        )
    else:
        proc.kill()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        pass


def try_ingest_shot(raw_path: Path, dest_path: Path) -> tuple[str, int, int] | None:
    """Convert a newly created screenshot into an opaque PNG, retrying briefly if still flushing."""
    if not raw_path.is_file():
        return None
    for _ in range(3):
        try:
            if raw_path.stat().st_size <= 54:
                time.sleep(0.15)
                continue
            return save_opaque_png(raw_path, dest_path)
        except (OSError, ValueError):
            time.sleep(0.15)
    return None
