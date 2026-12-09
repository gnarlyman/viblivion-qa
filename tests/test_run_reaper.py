"""H-127: a run whose owning process died must not stay 'running' forever."""

from __future__ import annotations

import os
import shutil
import sqlite3
import subprocess
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

from fastapi.testclient import TestClient

from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.db import SCHEMA_SQL, Database
from vibqa.procinfo import own_process_identity, probe_process
from vibqa.web.app import create_app


def _db(tmp_path: Path) -> Database:
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    db.sync_scenarios_from_index(
        [{"name": "s_reap", "subsystem": "test", "intent": "", "status": "confirmed", "exit_frame": 100}]
    )
    return db


def _new_run(db: Database) -> int:
    return db.create_run(build_id=None, engine_kind="viblivion", scenario_name="s_reap")


def _set(db: Database, run_id: int, **cols: object) -> None:
    sets = ", ".join(f"{k} = ?" for k in cols)
    with db.connect() as conn:
        conn.execute(f"UPDATE runs SET {sets} WHERE id = ?", (*cols.values(), run_id))


def _dead_pid() -> int:
    proc = subprocess.Popen([sys.executable, "-c", "pass"])
    proc.wait()
    return int(proc.pid)


def test_create_run_records_owner(tmp_path: Path) -> None:
    db = _db(tmp_path)
    run_id = _new_run(db)
    pid, started = own_process_identity()
    with db.connect() as conn:
        row = conn.execute("SELECT owner_pid, owner_started FROM runs WHERE id = ?", (run_id,)).fetchone()
    assert row["owner_pid"] == os.getpid() == pid
    assert row["owner_started"] == started
    if sys.platform == "win32":
        assert started is not None


def test_alive_owner_is_never_reaped(tmp_path: Path) -> None:
    db = _db(tmp_path)
    run_id = _new_run(db)
    # Even a run far older than the legacy threshold stays while its owner lives.
    old = (datetime.now(UTC) - timedelta(days=2)).replace(microsecond=0).isoformat()
    _set(db, run_id, started_at=old)
    assert db.reap_orphaned_runs(legacy_stale_after_s=0) == []
    assert db.get_run(run_id)["status"] == "running"
    assert [r["id"] for r in db.active_runs()] == [run_id]


def test_dead_owner_is_reaped(tmp_path: Path) -> None:
    db = _db(tmp_path)
    run_id = _new_run(db)
    db.update_run_progress(run_id, frames_run=42, summary={"shots_captured": 0, "shots_expected": 8})
    dead = _dead_pid()
    assert probe_process(dead)[0] == "dead"
    _set(db, run_id, owner_pid=dead, owner_started=123)
    reaped = db.reap_orphaned_runs()
    assert [r["run_id"] for r in reaped] == [run_id]
    run = db.get_run(run_id)
    assert run["status"] == "cancelled"
    assert run["finished_at"]
    assert f"owner process {dead} is gone" in run["stuck_warning"]
    # Progress already recorded is kept, with the orphan note added.
    assert run["frames_run"] == 42
    assert run["summary"]["shots_expected"] == 8
    assert run["summary"]["orphaned"] is True
    assert db.active_runs() == []
    # A second pass finds nothing.
    assert db.reap_orphaned_runs() == []


def test_reused_pid_with_other_creation_time_is_reaped(tmp_path: Path) -> None:
    db = _db(tmp_path)
    run_id = _new_run(db)
    pid, started = own_process_identity()
    if started is None:  # platform without a readable creation time: simulate one
        _set(db, run_id, owner_started=1)
        probe = lambda p: ("alive", 2)  # noqa: E731
        reaped = db.reap_orphaned_runs(probe=probe)
    else:
        _set(db, run_id, owner_started=int(started) + 1)
        reaped = db.reap_orphaned_runs()
    assert [r["run_id"] for r in reaped] == [run_id]
    assert "now belongs to another process" in db.get_run(run_id)["stuck_warning"]


