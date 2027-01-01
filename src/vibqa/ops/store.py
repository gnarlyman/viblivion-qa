"""WAL SQLite ledger for work-order queues, worktree/path leases, completion receipts, and ops chat."""

from __future__ import annotations

import fnmatch
import json
import os
import sqlite3
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Any

from vibqa.config import AppConfig
from vibqa.db import drain_event_log

DEFAULT_POOL_ROOT = Path(r"E:\ViblivionQA\worktrees\pool")

POOL_SLOTS: tuple[dict[str, str], ...] = (
    {
        "slot_name": "vib-fix-1",
        "repo_kind": "viblivion",
        "team": "agy",
        "purpose": "Engine C++ bug fixes & @repro builds",
    },
    {
        "slot_name": "vib-fix-2",
        "repo_kind": "viblivion",
        "team": "agy",
        "purpose": "Parallel Engine C++ bug fixes & @repro builds",
    },
    {
        "slot_name": "vib-stack-int",
        "repo_kind": "viblivion",
        "team": "agy",
        "purpose": "PR stack rebases & integration/qa-live builds",
    },
    {
        "slot_name": "qa-claude-1",
        "repo_kind": "viblivion-qa",
        "team": "claude",
        "purpose": "AI-play judgment/tactics & WebUI UX",
    },
    {
        "slot_name": "qa-codex-1",
        "repo_kind": "viblivion-qa",
        "team": "codex",
        "purpose": "Play/WebUI plumbing & harness engineering",
    },
    {
        "slot_name": "qa-codex-scen",
        "repo_kind": "viblivion-qa",
        "team": "codex",
        "purpose": "Scenario mining (play investigate) & s_*.txt",
    },
)

VALID_QUEUES = (
    "queue:engineering",
    "queue:scenarios-and-gates",
    "queue:qa-and-play-engineering",
)

VALID_ROUTING_TAGS = (
    "engine-fix",
    "stack-release",
    "build-gate",
    "scenario-suite",
    "ux-design",
    "ai-judgment",
    "play-infra",
    "webui-plumbing",
    "harness",
)

LEAD_PROFILES: tuple[dict[str, str], ...] = (
    {
        "lead_id": "agy-lead",
        "title": "@agy-lead",
        "role": "Engine, PR Stacks & Ops Desk",
        "harness": "agy",
        "default_model": "Orchestrator (Carbon)",
        "default_effort": "high",
    },
    {
        "lead_id": "claude-lead",
        "title": "@claude-lead",
        "role": "AI-Play Behavior & UX Lead",
        "harness": "claude",
        "default_model": "opus",
        "default_effort": "high",
    },
    {
        "lead_id": "codex-lead",
        "title": "@codex-lead",
        "role": "Scenarios, Build Gate & QA/UI Solver",
        "harness": "codex",
        "default_model": "gpt-6.3-astra",
        "default_effort": "high",
    },
)

