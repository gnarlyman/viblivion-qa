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


def test_capture_fingerprint_covers_checkpoints_that_change_retail_input(tmp_path: Path) -> None:
    """H-61: mid-run saves and dismiss_modal clicks are Retail input, so they are fingerprinted."""
    import json
    import shutil
    from types import SimpleNamespace

    from vibqa.config import DEFAULT_REPO_ROOT

    sc_dir = tmp_path / "scenarios"
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios" / "scripts", sc_dir / "scripts")
    cps = json.loads((DEFAULT_REPO_ROOT / "scenarios" / "save_checkpoints.json").read_text("utf-8"))
    (sc_dir / "save_checkpoints.json").write_text(json.dumps(cps), encoding="utf-8")
    cfg = SimpleNamespace(scenarios_dir=sc_dir, standins_dir=tmp_path, retail_frame_ms=16)

    assert "save_inputs" not in ro.capture_inputs_fingerprint(cfg, "s_walk")  # plain end save
    # Its dismiss_modal is gone, but its old goldens were captured with the clicks.
    assert "save_inputs" in ro.capture_inputs_fingerprint(cfg, "s_quest_stages")
    tour = ro.capture_inputs_fingerprint(cfg, "s_cell_tour")["save_inputs"]
    cps["scenarios"]["s_cell_tour"][0]["frame"] += 10
    cps["scenarios"]["s_walk"] = [{"name": "qa_end", "dismiss_modal": True}]
    (sc_dir / "save_checkpoints.json").write_text(json.dumps(cps), encoding="utf-8")
    assert ro.capture_inputs_fingerprint(cfg, "s_cell_tour")["save_inputs"] != tour
    assert "save_inputs" in ro.capture_inputs_fingerprint(cfg, "s_walk")


def test_fingerprint_records_new_weather_pin_optout(tmp_path) -> None:
    """H-76: a scenario newly opted out of the weather pin must not reuse goldens captured with it."""
    from types import SimpleNamespace

    from vibqa.runners.retail_oracle import capture_inputs_fingerprint

    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for n in ("s_spawn_guard_fp", "s_menus_tour", "s_walk"):
        (scripts / f"{n}.txt").write_text("800 key_down 0x11\n", encoding="utf-8")
    cfg = SimpleNamespace(
        scenarios_dir=tmp_path, standins_dir=tmp_path, artifacts_root=tmp_path, retail_frame_ms=16
    )
    assert capture_inputs_fingerprint(cfg, "s_spawn_guard_fp").get("weather_pin_optout") is True
    assert "weather_pin_optout" not in capture_inputs_fingerprint(cfg, "s_menus_tour")
    assert "weather_pin_optout" not in capture_inputs_fingerprint(cfg, "s_walk")


def test_schedule_change_makes_golden_stale(tmp_path) -> None:
    """H-79: exit_frame/shot_frames are Retail capture inputs; legacy goldens stay current."""
    import json as _json
    from types import SimpleNamespace

    from vibqa.runners import retail_oracle as ro

    scripts = tmp_path / "scripts"
    scripts.mkdir()
    (scripts / "s_walk.txt").write_text("800 key_down 0x11\n", encoding="utf-8")
    idx = {"scenarios": [{"name": "s_walk", "exit_frame": 1000, "shot_frames": [900]}]}
    (tmp_path / "index.json").write_text(_json.dumps(idx), encoding="utf-8")
    cfg = SimpleNamespace(
        scenarios_dir=tmp_path, standins_dir=tmp_path, artifacts_root=tmp_path, retail_frame_ms=16
    )
    fp = ro.capture_inputs_fingerprint(cfg, "s_walk")
    assert fp.get("schedule")
    run = {"scenario_name": "s_walk", "summary": {"capture_inputs": fp}}
    assert ro.retail_inputs_current(cfg, run)
    legacy_fp = {k: v for k, v in fp.items() if k != "schedule"}
    legacy = {"scenario_name": "s_walk", "summary": {"capture_inputs": legacy_fp}}
    assert ro.retail_inputs_current(cfg, legacy)
    idx["scenarios"][0]["exit_frame"] = 1100
    (tmp_path / "index.json").write_text(_json.dumps(idx), encoding="utf-8")
    assert not ro.retail_inputs_current(cfg, run)
    assert ro.retail_inputs_current(cfg, legacy)


def test_mod_overlay_goldens_from_before_the_link_date_fix_are_stale(tmp_path) -> None:
    """H-512: only scenarios with mod files or OBSE plugins lose their older goldens."""
    import json as _json
    from types import SimpleNamespace

    scripts = tmp_path / "scripts"
    scripts.mkdir()
    for n in ("s_walk", "s_modded"):
        (scripts / f"{n}.txt").write_text("800 key_down 0x11\n", encoding="utf-8")
    idx = {"scenarios": [{"name": "s_walk"}, {"name": "s_modded", "mod_overlays": ["mods/x/Data"]}]}
    (tmp_path / "index.json").write_text(_json.dumps(idx), encoding="utf-8")
    cfg = SimpleNamespace(
        scenarios_dir=tmp_path, standins_dir=tmp_path, artifacts_root=tmp_path, retail_frame_ms=16
    )

    assert "overlay_link_dates" not in ro.capture_inputs_fingerprint(cfg, "s_walk")
    fp = ro.capture_inputs_fingerprint(cfg, "s_modded")
    assert fp["overlay_link_dates"] == "target"
    run = {"scenario_name": "s_modded", "summary": {"capture_inputs": fp}}
    assert ro.retail_inputs_current(cfg, run)
    run["summary"] = {"capture_inputs": {k: v for k, v in fp.items() if k != "overlay_link_dates"}}
    assert not ro.retail_inputs_current(cfg, run)
