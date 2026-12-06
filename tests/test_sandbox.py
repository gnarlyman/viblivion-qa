"""Tests for hermetic sandbox config, INI generation, host snapshots, and safe junction removal."""

from __future__ import annotations

import os
from pathlib import Path

import pytest

from vibqa.config import DEFAULT_REPO_ROOT
from vibqa.sandbox import (
    build_ini_lines,
    compute_retail_oracle_fingerprint,
    create_junction,
    diff_host_snapshots,
    filter_retail_ini_overrides,
    get_ini_key,
    ini_overrides_dict,
    normalize_ini_overrides,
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
    assert get_ini_key(retail_lines, "HAVOK", "fMaxTime") == "0.0166667"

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
    assert get_ini_key(vib_lines, "HAVOK", "fMaxTime") == "0.0166667"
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
    assert fp["version"] == 7
    assert fp["render_window"] == 0
    assert fp["render_offscreen_triggers"] == 1
    assert fp["render_occlusion_window"] == 18
    assert fp["havok_max_time"] == "0.0166667"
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


def test_normalize_and_filter_ini_overrides() -> None:
    cfg_dir = DEFAULT_REPO_ROOT / "sandbox_config"
    assert normalize_ini_overrides(None) == []
    assert normalize_ini_overrides("") == []
    assert normalize_ini_overrides({}) == []

    # Multiline string with comments and case-insensitive last-wins deduplication
    ov = normalize_ini_overrides(
        """
        # Disable HDR cleanly
        BlurShaderHDR:bDoHighDynamicRange = 1
        Display:iMaxFPS = 60
        blurshaderhdr:bdohighdynamicrange = 0
        """
    )
    assert ov == [("Display", "iMaxFPS", "60"), ("blurshaderhdr", "bdohighdynamicrange", "0")]
    assert ini_overrides_dict(ov) == {"Display:iMaxFPS": "60", "blurshaderhdr:bdohighdynamicrange": "0"}

    # Dict and triple inputs work equivalently
    assert normalize_ini_overrides({"Display:iMaxFPS": 60}) == [("Display", "iMaxFPS", "60")]
    assert normalize_ini_overrides([["Audio", "bDSoundHWAcceleration", "0"]]) == [
        ("Audio", "bDSoundHWAcceleration", "0")
    ]

    # Viblivion-only keys (like Display:iMaxFPS) are excluded for Retail
    retail_ov = filter_retail_ini_overrides(ov)
    assert retail_ov == [("blurshaderhdr", "bdohighdynamicrange", "0")]

    # Default fingerprint has NO ini_overrides_sha256 (backward compat with goldens),
    # and viblivion-only overrides keep the exact default fingerprint.
    fp_default = compute_retail_oracle_fingerprint(cfg_dir)
    assert "ini_overrides_sha256" not in fp_default
    assert "weather_sync" not in fp_default
    assert (
        compute_retail_oracle_fingerprint(cfg_dir, ini_overrides=[("Display", "iMaxFPS", "60")])
        == fp_default
    )
    fp_ws = compute_retail_oracle_fingerprint(cfg_dir, weather_sync=True)
    assert fp_ws["weather_sync"] == 1

    # Shared overrides alter the fingerprint deterministically
    fp_ldr = compute_retail_oracle_fingerprint(cfg_dir, ini_overrides=ov)
    assert len(fp_ldr["ini_overrides_sha256"]) == 16
    assert fp_ldr["ini_overrides_sha256"] == compute_retail_oracle_fingerprint(
        cfg_dir, ini_overrides={"BlurShaderHDR:bDoHighDynamicRange": "0"}
    )["ini_overrides_sha256"]

    # Reject forbidden and malformed entries
    with pytest.raises(ValueError, match="not allowed"):
        normalize_ini_overrides({"General:bUseMyGamesDirectory": "1"})
    with pytest.raises(ValueError):
        normalize_ini_overrides("InvalidLineWithoutEquals")
    with pytest.raises(ValueError):
        normalize_ini_overrides({"NoSectionKey": "1"})
