"""Unit tests for vibqa.compare.coverage_audit matrix and macro hotspot scanner."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from vibqa.compare.coverage_audit import format_coverage_audit_report, run_coverage_audit
from vibqa.config import DEFAULT_REPO_ROOT


def _write_file(root: Path, rel: str, content: str) -> Path:
    path = root / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def test_coverage_audit_synthetic_matrix(tmp_path: Path) -> None:
    sc_dir = tmp_path / "scenarios"
    src_dir = tmp_path / "viblivion_src"

    _write_file(
        sc_dir,
        "index.json",
        json.dumps(
            {
                "scenarios": [
                    {
                        "name": "s_demo",
                        "subsystem": "Rendering & Debug",
                        "intent": "Demo clear weather and ClassMenu / Wait",
                        "status": "confirmed",
                    }
                ]
            }
        ),
    )
    _write_file(
        sc_dir,
        "scripts/s_demo.txt",
        "\n".join(
            [
                "# Demo script",
                "428 mouse_move 118 -101",
                "800 key_down 0x29",
                "810 text tgm",
                "820 text coc WeyeExterior",
                "830 text fw 00038EEE 1",
                "840 text set gamehour to 12",
                "850 text player.GetAV Health",
                "860 text ShowClassMenu",
                "870 key_down 0x14",
                "880 text sw 00038ef2 1",
            ]
        ),
    )

    _write_file(
        src_dir,
        "Oblivion/Interface/Interface.h",
        """\
class Interface {
    enum enumMenus {
        eNoMenu = 0,
        eConsoleMenu = 3,
        eClassMenu = 1030,
        eCreditsMenu = 1047,
        eMainMenu = 1044,
        eSleepWaitMenu = 1012,
    };
};
""",
    )
    _write_file(
        src_dir,
        "Oblivion/Interface/MenuManager.cpp",
        """\
Menu* MenuManager::CreateMenuByClass(SInt32 id) {
    switch (id) {
    case 1030: return new ClassMenu;
    case 1047: return new CreditsMenu;
    case 1044: return new MainMenu;
    case 1012: return new SleepWaitMenu;
    default: return 0;
    }
}
""",
    )
    _write_file(
        src_dir,
        "TESShared/TESScriptFunctions.cpp",
        """\
SCRIPT_FUNCTION scriptFunctions[4] = {
    { "GetActorValue", "GetAV", 0x100E, "", true, 0, 1, 0, 0, 0, 0, false, false },
    { "ForceWeather", "fw", 0x1100, "", false, 0, 2, 0, 0, 0, 0, false, false },
    { "UnusedFunction1", "", 0x1101, "", false, 0, 0, 0, 0, 0, 0, false, false },
    { "UnexercisedFunc", "", 0x1102, "", false, 0, 0, 0, 0, 0, 0, false, false },
};
SCRIPT_FUNCTION scriptConsole[4] = {
    { "CenterOnCell", "COC", 0x011B, "", false, 0, 1, 0, 0, 0, 0, false, false },
    { "ToggleGodMode", "TGM", 0x0132, "", false, 0, 0, 0, 0, 0, 0, false, false },
    { "SetWeather", "sw", 0x0150, "", false, 0, 2, 0, 0, 0, 0, false, false },
    { "ShowClassMenu", "", 0x0160, "", false, 0, 0, 0, 0, 0, 0, false, false },
    { "UnusedConsoleCmd", "", 0x0170, "", false, 0, 0, 0, 0, 0, 0, false, false },
};
""",
    )
    _write_file(
        src_dir,
        "OBSE/CommandTable.cpp",
        """\
