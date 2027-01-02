"""Shared-memory 60 Hz telemetry/controller bridge (`Local\\vibqa_rt_<pid>`) and zero-stall video tap.

Matches `namespace rtstream` in `tools/vib_shim/vib_sdl2_shim.cpp` byte-for-byte, and reads
`Local\\vibqa_live_<pid>` (`tools/vib_shim/live_video.inl`) without holding the `_reader` mutex
so the WebUI Live Video streamer (`vibqa.live.streamer`) can attach simultaneously.
"""

from __future__ import annotations

import ctypes
import io
import json
import os
import struct
import threading
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from vibqa.live.frames import (
    CONTROL_SIZE,
    DATA_GEN,
    PIXEL_OFFSET,
    PUBLISHED,
    RGBA_FORMATS,
    SLOT_COUNT,
    SLOT_STRIDE,
    WANT_FPS,
    WANT_MAX_HEIGHT,
    WANT_UNTIL,
)
from vibqa.live.frames import (
    MAGIC as LIVE_MAGIC,
)
from vibqa.live.frames import (
    VERSION as LIVE_VERSION,
)

RT_MAGIC = 0x54525156  # 'VQRT'
RT_VERSION = 1
RT_SHM_BYTES = 262_144
RT_OBS_OFFSET = 1024
RT_OBS_CAP = RT_SHM_BYTES - RT_OBS_OFFSET
RT_TAP_RING_SIZE = 32

# TapCmd kinds (must match enum TapKind in vib_sdl2_shim.cpp)
TAP_NONE = 0
TAP_KEY = 1
TAP_MOUSE_BTN = 2
TAP_REQUEST_QUIT = 3
TAP_SET_PACE = 4
TAP_FORCE_FULL_OBS = 5

# Header flags bitmask
FLAG_WORLD_ANCHORED = 1
FLAG_ENTERED_WORLD = 2
FLAG_QUIT_SENT = 4
FLAG_SAMPLE_VALID = 8

# Default Oblivion DIK scancodes (matches sandbox_config/Oblivion_default.ini)
DIK_ESCAPE = 0x01
DIK_1 = 0x02
DIK_TAB = 0x0F
DIK_W = 0x11
DIK_E_JUMP = 0x12
DIK_R_POV = 0x13
DIK_T_WAIT = 0x14
DIK_ENTER = 0x1C
DIK_LCTRL_SNEAK = 0x1D
DIK_A = 0x1E
DIK_S = 0x1F
DIK_D = 0x20
DIK_F_READY = 0x21
DIK_LSHIFT_RUN = 0x2A
DIK_C_CAST = 0x2E
DIK_SPACE_ACTIVATE = 0x39
DIK_F2_INV = 0x3C
DIK_F3_MAGIC = 0x3D
DIK_F4_MAP = 0x3E
DIK_F5_QUICKSAVE = 0x3F

MOUSE_LEFT = 0
MOUSE_RIGHT = 1
MOUSE_MIDDLE = 2

_FILE_MAP_WRITE = 0x0002
_FILE_MAP_READ = 0x0004
_SYNCHRONIZE = 0x00100000


class RtTapCmdStruct(ctypes.Structure):
    _pack_ = 8
    _fields_ = [
        ("seq", ctypes.c_uint32),
        ("kind", ctypes.c_uint8),
        ("pad0", ctypes.c_uint8 * 3),
        ("arg0", ctypes.c_int32),
        ("arg1", ctypes.c_int32),
    ]


