"""Process identity for run ownership (H-127).

A pid alone is not an identity: Windows reuses pids quickly. A run therefore records its owner's
pid together with that process's creation time, and the owner counts as alive only while a process
with that pid exists, has not exited, and (when both are known) started at the same time.
"""

from __future__ import annotations

import contextlib
import os
import subprocess
import sys
from collections.abc import Iterator
from typing import Literal

ProcState = Literal["alive", "dead"]

_STILL_ACTIVE = 259
_ERROR_ACCESS_DENIED = 5
_PROCESS_QUERY_LIMITED_INFORMATION = 0x1000

_own_identity: tuple[int, int | None] | None = None


def _probe_windows(pid: int) -> tuple[ProcState, int | None]:
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    k32.GetProcessTimes.argtypes = (wintypes.HANDLE,) + (ctypes.POINTER(wintypes.FILETIME),) * 4
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)

    handle = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
    if not handle:
        # Access denied means the process exists (another user / protected); anything else
        # (ERROR_INVALID_PARAMETER) means no such pid.
        if ctypes.get_last_error() == _ERROR_ACCESS_DENIED:
            return "alive", None
        return "dead", None
    try:
        code = wintypes.DWORD(0)
        if k32.GetExitCodeProcess(handle, ctypes.byref(code)) and code.value != _STILL_ACTIVE:
            return "dead", None  # exited; the object lingers only because a handle is still open
        times = [wintypes.FILETIME() for _ in range(4)]
        if not k32.GetProcessTimes(handle, *(ctypes.byref(t) for t in times)):
            return "alive", None
        created = times[0]
        return "alive", (int(created.dwHighDateTime) << 32) | int(created.dwLowDateTime)
    finally:
        k32.CloseHandle(handle)


def _probe_posix(pid: int) -> tuple[ProcState, int | None]:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return "dead", None
    except PermissionError:
        return "alive", None
    except OSError:
        return "dead", None
    try:
        with open(f"/proc/{pid}/stat", encoding="utf-8") as fh:
            raw = fh.read()
        # Field 22 (starttime) counted after the ")" that closes the command name.
        fields = raw[raw.rindex(")") + 2 :].split()
        return "alive", int(fields[19])
    except (OSError, ValueError, IndexError):
        return "alive", None


def probe_process(pid: int) -> tuple[ProcState, int | None]:
    """Return ("alive" | "dead", creation time or None if unknown) for pid.

    The creation time is an opaque integer (Windows FILETIME ticks, or /proc starttime ticks);
    only compare it with another value from this function. When the process exists but cannot
    be inspected the state is "alive" with an unknown time, so callers never treat it as gone.
    """
    if pid <= 0:
        return "dead", None
    try:
        if sys.platform == "win32":
            return _probe_windows(pid)
        return _probe_posix(pid)
    except Exception:
        return "alive", None  # never declare a process dead because the probe itself failed


def own_process_identity() -> tuple[int, int | None]:
    """(pid, creation time) of the current process, cached per process."""
    global _own_identity
    pid = os.getpid()
    if _own_identity is None or _own_identity[0] != pid:
        _own_identity = (pid, probe_process(pid)[1])
    return _own_identity


@contextlib.contextmanager
def pin_own_pid_in_child() -> Iterator[subprocess.STARTUPINFO | None]:
    """Pass one read-only handle to this process into a child so Windows keeps our PID reserved (H-527).

    After a starter session parks a game and exits, `probe_process` still reports `"dead"` via
    `GetExitCodeProcess != STILL_ACTIVE`, yet holding one `PROCESS_QUERY_LIMITED_INFORMATION` handle inside
    the child keeps the starter's `EPROCESS` entry in `PspCidTable` until the child exits and the kernel
    closes its handle table. Windows therefore cannot recycle the game's `ParentProcessId` onto an unrelated
    process while the game is still running.
    """
    if sys.platform != "win32":
        yield None
        return
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    k32.CloseHandle.restype = wintypes.BOOL

    handle = k32.OpenProcess(_PROCESS_QUERY_LIMITED_INFORMATION, True, os.getpid())
    if not handle:
        yield None
        return
    try:
        yield subprocess.STARTUPINFO(lpAttributeList={"handle_list": [int(handle)]})
    finally:
        k32.CloseHandle(handle)
