"""Scenario-level shared `ini_overrides` in scenarios/index.json (Retail and Viblivion)."""

from __future__ import annotations

import json
from pathlib import Path

from vibqa.sandbox import (
    filter_retail_ini_overrides,
    ini_overrides_dict,
    write_obse_ini_overrides,
)
from vibqa.scenarios import (
    effective_ini_overrides,
    resolve_scenario_ini_overrides,
    resolve_scenario_obse_ini_overrides,
)


def _index(tmp_path: Path) -> Path:
    (tmp_path / "index.json").write_text(
        json.dumps(
            {
                "scenarios": [
                    {
                        "name": "s_ui",
                        "ini_overrides": [
                            "Display:iSize W=1280",
                            "Display:iSize H=720",
                            "Fonts:SFontFile_1=Data\\\\Fonts\\\\Kingthings_Regular.fnt",
                            "Display:iRHIWorkerThreads=0",
                        ],
                    },
                    {
                        "name": "s_uncapper",
                        "obse_ini_overrides": [
                            "Extensions:bBuiltinUncapper=1",
                            "Compiler:bWarningUnquotedString=0",
                        ],
                    },
                    {"name": "s_plain"},
                ]
            }
        ),
        encoding="utf-8",
    )
    return tmp_path


def test_scenario_ini_overrides_resolve_shared_keys(tmp_path: Path) -> None:
    d = _index(tmp_path)
    got = ini_overrides_dict(resolve_scenario_ini_overrides(d, "s_ui"))
    assert got["Display:iSize W"] == "1280"
    assert got["Display:iSize H"] == "720"
    assert got["Fonts:SFontFile_1"].endswith("Kingthings_Regular.fnt")
    assert resolve_scenario_ini_overrides(d, "s_plain") == []
    assert resolve_scenario_ini_overrides(d, "missing") == []


def test_effective_ini_overrides_user_wins_and_retail_filter(tmp_path: Path) -> None:
    d = _index(tmp_path)
    eff = effective_ini_overrides(d, "s_ui", ["Display:iSize W=1920", "Display:iSize H=1080"])
    assert ini_overrides_dict(eff)["Display:iSize W"] == "1920"
    assert ini_overrides_dict(eff)["Display:iSize H"] == "1080"
    retail = ini_overrides_dict(filter_retail_ini_overrides(eff))
    assert "Fonts:SFontFile_1" in retail  # shared: Retail sees it too
    assert "Display:iRHIWorkerThreads" not in retail  # Viblivion-only key stripped for Retail
    assert effective_ini_overrides(d, "s_plain", None) == []
    assert ini_overrides_dict(effective_ini_overrides(d, "s_plain", ["Display:iSize W=800"])) == {
        "Display:iSize W": "800"
    }


def test_obse_ini_overrides_resolve_and_write_safely(tmp_path: Path) -> None:
    d = _index(tmp_path)
    ov = resolve_scenario_obse_ini_overrides(d, "s_uncapper")
    assert ini_overrides_dict(ov) == {
        "Extensions:bBuiltinUncapper": "1",
        "Compiler:bWarningUnquotedString": "0",
    }
    assert resolve_scenario_obse_ini_overrides(d, "s_plain") == []

    # Writing with no overrides creates nothing.
    sandbox_data = tmp_path / "sandbox" / "Data"
    sandbox_data.mkdir(parents=True)
    assert write_obse_ini_overrides(sandbox_data, []) is None
    assert not (sandbox_data / "OBSE").exists()

    # Merging into an existing hardlinked/copied obse.ini never mutates the mod store source.
    mod_obse = tmp_path / "mod_store" / "obse.ini"
    mod_obse.parent.mkdir(parents=True)
    mod_obse.write_text("[Extensions]\nbBuiltinUncapper=0\nbKeepMe=1\n", encoding="latin-1")
    (sandbox_data / "OBSE").mkdir(parents=True)
    dst_ini = sandbox_data / "OBSE" / "obse.ini"
    dst_ini.hardlink_to(mod_obse)

    written = write_obse_ini_overrides(sandbox_data, ov)
    assert written == dst_ini
    text = dst_ini.read_text(encoding="latin-1")
    assert "bBuiltinUncapper=1" in text
    assert "bKeepMe=1" in text
    assert "[Compiler]" in text and "bWarningUnquotedString=0" in text
    # Original mod store file stays untouched!
    assert mod_obse.read_text(encoding="latin-1") == "[Extensions]\nbBuiltinUncapper=0\nbKeepMe=1\n"
