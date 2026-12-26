"""Scenario-level shared `ini_overrides` in scenarios/index.json (Retail and Viblivion)."""

from __future__ import annotations

import json
from pathlib import Path

from vibqa.sandbox import filter_retail_ini_overrides, ini_overrides_dict
from vibqa.scenarios import effective_ini_overrides, resolve_scenario_ini_overrides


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
