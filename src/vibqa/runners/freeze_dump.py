"""A small memory dump of a game that stopped answering, taken before it is killed.

nat_01_zzy froze on the autosave of a wait. It was killed after three minutes, and nothing said where it hung.
Open the file with `cdb -z <file>` and the build's PDB: `~*k` lists every thread's stack."""

from __future__ import annotations

import ctypes
import sys
from pathlib import Path

_READ = 0x0400 | 0x0010 | 0x0040  # query information, read memory, duplicate handles
# Thread info, the memory the stacks point to, and the globals. Without them a freeze on loading could not be
# told apart from a wait for the harness (H-518).
_KIND = 0x1000 | 0x0040 | 0x0001


def write(pid: int, path: Path) -> bool:
    """Whether the dump was written. Never raises: the session is ending already."""
    if sys.platform != "win32":
        return False
    try:
        kernel, helper = ctypes.WinDLL("kernel32"), ctypes.WinDLL("dbghelp")
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        helper.MiniDumpWriteDump.argtypes = [ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p,
                                             ctypes.c_uint32, *[ctypes.c_void_p] * 3]
        process = kernel.OpenProcess(_READ, 0, pid)
        if not process:
            return False
        try:
            import msvcrt

            with path.open("wb") as file:
                done = helper.MiniDumpWriteDump(
                    process, pid, msvcrt.get_osfhandle(file.fileno()), _KIND, None, None, None)
        finally:
            kernel.CloseHandle(process)
        return bool(done) and path.stat().st_size > 0
    except (OSError, AttributeError, ValueError):
        return False
