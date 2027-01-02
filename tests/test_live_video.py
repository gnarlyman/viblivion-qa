"""Live video of AI sessions: the shared-memory contract with the shim, the MP4 the browser and the recording
get, the sound track, the settings and the WebUI routes. No game and no GPU needed."""

from __future__ import annotations

import asyncio
import ctypes
import io
import json
import mmap
import os
import re
import socket
import struct
import sys
import threading
import time
from pathlib import Path

import av
import numpy as np
import pytest
import uvicorn
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.live import encoder, fmp4, frames, recorder, settings, sound, state, streamer
from vibqa.play import store
from vibqa.web import ai_video
from vibqa.web.protocol import PromptHTTPProtocol

SHIM = Path(__file__).resolve().parents[1] / "tools" / "vib_shim"
HEADERS = {"X-Vibqa-Action": "play"}
windows_only = pytest.mark.skipif(sys.platform != "win32", reason="named shared memory")


@pytest.fixture
def cpu_encoder(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fallback encoder: tests must not take a session of the GPU's from a running game."""
    monkeypatch.setattr(encoder, "_ENCODERS", [e for e in encoder._ENCODERS if e[0] == "libx264"])


def _frame(value: int, width: int = 66, height: int = 40) -> tuple[frames.Frame, object]:
    pixels = np.full((height, width, 4), value, np.uint8)
    pixels[:, : width // 2] = 255 - value
    buffer = ctypes.create_string_buffer(pixels.tobytes(), pixels.nbytes)
    return frames.Frame(1, 0, 1, width, height, width * 4, 44, ctypes.addressof(buffer)), buffer


def _stream(count: int, fps: int = 30) -> tuple[encoder.Encoder, list[tuple[bytes, int, int, bool]]]:
    enc, out, step = None, [], fmp4.TIMESCALE // fps
    for i in range(count):
        frame, keep = _frame(40 + i * 3)
        enc = enc or encoder.Encoder(frame, fps)
        enc.load(frame)
        packet = enc.encode(i * step, i == 0)
        assert packet is not None, "a frame was held back: that is latency"
        out.append((packet[0], i * step, step, packet[1]))
        del keep
    return enc, out


# ---- the layout both sides agree on ----


def test_frames_py_and_the_shim_agree_on_offsets() -> None:
    def offsets(name: str) -> dict[str, int]:
        text = (SHIM / name).read_text(encoding="utf-8")
        return {m[1]: int(m[2]) for m in re.finditer(r"\b(\w+);\s*// (\d+)\b", text)}

    video, snd = offsets("live_video.inl"), offsets("live_sound.inl")
    assert (video["wantUntil"], video["wantFps"], video["wantMaxHeight"]) == (
        frames.WANT_UNTIL, frames.WANT_FPS, frames.WANT_MAX_HEIGHT)
    assert (video["dataGen"], video["slotCount"], video["slotStride"], video["published"]) == (
        frames.DATA_GEN, frames.SLOT_COUNT, frames.SLOT_STRIDE, frames.PUBLISHED)
    assert (video["captured"], video["swapWidth"], video["failed"]) == (64, 104, 112)
    assert (snd["wantUntil"], snd["seq"], snd["ringLength"], snd["frames"]) == (
        frames.SOUND_WANT_UNTIL, frames.SOUND_SEQ, frames.SOUND_RING, 56)
    source = (SHIM / "live_video.inl").read_text(encoding="utf-8")
    assert f"0x{frames.MAGIC:08X}" in source and f"kPixelOffset = {frames.PIXEL_OFFSET}" in source
    source = (SHIM / "live_sound.inl").read_text(encoding="utf-8")
    assert f"0x{frames.SOUND_MAGIC:08X}" in source and f"kRate = {frames.SOUND_RATE}" in source
    assert f"kRingOffset = {frames.SOUND_OFFSET}" in source


def test_live_video_shim_retries_fence_timeout_before_failing() -> None:
    source = (SHIM / "live_video.inl").read_text(encoding="utf-8")
    assert "kVkTimeout = 2" in source
    assert "r == kVkTimeout && tries < 30" in source
    assert 'Fail(r == kVkTimeout ? "a copy did not finish in 60 s" : "vkWaitForFences failed")' in source
    assert "i < 15000 && !Idle()" in source


@windows_only
def test_sound_ring_wraps_and_skips_what_is_lost() -> None:
    ring = 256
    shared = mmap.mmap(-1, frames.SOUND_OFFSET + ring * 4, tagname=f"Local\\vibqa_live_{os.getpid()}_sound")
    struct.pack_into("<IIq", shared, 0, frames.SOUND_MAGIC, 1, 10_000_000)
    struct.pack_into("<ii", shared, 48, frames.SOUND_RATE, ring)
    total = 0

    def play(count: int) -> None:
        nonlocal total
        for n in range(total, total + count):
            struct.pack_into("<hh", shared, frames.SOUND_OFFSET + n % ring * 4, n, -n)
        total += count
        struct.pack_into("<qq", shared, 32, total, total * 10)

    def heard() -> list[int]:
        got = source.read()
        assert got and got[1] == total * 10
        pcm = np.frombuffer(got[0], np.int16).reshape(-1, 2)
        assert (pcm[:, 0] == -pcm[:, 1]).all()
        return pcm[:, 0].tolist()

    source = frames.SoundSource(os.getpid())
    play(200)
    assert source.read() is None  # nothing before it is asked for
    source.request()
    assert source.read() is None
    play(100)
    assert heard() == list(range(200, 300))  # across the end of the ring
    play(1000)
    assert heard() == list(range(1300 - ring * 3 // 4, 1300))
    source.close()
    shared.close()


def test_a_game_without_live_video_says_so() -> None:
    assert not frames.available(os.getpid()) and not frames.available(None)
    with pytest.raises(frames.SourceUnavailable):
        frames.FrameSource(os.getpid())


# ---- what the browser gets ----


def test_fragments_play_with_their_times(cpu_encoder: None) -> None:
    enc, packets = _stream(12)
    assert (enc.width, enc.height) == (66, 40) and enc.codec.startswith("avc1.")
    stream = enc.init + b"".join(
        fmp4.fragment(n, start, length, data, key) for n, (data, start, length, key) in enumerate(packets, 1)
    )
    with av.open(io.BytesIO(stream)) as clip:
        shown = list(clip.decode(video=0))
    assert [f.pts for f in shown] == [p[1] for p in packets]
    assert shown[0].to_ndarray(format="gray")[20, 60] < shown[-1].to_ndarray(format="gray")[20, 60]


def test_a_slow_viewer_skips_to_the_next_key_frame() -> None:
    s = streamer.Streamer.__new__(streamer.Streamer)
    viewer, s.want_key = streamer.Viewer(), False
    s.viewers = {viewer}
    s.deliver(b"early", False)
    assert not viewer.items  # nothing before a key frame
    for i in range(streamer.VIEWER_BACKLOG + 1):
        s.deliver(b"%d" % i, i == 0)
    s.deliver(b"late", False)
    assert not viewer.items and s.want_key
    s.deliver(b"key", True)
    s.deliver_sound(b"unwanted")
    viewer.sound = True
    s.deliver_sound(b"sound")
    assert list(viewer.items) == [b"key", b"sound"]


# ---- sound ----


def _tone(count: int, value: int = 1000) -> np.ndarray:
    return np.full((count, 2), value, np.int16)


def test_sound_track_fills_pauses_drops_surplus_and_follows_drift() -> None:
    track = sound.SoundTrack(1024)
    track.put(_tone(800), 800)
    track.put(_tone(800), 48000)  # the game was held
    assert track.at == 48000
    pcm = np.concatenate(track.blocks(final=True))
    assert len(pcm) == 48128 and not pcm[800:47200].any() and pcm[47200:48000].all()
    track.put(_tone(9600), 48000 + 2400)  # four times too much
    assert track.at == 50400
    for n in range(1, 200):  # samples made one percent too slowly
        track.put(_tone(800), 50400 + n * 808)
    assert abs(track.at - (50400 + 199 * 808)) <= track.SLACK // 2
    track.fill(track.at - 5)
    assert abs(track.at - (50400 + 199 * 808)) <= track.SLACK // 2


def _hum(count: int) -> np.ndarray:
    wave = 6000 * np.sin(2 * np.pi * 150 * np.arange(count) / 48000)
    return np.stack([wave, wave / 2], axis=1).astype(np.int16)


def _play(pieces: list[tuple[int, np.ndarray]], until: int) -> np.ndarray:
    """What the smoother plays when `pieces` come at these times, on a clock in samples."""
    smoother, heard = sound.Smoother(), np.zeros((until, 2), np.int16)
    for now in range(0, until, 160):
        while pieces and pieces[0][0] <= now:
            smoother.put(pieces.pop(0)[1], now)
        if out := smoother.take(now):
            heard[out[1] - len(out[0]) : out[1]] = out[0]
    return heard


def test_even_sound_passes_unchanged() -> None:
    hum = _hum(48000)
    heard = _play([(n * 800, hum[n * 800 : n * 800 + 800]) for n in range(60)], 48000)
    start = int(np.flatnonzero(heard[:, 0])[0])
    late = next(n for n in range(start, start + 4000) if (heard[n + 400 : n + 9000] == hum[400:9000]).all())
    assert late <= sound.Smoother.START + 800
    assert (heard[late + 400 : 47000] == hum[400 : 47000 - late]).all()


def test_short_stops_of_the_game_are_not_heard_and_long_ones_end_softly() -> None:
    hum, pieces, now = _hum(96000), [], 0
    for n in range(100):
        now += 800 + (2000 if n % 15 == 14 else 0)  # 42 ms without sound, four times a second
        pieces.append((now, hum[n * 800 : n * 800 + 800]))
    heard = _play(pieces, now + 24000)
    level = np.abs(heard[:, 0].astype(int)).reshape(-1, 400).max(axis=1)  # each holds more than one wave
    first, last = np.flatnonzero(level)[[0, -1]]
    assert (level[first + 1 : now // 400] > 5000).all()
    assert np.abs(np.diff(heard[:, 0].astype(int))).max() < 400  # no clicks: the hum alone moves by 118
    assert last * 400 < now + 9600 and not heard[(last + 1) * 400 :].any()


def test_sound_feed_speeds_up_with_the_game() -> None:
    class Source:
        qpc_freq = 48000  # one tick per sample
        made = 0

        def read(self):
            self.made += 800
            return _tone(3200).tobytes(), self.made  # four times too much

    feed, source = sound.SoundFeed(Source()), Source
    feed.poll(800)
    total = sum(len(out[0]) for n in range(2, 62) if (out := feed.poll(n * source.qpc_freq // 60)))
    assert abs(total - 48000) < 4800


# ---- recording ----


def _record(tmp_path: Path, with_sound: bool, folder: str | None = None) -> recorder.Recorder:
    enc, packets = _stream(60)
    states = []
    folder = folder or str(tmp_path)
    rec = recorder.Recorder(folder, "run_1", enc.init, lambda r: states.append(r.state), with_sound)
    rec.start()
    rec.put(*packets[5])  # not a key frame: a recording cannot start here
    for i, (data, start, length, key) in enumerate(packets):
        rec.put(data, start + 9000, length, key)
        if i < 30:  # then the game is silent
            rec.put_sound(_tone(1600, 8000), start + length + 9000)
    rec.stop()
    rec.join(20)
    assert states[-1] == rec.state
    return rec


@pytest.mark.parametrize("with_sound", [True, False])
def test_recording_has_every_frame_and_the_sound(tmp_path: Path, cpu_encoder: None, with_sound: bool) -> None:
    rec = _record(tmp_path, with_sound)
    assert (rec.state, rec.seconds, rec.error) == ("saved", 2.0, "")
    assert Path(rec.path).parent == tmp_path / "run_1" and Path(rec.path).stat().st_size == rec.bytes
    data = Path(rec.path).read_bytes()
    assert data.index(b"moov") < data.index(b"mdat")
    with av.open(rec.path) as clip:
        for packet in clip.demux(video=0):  # lengths, not start codes: some players need them
            data, at = bytes(packet), 0
            while at < len(data):
                at += 4 + int.from_bytes(data[at : at + 4], "big")
            assert at == len(data)
    with av.open(rec.path) as clip:
        assert len(clip.streams.audio) == with_sound
        assert sum(1 for _ in clip.decode(video=0)) == 60
    if with_sound:
        with av.open(rec.path) as clip:
            pcm = np.concatenate([f.to_ndarray()[0] for f in clip.decode(audio=0)])
        assert abs(len(pcm) - 96000) <= 2048
        assert np.abs(pcm[5000:43000]).min() > 0.15 and np.abs(pcm[52000:]).max() < 0.02


def test_faststart_failure_keeps_playable_capture(tmp_path: Path, cpu_encoder: None, monkeypatch) -> None:
    def busy(*args):
        raise PermissionError("Recording is open in another player")

    monkeypatch.setattr(Path, "replace", busy)
    rec = _record(tmp_path, True)
    assert rec.state == "saved"
    assert list(Path(rec.path).parent.iterdir()) == [Path(rec.path)]
    with av.open(rec.path) as clip:
        assert len(clip.streams.audio) == 1
        assert sum(1 for _ in clip.decode(video=0)) == 60


def test_recording_reports_a_lost_folder(tmp_path: Path, cpu_encoder: None) -> None:
    (tmp_path / "file").write_text("x")
    rec = _record(tmp_path, True, str(tmp_path / "file" / "sub"))
    assert rec.state == "error" and rec.error


def test_recording_stops_when_the_folder_is_too_slow(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(recorder, "QUEUE_BYTES", 100)
    rec = recorder.Recorder("C:\\x", "s", b"", lambda r: None)
    rec.put(b"k" * 90, 0, 1, True)
    assert rec.active
    rec.put(b"k" * 90, 1, 1, False)
    assert rec.state == "error" and "too slow" in rec.error


# ---- settings ----


def test_settings_survive_a_round_trip_and_a_damaged_file(tmp_path: Path) -> None:
    assert settings.load(tmp_path) == settings.LiveSettings()
    settings.save(tmp_path, settings.LiveSettings(r"\\nas\share\x", 60, 0))
    assert settings.load(tmp_path) == settings.LiveSettings(r"\\nas\share\x", 60, 0)
    settings._file(tmp_path).write_text('{"folder": 3, "fps": 17, "max_height": 720}', encoding="utf-8")
    assert settings.load(tmp_path) == settings.LiveSettings(max_height=720)
    settings._file(tmp_path).write_text("[", encoding="utf-8")
    assert settings.load(tmp_path) == settings.LiveSettings()


@pytest.mark.parametrize("text", ["", "recordings", "Z:", r"Z:x", r"C:\a\..\b", "C:\\a\nb"])
def test_only_full_folder_paths(text: str) -> None:
    with pytest.raises(ValueError, match="full folder path"):
        settings.resolve_folder(text)


@windows_only
def test_a_drive_this_logon_lacks_resolves_to_its_share(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings.os.path, "exists", lambda p: False)
    monkeypatch.setattr(settings, "_mapped_drive", lambda letter: r"\\nas\Media" if letter == "Z" else "")
    assert str(settings.resolve_folder(r'"Z:\AI\runs"')) == r"\\nas\Media\AI\runs"
    assert str(settings.resolve_folder(r"Q:\runs")) == r"Q:\runs"


# ---- the pages ----


def _status(root: Path, sid: str, **more: object) -> Path:
    d = root / "ai_sessions" / sid
    d.mkdir(parents=True)
    body = {"session_id": sid, "state": "playing", "pid": os.getpid(), "game_pid": os.getpid(), **more}
    (d / "status.json").write_text(json.dumps(body), encoding="utf-8")
    return d


@pytest.fixture
def web(tmp_path: Path) -> TestClient:
    app = FastAPI()
    ai_video.register_video_routes(app, tmp_path)
    return TestClient(app, base_url="http://127.0.0.1")


def test_settings_page_routes(web: TestClient, tmp_path: Path) -> None:
    url, good = "/api/settings/video", {"folder": str(tmp_path / "rec"), "fps": 60, "max_height": 720}
    assert web.get(url).json()["folder"] == settings.DEFAULT_FOLDER
    assert web.put(url, json=good).status_code == 403  # another site's page cannot send the header
    for bad in ({"fps": 17}, {"max_height": 5}, {"folder": "rec"}, {"extra": 1}, {"fps": "60"}):
        assert web.put(url, json=good | bad, headers=HEADERS).status_code == 422
    blocked = tmp_path / "file"
    blocked.write_text("x")
    assert web.put(url, json=good | {"folder": str(blocked / "rec")}, headers=HEADERS).status_code == 422
    assert web.get(url).json()["fps"] == 30  # nothing was saved so far
    assert web.put(url, json=good, headers=HEADERS).json()["ok"]
    assert web.get(url).json()["fps"] == 60 and web.get(url + "/folder").json()["exists"]
    assert not list((tmp_path / "rec").iterdir())  # the write test leaves nothing


def test_recording_routes_refuse_what_cannot_be_recorded(web: TestClient, tmp_path: Path) -> None:
    settings.save(tmp_path, settings.LiveSettings(str(tmp_path / "rec")))
    _status(tmp_path, "old_shim")
    _status(tmp_path, "ended", state="done")

    def record(sid: str, **kw: object):
        return web.post(f"/api/ai/sessions/{sid}/recording", json={"on": True}, **{"headers": HEADERS, **kw})

    assert record("old_shim", headers={}).status_code == 403
    assert record("missing").status_code == 404 and record("..").status_code == 404
    assert record("ended").json()["detail"] == "This run has ended."
    assert "before live video" in record("old_shim").json()["detail"]
    assert web.post("/api/ai/sessions/old_shim/video").status_code == 403
    assert web.post("/api/ai/sessions/old_shim/video", headers=HEADERS).status_code == 409
    off = web.post("/api/ai/sessions/old_shim/recording", json={"on": False}, headers=HEADERS)
    assert off.json() == {"recording": None}


def test_watching_works_under_any_host_name(web: TestClient, tmp_path: Path) -> None:
    _status(tmp_path, "run")
    url = "/api/ai/sessions/run/video"
    # A reverse proxy gives the page a name, and may or may not pass that name on.
    for headers in ({"origin": "https://qa.example", "host": "qa.example"}, {"origin": "https://qa.example"}):
        with web.websocket_connect(url, headers=headers) as ws:
            answer = ws.receive_json()
        assert answer["type"] == "unavailable" and "before live video" in answer["message"]
    assert web.post("/api/ai/sessions/run/video", headers=HEADERS | {"Host": "qa.example"}).status_code == 409


def test_accepted_connections_send_small_pieces_at_once() -> None:
    """asyncio on Windows leaves Nagle's algorithm on there: 0.25 s late behind a proxy."""
    seen = []

    class Protocol(PromptHTTPProtocol):
        def connection_made(self, transport) -> None:
            super().connection_made(transport)
            sock = transport.get_extra_info("socket")
            seen.append(sock.getsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY))

    async def talk() -> None:
        config = uvicorn.Config(FastAPI(), port=0, log_level="error", http=Protocol, lifespan="off")
        server = uvicorn.Server(config)
        task = asyncio.create_task(server.serve())
        while not server.started:
            await asyncio.sleep(0.01)
        port = server.servers[0].sockets[0].getsockname()[1]
        _, writer = await asyncio.open_connection("127.0.0.1", port)
        writer.write(b"GET / HTTP/1.0\r\n\r\n")
        await asyncio.sleep(0.1)
        writer.close()
        server.should_exit = True
        await task

    asyncio.run(talk())
    assert seen and all(seen)


def test_viewers_hear_why_the_picture_stands_still() -> None:
    s = streamer.Streamer.__new__(streamer.Streamer)
    s.game, s.viewers = {"type": "game", "held": False, "speed": 1}, {viewer := streamer.Viewer()}

    async def play() -> None:
        s.loop = asyncio.get_running_loop()
        for state_ in ({"held": True}, {"held": True}, {"held": False, "speed": 4}):
            s.tell(**state_)
        await asyncio.sleep(0)

    asyncio.run(play())
    assert [json.loads(item[5:]) for item in viewer.items] == [
        {"type": "game", "held": True, "speed": 1}, {"type": "game", "held": False, "speed": 4}]


def test_a_dead_streamer_is_not_shown(tmp_path: Path) -> None:
    folder = tmp_path / "live_video"
    folder.mkdir()
    entry = {"pid": 2_000_000_000, "port": 5, "recording": {"state": "recording", "started_at": "x"}}
    (folder / "s.json").write_text(json.dumps(entry), encoding="utf-8")
    assert state.streamer(tmp_path, "s") is None
    assert state.video_state(tmp_path, "s", {}) == {"video": False, "recording": None}
    (folder / "t.json").write_text(json.dumps(entry | {"pid": os.getpid()}), encoding="utf-8")
    assert state.video_state(tmp_path, "t", {})["recording"] == {"started_at": "x"}
    assert state.recordings(tmp_path, "s") == []
    rows = [{"session_id": "s", "path": "a"}, {"session_id": "t", "path": "b"}]
    (folder / "recordings.jsonl").write_text("\n".join(map(json.dumps, rows)) + "\n{", encoding="utf-8")
    assert state.recordings(tmp_path, "s") == [{"path": "a"}]


def test_session_index_shows_new_runs_at_once_and_rescans_rarely(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "ai_sessions"
    for n in range(20):
        _status(tmp_path, f"done_{n:02}", state="done")
        os.utime(root / f"done_{n:02}" / "status.json", (1000 + n, 1000 + n))
    _status(tmp_path, "run")
    scans = []
    real = store.session_dirs
    monkeypatch.setattr(store, "session_dirs", lambda r: scans.append(1) or real(r))
    index = store.SessionIndex(root)
    assert [r["session_id"] for r in index.active()] == ["run"]
    names = [d.name for d in index.dirs(2)]
    assert names[:3] == ["run", "done_19", "done_18"] and len(names) == 11
    time.sleep(0.02)
    _status(tmp_path, "later")
    assert {r["session_id"] for r in index.active()} == {"run", "later"}
    assert len(scans) == 1
    index.rescan_s = 0
    index.dirs(1)
    for _ in range(100):
        if len(scans) > 1:
            break
        time.sleep(0.02)
    assert len(scans) > 1


def test_a_new_resolution_starts_a_new_file_and_both_are_reported(tmp_path: Path, cpu_encoder: None) -> None:
    settings.save(tmp_path, settings.LiveSettings(str(tmp_path / "rec")))
    s = streamer.Streamer.__new__(streamer.Streamer)
    s.session_id, s.root, s.viewers, s.sound, s.recorder, s.unsaved = "run", tmp_path, set(), None, None, []
    s.wake, s.journal, s.idle_since = threading.Event(), tmp_path / "live_video" / "recordings.jsonl", 0.0
    s.register = lambda: None

    async def play() -> None:
        s.loop, s.encoder = asyncio.get_running_loop(), None
        s.start_recording()
        for width in (66, 98):
            frame, keep = _frame(90, width)
            s.encoder = encoder.Encoder(frame, 30)
            s._new_header([], s.encoder.init)
            for i in range(10):
                s.encoder.load(frame)
                data, key = s.encoder.encode(i * 3000, i == 0)
                s.recorder.put(data, i * 3000, 3000, key)
            del keep
        s.stop_recording()
        for _ in range(200):
            if not s.unsaved:
                break
            await asyncio.sleep(0.05)

    asyncio.run(play())
    rows = state.recordings(tmp_path, "run")
    assert [r["state"] for r in rows] == ["saved", "saved"] and s.recorder is None
    sizes = set()
    for row in rows:
        with av.open(row["path"]) as clip:
            shown = list(clip.decode(video=0))
        assert len(shown) == 10
        sizes.add(shown[0].width)
    assert sizes == {66, 98}


def test_keep_listening_survives_transient_winerror_64_on_accept() -> None:
    """Transient AcceptEx aborts (WinError 64) must not close the listening socket."""
    from vibqa.net import keep_listening

    errors: list[dict] = []

    class FakeProactor:
        def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
            self.loop = loop
            self.calls = 0

        def accept(self, listener: socket.socket) -> asyncio.Future:
            self.calls += 1
            fut: asyncio.Future = self.loop.create_future()
            if self.calls == 1:
                exc = OSError(22, "The specified network name is no longer available", None, 64, None)
                exc.winerror = 64  # type: ignore[attr-defined]
                self.loop.call_soon(fut.set_exception, exc)
                return fut
            conn, addr = listener.accept()
            self.loop.call_soon(fut.set_result, (conn, addr))
            return fut

    async def exercise() -> None:
        loop = asyncio.get_running_loop()
        loop.set_exception_handler(lambda _lp, ctx: errors.append(ctx))
        real_proactor = getattr(loop, "_proactor", None)
        if real_proactor is None:
            fake = FakeProactor(loop)
            loop._proactor = fake  # type: ignore[attr-defined]
            keep_listening(loop)
            listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            listener.bind(("127.0.0.1", 0))
            listener.listen(5)
            port = listener.getsockname()[1]
            client = socket.create_connection(("127.0.0.1", port), timeout=2)
            try:
                conn, _addr = await asyncio.wait_for(fake.accept(listener), timeout=2)
                conn.close()
                assert fake.calls == 2
                assert listener.fileno() != -1
            finally:
                client.close()
                listener.close()
                del loop._proactor  # type: ignore[attr-defined]
            assert errors == []
            return

        raw_accept = real_proactor.accept
        calls = {"n": 0}

        def flaky_accept(listener: socket.socket) -> asyncio.Future:
            calls["n"] += 1
            if calls["n"] == 1:
                conn = real_proactor._get_accept_socket(listener.family)
                fut: asyncio.Future = loop.create_future()

                async def accept_coro() -> None:
                    try:
                        await fut
                    except asyncio.CancelledError:
                        conn.close()
                        raise

                loop.create_task(accept_coro())
                exc = OSError(22, "The specified network name is no longer available", None, 64, None)
                exc.winerror = 64  # type: ignore[attr-defined]
                loop.call_soon(fut.set_exception, exc)
                return fut
            return raw_accept(listener)

        real_proactor.accept = flaky_accept
        keep_listening(loop)

        async def echo(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
            data = await reader.readexactly(4)
            writer.write(data)
            await writer.drain()
            writer.close()
            await writer.wait_closed()

        server = await asyncio.start_server(echo, "127.0.0.1", 0)
        port = server.sockets[0].getsockname()[1]
        try:
            reader, writer = await asyncio.wait_for(asyncio.open_connection("127.0.0.1", port), timeout=2)
            writer.write(b"ping")
            await writer.drain()
            assert await asyncio.wait_for(reader.readexactly(4), timeout=2) == b"ping"
            writer.close()
            await writer.wait_closed()
            assert calls["n"] >= 2
            assert all(s.fileno() != -1 for s in server.sockets)
        finally:
            server.close()
            await server.wait_closed()
        await asyncio.sleep(0.05)
        assert errors == []

    loop = asyncio.new_event_loop()
    try:
        loop.run_until_complete(exercise())
    finally:
        loop.close()
