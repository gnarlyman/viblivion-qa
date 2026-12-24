"""Read a game's presented frames and its sound from shared memory.

The layouts are the shim's (live_video.inl, live_sound.inl).
"""

from __future__ import annotations

import ctypes
import struct
from ctypes import wintypes
from dataclasses import dataclass

from vibqa.procinfo import probe_process

MAGIC = 0x564C5156
VERSION = 1
CONTROL_SIZE = 4096
PIXEL_OFFSET = 64
# Control page offsets.
WANT_UNTIL, WANT_FPS, WANT_MAX_HEIGHT = 24, 32, 36
DATA_GEN, SLOT_COUNT, SLOT_STRIDE, PUBLISHED = 40, 44, 48, 56
STATS = struct.Struct("<5q3i")  # from 64: captured, dropped, submit sum and max, copy sum, size, failed

SOUND_MAGIC = 0x534C5156
SOUND_RATE = 48000
SOUND_OFFSET = 4096
SOUND_WANT_UNTIL, SOUND_SEQ, SOUND_RING = 16, 24, 52

BGRA_FORMATS = {44, 50}  # VK_FORMAT_B8G8R8A8_UNORM / _SRGB
RGBA_FORMATS = {37, 43}

_FILE_MAP_WRITE, _FILE_MAP_READ = 0x2, 0x4
_SYNCHRONIZE = 0x00100000
_ERROR_ALREADY_EXISTS = 183

if hasattr(ctypes, "WinDLL"):
    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    for _name, _res, _args in (
        ("OpenFileMappingW", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)),
        ("MapViewOfFile", ctypes.c_void_p,
         (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t)),
        ("UnmapViewOfFile", wintypes.BOOL, (ctypes.c_void_p,)),
        ("CloseHandle", wintypes.BOOL, (wintypes.HANDLE,)),
        ("OpenEventW", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)),
        ("OpenProcess", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)),
        ("CreateMutexW", wintypes.HANDLE, (ctypes.c_void_p, wintypes.BOOL, wintypes.LPCWSTR)),
        ("WaitForSingleObject", wintypes.DWORD, (wintypes.HANDLE, wintypes.DWORD)),
        ("QueryPerformanceCounter", wintypes.BOOL, (ctypes.POINTER(ctypes.c_int64),)),
    ):
        _fn = getattr(_k32, _name)
        _fn.restype, _fn.argtypes = _res, _args
else:  # pragma: no cover - the games only run on Windows
    _k32 = None


class SourceUnavailable(RuntimeError):
    """This game offers no live video: an older shim, or it is not running."""


@dataclass(slots=True)
class Frame:
    seq: int
    qpc: int
    presents: int  # frames the game has shown so far
    width: int
    height: int
    stride: int
    format: int
    address: int


def qpc() -> int:
    value = ctypes.c_int64()
    _k32.QueryPerformanceCounter(ctypes.byref(value))
    return value.value


def _name(pid: int, suffix: str = "") -> str:
    return f"Local\\vibqa_live_{pid}{suffix}"


def _view(name: str, access: int, size: int) -> int:
    handle = _k32.OpenFileMappingW(access, False, name)
    if not handle:
        return 0
    try:
        return _k32.MapViewOfFile(handle, access, 0, 0, size) or 0  # the view keeps the section alive
    finally:
        _k32.CloseHandle(handle)


def available(pid: object) -> bool:
    """Whether this game offers live video. Cheap enough for every status poll."""
    if _k32 is None or not isinstance(pid, int) or pid <= 0:
        return False
    handle = _k32.OpenFileMappingW(_FILE_MAP_READ, False, _name(pid))
    if handle:
        _k32.CloseHandle(handle)
    return bool(handle)


