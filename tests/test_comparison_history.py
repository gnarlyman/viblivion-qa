from __future__ import annotations

import json
import os
from datetime import datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from vibqa.compare.orchestrator import compute_compare_cache_key
from vibqa.config import AppConfig
from vibqa.db import Database
from vibqa.web import comparison_history
from vibqa.web.app import create_app
from vibqa.web.comparison_history import ComparisonHistory


@pytest.fixture
def setup(tmp_path: Path) -> tuple[AppConfig, Database]:
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=tmp_path,
        game_dir=tmp_path,
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    db.sync_scenarios_from_index(
        [{"name": name, "subsystem": "Misc", "exit_frame": 800} for name in ("s_one", "s_two")]
    )
    return cfg, db


def _run(db: Database, engine: str, label: str, scenario: str = "s_one", *, weather_sync=False):
    build_id = db.create_build(engine_kind=engine, label=label)
    run_id = db.create_run(build_id=build_id, engine_kind=engine, scenario_name=scenario)
    db.finish_run(
        run_id,
        status="ok",
        exit_code=0,
        frames_run=800,
        world_entered_frame=700,
        premise_ok=True,
        summary={"weather_sync": weather_sync},
    )
    return run_id


def _cache(cfg: AppConfig, base: int, cand: int, *, compared_at: str | None = None, mtime: str) -> Path:
    path = cfg.artifacts_dir / f"cmp_{base}_{cand}" / "compare_report_cache.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "compared_at": compared_at,
                "cache_key": {},
                "report": {
                    "baseline_run": {"id": base},
                    "candidate_run": {"id": cand},
                    "scorecard": {"headline_pct": 92, "verdict_label": "NEAR_MATCH"},
                },
            }
        ),
        encoding="utf-8",
    )
    ts = datetime.fromisoformat(mtime).timestamp()
    os.utime(path, (ts, ts))
    return path


def _pairs(entries):
    return [(entry["retail_run_id"], entry["viblivion_run_id"]) for entry in entries]


def test_report_key_survives_json_roundtrip(setup) -> None:
    cfg, _ = setup
    cfg.scenarios_dir.mkdir(exist_ok=True)
    (cfg.scenarios_dir / "exemptions.json").write_text("{}", encoding="utf-8")
    run = {"id": 1, "artifacts": [{"id": 21, "kind": "shot_png", "frame": 775, "sha256": "abc"}]}
    key = compute_compare_cache_key(cfg, run, {**run, "id": 2})
    assert json.loads(json.dumps(key)) == key


def test_completed_pairs_rank_by_saved_comparison_time(setup) -> None:
    cfg, db = setup
    retail = _run(db, "retail", "Retail")
    a = _run(db, "viblivion", "A")
    b = _run(db, "viblivion", "B")
    pending_pair = _run(db, "viblivion", "Pending comparison")
    legacy = _run(db, "viblivion", "Legacy observations only")
    db.upsert_comparison_summary(
        baseline_run_id=retail,
        candidate_run_id=a,
        scenario_name="s_one",
        scorecard={"headline_pct": 91},
    )
    with db.connect() as conn:
        conn.execute("UPDATE comparison_summaries SET updated_at = '2026-12-14T00:00:00+00:00'")
    signature = db.get_or_create_signature(
        scenario_name="s_one", layer="visual", metric="ssim", region_key="f800"
    )
    db.record_observation(
        run_id=legacy,
        baseline_run_id=retail,
        signature_id=signature,
        observed_value=0,
        default_threshold=0.02,
    )
    _cache(cfg, retail, a, mtime="2026-12-17T00:00:00+00:00")
    _cache(cfg, b, a, compared_at="2026-12-13T17:30:00-07:00", mtime="2026-12-17T00:00:00+00:00")
    _cache(cfg, retail, b, mtime="2026-12-13T10:00:00+00:00")
    entries = [
        {"retail_run_id": retail, "viblivion_run_id": pending_pair, "undiffed": True},
        {"retail_run_id": retail, "viblivion_run_id": a, "retail_oracle_stale": True},
    ]
    history = ComparisonHistory(cfg, db)

    result = history.completed(entries)

    assert _pairs(result) == [(b, a), (retail, a), (retail, b)]
    assert result[0]["compared_at"] == "2026-12-14T00:30:00+00:00"
    assert result[0]["is_build_pair"] is True
    assert result[0]["retail_run"]["build_label"] == "B"
    assert result[0]["viblivion_run"]["build_label"] == "A"
    assert result[0]["headline_pct"] == 92
    assert result[1]["retail_oracle_stale"] is True
    assert result[1]["headline_pct"] == 91
    assert result[2]["undiffed"] is False

    with db.connect() as conn:
        conn.execute("UPDATE comparison_summaries SET updated_at = '2026-12-16T00:00:00+00:00'")
    assert _pairs(history.completed(entries)) == [(retail, a), (b, a), (retail, b)]


