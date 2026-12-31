"""Standalone Twitch broadcaster daemon: `python -m vibqa.live.twitch --root <artifacts_root>`.

Taps a career's active Oblivion64.exe via lock-free shared memory (`Local\\vibqa_live_<pid>`, never
taking `_reader` so WebUI live video continues unimpeded), captures isolated game audio via
`Local\\vibqa_live_<pid>_sound`, composites the decision-log overlay, and muxes a continuous
H.264 + 48 kHz stereo AAC stream to RTMP(S) or a local `.mp4`/`.flv` test file.
"""

from __future__ import annotations

import argparse
import ctypes
import json
import os
import queue
import re
import secrets
import signal
import struct
import sys
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import deque
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from fractions import Fraction
from pathlib import Path
from typing import Any

import av
import numpy as np
from av.codec.context import Flags
from av.video.frame import PictureType

from vibqa.live import frames as live_frames
from vibqa.live.frames import (
    BGRA_FORMATS,
    CONTROL_SIZE,
    DATA_GEN,
    MAGIC,
    PIXEL_OFFSET,
    PUBLISHED,
    RGBA_FORMATS,
    SLOT_COUNT,
    SLOT_STRIDE,
    SOUND_RATE,
    VERSION,
    WANT_FPS,
    WANT_MAX_HEIGHT,
    WANT_UNTIL,
    Frame,
    SoundSource,
    SourceUnavailable,
    qpc,
)
from vibqa.live.overlay import (
    DecisionFeed,
    OverlayCompositor,
    OverlaySnapshot,
    _blend_premul_bgra,
    _fit_bgra_into,
    _FrameScaler,
)
from vibqa.live.sound import SoundFeed
from vibqa.procinfo import own_process_identity, probe_process

MUTEX_NAME = r"Local\vibqa_twitch_broadcaster"
DEFAULT_INGEST_URL = "rtmps://live.twitch.tv:443/app"
FPS_CHOICES = (30, 60)
LAYOUT_CHOICES = ("sidebar", "hud")
BACKOFF_SCHEDULE_S = (2.0, 5.0, 10.0, 30.0)
AAC_FRAME_SAMPLES = 1024
FADE_SAMPLES = 240
STATE_INTERVAL_S = 2.0
SETTINGS_POLL_S = 2.0
REQUEST_REFRESH_S = 0.4
DISCOVERY_POLL_S = 0.25
CONTROL_TICK_S = 0.25
STABLE_STREAM_RESET_S = 10.0
RTMP_RW_TIMEOUT_US = 10_000_000
CSC_THREADS = 2
_BG_GAME_Y = 21
_BG_GAME_U = 130
_BG_GAME_V = 127
OAUTH_TOKEN_URL = "https://id.twitch.tv/oauth2/token"
HELIX_USERS_URL = "https://api.twitch.tv/helix/users"
HELIX_STREAM_KEY_URL = "https://api.twitch.tv/helix/streams/key"

_DISCOVERY_DIR_CACHE: dict[tuple[str, str], tuple[int, Path | None]] = {}

_RTMP_KEY_RE = re.compile(r"(rtmps?://[^\s/]+/[^/\s]+/)([^\s/?#\"']+)", re.IGNORECASE)
_BEARER_RE = re.compile(r"(Bearer\s+)[^\s\"']+", re.IGNORECASE)
_ERROR_ALREADY_EXISTS = 183
_FILE_MAP_WRITE, _FILE_MAP_READ = 0x2, 0x4
_SYNCHRONIZE = 0x00100000


def _now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def _even_clamped(value: Any, default: int, lo: int, hi: int) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        num = default
    else:
        num = int(value)
    return max(lo, min(hi, num)) & ~1