OPS_SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS pool_leases (
    slot_name TEXT PRIMARY KEY,
    repo_kind TEXT NOT NULL,
    team TEXT NOT NULL,
    purpose TEXT NOT NULL DEFAULT '',
    worktree_path TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'free' CHECK (status IN ('free', 'leased')),
    owner TEXT NOT NULL DEFAULT '',
    model TEXT NOT NULL DEFAULT '',
    ticket_id INTEGER,
    branch TEXT NOT NULL DEFAULT '',
    write_scope_json TEXT NOT NULL DEFAULT '[]',
    leased_at TEXT,
    expires_at TEXT,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS work_orders (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    queue TEXT NOT NULL,
    kind TEXT NOT NULL,
    dedupe_key TEXT NOT NULL DEFAULT '',
    routing_tag TEXT NOT NULL DEFAULT '',
    title TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    issue_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'open' CHECK (status IN ('open', 'claimed', 'done', 'blocked', 'cancelled')),
    priority INTEGER NOT NULL DEFAULT 50,
    claimed_by TEXT NOT NULL DEFAULT '',
    claimed_slot TEXT NOT NULL DEFAULT '',
    write_scope_json TEXT NOT NULL DEFAULT '[]',
    payload_json TEXT NOT NULL DEFAULT '{}',
    receipt_json TEXT NOT NULL DEFAULT '{}',
    hit_count INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_work_orders_queue_status ON work_orders(queue, status, priority DESC, id ASC);
CREATE INDEX IF NOT EXISTS idx_work_orders_dedupe ON work_orders(dedupe_key, status);

CREATE TABLE IF NOT EXISTS raw_incidents (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    source TEXT NOT NULL,
    dedupe_key TEXT NOT NULL DEFAULT '',
    session_id TEXT NOT NULL DEFAULT '',
    build_id INTEGER,
    kind TEXT NOT NULL,
    severity TEXT NOT NULL DEFAULT 'medium',
    summary TEXT NOT NULL,
    evidence_path TEXT NOT NULL DEFAULT '',
    meta_json TEXT NOT NULL DEFAULT '{}',
    promoted_issue_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'unreviewed' CHECK (status IN ('unreviewed', 'promoted', 'dismissed')),
    hit_count INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_raw_incidents_status ON raw_incidents(status, id DESC);

CREATE TABLE IF NOT EXISTS chat_leads (
    lead_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    role TEXT NOT NULL,
    harness TEXT NOT NULL CHECK (harness IN ('agy', 'claude', 'codex')),
    model TEXT NOT NULL,
    effort TEXT NOT NULL DEFAULT 'high',
    native_session_id TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'idle' CHECK (status IN ('idle', 'running', 'error')),
    active_turn_id INTEGER,
    last_error TEXT NOT NULL DEFAULT '',
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS chat_messages (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    lead_id TEXT NOT NULL REFERENCES chat_leads(lead_id) ON DELETE CASCADE,
    role TEXT NOT NULL CHECK (role IN ('user', 'assistant', 'system')),
    content TEXT NOT NULL DEFAULT '',
    thoughts TEXT NOT NULL DEFAULT '',
    tool_calls_json TEXT NOT NULL DEFAULT '[]',
    context_json TEXT NOT NULL DEFAULT '{}',
    status TEXT NOT NULL DEFAULT 'done'
        CHECK (status IN ('queued', 'streaming', 'done', 'interrupted', 'error')),
    usage_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_chat_messages_lead ON chat_messages(lead_id, id ASC);

CREATE TABLE IF NOT EXISTS chat_requests (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    action TEXT NOT NULL,
    payload TEXT NOT NULL,
    expires_at REAL NOT NULL,
    claimed INTEGER NOT NULL DEFAULT 0,
    response TEXT
);

CREATE TABLE IF NOT EXISTS chat_capabilities (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    pid INTEGER NOT NULL,
    steering TEXT NOT NULL,
    code_sha TEXT,
    refresh_requested INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS chat_service (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    pid INTEGER NOT NULL,
    heartbeat REAL NOT NULL
);

CREATE TABLE IF NOT EXISTS ops_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    topic TEXT NOT NULL,
    payload_json TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);
"""


# Bound new writes even when the independent chat owner is offline. Remove at most
# one old event per insert. A separate maintenance connection drains legacy rows.
_EVENT_KEEP = 2_000
_OLD_EVENTS = f"""
    SELECT id FROM ops_events
    WHERE id <= (SELECT id FROM ops_events ORDER BY id DESC LIMIT 1 OFFSET {_EVENT_KEEP})
    ORDER BY id LIMIT
"""
OPS_SCHEMA_SQL += f"""
CREATE TRIGGER IF NOT EXISTS ops_events_roll AFTER INSERT ON ops_events BEGIN
    DELETE FROM ops_events WHERE id IN ({_OLD_EVENTS} 1);
END;
"""


def _now_iso() -> str:
    return datetime.now(UTC).isoformat()


def ops_db_path(cfg: AppConfig) -> Path:
    return cfg.artifacts_root / "db" / "ops.sqlite"


def certified_build_file(cfg: AppConfig) -> Path:
    return cfg.artifacts_root / "ops" / "certified_build.json"


def _norm_glob(pattern: str) -> str:
    p = str(pattern or "").strip().replace("\\", "/").lstrip("./")
    if p.endswith("/"):
        p += "**"
    return p


def scopes_overlap(scope_a: Sequence[str], scope_b: Sequence[str]) -> tuple[bool, str]:
    """Check whether two glob lists can match any shared relative path in the same repository."""
    norm_a = [_norm_glob(x) for x in scope_a if str(x).strip()]
    norm_b = [_norm_glob(x) for x in scope_b if str(x).strip()]
    if not norm_a or not norm_b:
        return False, ""
    for a in norm_a:
        base_a = a.split("*", 1)[0].split("?", 1)[0].rstrip("/")
        for b in norm_b:
            if a == b or a in ("*", "**") or b in ("*", "**"):
                return True, f"{a} <-> {b}"
            base_b = b.split("*", 1)[0].split("?", 1)[0].rstrip("/")
            if base_a and base_b:
                pa, pb = PurePosixPath(base_a), PurePosixPath(base_b)
                has_wild_a = ("*" in a) or ("?" in a)
                has_wild_b = ("*" in b) or ("?" in b)
                if pa == pb and (has_wild_a or has_wild_b or a == b):
                    return True, f"{a} <-> {b}"
                if has_wild_a and (pb == pa or pa in pb.parents):
                    return True, f"{a} <-> {b}"
                if has_wild_b and (pa == pb or pb in pa.parents):
                    return True, f"{a} <-> {b}"
            if fnmatch.fnmatchcase(a, b) or fnmatch.fnmatchcase(b, a):
                return True, f"{a} <-> {b}"
    return False, ""


class OpsStore:
    """Thread-safe WAL SQLite store for multi-team coordination, leases, receipts, and #ops chat."""

    def __init__(self, db_path: Path, *, pool_root: Path = DEFAULT_POOL_ROOT) -> None:
        self.db_path = Path(db_path)
        self.pool_root = Path(pool_root)
        self._lock = threading.RLock()
        self.init_schema()

    @contextmanager
    def _conn(self, *, initializing: bool = False) -> Iterator[sqlite3.Connection]:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(self.db_path), timeout=30.0, isolation_level=None)
        conn.row_factory = sqlite3.Row
        try:
            if initializing and conn.execute("PRAGMA page_count").fetchone()[0] == 0:
                conn.execute("PRAGMA auto_vacuum=INCREMENTAL")
            conn.execute("PRAGMA journal_mode=WAL;")
            conn.execute("PRAGMA synchronous=NORMAL;")
            conn.execute("PRAGMA foreign_keys=ON;")
            conn.execute("PRAGMA busy_timeout=15000;")
            yield conn
        finally:
            conn.close()

    def init_schema(self) -> None:
        now = _now_iso()
        with self._lock, self._conn(initializing=True) as conn:
            conn.executescript(OPS_SCHEMA_SQL)
            conn.execute("BEGIN IMMEDIATE")
            try:
                columns = {r["name"] for r in conn.execute("PRAGMA table_info(chat_messages)")}
                if "delivery" not in columns:
                    conn.execute("ALTER TABLE chat_messages ADD COLUMN delivery TEXT NOT NULL DEFAULT ''")
                for slot in POOL_SLOTS:
                    wt = str(self.pool_root / slot["slot_name"])
                    conn.execute(
                        """
                        INSERT INTO pool_leases (
                            slot_name, repo_kind, team, purpose, worktree_path, status, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, 'free', ?)
                        ON CONFLICT(slot_name) DO UPDATE SET
                            repo_kind=excluded.repo_kind,
                            team=excluded.team,
                            purpose=excluded.purpose,
                            worktree_path=excluded.worktree_path
                        """,
                        (slot["slot_name"], slot["repo_kind"], slot["team"], slot["purpose"], wt, now),
                    )
                for lead in LEAD_PROFILES:
                    conn.execute(
                        """
                        INSERT INTO chat_leads (
                            lead_id, title, role, harness, model, effort, status, updated_at
                        )
                        VALUES (?, ?, ?, ?, ?, ?, 'idle', ?)
                        ON CONFLICT(lead_id) DO NOTHING
                        """,
                        (
                            lead["lead_id"],
                            lead["title"],
                            lead["role"],
                            lead["harness"],
                            lead["default_model"],
                            lead["default_effort"],
                            now,
                        ),
                    )
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def emit_event(
        self, topic: str, payload: dict[str, Any], *, conn: sqlite3.Connection | None = None
    ) -> int:
        now = _now_iso()
        blob = json.dumps(payload, ensure_ascii=False, default=str)
        if conn is not None:
            cur = conn.execute(
                "INSERT INTO ops_events (topic, payload_json, created_at) VALUES (?, ?, ?)",
                (topic, blob, now),
            )
            return int(cur.lastrowid or 0)
        with self._lock, self._conn() as c:
            cur = c.execute(
                "INSERT INTO ops_events (topic, payload_json, created_at) VALUES (?, ?, ?)",
                (topic, blob, now),
            )
            return int(cur.lastrowid or 0)

    def drain_old_events(self, stop: threading.Event) -> None:
        drain_event_log(self.db_path, f"DELETE FROM ops_events WHERE id IN ({_OLD_EVENTS} ?)", 32, stop)

    def max_event_id(self) -> int:
        with self._conn() as conn:
            row = conn.execute("SELECT COALESCE(MAX(id), 0) AS m FROM ops_events").fetchone()
            return int(row["m"]) if row else 0

    def fetch_events_since(self, since_id: int, limit: int = 100) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT id, topic, payload_json, created_at FROM ops_events "
                "WHERE id > ? ORDER BY id ASC LIMIT ?",
                (int(since_id), int(limit)),
            ).fetchall()
        out = []
        for r in rows:
            out.append(
                {
                    "id": int(r["id"]),
                    "topic": str(r["topic"]),
                    "payload": json.loads(r["payload_json"] or "{}"),
                    "created_at": str(r["created_at"]),
                }
            )
        return out

    # ---- Worktree & Write-Scope Leases ---------------------------------------------------------

    def _expire_stale_leases(self, conn: sqlite3.Connection, now_iso: str) -> None:
        conn.execute(
            """
            UPDATE pool_leases
               SET status='free', owner='', model='', ticket_id=NULL, branch='',
                   write_scope_json='[]', leased_at=NULL, expires_at=NULL, updated_at=?
             WHERE status='leased' AND expires_at IS NOT NULL AND expires_at < ?
            """,
            (now_iso, now_iso),
        )

    def list_leases(self) -> list[dict[str, Any]]:
        now = _now_iso()
        with self._lock, self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._expire_stale_leases(conn, now)
                rows = conn.execute("SELECT * FROM pool_leases ORDER BY slot_name ASC").fetchall()
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise
        out = []
        for r in rows:
            d = dict(r)
            d["write_scope"] = json.loads(d.pop("write_scope_json", "[]") or "[]")
            d["exists_on_disk"] = os.path.isdir(d["worktree_path"])
            out.append(d)
        return out

    def acquire_lease(
        self,
        slot_name: str,
        *,
        owner: str,
        model: str = "",
        branch: str = "",
        write_scope: Sequence[str] = (),
        ticket_id: int | None = None,
        ttl_minutes: int = 120,
    ) -> dict[str, Any]:
        clean_owner = str(owner or "").strip()
        if not clean_owner:
            raise ValueError("owner is required to acquire a worktree lease")
        norm_scope = [_norm_glob(s) for s in write_scope if str(s).strip()]
        for pat in norm_scope:
            if pat.startswith("docs/ISSUE_TRACKER.md") or pat.startswith("docs/issues"):
                raise ValueError(
                    "docs/ISSUE_TRACKER.md and docs/issues/** cannot be leased in a worktree; "
                    "use `vibqa tracker create/update` on main instead."
                )
        now = datetime.now(UTC)
        now_s = now.isoformat()
        exp_s = (now + timedelta(minutes=max(5, int(ttl_minutes)))).isoformat()

        with self._lock, self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                self._expire_stale_leases(conn, now_s)
                target = conn.execute(
                    "SELECT * FROM pool_leases WHERE slot_name = ?", (slot_name,)
                ).fetchone()
                if target is None:
                    raise ValueError(f"Unknown pool slot: {slot_name!r}")
                if target["status"] == "leased" and target["owner"] != clean_owner:
                    raise RuntimeError(
                        f"Slot {slot_name!r} is already leased by {target['owner']!r} "
                        f"(branch={target['branch']!r}, expires={target['expires_at']})"
                    )

                if norm_scope:
                    peers = conn.execute(
                        "SELECT slot_name, owner, write_scope_json FROM pool_leases "
                        "WHERE repo_kind = ? AND status = 'leased' AND slot_name != ?",
                        (target["repo_kind"], slot_name),
                    ).fetchall()
                    for peer in peers:
                        peer_scope = json.loads(peer["write_scope_json"] or "[]")
                        hit, pair = scopes_overlap(norm_scope, peer_scope)
                        if hit:
                            raise RuntimeError(
                                f"write_scope overlap ({pair}) with active lease on "
                                f"{peer['slot_name']!r} owned by {peer['owner']!r}"
                            )

                conn.execute(
                    """
                    UPDATE pool_leases
                       SET status='leased', owner=?, model=?, ticket_id=?, branch=?,
                           write_scope_json=?, leased_at=?, expires_at=?, updated_at=?
                     WHERE slot_name=?
                    """,
                    (
                        clean_owner,
                        str(model or ""),
                        ticket_id,
                        str(branch or ""),
                        json.dumps(norm_scope),
                        now_s,
                        exp_s,
                        now_s,
                        slot_name,
                    ),
                )
                row = dict(
                    conn.execute("SELECT * FROM pool_leases WHERE slot_name=?", (slot_name,)).fetchone()
                )
                row["write_scope"] = json.loads(row.pop("write_scope_json", "[]") or "[]")
                self.emit_event("lease_changed", {"action": "acquired", "lease": row}, conn=conn)
                conn.execute("COMMIT")
                return row
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def release_lease(
        self, slot_name: str, *, owner: str | None = None, force: bool = False
    ) -> dict[str, Any]:
        now_s = _now_iso()
        with self._lock, self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                target = conn.execute(
                    "SELECT * FROM pool_leases WHERE slot_name = ?", (slot_name,)
                ).fetchone()
                if target is None:
                    raise ValueError(f"Unknown pool slot: {slot_name!r}")
                if (
                    not force
                    and owner
                    and target["status"] == "leased"
                    and target["owner"]
                    and target["owner"] != owner
                ):
                    raise RuntimeError(
                        f"Cannot release {slot_name!r}: owned by {target['owner']!r} (use force=True)"
                    )
                conn.execute(
                    """
                    UPDATE pool_leases
                       SET status='free', owner='', model='', ticket_id=NULL, branch='',
                           write_scope_json='[]', leased_at=NULL, expires_at=NULL, updated_at=?
                     WHERE slot_name=?
                    """,
                    (now_s, slot_name),
                )
                row = dict(
                    conn.execute("SELECT * FROM pool_leases WHERE slot_name=?", (slot_name,)).fetchone()
                )
                row["write_scope"] = json.loads(row.pop("write_scope_json", "[]") or "[]")
                self.emit_event("lease_changed", {"action": "released", "lease": row}, conn=conn)
                conn.execute("COMMIT")
                return row
            except Exception:
                conn.execute("ROLLBACK")
                raise

    # ---- Raw Incidents (Noise Gate Before Minting ISSUE_TRACKER.md IDs) ------------------------

    def record_raw_incident(
        self,
        *,
        source: str,
        kind: str,
        summary: str,
        dedupe_key: str = "",
        session_id: str = "",
        build_id: int | None = None,
        severity: str = "medium",
        evidence_path: str = "",
        meta: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = _now_iso()
        dk = str(dedupe_key or "").strip()
        with self._lock, self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if dk:
                    # What has an issue already is counted there. On another build it is news again.
                    existing = conn.execute(
                        "SELECT * FROM raw_incidents WHERE dedupe_key = ? AND (status = 'unreviewed' "
                        "OR status = 'promoted' AND (? IS NULL OR build_id IS ?)) ORDER BY id DESC LIMIT 1",
                        (dk, build_id, build_id),
                    ).fetchone()
                    if (
                        existing is None
                        and kind == "engine_bug"
                        and dk.startswith("planner:engine_bug:quest:")
                    ):
                        _, _, quest_name = dk.removeprefix("planner:engine_bug:quest:").partition(":")
                        if quest_name:
                            existing = conn.execute(
                                "SELECT * FROM raw_incidents WHERE kind = 'engine_bug' "
                                "AND status = 'promoted' "
                                "AND (dedupe_key LIKE 'planner:engine_bug:%:' || ?) "
                                "AND (? IS NULL OR build_id IS ?) ORDER BY id DESC LIMIT 1",
                                (quest_name, build_id, build_id),
                            ).fetchone()
                    if existing is not None:
                        new_hits = int(existing["hit_count"]) + 1
                        conn.execute(
                            "UPDATE raw_incidents SET hit_count = ?, updated_at = ? WHERE id = ?",
                            (new_hits, now, int(existing["id"])),
                        )
                        out = dict(existing)
                        out["hit_count"] = new_hits
                        out["deduplicated"] = True
                        out["meta"] = json.loads(out.pop("meta_json", "{}") or "{}")
                        conn.execute("COMMIT")
                        return out
                cur = conn.execute(
                    """
                    INSERT INTO raw_incidents (
                        source, dedupe_key, session_id, build_id, kind, severity,
                        summary, evidence_path, meta_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        str(source),
                        dk,
                        str(session_id or ""),
                        build_id,
                        str(kind),
                        str(severity or "medium"),
                        str(summary),
                        str(evidence_path or ""),
                        json.dumps(meta or {}, default=str),
                        now,
                        now,
                    ),
                )
                inc_id = int(cur.lastrowid or 0)
                row = dict(conn.execute("SELECT * FROM raw_incidents WHERE id = ?", (inc_id,)).fetchone())
                row["meta"] = json.loads(row.pop("meta_json", "{}") or "{}")
                row["deduplicated"] = False
                self.emit_event("incident_recorded", {"incident": row}, conn=conn)
                conn.execute("COMMIT")
                return row
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def list_raw_incidents(self, *, status: str | None = None, limit: int = 50) -> list[dict[str, Any]]:
        with self._conn() as conn:
            if status:
                rows = conn.execute(
                    "SELECT * FROM raw_incidents WHERE status = ? ORDER BY id DESC LIMIT ?",
                    (status, int(limit)),
                ).fetchall()
            else:
                rows = conn.execute(
                    "SELECT * FROM raw_incidents ORDER BY id DESC LIMIT ?", (int(limit),)
                ).fetchall()
        out = []
        for r in rows:
            d = dict(r)
            d["meta"] = json.loads(d.pop("meta_json", "{}") or "{}")
            out.append(d)
        return out

    def mark_incident(self, incident_id: int, *, status: str, promoted_issue_id: str = "") -> dict[str, Any]:
        if status not in ("unreviewed", "promoted", "dismissed"):
            raise ValueError(f"Invalid incident status: {status!r}")
        now = _now_iso()
        with self._lock, self._conn() as conn:
            conn.execute(
                "UPDATE raw_incidents SET status = ?, promoted_issue_id = ?, updated_at = ? WHERE id = ?",
                (status, str(promoted_issue_id or ""), now, int(incident_id)),
            )
            row = conn.execute("SELECT * FROM raw_incidents WHERE id = ?", (int(incident_id),)).fetchone()
            if row is None:
                raise KeyError(f"Incident #{incident_id} not found")
            d = dict(row)
            d["meta"] = json.loads(d.pop("meta_json", "{}") or "{}")
            self.emit_event("incident_updated", {"incident": d}, conn=conn)
            return d

    # ---- Work Orders & Schema-Gated Completion Receipts ----------------------------------------

    def enqueue_work_order(
        self,
        *,
        queue: str,
        kind: str,
        title: str,
        summary: str = "",
        dedupe_key: str = "",
        routing_tag: str = "",
        issue_id: str = "",
        priority: int = 50,
        write_scope: Sequence[str] = (),
        payload: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        if queue not in VALID_QUEUES:
            raise ValueError(f"queue must be one of {VALID_QUEUES}, got {queue!r}")
        if not str(title or "").strip():
            raise ValueError("work order title is required")
        now = _now_iso()
        dk = str(dedupe_key or "").strip()
        norm_scope = [_norm_glob(s) for s in write_scope if str(s).strip()]

        with self._lock, self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if dk:
                    existing = conn.execute(
                        "SELECT * FROM work_orders WHERE dedupe_key = ? "
                        "AND status IN ('open', 'claimed') ORDER BY id DESC LIMIT 1",
                        (dk,),
                    ).fetchone()
                    if existing is not None:
                        hits = int(existing["hit_count"]) + 1
                        conn.execute(
                            "UPDATE work_orders SET hit_count = ?, updated_at = ? WHERE id = ?",
                            (hits, now, int(existing["id"])),
                        )
                        d = self._unpack_order(existing)
                        d["hit_count"] = hits
                        d["deduplicated"] = True
                        conn.execute("COMMIT")
                        return d
                cur = conn.execute(
                    """
                    INSERT INTO work_orders (
                        queue, kind, dedupe_key, routing_tag, title, summary, issue_id,
                        status, priority, write_scope_json, payload_json, created_at, updated_at
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, 'open', ?, ?, ?, ?, ?)
                    """,
                    (
                        queue,
                        str(kind).strip(),
                        dk,
                        str(routing_tag or "").strip(),
                        str(title).strip(),
                        str(summary or "").strip(),
                        str(issue_id or "").strip(),
                        int(priority),
                        json.dumps(norm_scope),
                        json.dumps(payload or {}, default=str),
                        now,
                        now,
                    ),
                )
                oid = int(cur.lastrowid or 0)
                row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (oid,)).fetchone()
                d = self._unpack_order(row)
                d["deduplicated"] = False
                self.emit_event("work_order_created", {"work_order": d}, conn=conn)
                conn.execute("COMMIT")
                return d
            except Exception:
                conn.execute("ROLLBACK")
                raise

    def _unpack_order(self, row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["write_scope"] = json.loads(d.pop("write_scope_json", "[]") or "[]")
        d["payload"] = json.loads(d.pop("payload_json", "{}") or "{}")
        d["receipt"] = json.loads(d.pop("receipt_json", "{}") or "{}")
        return d

    def get_work_order(self, ticket_id: int) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (int(ticket_id),)).fetchone()
            return self._unpack_order(row) if row else None

    def list_work_orders(
        self,
        *,
        queue: str | None = None,
        status: str | None = None,
        limit: int = 100,
    ) -> list[dict[str, Any]]:
        clauses = []
        params: list[Any] = []
        if queue:
            clauses.append("queue = ?")
            params.append(queue)
        if status:
            clauses.append("status = ?")
            params.append(status)
        where = f"WHERE {' AND '.join(clauses)}" if clauses else ""
        params.append(int(limit))
        with self._conn() as conn:
            rows = conn.execute(
                f"SELECT * FROM work_orders {where} "
                "ORDER BY CASE status WHEN 'claimed' THEN 0 WHEN 'open' THEN 1 ELSE 2 END, "
                "priority DESC, id DESC LIMIT ?",
                tuple(params),
            ).fetchall()
        return [self._unpack_order(r) for r in rows]

    def claim_work_order(
        self,
        *,
        owner: str,
        ticket_id: int | None = None,
        queue: str | None = None,
        slot_name: str = "",
        model: str = "",
        branch: str = "",
        active_gpu_slots: int = 0,
        certified_build_id: int | None = None,
    ) -> dict[str, Any] | None:
        clean_owner = str(owner or "").strip()
        if not clean_owner:
            raise ValueError("owner is required")
        now = _now_iso()

        with self._lock, self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                if ticket_id is not None:
                    row = conn.execute("SELECT * FROM work_orders WHERE id = ?", (int(ticket_id),)).fetchone()
                    if row is None:
                        conn.execute("ROLLBACK")
                        return None
                    if row["status"] not in ("open", "claimed"):
                        raise RuntimeError(f"Work order #{ticket_id} is {row['status']!r}, cannot claim")
                    if row["status"] == "claimed" and row["claimed_by"] != clean_owner:
                        raise RuntimeError(
                            f"Work order #{ticket_id} is already claimed by {row['claimed_by']!r}"
                        )
                else:
                    if queue:
                        row = conn.execute(
                            "SELECT * FROM work_orders WHERE queue = ? AND status = 'open' "
                            "ORDER BY priority DESC, id ASC LIMIT 1",
                            (queue,),
                        ).fetchone()
                    else:
                        row = conn.execute(
                            "SELECT * FROM work_orders WHERE status = 'open' "
                            "ORDER BY priority DESC, id ASC LIMIT 1"
                        ).fetchone()
                    if row is None:
                        conn.execute("ROLLBACK")
                        return None

                order = self._unpack_order(row)
                conn.execute(
                    "UPDATE work_orders SET status='claimed', claimed_by=?, "
                    "claimed_slot=?, updated_at=? WHERE id=?",
                    (clean_owner, str(slot_name or ""), now, int(order["id"])),
                )
                updated = self._unpack_order(
                    conn.execute("SELECT * FROM work_orders WHERE id = ?", (int(order["id"]),)).fetchone()
                )
                self.emit_event("work_order_claimed", {"work_order": updated}, conn=conn)
                conn.execute("COMMIT")
            except Exception:
                conn.execute("ROLLBACK")
                raise

        lease_info = None
        if slot_name:
            lease_info = self.acquire_lease(
                slot_name,
                owner=clean_owner,
                model=model,
                branch=branch or f"ticket-{updated['id']}",
                write_scope=updated["write_scope"],
                ticket_id=int(updated["id"]),
            )
        updated["lease"] = lease_info
        updated["situational_header"] = self.format_situational_header(
            updated,
            lease=lease_info,
            active_gpu_slots=active_gpu_slots,
            certified_build_id=certified_build_id,
        )
        return updated

    def format_situational_header(
        self,
        order: dict[str, Any],
        *,
        lease: dict[str, Any] | None = None,
        active_gpu_slots: int = 0,
        certified_build_id: int | None = None,
    ) -> str:
        wt_path = lease["worktree_path"] if lease else "(read-only / no worktree leased)"
        scope = (
            ", ".join(order.get("write_scope") or ())
            or "(unrestricted within leased worktree; docs/issues forbidden)"
        )
        req = self.required_receipt_fields(order["kind"])
        return "\n".join(
            [
                f"=== VIBQA OPS CLAIM HEADER: TICKET #{order['id']} [{order['queue']} · {order['kind']}] ===",
                f"Title:            {order['title']}",
                f"Issue ID:         {order.get('issue_id') or '(mint via vibqa tracker create)'}",
                f"Worktree Slot:    {wt_path}",
                f"Leased Scope:     {scope}",
                f"Certified Build:  #{certified_build_id or 'latest'} | GPU Slots: {active_gpu_slots} / 12",
                "Tracker Rule:     NEVER edit docs/ISSUE_TRACKER.md in a worktree; use `vibqa tracker`.",
                f"Required Receipt: {', '.join(req)}",
                f"Close Command:    uv run vibqa ops complete {order['id']} --receipt-json '<json>'",
                "==========================================================================",
            ]
        )

    @staticmethod
    def required_receipt_fields(kind: str) -> tuple[str, ...]:
        k = str(kind or "").upper()
        if k in ("CRASH_DETECTED", "PARITY_DIVERGENCE", "STATIC_CANDIDATE", "ENGINE_FIX"):
            return ("fork_pr_url", "repro_verified", "pe_audit_ok", "issue_id")
        if k in ("BUILD_READY", "BUILD_GATE"):
            return ("build_id", "verdict", "sweep_summary")
        if k in ("SCENARIO_REQUEST", "MINE_PLAY_SESSIONS"):
            return ("qa_commit_sha", "scenario_name", "run_ids", "verdict")
        if k in ("WEBUI_IMPLEMENT", "WEBUI_SPEC", "WEBUI_VISUAL_REVIEW"):
            return ("pytest_ok", "ruff_ok", "ui_check_ok")
        return ("pytest_ok", "ruff_ok")

    def complete_work_order(
        self,
        ticket_id: int,
        receipt: dict[str, Any],
        *,
        cfg: AppConfig | None = None,
        main_db: Any = None,
        release_slot: bool = True,
    ) -> dict[str, Any]:
        order = self.get_work_order(ticket_id)
        if order is None:
            raise KeyError(f"Work order #{ticket_id} not found")

        errors = self._validate_receipt(order, receipt, cfg=cfg, main_db=main_db)
        if errors:
            raise ValueError(
                f"Completion receipt rejected for ticket #{ticket_id} ({order['kind']}): " + "; ".join(errors)
            )

        now = _now_iso()
        with self._lock, self._conn() as conn:
            conn.execute(
                "UPDATE work_orders SET status='done', receipt_json=?, updated_at=? WHERE id=?",
                (json.dumps(receipt, default=str), now, int(ticket_id)),
            )
            updated = self._unpack_order(
                conn.execute("SELECT * FROM work_orders WHERE id = ?", (int(ticket_id),)).fetchone()
            )
            self.emit_event("work_order_completed", {"work_order": updated}, conn=conn)

        if release_slot and updated.get("claimed_slot"):
            try:
                self.release_lease(updated["claimed_slot"], force=True)
            except Exception:
                pass

        # If a build gate just certified a build, publish certified_build.json for career rollover!
        if (
            cfg is not None
            and str(order["kind"]).upper() in ("BUILD_READY", "BUILD_GATE")
            and str(receipt.get("verdict") or "").upper() == "CERTIFIED"
            and receipt.get("build_id") is not None
        ):
            cert_path = certified_build_file(cfg)
            cert_path.parent.mkdir(parents=True, exist_ok=True)
            cert_payload = {
                "build_id": int(receipt["build_id"]),
                "certified_at": now,
                "ticket_id": int(ticket_id),
                "capabilities": list(receipt.get("capabilities") or []),
                "sweep_summary": receipt.get("sweep_summary") or "",
            }
            cert_path.write_text(json.dumps(cert_payload, indent=2) + "\n", encoding="utf-8")
            self.emit_event("build_certified", cert_payload)

        return updated

    def _validate_receipt(
        self,
        order: dict[str, Any],
        receipt: dict[str, Any],
        *,
        cfg: AppConfig | None = None,
        main_db: Any = None,
    ) -> list[str]:
        if not isinstance(receipt, dict):
            return ["receipt must be a JSON object"]
        req = self.required_receipt_fields(order["kind"])
        errors: list[str] = []
        for field in req:
            val = receipt.get(field)
            if val is None or val == "":
                errors.append(f"missing required field '{field}'")
            elif field.endswith("_ok") or field == "repro_verified":
                if val is not True:
                    errors.append(f"'{field}' must be true (got {val!r})")

        if "issue_id" in req and cfg is not None and receipt.get("issue_id"):
            iid = str(receipt["issue_id"]).strip()
            issue_readme = cfg.repo_root / "docs" / "issues" / iid / "README.md"
            if not issue_readme.is_file():
                errors.append(f"issue page missing on main checkout: docs/issues/{iid}/README.md")

        if "run_ids" in req and main_db is not None and isinstance(receipt.get("run_ids"), list):
            rids = [int(x) for x in receipt["run_ids"] if str(x).isdigit()]
            if not rids:
                errors.append("'run_ids' must list at least one recorded vibqa run ID")
            else:
                active_ids = {int(r["id"]) for r in (main_db.active_runs() or ())}
                orphans = sorted(set(rids) & active_ids)
                if orphans:
                    errors.append(f"submitted run_ids still marked status='running': {orphans}")
        return errors

    # ---- Chat Leads & Messages -----------------------------------------------------------------

    def list_chat_leads(self) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute("SELECT * FROM chat_leads ORDER BY lead_id ASC").fetchall()
            out = []
            for r in rows:
                d = dict(r)
                cnt = conn.execute(
                    "SELECT COUNT(*) AS n, SUM(CASE WHEN status='queued' THEN 1 ELSE 0 END) AS q "
                    "FROM chat_messages WHERE lead_id = ?",
                    (d["lead_id"],),
                ).fetchone()
                d["message_count"] = int(cnt["n"] or 0) if cnt else 0
                d["queued_count"] = int(cnt["q"] or 0) if cnt else 0
                out.append(d)
            return out

    def get_chat_lead(self, lead_id: str) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM chat_leads WHERE lead_id = ?", (lead_id,)).fetchone()
            return dict(row) if row else None

    def update_chat_lead(self, lead_id: str, **fields: Any) -> dict[str, Any]:
        allowed = {"model", "effort", "native_session_id", "status", "active_turn_id", "last_error"}
        updates = {k: v for k, v in fields.items() if k in allowed}
        updates["updated_at"] = _now_iso()
        cols = ", ".join(f"{k} = ?" for k in updates)
        vals = (*updates.values(), lead_id)
        with self._lock, self._conn() as conn:
            conn.execute(f"UPDATE chat_leads SET {cols} WHERE lead_id = ?", vals)
            row = conn.execute("SELECT * FROM chat_leads WHERE lead_id = ?", (lead_id,)).fetchone()
            if row is None:
                raise KeyError(f"Unknown lead_id: {lead_id!r}")
            d = dict(row)
            d["queued_count"] = conn.execute(
                "SELECT COUNT(*) FROM chat_messages WHERE lead_id = ? AND status = 'queued'", (lead_id,)
            ).fetchone()[0]
            self.emit_event("lead_updated", {"lead": d}, conn=conn)
            return d

    def add_chat_message(
        self,
        *,
        lead_id: str,
        role: str,
        content: str = "",
        thoughts: str = "",
        tool_calls: list[dict[str, Any]] | None = None,
        context: dict[str, Any] | None = None,
        status: str = "done",
        delivery: str = "",
        usage: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        now = _now_iso()
        with self._lock, self._conn() as conn:
            cur = conn.execute(
                """
                INSERT INTO chat_messages (
                    lead_id, role, content, thoughts, tool_calls_json, context_json,
                    status, delivery, usage_json, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    lead_id,
                    role,
                    content,
                    thoughts,
                    json.dumps(tool_calls or [], ensure_ascii=False),
                    json.dumps(context or {}, ensure_ascii=False),
                    status,
                    delivery,
                    json.dumps(usage or {}, ensure_ascii=False),
                    now,
                    now,
                ),
            )
            mid = int(cur.lastrowid or 0)
            row = conn.execute("SELECT * FROM chat_messages WHERE id = ?", (mid,)).fetchone()
            d = self._unpack_msg(row)
            self.emit_event("chat_message", {"message": d}, conn=conn)
            return d

    def update_chat_message(
        self,
        msg_id: int,
        *,
        content: str | None = None,
        thoughts: str | None = None,
        tool_calls: list[dict[str, Any]] | None = None,
        status: str | None = None,
        delivery: str | None = None,
        usage: dict[str, Any] | None = None,
        emit: bool = True,
    ) -> dict[str, Any]:
        updates: dict[str, Any] = {"updated_at": _now_iso()}
        if content is not None:
            updates["content"] = content
        if thoughts is not None:
            updates["thoughts"] = thoughts
        if tool_calls is not None:
            updates["tool_calls_json"] = json.dumps(tool_calls, ensure_ascii=False)
        if status is not None:
            updates["status"] = status
        if delivery is not None:
            updates["delivery"] = delivery
        if usage is not None:
            updates["usage_json"] = json.dumps(usage, ensure_ascii=False)
        cols = ", ".join(f"{k} = ?" for k in updates)
        with self._lock, self._conn() as conn:
            conn.execute(f"UPDATE chat_messages SET {cols} WHERE id = ?", (*updates.values(), int(msg_id)))
            row = conn.execute("SELECT * FROM chat_messages WHERE id = ?", (int(msg_id),)).fetchone()
            if row is None:
                raise KeyError(f"Message #{msg_id} not found")
            d = self._unpack_msg(row)
            if emit:
                message = d
                if d["status"] == "streaming":
                    keys = ("id", "lead_id", "role", "status", "delivery", "created_at", "updated_at")
                    message = {k: d[k] for k in keys}
                    message.update(thoughts_len=len(d["thoughts"]), partial=True)
                    for key in ("content", "thoughts", "tool_calls", "usage"):
                        if key in updates or f"{key}_json" in updates:
                            message[key] = d[key]
                self.emit_event("chat_delta", {"message": message}, conn=conn)
            return d

    def get_chat_message(self, lead_id: str, msg_id: int) -> dict[str, Any] | None:
        with self._conn() as conn:
            row = conn.execute(
                "SELECT * FROM chat_messages WHERE lead_id = ? AND id = ?", (lead_id, msg_id)
            ).fetchone()
        return self._unpack_msg(row) if row else None

    def list_chat_messages(self, lead_id: str, *, limit: int = 80) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM (SELECT * FROM chat_messages WHERE lead_id = ? "
                "ORDER BY id DESC LIMIT ?) ORDER BY id ASC",
                (lead_id, int(limit)),
            ).fetchall()
        return [self._unpack_msg(r) for r in rows]

    def unfinished_chat_messages(self, lead_id: str) -> list[dict[str, Any]]:
        with self._conn() as conn:
            rows = conn.execute(
                "SELECT * FROM chat_messages WHERE lead_id = ? "
                "AND (status = 'streaming' OR delivery IN ('pending', 'sending'))",
                (lead_id,),
            ).fetchall()
        return [self._unpack_msg(row) for row in rows]

    def take_queued_for_steer(self, lead_id: str, message_id: int) -> dict[str, Any]:
        with self._lock, self._conn() as conn:
            row = conn.execute(
                "UPDATE chat_messages SET status='done', delivery='pending', updated_at=? "
                "WHERE lead_id=? AND id=? AND role='user' AND status='queued' AND delivery='' RETURNING *",
                (_now_iso(), lead_id, message_id),
            ).fetchone()
            if row is None:
                raise ValueError("This message is no longer in the queue.")
            message = self._unpack_msg(row)
            self.emit_event("chat_delta", {"message": message}, conn=conn)
            return message

    def prioritize_agy_message(
        self, conn: sqlite3.Connection, lead_id: str, message_id: int, expected_turn_id: int
    ) -> None:
        """Promote the original row in the same transaction as the targeted stop request."""
        row = conn.execute(
            """
            UPDATE chat_messages SET delivery='priority', updated_at=?
            WHERE id=? AND lead_id=? AND role='user' AND status='queued' AND delivery=''
              AND EXISTS (SELECT 1 FROM chat_leads l WHERE l.lead_id=chat_messages.lead_id
                          AND l.harness='agy' AND l.status='running' AND l.active_turn_id=?)
              AND NOT EXISTS (SELECT 1 FROM chat_messages m WHERE m.lead_id=chat_messages.lead_id
                              AND m.status='queued' AND m.delivery='priority')
            RETURNING *
            """,
            (_now_iso(), message_id, lead_id, expected_turn_id),
        ).fetchone()
        if row is None:
            raise ValueError("The task or queue changed. Review the chat before forcing a message.")
        self.emit_event("chat_delta", {"message": self._unpack_msg(row)}, conn=conn)

    def pop_next_queued_user_message(self, lead_id: str, *, delivery: str = "") -> dict[str, Any] | None:
        with self._lock, self._conn() as conn:
            conn.execute("BEGIN IMMEDIATE")
            try:
                row = conn.execute(
                    "SELECT * FROM chat_messages WHERE lead_id = ? AND role = 'user' "
                    "AND status = 'queued' ORDER BY delivery = 'priority' DESC, id LIMIT 1",
                    (lead_id,),
                ).fetchone()
                if row is None:
                    conn.execute("COMMIT")
                    return None
                conn.execute(
                    "UPDATE chat_messages SET status = 'done', delivery = ?, updated_at = ? WHERE id = ?",
                    (delivery, _now_iso(), int(row["id"])),
                )
                updated = conn.execute(
                    "SELECT * FROM chat_messages WHERE id = ?", (int(row["id"]),)
                ).fetchone()
                message = self._unpack_msg(updated)
                self.emit_event("chat_delta", {"message": message}, conn=conn)
                conn.execute("COMMIT")
                return message
            except Exception:
                conn.execute("ROLLBACK")
                raise

    @staticmethod
    def _unpack_msg(row: sqlite3.Row | dict[str, Any]) -> dict[str, Any]:
        d = dict(row)
        d["tool_calls"] = json.loads(d.pop("tool_calls_json", "[]") or "[]")
        d["context"] = json.loads(d.pop("context_json", "{}") or "{}")
        d["usage"] = json.loads(d.pop("usage_json", "{}") or "{}")
        return d
