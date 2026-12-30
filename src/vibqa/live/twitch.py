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
from vibqa.live.overlay import DecisionFeed, OverlayCompositor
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
DISCOVERY_POLL_S = 1.0
STABLE_STREAM_RESET_S = 10.0
OAUTH_TOKEN_URL = "https://id.twitch.tv/oauth2/token"
HELIX_USERS_URL = "https://api.twitch.tv/helix/users"
HELIX_STREAM_KEY_URL = "https://api.twitch.tv/helix/streams/key"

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
        self._buf = np.zeros((0, 0, 4), dtype=np.uint8)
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

    def read_frame(self, after_seq: int) -> tuple[int, np.ndarray] | None:
        """Copy newest frame past `after_seq` with torn-frame `seq` verification."""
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
        if self._buf.shape != (height, width, 4):
            self._buf = np.empty((height, width, 4), dtype=np.uint8)
        row_bytes = width * 4
        if stride == row_bytes:
            ctypes.memmove(self._buf.ctypes.data, frame.address, row_bytes * height)
        else:
            for y in range(height):
                ctypes.memmove(
                    self._buf.ctypes.data + y * row_bytes,
                    frame.address + y * stride,
                    row_bytes,
                )
        # Torn-frame verification: ensure the shim did not recycle this slot mid-copy.
        if ctypes.c_int64.from_address(slot).value != seq:
            return None
        if fmt in BGRA_FORMATS:
            rgb = np.ascontiguousarray(self._buf[:, :, 2::-1])
        else:
            rgb = np.ascontiguousarray(self._buf[:, :, :3])
        return seq, rgb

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
    """PyAV continuous H.264 + 48 kHz stereo AAC muxer for RTMP(S) or local `.mp4`/`.flv`."""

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
            options: dict[str, str] = {"flvflags": "no_duration_filesize"}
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
            self.encoder_name, self._v_stream = self._open_video_stream(encoder_pref, fmt)
            self._a_stream = self._container.add_stream("aac", rate=SOUND_RATE, layout="stereo")
            self._a_stream.codec_context.bit_rate = self.audio_bitrate
            self._a_stream.codec_context.time_base = Fraction(1, SOUND_RATE)
        except Exception:
            self._container.close()
            raise
        self._v_tb = Fraction(1, self.fps)
        self._a_tb = Fraction(1, SOUND_RATE)
        self._closed = False
        self._last_v_dts: int | None = None
        self._last_a_dts: int | None = None
        self._gop = self.fps * 2

    def _open_video_stream(self, encoder_pref: str, fmt: str) -> tuple[str, Any]:
        maxrate = str(self.bitrate)
        bufsize = str(self.bitrate * 2)
        candidates: list[tuple[str, dict[str, str]]] = [
            (
                "h264_nvenc",
                {
                    "preset": "p4",
                    "tune": "ull",
                    "rc": "cbr",
                    "b": "0",
                    "delay": "0",
                    "zerolatency": "1",
                    "forced-idr": "1",
                    "maxrate": maxrate,
                    "bufsize": bufsize,
                },
            ),
            (
                "libx264",
                {
                    "preset": "veryfast",
                    "tune": "zerolatency",
                    "forced-idr": "1",
                    "maxrate": maxrate,
                    "bufsize": bufsize,
                },
            ),
        ]
        if encoder_pref in ("h264_nvenc", "libx264"):
            candidates = [c for c in candidates if c[0] == encoder_pref]

        errors: list[str] = []
        for name, opts in candidates:
            # Verify encoder can open cleanly before attaching to container.
            probe = av.CodecContext.create(name, "w")
            probe.width, probe.height, probe.pix_fmt = self.width, self.height, "yuv420p"
            probe.time_base = Fraction(1, self.fps)
            probe.framerate = Fraction(self.fps, 1)
            probe.gop_size = self.fps * 2
            probe.max_b_frames = 0
            probe.bit_rate = self.bitrate
            probe.options = opts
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
            ctx.pix_fmt = "yuv420p"
            ctx.framerate = Fraction(self.fps, 1)
            ctx.gop_size = self.fps * 2
            ctx.max_b_frames = 0
            ctx.bit_rate = self.bitrate
            ctx.options = opts
            if fmt in ("mp4", "flv"):
                ctx.flags |= Flags.global_header
            return name, stream
        raise RuntimeError("No usable H.264 encoder: " + "; ".join(errors))

    def _mux_video_packets(self, packets: Iterable[av.Packet]) -> None:
        for packet in packets:
            packet.stream = self._v_stream
            if packet.dts is not None:
                if self._last_v_dts is not None and packet.dts <= self._last_v_dts:
                    packet.dts = self._last_v_dts + 1
                self._last_v_dts = packet.dts
            if packet.pts is not None and packet.dts is not None and packet.pts < packet.dts:
                packet.pts = packet.dts
            self._container.mux(packet)

    def _mux_audio_packets(self, packets: Iterable[av.Packet]) -> None:
        for packet in packets:
            packet.stream = self._a_stream
            if packet.dts is not None:
                if self._last_a_dts is not None and packet.dts <= self._last_a_dts:
                    packet.dts = self._last_a_dts + 1
                self._last_a_dts = packet.dts
            if packet.pts is not None and packet.dts is not None and packet.pts < packet.dts:
                packet.pts = packet.dts
            self._container.mux(packet)

    def write_video(self, rgb: np.ndarray, frame_idx: int) -> None:
        if self._closed:
            return
        frame = av.VideoFrame.from_ndarray(rgb, format="rgb24").reformat(format="yuv420p")
        frame.pts = int(frame_idx)
        frame.time_base = self._v_tb
        frame.pict_type = PictureType.I if (frame_idx % self._gop == 0) else PictureType.NONE
        self._mux_video_packets(self._v_stream.encode(frame))

    def write_audio(self, pcm: np.ndarray, sample_pts: int) -> None:
        if self._closed:
            return
        planes = np.ascontiguousarray(pcm.T.astype(np.float32) / 32768.0)
        frame = av.AudioFrame.from_ndarray(planes, format="fltp", layout="stereo")
        frame.sample_rate = SOUND_RATE
        frame.pts = int(sample_pts)
        frame.time_base = self._a_tb
        self._mux_audio_packets(self._a_stream.encode(frame))

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        try:
            self._mux_video_packets(self._v_stream.encode(None))
            self._mux_audio_packets(self._a_stream.encode(None))
        finally:
            self._container.close()


