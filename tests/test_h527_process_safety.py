"""Process-tree termination, parent-PID reservation, and external tool-kill classification tests (H-527)."""

from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import pytest

from vibqa.crash_dumps import is_tool_kill_exit_code
from vibqa.play import running
from vibqa.procinfo import probe_process
from vibqa.rt_play.watchdog import QaWatchdog
from vibqa.runners import common
from vibqa.web import build_stability


def test_is_tool_kill_exit_code() -> None:
    assert is_tool_kill_exit_code(137) is True
    assert is_tool_kill_exit_code(143) is True
    assert is_tool_kill_exit_code(0) is False
    assert is_tool_kill_exit_code(1) is False
    assert is_tool_kill_exit_code(0xC0000005) is False
    assert is_tool_kill_exit_code(None) is False
    assert is_tool_kill_exit_code(True) is False


def _win32_can_open_pid(pid: int) -> bool:
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    h = k32.OpenProcess(0x1000, False, pid)
    if not h:
        return False
    k32.CloseHandle(h)
    return True


def _wait_for_file(path: Path, timeout_s: float = 5.0) -> str:
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        if path.is_file():
            text = path.read_text(encoding="utf-8").strip()
            if text:
                return text
        time.sleep(0.02)
    raise AssertionError(f"Timed out waiting for {path}")


@pytest.mark.skipif(sys.platform != "win32", reason="Windows PspCidTable handle pinning only")
def test_pin_own_pid_in_child_reserves_and_releases_parent_pid(tmp_path: Path) -> None:
    info_file = tmp_path / "pids.txt"
    log_file = tmp_path / "g1.log"
    base_exe = getattr(sys, "_base_executable", sys.executable)
    src_dir = str(Path(__file__).resolve().parents[1] / "src")

    p1_code = (
        "import os, subprocess, sys\n"
        "from pathlib import Path\n"
        f"sys.path.insert(0, {src_dir!r})\n"
        "from vibqa.procinfo import pin_own_pid_in_child\n"
        f"out = Path({str(log_file)!r}).open('ab')\n"
        "with pin_own_pid_in_child() as si:\n"
        "    assert si is not None\n"
        "    g1 = subprocess.Popen(\n"
        f"        [{base_exe!r}, '-c', 'import time; print(\"ok\", flush=True); time.sleep(0.8)'],\n"
        "        stdout=out, stderr=subprocess.STDOUT, startupinfo=si, close_fds=True,\n"
        "    )\n"
        "out.close()\n"
        f"Path({str(info_file)!r}).write_text(f'{{os.getpid()}}:{{g1.pid}}', encoding='utf-8')\n"
    )

    p1 = subprocess.Popen([base_exe, "-c", p1_code])
    assert p1.wait(timeout=5) == 0
    p1._handle.Close()

    p1_pid_s, g1_pid_s = _wait_for_file(info_file).split(":")
    p1_pid, g1_pid = int(p1_pid_s), int(g1_pid_s)

    try:
        assert probe_process(p1_pid) == ("dead", None)
        assert probe_process(g1_pid)[0] == "alive"
        assert _win32_can_open_pid(p1_pid) is True

        deadline = time.monotonic() + 5.0
        while probe_process(g1_pid)[0] == "alive" and time.monotonic() < deadline:
            time.sleep(0.05)
        assert probe_process(g1_pid)[0] == "dead"

        release_deadline = time.monotonic() + 2.0
        while _win32_can_open_pid(p1_pid) and time.monotonic() < release_deadline:
            time.sleep(0.02)
        assert _win32_can_open_pid(p1_pid) is False
    finally:
        if probe_process(g1_pid)[0] == "alive":
            common._terminate_verified_pid(g1_pid, probe_process(g1_pid)[1] or 0)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Toolhelp32 tree termination only")