class RtHeaderStruct(ctypes.Structure):
    _pack_ = 8
    _fields_ = [
        # Shim -> Python binary telemetry (0..255)
        ("magic", ctypes.c_uint32),
        ("version", ctypes.c_uint32),
        ("pid", ctypes.c_uint32),
        ("flags", ctypes.c_int32),
        ("main_beat", ctypes.c_int64),
        ("tick_count", ctypes.c_int64),
        ("frame", ctypes.c_int64),
        ("world_frame", ctypes.c_int64),
        ("qpc", ctypes.c_int64),
        ("qpc_freq", ctypes.c_int64),
        ("frame_dt_us", ctypes.c_int64),
        ("obs_gen", ctypes.c_int64),
        ("obs_len", ctypes.c_uint32),
        ("mode", ctypes.c_int32),
        ("top_menu", ctypes.c_int32),
        ("fade_lock", ctypes.c_int32),
        ("cell_id", ctypes.c_uint32),
        ("pos", ctypes.c_float * 3),
        ("rot", ctypes.c_float * 2),
        ("hp", ctypes.c_float),
        ("mp", ctypes.c_float),
        ("fatigue", ctypes.c_float),
        ("max_hp", ctypes.c_float),
        ("max_mp", ctypes.c_float),
        ("max_fatigue", ctypes.c_float),
        ("last_tap_seq_ack", ctypes.c_int64),
        ("inputs_applied", ctypes.c_int64),
        ("target_ref", ctypes.c_uint32),
        ("target_form_type", ctypes.c_int32),
        ("reserved_s", ctypes.c_uint8 * 88),
        # Python -> Shim virtual controller (256..1023)
        ("ctrl_seq", ctypes.c_int64),
        ("watchdog_deadline_qpc", ctypes.c_int64),
        ("held_dik_lo", ctypes.c_uint64),
        ("held_dik_hi", ctypes.c_uint64),
        ("held_mouse_mask", ctypes.c_uint32),
        ("accum_mouse_dx", ctypes.c_int32),
        ("accum_mouse_dy", ctypes.c_int32),
        ("tap_write_seq", ctypes.c_uint32),
        ("want_obs_hz", ctypes.c_uint32),
        ("reserved_c", ctypes.c_uint8 * 204),
        ("taps", RtTapCmdStruct * RT_TAP_RING_SIZE),
    ]


assert ctypes.sizeof(RtTapCmdStruct) == 16, f"Bad TapCmd size: {ctypes.sizeof(RtTapCmdStruct)}"
assert RtHeaderStruct.obs_gen.offset == 72, f"Bad obs_gen offset: {RtHeaderStruct.obs_gen.offset}"
assert RtHeaderStruct.ctrl_seq.offset == 256, f"Bad ctrl_seq offset: {RtHeaderStruct.ctrl_seq.offset}"
assert RtHeaderStruct.taps.offset == 512, f"Bad taps offset: {RtHeaderStruct.taps.offset}"
assert ctypes.sizeof(RtHeaderStruct) == 1024, f"Bad Header size: {ctypes.sizeof(RtHeaderStruct)}"


if os.name == "nt":
    from ctypes import wintypes

    _k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    for _fn_name, _res, _args in (
        ("OpenFileMappingW", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)),
        (
            "MapViewOfFile",
            ctypes.c_void_p,
            (wintypes.HANDLE, wintypes.DWORD, wintypes.DWORD, wintypes.DWORD, ctypes.c_size_t),
        ),
        ("UnmapViewOfFile", wintypes.BOOL, (ctypes.c_void_p,)),
        ("CloseHandle", wintypes.BOOL, (wintypes.HANDLE,)),
        ("OpenEventW", wintypes.HANDLE, (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)),
        ("WaitForSingleObject", wintypes.DWORD, (wintypes.HANDLE, wintypes.DWORD)),
        ("QueryPerformanceCounter", wintypes.BOOL, (ctypes.POINTER(ctypes.c_int64),)),
        ("QueryPerformanceFrequency", wintypes.BOOL, (ctypes.POINTER(ctypes.c_int64),)),
    ):
        _f = getattr(_k32, _fn_name)
        _f.restype = _res
        _f.argtypes = _args
else:
    _k32 = None


