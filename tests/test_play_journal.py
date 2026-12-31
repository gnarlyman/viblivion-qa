"""Append-only session files (AI-3): no reader can make a session write fail, torn tails are ignored,
control survives read errors, and nothing in vibqa.play renames or deletes what a reader may hold."""

from __future__ import annotations

import ctypes
import os
import re
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest

from tests.test_play_session import _session, env  # noqa: F401
from vibqa.play import journal, store
from vibqa.play.cli import _control
from vibqa.play.drivers import MockDriver

PLAY_SRC = Path(__file__).resolve().parents[1] / "src" / "vibqa" / "play"


# ---- journal primitives ----


def test_last_line_and_read_lines_skip_a_torn_tail(tmp_path: Path) -> None:
    p = tmp_path / "status.jsonl"
    j = journal.Journal(p)
    j.append({"state": "booting"})
    j.append({"state": "playing", "turn": 3})
    j.close()
    with open(p, "ab") as fh:
        fh.write(b'{"state": "fini')  # a line still being written (or a crash mid-write)
    assert journal.last_line(p) == {"state": "playing", "turn": 3}
    assert journal.read_lines(p) == [{"state": "booting"}, {"state": "playing", "turn": 3}]
    assert journal.last_line(tmp_path / "missing.jsonl") is None


def test_write_once_refuses_to_replace(tmp_path: Path) -> None:
    journal.write_once(tmp_path / "result.json", {"a": 1})
    with pytest.raises(FileExistsError):
        journal.write_once(tmp_path / "result.json", {"a": 2})


def test_load_turns_orders_records_appended_when_complete(tmp_path: Path) -> None:
    j = journal.Journal(tmp_path / "turns.jsonl")
    # A model turn (turn 5) is appended after its dialogue sub-steps (6, 7) once it is complete.
    for t in (4, 6, 7, 5, 8):
        j.append({"turn": t})
    j.close()
    assert [r["turn"] for r in store.load_turns(tmp_path)] == [4, 5, 6, 7, 8]


def test_current_status_last_line_legacy_and_lost_by_reused_pid(tmp_path: Path, monkeypatch) -> None:
    d = tmp_path / "s"
    d.mkdir()
    j = journal.Journal(d / "status.jsonl")
    started = store.probe_process(os.getpid())[1]
    j.append({"state": "booting", "pid": os.getpid(), "pid_started": started})
    j.append({"state": "playing", "pid": os.getpid(), "pid_started": started})
    j.close()
    assert store.current_status(d)["state"] == "playing" and store.is_active(d)
    # The same pid, but a process started at another time: not this session's owner (pid reuse).
    with open(d / "status.jsonl", "ab") as fh:
        fh.write(
            journal.dumps_line({"state": "playing", "pid": os.getpid(), "pid_started": (started or 0) + 1})
        )
    assert store.current_status(d)["pid_started"] != started and not store.is_active(d)

    # A process that hides when it started is the owner only while the session still writes (AI-555).
    monkeypatch.setattr(store, "probe_process", lambda pid: ("alive", None))
    now = datetime.now(UTC)
    row = {"state": "playing", "pid": 7, "pid_started": 5}
    for age_h, alive in ((0, True), (2, False)):
        assert store.owner_alive({**row, "updated_at": (now - timedelta(hours=age_h)).isoformat()}) is alive
    assert store.owner_alive(row)  # says nothing of when it wrote

    legacy = tmp_path / "old"
    legacy.mkdir()
    (legacy / "status.json").write_text('{"state": "finished"}', encoding="utf-8")
    assert store.current_status(legacy) == {"state": "finished"}
    assert {p.name for p in store.session_dirs(tmp_path)} == {"s", "old"}


# ---- control ----


def test_control_lines_and_read_errors(env: dict[str, Any], monkeypatch: pytest.MonkeyPatch) -> None:  # noqa: F811
    sess = _session(env, MockDriver("noop"))
    sess.dir.mkdir(parents=True)
    assert sess._control() is None
    _control(sess.dir, "pause")
    assert sess._control() == "pause"
    # A read error changes nothing: a paused session stays paused (it used to resume).
    real_open = open

    def failing(path: Any, *a: Any, **k: Any) -> Any:
        if str(path).endswith("control.jsonl"):
            raise PermissionError(32, "in use")
        return real_open(path, *a, **k)

    monkeypatch.setattr("builtins.open", failing)
    assert sess._control() == "pause"
    monkeypatch.setattr("builtins.open", real_open)
    _control(sess.dir, "resume")
    assert sess._control() is None
    _control(sess.dir, "stop")
    _control(sess.dir, "resume")
    assert sess._control() == "stop"  # stop is final


# ---- a hostile reader during a whole session ----


