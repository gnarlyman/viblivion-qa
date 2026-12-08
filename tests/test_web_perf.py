"""WebUI load-time work: cached comparison lists, incremental observation cache, indexes, headers."""

from __future__ import annotations

import json
import shutil
import sqlite3
from pathlib import Path

from fastapi.testclient import TestClient

from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.db import Database
from vibqa.web.app import create_app


def _db(tmp_path: Path) -> Database:
    db = Database(tmp_path / "db.sqlite")
    db.init_schema()
    db.sync_scenarios_from_index(
        [
            {"name": "s_a", "subsystem": "x", "exit_frame": 100, "shot_frames": [50]},
            {"name": "s_b", "subsystem": "y", "exit_frame": 100, "shot_frames": [50]},
        ]
    )
    return db


def _pair(db: Database, sc: str) -> tuple[int, int]:
    r = db.create_run(build_id=None, engine_kind="retail", scenario_name=sc)
    db.finish_run(r, status="ok", frames_run=100)
    v = db.create_run(build_id=None, engine_kind="viblivion", scenario_name=sc)
    db.finish_run(v, status="ok", frames_run=100)
    return r, v


def _observe(db: Database, base: int, cand: int, sc: str, value: float, ssim: float) -> int:
    sig = db.get_or_create_signature(scenario_name=sc, layer="visual", metric="ssim", region_key="f50")
    db.record_observation(
        run_id=cand,
        baseline_run_id=base,
        signature_id=sig,
        observed_value=value,
        default_threshold=0.01,
        detail={"ssim": ssim, "frame": 50, "boxes": 2, "ignored_big_blob": list(range(50))},
    )
    return sig


def _strip(res: dict) -> str:
    return json.dumps({k: v for k, v in res.items() if k not in ("worker", "running")}, sort_keys=True)


def test_cached_list_matches_uncached_and_invalidates(tmp_path: Path) -> None:
    db = _db(tmp_path)
    b1, c1 = _pair(db, "s_a")
    _observe(db, b1, c1, "s_a", 0.2, 0.8)

    first = db.list_comparisons(limit=10, cache_token="t")
    assert _strip(first) == _strip(Database(db.db_path).list_comparisons(limit=10))
    assert first["comparisons"][0]["mean_ssim"] == 0.8
    # A hit returns the same entries.
    assert _strip(db.list_comparisons(limit=10, cache_token="t")) == _strip(first)

    # New observation for a new pair -> visible on the next call.
    b2, c2 = _pair(db, "s_b")
    sig_b = _observe(db, b2, c2, "s_b", 0.0, 0.99)
    after = db.list_comparisons(limit=10, cache_token="t")
    assert {c["scenario_name"] for c in after["comparisons"]} == {"s_a", "s_b"}
    assert _strip(after) == _strip(Database(db.db_path).list_comparisons(limit=10))

    # Classification changes the effective status.
    sig_a = db.get_or_create_signature(scenario_name="s_a", layer="visual", metric="ssim", region_key="f50")
    db.classify_signature(sig_a, status="KNOWN_BUG", max_delta=0.5)
    cls = db.list_comparisons(limit=10, cache_token="t", include_observations=True)
    a_item = next(c for c in cls["comparisons"] if c["scenario_name"] == "s_a")
    assert a_item["overall_status"] == "KNOWN_BUG"
    assert a_item["observations"][0]["classification_status"] == "KNOWN_BUG"
    assert a_item["observations"][0]["boxes"] == 2
    assert sig_b != sig_a

    # A stored scorecard replaces the SSIM-derived headline.
    db.upsert_comparison_summary(
        baseline_run_id=b1,
        candidate_run_id=c1,
        scenario_name="s_a",
        scorecard={"headline_pct": 42.5, "tracks": {}},
    )
    sc = db.list_comparisons(limit=10, cache_token="t")
    assert next(c for c in sc["comparisons"] if c["scenario_name"] == "s_a")["headline_pct"] == 42.5

    # A finished viblivion run with no diff yet shows up as an undiffed pair.
    v3 = db.create_run(build_id=None, engine_kind="viblivion", scenario_name="s_a")
    db.finish_run(v3, status="ok", frames_run=100)
    und = db.list_comparisons(limit=10, cache_token="t")
    assert any(c["viblivion_run_id"] == v3 and c["undiffed"] for c in und["comparisons"])


