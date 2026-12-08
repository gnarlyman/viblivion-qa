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


def find_crash_dump(
    exe_name: str, pid: int, *, folder: Path | None = None, wait_s: float = 10.0
) -> Path | None:
    """Path of `<exe_name>.<pid>.dmp` once WER has finished writing it, else None."""
    folder = folder if folder is not None else local_dump_folder(exe_name)
    if folder is None:
        return None
    path = folder / f"{exe_name}.{int(pid)}.dmp"
    deadline = time.monotonic() + wait_s
    last_size = -1
    while True:
        try:
            size = path.stat().st_size
        except OSError:
            size = -1
        if size > 0 and size == last_size:
            return path
        if time.monotonic() >= deadline:
            return path if size > 0 else None
        last_size = size
        time.sleep(0.5)
