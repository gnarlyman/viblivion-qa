"""The AI play session store (`<artifacts_root>/ai_sessions/<id>/`) as other processes see it: the WebUI's
AI Sessions page, `/api/active`, sweeps sizing their pools and play sessions waiting for a game slot
(docs/AI_PLAY_DESIGN.md, "Live AI Sessions page" and "Scheduling and isolation").

Everything here only reads what the session writes: the tails of its append-only journals
(`status.jsonl`, `events.jsonl`) and its write-once files (`manifest.json`, `result.json`). Nothing waits
on, signals or slows the session or its game, and no read can make a session write fail (AI-3). Reads are
cached by file mtime and size, so a page polling every second costs a `stat` per session.
"""

from __future__ import annotations

import json
import os
import re
import sqlite3
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vibqa.play import journal
from vibqa.procinfo import probe_process

SESSION_ID_RE = re.compile(r"^[A-Za-z0-9_.-]{1,80}$")
FRAME_RE = re.compile(r"^t\d{4,6}\.png$")
ACTIVE_STATES = {"waiting_slot", "starting", "admitted", "booting", "playing", "paused", "stopping"}
# Active but not yet holding a game slot: a session that waits must not count against the others that wait,
# or two sessions after the last free slot each see the other and both wait out `slot_wait_s`.
UNADMITTED_STATES = {"starting", "waiting_slot"}
ADMISSION_LOCK = "_admission.lock"
ADMISSION_LOCK_STALE_S = 30.0
QUIET_S = 3600.0

REPLACE_TRIES = 40  # ~2 s in all


def replace_retry(tmp: Path, dst: Path) -> None:
    """Publish a complete mailbox command or current status despite concurrent reads.
    On Windows a rename over a file another process holds open
    fails with PermissionError; retry briefly."""
    import time

    for i in range(REPLACE_TRIES):
        try:
            os.replace(tmp, dst)
            return
        except PermissionError:
            if i == REPLACE_TRIES - 1:
                raise
            time.sleep(0.005 * (i + 1) if i < 8 else 0.05)


_cache_lock = threading.Lock()
_json_cache: dict[str, tuple[tuple[int, int], Any]] = {}


def read_json_cached(p: Path) -> Any:
    """Parsed JSON of `p`, re-read only when its mtime or size changes; None if missing or unreadable
    (a reader can meet a file mid-replace on Windows: the previous parse is kept)."""
    key = str(p)
    try:
        st = p.stat()
    except OSError:
        return None
    sig = (st.st_mtime_ns, st.st_size)
    with _cache_lock:
        hit = _json_cache.get(key)
        if hit is not None and hit[0] == sig:
            return hit[1]
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return hit[1] if hit is not None else None
    with _cache_lock:
        if len(_json_cache) > 4096:
            _json_cache.clear()
        _json_cache[key] = (sig, doc)
    return doc


def owner_alive(status: dict[str, Any]) -> bool:
    """The session process that wrote `status` still runs: its pid exists and, when the status records it,
    with the same creation time (a reused pid is someone else)."""
    pid = status.get("pid")
    if not isinstance(pid, int):
        return False
    state, started = probe_process(pid)
    if state != "alive":
        return False
    want = status.get("pid_started")
    if isinstance(want, int) and started is None:
        return not _quiet(status)
    return not (isinstance(want, int) and isinstance(started, int) and started != want)


def _quiet(status: dict[str, Any]) -> bool:
    """Nothing written for an hour. Then a process with its pid whose start cannot be read is a stranger:
    Windows gave the pid of a session of 18 December to a system service (AI-555)."""
    try:
        said = datetime.fromisoformat(str(status.get("updated_at")))
    except ValueError:
        return False
    return (datetime.now(UTC) - said).total_seconds() > QUIET_S


STATUS_FILES = ("status.jsonl", "status.json")  # the journal; the single file of sessions before AI-3

_status_cache: dict[str, tuple[tuple[int, int], Any]] = {}


def status_path(d: Path) -> Path | None:
    for name in STATUS_FILES:
        p = d / name
        if p.is_file():
            return p
    return None