def host_qpc() -> int:
    if _k32 is None:
        import time

        return int(time.perf_counter_ns() // 100)
    val = ctypes.c_int64()
    _k32.QueryPerformanceCounter(ctypes.byref(val))
    return int(val.value)


def host_qpf() -> int:
    if _k32 is None:
        return 10_000_000
    val = ctypes.c_int64()
    _k32.QueryPerformanceFrequency(ctypes.byref(val))
    return max(1, int(val.value))


@dataclass(slots=True)
class FastTelemetry:
    """Zero-parse 60 Hz binary snapshot read directly from `RtHeaderStruct` (<2 us)."""

    main_beat: int
    tick_count: int
    frame: int
    world_frame: int
    qpc: int
    qpc_freq: int
    frame_dt_us: int
    flags: int
    mode: int
    top_menu: int
    fade_lock: int
    cell_id: int
    pos: tuple[float, float, float]
    rot: tuple[float, float]
    hp: float
    mp: float
    fatigue: float
    max_hp: float
    max_mp: float
    max_fatigue: float
    target_ref: int
    target_form_type: int
    inputs_applied: int

    @property
    def valid(self) -> bool:
        return bool(self.flags & FLAG_SAMPLE_VALID)

    @property
    def entered_world(self) -> bool:
        return bool(self.flags & FLAG_ENTERED_WORLD)

    @property
    def quit_sent(self) -> bool:
        return bool(self.flags & FLAG_QUIT_SENT)


@dataclass(slots=True)
class CapturedVideoFrame:
    seq: int
    qpc: int
    game_frame: int
    width: int
    height: int
    jpeg_bytes: bytes


def shim_supports_rt(dll: Path) -> bool:
    """Whether this SDL2 proxy can open the `Local\\vibqa_rt_<pid>` stream. Older builds cannot."""
    try:
        return b"vibqa_rt_" in dll.read_bytes()
    except OSError:
        return False


class RtStreamUnavailable(RuntimeError):
    """Raised when `Local\\vibqa_rt_<pid>` is not yet mapped or process exited."""


class RtStreamBridge:
    """Client for `Local\\vibqa_rt_<pid>` supporting both live Win32 SHM and in-memory test buffers."""

    def __init__(
        self,
        pid: int,
        *,
        base_addr: int,
        obs_event: int | None = None,
        backing_buf: ctypes.Array[ctypes.c_char] | None = None,
    ) -> None:
        self.pid = pid
        self._addr = base_addr
        self._obs_event = obs_event
        self._backing = backing_buf  # keeps test ctypes buffer alive
        self.hdr = RtHeaderStruct.from_address(base_addr)
        self._lock = threading.Lock()
        self._tap_seq = int(self.hdr.tap_write_seq)
        self._last_possessions: dict[str, Any] | None = None
        self._last_obs_gen = 0
        self._last_obs: dict[str, Any] = {}
        self.input_audit_hook: Any = None  # Callable[[int, str], None] for flight_recorder

    @classmethod
    def connect(cls, pid: int) -> RtStreamBridge:
        if _k32 is None:
            raise RtStreamUnavailable("Win32 shared memory requires Windows")
        shm_name = f"Local\\vibqa_rt_{int(pid)}"
        h_map = _k32.OpenFileMappingW(_FILE_MAP_READ | _FILE_MAP_WRITE, False, shm_name)
        if not h_map:
            raise RtStreamUnavailable(f"Shared memory {shm_name} not available yet")
        try:
            addr = _k32.MapViewOfFile(h_map, _FILE_MAP_READ | _FILE_MAP_WRITE, 0, 0, RT_SHM_BYTES)
        finally:
            _k32.CloseHandle(h_map)
        if not addr:
            raise RtStreamUnavailable(f"MapViewOfFile failed for {shm_name}")
        hdr = RtHeaderStruct.from_address(addr)
        if hdr.magic != RT_MAGIC or hdr.version != RT_VERSION:
            _k32.UnmapViewOfFile(addr)
            raise RtStreamUnavailable(
                f"Unexpected RT stream header magic=0x{hdr.magic:08X} version={hdr.version}"
            )
        ev_name = f"Local\\vibqa_rt_{int(pid)}_obs"
        h_ev = _k32.OpenEventW(_SYNCHRONIZE, False, ev_name) or None
        return cls(pid, base_addr=int(addr), obs_event=h_ev)

    @classmethod
    def from_buffer(cls, pid: int = 12345) -> RtStreamBridge:
        """Create an in-memory bridge for deterministic unit testing without launching the game."""
        buf = ctypes.create_string_buffer(RT_SHM_BYTES)
        addr = ctypes.addressof(buf)
        hdr = RtHeaderStruct.from_address(addr)
        hdr.magic = RT_MAGIC
        hdr.version = RT_VERSION
        hdr.pid = pid
        hdr.qpc_freq = host_qpf()
        hdr.want_obs_hz = 20
        return cls(pid, base_addr=addr, obs_event=None, backing_buf=buf)

    def read_fast(self) -> FastTelemetry:
        h = self.hdr
        return FastTelemetry(
            main_beat=int(h.main_beat),
            tick_count=int(h.tick_count),
            frame=int(h.frame),
            world_frame=int(h.world_frame),
            qpc=int(h.qpc),
            qpc_freq=max(1, int(h.qpc_freq)),
            frame_dt_us=int(h.frame_dt_us),
            flags=int(h.flags),
            mode=int(h.mode),
            top_menu=int(h.top_menu),
            fade_lock=int(h.fade_lock),
            cell_id=int(h.cell_id),
            pos=(float(h.pos[0]), float(h.pos[1]), float(h.pos[2])),
            rot=(float(h.rot[0]), float(h.rot[1])),
            hp=float(h.hp),
            mp=float(h.mp),
            fatigue=float(h.fatigue),
            max_hp=float(h.max_hp),
            max_mp=float(h.max_mp),
            max_fatigue=float(h.max_fatigue),
            target_ref=int(h.target_ref),
            target_form_type=int(h.target_form_type),
            inputs_applied=int(h.inputs_applied),
        )

    def read_json_obs(self, *, max_spins: int = 8) -> dict[str, Any] | None:
        """Lock-free seqlock read of the rich JSON observation payload."""
        if not self._addr:
            return None
        h = self.hdr
        for _ in range(max_spins):
            g1 = int(h.obs_gen)
            if g1 == 0 or (g1 & 1):
                continue
            if g1 == self._last_obs_gen and self._last_obs:
                return self._last_obs
            n = int(h.obs_len)
            if n <= 0 or n >= RT_OBS_CAP:
                return self._last_obs or None
            raw = ctypes.string_at(self._addr + RT_OBS_OFFSET, n)
            g2 = int(h.obs_gen)
            if g1 == g2:
                try:
                    doc = json.loads(raw.decode("utf-8", errors="replace"))
                except ValueError:
                    return self._last_obs or None
                if isinstance(doc, dict):
                    if isinstance(doc.get("possessions"), dict):
                        self._last_possessions = doc["possessions"]
                    elif doc.get("possessions_cached") and self._last_possessions is not None:
                        doc["possessions"] = self._last_possessions
                    self._last_obs_gen = g1
                    self._last_obs = doc
                    return doc
        return self._last_obs or None

    def wait_for_obs(self, timeout_s: float = 0.05) -> bool:
        if self._obs_event and _k32 is not None:
            ms = max(0, int(timeout_s * 1000))
            return _k32.WaitForSingleObject(self._obs_event, ms) == 0
        import time

        time.sleep(min(0.016, max(0.0, timeout_s)))
        return True

    def set_controls(
        self,
        *,
        held_diks: set[int] | frozenset[int] = frozenset(),
        held_mouse_buttons: set[int] | frozenset[int] = frozenset(),
        mouse_dx: int = 0,
        mouse_dy: int = 0,
        watchdog_s: float = 0.6,
    ) -> None:
        """Atomically update continuous virtual controller state + dead-man watchdog."""
        if not self._addr:
            return
        lo = 0
        hi = 0
        for d in held_diks:
            if 0 < d < 64:
                lo |= 1 << d
            elif 64 <= d < 128:
                hi |= 1 << (d - 64)
        mm = 0
        for b in held_mouse_buttons:
            if 0 <= b < 3:
                mm |= 1 << b

        with self._lock:
            h = self.hdr
            prev_lo, prev_hi, prev_mm = int(h.held_dik_lo), int(h.held_dik_hi), int(h.held_mouse_mask)
            qpf = max(1, int(h.qpc_freq))
            h.watchdog_deadline_qpc = host_qpc() + int(watchdog_s * qpf)
            h.held_dik_lo = lo
            h.held_dik_hi = hi
            h.held_mouse_mask = mm
            if mouse_dx:
                h.accum_mouse_dx = int(h.accum_mouse_dx) + int(mouse_dx)
            if mouse_dy:
                h.accum_mouse_dy = int(h.accum_mouse_dy) + int(mouse_dy)
            h.ctrl_seq = int(h.ctrl_seq) + 1
            wf = int(h.world_frame)

        hook = self.input_audit_hook
        if hook is not None and (
            lo != prev_lo or hi != prev_hi or mm != prev_mm or mouse_dx != 0 or mouse_dy != 0
        ):
            hook(
                wf,
                f"ctrl dik=0x{hi:016X}{lo:016X} btn={mm} dx={int(mouse_dx)} dy={int(mouse_dy)}",
            )

    def release_all(self) -> None:
        self.set_controls(held_diks=frozenset(), held_mouse_buttons=frozenset(), mouse_dx=0, mouse_dy=0)

    def enqueue_tap(self, kind: int, arg0: int = 0, arg1: int = 3) -> int:
        if not self._addr:
            return 0
        with self._lock:
            self._tap_seq += 1
            seq = self._tap_seq
            slot = self.hdr.taps[seq & (RT_TAP_RING_SIZE - 1)]
            slot.kind = int(kind) & 0xFF
            slot.arg0 = int(arg0)
            slot.arg1 = int(arg1)
            slot.seq = seq
            qpf = max(1, int(self.hdr.qpc_freq))
            self.hdr.watchdog_deadline_qpc = host_qpc() + int(0.8 * qpf)
            self.hdr.tap_write_seq = seq
            wf = int(self.hdr.world_frame)
        hook = self.input_audit_hook
        if hook is not None:
            hook(wf, f"tap seq={seq} kind={kind} arg0={arg0} arg1={arg1}")
        return seq

    def tap_key(self, dik: int, *, hold_frames: int = 3) -> int:
        return self.enqueue_tap(TAP_KEY, dik, hold_frames)

    def click_mouse(self, button: int = MOUSE_LEFT, *, hold_frames: int = 3) -> int:
        return self.enqueue_tap(TAP_MOUSE_BTN, button, hold_frames)

    def request_quit(self) -> int:
        return self.enqueue_tap(TAP_REQUEST_QUIT, 0, 0)

    def set_pace(self, pace: int) -> int:
        return self.enqueue_tap(TAP_SET_PACE, max(1, min(8, int(pace))), 0)

    def force_full_obs(self) -> int:
        return self.enqueue_tap(TAP_FORCE_FULL_OBS, 0, 0)

    def close(self) -> None:
        if self._obs_event and _k32 is not None:
            _k32.CloseHandle(self._obs_event)
            self._obs_event = None
        if self._addr and self._backing is None and _k32 is not None:
            _k32.UnmapViewOfFile(self._addr)
        self._addr = 0


def adaptive_video_target(active_sessions: int) -> tuple[int, int]:
    """Scale `live_video.inl` FPS and max height automatically for 1..12 concurrent games."""
    if active_sessions <= 3:
        return 10, 480
    if active_sessions <= 8:
        return 6, 360
    return 4, 360


class LiveVideoTap:
    """Lock-free shared-memory video tap over `Local\\vibqa_live_<pid>`.

    Does NOT acquire `Local\\vibqa_live_<pid>_reader`, allowing WebUI Live Video (`vibqa.live.streamer`)
    to watch or record the exact same game simultaneously without `SourceUnavailable`.
    """

    def __init__(self, pid: int) -> None:
        self.pid = int(pid)
        self._ctl = 0
        self._data = 0
        self._gen = 0
        self._slots = 0
        self._stride = 0
        self._last_seq = 0
        self._last_high_qpc = 0
        self._own_until = 0
        self._miss_since: float | None = None
        self.qpc_freq = host_qpf()
        if _k32 is not None and self.pid > 0:
            self._try_open()

    def _try_open(self) -> bool:
        if self._ctl:
            return True
        if _k32 is None:
            return False
        name = f"Local\\vibqa_live_{self.pid}"
        h = _k32.OpenFileMappingW(_FILE_MAP_READ | _FILE_MAP_WRITE, False, name)
        if not h:
            return False
        try:
            addr = _k32.MapViewOfFile(h, _FILE_MAP_READ | _FILE_MAP_WRITE, 0, 0, CONTROL_SIZE)
        finally:
            _k32.CloseHandle(h)
        if not addr:
            return False
        magic, ver = struct.unpack("<II", ctypes.string_at(addr, 8))
        if magic != LIVE_MAGIC or ver != LIVE_VERSION:
            _k32.UnmapViewOfFile(addr)
            return False
        self._ctl = int(addr)
        self.qpc_freq = max(1, ctypes.c_int64.from_address(self._ctl + 16).value)
        return True

    def published_presents(self) -> int:
        """Total frames published by `live_video.inl` (or -1 if unavailable)."""
        if not self._try_open():
            return -1
        return int(ctypes.c_int64.from_address(self._ctl + PUBLISHED).value)

    def failed(self) -> bool:
        """Whether `live_video.inl` marked shared-memory capture as failed (offset 112)."""
        if not self._try_open():
            return False
        return bool(ctypes.c_int32.from_address(self._ctl + 112).value)

    def miss_age_s(self) -> float:
        """Seconds since the current streak of missed frames began."""
        if self._miss_since is None:
            return 0.0
        return max(0.0, time.monotonic() - self._miss_since)

    def _note_miss(self) -> None:
        if self._miss_since is None:
            self._miss_since = time.monotonic()

    def keep_alive(self, *, active_sessions: int = 1, seconds: float = 1.5) -> None:
        """Request frames softly without overriding higher settings from an active WebUI viewer."""
        if not self._try_open():
            return
        now = host_qpc()
        cur_until = ctypes.c_int64.from_address(self._ctl + WANT_UNTIL).value
        cur_fps = ctypes.c_int32.from_address(self._ctl + WANT_FPS).value
        cur_max_h = ctypes.c_int32.from_address(self._ctl + WANT_MAX_HEIGHT).value
        fps, max_h = adaptive_video_target(active_sessions)
        grace_qpc = int(5.0 * self.qpc_freq)
        if (cur_max_h > max_h or cur_fps > fps) and cur_until != self._own_until and cur_until > 0:
            self._last_high_qpc = max(self._last_high_qpc, cur_until)
        high_until = max(
            self._last_high_qpc,
            cur_until if (cur_max_h > max_h or cur_fps > fps) and cur_until != self._own_until else 0,
        )
        protect_higher = (cur_max_h > max_h or cur_fps > fps) and (
            cur_until > now or (high_until > 0 and (now - high_until) < grace_qpc)
        )
        if not protect_higher:
            ctypes.c_int32.from_address(self._ctl + WANT_FPS).value = fps
            ctypes.c_int32.from_address(self._ctl + WANT_MAX_HEIGHT).value = max_h
        else:
            if cur_fps < fps:
                ctypes.c_int32.from_address(self._ctl + WANT_FPS).value = fps
            if cur_max_h < max_h:
                ctypes.c_int32.from_address(self._ctl + WANT_MAX_HEIGHT).value = max_h
        target_until = now + int(seconds * self.qpc_freq)
        if target_until > cur_until:
            ctypes.c_int64.from_address(self._ctl + WANT_UNTIL).value = target_until
            self._own_until = target_until

    def poll_jpeg(
        self,
        *,
        active_sessions: int = 1,
        quality: int = 78,
        max_model_height: int = 480,
    ) -> CapturedVideoFrame | None:
        """Grab the newest GPU-blitted frame if unseen and compress to JPEG in RAM (~1.2 ms)."""
        if not self._try_open():
            self._note_miss()
            return None
        self.keep_alive(active_sessions=active_sessions)
        gen = ctypes.c_int32.from_address(self._ctl + DATA_GEN).value
        if gen <= 0:
            self._note_miss()
            return None
        if gen != self._gen:
            slots = ctypes.c_int32.from_address(self._ctl + SLOT_COUNT).value
            stride = ctypes.c_int64.from_address(self._ctl + SLOT_STRIDE).value
            h = _k32.OpenFileMappingW(_FILE_MAP_READ, False, f"Local\\vibqa_live_{self.pid}_{gen}")
            if not h:
                self._note_miss()
                return None
            try:
                data = _k32.MapViewOfFile(h, _FILE_MAP_READ, 0, 0, 0)
            finally:
                _k32.CloseHandle(h)
            if not data:
                self._note_miss()
                return None
            if self._data:
                _k32.UnmapViewOfFile(self._data)
            self._data = int(data)
            self._gen = gen
            self._slots = max(1, slots)
            self._stride = stride

        seq = ctypes.c_int64.from_address(self._ctl + PUBLISHED).value
        if seq <= self._last_seq:
            self._note_miss()
            return None
        slot = self._data + ((seq - 1) % self._slots) * self._stride
        got, stamp, game_frame, w, h, row_stride, fmt = struct.unpack("<3q4I", ctypes.string_at(slot, 40))
        if got != seq or w == 0 or h == 0 or (h * row_stride + PIXEL_OFFSET > self._stride):
            self._note_miss()
            return None
        raw = ctypes.string_at(slot + PIXEL_OFFSET, h * row_stride)
        # Verify slot wasn't overwritten mid-copy
        if ctypes.c_int64.from_address(slot).value != seq:
            self._note_miss()
            return None
        self._last_seq = seq
        self._miss_since = None

        raw_mode = "RGBX" if fmt in RGBA_FORMATS else "BGRX"
        im = Image.frombuffer("RGB", (w, h), raw, "raw", raw_mode, row_stride, 1)
        if im.mode != "RGB":
            im = im.convert("RGB")
        if max_model_height and h > max_model_height:
            new_w = max(2, int(round(w * max_model_height / h)) & ~1)
            im = im.resize((new_w, max_model_height), Image.Resampling.BILINEAR)
            w, h = im.size
        buf = io.BytesIO()
        im.save(buf, format="JPEG", quality=quality, optimize=False)
        return CapturedVideoFrame(
            seq=int(seq),
            qpc=int(stamp),
            game_frame=int(game_frame),
            width=int(w),
            height=int(h),
            jpeg_bytes=buf.getvalue(),
        )

    def close(self) -> None:
        if self._data and _k32 is not None:
            _k32.UnmapViewOfFile(self._data)
            self._data = 0
        if self._ctl and _k32 is not None:
            _k32.UnmapViewOfFile(self._ctl)
            self._ctl = 0
