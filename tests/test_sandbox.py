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
    normalize_scenario_obse_plugins,
    safe_remove_sandbox,
    snapshot_host_dirs,
    stage_retail_obse_overlay,
    stage_sandbox_data,
    verify_sandbox_config,
)
from vibqa.scenarios import resolve_scenario_obse_plugins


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
    assert "bPhysicsInterpolation=1" in vib_text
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


def test_overlay_links_carry_the_date_of_their_target(tmp_path: Path) -> None:
    """H-512: Retail reads a link's own date, so a linked .bsa must not look newer than a mod file."""
    archive_date, mod_date = 1_760_000_000, 1_766_000_000
    game_data, mod_data = tmp_path / "GameData", tmp_path / "Mod" / "Data"
    for path, date in (
        (game_data / "Oblivion - Meshes.bsa", archive_date),
        (game_data / "Textures" / "game.dds", archive_date),
        (mod_data / "Textures" / "head.dds", mod_date),
    ):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x")
        os.utime(path, (date, date))

    sb = tmp_path / "sandbox"
    sb.mkdir()
    stage_sandbox_data(sb / "Data", game_data, mod_overlays=[mod_data])

    def listed_dates(folder: Path) -> dict[str, int]:
        # The directory listing is what the 32-bit CRT's _stat reads.
        with os.scandir(folder) as it:
            return {e.name: int(e.stat(follow_symlinks=False).st_mtime) for e in it if e.is_file()}

    assert listed_dates(sb / "Data") == {"Oblivion - Meshes.bsa": archive_date}
    assert listed_dates(sb / "Data" / "Textures") == {"game.dds": archive_date, "head.dds": mod_date}
    assert int((game_data / "Oblivion - Meshes.bsa").stat().st_mtime) == archive_date
    assert int((mod_data / "Textures" / "head.dds").stat().st_mtime) == mod_date

    safe_remove_sandbox(sb)
    assert (game_data / "Oblivion - Meshes.bsa").is_file()
    assert (mod_data / "Textures" / "head.dds").is_file()


def test_scenario_obse_plugins_isolation_and_fingerprint(tmp_path: Path) -> None:
    cfg_dir = DEFAULT_REPO_ROOT / "sandbox_config"
    assert normalize_scenario_obse_plugins(None) == []
    assert normalize_scenario_obse_plugins([]) == []
    assert normalize_scenario_obse_plugins(["Blockhead.dll", "blockhead.dll", "SkyBSA.dll"]) == [
        "Blockhead.dll",
        "SkyBSA.dll",
    ]
    for bad in ("../Blockhead.dll", "sub/Blockhead.dll", "sub\\Blockhead.dll", "Blockhead.esp", ".dll"):
        with pytest.raises(ValueError):
            normalize_scenario_obse_plugins([bad])

    fp_base = compute_retail_oracle_fingerprint(cfg_dir)
    assert "obse_plugins" not in fp_base
    assert compute_retail_oracle_fingerprint(cfg_dir, obse_plugins=[]) == fp_base
    fp_blkd = compute_retail_oracle_fingerprint(cfg_dir, obse_plugins=["Blockhead.dll"])
    assert fp_blkd["obse_plugins"] == ["blockhead.dll"]
    assert {k: v for k, v in fp_blkd.items() if k != "obse_plugins"} == fp_base

    # Verify stage_retail_obse_overlay + stage_sandbox_data never writes into game_data or mod_overlay
    game_data = tmp_path / "GameData"
    game_data.mkdir()
    (game_data / "Oblivion.esm").write_text("master", encoding="utf-8")

    mod_data = tmp_path / "ModOverlay" / "Data"
    (mod_data / "Textures" / "Characters").mkdir(parents=True)
    (mod_data / "Oblivion_Character_Overhaul.esp").write_text("esp", encoding="utf-8")
    (mod_data / "Textures" / "Characters" / "head.dds").write_text("dds", encoding="utf-8")

    retail_obse = tmp_path / "obse_retail"
    (retail_obse / "Plugins").mkdir(parents=True)
    (retail_obse / "obse_1_2_416.dll").write_bytes(b"MZ_OBSE")
    (retail_obse / "Plugins" / "Blockhead.dll").write_bytes(b"MZ_BLKD")
    (retail_obse / "Plugins" / "Blockhead.ini").write_text("[HeadOverride]\n", encoding="utf-8")

    sb = tmp_path / "retail_sandbox"
    obse_ov = stage_retail_obse_overlay(sb, retail_obse, ["Blockhead.dll"])
    assert obse_ov is not None
    assert (sb / "obse_1_2_416.dll").read_bytes() == b"MZ_OBSE"

    stage_sandbox_data(sb / "Data", game_data, mod_overlays=[mod_data, obse_ov])
    assert (sb / "Data" / "Oblivion.esm").is_file()
    assert (sb / "Data" / "Oblivion_Character_Overhaul.esp").is_file()
    assert (sb / "Data" / "OBSE" / "Plugins" / "Blockhead.dll").read_bytes() == b"MZ_BLKD"
    assert (sb / "Data" / "OBSE" / "Plugins" / "Blockhead.ini").is_file()

    #Neither game_data nor mod_data acquired an OBSE directory
    assert not (game_data / "OBSE").exists()
    assert not (mod_data / "OBSE").exists()

    # Safe sandbox teardown leaves game_data and mod_data intact
    safe_remove_sandbox(sb)
    assert not sb.exists()
    assert (game_data / "Oblivion.esm").is_file()
    assert (mod_data / "Oblivion_Character_Overhaul.esp").is_file()

    # Verify index.json resolution helper
    sc_dir = tmp_path / "scenarios"
    sc_dir.mkdir()
    (sc_dir / "index.json").write_text(
        '{"scenarios": [{"name": "s_ocov2_test", "obse_plugins": ["Blockhead.dll"]}]}',
        encoding="utf-8",
    )
    assert resolve_scenario_obse_plugins(sc_dir, "s_ocov2_test") == ["Blockhead.dll"]
    assert resolve_scenario_obse_plugins(sc_dir, "s_unknown") == []