def test_kill_process_tree_terminates_real_child_and_parent(tmp_path: Path) -> None:
    child_file = tmp_path / "child.pid"
    base_exe = getattr(sys, "_base_executable", sys.executable)
    parent_code = (
        "import subprocess, sys, time\n"
        "from pathlib import Path\n"
        f"c = subprocess.Popen([{base_exe!r}, '-c', 'import time; time.sleep(30)'])\n"
        f"Path({str(child_file)!r}).write_text(str(c.pid), encoding='utf-8')\n"
        "time.sleep(30)\n"
    )
    parent = subprocess.Popen([base_exe, "-c", parent_code])
    child_pid = 0
    child_born: int | None = None
    try:
        child_pid = int(_wait_for_file(child_file))
        state, child_born = probe_process(child_pid)
        assert state == "alive"
        common.kill_process_tree(parent)
        assert parent.poll() is not None
        deadline = time.monotonic() + 3.0
        while probe_process(child_pid)[0] == "alive" and time.monotonic() < deadline:
            time.sleep(0.05)
        assert probe_process(child_pid)[0] == "dead"
    finally:
        if parent.poll() is None:
            parent.kill()
            parent.wait(timeout=5)
        if child_pid and child_born is not None and probe_process(child_pid)[0] == "alive":
            common._terminate_verified_pid(child_pid, child_born)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows creation-time verification only")
def test_kill_process_tree_spares_older_bystander_on_ppid_reuse(monkeypatch: pytest.MonkeyPatch) -> None:
    base_exe = getattr(sys, "_base_executable", sys.executable)
    older_bystander = subprocess.Popen([base_exe, "-c", "import time; time.sleep(30)"])
    time.sleep(0.05)  # guarantee victim_parent has a strictly newer FILETIME creation timestamp
    victim_parent = subprocess.Popen([base_exe, "-c", "import time; time.sleep(30)"])
    try:
        _, older_born = probe_process(older_bystander.pid)
        _, victim_born = probe_process(victim_parent.pid)
        assert older_born is not None and victim_born is not None and older_born < victim_born

        monkeypatch.setattr(
            common,
            "_snapshot_parent_map",
            lambda: {victim_parent.pid: [older_bystander.pid]},
        )
        common.kill_process_tree(victim_parent)

        assert victim_parent.poll() is not None
        time.sleep(0.1)
        assert older_bystander.poll() is None
    finally:
        if victim_parent.poll() is None:
            victim_parent.kill()
            victim_parent.wait(timeout=5)
        if older_bystander.poll() is None:
            older_bystander.kill()
            older_bystander.wait(timeout=5)


@pytest.mark.skipif(sys.platform != "win32", reason="Windows Attached handle termination only")
def test_kill_process_tree_handles_attached_without_kill_method() -> None:
    base_exe = getattr(sys, "_base_executable", sys.executable)
    bystander = subprocess.Popen([base_exe, "-c", "import time; time.sleep(30)"])
    try:
        attached = running.Attached(bystander.pid, base_exe)
        assert not hasattr(attached, "kill")
        common.kill_process_tree(attached)
        assert bystander.wait(timeout=5) is not None
    finally:
        if bystander.poll() is None:
            bystander.kill()
            bystander.wait(timeout=5)


def test_watchdog_suppresses_tool_kill_exit_without_dump(tmp_path: Path) -> None:
    packaged: list[dict[str, Any]] = []

    class _FakePackager:
        def package(self, **kwargs: Any) -> Any:
            packaged.append(kwargs)
            return object()

    wd = QaWatchdog(
        packager=_FakePackager(),  # type: ignore[arg-type]
        sandbox_dir=tmp_path,
        exe_name="Oblivion64.exe",
    )
    wd.game_pid = 0
    wd.started_epoch = time.time()
    assert wd.handle_process_exit(143, None, expected_quit=False) is None
    assert wd.handle_process_exit(137, None, expected_quit=False) is None
    assert packaged == []


@pytest.mark.parametrize(
    ("sid", "reason", "final"),
    [
        ("batch1_knight_194", "game_exited", {"exit_code": 143, "clean_exit": True, "killed": False}),
        ("future_session", "ended_by_tool", {"exit_code": 143, "clean_exit": False, "killed": False}),
    ],
)
def test_build_stability_classifies_tool_kill_as_forced(
    tmp_path: Path, sid: str, reason: str, final: dict[str, Any]
) -> None:
    folder = tmp_path / sid
    folder.mkdir(parents=True)
    manifest = {
        "session_id": sid,
        "build": {"id": 410},
        "options": {},
        "created_at": "2026-12-31T14:00:00+00:00",
    }
    result = {
        "session_id": sid,
        "stop_reason": reason,
        "finished_at": "2026-12-31T15:26:27+00:00",
        "virtual_ms": 2_447_917,
        "game": {"final": final},
    }
    (folder / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    (folder / "result.json").write_text(json.dumps(result), encoding="utf-8")

    row = build_stability._attempt(tmp_path, sid, {})
    assert row["kind"] == "forced"
    assert row["crashes"] == []
