"""Tests for hermetic sandbox config, INI generation, host snapshots, and safe junction removal."""

from __future__ import annotations

import os
from pathlib import Path

from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.sandbox import (
    build_ini_lines,
    compute_retail_oracle_fingerprint,
    create_junction,
    diff_host_snapshots,
    get_ini_key,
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

    retail_lines = build_ini_lines(base_ini, width=800, height=600, engine="retail")
    retail_text = "\n".join(retail_lines)
    assert "bUseMyGamesDirectory=0" in retail_text
    assert "iSize W=800" in retail_text
    assert "iSize H=600" in retail_text
    assert "bUseBackgroundFileLoader=0" in retail_text
    assert get_ini_key(retail_lines, "BackgroundLoad", "bUseMultiThreadedFaceGen") == "1"
    assert "bUseMultiThreadedFaceGen=0" not in retail_text

    vib_lines = build_ini_lines(base_ini, width=640, height=480, engine="viblivion")
    vib_text = "\n".join(vib_lines)
    assert "bPhysicsInterpolation=0" in vib_text
    assert "bNativeResolution=0" in vib_text
    assert "iSceneScale=100" in vib_text
    assert "iUIScale=100" in vib_text
    assert "bShowStats=0" in vib_text
    assert "bHarnessAlwaysActive=1" in vib_text
    assert get_ini_key(vib_lines, "BackgroundLoad", "bUseMultiThreadedFaceGen") == "1"
    assert "bUseMultiThreadedFaceGen=0" not in vib_text
    # Under HDR, Retail forces Bloom off, so viblivion parity turns bUseBlurShader=0
    assert get_ini_key(vib_lines, "BlurShaderHDR", "bDoHighDynamicRange") == "1"
    assert get_ini_key(vib_lines, "BlurShader", "bUseBlurShader") == "0"

    # When HDR is disabled in extra_overrides, bUseBlurShader is NOT forced to 0 (remains default/unset)
    ldr_lines = build_ini_lines(
        base_ini,
        width=640,
        height=480,
        engine="viblivion",
        extra_overrides=[("BlurShaderHDR", "bDoHighDynamicRange", "0")],
    )
    assert get_ini_key(ldr_lines, "BlurShaderHDR", "bDoHighDynamicRange") == "0"
    assert get_ini_key(ldr_lines, "BlurShader", "bUseBlurShader") is None

    # Explicit bUseBlurShader override always wins even when HDR is active
    explicit_lines = build_ini_lines(
        base_ini,
        width=640,
        height=480,
        engine="viblivion",
        extra_overrides=[("BlurShader", "bUseBlurShader", "1")],
    )
    assert get_ini_key(explicit_lines, "BlurShader", "bUseBlurShader") == "1"

    fp = compute_retail_oracle_fingerprint(DEFAULT_REPO_ROOT / "sandbox_config")
    assert fp["version"] == 4
    assert fp["ffdup"] == 0
    assert fp["state_every"] == 1
    assert fp["multithreaded_facegen"] == 1
    assert fp["end_save"] == 1
    assert len(fp["ini_sha256"]) == 16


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
