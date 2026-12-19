"""H-280: plumbing of the shim's main-thread frame clock for render-thread (#113) builds."""

from __future__ import annotations

import json
from pathlib import Path

from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.runners.viblivion_runner import (
    _PDB_SIZED_SYMBOLS,
    _PDB_SYMBOL_SPECS,
    pdb_rvas_env_value,
    shim_log_main_thread_clock,
)

SHIM_SRC = DEFAULT_REPO_ROOT / "tools" / "vib_shim" / "vib_sdl2_shim.cpp"


def test_main_loop_symbol_is_resolved_with_its_size() -> None:
    specs = dict(_PDB_SYMBOL_SPECS)
    assert specs["main_loop"] == ("WinMain",)
    assert "main_loop" in _PDB_SIZED_SYMBOLS
    payload = json.loads(
        pdb_rvas_env_value({"main_loop": 0x1ED0C0, "main_loop_size": 0x1C5D}, include_thread_procs=False)
    )
    assert payload == {"main_loop": hex(0x1ED0C0), "main_loop_size": hex(0x1C5D)}


def test_shim_reads_the_keys_the_runner_sends() -> None:
    src = SHIM_SRC.read_text(encoding="utf-8")
    assert '_stricmp(key, "main_loop") == 0' in src
    assert '_stricmp(key, "main_loop_size") == 0' in src
    # The report lines the runner parses.
    assert '"main_thread_clock: enabled=%d' in src
    assert '"main_thread_clock: rt mode from f=%lld rel=%lld' in src
    assert '"main_thread_clock: shot sync timeout f=%lld' in src


def _report(enabled: bool, rt: bool, rel: int | None, timeouts: int) -> dict:
    return {"enabled": enabled, "rt_mode": rt, "rt_from_rel": rel, "shot_sync_timeouts": timeouts}


def test_shim_log_main_thread_clock(tmp_path: Path) -> None:
    log = tmp_path / "shim.log"
    assert shim_log_main_thread_clock(log) is None
    log.write_text("load_pause: enabled=1 cap=120\n", encoding="utf-8")
    assert shim_log_main_thread_clock(log) is None  # a DLL without the feature
    log.write_text(
        "main_thread_clock: enabled=1 shot_sync=1 main_loop=0x7FF6..0x7FF7 harness_tick=0x7FF8..0x7FF9\n",
        encoding="utf-8",
    )
    assert shim_log_main_thread_clock(log) == _report(True, False, None, 0)  # main build: never latched
    log.write_text(
        "main_thread_clock: enabled=1 shot_sync=1 main_loop=0x1..0x2 harness_tick=0x3..0x4\n"
        "main_thread_clock: rt mode from f=812 rel=-1 (Main::OnIdle ended without a main-thread present; "
        "off-main frame end already=0)\n"
        "main_thread_clock: shot sync timeout f=900 jobs=5 presents=4 timeouts=1\n",
        encoding="utf-8",
    )
    assert shim_log_main_thread_clock(log) == _report(True, True, -1, 1)
    log.write_text(
        "main_thread_clock: enabled=0 (VIBQA_MAIN_THREAD_CLOCK=0) shot_sync=1 main_loop=0x0..0x0\n",
        encoding="utf-8",
    )
    assert shim_log_main_thread_clock(log) == _report(False, False, None, 0)