def test_writable_overlay_dirs_are_not_single_source_junctions(tmp_path: Path) -> None:
    """Runtime-writable Data/OBSE/Plugins and Data/ConScribe Logs must not be junctions to mod packages."""
    game_data = tmp_path / "GameData"
    game_data.mkdir()
    (game_data / "Oblivion.esm").write_text("master", encoding="utf-8")

    mod_data = tmp_path / "MenuQueMod" / "Data"
    (mod_data / "OBSE" / "Plugins" / "MenuQue").mkdir(parents=True)
    (mod_data / "OBSE" / "Plugins" / "MenuQue" / "Settings.ini").write_text("ok=1", encoding="utf-8")
    (mod_data / "ConScribe Logs" / "Per-Mod").mkdir(parents=True)

    sb = tmp_path / "vib_sandbox"
    stage_sandbox_data(sb / "Data", game_data, mod_overlays=[mod_data])

    # Runtime writes to Data/OBSE/Plugins/ConScribe.ini and Data/ConScribe Logs must stay in sb
    (sb / "Data" / "OBSE" / "Plugins" / "ConScribe.ini").write_text("[General]\n", encoding="utf-8")
    (sb / "Data" / "ConScribe Logs" / "Static Log.log").write_text("hello\n", encoding="utf-8")

    assert not (mod_data / "OBSE" / "Plugins" / "ConScribe.ini").exists()
    assert not (mod_data / "ConScribe Logs" / "Static Log.log").exists()
    assert (sb / "Data" / "OBSE" / "Plugins" / "MenuQue" / "Settings.ini").is_file()

    safe_remove_sandbox(sb)
    assert not sb.exists()
    assert (mod_data / "OBSE" / "Plugins" / "MenuQue" / "Settings.ini").is_file()

    # Modless scenarios must also isolate runtime Data/OBSE and Data/ConScribe Logs writes from game_data
    sb_modless = tmp_path / "vib_sandbox_modless"
    stage_sandbox_data(sb_modless / "Data", game_data)
    (sb_modless / "Data" / "OBSE" / "Plugins").mkdir(parents=True, exist_ok=True)
    (sb_modless / "Data" / "ConScribe Logs").mkdir(parents=True, exist_ok=True)
    (sb_modless / "Data" / "OBSE" / "Plugins" / "ConScribe.ini").write_text("[General]\n", encoding="utf-8")
    (sb_modless / "Data" / "ConScribe Logs" / "Static Log.log").write_text("hello\n", encoding="utf-8")
    assert not (game_data / "OBSE").exists()
    assert not (game_data / "ConScribe Logs").exists()
    safe_remove_sandbox(sb_modless)
    assert not sb_modless.exists()
    assert (game_data / "Oblivion.esm").is_file()