def test_unknown_creation_time_counts_as_alive(tmp_path: Path) -> None:
    db = _db(tmp_path)
    run_id = _new_run(db)
    _set(db, run_id, owner_pid=4242, owner_started=7)
    assert db.reap_orphaned_runs(probe=lambda p: ("alive", None)) == []
    assert db.get_run(run_id)["status"] == "running"


def test_legacy_row_threshold(tmp_path: Path) -> None:
    db = _db(tmp_path)
    old_id, new_id = _new_run(db), _new_run(db)
    now = datetime.now(UTC).replace(microsecond=0)
    _set(db, old_id, owner_pid=None, owner_started=None, started_at=(now - timedelta(hours=4)).isoformat())
    _set(db, new_id, owner_pid=None, owner_started=None, started_at=(now - timedelta(hours=1)).isoformat())
    reaped = db.reap_orphaned_runs(legacy_stale_after_s=3 * 3600)
    assert [r["run_id"] for r in reaped] == [old_id]
    assert "no owner recorded" in db.get_run(old_id)["stuck_warning"]
    assert db.get_run(new_id)["status"] == "running"


def test_finished_runs_are_untouched(tmp_path: Path) -> None:
    db = _db(tmp_path)
    run_id = _new_run(db)
    db.finish_run(run_id, status="ok", frames_run=100, summary={"x": 1})
    _set(db, run_id, owner_pid=_dead_pid())
    assert db.reap_orphaned_runs(legacy_stale_after_s=0) == []
    run = db.get_run(run_id)
    assert run["status"] == "ok" and run["summary"] == {"x": 1}


def test_reap_emits_run_finished_event(tmp_path: Path) -> None:
    db = _db(tmp_path)
    run_id = _new_run(db)
    _set(db, run_id, owner_pid=_dead_pid())
    since = db.max_event_id()
    db.reap_orphaned_runs()
    evs = [e for e in db.fetch_events_since(since) if e["topic"] == "run_finished"]
    assert len(evs) == 1
    assert evs[0]["payload"]["run_id"] == run_id
    assert evs[0]["payload"]["status"] == "cancelled"
    assert evs[0]["payload"]["orphaned"] is True


def test_owner_columns_migrate_old_db(tmp_path: Path) -> None:
    path = tmp_path / "old.sqlite"
    with sqlite3.connect(path) as conn:
        conn.executescript(SCHEMA_SQL)  # the schema before H-127 had no owner columns
        cols = {r[1] for r in conn.execute("PRAGMA table_info(runs)")}
    assert "owner_pid" not in cols
    Database(path).init_schema()
    Database(path).init_schema()  # idempotent
    with sqlite3.connect(path) as conn:
        cols = {r[1] for r in conn.execute("PRAGMA table_info(runs)")}
    assert {"owner_pid", "owner_started"} <= cols


def test_probe_process_self_and_dead() -> None:
    state, _ = probe_process(os.getpid())
    assert state == "alive"
    assert probe_process(_dead_pid())[0] == "dead"
    assert probe_process(0)[0] == "dead"


def test_api_active_excludes_reaped_runs(tmp_path: Path) -> None:
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", tmp_path / "scenarios")
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    cfg = AppConfig(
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
    app = create_app(cfg)
    db: Database = app.state.db
    live_id = db.create_run(build_id=None, engine_kind="viblivion", scenario_name="s_look_around")
    orphan_id = db.create_run(build_id=None, engine_kind="viblivion", scenario_name="s_look_around")
    _set(db, orphan_id, owner_pid=_dead_pid())
    # Server startup reaps (lifespan), so /api/active shows only the live run.
    with TestClient(app) as client:
        active = client.get("/api/active").json()["active_runs"]
        assert [r["id"] for r in active] == [live_id]
        run = client.get(f"/api/runs/{orphan_id}").json()
        run = run.get("run", run)
        assert run["status"] == "cancelled"
        assert run["summary"]["orphaned"] is True
