"""Find the Windows Error Reporting dump of a crashed game process (G-33).

WER writes `<exe>.<pid>.dmp` to the folder configured under
HKLM\\SOFTWARE\\Microsoft\\Windows\\Windows Error Reporting\\LocalDumps\\<exe> (DumpFolder).
The harness never configures this itself (it is a host-wide setting); it only records a dump
when the user has enabled it.
"""

from __future__ import annotations

import ctypes
import os
import struct
import time
from pathlib import Path
from typing import Any

LOCAL_DUMPS_KEY = r"SOFTWARE\Microsoft\Windows\Windows Error Reporting\LocalDumps"
DEFAULT_DUMP_FOLDER = r"%LOCALAPPDATA%\CrashDumps"
SEM_NOGPFAULTERRORBOX = 0x0002
SAME_KEPT = 5  # dumps of a crash at the same place in the same build that are kept, at a gigabyte each
EXCEPTION_STREAM, MODULE_LIST_STREAM = 6, 4


def report_crashes() -> None:
    """Call before starting a game: let Windows see its crashes.

    A process hands its error mode on to what it starts, and Git Bash (like anything built on libuv) hands on
    "no crash reports". A game started from there died of an access violation without a dump and without a
    line in the event log: 51 of 210 crashed runs have none (H-517)."""
    try:
        kernel = ctypes.windll.kernel32
    except AttributeError:  # not Windows
        return
    mode = kernel.GetErrorMode()
    if mode & SEM_NOGPFAULTERRORBOX:
        kernel.SetErrorMode(mode & ~SEM_NOGPFAULTERRORBOX)


def is_crash_exit_code(code: int | None) -> bool:
    """True for fatal NTSTATUS/Win32 crash codes, including abort/terminate (0x40000015) and breakpoints."""
    if code is None:
        return False
    u = int(code) & 0xFFFFFFFF
    return u >= 0xC0000000 or u in FATAL_NTSTATUS_CODES


TOOL_KILL_EXIT_CODES = frozenset({137, 143})  # 128 + SIGKILL / SIGTERM from external tools (H-527)


def is_tool_kill_exit_code(code: int | None) -> bool:
    """True for POSIX signal exit codes (137, 143) injected by external tools like Git Bash timeout."""
    return type(code) is int and code in TOOL_KILL_EXIT_CODES


FATAL_NTSTATUS_CODES = frozenset({
    0x40000015,  # STATUS_FATAL_APP_EXIT (C++ abort / std::terminate / OpenAL __condvar)
    0x80000001,  # STATUS_GUARD_PAGE_VIOLATION
    0x80000002,  # STATUS_DATATYPE_MISALIGNMENT
    0x80000003,  # STATUS_BREAKPOINT
    0x80000004,  # STATUS_SINGLE_STEP
})


def pe_image_timestamp(exe_path: Path) -> int:
    """Return the PE COFF TimeDateStamp from an EXE header, or 0 on any error."""
    try:
        with exe_path.open("rb") as fh:
            head = fh.read(1024)
        if len(head) < 0x40 or head[:2] != b"MZ":
            return 0
        (pe_off,) = struct.unpack_from("<I", head, 0x3C)
        if pe_off + 12 > len(head) or head[pe_off : pe_off + 4] != b"PE\0\0":
            return 0
        return int(struct.unpack_from("<I", head, pe_off + 8)[0])
    except (OSError, struct.error, ValueError):
        return 0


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


def crash_place(dump: Path) -> dict[str, Any]:
    """What a dump says of its crash: {"code": "0xC0000005", "at": "Oblivion64.exe+0x6b1bc", "image": <the
    build's link time>, "exe": <the file that ran>}. Only the head of the file is read. {} for anything that
    is no readable dump."""
    try:
        with dump.open("rb") as fh:
            def read(fmt: str, at: int) -> tuple[Any, ...]:
                fh.seek(at)
                return struct.unpack(fmt, fh.read(struct.calcsize(fmt)))

            magic, _, count, table = read("<4sIII", 0)
            if magic != b"MDMP":
                return {}
            streams = {kind: rva for kind, _, rva in (read("<III", table + 12 * i) for i in range(count))}
            code, _, _, address = read("<IIQQ", streams[EXCEPTION_STREAM] + 8)
            out = {"code": f"0x{code:08X}", "at": f"0x{address:x}", "image": 0, "exe": ""}
            mods = streams[MODULE_LIST_STREAM]
            for i in range(read("<I", mods)[0]):
                base, size, _, stamp, name = read("<QIIII", mods + 4 + 108 * i)
                path = read(f"<{read('<I', name)[0]}s", name + 4)[0].decode("utf-16le")
                if path.casefold().endswith(".exe"):
                    out["image"], out["exe"] = stamp, path
                if base <= address < base + size:
                    out["at"] = f"{path.replace(chr(92), '/').rpartition('/')[2]}+0x{address - base:x}"
            return out
    except (OSError, KeyError, ValueError, struct.error):
        return {}


def _alike(kept: Path, dump: Path) -> int:
    """How many dumps of a crash at the same place in the same build are kept already."""
    def where(path: Path) -> list[Any]:
        place = crash_place(path)
        return [place.get(key) for key in ("code", "at", "image")]

    place = where(dump)
    if not any(place) or not kept.is_dir():
        return 0
    return sum(any(where(p) == place for p in home.glob("*.dmp")) for home in kept.iterdir())


def keep_dump(found: Path, exe_name: str, pid: int, home: Path, owner: str) -> Path:
    """Take process `pid`'s dumps out of the folder WER rotates, and say where the first one is now.

    They go into `home`. Where that is on another drive (the dumps folder went to F: on 2026-12-22, and a
    rename does not cross drives) they go to `<dumps>/kept/<owner>/`, which WER does not count, and
    `home/where.txt` names the place. `found` itself comes back when it could not be moved at all, or when
    SAME_KEPT sessions and runs have kept the same crash already: that one may rotate."""
    # H-508: a fault during exit teardown can fault again; WER then writes a second `<exe>(1).<pid>.dmp`.
    dumps = [found, *(p for p in sorted(found.parent.glob(f"{exe_name}(*).{int(pid)}.dmp")) if p != found)]
    kept = found.parent / "kept"
    for folder in (home, kept / owner):
        if folder != home and _alike(kept, found) >= SAME_KEPT:
            break
        fresh = not folder.exists()
        moved: list[Path] = []
        for dump in dumps:
            try:
                folder.mkdir(parents=True, exist_ok=True)
                moved.append(dump.replace(folder / dump.name))
            except OSError:
                if dump is found:
                    break
        if moved:
            if folder != home:
                _note(home, moved)
            return moved[0]
        if fresh and folder.is_dir():
            try:
                folder.rmdir()  # an empty crash folder reads as "there was no dump" (G-198)
            except OSError:
                pass
    _note(home, dumps)
    return found


def _note(home: Path, dumps: list[Path]) -> None:
    try:
        home.mkdir(parents=True, exist_ok=True)
        (home / "where.txt").write_text("".join(f"{d}\n" for d in dumps), encoding="utf-8")
    except OSError:
        pass
