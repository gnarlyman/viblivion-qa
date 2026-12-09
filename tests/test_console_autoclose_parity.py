"""H-168: the Retail and viblivion inputs drop the same post-teleport console close keys."""

from __future__ import annotations

from pathlib import Path

from vibqa.runners.console_autoclose import (
    CONSOLE_AUTOCLOSE_RULE,
    console_autoclose_rule_for_script,
    redundant_autoclose_keys,
    strip_redundant_autoclose_keys,
)
from vibqa.runners.retail_oracle import build_retail_input_with_saves, capture_inputs_fingerprint
from vibqa.runners.viblivion_runner import extract_shim_script_from_retail_script

# A same-cell moveto (Retail reopened its console on the trailing key, H-157) and a coc whose
# trailing key Retail's loading screen swallowed.
MOVETO_SCRIPT = """# shot: a @1800
1000 key_down 0x29
1004 key_up 0x29
1030 text player.moveto 000C536B 390 -390 0
1100 key_down 0x1C
1103 key_up 0x1C
1121 key_down 0x29
1125 key_up 0x29
1300 key_down 0x29
1304 key_up 0x29
1330 text tgm
1360 key_down 0x1C
1363 key_up 0x1C
1380 key_down 0x29
1384 key_up 0x29
"""

COC_SCRIPT = """1000 key_down 0x29
1004 key_up 0x29
1030 text coc WeyeExterior
1060 key_down 0x1C
1063 key_up 0x1C
1082 key_down 0x29
1086 key_up 0x29
1500 key_down 0x11
1510 key_up 0x11
"""


def _key_lines(text: str) -> list[str]:
    return [ln for ln in text.splitlines() if ln and not ln.startswith("#")]


def test_strip_removes_only_the_trailing_close_key() -> None:
    out = strip_redundant_autoclose_keys(MOVETO_SCRIPT)
    assert "1121 key_down 0x29" not in out and "1125 key_up 0x29" not in out
    # The next block's open and close, the comment and every other line stay.
    for kept in ("# shot: a @1800", "1000 key_down 0x29", "1300 key_down 0x29", "1380 key_down 0x29"):
        assert kept in out
    assert len(_key_lines(out)) == len(_key_lines(MOVETO_SCRIPT)) - 2
    assert redundant_autoclose_keys(MOVETO_SCRIPT) == [(1121, "player.moveto 000C536B 390 -390 0")]


def test_key_that_opens_the_next_block_is_kept() -> None:
    # The 0x29 after the teleport is followed by text: it opens the console again, so it stays.
    script = """1000 key_down 0x29
1004 key_up 0x29
1030 text player.moveto 000C536B 0 0 0
1100 key_down 0x1C
1103 key_up 0x1C
1160 key_down 0x29
1164 key_up 0x29
1190 text fw 00038EEE 1
1230 key_down 0x1C
1233 key_up 0x1C
1250 key_down 0x29
1254 key_up 0x29
"""
    assert strip_redundant_autoclose_keys(script) == script
    assert console_autoclose_rule_for_script(script) is None


def test_pre_world_events_are_left_alone() -> None:
    # The shim never replays events before frame 701, so the Retail input keeps them too.
    script = MOVETO_SCRIPT.replace("1000 ", "600 ").replace("1004 ", "604 ").replace("1030 ", "630 ")
    script = script.replace("1100 ", "650 ").replace("1103 ", "653 ").replace("1121 ", "671 ")
    script = script.replace("1125 ", "675 ")
    assert "671 key_down 0x29" in strip_redundant_autoclose_keys(script)


def _shim_keys(script: str) -> list[tuple[int, str, str]]:
    shim = extract_shim_script_from_retail_script(script, world_anchor_frame=750)
    out = []
    for ln in _key_lines(shim):
        parts = ln.split(None, 2)
        out.append((int(parts[0]) + 750, parts[1], parts[2] if len(parts) > 2 else ""))
    return out


def test_retail_input_and_shim_input_get_the_same_events() -> None:
    for script in (MOVETO_SCRIPT, COC_SCRIPT):
        retail_txt, _exit, _f, _k = build_retail_input_with_saves(
            script, exit_frame=2000, shot_frames=[], save_checkpoints=[]
        )
        retail = []
        for ln in _key_lines(retail_txt):
            parts = ln.split(None, 2)
            retail.append((int(parts[0]), parts[1].lower(), parts[2] if len(parts) > 2 else ""))
        assert retail == _shim_keys(script)


def test_retail_input_with_saves_strips_before_adding_the_save_block() -> None:
    retail_txt, _exit, cp_frames, _k = build_retail_input_with_saves(
        MOVETO_SCRIPT,
        exit_frame=2000,
        shot_frames=[1800],
        save_checkpoints=[{"name": "qa_end", "frame": None, "kind": "end"}],
    )
    assert "1121 key_down 0x29" not in retail_txt
    base = int(cp_frames["qa_end"])
    # The save block keeps its own open and close keys.
    assert f"{base} key_down 0x29" in retail_txt
    assert "text save qa_end" in retail_txt
    legacy_txt, *_ = build_retail_input_with_saves(
        MOVETO_SCRIPT,
        exit_frame=2000,
        shot_frames=[1800],
        save_checkpoints=[{"name": "qa_end", "frame": None, "kind": "end"}],
        strip_autoclose_keys=False,
    )
    assert "1121 key_down 0x29" in legacy_txt


def test_rule_recorded_for_moveto_not_for_cell_change() -> None:
    assert console_autoclose_rule_for_script(MOVETO_SCRIPT) == CONSOLE_AUTOCLOSE_RULE
    # Retail's loading screen swallowed the key after a coc: goldens captured with it stay current.
    assert redundant_autoclose_keys(COC_SCRIPT) == [(1082, "coc WeyeExterior")]
    assert console_autoclose_rule_for_script(COC_SCRIPT) is None
    assert console_autoclose_rule_for_script(strip_redundant_autoclose_keys(MOVETO_SCRIPT)) is None


class _Cfg:
    def __init__(self, root: Path) -> None:
        self.scenarios_dir = root / "scenarios"
        self.standins_dir = root / "standins"
        self.retail_frame_ms = 16


def _fingerprint(tmp_path: Path, name: str, script: str) -> dict:
    cfg = _Cfg(tmp_path)
    (cfg.scenarios_dir / "scripts").mkdir(parents=True, exist_ok=True)
    (cfg.scenarios_dir / "scripts" / f"{name}.txt").write_text(script, encoding="utf-8")
    (cfg.scenarios_dir / "index.json").write_text('{"scenarios": []}', encoding="utf-8")
    return capture_inputs_fingerprint(cfg, name)  # type: ignore[arg-type]


def test_capture_fingerprint_records_rule_only_for_changed_scripts(tmp_path: Path) -> None:
    assert _fingerprint(tmp_path, "s_moveto", MOVETO_SCRIPT).get("console_autoclose_rule") == 1
    assert "console_autoclose_rule" not in _fingerprint(tmp_path, "s_coc", COC_SCRIPT)