def discover_career_target(root: Path, career: str) -> tuple[int | None, Path | None]:
    """Return `(alive_game_pid, latest_session_dir)` for a career."""
    if not career:
        return None, None
    sessions_dir = root / "ai_sessions"
    latest_dir: Path | None = None
    best_mtime = -1.0
    prefix = f"{career}_"
    if sessions_dir.is_dir():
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
                    if mt > best_mtime:
                        best_mtime = mt
                        latest_dir = Path(entry.path)
        except OSError:
            pass

    pid: int | None = None
    game_json = sessions_dir / "_careers" / career / "game.json"
    if game_json.is_file():
        try:
            doc = json.loads(game_json.read_text(encoding="utf-8"))
            cand = doc.get("pid")
            if isinstance(cand, int) and cand > 0 and probe_process(cand)[0] == "alive":
                pid = cand
        except (OSError, ValueError):
            pass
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

    compositor = OverlayCompositor(
        canvas_width=cfg.canvas_width,
        canvas_height=cfg.canvas_height,
        game_width=cfg.game_width,
        game_height=cfg.game_height,
        overlay_enabled=cfg.overlay_enabled,
        overlay_layout=cfg.overlay_layout,
    )
    feed = DecisionFeed(root)
    audio_buf = AudioBuffer()

    cur_pid: int | None = None
    cur_session_dir: Path | None = None
    frame_tap: Any = None
    sound_tap: Any = None
    last_seq = 0
    last_game_rgb: np.ndarray | None = None
    last_req_at = 0.0
    last_discover_at = -1e9
    last_cfg_at = start_mono
    last_state_at = -1e9
    frames_sent = 0
    dropped_frames = 0
    encoder_name = ""
    sound_active = False
    holding_slate = True
    last_error = ""
    character_name = ""
    session_id = ""
    backoff_idx = 0
    oauth_refreshed_this_cycle = False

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

    def emit_state(st: str, *, force: bool = False) -> None:
        nonlocal last_state_at
        if local_mode:
            return
        now_m = clock()
        if not force and now_m - last_state_at < STATE_INTERVAL_S:
            return
        last_state_at = now_m
        _write_state(
            root,
            pid=my_pid,
            pid_started=my_started,
            state=st,
            career=career,
            session_id=session_id,
            character_name=character_name,
            game_pid=cur_pid,
            started_at=started_at,
            uptime_s=now_m - start_mono,
            frames_sent=frames_sent,
            dropped_frames=dropped_frames,
            encoder=encoder_name,
            canvas_width=cfg.canvas_width,
            canvas_height=cfg.canvas_height,
            fps=cfg.fps,
            bitrate_kbps=cfg.bitrate_kbps,
            sound_active=sound_active,
            holding_slate=holding_slate,
            last_error=redact_secrets(last_error, auth),
        )

    def should_stop() -> bool:
        if stop_event.is_set() or sentinel.exists():
            return True
        if duration_s is not None and clock() - start_mono >= duration_s:
            return True
        return False

    try:
        if not local_mode:
            lock = SingleInstanceLock()
            emit_state("starting", force=True)

        while not should_stop():
            # Refresh non-secret settings without tearing down active stream.
            if not local_mode:
                auth = load_twitch_auth(root)
                if auth.auth_mode == "oauth" and not auth.stream_key and auth.client_id:
                    try:
                        auth = refresh_oauth_stream_key(auth, root)
                    except Exception as exc:
                        last_error = redact_secrets(str(exc), auth)
                        emit_state("reconnecting", force=True)
                        delay = BACKOFF_SCHEDULE_S[min(backoff_idx, len(BACKOFF_SCHEDULE_S) - 1)]
                        backoff_idx += 1
                        if _sleep_interruptible(delay, stop_event, sentinel):
                            break
                        continue
                if not auth.stream_key:
                    last_error = "Missing stream_key in secrets/twitch_auth.json."
                    emit_state("error", force=True)
                    return 1
                target: str | Path = _build_rtmp_url(cfg.ingest_url, auth.stream_key)
            else:
                assert output_file is not None
                output_file.parent.mkdir(parents=True, exist_ok=True)
                target = output_file

            output: StreamOutput | None = None
            stream_started_at = clock()
            frame_idx = 0
            audio_pts = 0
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
                encoder_name = output.encoder_name
                last_error = ""
                emit_state("streaming", force=True)

                while not should_stop():
                    now_m = clock()
                    if now_m - last_cfg_at >= SETTINGS_POLL_S:
                        last_cfg_at = now_m
                        new_cfg = load_twitch_settings(root)
                        if career_override is None and new_cfg.career != career:
                            career = new_cfg.career
                            last_discover_at = -1e9
                            last_game_rgb = None
                            close_taps()
                        compositor.update_config(
                            overlay_enabled=new_cfg.overlay_enabled,
                            overlay_layout=new_cfg.overlay_layout,
                        )
                        cfg = TwitchSettings(
                            **{
                                **asdict(new_cfg),
                                "career": career,
                                "canvas_width": cfg.canvas_width,
                                "canvas_height": cfg.canvas_height,
                                "fps": cfg.fps,
                            }
                        )

                    if now_m - last_discover_at >= DISCOVERY_POLL_S:
                        last_discover_at = now_m
                        want_pid, found_dir = discover_fn(root, career)
                        cur_session_dir = found_dir
                        session_id = found_dir.name if found_dir else ""
                        if want_pid != cur_pid:
                            close_taps()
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

                    snap = feed.poll(career, cur_session_dir, now=now_m, game_pid=cur_pid)
                    if snap.character_name:
                        character_name = snap.character_name

                    if frame_tap is not None:
                        if not frame_tap.running() or frame_tap.failed():
                            close_taps()
                        else:
                            if now_m - last_req_at >= REQUEST_REFRESH_S:
                                last_req_at = now_m
                                frame_tap.refresh_request(cfg.fps, cfg.canvas_height)
                                if sound_tap is not None:
                                    sound_tap.refresh_request()
                            got = frame_tap.read_frame(last_seq)
                            if got is not None:
                                last_seq, last_game_rgb = got
                                holding_slate = False
                            if sound_tap is not None:
                                try:
                                    audio_buf.push(sound_tap.poll(qpc_fn()))
                                except Exception:
                                    pass

                    elapsed_stream = max(0.0, clock() - stream_started_at)
                    target_frame_idx = int(elapsed_stream * cfg.fps)
                    if target_frame_idx < frame_idx:
                        sleep_for = (frame_idx / cfg.fps) - elapsed_stream
                        if sleep_for > 0:
                            time.sleep(min(0.02, sleep_for))
                        continue

                    if target_frame_idx > frame_idx + 1:
                        dropped_frames += target_frame_idx - frame_idx - 1
                        frame_idx = target_frame_idx

                    if frame_tap is not None and last_game_rgb is not None:
                        holding_slate = False
                        canvas = compositor.compose(last_game_rgb, snap)
                    elif last_game_rgb is not None:
                        holding_slate = True
                        canvas = compositor.render_slate(
                            "Loading next session...",
                            subtext=f"{character_name or career} — reattaching to game",
                            snapshot=snap,
                            last_game_frame=last_game_rgb,
                        )
                    else:
                        holding_slate = True
                        label = (
                            f"Resuming {character_name or career or 'campaign'} ({career})..."
                            if career
                            else "Waiting for active career..."
                        )
                        canvas = compositor.render_slate(
                            label,
                            subtext="Connecting to live game capture",
                            snapshot=snap,
                        )

                    output.write_video(canvas, frame_idx)
                    frame_idx += 1
                    frames_sent += 1

                    # Keep AAC audio strictly continuous on the wall-clock master timeline.
                    target_samples = int(max(0.0, clock() - stream_started_at) * SOUND_RATE)
                    saw_audio = False
                    while target_samples - audio_pts >= AAC_FRAME_SAMPLES:
                        pcm, had_audio = audio_buf.pop_block(AAC_FRAME_SAMPLES)
                        saw_audio = saw_audio or had_audio
                        output.write_audio(pcm, audio_pts)
                        audio_pts += AAC_FRAME_SAMPLES
                    sound_active = saw_audio or (sound_tap is not None and not holding_slate)

                    if clock() - stream_started_at >= STABLE_STREAM_RESET_S:
                        backoff_idx = 0
                        oauth_refreshed_this_cycle = False

                    emit_state("streaming")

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
                emit_state("reconnecting", force=True)
                delay = BACKOFF_SCHEDULE_S[min(backoff_idx, len(BACKOFF_SCHEDULE_S) - 1)]
                backoff_idx += 1
                if _sleep_interruptible(delay, stop_event, sentinel):
                    break
            finally:
                if output is not None:
                    try:
                        output.close()
                    except Exception as close_exc:
                        safe_close = redact_secrets(str(close_exc), auth)
                        print(f"twitch mux close warning: {safe_close}", file=sys.stderr, flush=True)
    finally:
        close_taps()
        if not local_mode:
            emit_state("stopped", force=True)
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