def current_status(d: Path) -> dict[str, Any] | None:
    """The session's current status: the last complete line of status.jsonl (only its tail is read, and
    only when the file grew), or a legacy status.json."""
    p = status_path(d)
    if p is None:
        return None
    if p.name == "status.json":
        doc = read_json_cached(p)
        return doc if isinstance(doc, dict) else None
    return _last_line_cached(p)


def _last_line_cached(p: Path) -> dict[str, Any] | None:
    try:
        st = p.stat()
    except OSError:
        return None
    sig = (st.st_mtime_ns, st.st_size)
    key = str(p)
    with _cache_lock:
        hit = _status_cache.get(key)
    if hit is not None and hit[0] == sig:
        return hit[1]
    doc = journal.last_line(p)
    if not isinstance(doc, dict):
        return hit[1] if hit is not None else None
    with _cache_lock:
        if len(_status_cache) > 4096:
            _status_cache.clear()
        _status_cache[key] = (sig, doc)
    return doc


def session_dirs(root: Path) -> list[Path]:
    """Session directories, newest first (by the status file's mtime)."""
    out: list[tuple[int, Path]] = []
    try:
        it = os.scandir(root)
    except OSError:
        return []
    with it:
        for e in it:
            if (
                not e.is_dir(follow_symlinks=False)
                or e.name.startswith("_")
                or not SESSION_ID_RE.match(e.name)
            ):
                continue
            m = None
            for name in STATUS_FILES:
                try:
                    m = os.stat(os.path.join(e.path, name)).st_mtime_ns  # by path: current for open files
                    break
                except OSError:
                    continue
            if m is not None:
                out.append((m, Path(e.path)))
    out.sort(key=lambda x: x[0], reverse=True)
    return [p for _, p in out]


def is_active(d: Path, status: dict[str, Any] | None = None) -> bool:
    """Running: no result.json yet, an active state and a live owner process (a killed session leaves
    state `playing` behind; the pid check keeps it from holding a slot forever)."""
    if (d / "result.json").is_file():
        return False
    st = status if status is not None else current_status(d)
    if not isinstance(st, dict) or st.get("state") not in ACTIVE_STATES:
        return False
    return owner_alive(st)


def last_event(d: Path) -> dict[str, Any] | None:
    """The newest events.jsonl line (it carries the observation the model sees next); cached by size."""
    return _last_line_cached(d / "events.jsonl")


def load_turns(d: Path) -> list[dict[str, Any]]:
    """turns.jsonl in turn order. Records are appended once complete, so a model turn's dialogue sub-steps
    precede it on disk; a torn last line is skipped."""
    path = d / "turns.jsonl"
    rows = [r for r in journal.read_lines(path) if isinstance(r, dict)] if journal.kept(path) else []
    chapters = d / "chapters"
    if chapters.is_dir():
        from vibqa.play.soak.chapters import SEAL, read_chapter

        for chapter in chapters.iterdir():
            if not chapter.name.isdecimal():
                continue
            if (chapter / SEAL).is_file():
                rows.extend(read_chapter(chapter))
            elif is_active(d):
                # Only the live viewer accepts a still-growing tail.
                rows.extend(r for r in journal.read_lines(chapter / "turns.jsonl") if isinstance(r, dict))
    return sorted(rows, key=lambda r: int(r.get("turn", 0)))


def active_sessions(root: Path, *, exclude: str | None = None) -> list[dict[str, Any]]:
    """Brief rows for the running sessions (for /api/active and admission)."""
    return _active_rows([d for d in session_dirs(root) if d.name != exclude])


def _active_rows(dirs: list[Path]) -> list[dict[str, Any]]:
    out = []
    for d in dirs:
        st = current_status(d)
        if not isinstance(st, dict) or not is_active(d, st):
            continue
        out.append(
            {
                "session_id": d.name,
                "state": st.get("state"),
                "goal": st.get("goal"),
                "model": st.get("model"),
                "turn": st.get("turn"),
                "game_pid": st.get("game_pid"),
                "updated_at": st.get("updated_at"),
            }
        )
    return out


def _status_mtime(d: Path) -> int:
    for name in STATUS_FILES:
        try:
            return os.stat(d / name).st_mtime_ns
        except OSError:
            continue
    return 0