void CommandTable::Init() {
    ADD_CMD(GetOBSEVersion);
    g_scriptCommands.Add(&kCommandInfo_SetActiveSpell);
}
""",
    )
    # High-macro files: covered vs uncovered
    _write_file(
        src_dir,
        "TESShared/Renderer.cpp",
        "\n".join(
            ["// TES4_PTR64"] * 5
            + ["#ifdef TES4_PTR64\n#endif"] * 3
            + ["#ifdef TES4_FPS_UNLOCK\n#endif"] * 2
        ),
    )
    _write_file(
        src_dir,
        "Oblivion/Misc/MoviePlayer.cpp",
        "\n".join(["#ifdef TES4_PTR64\n#endif"] * 7),
    )
    _write_file(
        src_dir,
        "Oblivion/Audio/AudioManager.cpp",
        "\n".join(["#ifdef TES4_PTR64\n#endif"] * 3 + ["#ifdef TES4_FPS_UNLOCK\n#endif"] * 9),
    )
    _write_file(
        src_dir,
        "Oblivion/Interface/Menus/CreditsMenu.cpp",
        "\n".join(["#ifdef TES4_PTR64\n#endif"] * 4),
    )

    rep = run_coverage_audit(sc_dir, src_dir, top_n=10)
    assert rep["scenarios_count"] == 1
    assert rep["confirmed_scenarios_count"] == 1

    # Menus
    menus = rep["menus"]
    cov_menu_names = {m["name"] for m in menus["covered"]}
    uncov_menu_names = {m["name"] for m in menus["uncovered"]}
    assert {"ClassMenu", "ConsoleMenu", "MainMenu", "SleepWaitMenu"} <= cov_menu_names
    assert "CreditsMenu" in uncov_menu_names
    assert "ShowClassMenu" in {x["name"] for x in menus["menu_commands"]["covered"]}

    # Commands (short alias resolution + UnusedFunction exclusion)
    cmds = rep["commands"]
    assert cmds["console"]["total"] == 5
    assert cmds["console"]["covered_count"] == 4
    assert [u["name"] for u in cmds["console"]["uncovered"]] == ["UnusedConsoleCmd"]
    assert cmds["obscript"]["total"] == 3  # UnusedFunction1 excluded
    assert cmds["obscript"]["covered_count"] == 2
    assert [u["name"] for u in cmds["obscript"]["uncovered"]] == ["UnexercisedFunc"]
    assert cmds["obse"]["total"] == 2
    assert cmds["obse"]["covered_count"] == 0

    # Weather & Time
    wt = rep["weather_and_time"]
    w_cov_ids = {w["form_id"] for w in wt["weather"]["covered"]}
    assert w_cov_ids == {"00038EEE", "00038EF2"}
    w_uncov_ids = {w["form_id"] for w in wt["weather"]["uncovered"]}
    assert "00038EF0" in w_uncov_ids  # Cloudy
    assert "00038EED" in w_uncov_ids  # Snow

    t_cov_states = {t["state"] for t in wt["time_states"]["covered"]}
    assert "Noon / Midday (12:00-13:59)" in t_cov_states
    assert "Time Progression (Wait / TimeScale)" in t_cov_states
    t_uncov_states = {t["state"] for t in wt["time_states"]["uncovered"]}
    assert "Dawn (05:00-07:59)" in t_uncov_states
    assert "Night (21:00-04:59)" in t_uncov_states

    # Macro hotspots
    mh = rep["macro_hotspots"]
    assert mh["available"] is True
    assert mh["total_ptr64_macros"] == 8 + 7 + 3 + 4
    assert mh["total_fps_unlock_macros"] == 2 + 9
    uncov_ptr64_files = [item["file"] for item in mh["top_uncovered_ptr64"]]
    assert uncov_ptr64_files == [
        "Oblivion/Misc/MoviePlayer.cpp",
        "Oblivion/Interface/Menus/CreditsMenu.cpp",
        "Oblivion/Audio/AudioManager.cpp",
    ]
    uncov_fps_files = [item["file"] for item in mh["top_uncovered_fps_unlock"]]
    assert uncov_fps_files == ["Oblivion/Audio/AudioManager.cpp"]
    # Renderer.cpp is covered so it must NOT appear in uncovered lists
    assert "TESShared/Renderer.cpp" not in uncov_ptr64_files
    assert "TESShared/Renderer.cpp" in [item["file"] for item in mh["top_all_macro_files"]]

    text_report = format_coverage_audit_report(rep)
    assert "vibqa coverage-audit" in text_report
    assert "Oblivion/Audio/AudioManager.cpp" in text_report


def test_coverage_audit_handles_missing_dirs(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Scenarios directory"):
        run_coverage_audit(tmp_path / "missing_scenarios", tmp_path / "missing_src")

    sc_dir = tmp_path / "scenarios"
    _write_file(sc_dir, "index.json", json.dumps({"scenarios": []}))
    (sc_dir / "scripts").mkdir()

    rep = run_coverage_audit(sc_dir, tmp_path / "missing_src")
    assert rep["scenarios_count"] == 0
    assert rep["menus"]["total"] > 30
    assert rep["macro_hotspots"]["available"] is False


def test_coverage_audit_real_repos_read_only() -> None:
    sc_dir = DEFAULT_REPO_ROOT / "scenarios"
    src_dir = DEFAULT_REPO_ROOT.parent / "viblivion" / "src"
    if not sc_dir.is_dir() or not src_dir.is_dir():
        pytest.skip("Real viblivion-qa/scenarios or viblivion/src not present")

    rep = run_coverage_audit(sc_dir, src_dir, top_n=15)
    assert rep["scenarios_count"] >= 50
    assert rep["menus"]["total"] >= 45
    assert rep["menus"]["covered_count"] >= 30
    assert rep["commands"]["console"]["total"] >= 250
    assert rep["commands"]["obscript"]["total"] >= 350
    assert rep["macro_hotspots"]["available"] is True
    assert rep["macro_hotspots"]["total_ptr64_macros"] >= 300
    assert rep["macro_hotspots"]["total_fps_unlock_macros"] >= 100
    uncov_combined = {item["file"] for item in rep["macro_hotspots"]["top_uncovered_combined"]}
    assert "Oblivion/Audio/AudioManager.cpp" in uncov_combined
    assert "Oblivion/Misc/MoviePlayer.cpp" in uncov_combined