def _atomic_write_json(path: Path, body: dict[str, Any], *, secret: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(f"{path.name}.{secrets.token_hex(4)}.tmp")
    tmp.write_text(json.dumps(body, indent=2), encoding="utf-8")
    if secret:
        try:
            os.chmod(tmp, 0o600)
        except OSError:
            pass
    for _ in range(20):
        try:
            os.replace(tmp, path)
            break
        except PermissionError:
            time.sleep(0.01)
    else:
        tmp.replace(path)
    if secret:
        try:
            os.chmod(path, 0o600)
        except OSError:
            pass


def settings_path(root: Path) -> Path:
    return root / "live_video" / "twitch_settings.json"


def auth_path(root: Path) -> Path:
    return root / "secrets" / "twitch_auth.json"


def state_path(root: Path) -> Path:
    return root / "live_video" / "twitch_state.json"


def stop_sentinel_path(root: Path) -> Path:
    return root / "live_video" / "twitch_stop"


@dataclass(frozen=True, slots=True)
class TwitchSettings:
    career: str = ""
    enabled: bool = False
    prepare_career: bool = True
    ingest_url: str = DEFAULT_INGEST_URL
    canvas_width: int = 1920
    canvas_height: int = 1080
    game_width: int = 1440
    game_height: int = 1080
    fps: int = 30
    bitrate_kbps: int = 6000
    audio_bitrate_kbps: int = 160
    music_enabled: bool = True
    overlay_enabled: bool = True
    overlay_layout: str = "sidebar"


def load_twitch_settings(root: Path) -> TwitchSettings:
    base = TwitchSettings()
    try:
        raw = json.loads(settings_path(root).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return base
    except (OSError, ValueError):
        return base
    ingest = raw.get("ingest_url")
    fps = raw.get("fps")
    bitrate = raw.get("bitrate_kbps")
    audio_br = raw.get("audio_bitrate_kbps")
    layout = raw.get("overlay_layout")
    career = raw.get("career")
    return TwitchSettings(
        career=career.strip() if isinstance(career, str) else base.career,
        enabled=bool(raw.get("enabled", base.enabled)),
        prepare_career=bool(raw.get("prepare_career", base.prepare_career)),
        ingest_url=ingest.strip() if isinstance(ingest, str) and ingest.strip() else base.ingest_url,
        canvas_width=_even_clamped(raw.get("canvas_width"), base.canvas_width, 320, 3840),
        canvas_height=_even_clamped(raw.get("canvas_height"), base.canvas_height, 240, 2160),
        game_width=_even_clamped(raw.get("game_width"), base.game_width, 320, 3840),
        game_height=_even_clamped(raw.get("game_height"), base.game_height, 240, 2160),
        fps=fps if fps in FPS_CHOICES else base.fps,
        bitrate_kbps=(
            max(2500, min(8000, int(bitrate)))
            if isinstance(bitrate, (int, float)) and not isinstance(bitrate, bool)
            else base.bitrate_kbps
        ),
        audio_bitrate_kbps=(
            max(64, min(320, int(audio_br)))
            if isinstance(audio_br, (int, float)) and not isinstance(audio_br, bool)
            else base.audio_bitrate_kbps
        ),
        music_enabled=bool(raw.get("music_enabled", base.music_enabled)),
        overlay_enabled=bool(raw.get("overlay_enabled", base.overlay_enabled)),
        overlay_layout=layout if layout in LAYOUT_CHOICES else base.overlay_layout,
    )


def save_twitch_settings(root: Path, cfg: TwitchSettings) -> None:
    _atomic_write_json(settings_path(root), asdict(cfg), secret=False)


@dataclass(frozen=True, slots=True)
class TwitchAuth:
    auth_mode: str = "stream_key"
    client_id: str = ""
    access_token: str = ""
    refresh_token: str = ""
    expires_at: float | None = None
    broadcaster_id: str = ""
    login: str = ""
    display_name: str = ""
    stream_key: str = ""

    def secret_values(self) -> tuple[str, ...]:
        return tuple(v for v in (self.stream_key, self.access_token, self.refresh_token) if v)


def load_twitch_auth(root: Path) -> TwitchAuth:
    try:
        raw = json.loads(auth_path(root).read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            return TwitchAuth()
    except (OSError, ValueError):
        return TwitchAuth()
    mode = str(raw.get("auth_mode") or "stream_key")
    if mode not in ("oauth", "stream_key"):
        mode = "stream_key"
    expires_raw = raw.get("expires_at")
    expires_at: float | None = None
    if isinstance(expires_raw, (int, float)) and not isinstance(expires_raw, bool):
        expires_at = float(expires_raw)
    elif isinstance(expires_raw, str) and expires_raw.strip():
        try:
            expires_at = datetime.fromisoformat(expires_raw.replace("Z", "+00:00")).timestamp()
        except ValueError:
            expires_at = None
    return TwitchAuth(
        auth_mode=mode,
        client_id=str(raw.get("client_id") or ""),
        access_token=str(raw.get("access_token") or ""),
        refresh_token=str(raw.get("refresh_token") or ""),
        expires_at=expires_at,
        broadcaster_id=str(raw.get("broadcaster_id") or ""),
        login=str(raw.get("login") or ""),
        display_name=str(raw.get("display_name") or ""),
        stream_key=str(raw.get("stream_key") or ""),
    )


def save_twitch_auth(root: Path, auth: TwitchAuth) -> None:
    _atomic_write_json(auth_path(root), asdict(auth), secret=True)


def redact_secrets(
    text: str,
    auth: TwitchAuth | None = None,
    extra_secrets: Iterable[str] = (),
) -> str:
    """Replace stream keys, OAuth tokens, bearer headers, and RTMP path keys with `<redacted>`."""
    out = str(text or "")
    secrets_list = [*(auth.secret_values() if auth else ()), *(s for s in extra_secrets if s)]
    for secret in sorted(set(secrets_list), key=len, reverse=True):
        out = out.replace(secret, "<redacted>")
        encoded = urllib.parse.quote(secret, safe="")
        if encoded and encoded != secret:
            out = out.replace(encoded, "<redacted>")
    out = _BEARER_RE.sub(r"\1<redacted>", out)
    out = _RTMP_KEY_RE.sub(r"\1<redacted>", out)
    return out


def refresh_oauth_stream_key(
    auth: TwitchAuth,
    root: Path,
    *,
    force_refresh: bool = False,
    opener: Callable[..., Any] = urllib.request.urlopen,
    now_ts: float | None = None,
) -> TwitchAuth:
    """Refresh OAuth access token (when expired or forced) and fetch Twitch stream key."""
    if auth.auth_mode != "oauth":
        return auth
    if not auth.client_id:
        raise RuntimeError("Twitch OAuth refresh requires client_id in secrets/twitch_auth.json.")
    ts = time.time() if now_ts is None else now_ts
    access_token = auth.access_token
    refresh_token = auth.refresh_token
    expires_at = auth.expires_at
    broadcaster_id = auth.broadcaster_id
    login = auth.login
    display_name = auth.display_name
    need_token = force_refresh or not access_token or (expires_at is not None and expires_at <= ts + 60)

    def _read_json(req: urllib.request.Request) -> dict[str, Any]:
        try:
            with opener(req, timeout=15) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            body = ""
            try:
                body = exc.read().decode("utf-8", errors="replace")[:300]
            except OSError:
                pass
            raise RuntimeError(
                redact_secrets(
                    f"Twitch API HTTP {exc.code}: {body}",
                    TwitchAuth(
                        auth_mode="oauth",
                        client_id=auth.client_id,
                        access_token=access_token,
                        refresh_token=refresh_token,
                        stream_key=auth.stream_key,
                    ),
                )
            ) from None

    if need_token:
        if not refresh_token:
            raise RuntimeError("Twitch OAuth token expired and refresh_token is missing.")
        payload = urllib.parse.urlencode(
            {
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": auth.client_id,
            }
        ).encode("utf-8")
        req = urllib.request.Request(
            OAUTH_TOKEN_URL,
            data=payload,
            headers={"Content-Type": "application/x-www-form-urlencoded"},
            method="POST",
        )
        token_doc = _read_json(req)
        new_access = str(token_doc.get("access_token") or "")
        if not new_access:
            raise RuntimeError("Twitch OAuth refresh returned no access_token.")
        access_token = new_access
        refresh_token = str(token_doc.get("refresh_token") or refresh_token)
        expires_in = token_doc.get("expires_in")
        expires_at = ts + float(expires_in) if isinstance(expires_in, (int, float)) else None

    headers = {"Client-Id": auth.client_id, "Authorization": f"Bearer {access_token}"}
    if not broadcaster_id:
        user_doc = _read_json(urllib.request.Request(HELIX_USERS_URL, headers=headers, method="GET"))
        users = user_doc.get("data") or []
        if not users or not isinstance(users[0], dict):
            raise RuntimeError("Twitch Helix /users returned no broadcaster record.")
        broadcaster_id = str(users[0].get("id") or "")
        login = str(users[0].get("login") or login)
        display_name = str(users[0].get("display_name") or display_name)

    key_url = f"{HELIX_STREAM_KEY_URL}?{urllib.parse.urlencode({'broadcaster_id': broadcaster_id})}"
    key_doc = _read_json(urllib.request.Request(key_url, headers=headers, method="GET"))
    entries = key_doc.get("data") or []
    stream_key = str(entries[0].get("stream_key") or "") if entries and isinstance(entries[0], dict) else ""
    if not stream_key:
        raise RuntimeError("Twitch Helix /streams/key returned no stream_key.")

    updated = TwitchAuth(
        auth_mode="oauth",
        client_id=auth.client_id,
        access_token=access_token,
        refresh_token=refresh_token,
        expires_at=expires_at,
        broadcaster_id=broadcaster_id,
        login=login,
        display_name=display_name,
        stream_key=stream_key,
    )
    save_twitch_auth(root, updated)
    return updated


class SingleInstanceLock:
    """Windows named mutex preventing two Twitch broadcaster daemons from colliding."""

    def __init__(self, name: str | None = None) -> None:
        self.name = MUTEX_NAME if name is None else name
        self._handle = None
        if live_frames._k32 is None:
            return
        handle = live_frames._k32.CreateMutexW(None, False, self.name)
        err = ctypes.get_last_error()
        if not handle or err == _ERROR_ALREADY_EXISTS:
            if handle:
                live_frames._k32.CloseHandle(handle)
            raise RuntimeError("Another Twitch broadcaster daemon is already running.")
        self._handle = handle

    def close(self) -> None:
        if self._handle and live_frames._k32 is not None:
            live_frames._k32.CloseHandle(self._handle)
            self._handle = None

    def __enter__(self) -> SingleInstanceLock:
        return self

    def __exit__(self, *_exc: object) -> None:
        self.close()


class SharedFrameTap:
    """Lock-free reader over `Local\\vibqa_live_<pid>`.

    Deliberately does NOT acquire `Local\\vibqa_live_<pid>_reader`, so WebUI live video continues
    working at the same time. On close it never zeroes `WANT_UNTIL`, allowing any coexisting reader
    to continue uninterrupted.
    """

    def __init__(self, pid: int) -> None:
        self.pid = int(pid)
        self._ctl = 0
        self._data = 0
        self._gen = 0
        self._slots = 0
        self._stride = 0
        self._process = None
        self._bufs = [
            np.zeros((0, 0, 4), dtype=np.uint8),
            np.zeros((0, 0, 4), dtype=np.uint8),
        ]
        self._buf_idx = 0
        self.qpc_freq = 0
        k32 = live_frames._k32
        if k32 is None:
            raise SourceUnavailable("Live video needs Windows.")
        self._ctl = live_frames._view(
            live_frames._name(self.pid), _FILE_MAP_READ | _FILE_MAP_WRITE, CONTROL_SIZE
        )
        if not self._ctl:
            raise SourceUnavailable(f"Game PID {self.pid} does not expose live video.")
        magic, version = struct.unpack("<II", ctypes.string_at(self._ctl, 8))
        if magic != MAGIC or version != VERSION:
            self.close()
            raise SourceUnavailable("Game live video shared memory has an incompatible format.")
        self._process = k32.OpenProcess(_SYNCHRONIZE, False, self.pid)
        self.qpc_freq = self._read(16, ctypes.c_int64)
        if self.qpc_freq <= 0:
            self.close()
            raise SourceUnavailable("Game live video control page reports invalid QPC frequency.")

    def _read(self, offset: int, kind: type) -> int:
        return kind.from_address(self._ctl + offset).value

    def _write(self, offset: int, kind: type, value: int) -> None:
        kind.from_address(self._ctl + offset).value = value

    def running(self) -> bool:
        k32 = live_frames._k32
        if self._process and k32 is not None:
            return k32.WaitForSingleObject(self._process, 0) != 0
        return probe_process(self.pid)[0] == "alive"

    def failed(self) -> bool:
        return bool(self._ctl and self._read(112, ctypes.c_int32))

    def refresh_request(self, target_fps: int, canvas_height: int, seconds: float = 1.5) -> None:
        """Keep capture alive without ever lowering another reader's fps or height request."""
        if not self._ctl:
            return
        now = qpc()
        cur_until = self._read(WANT_UNTIL, ctypes.c_int64)
        cur_fps = self._read(WANT_FPS, ctypes.c_int32)
        cur_h = self._read(WANT_MAX_HEIGHT, ctypes.c_int32)
        desired_h = max(0, int(canvas_height))
        if cur_until > now:
            # 0 means every present / full game resolution in live_video.inl.
            want_fps = 0 if cur_fps == 0 else max(cur_fps, int(target_fps))
            if cur_h == 0 or desired_h == 0:
                want_h = 0
            else:
                want_h = max(cur_h, desired_h)
            want_until = max(cur_until, now + int(seconds * self.qpc_freq))
        else:
            want_fps = int(target_fps)
            want_h = desired_h
            want_until = now + int(seconds * self.qpc_freq)
        self._write(WANT_FPS, ctypes.c_int32, want_fps)
        self._write(WANT_MAX_HEIGHT, ctypes.c_int32, want_h)
        self._write(WANT_UNTIL, ctypes.c_int64, want_until)

    def read_frame_bgra(self, after_seq: int) -> tuple[int, np.ndarray] | None:
        """Copy newest frame past `after_seq` into a double-buffered BGRA array with torn-frame check."""
        if not self._ctl:
            return None
        gen = self._read(DATA_GEN, ctypes.c_int32)
        if not gen:
            return None
        if gen != self._gen:
            slots = self._read(SLOT_COUNT, ctypes.c_int32)
            stride = self._read(SLOT_STRIDE, ctypes.c_int64)
            if slots <= 0 or stride <= PIXEL_OFFSET:
                return None
            data = live_frames._view(live_frames._name(self.pid, f"_{gen}"), _FILE_MAP_READ, 0)
            if not data:
                return None
            if self._data:
                live_frames._k32.UnmapViewOfFile(self._data)
            self._data, self._gen, self._slots, self._stride = data, gen, slots, stride
        seq = self._read(PUBLISHED, ctypes.c_int64)
        if seq <= after_seq:
            return None
        slot = self._data + (seq - 1) % self._slots * self._stride
        got, stamp, presents, width, height, stride, fmt = struct.unpack("<3q4I", ctypes.string_at(slot, 40))
        if got != seq or not width or not height or height * stride + PIXEL_OFFSET > self._stride:
            return None
        if fmt not in BGRA_FORMATS and fmt not in RGBA_FORMATS:
            return None
        frame = Frame(seq, stamp, presents, width, height, stride, fmt, slot + PIXEL_OFFSET)
        buf = self._bufs[self._buf_idx]
        if buf.shape != (height, width, 4):
            buf = np.empty((height, width, 4), dtype=np.uint8)
            self._bufs[self._buf_idx] = buf
        row_bytes = width * 4
        if stride == row_bytes:
            ctypes.memmove(buf.ctypes.data, frame.address, row_bytes * height)
        else:
            for y in range(height):
                ctypes.memmove(
                    buf.ctypes.data + y * row_bytes,
                    frame.address + y * stride,
                    row_bytes,
                )
        # Torn-frame verification: ensure the shim did not recycle this slot mid-copy.
        if ctypes.c_int64.from_address(slot).value != seq:
            return None
        if fmt in RGBA_FORMATS:
            r = buf[:, :, 0].copy()
            buf[:, :, 0] = buf[:, :, 2]
            buf[:, :, 2] = r
        self._buf_idx ^= 1
        return seq, buf

    def read_frame(self, after_seq: int) -> tuple[int, np.ndarray] | None:
        """Copy newest frame past `after_seq` as contiguous RGB24 with torn-frame verification."""
        got = self.read_frame_bgra(after_seq)
        if got is None:
            return None
        seq, bgra = got
        return seq, np.ascontiguousarray(bgra[:, :, 2::-1])

    def close(self) -> None:
        k32 = live_frames._k32
        if self._ctl and k32 is not None:
            k32.UnmapViewOfFile(self._ctl)
        if self._data and k32 is not None:
            k32.UnmapViewOfFile(self._data)
        if self._process and k32 is not None:
            k32.CloseHandle(self._process)
        self._ctl = self._data = 0
        self._process = None


class SharedSoundTap:
    """Thin wrapper around `SoundFeed(SoundSource(pid))` that leaves other listeners running on close."""

    def __init__(self, pid: int) -> None:
        self.source = SoundSource(int(pid))
        self.feed = SoundFeed(self.source)

    def refresh_request(self, seconds: float = 1.5) -> None:
        self.source.request(seconds=seconds)

    def poll(self, now_qpc: int) -> np.ndarray | None:
        got = self.feed.poll(now_qpc)
        return got[0] if got is not None else None

    def close(self) -> None:
        # Never zero SOUND_WANT_UNTIL: a WebUI viewer may be listening concurrently.
        self.source.close()


class AudioBuffer:
    """Gapless 48 kHz stereo int16 accumulator with soft fade-in/fade-out around silence."""

    def __init__(self, max_buffer_samples: int = SOUND_RATE // 2) -> None:
        self._buf = np.zeros((0, 2), dtype=np.int16)
        self._max_buffer = max(AAC_FRAME_SAMPLES * 4, int(max_buffer_samples))
        self._in_silence = True
        self._last_sample = np.zeros((1, 2), dtype=np.float32)

    def push(self, pcm: np.ndarray | None) -> None:
        if pcm is None or len(pcm) == 0:
            return
        chunk = np.asarray(pcm, dtype=np.int16).reshape(-1, 2)
        self._buf = np.concatenate([self._buf, chunk]) if len(self._buf) else chunk.copy()
        if len(self._buf) > self._max_buffer:
            self._buf = self._buf[-self._max_buffer :]

    def reset_source(self) -> None:
        # Preserve queued smoothed tail so a PID rollover fades out instead of clicking.
        pass

    def pop_block(self, count: int = AAC_FRAME_SAMPLES) -> tuple[np.ndarray, bool]:
        """Return `(pcm[count, 2], had_game_audio)`."""
        avail = len(self._buf)
        if avail >= count:
            out = self._buf[:count].copy()
            self._buf = self._buf[count:]
            if self._in_silence:
                n = min(FADE_SAMPLES, count)
                ramp = np.linspace(0.0, 1.0, n, dtype=np.float32)[:, None]
                out[:n] = np.round(out[:n].astype(np.float32) * ramp).astype(np.int16)
                self._in_silence = False
            self._last_sample = out[-1:].astype(np.float32)
            return out, True

        out = np.zeros((count, 2), dtype=np.int16)
        if avail > 0:
            tail = self._buf.astype(np.float32)
            fade = np.linspace(1.0, 0.0, avail, dtype=np.float32)[:, None]
            out[:avail] = np.round(tail * fade).astype(np.int16)
            self._buf = np.zeros((0, 2), dtype=np.int16)
            self._in_silence = True
            self._last_sample = np.zeros((1, 2), dtype=np.float32)
            return out, True

        if not self._in_silence:
            n = min(FADE_SAMPLES, count)
            ramp = np.linspace(1.0, 0.0, n, dtype=np.float32)[:, None]
            out[:n] = np.round(self._last_sample * ramp).astype(np.int16)
            self._in_silence = True
            self._last_sample = np.zeros((1, 2), dtype=np.float32)
        return out, False


class StreamOutput:
    """PyAV continuous H.264 + 48 kHz stereo AAC muxer with async RTMP(S) writer thread."""

    def __init__(
        self,
        target: str | Path,
        *,
        canvas_width: int,
        canvas_height: int,
        fps: int,
        bitrate_kbps: int,
        audio_bitrate_kbps: int,
        encoder_pref: str = "auto",
    ) -> None:
        self.width = canvas_width & ~1
        self.height = canvas_height & ~1
        self.fps = int(fps)
        self.bitrate = int(bitrate_kbps) * 1000
        self.audio_bitrate = int(audio_bitrate_kbps) * 1000
        target_str = str(target)
        is_rtmp = target_str.lower().startswith(("rtmp://", "rtmps://"))
        if is_rtmp:
            fmt = "flv"
            options: dict[str, str] = {
                "flvflags": "no_duration_filesize",
                "rw_timeout": str(RTMP_RW_TIMEOUT_US),
            }
        else:
            ext = Path(target_str).suffix.lower()
            if ext == ".flv":
                fmt = "flv"
                options = {"flvflags": "no_duration_filesize"}
            else:
                fmt = "mp4"
                options = {"movflags": "+faststart"}
        self._container = av.open(target_str, mode="w", format=fmt, options=options)
        try:
            self.encoder_name, self._pix_fmt, self._v_pts_offset, self._v_stream = (
                self._open_video_stream(encoder_pref, fmt)
            )
            self._a_stream = self._container.add_stream("aac", rate=SOUND_RATE, layout="stereo")
            self._a_stream.codec_context.bit_rate = self.audio_bitrate
            self._a_stream.codec_context.time_base = Fraction(1, SOUND_RATE)
            # Open real NVENC/x264 + AAC codecs and write mux header before starting stream clock.
            self._container.start_encoding()
        except Exception:
            self._container.close()
            raise
        self._v_tb = Fraction(1, self.fps)
        self._a_tb = Fraction(1, SOUND_RATE)
        self._closed = False
        self._last_v_dts: int | None = None
        self._last_a_dts: int | None = None
        self._gop = self.fps * 2
        self._next_key_pts = 0

        # Reusable BGRA canvas AVFrame + capped-thread libswscale filter graphs (avoids 16-thread thrash).
        self._canvas_frame = av.VideoFrame(self.width, self.height, "bgra")
        plane = self._canvas_frame.planes[0]
        self.canvas_bgra = np.frombuffer(plane, dtype=np.uint8).reshape(
            self.height, plane.line_size // 4, 4
        )[:, : self.width, :]
        self._csc_bgra = self._build_csc_graph("bgra", self._pix_fmt)
        self._csc_rgb: tuple[Any, Any, Any] | None = None
        self._csc_pts = 0

        # Fused single-pass BGRA->NV12 ring for sidebar/clean layouts (avoids 2-pass resize+CSC).
        self._nv12_ring: list[dict[str, Any]] = []
        self._nv12_idx = 0
        self._fused_nv12_key: tuple[int, int, str, int, int] | None = None
        self._fused_nv12_graph: tuple[Any, Any, Any] | None = None
        self._fused_nv12_pts = 0
        self._side_nv12_key: Any = None
        self._side_nv12_planes: tuple[np.ndarray, np.ndarray] | None = None
        self._side_nv12_graph_key: tuple[int, int] | None = None
        self._side_nv12_graph: tuple[Any, Any, Any] | None = None
        if self._pix_fmt == "nv12":
            for _ in range(4):
                vf = av.VideoFrame(self.width, self.height, "nv12")
                py_p, puv_p = vf.planes[0], vf.planes[1]
                y_v = np.frombuffer(py_p, dtype=np.uint8).reshape(self.height, py_p.line_size)[
                    :, : self.width
                ]
                uv_v = np.frombuffer(puv_p, dtype=np.uint8).reshape(
                    self.height // 2, puv_p.line_size
                )[:, : self.width]
                self._nv12_ring.append(
                    {"frame": vf, "y": y_v, "uv": uv_v, "overlay_gen": -1, "letterbox_key": None}
                )

        # Dedicated async mux thread so WAN RTMPS jitter never blocks frame pacing/encode.
        self._mux_high_water = max(30, self.fps * 3)
        self._mux_queue: queue.Queue[tuple[bool, av.Packet] | None] = queue.Queue(
            maxsize=max(160, self.fps * 4 + 250)
        )
        self._mux_lock = threading.Lock()
        self._queued_video = 0
        self._dropping_until_key = False
        self.network_dropped_frames = 0
        self._mux_error: Exception | None = None
        self._bw_samples: deque[tuple[float, int]] = deque()
        self._bw_bytes = 0
        self._mux_thread = threading.Thread(
            target=self._mux_worker, name="twitch-mux", daemon=True
        )
        self._mux_thread.start()

    def _build_csc_graph(self, in_fmt: str, out_fmt: str) -> tuple[Any, Any, Any]:
        graph = av.filter.Graph()
        src = graph.add_buffer(
            width=self.width,
            height=self.height,
            format=in_fmt,
            time_base=Fraction(1, self.fps),
        )
        sc = graph.add("scale", f"w={self.width}:h={self.height}:threads={CSC_THREADS}")
        fmt = graph.add("format", out_fmt)
        sink = graph.add("buffersink")
        src.link_to(sc)
        sc.link_to(fmt)
        fmt.link_to(sink)
        graph.configure()
        return graph, src, sink

    def _open_video_stream(self, encoder_pref: str, fmt: str) -> tuple[str, str, int, Any]:
        maxrate = str(self.bitrate)
        bufsize = str(self.bitrate)
        candidates: list[tuple[str, str, int, dict[str, str]]] = [
            (
                "h264_nvenc",
                "nv12",
                2,
                {
                    "preset": "p4",
                    "tune": "ll",
                    "rc": "cbr",
                    "profile": "high",
                    "multipass": "disabled",
                    "forced-idr": "1",
                    "strict_gop": "1",
                    "no-scenecut": "1",
                    "spatial-aq": "1",
                    "maxrate": maxrate,
                    "bufsize": bufsize,
                },
            ),
            (
                "libx264",
                "yuv420p",
                0,
                {
                    "preset": "veryfast",
                    "tune": "zerolatency",
                    "profile": "high",
                    "forced-idr": "1",
                    "maxrate": maxrate,
                    "bufsize": bufsize,
                    "x264-params": "nal-hrd=cbr:scenecut=0",
                },
            ),
        ]
        if encoder_pref in ("h264_nvenc", "libx264"):
            candidates = [c for c in candidates if c[0] == encoder_pref]

        errors: list[str] = []
        for name, pix_fmt, max_bf, opts in candidates:
            # Verify encoder can open cleanly before attaching to container.
            probe = av.CodecContext.create(name, "w")
            probe.width, probe.height, probe.pix_fmt = self.width, self.height, pix_fmt
            probe.time_base = Fraction(1, self.fps)
            probe.framerate = Fraction(self.fps, 1)
            probe.gop_size = self.fps * 2
            probe.max_b_frames = max_bf
            probe.bit_rate = self.bitrate
            if name == "libx264":
                probe.thread_count = min(6, os.cpu_count() or 4)
            probe.options = dict(opts)
            if fmt in ("mp4", "flv"):
                probe.flags |= Flags.global_header
            try:
                probe.open()
            except av.error.FFmpegError as exc:
                errors.append(f"{name}: {exc}")
                continue
            del probe

            stream = self._container.add_stream(name, rate=self.fps)
            stream.time_base = Fraction(1, self.fps)
            ctx = stream.codec_context
            ctx.width = self.width
            ctx.height = self.height
            ctx.pix_fmt = pix_fmt
            ctx.framerate = Fraction(self.fps, 1)
            ctx.gop_size = self.fps * 2
            ctx.max_b_frames = max_bf
            ctx.bit_rate = self.bitrate
            if name == "libx264":
                ctx.thread_count = min(6, os.cpu_count() or 4)
            ctx.options = dict(opts)
            if fmt in ("mp4", "flv"):
                ctx.flags |= Flags.global_header
            return name, pix_fmt, max_bf, stream
        raise RuntimeError("No usable H.264 encoder: " + "; ".join(errors))

    def _mux_worker(self) -> None:
        while True:
            item = self._mux_queue.get()
            if item is None:
                return
            is_video, packet = item
            if is_video:
                with self._mux_lock:
                    self._queued_video = max(0, self._queued_video - 1)
            if self._mux_error is not None:
                continue
            try:
                if is_video:
                    packet.stream = self._v_stream
                    if packet.dts is not None:
                        if self._last_v_dts is not None and packet.dts <= self._last_v_dts:
                            packet.dts = self._last_v_dts + 1
                        self._last_v_dts = packet.dts
                    if packet.pts is not None and packet.dts is not None and packet.pts < packet.dts:
                        packet.pts = packet.dts
                else:
                    packet.stream = self._a_stream
                    if packet.dts is not None:
                        if self._last_a_dts is not None and packet.dts <= self._last_a_dts:
                            packet.dts = self._last_a_dts + 1
                        self._last_a_dts = packet.dts
                    if packet.pts is not None and packet.dts is not None and packet.pts < packet.dts:
                        packet.pts = packet.dts
                pkt_size = int(packet.size or 0)
                self._container.mux(packet)
                if pkt_size > 0:
                    now = time.monotonic()
                    with self._mux_lock:
                        self._bw_samples.append((now, pkt_size))
                        self._bw_bytes += pkt_size
                        cutoff = now - 5.0
                        while self._bw_samples and self._bw_samples[0][0] < cutoff:
                            _, old_sz = self._bw_samples.popleft()
                            self._bw_bytes -= old_sz
            except Exception as exc:
                self._mux_error = exc

    def _check_mux_error(self) -> None:
        err = self._mux_error
        if err is not None:
            raise err

    @property
    def mux_queue_depth(self) -> int:
        return self._mux_queue.qsize()

    @property
    def actual_kbps(self) -> float:
        now = time.monotonic()
        with self._mux_lock:
            cutoff = now - 5.0
            while self._bw_samples and self._bw_samples[0][0] < cutoff:
                _, old_sz = self._bw_samples.popleft()
                self._bw_bytes -= old_sz
            if len(self._bw_samples) < 2:
                return 0.0
            span = max(0.25, now - self._bw_samples[0][0])
            return round((self._bw_bytes * 8.0) / span / 1000.0, 1)

    def _enqueue_video_packets(self, packets: Iterable[av.Packet]) -> None:
        for packet in packets:
            self._check_mux_error()
            is_key = bool(packet.is_keyframe)
            with self._mux_lock:
                if self._dropping_until_key:
                    if is_key and self._queued_video < self._mux_high_water // 2:
                        self._dropping_until_key = False
                    else:
                        self.network_dropped_frames += 1
                        continue
                elif self._queued_video >= self._mux_high_water and not is_key:
                    self._dropping_until_key = True
                    self.network_dropped_frames += 1
                    continue
                try:
                    self._mux_queue.put_nowait((True, packet))
                    self._queued_video += 1
                except queue.Full:
                    self._dropping_until_key = True
                    self.network_dropped_frames += 1

    def _enqueue_audio_packets(self, packets: Iterable[av.Packet]) -> None:
        for packet in packets:
            self._check_mux_error()
            try:
                self._mux_queue.put((False, packet), timeout=1.0)
            except queue.Full:
                self._check_mux_error()

    def convert_canvas_bgra(self) -> av.VideoFrame:
        """Convert the reusable `canvas_bgra` buffer into an encoder-ready `nv12`/`yuv420p` frame."""
        _, src, sink = self._csc_bgra
        self._canvas_frame.pts = self._csc_pts
        self._csc_pts += 1
        src.push(self._canvas_frame)
        return sink.pull()

    def _sidebar_to_nv12(
        self, sidebar_bgra: np.ndarray, overlay_gen: int
    ) -> tuple[np.ndarray, np.ndarray]:
        if self._side_nv12_key == overlay_gen and self._side_nv12_planes is not None:
            return self._side_nv12_planes
        sh, sw = sidebar_bgra.shape[:2]
        gkey = (sw, sh)
        if self._side_nv12_graph_key != gkey or self._side_nv12_graph is None:
            g = av.filter.Graph()
            src = g.add_buffer(width=sw, height=sh, format="bgra", time_base=Fraction(1, self.fps))
            sc = g.add("scale", f"w={sw}:h={sh}:threads={CSC_THREADS}")
            fmt = g.add("format", "nv12")
            sink = g.add("buffersink")
            src.link_to(sc)
            sc.link_to(fmt)
            fmt.link_to(sink)
            g.configure()
            self._side_nv12_graph_key = gkey
            self._side_nv12_graph = (g, src, sink)
        _, src, sink = self._side_nv12_graph
        arr = np.ascontiguousarray(sidebar_bgra, dtype=np.uint8)
        f = av.VideoFrame.from_numpy_buffer(arr, format="bgra")
        f.pts = self._fused_nv12_pts
        self._fused_nv12_pts += 1
        src.push(f)
        out = sink.pull()
        oy, ouv = out.planes[0], out.planes[1]
        y_arr = np.ascontiguousarray(
            np.frombuffer(oy, dtype=np.uint8).reshape(sh, oy.line_size)[:, :sw]
        )
        uv_arr = np.ascontiguousarray(
            np.frombuffer(ouv, dtype=np.uint8).reshape(sh // 2, ouv.line_size)[:, :sw]
        )
        self._side_nv12_key = overlay_gen
        self._side_nv12_planes = (y_arr, uv_arr)
        return y_arr, uv_arr

    def compose_fused_nv12(
        self,
        game_pixels: np.ndarray,
        target_w: int,
        *,
        sidebar_bgra: np.ndarray | None = None,
        overlay_gen: int = -1,
    ) -> av.VideoFrame | None:
        """Single-pass scale + BGRA/RGB -> NV12 directly into a ringed NV12 canvas frame."""
        if not self._nv12_ring:
            return None
        sh, sw = game_pixels.shape[:2]
        in_fmt = "bgra" if game_pixels.shape[2] == 4 else "rgb24"
        scale = min(target_w / max(1, sw), self.height / max(1, sh))
        nw = max(2, min(target_w, round(sw * scale) & ~1))
        nh = max(2, min(self.height, round(sh * scale) & ~1))
        fkey = (sw, sh, in_fmt, nw, nh)
        if self._fused_nv12_key != fkey or self._fused_nv12_graph is None:
            g = av.filter.Graph()
            src = g.add_buffer(width=sw, height=sh, format=in_fmt, time_base=Fraction(1, self.fps))
            sc = g.add("scale", f"w={nw}:h={nh}:flags=bilinear:threads={CSC_THREADS}")
            fmt = g.add("format", "nv12")
            sink = g.add("buffersink")
            src.link_to(sc)
            sc.link_to(fmt)
            fmt.link_to(sink)
            g.configure()
            self._fused_nv12_key = fkey
            self._fused_nv12_graph = (g, src, sink)

        _, src, sink = self._fused_nv12_graph
        in_arr = np.ascontiguousarray(
            game_pixels if in_fmt == "bgra" else game_pixels[:, :, :3], dtype=np.uint8
        )
        vf_in = av.VideoFrame.from_numpy_buffer(in_arr, format=in_fmt)
        vf_in.pts = self._fused_nv12_pts
        self._fused_nv12_pts += 1
        src.push(vf_in)
        scaled = sink.pull()

        slot = self._nv12_ring[self._nv12_idx]
        self._nv12_idx = (self._nv12_idx + 1) & 3
        y_dst, uv_dst = slot["y"], slot["uv"]

        ox = ((target_w - nw) // 2) & ~1
        oy = ((self.height - nh) // 2) & ~1
        lb_key = (target_w, ox, oy, nw, nh)
        if slot["letterbox_key"] != lb_key:
            if oy > 0 or ox > 0 or nw < target_w or nh < self.height:
                y_dst[:, :target_w] = _BG_GAME_Y
                uv_dst[:, 0:target_w:2] = _BG_GAME_U
                uv_dst[:, 1:target_w:2] = _BG_GAME_V
            slot["letterbox_key"] = lb_key

        py_s, puv_s = scaled.planes[0], scaled.planes[1]
        y_src = np.frombuffer(py_s, dtype=np.uint8).reshape(nh, py_s.line_size)[:, :nw]
        uv_src = np.frombuffer(puv_s, dtype=np.uint8).reshape(nh // 2, puv_s.line_size)[:, :nw]
        np.copyto(y_dst[oy : oy + nh, ox : ox + nw], y_src)
        np.copyto(uv_dst[oy // 2 : (oy + nh) // 2, ox : ox + nw], uv_src)

        if sidebar_bgra is not None and slot["overlay_gen"] != overlay_gen:
            sy, suv = self._sidebar_to_nv12(sidebar_bgra, overlay_gen)
            np.copyto(y_dst[:, target_w:], sy)
            np.copyto(uv_dst[:, target_w:], suv)
            slot["overlay_gen"] = overlay_gen
        return slot["frame"]

    def encode_video_frame(
        self, frame: av.VideoFrame, frame_idx: int, *, force_key: bool | None = None
    ) -> None:
        """Encode a pre-converted `nv12`/`yuv420p` frame with guaranteed 2.0s keyframe cadence."""
        if self._closed:
            return
        self._check_mux_error()
        if force_key is None:
            is_key = frame_idx >= self._next_key_pts
        else:
            is_key = bool(force_key)
        if is_key:
            self._next_key_pts = frame_idx + self._gop
        frame.pts = int(frame_idx) + self._v_pts_offset
        frame.time_base = self._v_tb
        frame.pict_type = PictureType.I if is_key else PictureType.NONE
        self._enqueue_video_packets(self._v_stream.encode(frame))

    def write_video(self, rgb: np.ndarray, frame_idx: int) -> None:
        """Backward-compatible RGB24 video write path."""
        if self._closed:
            return
        self._check_mux_error()
        if self._csc_rgb is None:
            self._csc_rgb = self._build_csc_graph("rgb24", self._pix_fmt)
        _, src, sink = self._csc_rgb
        source = av.VideoFrame.from_numpy_buffer(np.ascontiguousarray(rgb, dtype=np.uint8), format="rgb24")
        source.pts = self._csc_pts
        self._csc_pts += 1
        src.push(source)
        frame = sink.pull()
        self.encode_video_frame(frame, frame_idx)

    def write_audio(self, pcm: np.ndarray, sample_pts: int) -> None:
        if self._closed:
            return
        self._check_mux_error()
        planes = np.ascontiguousarray(pcm.T.astype(np.float32) / 32768.0)
        frame = av.AudioFrame.from_ndarray(planes, format="fltp", layout="stereo")
        frame.sample_rate = SOUND_RATE
        frame.pts = int(sample_pts)
        frame.time_base = self._a_tb
        self._enqueue_audio_packets(self._a_stream.encode(frame))

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            if self._mux_error is None:
                try:
                    for pkt in self._v_stream.encode(None):
                        self._mux_queue.put((True, pkt), timeout=2.0)
                    for pkt in self._a_stream.encode(None):
                        self._mux_queue.put((False, pkt), timeout=2.0)
                except (queue.Full, Exception):
                    pass
            try:
                self._mux_queue.put(None, timeout=2.0)
            except queue.Full:
                pass
            self._mux_thread.join(timeout=10.0)
        finally:
            self._container.close()


def _tail_last_json(path: Path, max_bytes: int = 65_536) -> dict[str, Any]:
    try:
        with path.open("rb") as fh:
            fh.seek(0, os.SEEK_END)
            size = fh.tell()
            start = max(0, size - max_bytes)
            fh.seek(start)
            chunk = fh.read()
    except OSError:
        return {}
    lines = chunk.decode("utf-8", errors="replace").splitlines()
    if start > 0 and lines:
        lines = lines[1:]
    for line in reversed(lines):
        if not line.strip():
            continue
        try:
            obj = json.loads(line)
        except ValueError:
            continue
        if isinstance(obj, dict):
            return obj
    return {}


def discover_career_target(root: Path, career: str) -> tuple[int | None, Path | None]:
    """Return `(alive_game_pid, latest_session_dir)` for a career in O(1) steady state."""
    if not career:
        return None, None
    sessions_dir = root / "ai_sessions"
    career_dir = sessions_dir / "_careers" / career

    pid: int | None = None
    hint_sids: list[str] = []

    game_json = career_dir / "game.json"
    if game_json.is_file():
        try:
            doc = json.loads(game_json.read_text(encoding="utf-8"))
            if isinstance(doc, dict):
                cand = doc.get("pid")
                if isinstance(cand, int) and cand > 0 and probe_process(cand)[0] == "alive":
                    pid = cand
                sess_list = doc.get("sessions")
                if isinstance(sess_list, list) and sess_list:
                    last_s = sess_list[-1]
                    if isinstance(last_s, str) and last_s:
                        hint_sids.append(last_s)
                sid_field = doc.get("session_id")
                if isinstance(sid_field, str) and sid_field:
                    hint_sids.append(sid_field)
        except (OSError, ValueError):
            pass

    career_jsonl = career_dir / "career.jsonl"
    if career_jsonl.is_file():
        c_doc = _tail_last_json(career_jsonl)
        c_sessions = c_doc.get("sessions")
        if isinstance(c_sessions, list) and c_sessions:
            last_row = c_sessions[-1]
            if isinstance(last_row, dict):
                sid = last_row.get("session") or last_row.get("session_id")
                if isinstance(sid, str) and sid:
                    hint_sids.insert(0, sid)

    latest_dir: Path | None = None
    best_mtime = -1.0
    for sid in hint_sids:
        cand_dir = sessions_dir / sid
        if not cand_dir.is_dir():
            continue
        st_path = cand_dir / "status.json"
        try:
            mt = st_path.stat().st_mtime if st_path.is_file() else cand_dir.stat().st_mtime
        except OSError:
            continue
        if mt > best_mtime:
            best_mtime = mt
            latest_dir = cand_dir

    # Only scan ai_sessions/ when no hint resolved or a new session directory was created.
    if sessions_dir.is_dir():
        try:
            dir_mtime_ns = sessions_dir.stat().st_mtime_ns
        except OSError:
            dir_mtime_ns = -1
        cache_key = (str(sessions_dir), career)
        cached = _DISCOVERY_DIR_CACHE.get(cache_key)
        if cached is not None and cached[0] == dir_mtime_ns:
            c_dir = cached[1]
            if c_dir is not None and c_dir.is_dir():
                st_path = c_dir / "status.json"
                try:
                    mt = st_path.stat().st_mtime if st_path.is_file() else c_dir.stat().st_mtime
                except OSError:
                    mt = -1.0
                if mt > best_mtime:
                    best_mtime = mt
                    latest_dir = c_dir
        else:
            prefix = f"{career}_"
            scanned_dir: Path | None = None
            scanned_mtime = -1.0
            try:
                with os.scandir(sessions_dir) as it:
                    for entry in it:
                        if not entry.is_dir() or not entry.name.startswith(prefix):
                            continue
                        if entry.name.startswith("_"):
                            continue
                        st_path = Path(entry.path) / "status.json"
                        try:
                            mt = st_path.stat().st_mtime if st_path.is_file() else entry.stat().st_mtime
                        except OSError:
                            continue
                        if mt > scanned_mtime:
                            scanned_mtime = mt
                            scanned_dir = Path(entry.path)
            except OSError:
                pass
            _DISCOVERY_DIR_CACHE[cache_key] = (dir_mtime_ns, scanned_dir)
            if scanned_dir is not None and scanned_mtime > best_mtime:
                latest_dir = scanned_dir

    if pid is None and latest_dir is not None:
        st_path = latest_dir / "status.json"
        if st_path.is_file():
            try:
                doc = json.loads(st_path.read_text(encoding="utf-8"))
                cand = doc.get("game_pid")
                if isinstance(cand, int) and cand > 0 and probe_process(cand)[0] == "alive":
                    pid = cand
            except (OSError, ValueError):
                pass
    return pid, latest_dir


def _build_rtmp_url(ingest_url: str, stream_key: str) -> str:
    return f"{ingest_url.rstrip('/')}/{stream_key.lstrip('/')}"


def _write_state(
    root: Path,
    *,
    pid: int,
    pid_started: Any,
    state: str,
    career: str,
    session_id: str,
    character_name: str,
    game_pid: int | None,
    started_at: str,
    uptime_s: float,
    frames_sent: int,
    dropped_frames: int,
    encoder: str,
    canvas_width: int,
    canvas_height: int,
    fps: int,
    bitrate_kbps: int,
    sound_active: bool,
    holding_slate: bool,
    last_error: str,
    encode_dropped_frames: int = 0,
    network_dropped_frames: int = 0,
    actual_fps: float = 0.0,
    actual_kbps: float = 0.0,
    frame_ms_p50: float = 0.0,
    frame_ms_p95: float = 0.0,
    mux_queue_depth: int = 0,
    source_width: int | None = None,
    source_height: int | None = None,
) -> None:
    _atomic_write_json(
        state_path(root),
        {
            "pid": pid,
            "pid_started": pid_started,
            "state": state,
            "career": career,
            "session_id": session_id,
            "character_name": character_name,
            "game_pid": game_pid,
            "started_at": started_at,
            "uptime_s": round(uptime_s, 1),
            "frames_sent": frames_sent,
            "dropped_frames": dropped_frames,
            "encode_dropped_frames": encode_dropped_frames,
            "network_dropped_frames": network_dropped_frames,
            "actual_fps": round(actual_fps, 1),
            "actual_kbps": round(actual_kbps, 1),
            "frame_ms_p50": round(frame_ms_p50, 2),
            "frame_ms_p95": round(frame_ms_p95, 2),
            "mux_queue_depth": mux_queue_depth,
            "source_width": source_width,
            "source_height": source_height,
            "encoder": encoder,
            "canvas_width": canvas_width,
            "canvas_height": canvas_height,
            "fps": fps,
            "bitrate_kbps": bitrate_kbps,
            "sound_active": sound_active,
            "holding_slate": holding_slate,
            "last_error": last_error,
            "updated_at": _now_iso(),
        },
        secret=False,
    )


def _sleep_interruptible(
    seconds: float,
    stop_event: threading.Event,
    sentinel: Path,
) -> bool:
    """Sleep up to `seconds`; return True if stop was requested."""
    deadline = time.monotonic() + max(0.0, seconds)
    while True:
        if stop_event.is_set() or sentinel.exists():
            return True
        rem = deadline - time.monotonic()
        if rem <= 0:
            return False
        time.sleep(min(0.1, rem))


@dataclass(frozen=True, slots=True)
class _ControlSnapshot:
    gen: int
    career: str
    overlay_enabled: bool
    overlay_layout: str
    want_pid: int | None
    session_dir: Path | None
    session_id: str
    character_name: str
    snap: OverlaySnapshot
    sidebar_bgra: np.ndarray | None
    hud_premul: tuple[np.ndarray, np.ndarray, int, int] | None
    cold_slate_bgra: np.ndarray | None
    trans_badge_premul: tuple[np.ndarray, np.ndarray] | None
    trans_message: str
    trans_subtext: str


class _ControlOverlayWorker:
    """Background thread owning discovery, DecisionFeed polling, Pillow rendering, and state writes."""

    def __init__(
        self,
        root: Path,
        cfg: TwitchSettings,
        *,
        career_override: str | None,
        local_mode: bool,
        discover_fn: Callable[[Path, str], tuple[int | None, Path | None]],
        clock: Callable[[], float],
        telemetry_fn: Callable[[], dict[str, Any]],
        stop_event: threading.Event,
    ) -> None:
        self._root = root
        self._cfg = cfg
        self._career_override = career_override
        self._career = (
            career_override.strip()
            if isinstance(career_override, str) and career_override.strip()
            else cfg.career
        )
        self._local_mode = local_mode
        self._discover_fn = discover_fn
        self._clock = clock
        self._telemetry_fn = telemetry_fn
        self._stop = stop_event
        self._compositor = OverlayCompositor(
            canvas_width=cfg.canvas_width,
            canvas_height=cfg.canvas_height,
            game_width=cfg.game_width,
            game_height=cfg.game_height,
            overlay_enabled=cfg.overlay_enabled,
            overlay_layout=cfg.overlay_layout,
        )
        self._feed = DecisionFeed(root)
        self._gen = 0
        self._last_cfg_at = -1e9
        self._last_discover_at = -1e9
        self._last_state_at = -1e9
        self._want_pid: int | None = None
        self._session_dir: Path | None = None
        self._session_id = ""
        self._character_name = ""
        self._last_render_key: Any = None
        self._sidebar_bgra: np.ndarray | None = None
        self._hud_premul: tuple[np.ndarray, np.ndarray, int, int] | None = None
        self._cold_slate_bgra: np.ndarray | None = None
        self._trans_badge_premul: tuple[np.ndarray, np.ndarray] | None = None
        self._trans_message = "Loading next session..."
        self._trans_subtext = ""
        self.snapshot: _ControlSnapshot = self._step(force=True)
        self._thread = threading.Thread(
            target=self._run, name="twitch-control", daemon=True
        )

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        self._thread.join(timeout=2.0)

    def _step(self, *, force: bool = False) -> _ControlSnapshot:
        now_m = self._clock()
        if force or now_m - self._last_cfg_at >= SETTINGS_POLL_S:
            self._last_cfg_at = now_m
            new_cfg = load_twitch_settings(self._root)
            if self._career_override is None and new_cfg.career != self._career:
                self._career = new_cfg.career
                self._last_discover_at = -1e9
            self._compositor.update_config(
                overlay_enabled=new_cfg.overlay_enabled,
                overlay_layout=new_cfg.overlay_layout,
            )
            self._cfg = TwitchSettings(
                **{
                    **asdict(new_cfg),
                    "career": self._career,
                    "canvas_width": self._cfg.canvas_width,
                    "canvas_height": self._cfg.canvas_height,
                    "fps": self._cfg.fps,
                }
            )

        if force or now_m - self._last_discover_at >= DISCOVERY_POLL_S:
            self._last_discover_at = now_m
            want_pid, found_dir = self._discover_fn(self._root, self._career)
            self._want_pid = want_pid
            self._session_dir = found_dir
            self._session_id = found_dir.name if found_dir else ""

        snap = self._feed.poll(
            self._career,
            self._session_dir,
            force=force,
            now=now_m,
            game_pid=self._want_pid,
        )
        if snap.character_name:
            self._character_name = snap.character_name

        left_w = (
            self._compositor._sidebar_dims()[0]
            if self._compositor.overlay_enabled and self._compositor.overlay_layout == "sidebar"
            else self._compositor.canvas_width
        )
        cold_label = (
            f"Resuming {self._character_name or self._career or 'campaign'} ({self._career})..."
            if self._career
            else "Waiting for active career..."
        )
        cold_sub = "Connecting to live game capture"
        trans_msg = "Loading next session..."
        trans_sub = f"{self._character_name or self._career} — reattaching to game"

        render_key = (
            self._compositor.overlay_enabled,
            self._compositor.overlay_layout,
            snap.display_key(),
            cold_label,
            trans_sub,
        )
        if force or render_key != self._last_render_key:
            self._last_render_key = render_key
            if self._compositor.overlay_enabled and self._compositor.overlay_layout == "sidebar":
                _, self._sidebar_bgra = self._compositor.sidebar_bgra(snap)
                self._hud_premul = None
            elif self._compositor.overlay_enabled:
                _, pm, inv_a, hx, hy = self._compositor.hud_premul_bgra(snap)
                self._hud_premul = (pm, inv_a, hx, hy)
                self._sidebar_bgra = None
            else:
                self._sidebar_bgra = None
                self._hud_premul = None

            self._trans_badge_premul = self._compositor._transition_badge_premul(
                left_w, self._compositor.canvas_height, trans_msg, trans_sub
            )
            self._trans_message = trans_msg
            self._trans_subtext = trans_sub

            # Pre-render cold slate only when no live game PID is attached.
            if self._want_pid is None:
                cold_buf = np.empty(
                    (self._compositor.canvas_height, self._compositor.canvas_width, 4),
                    dtype=np.uint8,
                )
                self._compositor.render_slate_bgra_into(
                    cold_buf,
                    cold_label,
                    subtext=cold_sub,
                    snapshot=snap,
                    last_game_frame=None,
                    sidebar_bgra=self._sidebar_bgra,
                    hud_premul=self._hud_premul,
                )
                self._cold_slate_bgra = cold_buf
            self._gen += 1
        elif self._want_pid is None and self._cold_slate_bgra is None:
            cold_buf = np.empty(
                (self._compositor.canvas_height, self._compositor.canvas_width, 4),
                dtype=np.uint8,
            )
            self._compositor.render_slate_bgra_into(
                cold_buf,
                cold_label,
                subtext=cold_sub,
                snapshot=snap,
                last_game_frame=None,
                sidebar_bgra=self._sidebar_bgra,
                hud_premul=self._hud_premul,
            )
            self._cold_slate_bgra = cold_buf
            self._gen += 1

        return _ControlSnapshot(
            gen=self._gen,
            career=self._career,
            overlay_enabled=self._compositor.overlay_enabled,
            overlay_layout=self._compositor.overlay_layout,
            want_pid=self._want_pid,
            session_dir=self._session_dir,
            session_id=self._session_id,
            character_name=self._character_name,
            snap=snap,
            sidebar_bgra=self._sidebar_bgra,
            hud_premul=self._hud_premul,
            cold_slate_bgra=self._cold_slate_bgra,
            trans_badge_premul=self._trans_badge_premul,
            trans_message=self._trans_message,
            trans_subtext=self._trans_subtext,
        )

    def _run(self) -> None:
        while not self._stop.is_set():
            try:
                self.snapshot = self._step(force=False)
                if not self._local_mode:
                    now_m = self._clock()
                    if now_m - self._last_state_at >= STATE_INTERVAL_S:
                        tel = self._telemetry_fn()
                        if tel.get("state") == "streaming":
                            self._last_state_at = now_m
                            _write_state(self._root, **tel)
            except Exception as exc:
                print(f"twitch control worker warning: {exc}", file=sys.stderr, flush=True)
            self._stop.wait(CONTROL_TICK_S)


def _compose_live_frame_bgra(
    dst_bgra: np.ndarray,
    game_pixels: np.ndarray | None,
    ctrl: _ControlSnapshot,
    *,
    left_w: int,
    scaler: _FrameScaler,
    trans_dim_cache: dict[str, Any],
    fallback_compositor: OverlayCompositor,
) -> bool:
    """Fill `dst_bgra` in-place from game pixels + pre-rendered overlay. Returns `holding_slate`."""
    if game_pixels is not None and ctrl.want_pid is not None:
        if not ctrl.overlay_enabled:
            _fit_bgra_into(game_pixels, dst_bgra, scaler)
        elif ctrl.overlay_layout == "sidebar":
            _fit_bgra_into(game_pixels, dst_bgra[:, :left_w], scaler)
            if ctrl.sidebar_bgra is not None:
                np.copyto(dst_bgra[:, left_w:], ctrl.sidebar_bgra)
        else:
            _fit_bgra_into(game_pixels, dst_bgra, scaler)
            if ctrl.hud_premul is not None:
                pm, inv_a, hx, hy = ctrl.hud_premul
                _blend_premul_bgra(dst_bgra, pm, inv_a, hx, hy)
        return False

    if game_pixels is not None:
        # Transition slate over dimmed last game frame — cache dimmed region + badge across ticks.
        target_w = (
            left_w
            if (ctrl.overlay_enabled and ctrl.overlay_layout == "sidebar")
            else dst_bgra.shape[1]
        )
        dim_key = (
            id(game_pixels),
            game_pixels.shape,
            target_w,
            dst_bgra.shape[0],
            ctrl.trans_message,
            ctrl.trans_subtext,
        )
        if trans_dim_cache.get("key") == dim_key:
            dimmed = trans_dim_cache["region"]
        else:
            dimmed = np.empty((dst_bgra.shape[0], target_w, 4), dtype=np.uint8)
            _fit_bgra_into(game_pixels, dimmed, scaler)
            dimmed[:, :, :3] = (dimmed[:, :, :3].astype(np.uint16) * 82 // 255).astype(np.uint8)
            dimmed[:, :, 3] = 255
            if ctrl.trans_badge_premul is not None:
                pm, inv_a = ctrl.trans_badge_premul
                bx = (target_w - pm.shape[1]) // 2
                by = (dst_bgra.shape[0] - pm.shape[0]) // 2
                _blend_premul_bgra(dimmed, pm, inv_a, bx, by)
            trans_dim_cache["key"] = dim_key
            trans_dim_cache["region"] = dimmed
        np.copyto(dst_bgra[:, :target_w], dimmed)
        if ctrl.overlay_enabled and ctrl.overlay_layout == "sidebar" and ctrl.sidebar_bgra is not None:
            np.copyto(dst_bgra[:, target_w:], ctrl.sidebar_bgra)
        elif ctrl.overlay_enabled and ctrl.hud_premul is not None:
            pm, inv_a, hx, hy = ctrl.hud_premul
            _blend_premul_bgra(dst_bgra, pm, inv_a, hx, hy)
        return True

    if ctrl.cold_slate_bgra is not None:
        np.copyto(dst_bgra, ctrl.cold_slate_bgra)
        return True

    fallback_compositor.update_config(
        overlay_enabled=ctrl.overlay_enabled,
        overlay_layout=ctrl.overlay_layout,
    )
    label = (
        f"Resuming {ctrl.character_name or ctrl.career or 'campaign'} ({ctrl.career})..."
        if ctrl.career
        else "Waiting for active career..."
    )
    fallback_compositor.render_slate_bgra_into(
        dst_bgra,
        label,
        subtext="Connecting to live game capture",
        snapshot=ctrl.snap,
        sidebar_bgra=ctrl.sidebar_bgra,
        hud_premul=ctrl.hud_premul,
    )
    return True


def run_broadcaster(
    root: Path,
    *,
    career_override: str | None = None,
    output_file: Path | None = None,
    duration_s: float | None = None,
    encoder_pref: str = "auto",
    fps_override: int | None = None,
    frame_tap_factory: Callable[[int], Any] = SharedFrameTap,
    sound_tap_factory: Callable[[int], Any] = SharedSoundTap,
    discover_fn: Callable[[Path, str], tuple[int | None, Path | None]] = discover_career_target,
    clock: Callable[[], float] = time.monotonic,
    qpc_fn: Callable[[], int] = qpc,
) -> int:
    root = Path(root)
    local_mode = output_file is not None
    sentinel = stop_sentinel_path(root)
    stop_event = threading.Event()
    worker_stop = threading.Event()
    my_pid, my_started = own_process_identity()
    started_at = _now_iso()
    start_mono = clock()

    prev_sigint = signal.getsignal(signal.SIGINT)
    prev_sigterm = signal.getsignal(signal.SIGTERM)

    def _on_signal(_signum: int, _frame: Any) -> None:
        stop_event.set()

    if threading.current_thread() is threading.main_thread():
        signal.signal(signal.SIGINT, _on_signal)
        signal.signal(signal.SIGTERM, _on_signal)

    lock: SingleInstanceLock | None = None
    cfg = load_twitch_settings(root)
    if fps_override in FPS_CHOICES:
        cfg = TwitchSettings(**{**asdict(cfg), "fps": int(fps_override)})
    career = (
        career_override.strip()
        if isinstance(career_override, str) and career_override.strip()
        else cfg.career
    )
    auth: TwitchAuth | None = None if local_mode else load_twitch_auth(root)

    fallback_compositor = OverlayCompositor(
        canvas_width=cfg.canvas_width,
        canvas_height=cfg.canvas_height,
        game_width=cfg.game_width,
        game_height=cfg.game_height,
        overlay_enabled=cfg.overlay_enabled,
        overlay_layout=cfg.overlay_layout,
    )
    left_w, _ = fallback_compositor._sidebar_dims()
    game_scaler = _FrameScaler()
    audio_buf = AudioBuffer()

    cur_pid: int | None = None
    cur_career = career
    frame_tap: Any = None
    sound_tap: Any = None
    last_seq = 0
    last_game_pixels: np.ndarray | None = None
    last_req_at = 0.0
    frames_sent = 0
    encode_dropped_frames = 0
    network_dropped_frames = 0
    encoder_name = ""
    sound_active = False
    holding_slate = True
    last_error = ""
    character_name = ""
    session_id = ""
    stream_state = "starting"
    source_width: int | None = None
    source_height: int | None = None
    frame_work_ms: deque[float] = deque(maxlen=60)
    sent_ts: deque[float] = deque(maxlen=360)
    active_output: StreamOutput | None = None
    backoff_idx = 0
    oauth_refreshed_this_cycle = False

    def telemetry_snapshot(st_override: str | None = None) -> dict[str, Any]:
        out = active_output
        net_drop = out.network_dropped_frames if out is not None else network_dropped_frames
        now_m = clock()
        times = sorted(frame_work_ms)
        if times:
            p50 = times[len(times) // 2]
            p95 = times[min(len(times) - 1, int(len(times) * 0.95))]
        else:
            p50 = p95 = 0.0
        ts_list = list(sent_ts)
        cutoff = now_m - 5.0
        recent = [t for t in ts_list if t >= cutoff]
        if len(recent) >= 2:
            actual_fps = (len(recent) - 1) / max(0.25, recent[-1] - recent[0])
        else:
            actual_fps = 0.0
        return {
            "pid": my_pid,
            "pid_started": my_started,
            "state": st_override or stream_state,
            "career": cur_career,
            "session_id": session_id,
            "character_name": character_name,
            "game_pid": cur_pid,
            "started_at": started_at,
            "uptime_s": now_m - start_mono,
            "frames_sent": frames_sent,
            "dropped_frames": encode_dropped_frames + net_drop,
            "encode_dropped_frames": encode_dropped_frames,
            "network_dropped_frames": net_drop,
            "actual_fps": actual_fps,
            "actual_kbps": out.actual_kbps if out is not None else 0.0,
            "frame_ms_p50": p50,
            "frame_ms_p95": p95,
            "mux_queue_depth": out.mux_queue_depth if out is not None else 0,
            "source_width": source_width,
            "source_height": source_height,
            "encoder": encoder_name,
            "canvas_width": cfg.canvas_width,
            "canvas_height": cfg.canvas_height,
            "fps": cfg.fps,
            "bitrate_kbps": cfg.bitrate_kbps,
            "sound_active": sound_active,
            "holding_slate": holding_slate,
            "last_error": redact_secrets(last_error, auth),
        }

    def close_taps() -> None:
        nonlocal frame_tap, sound_tap, cur_pid, last_seq, last_req_at
        if frame_tap is not None:
            try:
                frame_tap.close()
            except Exception:
                pass
            frame_tap = None
        if sound_tap is not None:
            try:
                sound_tap.close()
            except Exception:
                pass
            sound_tap = None
        cur_pid = None
        last_seq = 0
        last_req_at = 0.0
        audio_buf.reset_source()

    def emit_state(st: str) -> None:
        nonlocal stream_state
        stream_state = st
        if local_mode:
            return
        _write_state(root, **telemetry_snapshot(st))

    def should_stop() -> bool:
        if stop_event.is_set() or sentinel.exists():
            return True
        if duration_s is not None and clock() - start_mono >= duration_s:
            return True
        return False

    ctrl_worker: _ControlOverlayWorker | None = None
    try:
        if not local_mode:
            lock = SingleInstanceLock()
            emit_state("starting")

        ctrl_worker = _ControlOverlayWorker(
            root,
            cfg,
            career_override=career_override,
            local_mode=local_mode,
            discover_fn=discover_fn,
            clock=clock,
            telemetry_fn=telemetry_snapshot,
            stop_event=worker_stop,
        )
        ctrl_worker.start()

        while not should_stop():
            if not local_mode:
                auth = load_twitch_auth(root)
                if auth.auth_mode == "oauth" and not auth.stream_key and auth.client_id:
                    try:
                        auth = refresh_oauth_stream_key(auth, root)
                    except Exception as exc:
                        last_error = redact_secrets(str(exc), auth)
                        emit_state("reconnecting")
                        delay = BACKOFF_SCHEDULE_S[min(backoff_idx, len(BACKOFF_SCHEDULE_S) - 1)]
                        backoff_idx += 1
                        if _sleep_interruptible(delay, stop_event, sentinel):
                            break
                        continue
                if not auth.stream_key:
                    last_error = "Missing stream_key in secrets/twitch_auth.json."
                    emit_state("error")
                    return 1
                target: str | Path = _build_rtmp_url(cfg.ingest_url, auth.stream_key)
            else:
                assert output_file is not None
                output_file.parent.mkdir(parents=True, exist_ok=True)
                target = output_file

            output: StreamOutput | None = None
            frame_idx = 0
            audio_pts = 0
            next_key_pts = 0
            gop = cfg.fps * 2
            cached_nv12_key: Any = None
            cached_nv12_frame: av.VideoFrame | None = None
            trans_dim_cache: dict[str, Any] = {}
            try:
                output = StreamOutput(
                    target,
                    canvas_width=cfg.canvas_width,
                    canvas_height=cfg.canvas_height,
                    fps=cfg.fps,
                    bitrate_kbps=cfg.bitrate_kbps,
                    audio_bitrate_kbps=cfg.audio_bitrate_kbps,
                    encoder_pref=encoder_pref,
                )
                active_output = output
                # Start media timeline ONLY after ingest connect + NVENC/AAC eager open finish.
                stream_started_at = clock()
                encoder_name = output.encoder_name
                last_error = ""
                emit_state("streaming")

                while not should_stop():
                    now_m = clock()
                    elapsed_stream = max(0.0, now_m - stream_started_at)
                    target_frame_idx = int(elapsed_stream * cfg.fps)
                    if target_frame_idx < frame_idx:
                        sleep_for = (frame_idx / cfg.fps) - elapsed_stream
                        if sleep_for > 0:
                            time.sleep(min(0.01, sleep_for))
                        continue

                    work_t0 = time.perf_counter()

                    # Exact drop accounting (no off-by-one) + guaranteed 2.0s IDR cadence.
                    if target_frame_idx > frame_idx + 1:
                        encode_dropped_frames += target_frame_idx - frame_idx
                        frame_idx = target_frame_idx

                    ctrl = ctrl_worker.snapshot
                    if ctrl.career != cur_career:
                        cur_career = ctrl.career
                        last_game_pixels = None
                        cached_nv12_key = None
                        trans_dim_cache.clear()
                        close_taps()
                    session_id = ctrl.session_id
                    if ctrl.character_name:
                        character_name = ctrl.character_name

                    want_pid = ctrl.want_pid
                    if want_pid != cur_pid:
                        close_taps()
                        cached_nv12_key = None
                        if want_pid is not None:
                            try:
                                frame_tap = frame_tap_factory(want_pid)
                                cur_pid = want_pid
                            except SourceUnavailable:
                                frame_tap = None
                                cur_pid = None
                            if cur_pid is not None:
                                try:
                                    sound_tap = sound_tap_factory(cur_pid)
                                except SourceUnavailable:
                                    sound_tap = None

                    if frame_tap is not None:
                        if not frame_tap.running() or frame_tap.failed():
                            close_taps()
                            cached_nv12_key = None
                        else:
                            if now_m - last_req_at >= REQUEST_REFRESH_S:
                                last_req_at = now_m
                                frame_tap.refresh_request(cfg.fps, cfg.canvas_height)
                                if sound_tap is not None:
                                    sound_tap.refresh_request()
                            if hasattr(frame_tap, "read_frame_bgra"):
                                got = frame_tap.read_frame_bgra(last_seq)
                            else:
                                got = frame_tap.read_frame(last_seq)
                            if got is not None:
                                last_seq, last_game_pixels = got
                                source_height, source_width = last_game_pixels.shape[:2]
                                holding_slate = False
                            if sound_tap is not None:
                                try:
                                    audio_buf.push(sound_tap.poll(qpc_fn()))
                                except Exception:
                                    pass

                    has_live_game = frame_tap is not None and last_game_pixels is not None
                    mode_tag = (
                        "live"
                        if has_live_game
                        else ("trans" if last_game_pixels is not None else "cold")
                    )
                    cache_key = (
                        mode_tag,
                        cur_pid,
                        last_seq if last_game_pixels is not None else 0,
                        ctrl.gen,
                    )
                    if cache_key != cached_nv12_key or cached_nv12_frame is None:
                        if has_live_game and (
                            not ctrl.overlay_enabled
                            or (ctrl.overlay_layout == "sidebar" and ctrl.sidebar_bgra is not None)
                        ):
                            holding_slate = False
                            target_w = left_w if ctrl.overlay_enabled else cfg.canvas_width
                            fused = output.compose_fused_nv12(
                                last_game_pixels,
                                target_w,
                                sidebar_bgra=ctrl.sidebar_bgra if ctrl.overlay_enabled else None,
                                overlay_gen=ctrl.gen,
                            )
                            if fused is not None:
                                cached_nv12_frame = fused
                            else:
                                _compose_live_frame_bgra(
                                    output.canvas_bgra,
                                    last_game_pixels,
                                    ctrl,
                                    left_w=left_w,
                                    scaler=game_scaler,
                                    trans_dim_cache=trans_dim_cache,
                                    fallback_compositor=fallback_compositor,
                                )
                                cached_nv12_frame = output.convert_canvas_bgra()
                        elif has_live_game:
                            holding_slate = _compose_live_frame_bgra(
                                output.canvas_bgra,
                                last_game_pixels,
                                ctrl,
                                left_w=left_w,
                                scaler=game_scaler,
                                trans_dim_cache=trans_dim_cache,
                                fallback_compositor=fallback_compositor,
                            )
                            cached_nv12_frame = output.convert_canvas_bgra()
                        elif last_game_pixels is not None:
                            # Force transition slate path (want_pid may still be transitioning).
                            slate_ctrl = (
                                ctrl
                                if ctrl.want_pid is None
                                else _ControlSnapshot(**{**asdict(ctrl), "want_pid": None})
                            )
                            holding_slate = _compose_live_frame_bgra(
                                output.canvas_bgra,
                                last_game_pixels,
                                slate_ctrl,
                                left_w=left_w,
                                scaler=game_scaler,
                                trans_dim_cache=trans_dim_cache,
                                fallback_compositor=fallback_compositor,
                            )
                            cached_nv12_frame = output.convert_canvas_bgra()
                        else:
                            holding_slate = _compose_live_frame_bgra(
                                output.canvas_bgra,
                                None,
                                ctrl,
                                left_w=left_w,
                                scaler=game_scaler,
                                trans_dim_cache=trans_dim_cache,
                                fallback_compositor=fallback_compositor,
                            )
                            cached_nv12_frame = output.convert_canvas_bgra()
                        cached_nv12_key = cache_key

                    force_key = frame_idx >= next_key_pts
                    if force_key:
                        next_key_pts = frame_idx + gop
                    output.encode_video_frame(cached_nv12_frame, frame_idx, force_key=force_key)
                    frame_idx += 1
                    frames_sent += 1
                    sent_ts.append(clock())

                    # Keep AAC audio strictly continuous on the wall-clock master timeline.
                    target_samples = int(max(0.0, clock() - stream_started_at) * SOUND_RATE)
                    saw_audio = False
                    while target_samples - audio_pts >= AAC_FRAME_SAMPLES:
                        pcm, had_audio = audio_buf.pop_block(AAC_FRAME_SAMPLES)
                        saw_audio = saw_audio or had_audio
                        output.write_audio(pcm, audio_pts)
                        audio_pts += AAC_FRAME_SAMPLES
                    sound_active = saw_audio or (sound_tap is not None and not holding_slate)

                    frame_work_ms.append((time.perf_counter() - work_t0) * 1000.0)

                    if clock() - stream_started_at >= STABLE_STREAM_RESET_S:
                        backoff_idx = 0
                        oauth_refreshed_this_cycle = False

                # Clean exit requested.
                break
            except Exception as exc:
                safe_err = redact_secrets(str(exc), auth)
                last_error = safe_err
                print(f"twitch broadcaster error: {safe_err}", file=sys.stderr, flush=True)
                if local_mode:
                    return 1
                if (
                    auth is not None
                    and auth.auth_mode == "oauth"
                    and auth.refresh_token
                    and auth.client_id
                    and not oauth_refreshed_this_cycle
                ):
                    oauth_refreshed_this_cycle = True
                    try:
                        auth = refresh_oauth_stream_key(auth, root, force_refresh=True)
                    except Exception as ref_exc:
                        last_error = redact_secrets(str(ref_exc), auth)
                emit_state("reconnecting")
                delay = BACKOFF_SCHEDULE_S[min(backoff_idx, len(BACKOFF_SCHEDULE_S) - 1)]
                backoff_idx += 1
                if _sleep_interruptible(delay, stop_event, sentinel):
                    break
            finally:
                if output is not None:
                    network_dropped_frames += output.network_dropped_frames
                    active_output = None
                    try:
                        output.close()
                    except Exception as close_exc:
                        safe_close = redact_secrets(str(close_exc), auth)
                        print(f"twitch mux close warning: {safe_close}", file=sys.stderr, flush=True)
    finally:
        worker_stop.set()
        if ctrl_worker is not None:
            ctrl_worker.stop()
        close_taps()
        if not local_mode:
            emit_state("stopped")
        if sentinel.exists():
            try:
                sentinel.unlink(missing_ok=True)
            except OSError:
                pass
        if lock is not None:
            lock.close()
        if threading.current_thread() is threading.main_thread():
            signal.signal(signal.SIGINT, prev_sigint)
            signal.signal(signal.SIGTERM, prev_sigterm)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Standalone Twitch broadcaster for Viblivion AI Play")
    parser.add_argument("--root", type=Path, required=True, help="Artifacts root (e.g. E:\\ViblivionQA)")
    parser.add_argument("--career", default=None, help="Override career name from twitch_settings.json")
    parser.add_argument("--output-file", type=Path, default=None,
                        help="Local test mux path (.mp4 or .flv); skips Twitch auth & daemon mutex")
    parser.add_argument("--duration-s", type=float, default=None,
                        help="Stop automatically after this many seconds")
    parser.add_argument("--encoder", choices=("auto", "h264_nvenc", "libx264"), default="auto",
                        help="Video encoder preference")
    parser.add_argument("--fps", type=int, choices=FPS_CHOICES, default=None,
                        help="Override stream FPS (30 or 60)")
    args = parser.parse_args(argv)
    try:
        return run_broadcaster(
            args.root,
            career_override=args.career,
            output_file=args.output_file,
            duration_s=args.duration_s,
            encoder_pref=args.encoder,
            fps_override=args.fps,
        )
    except RuntimeError as exc:
        print(f"twitch broadcaster: {redact_secrets(str(exc))}", file=sys.stderr, flush=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())
