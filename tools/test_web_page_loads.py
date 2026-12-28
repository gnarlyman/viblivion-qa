"""WebUI list projections, query bounds and cache freshness."""

from __future__ import annotations

import json

from fastapi.testclient import TestClient

from tests.test_motion_web import _client, _lab
from tests.test_web_api import _make_test_cfg
from tests.test_web_perf import _db, _observe, _pair
from vibqa.mods.pins import load_pins
from vibqa.scenarios import load_scenario_index, scenario_manifest_snapshot
from vibqa.web.app import create_app


def test_limited_queries_rank_all_but_only_read_displayed_candidates(tmp_path, monkeypatch):
    db = _db(tmp_path)
    pairs = []
    for name in ["s_a", "s_b", "s_b", "s_a", "s_a", "s_a"]:
        pair = _pair(db, name)
        _observe(db, *pair, name, 0.3, 0.88)
        pairs.append(pair)
    # A second baseline for one candidate should not leak into the window.
    _observe(db, pairs[0][0], pairs[-1][1], "s_a", 0.1, 0.9)
    _pair(db, "s_b")  # an undiffed pair also participates in the age ranks
    kw = dict(limit=1, include_observations=True, include_pair=pairs[0])
    expected = db.list_comparisons(**kw)["comparisons"]
    actual = db._observation_rows
    calls = []

    def observe(candidates=None):
        calls.append(candidates)
        return actual(candidates)

    monkeypatch.setattr(db, "_observation_rows", observe)
    assert db.list_comparisons(cache_token="test", **kw)["comparisons"] == expected
    assert calls == [{c["viblivion_run_id"] for c in expected}]
    assert len(calls[0]) < len(pairs)
    assert db.list_comparisons(cache_token="test", **kw)["comparisons"] == expected
    assert len(calls) == 1
    other = {**kw, "include_pair": pairs[1]}
    assert (
        db.list_comparisons(cache_token="test", **other)["comparisons"]
        == db.list_comparisons(**other)["comparisons"]
    )


def test_manifest_reuse_is_scoped_to_one_request(tmp_path):
    registry = tmp_path / "index.json"
    registry.write_text(json.dumps({"scenarios": [{"name": "one"}]}))
    (tmp_path / "mods.json").write_text(json.dumps({"version": 1, "mods": {}}))
    with scenario_manifest_snapshot():
        first = load_scenario_index(tmp_path)
        assert load_scenario_index(tmp_path) is first
        assert load_pins(tmp_path) is load_pins(tmp_path)
        registry.write_text(json.dumps({"scenarios": [{"name": "two"}]}))
        assert load_scenario_index(tmp_path) == [{"name": "one"}]
    assert load_scenario_index(tmp_path) == [{"name": "two"}]


def test_queue_and_history_skip_observations_and_keep_badges(tmp_path, monkeypatch):
    app = create_app(_make_test_cfg(tmp_path))
    db = app.state.db
    client = TestClient(app)
    base, cand = _pair(db, "s_look_around")
    db.merge_run_summary(cand, {"console_errors": {"scanned": True, "ref_error_count": 2}})
    _observe(db, base, cand, "s_look_around", 0.3, 0.91)
    db.upsert_comparison_summary(
        baseline_run_id=base,
        candidate_run_id=cand,
        scenario_name="s_look_around",
        scorecard={"headline_pct": 85.5},
    )
    expected = client.get("/api/comparisons?history=true").json()

    def fail(*args, **kwargs):
        raise AssertionError("A picker or live list must not load observation detail")

    monkeypatch.setattr(db, "_comparison_entries", fail)
    queue = client.get("/api/comparisons?running_only=true").json()
    assert queue["comparisons"] == [] and "running" in queue
    scenarios = client.get("/api/scenarios?choices=true&status=confirmed").json()["scenarios"]
    assert scenarios and set(scenarios[0]) == {"name", "subsystem"}
    history = client.get("/api/comparisons?compact=true&history=true").json()
    assert history["history_version"] == expected["history_version"]
    item = history["comparisons"][0]
    assert item["retail_oracle_stale"] == expected["comparisons"][0]["retail_oracle_stale"]
    assert item["ref_errors"] == {"retail": None, "viblivion": 2}