def test_cache_token_change_rebuilds(tmp_path: Path) -> None:
    db = _db(tmp_path)
    b1, c1 = _pair(db, "s_a")
    _observe(db, b1, c1, "s_a", 0.0, 0.99)
    v2 = db.create_run(build_id=None, engine_kind="viblivion", scenario_name="s_a")
    db.finish_run(v2, status="ok", frames_run=100)

    with_golden = db.list_comparisons(limit=10, cache_token="golden-yes", golden_ok=lambda r: True)
    assert any(c["undiffed"] for c in with_golden["comparisons"])
    # Same DB, different golden decision: a different token must not serve the cached list.
    no_golden = db.list_comparisons(limit=10, cache_token="golden-no", golden_ok=lambda r: False)
    assert not any(c["undiffed"] for c in no_golden["comparisons"])


def test_observation_cache_is_incremental_and_reloads_after_delete(tmp_path: Path) -> None:
    db = _db(tmp_path)
    b1, c1 = _pair(db, "s_a")
    _observe(db, b1, c1, "s_a", 0.2, 0.8)
    rows1 = db._observation_rows()
    assert len(rows1) == 1
    assert rows1[0][10] == {"ssim": 0.8, "frame": 50, "boxes": 2}  # only the keys the list reads
    assert db._observation_rows() is rows1  # unchanged table -> cached list

    b2, c2 = _pair(db, "s_b")
    _observe(db, b2, c2, "s_b", 0.0, 0.99)
    rows2 = db._observation_rows()
    assert len(rows2) == 2 and rows2[0] == rows1[0]

    with sqlite3.connect(db.db_path) as conn:
        conn.execute("DELETE FROM run_observations WHERE run_id = ?", (c1,))
    rows3 = db._observation_rows()
    assert [r[1] for r in rows3] == [c2]


def test_webui_indexes_created(tmp_path: Path) -> None:
    db = _db(tmp_path)
    with sqlite3.connect(db.db_path) as conn:
        names = {r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type = 'index'")}
        plan = " ".join(
            str(r[-1])
            for r in conn.execute(
                "EXPLAIN QUERY PLAN SELECT * FROM comparison_summaries WHERE candidate_run_id IN (1, 2)"
            )
        )
    assert {"idx_cmp_summaries_candidate", "idx_runs_status"} <= names
    assert "idx_cmp_summaries_candidate" in plan
    db.init_schema()  # idempotent on an existing DB


def _make_cfg(tmp_path: Path) -> AppConfig:
    sc_dir = tmp_path / "scenarios"
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", sc_dir)
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    return AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path / "MissingGame",
        retail_exe=tmp_path / "MissingRetail.exe",
        standins_dir=tmp_path / "MissingStandins",
        artifacts_root=tmp_path / "qa_data",
        web_host="127.0.0.1",
        web_port=8770,
    )


def test_api_active_job_counts_static_revalidation_and_script_edit(tmp_path: Path) -> None:
    cfg = _make_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)
    db = app.state.db
    db.enqueue_job("doctor", {})
    assert client.get("/api/active").json()["job_counts"] == {"queued": 1}

    st = client.get("/static/app.js")
    assert st.status_code == 200 and st.headers["cache-control"] == "no-cache"
    again = client.get("/static/app.js", headers={"If-None-Match": st.headers["etag"]})
    assert again.status_code == 304

    # A Retail golden whose script is edited afterwards stops being used for pending pairs,
    # even though the DB did not change (the cache token covers the scenario files).
    from vibqa.runners.retail_oracle import capture_inputs_fingerprint

    r = db.create_run(build_id=None, engine_kind="retail", scenario_name="s_fight")
    inputs = capture_inputs_fingerprint(cfg, "s_fight")
    db.finish_run(r, status="ok", frames_run=10, summary={"capture_inputs": inputs})
    v = db.create_run(build_id=None, engine_kind="viblivion", scenario_name="s_fight")
    db.finish_run(v, status="ok", frames_run=10)

    def pending() -> bool:
        cmps = client.get("/api/comparisons?limit=50").json()["comparisons"]
        return any(c["viblivion_run_id"] == v and c["undiffed"] for c in cmps)

    assert pending()
    runs = client.get("/api/runs?engine_kind=retail").json()["runs"]
    assert next(x for x in runs if x["id"] == r)["golden_current"] is True
    script = cfg.scenarios_dir / "scripts" / "s_fight.txt"
    script.write_text(script.read_text(encoding="utf-8") + "\n; edited\n", encoding="utf-8")
    assert not pending()
    runs = client.get("/api/runs?engine_kind=retail").json()["runs"]
    assert next(x for x in runs if x["id"] == r)["golden_current"] is False