class SessionIndex:
    """The session folders for a page that asks every second. Thousands of finished sessions never change,
    so a full look at the disk happens in the background, at most every `rescan_s`. In between only new
    folders, the sessions that may still change and the newest finished ones are looked at."""

    def __init__(self, root: Path, *, rescan_s: float = 60.0) -> None:
        self.root = root
        self.rescan_s = rescan_s
        self._lock = threading.Lock()
        self._scanning = threading.Lock()
        self._dirs: list[Path] | None = None
        self._active: dict[str, Path] = {}
        self._at = 0.0
        self._root_sig = 0

    def _scan(self) -> None:
        with self._scanning:
            try:
                sig = os.stat(self.root).st_mtime_ns
            except OSError:
                sig = 0
            dirs = session_dirs(self.root)
            active = {d.name: d for d in dirs if is_active(d)}
            with self._lock:
                self._dirs, self._active = dirs, active
                self._at, self._root_sig = time.monotonic(), sig

    def _refresh(self) -> None:
        try:
            changed = os.stat(self.root).st_mtime_ns != self._root_sig  # a session was added or removed
        except OSError:
            changed = False
        if self._dirs is None:
            self._scan()
        elif changed:
            # Look only at the new folders now: a run that just started must show at once.
            known = {d.name for d in self._dirs}
            try:
                sig = os.stat(self.root).st_mtime_ns
                with os.scandir(self.root) as it:
                    new = [Path(e.path) for e in it if e.name not in known and SESSION_ID_RE.match(e.name)
                           and not e.name.startswith("_")]
            except OSError:
                return
            new = [d for d in new if current_status(d) is not None]
            with self._lock:
                self._dirs = new + self._dirs
                self._active.update({d.name: d for d in new})
                if new:
                    self._root_sig = sig
        if time.monotonic() - self._at > self.rescan_s and not self._scanning.locked():
            self._at = time.monotonic()
            threading.Thread(target=self._scan, name="session-index", daemon=True).start()

    def dirs(self, recent: int) -> list[Path]:
        """Every session that may be active and the `recent` newest others (with some to spare), newest
        first, as `session_dirs` orders them."""
        self._refresh()
        with self._lock:
            picked = list(self._active.values())
            picked += [d for d in (self._dirs or []) if d.name not in self._active][: recent + 8]
        return sorted(picked, key=_status_mtime, reverse=True)

    def everything(self) -> list[Path]:
        """All of them, newest first as of the last look at the disk."""
        self._refresh()
        with self._lock:
            return list(self._dirs or [])

    def active(self) -> list[dict[str, Any]]:
        return _active_rows(self.dirs(0))


# ---- host-wide game slots ----


def viblivion_processes() -> list[int]:
    """PIDs of running Oblivion64.exe (every Viblivion game on the host: sweeps, runs, play sessions)."""
    if os.name != "nt":
        return []
    try:
        res = subprocess.run(
            ["tasklist", "/FI", "IMAGENAME eq Oblivion64.exe", "/FO", "CSV", "/NH"],
            capture_output=True,
            text=True,
            timeout=20,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.SubprocessError):
        return []
    pids = []
    for line in res.stdout.splitlines():
        parts = [p.strip('"') for p in line.split('","')]
        if len(parts) > 1 and parts[0].lower() == "oblivion64.exe":
            try:
                pids.append(int(parts[1]))
            except ValueError:
                pass
    return pids


def sweep_reserved(db_path: Path) -> int:
    """Viblivion pool width the running sweeps were started with (a sweep between scenarios has fewer
    games alive than it will start again). Read-only; 0 if the DB is absent or busy."""
    if not db_path.is_file():
        return 0
    try:
        con = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=2)
    except sqlite3.Error:
        return 0
    try:
        rows = con.execute(
            "SELECT params_json, pid FROM batches WHERE status = 'running' "
            "AND datetime(updated_at) >= datetime('now', '-90 seconds')"
        ).fetchall()
    except sqlite3.Error:
        return 0
    finally:
        con.close()
    total = 0
    for params_json, pid in rows:
        if isinstance(pid, int) and probe_process(pid)[0] != "alive":
            continue
        try:
            params = json.loads(params_json or "{}")
        except ValueError:
            continue
        pv = params.get("parallel_viblivion")
        if isinstance(pv, int) and pv > 0:
            total += pv
    return total


