"""Tests for SQLite WAL DAL, BEGIN IMMEDIATE job queue, and Difference Ledger waivers."""

from __future__ import annotations

from pathlib import Path

from vibqa.db import Database


def _sample_scenarios() -> list[dict[str, object]]:
    return [
        {
            "name": "s_fight",
            "subsystem": "Combat",
            "intent": "Spawn wolf and punch it",
            "status": "confirmed",
            "exit_frame": 1800,
            "shot_frames": [800, 1200, 1750],
            "world_anchor_frame": 750,
            "owner_note": "ok",
            "source_sha256": "abc",
        }
    ]


def test_wal_and_job_claiming(tmp_path: Path) -> None:
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    with db.connect() as conn:
        mode = conn.execute("PRAGMA journal_mode").fetchone()[0]
        assert str(mode).lower() == "wal"

    j1 = db.enqueue_job("doctor", {"a": 1}, priority=10)
    j2 = db.enqueue_job("retail_capture", {"scenario": "s_fight"}, priority=80)

    claimed1 = db.claim_next_job(worker_pid=1111)
    assert claimed1 is not None
    assert claimed1["id"] == j2
    assert claimed1["status"] == "running"

    claimed2 = db.claim_next_job(worker_pid=2222)
    assert claimed2 is not None
    assert claimed2["id"] == j1

    assert db.claim_next_job(worker_pid=3333) is None

    db.finish_job(j2, status="done")
    assert db.cancel_job(j2) is False  # already done
    assert db.cancel_job(j1) is True


def test_waiver_thresholds_and_regression(tmp_path: Path) -> None:
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    db.sync_scenarios_from_index(_sample_scenarios())
    build_id = db.create_build(engine_kind="viblivion", git_sha="deadbeef", label="pr-1")
    run_id = db.create_run(build_id=build_id, engine_kind="viblivion", scenario_name="s_fight")

    sig_id = db.get_or_create_signature(
        scenario_name="s_fight",
        layer="visual",
        metric="tile_max_rmse",
        region_key="f1200",
    )

    # Unclassified above threshold -> NEW_DIFF
    assert db.evaluate_observation(sig_id, 0.015, default_threshold=0.005) == "NEW_DIFF"
    # Within default threshold -> MATCH
    assert db.evaluate_observation(sig_id, 0.002, default_threshold=0.005) == "MATCH"

    # Classify as INTENTIONAL with scoped max_delta = 0.02
    db.classify_signature(
        sig_id,
        status="INTENTIONAL",
        max_delta=0.02,
        note="Crosshair fix on creatures",
        pr_url="https://github.com/new-coke/viblivion/pull/3",
    )

    eff_ok = db.record_observation(
        run_id=run_id,
        baseline_run_id=None,
        signature_id=sig_id,
        observed_value=0.015,
        default_threshold=0.005,
    )
    assert eff_ok == "INTENTIONAL"

    eff_reg = db.record_observation(
        run_id=run_id,
        baseline_run_id=None,
        signature_id=sig_id,
        observed_value=0.05,
        default_threshold=0.005,
    )
    assert eff_reg == "REGRESSION"


def test_sync_preserves_owner_status(tmp_path: Path) -> None:
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    db.sync_scenarios_from_index(_sample_scenarios())
    db.update_scenario_status("s_fight", "needs_work", "adjust camera angle")

    # Re-syncing index.json must NOT overwrite owner review status or note
    db.sync_scenarios_from_index(_sample_scenarios())
    sc = db.get_scenario("s_fight")
    assert sc is not None
    assert sc["status"] == "needs_work"
    assert sc["owner_note"] == "adjust camera angle"
