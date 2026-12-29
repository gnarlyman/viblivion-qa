"""Local Lead chat owner. Only this process opens provider pipes or recovers abandoned turns.

Web processes submit short commands through ops.sqlite. There is no extra network listener.
A separate SQLite lock file enforces a single owner without locking the Ops DB during inference.

One-time cutover from a legacy owner (missing or null code_sha):
1. Stage matching web and chat exports, including the scheduled task entry points. Pause new
   submissions and automatic starts. Leave the old owner running while existing turns drain.
2. From a separate maintenance process, pin the owner's process handle and verify its start
   time, command line and home. Take BEGIN IMMEDIATE on ops.sqlite with zero busy timeout.
   Recheck that chat_service still has that PID with a fresh heartbeat and legacy capabilities,
   no chat_leads row has status='running' or an active_turn_id, and chat_requests is empty.
   On contention, uncertainty or a failed check, roll back and defer. Never wait for idle
   under this lock. It blocks new submissions and heartbeat writes.
3. While holding the lock, stop only that verified idle legacy process. Confirm exit promptly
   before clearing its own chat_service row and committing. Roll back if exit is uncertain.
   Never delete chat-owner.lock or clear requests to force a cutover.
4. Start the staged chat owner and verify the new PID, heartbeat, steering and matching code_sha
   in the web overview before reopening submissions. Subsequent upgrades retire cooperatively.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import logging
import os
import sqlite3
import subprocess
import sys
import threading
import time
from contextlib import closing
from pathlib import Path
from typing import Any

from vibqa.db import Database
from vibqa.ops.agy_chat import supports_acp
from vibqa.ops.chat_harness import LeadChatCoordinator, discover_cli_binaries
from vibqa.ops.store import OpsStore

LOG = logging.getLogger(__name__)
_REQUEST_SECONDS = 10
_STALE_SECONDS = 8


def _code_sha() -> str | None:
    """Compare the loaded owner with its deployment, including added and removed modules."""
    digest = hashlib.sha256()
    try:
        for source in sorted(Path(__file__).parent.glob("*.py")):
            digest.update(source.name.encode() + b"\0")
            digest.update(source.read_bytes() + b"\0")
    except OSError:
        return None  # A partial deployment is not a reason to stop serving.
    return digest.hexdigest()


def _advertise(conn: sqlite3.Connection, steering: set[str], code_sha: str | None) -> None:
    # Migrate only under the owner lock. A legacy service still uses a positional
    # three-column INSERT, so opening the WebUI must not change its table shape.
    columns = {r["name"] for r in conn.execute("PRAGMA table_info(chat_capabilities)")}
    if "code_sha" not in columns:
        conn.execute("ALTER TABLE chat_capabilities ADD COLUMN code_sha TEXT")
    if "refresh_requested" not in columns:
        conn.execute("ALTER TABLE chat_capabilities ADD COLUMN refresh_requested INTEGER NOT NULL DEFAULT 0")
    conn.execute(
        "INSERT OR REPLACE INTO chat_capabilities(singleton,pid,steering,code_sha) VALUES(1,?,?,?)",
        (os.getpid(), json.dumps(sorted(steering)), code_sha),
    )


class EventStore(OpsStore):
    """Forward chat and Ops events onto the shared WebUI event stream, even during downtime."""

    def __init__(self, path: Path, db: Database) -> None:
        self.db = db
        super().__init__(path)

    def emit_event(self, topic: str, payload: dict[str, Any], *, conn: Any = None) -> int:
        eid = super().emit_event(topic, payload, conn=conn)
        try:
            self.db.emit_event(f"ops_{topic}", {"ops_event_id": eid, **payload})
        except Exception:
            LOG.exception("Could not forward Ops event %s", eid)
        return eid


class ChatUnavailable(RuntimeError):
    pass


class ChatClient:
    def __init__(self, store: OpsStore, workdir: Path) -> None:
        self.store = store
        self.workdir = workdir
        self._start_lock = threading.Lock()
        self._last_start = float("-inf")

    def status(self) -> dict[str, Any]:
        with self.store._conn() as conn:
            row = conn.execute(
                "SELECT s.pid, s.heartbeat, c.* FROM chat_service s "
                "LEFT JOIN chat_capabilities c ON c.pid=s.pid"
            ).fetchone()
        return {
            "pid": row["pid"] if row else None,
            "code_sha": row["code_sha"] if row and "code_sha" in row.keys() else None,
            "steering": json.loads(row["steering"]) if row and row["steering"] else [],
            "online": bool(row and time.time() - row["heartbeat"] < _STALE_SECONDS),
        }

    def _start_if_needed(self) -> None:
        # Portable installs can also run without Task Scheduler. Never replace a live owner.
        with self._start_lock:
            status = self.status()
            if status["online"]:
                # An exported WebUI may use a different directory from the old owner.
                # Only that owner can tell when all its provider pipes are idle.
                if status["code_sha"] and (desired := _code_sha()) and desired != status["code_sha"]:
                    with self.store._conn() as conn:
                        conn.execute(
                            "UPDATE chat_capabilities SET refresh_requested=1 "
                            "WHERE pid=? AND code_sha=? AND refresh_requested=0",
                            (status["pid"], status["code_sha"]),
                        )
                return
            if time.monotonic() - self._last_start < 3:
                return
            directory = self.store.db_path.parent
            options: dict[str, Any] = {}
            if os.name == "nt":
                options["creationflags"] = subprocess.CREATE_NO_WINDOW | subprocess.CREATE_BREAKAWAY_FROM_JOB
            else:
                options["start_new_session"] = True
            local = Path(__file__).resolve().parents[3] / "service" / "run-local.py"
            preview = local.is_file() and local == Path(sys.argv[0]).resolve()
            entry = [str(local), "chat"] if preview else ["-m", "vibqa.ops.chat_service"]
            command = [
                sys.executable,
                *entry,
                "--home",
                str(directory.parent),
                "--workdir",
                str(self.workdir),
            ]
            with (directory / "chat-service.log").open("ab") as log:
                try:
                    subprocess.Popen(
                        command,
                        cwd=self.workdir,
                        stdin=subprocess.DEVNULL,
                        stdout=log,
                        stderr=log,
                        close_fds=True,
                        **options,
                    )
                except OSError as exc:
                    raise ChatUnavailable("Failed to start chat service") from exc
            self._last_start = time.monotonic()

    def request(self, action: str, lead_id: str, **params: Any) -> dict[str, Any]:
        self._start_if_needed()
        deadline = time.monotonic() + _REQUEST_SECONDS
        next_check = time.monotonic() + 0.25
        with self.store._conn() as conn:
            force_queued = action == "force_queued"
            with conn:
                if force_queued:
                    # Reserve the existing prompt before the owner can drain the queue.
                    # The owner also checks the turn ID when processing the interrupt.
                    conn.execute("BEGIN IMMEDIATE")
                    self.store.prioritize_agy_message(
                        conn, lead_id, params.pop("message_id"), params["expected_turn_id"]
                    )
                    action = "interrupt"
                request_id = conn.execute(
                    "INSERT INTO chat_requests(action,payload,expires_at) VALUES(?,?,?)",
                    (action, json.dumps({"lead_id": lead_id, **params}), time.time() + _REQUEST_SECONDS),
                ).lastrowid
            while True:
                row = conn.execute("SELECT response FROM chat_requests WHERE id=?", (request_id,)).fetchone()
                if row and row["response"]:
                    result = json.loads(row["response"])
                    conn.execute("DELETE FROM chat_requests WHERE id=?", (request_id,))
                    if failure := result.get("error"):
                        kind = {"KeyError": KeyError, "ValueError": ValueError}.get(result["type"])
                        raise (kind or ChatUnavailable)(failure)
                    return result["data"]
                if time.monotonic() >= deadline:
                    # Atomically cancel only an unclaimed request. Never retry an ambiguous send.
                    if conn.execute(
                        "DELETE FROM chat_requests WHERE id=? AND claimed=0", (request_id,)
                    ).rowcount:
                        if force_queued:
                            raise ChatUnavailable("Message prioritized. Stop timed out. Check chat.")
                        raise ChatUnavailable("Chat service unavailable. Request was not sent.")
                    raise ChatUnavailable("Delivery uncertain. Check the conversation before retrying.")
                if time.monotonic() >= next_check:
                    # An idle owner may retire between the initial check and the
                    # INSERT. Wake its successor without ever resubmitting the request.
                    self._start_if_needed()
                    next_check = time.monotonic() + 0.5
                time.sleep(0.025)


def _dispatch(coordinator: LeadChatCoordinator, action: str, payload: str) -> str:
    try:
        handlers = {
            "send": coordinator.send_user_message,
            "steer_queued": coordinator.steer_queued,
            "interrupt": coordinator.interrupt,
            "reset": coordinator.reset_session,
        }
        data = handlers[action](**json.loads(payload))
        return json.dumps({"data": data})
    except (KeyError, ValueError) as exc:
        return json.dumps({"error": str(exc), "type": type(exc).__name__})
    except Exception:
        LOG.exception("Failed chat request")
        return json.dumps({"error": "Chat command failed. Check history before retrying.", "type": "error"})


def serve(home: Path, workdir: Path, stop: threading.Event | None = None) -> None:
    directory = home / "db"
    directory.mkdir(parents=True, exist_ok=True)
    stop = stop or threading.Event()
    with closing(sqlite3.connect(directory / "chat-owner.lock", timeout=0)) as owner:
        try:
            owner.execute("BEGIN EXCLUSIVE")
        except sqlite3.OperationalError as exc:
            if exc.sqlite_errorcode == sqlite3.SQLITE_BUSY:
                return
            raise
        loaded = _code_sha()
        db = Database(directory / "vibqa.sqlite")
        if not db.db_path.is_file():
            db.init_schema()
        store = EventStore(directory / "ops.sqlite", db)
        coordinator = LeadChatCoordinator(
            store, workdir=workdir, steer_peers=True, agy_acp=supports_acp(discover_cli_binaries()["agy"])
        )
        with store._conn() as conn:
            _advertise(conn, coordinator.steerable, loaded)
            conn.execute(
                "UPDATE chat_requests SET response=? WHERE claimed=1 AND response IS NULL",
                (json.dumps({"type": "error", "error": "Chat service restarted. Check history."}),),
            )
            maintenance_stop = threading.Event()
            maintenance = threading.Thread(
                target=store.drain_old_events, args=(maintenance_stop,),
                daemon=True, name="ops-event-retention"
            )
            maintenance.start()
            next_heartbeat = 0.0
            try:
                while not stop.is_set():
                    heartbeat = time.monotonic() >= next_heartbeat
                    if heartbeat:
                        conn.execute(
                            "INSERT OR REPLACE INTO chat_service VALUES(1,?,?)", (os.getpid(), time.time())
                        )
                        conn.execute("DELETE FROM chat_requests WHERE expires_at < ?", (time.time() - 60,))
                        next_heartbeat = time.monotonic() + 2
                    row = conn.execute(
                        "SELECT id,action,payload FROM chat_requests "
                        "WHERE claimed=0 AND expires_at>? ORDER BY id LIMIT 1",
                        (time.time(),),
                    ).fetchone()
                    # Only this thread dispatches new requests. Leave unclaimed
                    # requests intact for the successor when the last turn finishes.
                    if (heartbeat or row) and loaded and coordinator.idle():
                        requested = conn.execute(
                            "SELECT refresh_requested FROM chat_capabilities WHERE singleton=1"
                        ).fetchone()
                        if (requested and requested[0]) or _code_sha() not in (None, loaded):
                            LOG.info("Chat code changed. Retiring idle owner %s", os.getpid())
                            return
                    if not row:
                        stop.wait(0.08)
                        continue
                    # Claim before touching a provider. A dead HTTP client cannot replay this command.
                    if not conn.execute(
                        "UPDATE chat_requests SET claimed=1,payload='' WHERE id=? AND expires_at>?",
                        (row["id"], time.time()),
                    ).rowcount:
                        continue
                    response = _dispatch(coordinator, row["action"], row["payload"])
                    conn.execute("UPDATE chat_requests SET response=? WHERE id=?", (response, row["id"]))
            finally:
                maintenance_stop.set()
                maintenance.join(timeout=1)
                conn.execute("DELETE FROM chat_service WHERE pid=?", (os.getpid(),))


def main() -> None:
    from vibqa.config import load_config

    cfg = load_config()
    parser = argparse.ArgumentParser(description="Run the independent Ops chat service")
    parser.add_argument("--home", type=Path, default=cfg.artifacts_root)
    parser.add_argument("--workdir", type=Path, default=cfg.repo_root)
    args = parser.parse_args()
    serve(args.home.resolve(), args.workdir.resolve())


if __name__ == "__main__":
    main()