@pytest.mark.skipif(sys.platform != "win32", reason="Windows sharing semantics")
def test_session_survives_exclusive_readers(env: dict[str, Any]) -> None:  # noqa: F811
    """Another process opening every session file with no sharing at all (the worst an antivirus scanner,
    an indexer or an agent's script can do) must never fail the session (X3_bot3, X3_bot4)."""
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateFileW.restype = ctypes.c_void_p
    k32.CreateFileW.argtypes = [
        ctypes.c_wchar_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
        ctypes.c_uint32,
        ctypes.c_uint32,
        ctypes.c_void_p,
    ]
    k32.CloseHandle.argtypes = [ctypes.c_void_p]
    generic_read, open_existing, invalid = 0x80000000, 3, ctypes.c_void_p(-1).value
    sess = _session(env, MockDriver("scan_then_activate"))
    stop = threading.Event()
    held = {"n": 0}

    def reader() -> None:
        while not stop.is_set():
            if sess.dir.is_dir():
                for p in [*sess.dir.iterdir(), *(sess.dir / "frames").glob("*.png")][:200]:
                    if p.is_dir() or p.name.startswith("mailbox"):
                        continue  # the mailbox is the shim's channel, not a viewing surface
                    h = k32.CreateFileW(str(p), generic_read, 0, None, open_existing, 0, None)  # share: none
                    if h and h != invalid:
                        held["n"] += 1
                        time.sleep(0.0005)
                        k32.CloseHandle(h)
            time.sleep(0.0005)

    th = threading.Thread(target=reader, daemon=True)
    th.start()
    try:
        res = sess.run()
    finally:
        stop.set()
        th.join()
    assert res["stop_reason"] == "exited", res
    assert res["verdict"] == "passed", res
    assert held["n"] > 0  # the reader really did hold files during the run
    assert store.current_status(sess.dir)["state"] == "finished"
    assert (sess.dir / "result.json").is_file()


# ---- no rename, replace or delete of reader-visible files in vibqa.play ----

_FORBIDDEN = re.compile(
    r"os\.replace\(|\.replace\(\s*self\.|\.unlink\(|shutil\.rmtree\(|os\.remove\(|\.rename\("
)
# The places a rename or delete is right: the mailbox act file (the shim must see it whole), files created
# under fresh names (tmp -> a name nothing holds yet), the sandbox, and caches outside any session.
_ALLOWED = {
    "store.py": ["os.replace(tmp, dst)", "os.unlink(self.path)"],  # + the admission lock, outside sessions
    # old.unlink(), bmp.unlink(): the shim's raw mailbox frame once its picture is written (no viewer reads
    # the mailbox; keeping both filled 418 GB). webp.unlink: after a crash the PNG of the same picture is
    # there (H-520). found.replace(target): a WER dump moved in under a fresh name (G-154).
    # old_bundle.unlink(): stored catalogs of older code, in _cache only (H-533).
    "session.py": [
        "store.replace_retry(tmp, act)", "sdl.replace(", "shutil.rmtree(dst)", "bmp.unlink()",
        "found.replace(target)", "old.unlink()", "webp.unlink(missing_ok=True)", "old_bundle.unlink()",
    ],
    "viewer.py": ["os.rename(tmp, out)"],
    # Only sessions that have ended, and only what has a checked copy (test_play_packing).
    "packing.py": ["os.replace(", ".unlink("],
    # Only sessions that have ended. Repoint the offline timeline, clean its temporary file and remove PNGs
    # with a checked copy (test_play_retention).
    "retention.py": [
        'os.replace(temp, path.parent / "timeline.html")', "temp.unlink(missing_ok=True)", "src.unlink()",
    ],
    "drivers.py": ["os.rename(tmp, p)"],
    # AI-880, no session's record: the note of the game left running, and the signals in that game's sandbox.
    "career.py": ["note.unlink(missing_ok=True)"],
    "running.py": ["old.unlink(missing_ok=True)"],
    "checkpoints.py": ["old.unlink(missing_ok=True)"],  # remembered history checks, in _cache only
    "esm_names.py": ["tmp.replace(cache)"],
    "ground.py": ["tmp.replace(f)", "tmp.unlink(missing_ok=True)"],  # static map cache only
    "navgrid.py": ["tmp.replace(cache)", "tmp.unlink(missing_ok=True)"],  # static map cache only
    "solid.py": ["tmp.replace(file)", "tmp.unlink(missing_ok=True)"],  # static map cache only
    "world.py": ["tmp.replace(cache)", "tmp.unlink(missing_ok=True)"],  # static map cache only
}


def test_no_renames_or_deletes_of_session_files() -> None:
    bad = []
    for f in sorted(PLAY_SRC.glob("*.py")):
        for i, line in enumerate(f.read_text(encoding="utf-8").splitlines(), 1):
            if _FORBIDDEN.search(line) and not any(a in line for a in _ALLOWED.get(f.name, [])):
                bad.append(f"{f.name}:{i}: {line.strip()}")
    assert not bad, (
        "rename/replace/delete in vibqa.play (AI-3: append or write once instead):\n" + "\n".join(bad)
    )
