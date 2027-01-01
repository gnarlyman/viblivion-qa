"""SQLite (WAL) data access layer for viblivion-qa."""

from __future__ import annotations

import json
import os
import sqlite3
import threading
import time
from collections import OrderedDict
from collections.abc import Callable, Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from vibqa.console_errors import ref_error_count
from vibqa.procinfo import ProcState, own_process_identity, probe_process
from vibqa.sandbox import is_retail_oracle_stale

VALID_SCENARIO_STATUSES = ("confirmed", "unconfirmed", "needs_work", "invalid")
VALID_CLASSIFICATION_STATUSES = ("MATCH", "INTENTIONAL", "KNOWN_BUG", "NEW_DIFF", "REGRESSION")

# The only run_observations.detail_json keys list_comparisons reads. They are pulled out in SQL
# (one json_extract per row), which is several times cheaper than json.loads of the whole blob.
OBS_DETAIL_KEYS = (
    "ssim",
    "frame",
    "boxes",
    "match_pct",
    "comparable_visual_match_pct",
    "scene_match_pct",
    "hud_match_pct",
    "shift_compensated_match_pct",
    "frame_verdict",
    "summary_text",
)
# Upper bound on how long a cached comparison list is reused even if data_fingerprint() is
# unchanged (guards against edits it cannot see, e.g. two upserts of one pair in the same second).
CMP_CACHE_TTL_S = 60.0
CMP_CACHE_MAX_ENTRIES = 16
# H-127: a 'running' row with no recorded owner (written by older code) is treated as orphaned once
# it started this long ago. Scenario run timeouts are minutes, so this is far past any live run.
LEGACY_RUN_STALE_AFTER_S = 3 * 3600

SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS builds (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    engine_kind TEXT NOT NULL CHECK (engine_kind IN ('retail', 'viblivion')),
    git_sha TEXT NOT NULL DEFAULT '',
    branch TEXT NOT NULL DEFAULT '',
    pr_number INTEGER,
    label TEXT NOT NULL DEFAULT '',
    exe_path TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'ready',
    pe_audit_json TEXT NOT NULL DEFAULT '{}',
    meta_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS scenarios (
    name TEXT PRIMARY KEY,
    subsystem TEXT NOT NULL,
    intent TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL CHECK (status IN ('confirmed', 'unconfirmed', 'needs_work', 'invalid')),
    exit_frame INTEGER NOT NULL,
    shot_frames_json TEXT NOT NULL DEFAULT '[]',
    world_anchor_frame INTEGER NOT NULL DEFAULT 0,
    owner_note TEXT NOT NULL DEFAULT '',
    script_sha256 TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    build_id INTEGER REFERENCES builds(id),
    engine_kind TEXT NOT NULL CHECK (engine_kind IN ('retail', 'viblivion')),
    scenario_name TEXT NOT NULL REFERENCES scenarios(name),
    mode TEXT NOT NULL DEFAULT 'render',
    status TEXT NOT NULL DEFAULT 'pending',
    exit_code INTEGER,
    frames_run INTEGER NOT NULL DEFAULT 0,
    world_entered_frame INTEGER,
    premise_ok INTEGER NOT NULL DEFAULT 0,
    stuck_warning TEXT NOT NULL DEFAULT '',
    host_clean INTEGER NOT NULL DEFAULT 1,
    summary_json TEXT NOT NULL DEFAULT '{}',
    artifact_dir TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE INDEX IF NOT EXISTS idx_runs_scenario_engine ON runs(scenario_name, engine_kind, id DESC);
CREATE INDEX IF NOT EXISTS idx_runs_build ON runs(build_id, id DESC);

CREATE TABLE IF NOT EXISTS artifacts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    kind TEXT NOT NULL,
    frame INTEGER,
    rel_path TEXT NOT NULL,
    sha256 TEXT NOT NULL,
    width INTEGER,
    height INTEGER,
    meta_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_artifacts_sha ON artifacts(sha256);
CREATE INDEX IF NOT EXISTS idx_artifacts_run_kind ON artifacts(run_id, kind, frame);

CREATE TABLE IF NOT EXISTS finding_signatures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    scenario_name TEXT NOT NULL,
    layer TEXT NOT NULL,
    metric TEXT NOT NULL,
    region_key TEXT NOT NULL DEFAULT 'global',
    UNIQUE(scenario_name, layer, metric, region_key)
);

CREATE TABLE IF NOT EXISTS classifications (
    signature_id INTEGER PRIMARY KEY REFERENCES finding_signatures(id) ON DELETE CASCADE,
    status TEXT NOT NULL CHECK (status IN ('MATCH', 'INTENTIONAL', 'KNOWN_BUG', 'NEW_DIFF', 'REGRESSION')),
    max_delta REAL,
    note TEXT NOT NULL DEFAULT '',
    pr_url TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS run_observations (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    baseline_run_id INTEGER REFERENCES runs(id),
    signature_id INTEGER NOT NULL REFERENCES finding_signatures(id) ON DELETE CASCADE,
    observed_value REAL NOT NULL,
    effective_status TEXT NOT NULL CHECK (
        effective_status IN ('MATCH', 'INTENTIONAL', 'KNOWN_BUG', 'NEW_DIFF', 'REGRESSION')
    ),
    detail_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_observations_run ON run_observations(run_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_observations_signature ON run_observations(signature_id, id DESC);

CREATE TABLE IF NOT EXISTS jobs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'queued' CHECK (
        status IN ('queued', 'running', 'done', 'failed', 'cancelled')
    ),
    priority INTEGER NOT NULL DEFAULT 50,
    worker_pid INTEGER,
    created_at TEXT NOT NULL,
    started_at TEXT,
    finished_at TEXT,
    error TEXT NOT NULL DEFAULT ''
);

CREATE INDEX IF NOT EXISTS idx_jobs_queue ON jobs(status, priority DESC, id ASC);

CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS doctor_snapshots (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ok INTEGER NOT NULL,
    checks_json TEXT NOT NULL,
    created_at TEXT NOT NULL
);

-- CLI batch commands (sweep, compare-builds) that run outside the job queue (H-32).
-- updated_at is refreshed every few seconds while the process lives, so a batch whose
-- process died is shown as stalled instead of running forever.
CREATE TABLE IF NOT EXISTS batches (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT '',
    pid INTEGER,
    status TEXT NOT NULL DEFAULT 'running',
    total INTEGER NOT NULL DEFAULT 0,
    done INTEGER NOT NULL DEFAULT 0,
    failed INTEGER NOT NULL DEFAULT 0,
    params_json TEXT NOT NULL DEFAULT '{}',
    last_item TEXT NOT NULL DEFAULT '',
    started_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    finished_at TEXT
);

CREATE TABLE IF NOT EXISTS worker_heartbeats (
    worker_pid INTEGER PRIMARY KEY,
    state TEXT NOT NULL DEFAULT 'idle',
    current_job_id INTEGER,
    phase TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS comparison_summaries (
    baseline_run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    candidate_run_id INTEGER NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
    scenario_name TEXT NOT NULL,
    headline_pct REAL,
    visual_pct REAL,
    state_memory_pct REAL,
    audio_config_pct REAL,
    stability_rhi_pct REAL,
    comparable_coverage_pct REAL,
    hard_gate_failed INTEGER NOT NULL DEFAULT 0,
    verdict_label TEXT NOT NULL DEFAULT '',
    scorecard_json TEXT NOT NULL DEFAULT '{}',
    updated_at TEXT NOT NULL,
    PRIMARY KEY (baseline_run_id, candidate_run_id)
);

-- WebUI reads (additive, safe on an existing DB).
CREATE INDEX IF NOT EXISTS idx_cmp_summaries_candidate ON comparison_summaries(candidate_run_id);
CREATE INDEX IF NOT EXISTS idx_runs_status ON runs(status);
CREATE INDEX IF NOT EXISTS idx_runs_engine_recent ON runs(engine_kind, id DESC);
CREATE INDEX IF NOT EXISTS idx_runs_finished_status ON runs(finished_at, status);
CREATE INDEX IF NOT EXISTS idx_obs_pair_time ON run_observations(run_id, baseline_run_id, created_at);
CREATE INDEX IF NOT EXISTS idx_summary_time ON comparison_summaries(updated_at);
"""


_EVENT_KEEP = 4_000
_OLD_EVENTS = f"""
    SELECT id FROM events
    WHERE id <= (SELECT id FROM events ORDER BY id DESC LIMIT 1 OFFSET {_EVENT_KEEP})
    ORDER BY id LIMIT
"""
SCHEMA_SQL += f"""
CREATE TRIGGER IF NOT EXISTS events_roll AFTER INSERT ON events BEGIN
    DELETE FROM events WHERE id IN ({_OLD_EVENTS} 4);
END;
"""


def drain_event_log(path: Path, delete_sql: str, batch: int, stop: threading.Event) -> None:
    """Catch up once after upgrading. Never wait on or monopolize the writer lock."""
    with closing(sqlite3.connect(path, timeout=0, isolation_level=None)) as conn:
        conn.execute("PRAGMA busy_timeout=0")
        while not stop.is_set():
            try:
                if conn.execute(delete_sql, (batch,)).rowcount < batch:
                    break
            except sqlite3.OperationalError as exc:
                if exc.sqlite_errorcode & 0xFF != sqlite3.SQLITE_BUSY:
                    raise
            stop.wait(0.05)
        try:
            if conn.execute("PRAGMA auto_vacuum").fetchone()[0] == 2:
                conn.execute("PRAGMA incremental_vacuum(128)").fetchall()
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode & 0xFF != sqlite3.SQLITE_BUSY:
                raise


def utc_now() -> str:
    """Return an ISO-8601 UTC timestamp."""
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def _configure_conn(conn: sqlite3.Connection, *, initializing: bool = False) -> sqlite3.Connection:
    conn.row_factory = sqlite3.Row
    # Enabling WAL itself allocates the first page of a fresh database.
    if initializing and conn.execute("PRAGMA page_count").fetchone()[0] == 0:
        conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA synchronous=NORMAL")
    conn.execute("PRAGMA busy_timeout=30000")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


class Database:
    """Thread- and multi-process-safe SQLite DAL using WAL and BEGIN IMMEDIATE."""

    def __init__(self, db_path: Path) -> None:
        self.db_path = Path(db_path)
        # In-process read caches for the WebUI (see list_comparisons). Each Database instance owns
        # its own; nothing is shared between processes, so writers elsewhere need no changes.
        self._cache_lock = threading.Lock()
        self._cmp_build_lock = threading.Lock()
        self._obs_cache: dict[str, Any] = {"count": 0, "max_id": 0, "rows": []}
        self._cmp_cache: OrderedDict[tuple[Any, ...], tuple[tuple[Any, ...], float, list[dict[str, Any]]]] = (
            OrderedDict()
        )

    @contextmanager
    def connect(self, *, initializing: bool = False) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.db_path, timeout=30.0, isolation_level=None)
        try:
            _configure_conn(conn, initializing=initializing)
            yield conn
        finally:
            conn.close()

    def init_schema(self) -> None:
        with self.connect(initializing=True) as conn:
            conn.executescript(SCHEMA_SQL)
            self._ensure_run_owner_columns(conn)

    # Columns added after the first schema. Each is added once with a guarded ALTER, so an
    # existing DB (and processes still running older code, which simply never set them) keep working.
    RUN_OWNER_COLUMNS = (("owner_pid", "INTEGER"), ("owner_started", "INTEGER"))

    def _ensure_run_owner_columns(self, conn: sqlite3.Connection) -> None:
        """H-127: runs.owner_pid / owner_started record which process owns a 'running' row."""
        if getattr(self, "_run_owner_cols_ok", False):
            return
        have = {str(r["name"]) for r in conn.execute("PRAGMA table_info(runs)").fetchall()}
        for col, decl in self.RUN_OWNER_COLUMNS:
            if col in have:
                continue
            try:
                conn.execute(f"ALTER TABLE runs ADD COLUMN {col} {decl}")
            except sqlite3.OperationalError as exc:
                if "duplicate column" not in str(exc).lower():  # another process added it first
                    raise
        self._run_owner_cols_ok = True

    def drain_old_events(self, stop: threading.Event) -> None:
        drain_event_log(self.db_path, f"DELETE FROM events WHERE id IN ({_OLD_EVENTS} ?)", 64, stop)

    def emit_event(self, topic: str, payload: dict[str, Any]) -> int:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    "INSERT INTO events(topic, payload_json, created_at) VALUES (?, ?, ?)",
                    (topic, json.dumps(payload), now),
                )
                conn.execute("COMMIT")
                return int(cur.lastrowid or 0)
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def fetch_events_since(self, last_id: int, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT id, topic, payload_json, created_at FROM events WHERE id > ? ORDER BY id ASC LIMIT ?",
                (last_id, limit),
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            out.append(
                {
                    "id": r["id"],
                    "topic": r["topic"],
                    "payload": json.loads(r["payload_json"]),
                    "created_at": r["created_at"],
                }
            )
        return out

    def max_event_id(self) -> int:
        with self.connect() as conn:
            row = conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM events").fetchone()
        return int(row["m"]) if row else 0

    def sync_scenarios_from_index(self, entries: list[dict[str, Any]]) -> int:
        """Upsert scenarios from index.json without overwriting existing WebUI review statuses."""
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                for entry in entries:
                    conn.execute(
                        """
                        INSERT INTO scenarios(
                            name, subsystem, intent, status, exit_frame,
                            shot_frames_json, world_anchor_frame, owner_note,
                            script_sha256, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        ON CONFLICT(name) DO UPDATE SET
                            subsystem = excluded.subsystem,
                            intent = excluded.intent,
                            exit_frame = excluded.exit_frame,
                            shot_frames_json = excluded.shot_frames_json,
                            world_anchor_frame = excluded.world_anchor_frame,
                            script_sha256 = excluded.script_sha256,
                            updated_at = excluded.updated_at
                        """,
                        (
                            entry["name"],
                            entry["subsystem"],
                            entry.get("intent", ""),
                            entry.get("status", "confirmed"),
                            int(entry["exit_frame"]),
                            json.dumps(entry.get("shot_frames", [])),
                            int(entry.get("world_anchor_frame", 0)),
                            entry.get("owner_note", ""),
                            entry.get("source_sha256", ""),
                            now,
                        ),
                    )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return len(entries)

    def list_scenarios(self, status: str | None = None, subsystem: str | None = None) -> list[dict[str, Any]]:
        sql = "SELECT * FROM scenarios WHERE 1=1"
        params: list[Any] = []
        if status:
            sql += " AND status = ?"
            params.append(status)
        if subsystem:
            sql += " AND subsystem = ?"
            params.append(subsystem)
        sql += " ORDER BY name ASC"
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_scenario(r) for r in rows]

    def get_scenario(self, name: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM scenarios WHERE name = ?", (name,)).fetchone()
        return self._row_to_scenario(row) if row else None

    def update_scenario_status(self, name: str, status: str, owner_note: str | None = None) -> dict[str, Any]:
        if status not in VALID_SCENARIO_STATUSES:
            raise ValueError(f"Invalid scenario status: {status}")
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if owner_note is None:
                    cur = conn.execute(
                        "UPDATE scenarios SET status = ?, updated_at = ? WHERE name = ?",
                        (status, now, name),
                    )
                else:
                    cur = conn.execute(
                        "UPDATE scenarios SET status = ?, owner_note = ?, updated_at = ? WHERE name = ?",
                        (status, owner_note, now, name),
                    )
                if cur.rowcount == 0:
                    raise KeyError(f"Scenario not found: {name}")
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        self.emit_event("scenario_status", {"name": name, "status": status})
        updated = self.get_scenario(name)
        assert updated is not None
        return updated

    @staticmethod
    def _row_to_scenario(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "name": row["name"],
            "subsystem": row["subsystem"],
            "intent": row["intent"],
            "status": row["status"],
            "exit_frame": row["exit_frame"],
            "shot_frames": json.loads(row["shot_frames_json"]),
            "world_anchor_frame": row["world_anchor_frame"],
            "owner_note": row["owner_note"],
            "script_sha256": row["script_sha256"],
            "updated_at": row["updated_at"],
        }

    def create_build(
        self,
        *,
        engine_kind: str,
        git_sha: str = "",
        branch: str = "",
        pr_number: int | None = None,
        label: str = "",
        exe_path: str = "",
        status: str = "ready",
        pe_audit: dict[str, Any] | None = None,
        meta: dict[str, Any] | None = None,
    ) -> int:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    INSERT INTO builds(
                        engine_kind, git_sha, branch, pr_number, label, exe_path,
                        status, pe_audit_json, meta_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        engine_kind,
                        git_sha,
                        branch,
                        pr_number,
                        label,
                        exe_path,
                        status,
                        json.dumps(pe_audit or {}),
                        json.dumps(meta or {}),
                        now,
                    ),
                )
                conn.execute("COMMIT")
                return int(cur.lastrowid or 0)
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def run_perf_rows(self) -> list[dict[str, Any]]:
        """Every run's time span plus the fields real-fps history needs (H-42), without full summaries."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT id, scenario_name, engine_kind, build_id, status, started_at, finished_at, frames_run,
                    json_extract(summary_json, '$.wall_seconds') AS wall_seconds,
                    json_extract(summary_json, '$.throughput.real_fps') AS real_fps,
                    json_extract(summary_json, '$.throughput.fps_p10') AS fps_p10,
                    json_extract(summary_json, '$.harness_mode') AS harness_mode,
                    json_extract(summary_json, '$.capture_inputs.frame_ms') AS frame_ms
                FROM runs
                ORDER BY id
                """
            ).fetchall()
        out = []
        for r in rows:
            tp = {k: r[k] for k in ("real_fps", "fps_p10") if r[k] is not None}
            mode = r["harness_mode"] or ""
            # H-44: Retail captured with another per-frame sleep runs at another speed.
            if r["frame_ms"] is not None:
                mode = f"{mode} frame_ms={r['frame_ms']}".strip()
            out.append(
                {
                    "id": r["id"],
                    "scenario_name": r["scenario_name"],
                    "engine_kind": r["engine_kind"],
                    "build_id": r["build_id"],
                    "status": r["status"],
                    "started_at": r["started_at"],
                    "finished_at": r["finished_at"],
                    "frames_run": r["frames_run"],
                    "summary": {
                        "wall_seconds": r["wall_seconds"],
                        "throughput": tp,
                        "harness_mode": mode,
                    },
                }
            )
        return out

    def list_builds(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM builds ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [
            {
                "id": r["id"],
                "engine_kind": r["engine_kind"],
                "git_sha": r["git_sha"],
                "branch": r["branch"],
                "pr_number": r["pr_number"],
                "label": r["label"],
                "exe_path": r["exe_path"],
                "status": r["status"],
                "pe_audit": json.loads(r["pe_audit_json"]),
                "meta": json.loads(r["meta_json"]),
                "created_at": r["created_at"],
            }
            for r in rows
        ]

    def create_run(
        self,
        *,
        build_id: int | None,
        engine_kind: str,
        scenario_name: str,
        mode: str = "render",
        status: str = "running",
        artifact_dir: str = "",
    ) -> int:
        now = utc_now()
        # The calling process owns the row until finish_run (H-127): reap_orphaned_runs cancels
        # a 'running' row once this exact process (pid + creation time) is gone.
        owner_pid, owner_started = own_process_identity()
        with self.connect() as conn:
            self._ensure_run_owner_columns(conn)
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    INSERT INTO runs(
                        build_id, engine_kind, scenario_name, mode, status, artifact_dir, started_at,
                        owner_pid, owner_started
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        build_id,
                        engine_kind,
                        scenario_name,
                        mode,
                        status,
                        artifact_dir,
                        now,
                        owner_pid,
                        owner_started,
                    ),
                )
                conn.execute("COMMIT")
                return int(cur.lastrowid or 0)
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def update_run_progress(
        self,
        run_id: int,
        *,
        frames_run: int,
        world_entered_frame: int | None = None,
        summary: dict[str, Any] | None = None,
    ) -> None:
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if summary is None:
                    conn.execute(
                        """
                        UPDATE runs SET
                            frames_run = ?,
                            world_entered_frame = COALESCE(?, world_entered_frame)
                        WHERE id = ?
                        """,
                        (frames_run, world_entered_frame, run_id),
                    )
                else:
                    conn.execute(
                        """
                        UPDATE runs SET
                            frames_run = ?,
                            world_entered_frame = COALESCE(?, world_entered_frame),
                            summary_json = ?
                        WHERE id = ?
                        """,
                        (frames_run, world_entered_frame, json.dumps(summary), run_id),
                    )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def active_runs(self) -> list[dict[str, Any]]:
        """Return currently running runs enriched with latest shot sha and target exit_frame."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT r.*, s.exit_frame AS target_exit_frame,
                    (
                        SELECT a.sha256 FROM artifacts a
                        WHERE a.run_id = r.id AND a.kind = 'shot_png'
                        ORDER BY a.id DESC LIMIT 1
                    ) AS latest_shot_sha,
                    (
                        SELECT COUNT(*) FROM artifacts a
                        WHERE a.run_id = r.id AND a.kind = 'shot_png'
                    ) AS shots_captured
                FROM runs r
                LEFT JOIN scenarios s ON s.name = r.scenario_name
                WHERE r.status = 'running'
                ORDER BY r.id DESC
                """
            ).fetchall()
        out: list[dict[str, Any]] = []
        for r in rows:
            item = self._row_to_run(r)
            item["target_exit_frame"] = r["target_exit_frame"]
            item["latest_shot_sha"] = r["latest_shot_sha"]
            item["shots_captured"] = int(r["shots_captured"] or 0)
            out.append(item)
        return out

    def reap_orphaned_runs(
        self,
        *,
        legacy_stale_after_s: int = LEGACY_RUN_STALE_AFTER_S,
        probe: Callable[[int], tuple[ProcState, int | None]] = probe_process,
        emit: bool = True,
    ) -> list[dict[str, Any]]:
        """Cancel 'running' runs whose owning process is gone (H-127). Returns the reaped runs.

        A run with a recorded owner is reaped only when that pid no longer runs, or now belongs to
        a process with a different creation time (pid reuse). A live owner is never reaped,
        however long the run takes. A legacy row (no owner recorded, written by older code) is
        reaped once it started more than legacy_stale_after_s ago.
        """
        with self.connect() as conn:
            self._ensure_run_owner_columns(conn)
            rows = conn.execute(
                """
                SELECT id, scenario_name, engine_kind, started_at, owner_pid, owner_started, summary_json
                FROM runs WHERE status = 'running'
                """
            ).fetchall()
        if not rows:
            return []
        now_dt = datetime.now(UTC)
        doomed: list[tuple[sqlite3.Row, str]] = []
        for r in rows:
            pid = r["owner_pid"]
            if pid is not None:
                state, started = probe(int(pid))
                if state == "dead":
                    doomed.append((r, f"orphaned: owner process {pid} is gone"))
                elif started is not None and r["owner_started"] is not None and int(started) != int(
                    r["owner_started"]
                ):
                    doomed.append((r, f"orphaned: owner pid {pid} now belongs to another process"))
                continue
            try:
                started_dt = datetime.fromisoformat(str(r["started_at"]))
                if started_dt.tzinfo is None:
                    started_dt = started_dt.replace(tzinfo=UTC)
                age_s = (now_dt - started_dt).total_seconds()
            except ValueError:
                age_s = float(legacy_stale_after_s + 1)
            if age_s > legacy_stale_after_s:
                doomed.append(
                    (r, f"orphaned: no owner recorded and still running after {age_s / 3600:.1f} h")
                )
        if not doomed:
            return []
        now = utc_now()
        reaped: list[dict[str, Any]] = []
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                for r, note in doomed:
                    try:
                        summary = json.loads(r["summary_json"] or "{}")
                    except ValueError:
                        summary = {}
                    if not isinstance(summary, dict):
                        summary = {}
                    summary.update({"orphaned": True, "orphan_note": note, "reaped_at": now})
                    # status = 'running' again: a run that finished since the SELECT keeps its result.
                    cur = conn.execute(
                        """
                        UPDATE runs SET status = 'cancelled', stuck_warning = ?, summary_json = ?,
                            finished_at = ?
                        WHERE id = ? AND status = 'running'
                        """,
                        (note, json.dumps(summary), now, int(r["id"])),
                    )
                    if cur.rowcount:
                        reaped.append(
                            {
                                "run_id": int(r["id"]),
                                "scenario": str(r["scenario_name"]),
                                "engine": str(r["engine_kind"]),
                                "owner_pid": r["owner_pid"],
                                "note": note,
                            }
                        )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        if emit:
            for item in reaped:
                # run_finished is what the Board, Queue and Runs pages already refresh on.
                self.emit_event(
                    "run_finished",
                    {
                        "run_id": item["run_id"],
                        "scenario": item["scenario"],
                        "status": "cancelled",
                        "orphaned": True,
                        "note": item["note"],
                    },
                )
        return reaped

    def finish_run(
        self,
        run_id: int,
        *,
        status: str,
        exit_code: int | None = None,
        frames_run: int = 0,
        world_entered_frame: int | None = None,
        premise_ok: bool = False,
        stuck_warning: str = "",
        host_clean: bool = True,
        summary: dict[str, Any] | None = None,
        artifact_dir: str | None = None,
    ) -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    UPDATE runs SET
                        status = ?, exit_code = ?, frames_run = ?, world_entered_frame = ?,
                        premise_ok = ?, stuck_warning = ?, host_clean = ?, summary_json = ?,
                        artifact_dir = COALESCE(?, artifact_dir), finished_at = ?
                    WHERE id = ?
                    """,
                    (
                        status,
                        exit_code,
                        frames_run,
                        world_entered_frame,
                        int(premise_ok),
                        stuck_warning,
                        int(host_clean),
                        json.dumps(summary or {}),
                        artifact_dir,
                        now,
                        run_id,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def merge_run_summary(self, run_id: int, fields: dict[str, Any]) -> bool:
        """Add keys to a finished run's summary (H-136 backfill); never touches a running run."""
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT summary_json FROM runs WHERE id = ? AND status != 'running'", (run_id,)
                ).fetchone()
                if row is None:
                    conn.execute("ROLLBACK")
                    return False
                try:
                    summary = json.loads(row["summary_json"] or "{}")
                except ValueError:
                    summary = {}
                if not isinstance(summary, dict):
                    summary = {}
                summary.update(fields)
                conn.execute(
                    "UPDATE runs SET summary_json = ? WHERE id = ? AND status != 'running'",
                    (json.dumps(summary), run_id),
                )
                conn.execute("COMMIT")
                return True
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def add_artifact(
        self,
        *,
        run_id: int,
        kind: str,
        rel_path: str,
        sha256: str,
        frame: int | None = None,
        width: int | None = None,
        height: int | None = None,
        meta: dict[str, Any] | None = None,
    ) -> int:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    INSERT INTO artifacts(
                        run_id, kind, frame, rel_path, sha256, width, height, meta_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (run_id, kind, frame, rel_path, sha256, width, height, json.dumps(meta or {}), now),
                )
                conn.execute("COMMIT")
                return int(cur.lastrowid or 0)
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def get_artifact_by_sha(self, sha256: str) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                "SELECT * FROM artifacts WHERE sha256 = ? ORDER BY id DESC LIMIT 1",
                (sha256,),
            ).fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "run_id": row["run_id"],
            "kind": row["kind"],
            "frame": row["frame"],
            "rel_path": row["rel_path"],
            "sha256": row["sha256"],
            "width": row["width"],
            "height": row["height"],
            "meta": json.loads(row["meta_json"]),
            "created_at": row["created_at"],
        }

    def list_runs(
        self,
        *,
        scenario_name: str | None = None,
        engine_kind: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        sql = "SELECT * FROM runs WHERE 1=1"
        params: list[Any] = []
        if scenario_name:
            sql += " AND scenario_name = ?"
            params.append(scenario_name)
        if engine_kind:
            sql += " AND engine_kind = ?"
            params.append(engine_kind)
        sql += " ORDER BY id DESC LIMIT ?"
        params.append(limit)
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [self._row_to_run(r) for r in rows]

    def last_shots(self, run_ids: list[int]) -> dict[int, str]:
        """One indexed lookup per tile, without loading the full list of artifacts."""
        if not run_ids:
            return {}
        marks = ",".join("?" for _ in run_ids)
        with self.connect() as conn:
            rows = conn.execute(
                f"""SELECT r.id, (SELECT sha256 FROM artifacts a
                     WHERE a.run_id = r.id AND a.kind = 'shot_png'
                     ORDER BY frame DESC, id DESC LIMIT 1) AS sha
                   FROM runs r WHERE r.id IN ({marks})""", run_ids,
            )
            return {row["id"]: row["sha"] for row in rows if row["sha"]}

    def get_run(self, run_id: int) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            if not row:
                return None
            arts = conn.execute(
                "SELECT * FROM artifacts WHERE run_id = ? ORDER BY frame ASC, id ASC",
                (run_id,),
            ).fetchall()
        data = self._row_to_run(row)
        data["artifacts"] = [
            {
                "id": a["id"],
                "kind": a["kind"],
                "frame": a["frame"],
                "rel_path": a["rel_path"],
                "sha256": a["sha256"],
                "width": a["width"],
                "height": a["height"],
                "meta": json.loads(a["meta_json"]),
            }
            for a in arts
        ]
        return data

    @staticmethod
    def _row_to_run(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "build_id": row["build_id"],
            "engine_kind": row["engine_kind"],
            "scenario_name": row["scenario_name"],
            "mode": row["mode"],
            "status": row["status"],
            "exit_code": row["exit_code"],
            "frames_run": row["frames_run"],
            "world_entered_frame": row["world_entered_frame"],
            "premise_ok": bool(row["premise_ok"]),
            "stuck_warning": row["stuck_warning"],
            "host_clean": bool(row["host_clean"]),
            "summary": json.loads(row["summary_json"]),
            "artifact_dir": row["artifact_dir"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
            "owner_pid": row["owner_pid"] if "owner_pid" in row.keys() else None,
        }

    def get_or_create_signature(
        self,
        *,
        scenario_name: str,
        layer: str,
        metric: str,
        region_key: str = "global",
    ) -> int:
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO finding_signatures(scenario_name, layer, metric, region_key)
                    VALUES (?, ?, ?, ?)
                    ON CONFLICT(scenario_name, layer, metric, region_key) DO NOTHING
                    """,
                    (scenario_name, layer, metric, region_key),
                )
                row = conn.execute(
                    """
                    SELECT id FROM finding_signatures
                    WHERE scenario_name = ? AND layer = ? AND metric = ? AND region_key = ?
                    """,
                    (scenario_name, layer, metric, region_key),
                ).fetchone()
                conn.execute("COMMIT")
                assert row is not None
                return int(row["id"])
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def classify_signature(
        self,
        signature_id: int,
        *,
        status: str,
        max_delta: float | None = None,
        note: str = "",
        pr_url: str = "",
    ) -> dict[str, Any]:
        if status not in VALID_CLASSIFICATION_STATUSES:
            raise ValueError(f"Invalid classification status: {status}")
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                sig = conn.execute(
                    "SELECT * FROM finding_signatures WHERE id = ?",
                    (signature_id,),
                ).fetchone()
                if not sig:
                    raise KeyError(f"Signature not found: {signature_id}")
                conn.execute(
                    """
                    INSERT INTO classifications(signature_id, status, max_delta, note, pr_url, updated_at)
                    VALUES (?, ?, ?, ?, ?, ?)
                    ON CONFLICT(signature_id) DO UPDATE SET
                        status = excluded.status,
                        max_delta = excluded.max_delta,
                        note = excluded.note,
                        pr_url = excluded.pr_url,
                        updated_at = excluded.updated_at
                    """,
                    (signature_id, status, max_delta, note, pr_url, now),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        self.emit_event("ledger_classified", {"signature_id": signature_id, "status": status})
        rows = self.list_ledger(signature_id=signature_id)
        return rows[0]

    def get_classifications_map(self, signature_ids: list[int] | set[int]) -> dict[int, dict[str, Any]]:
        """Fetch current classification rows for a batch of signature IDs in one query."""
        ids = sorted({int(x) for x in signature_ids if x is not None})
        if not ids:
            return {}
        placeholders = ",".join("?" for _ in ids)
        with self.connect() as conn:
            rows = conn.execute(
                f"""
                SELECT signature_id, status, max_delta, note, pr_url, updated_at
                FROM classifications
                WHERE signature_id IN ({placeholders})
                """,
                tuple(ids),
            ).fetchall()
        return {
            int(r["signature_id"]): {
                "status": str(r["status"]),
                "max_delta": float(r["max_delta"]) if r["max_delta"] is not None else None,
                "note": str(r["note"] or ""),
                "pr_url": str(r["pr_url"] or ""),
                "updated_at": str(r["updated_at"] or ""),
            }
            for r in rows
        }

    def evaluate_observation(
        self,
        signature_id: int,
        observed_value: float,
        default_threshold: float,
    ) -> str:
        """Apply scoped waiver thresholds for MATCH/INTENTIONAL/KNOWN_BUG/NEW_DIFF/REGRESSION."""
        if observed_value <= default_threshold:
            return "MATCH"
        with self.connect() as conn:
            cls_row = conn.execute(
                "SELECT status, max_delta FROM classifications WHERE signature_id = ?",
                (signature_id,),
            ).fetchone()
        if cls_row is None:
            return "NEW_DIFF"
        status = str(cls_row["status"])
        max_delta = cls_row["max_delta"]
        if status == "INTENTIONAL":
            if max_delta is not None and observed_value > float(max_delta):
                return "REGRESSION"
            return "INTENTIONAL"
        if status == "KNOWN_BUG":
            if max_delta is not None and observed_value > float(max_delta):
                return "REGRESSION"
            return "KNOWN_BUG"
        if status == "REGRESSION":
            return "REGRESSION"
        return "NEW_DIFF"

    def record_observation(
        self,
        *,
        run_id: int,
        baseline_run_id: int | None,
        signature_id: int,
        observed_value: float,
        default_threshold: float,
        detail: dict[str, Any] | None = None,
    ) -> str:
        effective = self.evaluate_observation(signature_id, observed_value, default_threshold)
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO run_observations(
                        run_id, baseline_run_id, signature_id, observed_value,
                        effective_status, detail_json, created_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id,
                        baseline_run_id,
                        signature_id,
                        observed_value,
                        effective,
                        json.dumps(detail or {}),
                        now,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        return effective

    def upsert_comparison_summary(
        self,
        *,
        baseline_run_id: int,
        candidate_run_id: int,
        scenario_name: str,
        scorecard: dict[str, Any],
    ) -> None:
        """Persist computed multi-track scorecard for a Retail vs viblivion pair."""
        # Comparisons can finish within the same second, including recomputes of older runs.
        now = datetime.now(UTC).isoformat()
        tracks = scorecard.get("tracks") or {}
        visual_pct = tracks.get("visual", {}).get("pct")
        state_pct = tracks.get("state_memory", {}).get("pct")
        audio_pct = tracks.get("audio_config", {}).get("pct")
        stab_pct = tracks.get("stability_rhi", {}).get("pct")
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO comparison_summaries(
                        baseline_run_id, candidate_run_id, scenario_name,
                        headline_pct, visual_pct, state_memory_pct,
                        audio_config_pct, stability_rhi_pct, comparable_coverage_pct,
                        hard_gate_failed, verdict_label, scorecard_json, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(baseline_run_id, candidate_run_id) DO UPDATE SET
                        scenario_name = excluded.scenario_name,
                        headline_pct = excluded.headline_pct,
                        visual_pct = excluded.visual_pct,
                        state_memory_pct = excluded.state_memory_pct,
                        audio_config_pct = excluded.audio_config_pct,
                        stability_rhi_pct = excluded.stability_rhi_pct,
                        comparable_coverage_pct = excluded.comparable_coverage_pct,
                        hard_gate_failed = excluded.hard_gate_failed,
                        verdict_label = excluded.verdict_label,
                        scorecard_json = excluded.scorecard_json,
                        updated_at = excluded.updated_at
                    """,
                    (
                        int(baseline_run_id),
                        int(candidate_run_id),
                        scenario_name,
                        scorecard.get("headline_pct"),
                        visual_pct,
                        state_pct,
                        audio_pct,
                        stab_pct,
                        scorecard.get("comparable_coverage_pct"),
                        1 if scorecard.get("hard_gate_failed") else 0,
                        str(scorecard.get("verdict_label") or ""),
                        json.dumps(scorecard),
                        now,
                    ),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def get_comparison_summary(
        self, baseline_run_id: int, candidate_run_id: int
    ) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT * FROM comparison_summaries
                WHERE baseline_run_id = ? AND candidate_run_id = ?
                """,
                (int(baseline_run_id), int(candidate_run_id)),
            ).fetchone()
        if not row:
            return None
        sc = json.loads(row["scorecard_json"] or "{}")
        return sc if isinstance(sc, dict) else {}

    def list_ledger(
        self,
        *,
        status: str | None = None,
        scenario_name: str | None = None,
        signature_id: int | None = None,
    ) -> list[dict[str, Any]]:
        sql = """
            SELECT
                fs.id AS signature_id,
                fs.scenario_name,
                fs.layer,
                fs.metric,
                fs.region_key,
                COALESCE(c.status, 'NEW_DIFF') AS status,
                c.max_delta,
                COALESCE(c.note, '') AS note,
                COALESCE(c.pr_url, '') AS pr_url,
                c.updated_at,
                (
                    SELECT ro.observed_value FROM run_observations ro
                    WHERE ro.signature_id = fs.id ORDER BY ro.id DESC LIMIT 1
                ) AS latest_value,
                (
                    SELECT ro.effective_status FROM run_observations ro
                    WHERE ro.signature_id = fs.id ORDER BY ro.id DESC LIMIT 1
                ) AS latest_effective_status
            FROM finding_signatures fs
            LEFT JOIN classifications c ON c.signature_id = fs.id
            WHERE 1=1
        """
        params: list[Any] = []
        if signature_id is not None:
            sql += " AND fs.id = ?"
            params.append(signature_id)
        if scenario_name:
            sql += " AND fs.scenario_name = ?"
            params.append(scenario_name)
        if status:
            sql += " AND COALESCE(c.status, 'NEW_DIFF') = ?"
            params.append(status)
        sql += " ORDER BY fs.id DESC"
        with self.connect() as conn:
            rows = conn.execute(sql, params).fetchall()
        return [dict(r) for r in rows]

    def enqueue_job(self, kind: str, payload: dict[str, Any] | None = None, priority: int = 50) -> int:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    INSERT INTO jobs(kind, payload_json, status, priority, created_at)
                    VALUES (?, ?, 'queued', ?, ?)
                    """,
                    (kind, json.dumps(payload or {}), priority, now),
                )
                job_id = int(cur.lastrowid or 0)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        self.emit_event("job_queued", {"job_id": job_id, "kind": kind})
        return job_id

    def claim_next_job(self, worker_pid: int) -> dict[str, Any] | None:
        """Atomically claim the highest-priority queued job inside BEGIN IMMEDIATE."""
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    """
                    SELECT * FROM jobs
                    WHERE status = 'queued'
                    ORDER BY priority DESC, id ASC
                    LIMIT 1
                    """
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT")
                    return None
                conn.execute(
                    "UPDATE jobs SET status = 'running', worker_pid = ?, started_at = ? WHERE id = ?",
                    (worker_pid, now, row["id"]),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        job = self._row_to_job(row)
        job["status"] = "running"
        job["worker_pid"] = worker_pid
        job["started_at"] = now
        self.emit_event("job_started", {"job_id": job["id"], "kind": job["kind"], "pid": worker_pid})
        return job

    def finish_job(self, job_id: int, *, status: str, error: str = "") -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    "UPDATE jobs SET status = ?, finished_at = ?, error = ? WHERE id = ?",
                    (status, now, error, job_id),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        self.emit_event("job_finished", {"job_id": job_id, "status": status, "error": error})

    def cancel_job(self, job_id: int) -> bool:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    UPDATE jobs SET status = 'cancelled', finished_at = ?
                    WHERE id = ? AND status IN ('queued', 'running')
                    """,
                    (now, job_id),
                )
                conn.execute("COMMIT")
                changed = cur.rowcount > 0
            except Exception:
                conn.execute("ROLLBACK")
                raise
        if changed:
            self.emit_event("job_cancelled", {"job_id": job_id})
        return changed

    def is_job_cancelled(self, job_id: int) -> bool:
        with self.connect() as conn:
            row = conn.execute("SELECT status FROM jobs WHERE id = ?", (job_id,)).fetchone()
        return row is not None and str(row["status"]) == "cancelled"

    def recover_orphaned_jobs(self, *, own_pid: int | None = None, live_within_s: int = 30) -> int:
        """Fail 'running' jobs whose worker is gone.

        A job is kept only while its worker_pid has a non-stopped heartbeat newer than
        live_within_s (heartbeats are written every 5s). That lets several workers share
        the queue: a starting worker must not fail jobs another live worker is running.
        own_pid is always treated as dead, since that process is the one starting up.
        """
        now = utc_now()
        cutoff = (datetime.now(UTC) - timedelta(seconds=live_within_s)).isoformat(timespec="seconds")
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    UPDATE jobs
                    SET status = 'failed', finished_at = ?, error = 'orphaned by worker restart'
                    WHERE status = 'running'
                      AND (
                        worker_pid IS NULL
                        OR worker_pid = ?
                        OR worker_pid NOT IN (
                            SELECT worker_pid FROM worker_heartbeats
                            WHERE state != 'stopped' AND updated_at >= ?
                        )
                      )
                    """,
                    (now, -1 if own_pid is None else int(own_pid), cutoff),
                )
                conn.execute("COMMIT")
                return int(cur.rowcount)
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def list_jobs(self, limit: int = 100) -> list[dict[str, Any]]:
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM jobs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [self._row_to_job(r) for r in rows]

    def job_counts(self) -> dict[str, int]:
        """Jobs per status (same as overview_summary()['job_counts'])."""
        with self.connect() as conn:
            rows = conn.execute("SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status").fetchall()
        return {r["status"]: int(r["cnt"]) for r in rows}

    @staticmethod
    def _row_to_job(row: sqlite3.Row) -> dict[str, Any]:
        return {
            "id": row["id"],
            "kind": row["kind"],
            "payload": json.loads(row["payload_json"]),
            "status": row["status"],
            "priority": row["priority"],
            "worker_pid": row["worker_pid"],
            "created_at": row["created_at"],
            "started_at": row["started_at"],
            "finished_at": row["finished_at"],
            "error": row["error"],
        }

    def save_doctor_snapshot(self, ok: bool, checks: list[dict[str, Any]]) -> int:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    "INSERT INTO doctor_snapshots(ok, checks_json, created_at) VALUES (?, ?, ?)",
                    (int(ok), json.dumps(checks), now),
                )
                conn.execute("COMMIT")
                snap_id = int(cur.lastrowid or 0)
            except Exception:
                conn.execute("ROLLBACK")
                raise
        self.emit_event("doctor_refreshed", {"id": snap_id, "ok": ok})
        return snap_id

    def latest_doctor_snapshot(self) -> dict[str, Any] | None:
        with self.connect() as conn:
            row = conn.execute("SELECT * FROM doctor_snapshots ORDER BY id DESC LIMIT 1").fetchone()
        if not row:
            return None
        return {
            "id": row["id"],
            "ok": bool(row["ok"]),
            "checks": json.loads(row["checks_json"]),
            "created_at": row["created_at"],
        }

    def upsert_worker_heartbeat(
        self,
        worker_pid: int,
        *,
        state: str = "idle",
        current_job_id: int | None = None,
        phase: str = "",
    ) -> None:
        """Persist current worker state without emitting SSE event noise."""
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                conn.execute(
                    """
                    INSERT INTO worker_heartbeats(worker_pid, state, current_job_id, phase, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                    ON CONFLICT(worker_pid) DO UPDATE SET
                        state = excluded.state,
                        current_job_id = excluded.current_job_id,
                        phase = excluded.phase,
                        updated_at = excluded.updated_at
                    """,
                    (int(worker_pid), state, current_job_id, phase, now),
                )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    # ---- CLI batches (H-32) -------------------------------------------------

    def create_batch(
        self, kind: str, *, label: str = "", total: int = 0, params: dict[str, Any] | None = None
    ) -> int:
        now = utc_now()
        with self.connect() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                cur = conn.execute(
                    """
                    INSERT INTO batches(kind, label, pid, status, total, params_json, started_at, updated_at)
                    VALUES (?, ?, ?, 'running', ?, ?, ?, ?)
                    """,
                    (kind, label, os.getpid(), int(total), json.dumps(params or {}), now, now),
                )
                batch_id = int(cur.lastrowid or 0)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        self.emit_event("batch_progress", {"batch_id": batch_id, "kind": kind, "status": "running"})
        return batch_id

    def update_batch(
        self,
        batch_id: int,
        *,
        done: int | None = None,
        failed: int | None = None,
        total: int | None = None,
        last_item: str | None = None,
        emit: bool = True,
    ) -> None:
        """Record progress (or, with no fields, just refresh updated_at as a heartbeat)."""
        sets = ["updated_at = ?"]
        vals: list[Any] = [utc_now()]
        for col, val in (("done", done), ("failed", failed), ("total", total), ("last_item", last_item)):
            if val is not None:
                sets.append(f"{col} = ?")
                vals.append(val)
        with self.connect() as conn:
            conn.execute(f"UPDATE batches SET {', '.join(sets)} WHERE id = ?", (*vals, int(batch_id)))
        if emit:
            self.emit_event(
                "batch_progress",
                {"batch_id": int(batch_id), "done": done, "failed": failed, "item": last_item or ""},
            )

    def finish_batch(self, batch_id: int, *, status: str) -> None:
        now = utc_now()
        with self.connect() as conn:
            conn.execute(
                "UPDATE batches SET status = ?, finished_at = ?, updated_at = ? WHERE id = ?",
                (status, now, now, int(batch_id)),
            )
        self.emit_event("batch_progress", {"batch_id": int(batch_id), "status": status})

    def list_batches(self, limit: int = 20, stale_after_s: int = 90) -> list[dict[str, Any]]:
        """Newest first. A 'running' batch with no heartbeat for stale_after_s is reported as 'stalled'."""
        with self.connect() as conn:
            rows = conn.execute("SELECT * FROM batches ORDER BY id DESC LIMIT ?", (int(limit),)).fetchall()
        now = datetime.now(UTC)
        out: list[dict[str, Any]] = []
        for r in rows:
            item = dict(r)
            item["params"] = json.loads(item.pop("params_json") or "{}")
            if item["status"] == "running":
                try:
                    age = (now - datetime.fromisoformat(str(item["updated_at"]))).total_seconds()
                except ValueError:
                    age = stale_after_s + 1
                if age > stale_after_s:
                    item["status"] = "stalled"
            out.append(item)
        return out

    def activity_counts(self, since_iso: str) -> dict[str, Any]:
        """Real totals for the Queue page (not limited by a fetch window)."""
        with self.connect() as conn:
            run_rows = conn.execute(
                """
                SELECT engine_kind, status, COUNT(*) AS cnt FROM runs
                WHERE finished_at IS NOT NULL AND finished_at >= ?
                GROUP BY engine_kind, status
                """,
                (since_iso,),
            ).fetchall()
            job_rows = conn.execute(
                """
                SELECT status, COUNT(*) AS cnt FROM jobs
                WHERE status IN ('queued', 'running') OR (finished_at IS NOT NULL AND finished_at >= ?)
                GROUP BY status
                """,
                (since_iso,),
            ).fetchall()
            cmp_cnt = conn.execute(
                "SELECT COUNT(*) FROM comparison_summaries WHERE updated_at >= ?", (since_iso,)
            ).fetchone()[0]
        runs: dict[str, dict[str, int]] = {}
        for r in run_rows:
            runs.setdefault(str(r["engine_kind"]), {})[str(r["status"])] = int(r["cnt"])
        ok = sum(v.get("ok", 0) for v in runs.values())
        failed = sum(c for v in runs.values() for s, c in v.items() if s != "ok")
        return {
            "since": since_iso,
            "runs_by_engine": runs,
            "runs_ok": ok,
            "runs_failed": failed,
            "jobs": {str(r["status"]): int(r["cnt"]) for r in job_rows},
            "comparisons": int(cmp_cnt),
        }

    def get_worker_status(self, stale_after_s: int = 15) -> dict[str, Any]:
        """Compute live worker liveness server-side in UTC.

        The top-level fields describe the most recently updated worker, as before.
        `workers` lists every online worker, and `running_job_ids` holds the jobs they
        are executing, so several worker processes can share the queue (H-27).
        """
        with self.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM worker_heartbeats ORDER BY updated_at DESC"
            ).fetchall()

        def _one(row: sqlite3.Row) -> dict[str, Any]:
            raw_ts = str(row["updated_at"])
            try:
                ts = datetime.fromisoformat(raw_ts)
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=UTC)
                age_s = max(0.0, (datetime.now(UTC) - ts).total_seconds())
            except ValueError:
                age_s = float(stale_after_s + 1)
            state = str(row["state"])
            online = state != "stopped" and age_s <= stale_after_s
            job_val = row["current_job_id"]
            return {
                "online": online,
                "pid": int(row["worker_pid"]),
                "state": state if online else "offline",
                "current_job_id": int(job_val) if (online and job_val is not None) else None,
                "phase": str(row["phase"]) if online else "",
                "updated_at": raw_ts,
                "age_s": round(age_s, 1),
            }

        if not rows:
            return {
                "online": False,
                "pid": None,
                "state": "offline",
                "current_job_id": None,
                "phase": "",
                "updated_at": None,
                "age_s": None,
                "workers": [],
                "online_count": 0,
                "running_job_ids": [],
            }
        all_w = [_one(r) for r in rows]
        live = [w for w in all_w if w["online"]]
        out = dict(live[0] if live else all_w[0])
        out["workers"] = live
        out["online_count"] = len(live)
        out["running_job_ids"] = [w["current_job_id"] for w in live if w["current_job_id"] is not None]
        return out

    def overview_summary(self) -> dict[str, Any]:
        with self.connect() as conn:
            sc_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM scenarios GROUP BY status"
            ).fetchall()
            scenario_counts = {r["status"]: int(r["cnt"]) for r in sc_rows}
            golden_count = conn.execute(
                """
                SELECT COUNT(DISTINCT scenario_name) AS cnt
                FROM runs WHERE engine_kind = 'retail' AND status = 'ok'
                """
            ).fetchone()["cnt"]
            vib_count = conn.execute(
                """
                SELECT COUNT(DISTINCT scenario_name) AS cnt
                FROM runs WHERE engine_kind = 'viblivion' AND status = 'ok'
                """
            ).fetchone()["cnt"]
            led_rows = conn.execute(
                """
                SELECT COALESCE(c.status, 'NEW_DIFF') AS eff, COUNT(*) AS cnt
                FROM finding_signatures fs
                LEFT JOIN classifications c ON c.signature_id = fs.id
                GROUP BY eff
                """
            ).fetchall()
            ledger_counts = {r["eff"]: int(r["cnt"]) for r in led_rows}
            job_rows = conn.execute(
                "SELECT status, COUNT(*) AS cnt FROM jobs GROUP BY status"
            ).fetchall()
            job_counts = {r["status"]: int(r["cnt"]) for r in job_rows}

        return {
            "scenario_counts": scenario_counts,
            "confirmed_total": scenario_counts.get("confirmed", 0),
            "retail_golden_covered": int(golden_count),
            "viblivion_covered": int(vib_count),
            "ledger_counts": ledger_counts,
            "job_counts": job_counts,
            "active_runs": self.active_runs(),
            "recent_runs": self.list_runs(limit=12),
            "triage_inbox": (
                self.list_ledger(status="REGRESSION") + self.list_ledger(status="NEW_DIFF")
            )[:25],
            "latest_doctor": self.latest_doctor_snapshot(),
        }

    @staticmethod
    def _live_effective_status(
        recorded_status: str,
        observed_value: float,
        cls_status: str | None,
        cls_max_delta: float | None,
    ) -> str:
        """Mirror evaluate_observation using the latest classification row."""
        if recorded_status == "MATCH":
            return "MATCH"
        if cls_status is None:
            return "NEW_DIFF"
        if cls_status in ("INTENTIONAL", "KNOWN_BUG"):
            if cls_max_delta is not None and observed_value > float(cls_max_delta):
                return "REGRESSION"
            return cls_status
        if cls_status == "REGRESSION":
            return "REGRESSION"
        return "NEW_DIFF"

    def data_fingerprint(self) -> tuple[Any, ...]:
        """Cheap summary of every table list_comparisons reads (about 10 ms on a 4k-run DB).

        Changes when a run is added, finishes or changes status, an observation, artifact, build or
        scenario is added, or a comparison summary / classification is written.
        """
        with self.connect() as conn:
            row = conn.execute(
                """
                SELECT
                    (SELECT COUNT(*) || ':' || COALESCE(MAX(id), 0)
                        || ':' || COALESCE(MAX(finished_at), '')
                        || ':' || COALESCE(SUM(status = 'running'), 0)
                        || ':' || COALESCE(SUM(status = 'ok'), 0)
                        FROM runs),
                    (SELECT COUNT(*) || ':' || COALESCE(MAX(id), 0) FROM run_observations),
                    (SELECT COUNT(*) || ':' || COALESCE(MAX(updated_at), '') FROM comparison_summaries),
                    (SELECT COUNT(*) || ':' || COALESCE(MAX(updated_at), '') FROM classifications),
                    (SELECT COALESCE(MAX(id), 0) FROM artifacts),
                    (SELECT COUNT(*) || ':' || COALESCE(MAX(id), 0)
                        || ':' || COALESCE(SUM(status = 'ready'), 0)
                        FROM builds),
                    (SELECT COUNT(*) || ':' || COALESCE(MAX(updated_at), '') FROM scenarios)
                """
            ).fetchone()
        return tuple(row)

    def _pair_times(self, scenario_name: str | None) -> dict[tuple[int, int], tuple[str, str]]:
        """Rank pairs from the covering index before reading any observation JSON."""
        with self.connect() as conn:
            rows = conn.execute(
                """
                SELECT p.baseline_run_id, p.run_id, p.latest, c.scenario_name
                FROM (
                    SELECT run_id, baseline_run_id, MAX(created_at) AS latest
                    FROM run_observations
                    GROUP BY run_id, baseline_run_id
                ) p
                JOIN runs c ON c.id = p.run_id
                JOIN runs b ON b.id = p.baseline_run_id
                WHERE c.engine_kind = 'viblivion' AND b.engine_kind = 'retail'
                  AND b.scenario_name = c.scenario_name
                  AND (? IS NULL OR c.scenario_name = ?)
                """,
                (scenario_name or None, scenario_name or None),
            )
            return {(r[0], r[1]): (r[2] or "", r[3]) for r in rows}

    def _observation_rows(self, candidates: set[int] | None = None) -> list[tuple[Any, ...]]:
        """Retail-vs-viblivion observation rows, oldest first, cached and extended incrementally.

        run_observations is append-only; a row count that does not match the cache plus the new
        rows (e.g. after a manual delete) forces a full reload.
        Row: (base_id, cand_id, signature_id, observed_value, recorded_status, created_at,
        layer, metric, region_key, scenario_name, detail) with detail holding OBS_DETAIL_KEYS.
        """
        if candidates is not None and not candidates:
            return []
        predicate = "ro.id > ?"
        if candidates is not None:
            predicate = "ro.run_id IN (" + ",".join("?" for _ in candidates) + ")"
        paths = ", ".join(f"'$.{k}'" for k in OBS_DETAIL_KEYS)
        sql = f"""
            SELECT
                ro.baseline_run_id AS base_id,
                ro.run_id AS cand_id,
                ro.signature_id,
                ro.observed_value,
                ro.effective_status,
                ro.created_at,
                fs.layer,
                fs.metric,
                fs.region_key,
                cand.scenario_name AS scenario_name,
                json_extract(CASE WHEN ro.detail_json = '' THEN '{{}}' ELSE ro.detail_json END, {paths})
                    AS detail_vals
            FROM run_observations ro
            JOIN runs base ON base.id = ro.baseline_run_id
            JOIN runs cand ON cand.id = ro.run_id
            JOIN finding_signatures fs ON fs.id = ro.signature_id
            WHERE base.engine_kind = 'retail'
              AND cand.engine_kind = 'viblivion'
              AND base.scenario_name = cand.scenario_name
              AND {predicate}
            ORDER BY ro.id ASC
        """
        if candidates is not None:
            # A candidate can have several baselines. The caller selects exact pairs.
            with self.connect() as conn:
                fetched = conn.execute(sql, tuple(candidates)).fetchall()
            base_rows = []
        else:
            with self._cache_lock:
                c_count = int(self._obs_cache["count"])
                c_max = int(self._obs_cache["max_id"])
                c_rows: list[tuple[Any, ...]] = self._obs_cache["rows"]
            with self.connect() as conn:
                conn.execute("BEGIN")  # one read snapshot (WAL: never blocks writers)
                try:
                    cnt, mx = conn.execute(
                        "SELECT COUNT(*), COALESCE(MAX(id), 0) FROM run_observations"
                    ).fetchone()
                    cnt, mx = int(cnt), int(mx)
                    if cnt == c_count and mx == c_max:
                        return c_rows
                    new_raw = int(
                        conn.execute(
                            "SELECT COUNT(*) FROM run_observations WHERE id > ?", (c_max,)
                        ).fetchone()[0]
                    )
                    if mx >= c_max and c_count + new_raw == cnt:
                        since, base_rows = c_max, c_rows
                    else:
                        since, base_rows = 0, []
                    fetched = conn.execute(sql, (since,)).fetchall()
                finally:
                    conn.execute("COMMIT")
        added: list[tuple[Any, ...]] = []
        for r in fetched:
            vals = json.loads(r["detail_vals"]) if r["detail_vals"] else [None] * len(OBS_DETAIL_KEYS)
            detail = {k: v for k, v in zip(OBS_DETAIL_KEYS, vals, strict=True) if v is not None}
            added.append(
                (
                    int(r["base_id"]),
                    int(r["cand_id"]),
                    int(r["signature_id"]),
                    float(r["observed_value"] or 0.0),
                    str(r["effective_status"]),
                    str(r["created_at"] or ""),
                    str(r["layer"]),
                    str(r["metric"]),
                    str(r["region_key"]),
                    str(r["scenario_name"]),
                    detail,
                )
            )
        rows = base_rows + added  # a new list: callers may still iterate the old one
        if candidates is None:
            with self._cache_lock:
                self._obs_cache = {"count": cnt, "max_id": mx, "rows": rows}
        return rows

    def _cached_comparison_entries(
        self,
        *,
        scenario_name: str | None,
        expected_oracle_fp: dict[str, Any] | None,
        include_observations: bool,
        golden_ok: Callable[[dict[str, Any]], bool] | None,
        builds_by_id: dict[int, dict[str, Any]],
        scenarios_by_name: dict[str, dict[str, Any]],
        cache_token: str | None,
        window: int | None,
        requested_pair: tuple[int, int] | None,
    ) -> list[dict[str, Any]]:
        def build() -> list[dict[str, Any]]:
            return self._comparison_entries(
                scenario_name=scenario_name,
                expected_oracle_fp=expected_oracle_fp,
                include_observations=include_observations,
                golden_ok=golden_ok,
                builds_by_id=builds_by_id,
                scenarios_by_name=scenarios_by_name,
                window=window,
                requested_pair=requested_pair,
            )

        if cache_token is None:
            return build()
        key = (scenario_name or "", bool(include_observations), cache_token, window, requested_pair)

        def lookup(fp: tuple[Any, ...]) -> list[dict[str, Any]] | None:
            with self._cache_lock:
                hit = self._cmp_cache.get(key)
                if hit is not None and hit[0] == fp and time.monotonic() - hit[1] < CMP_CACHE_TTL_S:
                    self._cmp_cache.move_to_end(key)
                    return hit[2]
            return None

        # Fingerprint first: a change while building makes the next call rebuild.
        fp = self.data_fingerprint()
        cached = lookup(fp)
        if cached is not None:
            return cached
        # Single flight: requests that miss together wait for one build instead of each doing it.
        with self._cmp_build_lock:
            fp = self.data_fingerprint()
            cached = lookup(fp)
            if cached is not None:
                return cached
            started = time.monotonic()
            entries = build()
            with self._cache_lock:
                self._cmp_cache[key] = (fp, started, entries)
                self._cmp_cache.move_to_end(key)
                while len(self._cmp_cache) > CMP_CACHE_MAX_ENTRIES:
                    self._cmp_cache.popitem(last=False)
        return entries

    def list_comparisons(
        self,
        *,
        scenario_name: str | None = None,
        limit: int | None = 100,
        expected_oracle_fp: dict[str, Any] | None = None,
        include_observations: bool = False,
        include_pair: tuple[int, int] | None = None,
        include_scenarios: bool = False,
        golden_ok: Callable[[dict[str, Any]], bool] | None = None,
        cache_token: str | None = None,
        running_only: bool = False,
    ) -> dict[str, Any]:
        """Return running/queued comparisons and completed Retail (left) vs viblivion (right) pairs.

        ``golden_ok`` decides whether a finished Retail run may be a golden now (current script,
        stand-ins and frame sleep); pending "undiffed" pairs only use Retail runs it accepts.

        ``cache_token`` enables reuse of the completed pairs between calls (the WebUI asks often).
        It must change whenever ``expected_oracle_fp`` or ``golden_ok`` would decide differently;
        DB changes are detected by :meth:`data_fingerprint`. Running/queued items are always live.
        """
        builds = self.list_builds(limit=500)
        builds_by_id = {int(b["id"]): b for b in builds}
        default_vib_build = next(
            (b for b in builds if b["engine_kind"] == "viblivion" and b["status"] == "ready"),
            None,
        )
        scenarios_list = self.list_scenarios()
        scenarios_by_name = {s["name"]: s for s in scenarios_list}
        worker_status = self.get_worker_status()
        active_runs = self.active_runs()

        with self.connect() as conn:
            job_rows = conn.execute(
                """
                SELECT * FROM jobs
                WHERE status IN ('running', 'queued')
                  AND kind IN ('scenario_ab_test', 'viblivion_run', 'retail_capture')
                ORDER BY
                    CASE status WHEN 'running' THEN 0 ELSE 1 END,
                    priority DESC,
                    id ASC
                """
            ).fetchall()

        running_items: list[dict[str, Any]] = []
        covered_run_ids: set[int] = set()
        for row in job_rows:
            job = self._row_to_job(row)
            payload = job["payload"]
            sc = str(payload.get("scenario", "") or "")
            if not sc or (scenario_name and sc != scenario_name):
                continue
            sc_row = scenarios_by_name.get(sc)
            act = next(
                (a for a in active_runs if a["scenario_name"] == sc and int(a["id"]) not in covered_run_ids),
                None,
            )
            if act is not None:
                covered_run_ids.add(int(act["id"]))
            req_build_id = payload.get("build_id")
            b_obj = builds_by_id.get(int(req_build_id)) if req_build_id is not None else default_vib_build
            job_worker = next(
                (w for w in worker_status.get("workers", []) if w.get("current_job_id") == job["id"]),
                None,
            )
            if job["status"] == "running" and job_worker is not None:
                phase = job_worker.get("phase") or job["kind"]
            elif job["status"] == "queued":
                phase = "Queued"
            else:
                phase = job["kind"]
            target_exit = (
                int(act["target_exit_frame"])
                if (act and act.get("target_exit_frame"))
                else (int(sc_row["exit_frame"]) if sc_row else 0)
            )
            running_items.append(
                {
                    "id": f"live-job-{job['id']}",
                    "job_id": int(job["id"]),
                    "kind": job["kind"],
                    "status": job["status"],
                    "scenario_name": sc,
                    "subsystem": sc_row["subsystem"] if sc_row else "",
                    "phase": phase,
                    "active_engine": act["engine_kind"] if act else "",
                    "active_run_id": int(act["id"]) if act else None,
                    "frames_run": int(act["frames_run"]) if act else 0,
                    "fps": (act.get("summary") or {}).get("fps") if act else None,
                    "target_exit_frame": target_exit,
                    "shots_captured": int(act["shots_captured"]) if act else 0,
                    "expected_shots": len(sc_row["shot_frames"]) if sc_row else 0,
                    "latest_shot_sha": act.get("latest_shot_sha") if act else None,
                    "viblivion_build_label": b_obj["label"] if b_obj else "",
                    "started_at": job["started_at"] or job["created_at"],
                }
            )

        for act in active_runs:
            aid = int(act["id"])
            if aid in covered_run_ids:
                continue
            sc = str(act["scenario_name"])
            if scenario_name and sc != scenario_name:
                continue
            sc_row = scenarios_by_name.get(sc)
            b_obj = builds_by_id.get(int(act["build_id"])) if act.get("build_id") else default_vib_build
            running_items.append(
                {
                    "id": f"live-run-{aid}",
                    "job_id": None,
                    "kind": "retail_capture" if act["engine_kind"] == "retail" else "viblivion_run",
                    "status": "running",
                    "scenario_name": sc,
                    "subsystem": sc_row["subsystem"] if sc_row else "",
                    "phase": "Retail Golden" if act["engine_kind"] == "retail" else "viblivion",
                    "active_engine": act["engine_kind"],
                    "active_run_id": aid,
                    "frames_run": int(act["frames_run"]),
                    "fps": (act.get("summary") or {}).get("fps"),
                    "target_exit_frame": int(act.get("target_exit_frame") or 0),
                    "shots_captured": int(act.get("shots_captured") or 0),
                    "expected_shots": len(sc_row["shot_frames"]) if sc_row else 0,
                    "latest_shot_sha": act.get("latest_shot_sha"),
                    "viblivion_build_label": b_obj["label"] if b_obj else "",
                    "started_at": act["started_at"],
                }
            )

        if running_only:
            result = {"running": running_items, "comparisons": [], "worker": worker_status}
            if include_scenarios:
                result["scenarios"] = scenarios_list
            return result

        # Board, Runs and Scenarios share the same window. Annotations also
        # requests individual checks, so keep its smaller window separate.
        window = None
        if cache_token is not None and limit is not None:
            window = limit if include_observations else max(500, limit)
        raw_comparisons = self._cached_comparison_entries(
            scenario_name=scenario_name,
            expected_oracle_fp=expected_oracle_fp,
            include_observations=include_observations,
            golden_ok=golden_ok,
            builds_by_id=builds_by_id,
            scenarios_by_name=scenarios_by_name,
            cache_token=cache_token,
            window=window,
            requested_pair=include_pair,
        )

        comparisons = list(raw_comparisons[:limit])
        # Every scenario keeps its newest comparison even when it is older than the newest
        # ``limit`` overall; otherwise a scenario last compared long ago looked never compared.
        if not scenario_name and limit is not None:
            shown = {c["scenario_name"] for c in comparisons}
            comparisons.extend(
                c
                for c in raw_comparisons[limit:]
                if c["is_latest_for_scenario"] and c["scenario_name"] not in shown
            )
        if include_pair is not None:
            want_b, want_c = int(include_pair[0]), int(include_pair[1])
            already = any(
                c["retail_run_id"] == want_b and c["viblivion_run_id"] == want_c
                for c in comparisons
            )
            if not already:
                extra = next(
                    (
                        c
                        for c in raw_comparisons
                        if c["retail_run_id"] == want_b and c["viblivion_run_id"] == want_c
                    ),
                    None,
                )
                if extra is not None:
                    comparisons.append(extra)

        result: dict[str, Any] = {
            "running": running_items,
            "comparisons": comparisons,
            "worker": worker_status,
        }
        if include_scenarios:
            result["scenarios"] = scenarios_list
        return result

    def _comparison_entries(
        self,
        *,
        scenario_name: str | None,
        expected_oracle_fp: dict[str, Any] | None,
        include_observations: bool,
        golden_ok: Callable[[dict[str, Any]], bool] | None,
        builds_by_id: dict[int, dict[str, Any]],
        scenarios_by_name: dict[str, dict[str, Any]],
        window: int | None = None,
        requested_pair: tuple[int, int] | None = None,
    ) -> list[dict[str, Any]]:
        """Every completed and pending Retail vs viblivion pair, newest first, with age ranks."""
        cls_by_sig: dict[int, tuple[str, float | None, str, str]] = {}
        with self.connect() as conn:
            cls_rows = conn.execute(
                "SELECT signature_id, status, max_delta, note, pr_url FROM classifications"
            )
            for c in cls_rows:
                cls_by_sig[int(c["signature_id"])] = (
                    str(c["status"]),
                    float(c["max_delta"]) if c["max_delta"] is not None else None,
                    str(c["note"] or ""),
                    str(c["pr_url"] or ""),
                )

        full_rows = self._observation_rows() if window is None else None
        times = self._pair_times(scenario_name) if window is not None else {}
        all_runs = self.list_runs(scenario_name=scenario_name, limit=1000)
        latest_retail_ok_by_sc_ws: dict[tuple[str, bool], dict[str, Any]] = {}
        for r in all_runs:
            if r["engine_kind"] == "retail" and r["status"] == "ok":
                ws = bool((r.get("summary") or {}).get("weather_sync", False))
                key = (str(r["scenario_name"]), ws)
                if key in latest_retail_ok_by_sc_ws or (golden_ok is not None and not golden_ok(r)):
                    continue
                latest_retail_ok_by_sc_ws[key] = r

        if full_rows is not None:
            seen_cands = {r[1] for r in full_rows if not scenario_name or r[9] == scenario_name}
        else:
            seen_cands = {cand_id for _, cand_id in times}
        undiffed_pairs: list[tuple[int, int, str]] = []
        for r in all_runs:
            if r["engine_kind"] == "viblivion" and r["status"] == "ok":
                cid = int(r["id"])
                if cid in seen_cands:
                    continue
                ws = bool((r.get("summary") or {}).get("weather_sync", False))
                ret = latest_retail_ok_by_sc_ws.get((str(r["scenario_name"]), ws))
                if ret is not None:
                    undiffed_pairs.append(
                        (int(ret["id"]), cid, str(r.get("finished_at") or r.get("started_at") or ""))
                    )

        ranks: dict[tuple[int, int], int] = {}
        totals: dict[str, int] = {}
        candidates = None
        if window is not None:
            # Rank before cutting the list. Keep the newest of every scenario
            # and a deep-linked pair even if either falls outside the window.
            recent_names = {r["id"]: r["scenario_name"] for r in all_runs}
            for a, b, ts in undiffed_pairs:
                times[a, b] = (ts, recent_names[b])
            candidates = set()
            for i, pair in enumerate(sorted(times, key=lambda p: (times[p][0], p[1], p[0]), reverse=True)):
                sc = times[pair][1]
                rank = totals.get(sc, 0)
                totals[sc] = rank + 1
                if i < window or rank == 0 or pair == requested_pair:
                    ranks[pair] = rank
                    candidates.add(pair[1])
            undiffed_pairs = [(a, b, ts) for a, b, ts in undiffed_pairs if (a, b) in ranks]

        pairs_obs: dict[tuple[int, int], dict[str, Any]] = {}
        for (
            base_id_o,
            cand_id_o,
            sig_id,
            obs_val,
            rec_st,
            ts,
            layer,
            metric,
            region_key,
            obs_sc,
            detail,
        ) in (full_rows if full_rows is not None else self._observation_rows(candidates)):
            if window is not None and (base_id_o, cand_id_o) not in ranks:
                continue
            if scenario_name and obs_sc != scenario_name:
                continue
            bucket = pairs_obs.setdefault(
                (base_id_o, cand_id_o),
                {"scenario_name": obs_sc, "compared_at": "", "sigs": {}},
            )
            if ts > bucket["compared_at"]:
                bucket["compared_at"] = ts
            cls = cls_by_sig.get(sig_id)
            cls_st = cls[0] if cls is not None else None
            cls_delta = cls[1] if cls is not None else None
            eff_st = self._live_effective_status(rec_st, obs_val, cls_st, cls_delta)
            bucket["sigs"][sig_id] = {
                "signature_id": sig_id,
                "effective_status": eff_st,
                "classification_status": cls_st,
                "max_delta": cls_delta,
                "note": cls[2] if cls is not None else "",
                "pr_url": cls[3] if cls is not None else "",
                "observed_value": obs_val,
                "layer": layer,
                "metric": metric,
                "region_key": region_key,
                "detail": detail,
            }

        runs_by_id = {int(r["id"]): r for r in all_runs}
        missing_ids = {
            rid
            for base_id, cand_id in pairs_obs
            for rid in (base_id, cand_id)
            if rid not in runs_by_id
        }
        if missing_ids:
            placeholders = ",".join("?" for _ in missing_ids)
            with self.connect() as conn:
                extra_rows = conn.execute(
                    f"SELECT * FROM runs WHERE id IN ({placeholders})",
                    tuple(missing_ids),
                ).fetchall()
            for r in extra_rows:
                runs_by_id[int(r["id"])] = self._row_to_run(r)

        referenced_run_ids = sorted(
            {rid for b_id, c_id in pairs_obs for rid in (b_id, c_id)}
            | {rid for b_id, c_id, _ in undiffed_pairs for rid in (b_id, c_id)}
        )
        last_shot_sha: dict[int, str] = {}
        shot_counts: dict[int, int] = {}
        if referenced_run_ids:
            placeholders = ",".join("?" for _ in referenced_run_ids)
            with self.connect() as conn:
                art_rows = conn.execute(
                    f"""
                    SELECT run_id, sha256 FROM artifacts
                    WHERE kind = 'shot_png' AND run_id IN ({placeholders})
                    ORDER BY frame ASC, id ASC
                    """,
                    tuple(referenced_run_ids),
                ).fetchall()
            for ar in art_rows:
                rid = int(ar["run_id"])
                shot_counts[rid] = shot_counts.get(rid, 0) + 1
                last_shot_sha[rid] = str(ar["sha256"])

        summaries_by_pair: dict[tuple[int, int], dict[str, Any]] = {}
        pair_cand_ids = sorted({c_id for _, c_id in pairs_obs} | {c_id for _, c_id, _ in undiffed_pairs})
        if pair_cand_ids:
            placeholders = ",".join("?" for _ in pair_cand_ids)
            with self.connect() as conn:
                sum_rows = conn.execute(
                    f"""
                    SELECT * FROM comparison_summaries
                    WHERE candidate_run_id IN ({placeholders})
                    """,
                    tuple(pair_cand_ids),
                ).fetchall()
            for sr in sum_rows:
                key = (int(sr["baseline_run_id"]), int(sr["candidate_run_id"]))
                sc_data = json.loads(sr["scorecard_json"] or "{}")
                if isinstance(sc_data, dict):
                    summaries_by_pair[key] = sc_data

        sev_rank = {"REGRESSION": 5, "NEW_DIFF": 4, "KNOWN_BUG": 3, "INTENTIONAL": 2, "MATCH": 1}

        def _build_entry(
            base_id: int,
            cand_id: int,
            compared_at: str,
            sigs: list[dict[str, Any]] | None,
            *,
            undiffed: bool,
        ) -> dict[str, Any] | None:
            base = runs_by_id.get(base_id)
            cand = runs_by_id.get(cand_id)
            if not base or not cand:
                return None
            sc = str(cand["scenario_name"])
            sc_row = scenarios_by_name.get(sc)
            r_build = builds_by_id.get(int(base["build_id"])) if base.get("build_id") else None
            v_build = builds_by_id.get(int(cand["build_id"])) if cand.get("build_id") else None
            r_stale = is_retail_oracle_stale(
                base.get("summary", {}).get("oracle_fingerprint"),
                expected_oracle_fp,
            )

            status_counts = {
                "MATCH": 0,
                "INTENTIONAL": 0,
                "KNOWN_BUG": 0,
                "NEW_DIFF": 0,
                "REGRESSION": 0,
            }
            ssim_vals: list[float] = []
            visual_count = 0
            overall = "UNDIFFED" if undiffed else "MATCH"
            obs_items: list[dict[str, Any]] = []

            if sigs:
                best_sev = 0
                for sig in sigs:
                    st = sig["effective_status"]
                    if st in status_counts:
                        status_counts[st] += 1
                    if sev_rank.get(st, 0) > best_sev:
                        best_sev = sev_rank.get(st, 0)
                        overall = st
                    detail = sig["detail"]
                    sv = detail.get("ssim")
                    if sig["layer"] == "visual":
                        visual_count += 1
                        if isinstance(sv, (int, float)):
                            ssim_vals.append(float(sv))
                    if include_observations:
                        raw_fr = detail.get("frame")
                        frame_num = int(raw_fr) if isinstance(raw_fr, (int, float)) else None
                        if frame_num is None:
                            rk = sig["region_key"]
                            if rk.startswith("f") and rk[1:].isdigit():
                                frame_num = int(rk[1:])
                        raw_boxes = detail.get("boxes")
                        match_pct = detail.get("match_pct")
                        if match_pct is None:
                            match_pct = detail.get("comparable_visual_match_pct")
                        obs_items.append(
                            {
                                "signature_id": sig["signature_id"],
                                "layer": sig["layer"],
                                "metric": sig["metric"],
                                "region_key": sig["region_key"],
                                "frame": frame_num,
                                "observed_value": round(float(sig["observed_value"]), 4),
                                "ssim": round(float(sv), 4) if isinstance(sv, (int, float)) else None,
                                "boxes": int(raw_boxes) if isinstance(raw_boxes, (int, float)) else None,
                                "comparable_visual_match_pct": detail.get("comparable_visual_match_pct"),
                                "scene_match_pct": detail.get("scene_match_pct"),
                                "hud_match_pct": detail.get("hud_match_pct"),
                                "shift_compensated_match_pct": detail.get("shift_compensated_match_pct"),
                                "frame_verdict": detail.get("frame_verdict"),
                                "match_pct": match_pct,
                                "summary_text": detail.get("summary_text", ""),
                                "effective_status": st,
                                "classification_status": sig["classification_status"],
                                "max_delta": sig["max_delta"],
                                "note": sig["note"],
                                "pr_url": sig["pr_url"],
                                "matched": st == "MATCH",
                            }
                        )

            if include_observations and obs_items:
                layer_order = {"visual": 0, "save": 1, "state": 2, "config": 3, "audio": 4, "stability": 5}
                obs_items.sort(
                    key=lambda o: (
                        layer_order.get(o["layer"], 9),
                        o["frame"] if o["frame"] is not None else 0,
                        o["metric"],
                        o["region_key"],
                    )
                )

            mean_ssim = round(sum(ssim_vals) / len(ssim_vals), 4) if ssim_vals else None
            matched_count = status_counts["MATCH"]
            unmatched_count = (
                status_counts["INTENTIONAL"]
                + status_counts["KNOWN_BUG"]
                + status_counts["NEW_DIFF"]
                + status_counts["REGRESSION"]
            )
            needs_triage_count = status_counts["NEW_DIFF"] + status_counts["REGRESSION"]
            total_checks = matched_count + unmatched_count
            thumb = last_shot_sha.get(cand_id) or last_shot_sha.get(base_id)

            stored_sc = summaries_by_pair.get((base_id, cand_id))
            if stored_sc:
                tracks = stored_sc.get("tracks") or {}
                headline_pct = stored_sc.get("headline_pct")
                visual_pct = tracks.get("visual", {}).get("pct")
                state_memory_pct = tracks.get("state_memory", {}).get("pct")
                audio_config_pct = tracks.get("audio_config", {}).get("pct")
                stability_rhi_pct = tracks.get("stability_rhi", {}).get("pct")
                comparable_coverage_pct = stored_sc.get("comparable_coverage_pct")
                hard_gate_failed = bool(stored_sc.get("hard_gate_failed", False))
                hard_gate_reasons = list(stored_sc.get("hard_gate_reasons") or [])
                verdict_label = str(stored_sc.get("verdict_label") or overall)
                verdict_counts = stored_sc.get("verdict_counts") or {}
                save_count = int(stored_sc.get("save_count") or 0)
                parity_profile = str(stored_sc.get("parity_profile") or "")
            else:
                tracks = {}
                visual_pct = round(mean_ssim * 100.0, 2) if mean_ssim is not None else None
                headline_pct = visual_pct
                state_memory_pct = None
                audio_config_pct = None
                stability_rhi_pct = None
                comparable_coverage_pct = 100.0 if visual_pct is not None else None
                hard_gate_failed = False
                hard_gate_reasons = []
                verdict_label = "UNDIFFED" if undiffed else ("MATCH" if overall == "MATCH" else "LEGACY")
                verdict_counts = {}
                save_count = int(cand.get("summary", {}).get("saves_captured", 0) or 0)
                parity_profile = str(cand.get("summary", {}).get("parity_profile") or "")

            item_dict: dict[str, Any] = {
                "id": f"{base_id}_{cand_id}",
                "scenario_name": sc,
                "subsystem": sc_row["subsystem"] if sc_row else "",
                "scenario_intent": sc_row["intent"] if sc_row else "",
                "scenario_status": sc_row["status"] if sc_row else "confirmed",
                "retail_run_id": base_id,
                "viblivion_run_id": cand_id,
                "compared_at": compared_at,
                "overall_status": overall,
                "verdict_label": verdict_label,
                "headline_pct": headline_pct,
                "visual_pct": visual_pct,
                "state_memory_pct": state_memory_pct,
                "audio_config_pct": audio_config_pct,
                "stability_rhi_pct": stability_rhi_pct,
                "comparable_coverage_pct": comparable_coverage_pct,
                "hard_gate_failed": hard_gate_failed,
                "hard_gate_reasons": hard_gate_reasons,
                "verdict_counts": verdict_counts,
                "save_count": save_count,
                "parity_profile": parity_profile,
                "tracks": tracks,
                "undiffed": undiffed,
                "mean_ssim": mean_ssim,
                "visual_count": visual_count,
                "matched_count": matched_count,
                "unmatched_count": unmatched_count,
                "needs_triage_count": needs_triage_count,
                "total_checks": total_checks,
                "status_counts": status_counts,
                "thumb_sha": thumb,
                "retail_oracle_stale": r_stale,
                # H-136: failed console references per side (None: that run was not scanned).
                "ref_errors": {
                    "retail": ref_error_count(base.get("summary")),
                    "viblivion": ref_error_count(cand.get("summary")),
                },
                "retail_run": {
                    "id": base_id,
                    "status": base["status"],
                    "frames_run": int(base["frames_run"]),
                    "started_at": base["started_at"],
                    "finished_at": base["finished_at"],
                    "build_label": r_build["label"] if r_build else "retail-1.2.0416",
                    "oracle_stale": r_stale,
                },
                "viblivion_run": {
                    "id": cand_id,
                    "status": cand["status"],
                    "frames_run": int(cand["frames_run"]),
                    "started_at": cand["started_at"],
                    "finished_at": cand["finished_at"],
                    "build_label": v_build["label"] if v_build else "viblivion",
                    "git_sha": v_build["git_sha"] if v_build else "",
                    "shots_captured": shot_counts.get(
                        cand_id, int(cand.get("summary", {}).get("shots_captured", 0) or 0)
                    ),
                    "parity_fps": int(cand.get("summary", {}).get("parity_fps", 0) or 0),
                    "parity_profile": parity_profile,
                    "harness_mode": str(cand.get("summary", {}).get("harness_mode") or "tier0"),
                    "weather_sync": bool(cand.get("summary", {}).get("weather_sync", False)),
                    "ini_overrides": dict(cand.get("summary", {}).get("ini_overrides") or {}),
                },
            }
            if include_observations:
                item_dict["observations"] = obs_items
            return item_dict

        raw_comparisons: list[dict[str, Any]] = []
        for (base_id, cand_id), info in pairs_obs.items():
            entry = _build_entry(
                base_id,
                cand_id,
                info["compared_at"],
                list(info["sigs"].values()),
                undiffed=False,
            )
            if entry is not None:
                raw_comparisons.append(entry)

        for base_id, cand_id, ts in undiffed_pairs:
            entry = _build_entry(base_id, cand_id, ts, None, undiffed=True)
            if entry is not None:
                raw_comparisons.append(entry)

        raw_comparisons.sort(
            key=lambda x: (str(x.get("compared_at") or ""), x["viblivion_run_id"], x["retail_run_id"]),
            reverse=True,
        )

        total_per_sc: dict[str, int] = {}
        for item in raw_comparisons:
            sc = item["scenario_name"]
            total_per_sc[sc] = total_per_sc.get(sc, 0) + 1

        seen_per_sc: dict[str, int] = {}
        for idx, item in enumerate(raw_comparisons):
            sc = item["scenario_name"]
            rank = seen_per_sc.get(sc, 0)
            seen_per_sc[sc] = rank + 1
            if window is not None:
                rank = ranks[item["retail_run_id"], item["viblivion_run_id"]]
            item["age_rank"] = rank
            item["is_latest_for_scenario"] = rank == 0
            item["is_global_latest"] = idx == 0
            item["scenario_total_comparisons"] = totals.get(sc, total_per_sc.get(sc, 1))
        return raw_comparisons
