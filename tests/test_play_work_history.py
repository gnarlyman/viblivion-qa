import json
from dataclasses import replace
from types import SimpleNamespace

import pytest

from vibqa.play import advancement, opportunities, quest_log, work_history

_QUEST = quest_log.Quest("A Rat Problem", ((10, "Speak to the client."), (20, "Hunt."), (30, "Paid.")))
_CATALOG = {1: _QUEST, 2: quest_log.Quest("Other", ((5, "Another job."),))}


def _point(i, stage, *, done=False, rank=10):
    entries = ((1, stage, stage // 10 - 1),) if stage else ()
    skills = dict.fromkeys(advancement.SKILL_NAMES, 10)
    skills["Block"] = rank
    return work_history.Point(
        f"save{i}", str(i) * 64, 10 * i, quest_log.SavedJournal(entries, 2),
        {_QUEST.title} if done else set(), dict(level=2, class_id="C", skills=skills), 7 * i,
    )


def test_consecutive_changes_describe_whole_intervals_and_only_count_witnessed_completion():
    points = [_point(1, 0), _point(2, 10), _point(3, 10), _point(4, 30, rank=12)]
    points[0].journal = replace(points[0].journal, script_only=frozenset({1}))
    record, = work_history.intervals(points, _CATALOG)
    assert not record["already_in_log"] and not record["completion_seen"]
    assert record["decisions"] == 30 and record["net_gold"] == 21
    assert record["ranks"] == {"Block": 2}
    # Final saves with no journal change cannot inflate the measurement.
    assert work_history.intervals([*points, _point(5, 30, done=True)], _CATALOG) == [record]
    record, = work_history.intervals([_point(1, 20), _point(4, 30, done=True)], _CATALOG)
    assert record["already_in_log"] and record["completion_seen"]


def test_first_unchanged_save_can_confirm_a_delayed_completion_without_extending_the_job():
    start, end = _point(1, 20), _point(2, 30)
    confirmation = replace(_point(3, 30, done=True), gold=end.gold)
    row, = work_history.intervals([start, end, confirmation], _CATALOG)
    assert row["end_node"] == end.node and row["decisions"] == 10
    assert row["completion_seen"] and row["confirmation_node"] == confirmation.node
    assert row["confirmation_sha256"] == confirmation.digest
    for bad in (
        replace(confirmation, completed={"Other"}), replace(confirmation, completed={"Other", _QUEST.title}),
        replace(confirmation, journal=_point(4, 10).journal, completed={"Other"}),
        replace(confirmation, stats=_point(3, 30, rank=11).stats),
    ):
        first, = work_history.intervals([start, end, bad], _CATALOG)
        assert not first["completion_seen"] and "confirmation_node" not in first


def test_other_changes_break_instead_of_extending_or_averaging_spans():
    extra = _point(3, 10)
    extra.journal = quest_log.SavedJournal(((2, 5, 0), (1, 10, 0)), 1)
    end = _point(5, 20)
    end.journal = quest_log.SavedJournal(((2, 5, 0), (1, 20, 1)), 1)
    rows = work_history.intervals([_point(1, 0), _point(2, 10), extra, end], _CATALOG)
    assert [(r["title"], r["decisions"]) for r in rows] == [
        (_QUEST.title, 10), ("Other", 10), (_QUEST.title, 20),
    ]
    assert not work_history.intervals([_point(1, 0), extra], _CATALOG)


@pytest.mark.parametrize("fault", ["ordinal", "duplicate", "no_time", "new_level", "rank_drop", "done"])
def test_unverifiable_or_incompatible_intervals_are_not_examples(fault):
    start, end = _point(1, 10, done=fault == "done"), _point(2, 20, rank=9 if fault == "rank_drop" else 11)
    catalog = dict(_CATALOG)
    if fault == "duplicate":
        catalog[2] = _QUEST
    elif fault == "ordinal":
        end.journal = replace(end.journal, entries=((1, 20, 2),))
    elif fault == "no_time":
        end.decisions = start.decisions
    elif fault == "new_level":
        end.stats["level"] = 3
    assert not work_history.intervals([start, end], catalog)


def test_only_same_build_class_and_level_are_shown_without_importing_other_branch_progress(monkeypatch):
    rows = work_history.intervals([_point(1, 10), _point(3, 30, done=True)], _CATALOG)
    monkeypatch.setattr(work_history, "_examples", lambda: [dict(rows[0], git_sha="x")])
    s = SimpleNamespace(
        build={"git_sha": "x"}, saved_stats=dict(level=2, class_id="C"), world=None,
        completed_quests=[], quest_catalog=_CATALOG, saved_journal=quest_log.SavedJournal((), 0),
    )
    result = opportunities.jobs(s, _QUEST.title)
    assert "history_check" in result
    job, = result["jobs"]
    assert job["journal"] == "not_in_saved_log" and not s.completed_quests
    example, = job["previous_save_intervals"]
    assert example["completion_seen"] and "end_node" not in example
    for changes in ({"level": 3}, {"class_id": "Z"}):
        s.saved_stats = {**dict(level=2, class_id="C"), **changes}
        assert "history_check" not in opportunities.jobs(s, _QUEST.title)
    s.saved_stats = dict(level=2, class_id="C")
    s.build["git_sha"] = "y"
    assert not work_history.examples(s, _QUEST.title)


def test_selection_balances_outcomes_independent_of_order_and_preserves_late_starts(monkeypatch):
    base, = work_history.intervals([_point(1, 0), _point(3, 30, done=True)], _CATALOG)
    base = dict(base, git_sha="x")
    rows = [base, dict(base, already_in_log=True, completion_seen=False),
            dict(base, decisions=99), dict(base, git_sha="wrong"),
            dict(base, class_id="wrong"), dict(base, level=99)]
    session = SimpleNamespace(build={"git_sha": "x"}, saved_stats=dict(level=2, class_id="C"))
    monkeypatch.setattr(work_history, "_examples", lambda: rows)
    selected = work_history.examples(session, _QUEST.title)
    assert len(selected) == 2
    assert {e["completion_seen"] for e in selected} == {False, True}
    assert next(e for e in selected if not e["completion_seen"])["already_in_log"]
    rows.reverse()
    assert work_history.examples(session, _QUEST.title) == selected
    assert work_history.examples(session, "Wrong title") == []


def test_finished_review_is_independent_of_resident_cli(tmp_path, monkeypatch):
    from vibqa.play import cli, continuation_audit

    monkeypatch.delattr(cli, "MAX_RECOVERIES", raising=False)
    evidence = ({}, {}, [], "verified")
    monkeypatch.setattr(continuation_audit, "_load_single", lambda *_: evidence)
    assert continuation_audit.load_attempt(tmp_path, {"options": {}}) == evidence


def test_unavailable_review_dependency_is_diagnostic(tmp_path, monkeypatch):
    folder = tmp_path / "session"
    folder.mkdir()
    (folder / "result.json").write_text("{}")

    def unavailable(*_):
        raise ImportError("missing audit dependency")

    monkeypatch.setattr(work_history, "mine", unavailable)
    report = work_history.capture_review(tmp_path, "session", _CATALOG)
    assert report["audited"] is False and report["examples"] == []
    assert report["diagnostics"] == [{"type": "ImportError", "message": "missing audit dependency"}]


def test_capture_review_is_write_once_and_does_not_update_reference(tmp_path, monkeypatch):
    folder = tmp_path / "session"
    folder.mkdir()
    (folder / "result.json").write_text("{}")
    reference = tmp_path / "reference.json"
    reference.write_text("unchanged")
    monkeypatch.setattr(work_history, "REFERENCE", reference)
    rows = [{"title": "audited candidate"}]
    monkeypatch.setattr(work_history, "mine", lambda *args: rows)
    report = work_history.capture_review(tmp_path, "session", _CATALOG)
    assert report["audited"] and report["examples"] == rows
    assert json.loads((folder / "work_review.json").read_text()) == report
    with pytest.raises(FileExistsError):
        work_history.capture_review(tmp_path, "session", _CATALOG)
    assert reference.read_text() == "unchanged"


@pytest.mark.parametrize("fault", ["source", "verdict", "save"])
def test_capture_review_never_exports_work_after_audit_failure(tmp_path, monkeypatch, fault):
    from vibqa.play import checkpoints, continuation_audit, discovery

    folder = tmp_path / "session"
    folder.mkdir()
    (folder / "result.json").write_text("{}")
    manifest = {"from_node": "parent", "build": {"git_sha": "x"}}
    monkeypatch.setattr(checkpoints, "_read_json", lambda path: manifest)

    def reject(*args, **kwargs):
        raise ValueError(f"{fault} evidence mismatch")

    monkeypatch.setattr(continuation_audit, "load_attempt", reject if fault == "source" else
                        lambda *args: ({}, {}, [], "origin"))
    monkeypatch.setattr(discovery, "_receipts", lambda *args: [])
    monkeypatch.setattr(continuation_audit, "verify_verdict", reject if fault == "verdict" else
                        lambda *args: None)
    monkeypatch.setattr(checkpoints, "load", reject)
    report = work_history.capture_review(tmp_path, "session", _CATALOG)
    assert report["audited"] is False and report["examples"] == []
    assert report["diagnostics"] == [{"type": "ValueError", "message": f"{fault} evidence mismatch"}]


def test_capture_review_requires_existing_finished_session_and_safe_id(tmp_path):
    folder = tmp_path / "session"
    folder.mkdir()
    with pytest.raises(FileNotFoundError):
        work_history.capture_review(tmp_path, "session", _CATALOG)
    assert not (folder / "work_review.json").exists()
    for sid in ("..", ".", "../escape", "a/b"):
        with pytest.raises(ValueError, match="invalid source"):
            work_history.capture_review(tmp_path, sid, _CATALOG)