def test_thumbnail_and_compact_list_preserve_details(tmp_path):
    app = create_app(_make_test_cfg(tmp_path))
    client = TestClient(app)
    db = app.state.db
    base, cand = _pair(db, "s_look_around")
    db.merge_run_summary(cand, {"shots_captured": 3, "extra": "full report"})
    for i, frame in enumerate([40, 40, 10]):
        db.add_artifact(run_id=cand, kind="shot_png", rel_path=str(i), frame=frame, sha256=str(i) * 64)
    compact = client.get("/api/runs?compact=true&thumbs=true").json()["runs"]
    assert compact[0]["thumb_sha"] == "1" * 64
    assert compact[0]["summary"]["shots_captured"] == 3
    assert "extra" not in compact[0]["summary"]
    assert compact[1]["id"] == base and compact[1]["thumb_sha"] is None
    assert client.get("/api/runs").json()["runs"][0]["summary"]["extra"] == "full report"
    _observe(db, base, cand, "s_look_around", 0.2, 0.96)
    assert "tracks" not in client.get("/api/comparisons?compact=true").json()["comparisons"][0]
    assert "tracks" in client.get("/api/comparisons").json()["comparisons"][0]


def test_perf_refreshes_after_backfill_and_limits_after_filtering(tmp_path):
    app = create_app(_make_test_cfg(tmp_path))
    client = TestClient(app)
    db = app.state.db
    base, cand = _pair(db, "s_look_around")
    db.merge_run_summary(base, {"throughput": {"real_fps": 24}})
    db.merge_run_summary(cand, {"throughput": {"real_fps": 32}})
    _pair(db, "s_look_around")  # newer entries without measurements
    url = "/api/perf?limit=1"
    assert [row["fps"] for row in client.get(url).json()["rows"]] == [32]
    db.merge_run_summary(cand, {"throughput": {"real_fps": 42}})
    assert [row["fps"] for row in client.get(url).json()["rows"]] == [42]
    assert [row["fps"] for row in client.get(url + "&engine=retail").json()["rows"]] == [24]


def test_motion_defers_full_buffer_and_revalidates_review(tmp_path):
    review, _ = _lab(tmp_path)
    source = review.read_text(encoding="utf8").replace(
        "</script></html>",
        "preloadTimer=setTimeout(()=>{if(!document.hidden)prepare()},180);</script></html>",
    )
    review.write_text(source, encoding="utf8")
    client = _client(tmp_path)
    response = client.get("/api/motion/root/review.html")
    assert response.status_code == 200 and "preloadTimer=setTimeout" not in response.text
    assert "preloadTimer=setTimeout" in review.read_text(encoding="utf8")
    review.write_text("truncated", encoding="utf8")
    assert client.get("/api/motion/root/review.html").status_code == 404


def test_disk_only_history_survives_restart_and_rechecks_files(tmp_path, monkeypatch):
    from tests.test_comparison_history import _cache
    from vibqa.web import comparison_history

    cfg = _make_test_cfg(tmp_path)
    db = create_app(cfg).state.db
    base, cand = _pair(db, "s_look_around")
    report = _cache(cfg, base, cand, mtime="2026-12-18T00:00:00+00:00")
    history = comparison_history.ComparisonHistory
    expected = history(cfg, db).completed([])
    assert len(expected) == 1
    original = comparison_history._read_cache
    reads = []

    def read(*args):
        reads.append(args[1])
        return original(*args)

    monkeypatch.setattr(comparison_history, "_read_cache", read)
    assert history(cfg, db).completed([]) == expected and not reads
    _cache(cfg, base, cand, mtime="2026-12-19T00:00:00+00:00")
    assert history(cfg, db).completed([]) != expected and reads == [(base, cand)]
    index = db.db_path.with_name("web-comparison-index-v1.json")
    index.write_text("partial", encoding="utf8")
    assert len(history(cfg, db).completed([])) == 1 and len(reads) == 2
    report.unlink()
    assert history(cfg, db).completed([]) == []
