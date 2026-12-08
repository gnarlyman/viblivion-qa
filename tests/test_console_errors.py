"""H-136: failed console references are found in a run's console log and surfaced."""

from __future__ import annotations

from pathlib import Path

from vibqa.console_errors import (
    console_error_fields,
    ref_error_count,
    ref_error_warning,
    scan_console_text,
    scan_run_dir,
    scan_runs,
    split_console_entries,
)
from vibqa.db import Database

# Excerpt of V#4353's Harness.log (s_actor_script_cmds, H-131: the Bandit was ff000900, not ff0008ff).
INVALID_REF = (
    "Syntax error.  Invalid reference 'ff0008ff' "
    "(only object references and reference variables are allowed in this context)."
)
BAD_LOG = f"""\
100.216 main menu up
104.733 con: set global >> 12.00
105.783 screenshot HarnessShot_3.75.png
117.786 con: Unknown reference object for function 'SetRestrained'.  Execution of script '' stopped.
118.853 con: Script 'SysWindowCompileAndRun', line 1:
{INVALID_REF}
119.953 con: Script 'SysWindowCompileAndRun', line 1:
{INVALID_REF}
125.620 con: Bandit sees oiaehjwdoiha at 2
230.022 con: Script 'SysWindowCompileAndRun', line 1:
Form Type "0" not found for parameter Form Type.
Compiled script not saved!
231.022 con: GetCombatTarget >> (00000000)
"""

OTHER_FORMS = """\
1.0 con: Script 'SysWindowCompileAndRun', line 1:
Item 'FF0008FE' not found for parameter ObjectReferenceID.
Compiled script not saved!
2.0 con: Script 'SysWindowCompileAndRun', line 1:
Invalid object reference 'FF000910' for parameter ObjectReferenceID.
Compiled script not saved!
3.0 con: Script 'SysWindowCompileAndRun', line 1:
Script command "00066A0E.moveto" not found.
4.0 con: Script 'SysWindowCompileAndRun', line 0:
Unknown referenced object 'AelwinMerowaldRef'.
5.0 con: Script 'SysWindowCompileAndRun', line 1:
Script command "tiasia" not found.
6.0 con: Script 'SysWindowCompileAndRun', line 1:
Item 'Acrobat' not found for parameter Class.
Compiled script not saved!
"""


def test_entries_join_continuation_lines_and_skip_non_console() -> None:
    entries = split_console_entries(BAD_LOG)
    assert entries[0] == "104.733 con: set global >> 12.00"
    assert all("screenshot" not in e and "main menu" not in e for e in entries)
    assert entries[2].startswith("118.853 con: Script 'SysWindowCompileAndRun', line 1: | Syntax error.")
    assert entries[-2].endswith("| Compiled script not saved!")


def test_bad_run_counts_ref_errors_and_other_script_errors() -> None:
    scan = scan_console_text(BAD_LOG)
    assert scan["ref_error_count"] == 3
    assert scan["ref_error_kinds"] == {"unknown_reference_object": 1, "invalid_reference": 2}
    assert scan["refs"] == ["ff0008ff"]
    assert scan["dynamic_refs"] == ["ff0008ff"]
    # The Form Type error is a script error, not a failed reference.
    assert scan["script_error_count"] == 1
    assert "Form Type" in scan["script_errors"][0]


def test_every_reference_failure_form_is_recognised() -> None:
    scan = scan_console_text(OTHER_FORMS)
    assert scan["ref_error_count"] == 4
    assert scan["refs"] == ["FF0008FE", "FF000910", "00066A0E", "AelwinMerowaldRef"]
    assert scan["dynamic_refs"] == ["FF0008FE", "FF000910"]
    # A garbled command name and a bad Class item are script errors only.
    assert scan["script_error_count"] == 2


def test_clean_log_has_no_warning() -> None:
    scan = scan_console_text("1.0 con: GetStage >> 0.00\n2.0 con: Spell 'X' not found in player\n")
    assert scan["ref_error_count"] == 0
    assert ref_error_warning(scan) == ""


def test_run_dir_scan_and_summary_fields(tmp_path: Path) -> None:
    (tmp_path / "Harness.log").write_text(BAD_LOG, encoding="utf-8")
    fields = console_error_fields(tmp_path)
    scan = fields["console_errors"]
    assert scan["scanned"] is True and scan["sources"] == ["Harness.log"]
    warn = fields["ref_error_warning"]
    assert warn.startswith("H-136: 3 failed console reference(s) (ff0008ff); first: Unknown reference object")
    assert ref_error_count({"console_errors": scan}) == 3


def test_retail_dir_without_console_log_is_not_scanned(tmp_path: Path) -> None:
    (tmp_path / "state.log").write_text("ST frame=1\n", encoding="utf-8")
    scan = scan_run_dir(tmp_path)
    assert scan["scanned"] is False and scan["sources"] == []
    assert ref_error_count({"console_errors": scan}) is None
    assert ref_error_count({}) is None
    assert console_error_fields(None)["ref_error_warning"] == ""


def _db(tmp_path: Path) -> Database:
    db = Database(tmp_path / "db.sqlite")
    db.init_schema()
    db.sync_scenarios_from_index([{"name": "s_a", "subsystem": "x", "exit_frame": 100, "shot_frames": [50]}])
    return db


def test_comparison_entries_carry_ref_errors_per_side(tmp_path: Path) -> None:
    db = _db(tmp_path)
    r = db.create_run(build_id=None, engine_kind="retail", scenario_name="s_a")
    db.finish_run(r, status="ok", frames_run=100, summary=console_error_fields(tmp_path / "none"))
    vdir = tmp_path / "vib"
    vdir.mkdir()
    (vdir / "Harness.log").write_text(BAD_LOG, encoding="utf-8")
    v = db.create_run(build_id=None, engine_kind="viblivion", scenario_name="s_a")
    db.finish_run(v, status="ok", frames_run=100, summary=console_error_fields(vdir))
    entries = db.list_comparisons(limit=10)["comparisons"]
    assert len(entries) == 1
    assert entries[0]["ref_errors"] == {"retail": None, "viblivion": 3}


def test_backfill_merges_summary_and_skips_running_runs(tmp_path: Path) -> None:
    db = _db(tmp_path)
    vdir = tmp_path / "vib"
    vdir.mkdir()
    (vdir / "Harness.log").write_text(BAD_LOG, encoding="utf-8")
    done = db.create_run(build_id=None, engine_kind="viblivion", scenario_name="s_a")
    db.finish_run(done, status="ok", frames_run=100, summary={"keep": 1}, artifact_dir=str(vdir))
    running = db.create_run(build_id=None, engine_kind="viblivion", scenario_name="s_a")
    db.update_run_progress(running, frames_run=5, world_entered_frame=None, summary={"fps": 1})
    runs = db.list_runs(limit=10)
    res = scan_runs(runs)
    assert [a["run_id"] for a in res["affected_runs"]] == [done]
    agg = res["per_scenario_engine"][0]
    assert (agg["runs"], agg["scanned"], agg["affected"]) == (1, 1, 1)
    for run in runs:
        scan = run.get("_console_scan")
        if scan is not None:
            assert db.merge_run_summary(int(run["id"]), {"console_errors": scan})
    assert db.merge_run_summary(running, {"console_errors": {}}) is False
    summary = db.get_run(done)["summary"]
    assert summary["keep"] == 1 and summary["console_errors"]["ref_error_count"] == 3
    assert "console_errors" not in db.get_run(running)["summary"]
