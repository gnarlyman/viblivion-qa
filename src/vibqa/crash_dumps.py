"""Find the Windows Error Reporting dump of a crashed game process (G-33).

WER writes `<exe>.<pid>.dmp` to the folder configured under
HKLM\\SOFTWARE\\Microsoft\\Windows\\Windows Error Reporting\\LocalDumps\\<exe> (DumpFolder).
The harness never configures this itself (it is a host-wide setting); it only records a dump
when the user has enabled it.
"""

from __future__ import annotations

import os
import time
from pathlib import Path

LOCAL_DUMPS_KEY = r"SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps"
DEFAULT_DUMP_FOLDER = r"%LOCALAPPDATA%\CrashDumps"


def is_crash_exit_code(code: int | None) -> bool:
    """NTSTATUS error codes (0xC0000000 and up), as returned for an access violation or heap corruption."""
    return code is not None and (int(code) & 0xFFFFFFFF) >= 0xC0000000


def local_dump_folder(exe_name: str) -> Path | None:
    """The configured LocalDumps folder for `exe_name`, or None if WER local dumps are not enabled for it."""
    try:
        import winreg
    except ImportError:  # not Windows
        return None
    for sub in (f"{LOCAL_DUMPS_KEY}\\{exe_name}", LOCAL_DUMPS_KEY):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, sub) as k:
                try:
                    folder, _ = winreg.QueryValueEx(k, "DumpFolder")
                except OSError:
                    folder = DEFAULT_DUMP_FOLDER
                return Path(os.path.expandvars(str(folder)))
        except OSError:
            continue
    return None


def crash_dump_path(exe_name: str, pid: int, *, folder: Path | None = None) -> Path | None:
    """Where WER writes the dump of process `pid`, or None if local dumps are not enabled.

    WER sometimes names the file `<exe>(1).<pid>.dmp` instead of `<exe>.<pid>.dmp`: 18 of the
    46 dumps in the folder on 2026-12-20 had that name and were never linked to their run or
    session. An existing file under either name is returned; otherwise the plain name."""
    folder = folder if folder is not None else local_dump_folder(exe_name)
    if folder is None:
        return None
    plain = folder / f"{exe_name}.{int(pid)}.dmp"
    if plain.exists():
        return plain
    try:
        variants = sorted(folder.glob(f"{exe_name}(*).{int(pid)}.dmp"))
    except OSError:
        variants = []
    return variants[-1] if variants else plain


def dump_size(path: Path | None) -> int:
    """Current size of a dump file, -1 if there is none."""
    if path is None:
        return -1
    try:
        return path.stat().st_size
    except OSError:
        return -1


def dump_written_since(path: Path | None, since_epoch: float) -> bool:
    """True if `path` exists, is non-empty and was modified at or after `since_epoch` (rules out
    a stale dump left by an older process that had the same PID)."""
    if path is None:
        return False
    try:
        st = path.stat()
    except OSError:
        return False
    return st.st_size > 0 and st.st_mtime >= since_epoch - 1.0


class DumpWatch:
    """Tracks a dump WER may be writing for a still-running (crashed, suspended) process (H-80).

    A guard-heap dump is 7-8 GB and takes ~110 s, while WER keeps the crashed process alive, so
    the run timeout used to kill the process mid-dump. `writing()` is true while the file exists
    and has grown within `settle_s`.
    """

    def __init__(self, path: Path | None, *, settle_s: float = 5.0) -> None:
        self.path = path
        self.settle_s = settle_s
        # A file already there at start (PID reuse) only counts once it changes.
        self._size = dump_size(path)
        self._changed_at = float("-inf")

    def writing(self, now: float | None = None) -> bool:
        now = time.monotonic() if now is None else now
        size = dump_size(self.path)
        if size < 0 and self.path is not None:  # WER may be writing `<exe>(1).<pid>.dmp`
            exe, _, rest = self.path.name.partition(".exe.")
            pid = rest.removesuffix(".dmp")
            if exe and pid.isdigit():
                alt = crash_dump_path(exe + ".exe", int(pid), folder=self.path.parent)
                if alt is not None and alt != self.path and dump_size(alt) >= 0:
                    self.path = alt
                    size = dump_size(alt)
        if size != self._size:
            self._size = size
            self._changed_at = now
        return size > 0 and (now - self._changed_at) < self.settle_s


def find_crash_dump(
    exe_name: str,
    pid: int,
    *,
    folder: Path | None = None,
    wait_s: float = 10.0,
    stable_s: float = 0.5,
) -> Path | None:
    """Path of `<exe_name>.<pid>.dmp` once WER has finished writing it, else None.

    The file counts as finished when its size has not changed for `stable_s`; after `wait_s`
    a partial file is still returned (a truncated dump is better evidence than none).
    """
    path = crash_dump_path(exe_name, pid, folder=folder)
    if path is None:
        return None
    deadline = time.monotonic() + wait_s
    last_size = -1
    stable_since = time.monotonic()
    while True:
        if last_size < 0:  # not there yet: WER may still create it under the `(1)` name
            path = crash_dump_path(exe_name, pid, folder=path.parent) or path
        size = dump_size(path)
        now = time.monotonic()
        if size != last_size:
            last_size = size
            stable_since = now
        elif size > 0 and now - stable_since >= stable_s:
            return path
        if now >= deadline:
            return path if size > 0 else None
        time.sleep(min(0.5, max(0.05, stable_s / 2)))