def slots_in_use(
    sessions_root: Path, db_path: Path, *, exclude: str | None = None,
    plays: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """Games the host carries now: the larger of the live Oblivion64 count and what is reserved (running
    sweeps' pool widths plus running play sessions). A play session counts as one game."""
    procs = viblivion_processes()
    sweeps = sweep_reserved(db_path)
    if plays is None:
        plays = active_sessions(sessions_root, exclude=exclude)
    admitted = [p["session_id"] for p in plays if p["state"] not in UNADMITTED_STATES]
    reserved = sweeps + len(admitted)
    return {
        "in_use": max(len(procs), reserved),
        "processes": len(procs),
        "sweep_reserved": sweeps,
        "play_sessions": admitted,
        "waiting_sessions": [p["session_id"] for p in plays if p["state"] in UNADMITTED_STATES],
    }


class AdmissionLock:
    """Host-wide mutex around "check the slots, then mark this session admitted", so two sessions never
    both take the last slot. An `O_EXCL` file under the sessions root holding the owner's pid; a lock whose
    owner is dead or that is older than ADMISSION_LOCK_STALE_S (a crashed holder) is broken. Held for
    milliseconds: one slot count and one status line."""

    def __init__(self, sessions_root: Path, *, timeout_s: float = 60.0, poll_s: float = 0.05) -> None:
        self.path = sessions_root / ADMISSION_LOCK
        self.timeout_s = timeout_s
        self.poll_s = poll_s
        self._fd: int | None = None

    def _stale(self) -> bool:
        import time

        try:
            st = self.path.stat()
            raw = self.path.read_text(encoding="utf-8").split()
        except OSError:
            return False  # gone (released) or held exclusively: retry
        if time.time() - st.st_mtime > ADMISSION_LOCK_STALE_S:
            return True
        try:
            pid = int(raw[0])
        except (IndexError, ValueError):
            return False  # being written
        return probe_process(pid)[0] != "alive"

    def __enter__(self) -> AdmissionLock:
        import time

        self.path.parent.mkdir(parents=True, exist_ok=True)
        deadline = time.monotonic() + self.timeout_s
        while True:
            try:
                self._fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(self._fd, f"{os.getpid()} {time.time():.3f}\n".encode())
                return self
            except (FileExistsError, PermissionError) as exc:
                # PermissionError: Windows refuses the create while a delete of the old file is pending.
                if isinstance(exc, FileExistsError) and self._stale():
                    self._remove()
                    continue
                if time.monotonic() >= deadline:
                    raise TimeoutError(f"admission lock {self.path} held") from None
                time.sleep(self.poll_s)

    def _remove(self) -> None:
        """Delete the lock file. On Windows the delete fails while a waiter has the file open to read its
        owner; retry, or the file outlives its holder and every waiter stalls until it is stale."""
        import time

        for _ in range(200):
            try:
                os.unlink(self.path)
                return
            except FileNotFoundError:
                return
            except PermissionError:
                time.sleep(0.01)

    def __exit__(self, *exc: object) -> None:
        if self._fd is not None:
            os.close(self._fd)
            self._fd = None
            self._remove()


# ---- live feed for the WebUI ----


def tail_events(d: Path, *, since: int = -1, limit: int = 40) -> list[dict[str, Any]]:
    """The last `limit` lines of `events.jsonl` with model_turn > since. Reads only the file's tail."""
    p = d / "events.jsonl"
    try:
        size = p.stat().st_size
    except OSError:
        return []
    chunk = min(size, 64 * 1024)
    out: list[dict[str, Any]] = []
    with p.open("rb") as fh:
        while True:
            fh.seek(size - chunk)
            raw = fh.read(chunk)
            lines = raw.split(b"\n")
            if chunk < size:
                lines = lines[1:]  # first line may be cut
            out = []
            for ln in lines:
                if not ln.strip():
                    continue
                try:
                    ev = json.loads(ln)
                except ValueError:
                    continue
                if int(ev.get("model_turn", -1)) > since:
                    out.append(ev)
            if len(out) >= limit or chunk >= size or (out and int(out[0].get("model_turn", 0)) <= since + 1):
                break
            chunk = min(size, chunk * 4)
    return out[-limit:]