class FrameSource:
    """The one reader of one game. Frames flow only while `request` is repeated."""

    def __init__(self, pid: int) -> None:
        self.pid = pid
        self._ctl = self._data = 0
        self._gen = self._slots = self._stride = 0
        self._ready = self._process = self._mutex = None
        if _k32 is None:
            raise SourceUnavailable("Live video needs Windows.")
        self._ctl = _view(_name(pid), _FILE_MAP_READ | _FILE_MAP_WRITE, CONTROL_SIZE)
        if not self._ctl:
            raise SourceUnavailable("This game does not offer live video.")
        magic, version = struct.unpack("<II", ctypes.string_at(self._ctl, 8))
        if magic != MAGIC or version != VERSION:
            self.close()
            raise SourceUnavailable("This game's live video has another format. Rebuild the shim.")
        self._mutex = _k32.CreateMutexW(None, False, _name(pid, "_reader"))
        if not self._mutex or ctypes.get_last_error() == _ERROR_ALREADY_EXISTS:
            self.close()
            raise SourceUnavailable("Another streamer already reads this game.")
        self._ready = _k32.OpenEventW(_SYNCHRONIZE, False, _name(pid, "_ready"))
        self._process = _k32.OpenProcess(_SYNCHRONIZE, False, pid)
        if not self._ready or not self.running():
            self.close()
            raise SourceUnavailable("The game has just ended.")
        self.qpc_freq = self._read(16, ctypes.c_int64)

    def _read(self, offset: int, kind: type) -> int:
        return kind.from_address(self._ctl + offset).value

    def _write(self, offset: int, kind: type, value: int) -> None:
        kind.from_address(self._ctl + offset).value = value

    def request(self, fps: int, max_height: int, seconds: float = 1.5) -> None:
        """Ask for frames for a while. A reader that dies stops costing the game anything."""
        self._write(WANT_FPS, ctypes.c_int32, fps)
        self._write(WANT_MAX_HEIGHT, ctypes.c_int32, max_height)
        self._write(WANT_UNTIL, ctypes.c_int64, qpc() + int(seconds * self.qpc_freq))

    def release(self) -> None:
        self._write(WANT_UNTIL, ctypes.c_int64, 0)

    def wait(self, timeout_s: float) -> bool:
        return _k32.WaitForSingleObject(self._ready, max(0, int(timeout_s * 1000))) == 0

    def running(self) -> bool:
        if self._process:
            return _k32.WaitForSingleObject(self._process, 0) != 0
        # A game started from an elevated shell may refuse the handle.
        return probe_process(self.pid)[0] == "alive"

    def failed(self) -> bool:
        return bool(self._read(112, ctypes.c_int32))

    def latest(self, after: int) -> Frame | None:
        """The newest frame past `after`. Copy it, then check `intact`: the game never waits for a reader."""
        gen = self._read(DATA_GEN, ctypes.c_int32)
        if not gen:
            return None
        if gen != self._gen:
            slots, stride = self._read(SLOT_COUNT, ctypes.c_int32), self._read(SLOT_STRIDE, ctypes.c_int64)
            data = _view(_name(self.pid, f"_{gen}"), _FILE_MAP_READ, 0)
            if not data:
                return None
            if self._data:
                _k32.UnmapViewOfFile(self._data)
            self._data, self._gen, self._slots, self._stride = data, gen, slots, stride
        seq = self._read(PUBLISHED, ctypes.c_int64)
        if seq <= after:
            return None
        slot = self._data + (seq - 1) % self._slots * self._stride
        got, stamp, presents, width, height, stride, fmt = struct.unpack("<3q4I", ctypes.string_at(slot, 40))
        if got != seq or not width or height * stride + PIXEL_OFFSET > self._stride:
            return None
        return Frame(seq, stamp, presents, width, height, stride, fmt, slot + PIXEL_OFFSET)

    def intact(self, frame: Frame) -> bool:
        return ctypes.c_int64.from_address(frame.address - PIXEL_OFFSET).value == frame.seq

    def stats(self) -> dict[str, float]:
        captured, dropped, submit, worst, copy, width, height, _ = STATS.unpack(
            ctypes.string_at(self._ctl + 64, STATS.size))
        n = max(1, captured)
        return {
            "captured": captured,
            "dropped": dropped,
            "game_us": round(submit / n, 1),
            "game_us_max": worst,
            "copy_us": round(copy / n, 1),
            "game_width": width,
            "game_height": height,
        }

    def close(self) -> None:
        if self._ctl:
            if self._ready:
                self.release()
            _k32.UnmapViewOfFile(self._ctl)
        if self._data:
            _k32.UnmapViewOfFile(self._data)
        for handle in (self._ready, self._process, self._mutex):
            if handle:
                _k32.CloseHandle(handle)
        self._ctl = self._data = 0
        self._ready = self._process = self._mutex = None


class SoundSource:
    """The sound of a game, from the moment it is first asked for. Stereo, 16 bit, SOUND_RATE."""

    def __init__(self, pid: int) -> None:
        self._at = _view(_name(pid, "_sound"), _FILE_MAP_READ | _FILE_MAP_WRITE, 0) if _k32 else 0
        if not self._at:
            raise SourceUnavailable("This game does not offer its sound.")
        magic, version, self.qpc_freq = struct.unpack("<IIq", ctypes.string_at(self._at, 16))
        rate, self._ring = struct.unpack("<ii", ctypes.string_at(self._at + SOUND_RING - 4, 8))
        if magic != SOUND_MAGIC or version != 1 or rate != SOUND_RATE:
            self.close()
            raise SourceUnavailable("This game's sound has another format. Rebuild the shim.")
        self._read: int | None = None

    def request(self, seconds: float = 1.5) -> None:
        if self._read is None:
            self._read = self._written()[0]
        ctypes.c_int64.from_address(self._at + SOUND_WANT_UNTIL).value = qpc() + int(seconds * self.qpc_freq)

    def release(self) -> None:
        ctypes.c_int64.from_address(self._at + SOUND_WANT_UNTIL).value = 0
        self._read = None

    def _written(self) -> tuple[int, int]:
        while True:
            seq, written, stamp = struct.unpack("<3q", ctypes.string_at(self._at + SOUND_SEQ, 24))
            if not seq & 1 and ctypes.c_int64.from_address(self._at + SOUND_SEQ).value == seq:
                return written, stamp

    def read(self) -> tuple[bytes, int] | None:
        """The samples since the last call and when the newest of them were made."""
        if self._read is None:
            return None
        written, stamp = self._written()
        # The oldest quarter of the ring may be overwritten while it is copied.
        start = max(self._read, written - self._ring * 3 // 4)
        self._read = written
        if start == written:
            return None
        first, count = start % self._ring, written - start
        head = min(count, self._ring - first)
        base = self._at + SOUND_OFFSET
        pcm = ctypes.string_at(base + first * 4, head * 4) + ctypes.string_at(base, (count - head) * 4)
        return pcm, stamp

    def stats(self) -> dict[str, float]:
        frames, total, worst = struct.unpack("<3q", ctypes.string_at(self._at + 56, 24))
        return {"frames": frames, "game_us": round(total / max(1, frames), 1), "game_us_max": worst}

    def close(self) -> None:
        if self._at:
            _k32.UnmapViewOfFile(self._at)
        self._at = 0
