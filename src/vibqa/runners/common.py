"""Shared runner utilities for process termination and incremental shot stabilization."""

from __future__ import annotations

import contextlib
import os
import subprocess
import time
from pathlib import Path
from typing import Any

from vibqa.compare.image_diff import save_opaque_png
from vibqa.procinfo import probe_process

_TH32CS_SNAPPROCESS = 0x00000002
_PROCESS_TERMINATE = 0x0001
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000


def _handle_creation_time(raw_handle: Any) -> int | None:
    if os.name != "nt" or not raw_handle:
        return None
    import ctypes
    from ctypes import wintypes

    try:
        handle_val = int(raw_handle)
    except (TypeError, ValueError):
        return None
    if handle_val <= 0:
        return None
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
    k32.GetProcessTimes.restype = wintypes.BOOL
    times = [wintypes.FILETIME() for _ in range(4)]
    if not k32.GetProcessTimes(wintypes.HANDLE(handle_val), *(ctypes.byref(t) for t in times)):
        return None
    created = times[0]
    return (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)


def _snapshot_parent_map() -> dict[int, list[int]]:
    import ctypes
    from ctypes import wintypes

    class PROCESSENTRY32W(ctypes.Structure):
        _fields_ = [
            ("dwSize", wintypes.DWORD),
            ("cntUsage", wintypes.DWORD),
            ("th32ProcessID", wintypes.DWORD),
            ("th32DefaultHeapID", ctypes.c_size_t),
            ("th32ModuleID", wintypes.DWORD),
            ("cntThreads", wintypes.DWORD),
            ("th32ParentProcessID", wintypes.DWORD),
            ("pcPriClassBase", wintypes.LONG),
            ("dwFlags", wintypes.DWORD),
            ("szExeFile", wintypes.WCHAR * 260),
        ]

    invalid_handle = ctypes.c_void_p(-1).value
    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    k32.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    k32.Process32FirstW.restype = wintypes.BOOL
    k32.Process32FirstW.argtypes = (wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W))
    k32.Process32NextW.restype = wintypes.BOOL
    k32.Process32NextW.argtypes = (wintypes.HANDLE, ctypes.POINTER(PROCESSENTRY32W))
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    k32.CloseHandle.restype = wintypes.BOOL

    snap = k32.CreateToolhelp32Snapshot(_TH32CS_SNAPPROCESS, 0)
    if not snap or snap == invalid_handle:
        return {}
    children: dict[int, list[int]] = {}
    try:
        pe = PROCESSENTRY32W()
        pe.dwSize = ctypes.sizeof(PROCESSENTRY32W)
        ok = k32.Process32FirstW(snap, ctypes.byref(pe))
        while ok:
            children.setdefault(int(pe.th32ParentProcessID), []).append(int(pe.th32ProcessID))
            ok = k32.Process32NextW(snap, ctypes.byref(pe))
    finally:
        k32.CloseHandle(snap)
    return children


def _terminate_verified_pid(pid: int, expected_born: int) -> bool:
    if pid <= 0 or pid == os.getpid():
        return False
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.TerminateProcess.restype = wintypes.BOOL
    k32.TerminateProcess.argtypes = (wintypes.HANDLE, wintypes.UINT)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    k32.CloseHandle.restype = wintypes.BOOL

    handle = k32.OpenProcess(_PROCESS_TERMINATE | _PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        return False
    try:
        # Re-verify creation time on this exact HANDLE so PID reuse between walk and kill cannot hit.
        if _handle_creation_time(handle) != expected_born:
            return False
        return bool(k32.TerminateProcess(handle, 1))
    finally:
        k32.CloseHandle(handle)


def _kill_windows_process_tree(proc: Any) -> None:
    """Terminate a Windows process and only descendants created at or after their parent (H-527)."""
    root_pid = getattr(proc, "pid", None)
    root_born = _handle_creation_time(getattr(proc, "_handle", None))
    if root_born is None and isinstance(root_pid, int) and root_pid > 0:
        state, born = probe_process(root_pid)
        root_born = born if state == "alive" else None

    if root_born is not None and isinstance(root_pid, int) and root_pid > 0:
        children_by_ppid = _snapshot_parent_map()
        queue: list[tuple[int, int]] = [(root_pid, root_born)]
        seen = {root_pid}
        descendants: list[tuple[int, int]] = []
        while queue:
            cur_pid, cur_born = queue.pop(0)
            for cid in children_by_ppid.get(cur_pid, ()):
                if cid in seen or cid <= 0 or cid == os.getpid():
                    continue
                seen.add(cid)
                c_state, c_born = probe_process(cid)
                if c_state == "alive" and c_born is not None and c_born >= cur_born:
                    descendants.append((cid, c_born))
                    queue.append((cid, c_born))
        for cid, c_born in reversed(descendants):
            _terminate_verified_pid(cid, c_born)

    if hasattr(proc, "kill"):
        with contextlib.suppress(OSError):
            proc.kill()
    elif root_born is not None and isinstance(root_pid, int) and root_pid > 0:
        _terminate_verified_pid(root_pid, root_born)


def kill_process_tree(proc: subprocess.Popen[bytes] | subprocess.Popen[str] | Any) -> None:
    """Forcefully kill a subprocess and verified child processes so sandbox locks release cleanly."""
    if proc.poll() is not None:
        return
    if os.name == "nt":
        _kill_windows_process_tree(proc)
    else:
        proc.kill()
    try:
        proc.wait(timeout=15)
    except subprocess.TimeoutExpired:
        pass


def try_ingest_shot(raw_path: Path, dest_path: Path) -> tuple[str, int, int] | None:
    """Convert a newly created screenshot into an opaque PNG, retrying briefly if still flushing."""
    if not raw_path.is_file():
        return None
    for _ in range(3):
        try:
            if raw_path.stat().st_size <= 54:
                time.sleep(0.15)
                continue
            return save_opaque_png(raw_path, dest_path)
        except (OSError, ValueError):
            time.sleep(0.15)
    return None
