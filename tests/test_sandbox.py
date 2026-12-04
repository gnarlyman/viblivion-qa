"""Tests for hermetic sandbox config, INI generation, host snapshots, and safe junction removal."""

from __future__ import annotations

import os
from pathlib import Path

from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.sandbox import (
    build_ini_lines,
    create_junction,
    diff_host_snapshots,
    safe_remove_sandbox,
    snapshot_host_dirs,
    verify_sandbox_config,
)


def test_pinned_sandbox_config_hashes() -> None:
    cfg_dir = DEFAULT_REPO_ROOT / "sandbox_config"
    problems = verify_sandbox_config(cfg_dir, game_dir=None, check_data=False)
    assert problems == []


def test_build_ini_retail_and_viblivion_parity() -> None:
    base_ini = DEFAULT_REPO_ROOT / "sandbox_config" / "Oblivion_default.ini"

    retail_text = "\n".join(build_ini_lines(base_ini, width=800, height=600, engine="retail"))
    assert "bUseMyGamesDirectory=0" in retail_text
    assert "iSize W=800" in retail_text
    assert "iSize H=600" in retail_text
    assert "bUseBackgroundFileLoader=0" in retail_text

    vib_text = "\n".join(build_ini_lines(base_ini, width=640, height=480, engine="viblivion"))
    assert "bPhysicsInterpolation=0" in vib_text
    assert "bNativeResolution=0" in vib_text
    assert "iSceneScale=100" in vib_text
    assert "iUIScale=100" in vib_text
    assert "bShowStats=0" in vib_text
    assert "bHarnessAlwaysActive=1" in vib_text


def test_host_snapshot_and_safe_junction_removal(tmp_path: Path) -> None:
    watch = tmp_path / "host_watch"
    watch.mkdir()
    keep = watch / "Oblivion.ini"
    keep.write_text("original", encoding="utf-8")

    before = snapshot_host_dirs([(watch, True)])
    keep.write_text("tampered!", encoding="utf-8")
    extra = watch / "unexpected.log"
    extra.write_text("boom", encoding="utf-8")
    after = snapshot_host_dirs([(watch, True)])

    changed = diff_host_snapshots(before, after)
    assert str(keep) in changed
    assert str(extra) in changed

    # Junction removal must NOT delete files inside the target Data folder
    game_data = tmp_path / "GameData"
    game_data.mkdir()
    esm = game_data / "Oblivion.esm"
    esm.write_text("master", encoding="utf-8")

    sb = tmp_path / "sandbox"
    sb.mkdir()
    (sb / "Oblivion.ini").write_text("ini", encoding="utf-8")
    create_junction(sb / "Data", game_data)
    assert os.path.lexists(sb / "Data")

    safe_remove_sandbox(sb)
    assert not sb.exists()
    assert esm.is_file()
