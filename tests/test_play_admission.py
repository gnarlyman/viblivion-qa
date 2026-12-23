"""Game-slot admission: waiting sessions do not hold slots, and check-then-admit is atomic across sessions."""

from __future__ import annotations

import json
import os
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from vibqa.play import store
from vibqa.play.session import PlaySession, SessionEnd

DEAD_PID = 2_000_000_000


@pytest.fixture(autouse=True)
def _no_tasklist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(store, "viblivion_processes", lambda: [])


def _status(root: Path, sid: str, state: str, pid: int | None = None) -> None:
    d = root / sid
    d.mkdir(parents=True, exist_ok=True)
    pid = os.getpid() if pid is None else pid
    with (d / "status.jsonl").open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"session_id": sid, "state": state, "pid": pid}) + "\n")


def test_waiting_sessions_hold_no_slot(tmp_path: Path) -> None:
    root = tmp_path / "ai_sessions"
    _status(root, "a", "waiting_slot")
    _status(root, "b", "starting")
    _status(root, "c", "playing")
    _status(root, "d", "admitted")
    use = store.slots_in_use(root, tmp_path / "db.sqlite")
    assert use["in_use"] == 2
    assert sorted(use["play_sessions"]) == ["c", "d"]
    assert sorted(use["waiting_sessions"]) == ["a", "b"]


def test_admission_lock_excludes_and_breaks_stale(tmp_path: Path) -> None:
    with store.AdmissionLock(tmp_path):
        with pytest.raises(TimeoutError):
            with store.AdmissionLock(tmp_path, timeout_s=0.2):
                pass
    assert not (tmp_path / store.ADMISSION_LOCK).exists()
    # A holder that died leaves its file behind; the next session breaks it.
    (tmp_path / store.ADMISSION_LOCK).write_text(f"{DEAD_PID} 0\n", encoding="utf-8")
    with store.AdmissionLock(tmp_path, timeout_s=2.0):
        pass


class _Stub:
    """Just what PlaySession._wait_for_slot touches, writing real status lines."""

    SLOT_POLL_S = 0.01
    _check_wall = PlaySession._check_wall

    def __init__(self, root: Path, sid: str, cap: int, wait_s: float) -> None:
        self.id = sid
        self.t_start = time.monotonic()
        self.opt = SimpleNamespace(wall_limit_s=60)
        self.dir = root / sid
        self.cfg = SimpleNamespace(
            artifacts_root=root.parent,
            db_path=root.parent / "db.sqlite",
            play=SimpleNamespace(max_total_games=cap, slot_wait_s=wait_s, min_free_gb=0.0),
        )
        self.manifest: dict[str, Any] = {}
        self.state = "starting"
        self._status()

    def _control(self) -> str | None:
        return None

    def _status(self, **_: Any) -> None:
        _status(self.dir.parent, self.id, self.state)


def _race(tmp_path: Path, n: int, cap: int, wait_s: float) -> dict[str, str]:
    root = tmp_path / "ai_sessions"
    stubs = [_Stub(root, f"s{i}", cap, wait_s) for i in range(n)]  # all `starting` before any admits
    out: dict[str, str] = {}
    gate = threading.Barrier(n)

    def run(s: _Stub) -> None:
        gate.wait()
        try:
            PlaySession._wait_for_slot(s)  # type: ignore[arg-type]
            out[s.id] = "admitted"
        except SessionEnd as exc:
            out[s.id] = exc.reason

    ts = [threading.Thread(target=run, args=(s,)) for s in stubs]
    for t in ts:
        t.start()
    for t in ts:
        t.join(15)
    return out


def test_concurrent_admission_fills_cap_exactly(tmp_path: Path) -> None:
    # 6 sessions start together after 3 free slots. Exactly 3 are admitted; the rest wait out and refuse.
    # Before the fix the `starting` sessions counted against each other, so none was admitted. Repeated:
    # a lock file left behind by a failed delete (Windows, a waiter reading it) stalled waiters until the
    # file went stale (30 s), which shows here as a missing or late outcome.
    for k in range(8):
        t0 = time.monotonic()
        out = _race(tmp_path / f"round{k}", n=6, cap=3, wait_s=0.5)
        assert sorted(out.values()) == ["admitted"] * 3 + ["host_busy"] * 3, (k, out)
        assert time.monotonic() - t0 < 5, k
        assert not (tmp_path / f"round{k}" / "ai_sessions" / store.ADMISSION_LOCK).exists()


def test_expired_session_cannot_reserve_a_slot(tmp_path: Path) -> None:
    stub = _Stub(tmp_path / "ai_sessions", "expired", 1, 1)
    stub.t_start -= 61
    with pytest.raises(SessionEnd) as exc:
        PlaySession._wait_for_slot(stub)
    assert exc.value.reason == "wall_limit" and stub.state == "starting"