def test_cache_validation_memoization_and_replacement(setup, monkeypatch) -> None:
    cfg, db = setup
    retail = _run(db, "retail", "Retail")
    a = _run(db, "viblivion", "A")
    b = _run(db, "viblivion", "B", scenario="s_two")
    c = _run(db, "viblivion", "C", weather_sync=True)
    timestamp = "2026-12-15T00:00:00+00:00"
    for base, cand in ((retail, b), (a, retail), (a, a), (a, c), (a, 999)):
        _cache(cfg, base, cand, mtime=timestamp)
    path = _cache(cfg, retail, a, mtime=timestamp)
    history = ComparisonHistory(cfg, db)
    read_cache = comparison_history._read_cache
    reads = []

    def track_reads(*args):
        reads.append(args[1])
        return read_cache(*args)

    monkeypatch.setattr(comparison_history, "_read_cache", track_reads)
    assert _pairs(history.completed([])) == [(retail, a)]
    assert _pairs(history.completed([])) == [(retail, a)]
    assert reads == [(retail, a)]

    path.write_text("{ invalid", encoding="utf-8")
    assert history.completed([]) == []
    assert reads == [(retail, a), (retail, a)]

    _cache(cfg, retail, a, compared_at=timestamp, mtime="2026-12-17T00:00:00+00:00")
    assert history.completed([])[0]["compared_at"] == timestamp
    path.unlink()
    assert history.completed([]) == []


def test_history_api_refresh_and_recompute(setup) -> None:
    cfg, db = setup
    client = TestClient(create_app(cfg))
    retail = _run(db, "retail", "Retail")
    a = _run(db, "viblivion", "A")
    b = _run(db, "viblivion", "B")
    url = "/api/comparisons?history=true&limit=1"
    assert client.get(url).json()["comparisons"] == []
    db.upsert_comparison_summary(
        baseline_run_id=retail, candidate_run_id=a, scenario_name="s_one", scorecard={"headline_pct": 99}
    )
    cache = _cache(cfg, a, b, mtime="2020-01-01T00:00:00+00:00")
    initial = client.get(url).json()
    assert _pairs(initial["comparisons"]) == [(retail, a), (a, b)]
    poll = f"{url}&history_version={initial['history_version']}"
    assert "comparisons" not in client.get(poll).json()
    # Opening a stale cached report must not turn it into the latest comparison.
    response = client.get(f"/api/compare?baseline_run_id={a}&candidate_run_id={b}")
    assert response.status_code == 200
    assert json.loads(cache.read_text(encoding="utf-8"))["compared_at"] == "2020-01-01T00:00:00+00:00"
    assert "comparisons" not in client.get(poll).json()
    assert client.post(f"/api/comparisons/{a}/{b}/recompute").status_code == 200
    updated = client.get(poll).json()
    assert _pairs(updated["comparisons"]) == [(a, b), (retail, a)]
    assert updated["history_version"] != initial["history_version"]
