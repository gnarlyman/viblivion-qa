"""H-58: a golden that missed an end save its scenario normally makes is captured once more."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import vibqa.runners.retail_oracle as ro
from vibqa.db import Database


def _db(tmp_path: Path) -> Database:
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    db.sync_scenarios_from_index(
        [
            {"name": n, "subsystem": "t", "intent": "t", "status": "confirmed", "exit_frame": 900,
             "shot_frames": [800], "world_anchor_frame": 750, "source_sha256": "0" * 64}
            for n in ("s_racy", "s_never_saves")
        ]
    )
    return db


def _golden(db: Database, scenario: str, saves: int, status: str = "ok") -> dict[str, Any]:
    rid = db.create_run(build_id=None, engine_kind="retail", scenario_name=scenario)
    db.finish_run(rid, status=status, summary={"saves_captured": saves})
    run = db.get_run(rid)
    assert run is not None
    return run


def test_missed_usual_end_save_only_when_an_earlier_golden_saved(tmp_path: Path) -> None:
    db = _db(tmp_path)
    first = _golden(db, "s_racy", saves=0)
    assert not ro.missed_usual_end_save(db, first)  # no earlier golden: nothing to go by
    _golden(db, "s_racy", saves=1)
    stuck = _golden(db, "s_racy", saves=0)
    assert ro.missed_usual_end_save(db, stuck)
    assert not ro.missed_usual_end_save(db, _golden(db, "s_racy", saves=1))
    assert not ro.missed_usual_end_save(db, _golden(db, "s_racy", saves=0, status="failed"))
    # A scenario that never saves (e.g. s_dialogue_barter) is not retried.
    _golden(db, "s_never_saves", saves=0)
    assert not ro.missed_usual_end_save(db, _golden(db, "s_never_saves", saves=0))


def test_run_retail_golden_captures_once_more_and_returns_the_newer(
    tmp_path: Path, monkeypatch: Any
) -> None:
    db = _db(tmp_path)
    _golden(db, "s_racy", saves=1)
    outcomes = iter([0, 1, 0])
    calls: list[str] = []

    def fake_capture(cfg: Any, db_: Database, name: str, **kw: Any) -> dict[str, Any]:
        calls.append(name)
        return _golden(db_, name, saves=next(outcomes))

    monkeypatch.setattr(ro, "run_retail_capture", fake_capture)
    run = ro.run_retail_golden(None, db, "s_racy", timeout_s=10)  # type: ignore[arg-type]
    assert len(calls) == 2
    assert run["summary"]["saves_captured"] == 1
    # A capture that made its save is not repeated.
    calls.clear()
    outcomes = iter([1])
    run = ro.run_retail_golden(None, db, "s_racy")  # type: ignore[arg-type]
    assert len(calls) == 1
