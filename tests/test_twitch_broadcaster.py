"""Tests for standalone Twitch broadcaster infra, decision-log overlay, and career overrides."""

from __future__ import annotations

import io
import json
import mmap
import os
import stat
import struct
import subprocess
import sys
import threading
import time
from pathlib import Path

import av
import numpy as np
import pytest

from vibqa.live import frames, overlay, twitch
from vibqa.play import career, cli, session

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="named shared memory / mutex")


def _make_sample_session(root: Path, career_name: str = "hero", sid: str = "hero_001") -> Path:
    sdir = root / "ai_sessions" / sid
    (sdir / "situation").mkdir(parents=True, exist_ok=True)
    cdir = root / "ai_sessions" / "_careers" / career_name
    cdir.mkdir(parents=True, exist_ok=True)
    (cdir / "career.jsonl").write_text(
        json.dumps(
            {
                "name": career_name,
                "character": "knight",
                "alignment": "lawful_good",
                "build_id": 408,
                "sessions": [
                    {"session": "hero_000", "wall_s": 120.0},
                    {"session": sid},
                ],
                "losses": [{"level": 12}],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    (sdir / "manifest.json").write_text(
        json.dumps(
            {
                "build": {"id": 408},
                "options": {"alignment": "lawful_good", "archetype": "Female Orc knight. Sword and shield."},
            }
        ),
        encoding="utf-8",
    )
    (sdir / "status.json").write_text(
        json.dumps(
            {
                "session_id": sid,
                "state": "playing",
                "goal": "own_life",
                "location": "The Fringe",
                "gold": 4200,
                "wall_s": 305.0,
                "plan": {
                    "goals": [
                        {
                            "id": "quests",
                            "goal": "Under way: Through the Fringe of Madness",
                            "horizon": "now",
                            "state": "open",
                        },
                        {"id": "health", "have": 380.0, "target": 200},
                    ]
                },
            }
        ),
        encoding="utf-8",
    )
    (sdir / "situation" / "plans.jsonl").write_text(
        json.dumps(
            {
                "turn": 10,
                "plan": {
                    "who": "Urzara, lawful good Orc knight of the Lady.",
                    "quest": "Through the Fringe of Madness",
                    "strategy": "Speak to Nanette before confronting the Gatekeeper.",
                    "steps": [
                        {"action": {"type": "charm", "ref": "00012DD1"}, "why": "Improve disposition first."}
                    ],
                },
            }
        )
        + "\n",
        encoding="utf-8",
    )
    choices = [
        {
            "turn": 11 + i,
            "at": f"2026-12-30T18:0{i}:12+00:00",
            "action": {"type": "go_to", "ref": "00012D42"},
            "text": f"Walk toward Wooden Door step {i}",
            "sure": 0.45 + i * 0.04,
            "tier": "A" if i % 2 == 0 else None,
            "p_win": 0.78 if i == 2 else None,
            "error": None,
        }
        for i in range(9)
    ]
    (sdir / "situation" / "choices.jsonl").write_text(
        "\n".join(json.dumps(c) for c in choices) + "\n{truncated",
        encoding="utf-8",
    )
    events = [
        {
            "model_turn": 11 + i,
            "at": f"2026-12-30T18:0{i}:12+00:00",
            "action": {"type": "go_to", "ref": "00012D42"},
            "why": f"Move {i}",
            "outcome": "arrived" if i != 8 else "cell_changed",
            "hp": 375.0,
        }
        for i in range(9)
    ]
    (sdir / "events.jsonl").write_text(
        "\n".join(json.dumps(e) for e in events) + "\n",
        encoding="utf-8",
    )
    (sdir / "turns.tail.jsonl").write_text(
        json.dumps({"turn": 100, "after": {"cell_name": "The Fringe", "level": 14, "hp": 370.0}}) + "\n",
        encoding="utf-8",
    )
    return sdir


def _solid_game_frame(
    w: int = 1440, h: int = 1080, color: tuple[int, int, int] = (40, 80, 140)
) -> np.ndarray:
    arr = np.empty((h, w, 3), dtype=np.uint8)
    arr[:] = color
    arr[h // 4 : h // 2, w // 4 : w // 2] = (color[2], color[0], color[1])
    return arr


# ---- Overlay & decision feed ----


def test_decision_feed_parses_session_files_and_caps_rolling_log(tmp_path: Path) -> None:
    sdir = _make_sample_session(tmp_path)
    feed = overlay.DecisionFeed(tmp_path, refresh_interval_s=0.5)
    snap = feed.poll("hero", sdir, now=1.0)
    assert snap.character_name == "Urzara"
    assert snap.level == 14
    assert snap.alignment == "Lawful Good"
    assert snap.build_id == 408
    assert snap.active_quest == "Through the Fringe of Madness"
    assert snap.location == "The Fringe"
    assert snap.gold == 4200
    assert snap.hp == 375.0
    assert snap.uptime_s == pytest.approx(425.0)
    assert "Improve disposition" in snap.plan_step
    assert len(snap.decisions) == 8
    assert snap.decisions[0].turn == 19
    assert snap.decisions[0].outcome == "cell_changed"
    # Stat-cache poll within refresh window returns cached object unchanged.
    assert feed.poll("hero", sdir, now=1.1) is snap
    # Decisions from p_win/tier are formatted.
    assert any("p=78%" in d.metric for d in snap.decisions)


def test_overlay_compositor_layouts_and_slates_exact_1080p(tmp_path: Path) -> None:
    sdir = _make_sample_session(tmp_path)
    snap = overlay.DecisionFeed(tmp_path).poll("hero", sdir, force=True)
    game = _solid_game_frame(1440, 1080, (25, 110, 60))

    comp = overlay.OverlayCompositor(
        canvas_width=1920, canvas_height=1080, game_width=1440, game_height=1080,
        overlay_enabled=True, overlay_layout="sidebar",
    )
    sidebar_out = comp.compose(game, snap)
    assert sidebar_out.shape == (1080, 1920, 3) and sidebar_out.dtype == np.uint8
    # Left 1440px preserves exact game frame pixels (zero HUD occlusion).
    assert np.array_equal(sidebar_out[:, :1440], game)
    # Right 480px contains rendered panel text (multiple colors beyond flat BG).
    assert sidebar_out[:, 1440:].std() > 15.0

    comp.update_config(overlay_enabled=True, overlay_layout="hud")
    hud_out = comp.compose(_solid_game_frame(1920, 1080, (25, 110, 60)), snap)
    assert hud_out.shape == (1080, 1920, 3)
    # Top-right card modifies pixels vs pure game frame; bottom-left stays untouched.
    assert not np.array_equal(hud_out[:300, 1400:], np.full((300, 520, 3), (25, 110, 60), dtype=np.uint8))
    assert np.all(hud_out[950:, :200] == np.array([25, 110, 60], dtype=np.uint8))

    comp.update_config(overlay_enabled=False, overlay_layout="sidebar")
    clean_out = comp.compose(game, snap)
    assert clean_out.shape == (1080, 1920, 3)
    # Pillarboxed 4:3 cleanly centered on 1920x1080 without text panel.
    assert np.array_equal(clean_out[:, 240:1680], game)
    assert np.all(clean_out[:, :200] == np.array(overlay.BG_GAME, dtype=np.uint8))

    comp.update_config(overlay_enabled=True, overlay_layout="sidebar")
    cold_slate = comp.render_slate("Resuming Urzara (hero)...", subtext="Connecting", snapshot=snap)
    assert cold_slate.shape == (1080, 1920, 3) and cold_slate.std() > 10.0
    trans_slate = comp.render_slate(
        "Loading next session...", subtext="Swapping PID", snapshot=snap, last_game_frame=game
    )
    assert trans_slate.shape == (1080, 1920, 3)
    # Left region is dimmed relative to the original game frame.
    assert trans_slate[:100, :100].mean() < game[:100, :100].mean()


def test_windowed_capture_resizes_without_pillow_and_preserves_aspect(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    comp = overlay.OverlayCompositor()
    comp.compose(_solid_game_frame(1440, 1080, (10, 20, 30)))

    def slow_path(*args, **kwargs):
        pytest.fail("full-frame Pillow resize on the broadcast path")

    monkeypatch.setattr(overlay.Image.Image, "resize", slow_path)
    game = _solid_game_frame(1388, 1041, (200, 20, 10))
    game[:, 694:] = (8, 140, 83)
    first = comp.compose(game)
    assert first.shape == (1080, 1920, 3) and first.flags.c_contiguous
    assert tuple(first[0, 0]) == (200, 20, 10)
    assert tuple(first[-1, 1439]) == (8, 140, 83)
    other = comp.compose(_solid_game_frame(800, 450, (30, 90, 150)))
    assert tuple(other[134, 720]) == overlay.BG_GAME
    assert tuple(other[135, 720]) == (30, 90, 150)
    assert tuple(other[945, 720]) == overlay.BG_GAME

    # BGRA direct path must preserve exact channel ordering (B, G, R, A) without Pillow resize.
    dst_bgra = np.zeros((1080, 1920, 4), dtype=np.uint8)
    game_bgra = np.zeros((480, 640, 4), dtype=np.uint8)
    game_bgra[:] = [10, 20, 200, 255]  # B=10, G=20, R=200
    comp.compose_bgra_into(dst_bgra, game_bgra)
    assert tuple(dst_bgra[540, 720, :3]) == (10, 20, 200)


def test_dirty_rect_timer_update_and_transition_slate_cache(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from dataclasses import replace

    sdir = _make_sample_session(tmp_path)
    base = overlay.DecisionFeed(tmp_path).poll("hero", sdir, force=True)
    snap1 = replace(base, uptime_s=425.0, engine_uptime_s=100.0)
    snap2 = replace(base, uptime_s=426.0, engine_uptime_s=101.0)
    assert snap1.static_key() == snap2.static_key()
    assert snap1.timer_key() != snap2.timer_key()

    comp = overlay.OverlayCompositor(overlay_enabled=True, overlay_layout="sidebar")
    sb1 = comp._sidebar_rgb(480, snap1)

    orig_rrect = overlay.ImageDraw.ImageDraw.rounded_rectangle
    rrect_calls = 0

    def spy_rrect(self, *args, **kwargs):
        nonlocal rrect_calls
        rrect_calls += 1
        return orig_rrect(self, *args, **kwargs)

    monkeypatch.setattr(overlay.ImageDraw.ImageDraw, "rounded_rectangle", spy_rrect)
    sb2 = comp._sidebar_rgb(480, snap2)
    assert rrect_calls == 0  # dirty-rect timer patch skipped full sidebar rebuild
    assert not np.array_equal(sb1, sb2)

    # HUD card also uses dirty-rect timer update.
    comp.update_config(overlay_layout="hud")
    hud1, _, _ = comp._hud_card_rgba(snap1)
    rrect_calls = 0
    hud2, _, _ = comp._hud_card_rgba(snap2)
    assert rrect_calls == 0
    assert not np.array_equal(hud1, hud2)

    # Transition slate caches dimmed frame + badge across repeated ticks.
    comp.update_config(overlay_layout="sidebar")
    game = _solid_game_frame(1440, 1080, (40, 90, 150))
    t1 = comp.render_slate("Loading next session...", "Reattaching", snap1, last_game_frame=game)
    rrect_calls = 0
    t2 = comp.render_slate("Loading next session...", "Reattaching", snap1, last_game_frame=game)
    assert rrect_calls == 0
    assert np.array_equal(t1, t2)


# ---- Settings, auth, redaction & OAuth refresh ----


def test_settings_defaults_validation_and_redaction(tmp_path: Path) -> None:
    defaults = twitch.load_twitch_settings(tmp_path)
    assert defaults == twitch.TwitchSettings()
    assert defaults.ingest_url == "rtmps://live.twitch.tv:443/app"
    assert (defaults.canvas_width, defaults.canvas_height) == (1920, 1080)
    assert (defaults.game_width, defaults.game_height) == (1440, 1080)
    assert defaults.fps == 30 and defaults.bitrate_kbps == 6000 and defaults.overlay_layout == "sidebar"

    twitch.settings_path(tmp_path).parent.mkdir(parents=True, exist_ok=True)
    twitch.settings_path(tmp_path).write_text(
        json.dumps(
            {
                "career": "hero",
                "enabled": True,
                "fps": 45,
                "bitrate_kbps": 99999,
                "canvas_width": 1921,
                "overlay_layout": "bogus",
            }
        ),
        encoding="utf-8",
    )
    loaded = twitch.load_twitch_settings(tmp_path)
    assert loaded.career == "hero" and loaded.enabled is True
    assert loaded.fps == 30 and loaded.bitrate_kbps == 8000
    assert loaded.canvas_width == 1920 and loaded.overlay_layout == "sidebar"

    auth = twitch.TwitchAuth(
        auth_mode="oauth",
        client_id="cid123",
        access_token="tok_access_secret",
        refresh_token="tok_refresh_secret",
        stream_key="live_99999_supersecretkey",
    )
    raw = (
        f"open failed rtmps://live.twitch.tv:443/app/{auth.stream_key} "
        f"Bearer {auth.access_token} rf={auth.refresh_token}"
    )
    redacted = twitch.redact_secrets(raw, auth)
    for secret in auth.secret_values():
        assert secret not in redacted
    assert "<redacted>" in redacted
    # Also redact unknown RTMP stream keys via regex fallback.
    assert "live_other_key" not in twitch.redact_secrets("rtmp://host/app/live_other_key failed")


def test_oauth_refresh_fetches_stream_key_and_saves_auth(tmp_path: Path) -> None:
    calls: list[str] = []

    def fake_opener(req, timeout=15):
        calls.append(req.full_url)
        if "oauth2/token" in req.full_url:
            body = {"access_token": "new_access_tok", "refresh_token": "new_refresh_tok", "expires_in": 3600}
        elif "/helix/users" in req.full_url:
            body = {"data": [{"id": "42", "login": "tester", "display_name": "Tester"}]}
        elif "/helix/streams/key" in req.full_url:
            body = {"data": [{"stream_key": "live_42_fetchedkey"}]}
        else:
            raise AssertionError(f"unexpected URL {req.full_url}")
        return io.BytesIO(json.dumps(body).encode("utf-8"))

    auth = twitch.TwitchAuth(
        auth_mode="oauth",
        client_id="cid_abc",
        access_token="old_tok",
        refresh_token="old_refresh",
        expires_at=100.0,
    )
    updated = twitch.refresh_oauth_stream_key(auth, tmp_path, opener=fake_opener, now_ts=500.0)
    assert updated.stream_key == "live_42_fetchedkey"
    assert updated.access_token == "new_access_tok"
    assert updated.broadcaster_id == "42"
    assert any("oauth2/token" in u for u in calls)
    assert any("/helix/users" in u for u in calls)
    assert any("/helix/streams/key" in u for u in calls)
    saved = twitch.load_twitch_auth(tmp_path)
    assert saved.stream_key == "live_42_fetchedkey"
    if os.name != "nt":
        assert stat.S_IMODE(twitch.auth_path(tmp_path).stat().st_mode) == 0o600


# ---- Lock-free SHM tap ----


@windows_only
def test_shared_frame_tap_coexists_with_reader_mutex_and_preserves_request() -> None:
    pid = 999911  # synthetic unused PID namespace for SHM unit test
    ctl_map = mmap.mmap(-1, frames.CONTROL_SIZE, tagname=f"Local\\vibqa_live_{pid}")
    width, height = 64, 32
    stride = (frames.PIXEL_OFFSET + width * height * 4 + 4095) & ~4095
    data_map = mmap.mmap(-1, stride * 3, tagname=f"Local\\vibqa_live_{pid}_1")
    reader_mutex = frames._k32.CreateMutexW(None, False, f"Local\\vibqa_live_{pid}_reader")
    assert reader_mutex
    try:
        struct.pack_into("<IIqq", ctl_map, 0, frames.MAGIC, frames.VERSION, pid, 10_000_000)
        # Simulate an active #ai WebUI viewer asking for 60 fps and 720p cap.
        future_qpc = frames.qpc() + 50_000_000
        struct.pack_into("<qii", ctl_map, frames.WANT_UNTIL, future_qpc, 60, 720)
        struct.pack_into("<iiq", ctl_map, frames.DATA_GEN, 1, 3, stride)

        tap = twitch.SharedFrameTap(pid)
        try:
            # Must succeed even though _reader mutex is already held!
            tap.refresh_request(target_fps=30, canvas_height=1080, seconds=1.5)
            got_until, got_fps, got_h = struct.unpack_from("<qii", ctl_map, frames.WANT_UNTIL)
            assert got_fps == 60  # did not lower the 60 fps request
            assert got_h == 1080  # raised 720 cap to avoid downscaling below 1080p
            assert got_until >= future_qpc

            # Write frame seq=1 as BGRA (format 44) and read back as RGB.
            slot = 0
            struct.pack_into("<3q4I", data_map, slot, 1, 100, 1, width, height, width * 4, 44)
            px = np.zeros((height, width, 4), dtype=np.uint8)
            px[:] = [10, 20, 200, 255]  # B=10, G=20, R=200
            data_map[slot + frames.PIXEL_OFFSET : slot + frames.PIXEL_OFFSET + px.nbytes] = px.tobytes()
            struct.pack_into("<q", ctl_map, frames.PUBLISHED, 1)

            out = tap.read_frame(0)
            assert out is not None
            seq, rgb = out
            assert seq == 1 and rgb.shape == (height, width, 3)
            assert tuple(rgb[0, 0]) == (200, 20, 10)

            # Sequential double-buffered BGRA reads must not overwrite the prior returned buffer.
            struct.pack_into("<3q4I", data_map, stride, 2, 200, 2, width, height, width * 4, 44)
            px2 = np.zeros((height, width, 4), dtype=np.uint8)
            px2[:] = [5, 150, 30, 255]
            data_map[stride + frames.PIXEL_OFFSET : stride + frames.PIXEL_OFFSET + px2.nbytes] = px2.tobytes()
            struct.pack_into("<q", ctl_map, frames.PUBLISHED, 2)
            out2 = tap.read_frame_bgra(1)
            assert out2 is not None and out2[0] == 2
            assert tuple(out2[1][0, 0, :3]) == (5, 150, 30)
            assert tuple(rgb[0, 0]) == (200, 20, 10)

            struct.pack_into("<3q4I", data_map, stride * 2, 3, 300, 3, width, height, width * 4, 44)
            px3 = np.zeros((height, width, 4), dtype=np.uint8)
            px3[:] = [77, 88, 99, 255]
            off3 = stride * 2 + frames.PIXEL_OFFSET
            data_map[off3 : off3 + px3.nbytes] = px3.tobytes()
            struct.pack_into("<q", ctl_map, frames.PUBLISHED, 3)
            out3 = tap.read_frame_bgra(2)
            assert out3 is not None and out3[0] == 3
            assert tuple(out3[1][0, 0, :3]) == (77, 88, 99)
            assert tuple(out2[1][0, 0, :3]) == (5, 150, 30)
        finally:
            tap.close()

        # Closing the tap must NOT zero WANT_UNTIL (WebUI viewer stays active).
        after_until = struct.unpack_from("<q", ctl_map, frames.WANT_UNTIL)[0]
        assert after_until >= future_qpc
    finally:
        frames._k32.CloseHandle(reader_mutex)
        data_map.close()
        ctl_map.close()


# ---- End-to-end muxing (.mp4 and .flv) with PID rollover & twitch_stop ----


class _FakeFrameTap:
    def __init__(self, pid: int, color: tuple[int, int, int]) -> None:
        self.pid = pid
        self.color = color
        self.seq = 0
        self.closed = False

    def running(self) -> bool:
        return True

    def failed(self) -> bool:
        return False

    def refresh_request(self, target_fps: int, canvas_height: int, seconds: float = 1.5) -> None:
        pass

    def read_frame(self, after_seq: int) -> tuple[int, np.ndarray] | None:
        self.seq += 1
        return self.seq, _solid_game_frame(1440, 1080, self.color)

    def close(self) -> None:
        self.closed = True


class _FakeSoundTap:
    def __init__(self, pid: int, freq_hz: float) -> None:
        self.pid = pid
        self.freq_hz = freq_hz
        self.pos = 0

    def refresh_request(self, seconds: float = 1.5) -> None:
        pass

    def poll(self, now_qpc: int) -> np.ndarray | None:
        n = 1600
        t = (self.pos + np.arange(n)) / frames.SOUND_RATE
        self.pos += n
        wave = (8000.0 * np.sin(2.0 * np.pi * self.freq_hz * t)).astype(np.int16)
        return np.stack([wave, wave], axis=1)

    def close(self) -> None:
        pass


def _assert_av_stream_ok(path: Path) -> None:
    assert path.is_file() and path.stat().st_size > 10_000
    with av.open(str(path)) as container:
        assert len(container.streams.video) == 1
        assert len(container.streams.audio) == 1
        vs = container.streams.video[0]
        as_ = container.streams.audio[0]
        assert vs.codec_context.name == "h264"
        assert (vs.codec_context.width, vs.codec_context.height) == (1920, 1080)
        assert as_.codec_context.name == "aac"
        assert as_.codec_context.sample_rate == 48000
        assert as_.codec_context.channels == 2

        v_dts: list[int] = []
        v_pts: list[int] = []
        a_dts: list[int] = []
        for pkt in container.demux():
            if pkt.dts is None:
                continue
            if pkt.stream.index == vs.index:
                v_dts.append(pkt.dts)
                if pkt.pts is not None:
                    v_pts.append(pkt.pts)
            elif pkt.stream.index == as_.index:
                a_dts.append(pkt.dts)
        assert len(v_dts) >= 20
        assert len(a_dts) >= 20
        assert all(b > a for a, b in zip(v_dts, v_dts[1:], strict=False))
        assert all(b > a for a, b in zip(a_dts, a_dts[1:], strict=False))
        assert all(d >= 0 for d in v_dts)
        assert len(set(v_pts)) == len(v_pts)


def test_stream_output_codec_options_eager_open_and_gop_after_skip(tmp_path: Path) -> None:
    out_file = tmp_path / "gop_skip.flv"
    out = twitch.StreamOutput(
        out_file,
        canvas_width=640,
        canvas_height=360,
        fps=30,
        bitrate_kbps=3000,
        audio_bitrate_kbps=160,
        encoder_pref="libx264",
    )
    try:
        assert out._v_stream.codec_context.is_open
        assert out._a_stream.codec_context.is_open
        # All codec options were consumed by avcodec_open2 (zero unused options) and bitrate stayed intact.
        assert out._v_stream.codec_context.options == {}
        assert out._v_stream.codec_context.bit_rate == 3_000_000
        out.canvas_bgra[:] = [40, 80, 120, 255]
        f = out.convert_canvas_bgra()
        # Simulate a frame skip right across frame_idx=60 (gop=60) -> frame 62 must still force IDR!
        for idx in (0, 1, 2, 58, 59, 62, 63):
            out.encode_video_frame(f, idx)
    finally:
        out.close()
    with av.open(str(out_file), format="flv") as dc:
        keys = [p.pts for p in dc.demux(dc.streams.video[0]) if p.dts is not None and p.is_keyframe]
    assert len(keys) >= 2
    assert keys[0] == 0
    assert keys[1] > 1900  # ~2067 ms (frame 62) forced IDR even though 60 was skipped


def test_nvenc_candidate_has_no_bitrate_clobber_or_sync_stall(tmp_path: Path) -> None:
    # Inspect real h264_nvenc codec context if GPU is present, otherwise skip cleanly.
    out_file = tmp_path / "nvenc_check.flv"
    try:
        out = twitch.StreamOutput(
            out_file,
            canvas_width=640,
            canvas_height=360,
            fps=30,
            bitrate_kbps=6000,
            audio_bitrate_kbps=160,
            encoder_pref="h264_nvenc",
        )
    except RuntimeError:
        pytest.skip("h264_nvenc unavailable on this host")
    try:
        ctx = out._v_stream.codec_context
        assert ctx.is_open
        assert ctx.options == {}
        assert ctx.bit_rate == 6_000_000
        assert ctx.pix_fmt == "nv12"
        assert ctx.max_b_frames == 2
        out.canvas_bgra[:] = [20, 40, 60, 255]
        out.encode_video_frame(out.convert_canvas_bgra(), 0)
    finally:
        out.close()


@pytest.mark.parametrize("ext", [".mp4", ".flv"])
def test_end_to_end_muxing_with_pid_rollover(tmp_path: Path, ext: str) -> None:
    sdir = _make_sample_session(tmp_path)
    out_file = tmp_path / f"twitch_test{ext}"
    start = time.monotonic()
    taps_seen: list[int] = []

    def discover(_root: Path, _career: str) -> tuple[int | None, Path | None]:
        elapsed = time.monotonic() - start
        if elapsed < 0.7:
            return 1001, sdir
        if elapsed < 1.0:
            return None, sdir  # simulated handover gap -> dimmed transition slate
        return 1002, sdir

    def make_video(pid: int) -> _FakeFrameTap:
        taps_seen.append(pid)
        return _FakeFrameTap(pid, (30, 90, 180) if pid == 1001 else (180, 60, 40))

    def make_sound(pid: int) -> _FakeSoundTap:
        return _FakeSoundTap(pid, 440.0 if pid == 1001 else 660.0)

    rc = twitch.run_broadcaster(
        tmp_path,
        career_override="hero",
        output_file=out_file,
        duration_s=1.8,
        encoder_pref="libx264",
        fps_override=30,
        frame_tap_factory=make_video,
        sound_tap_factory=make_sound,
        discover_fn=discover,
    )
    assert rc == 0
    assert 1001 in taps_seen and 1002 in taps_seen
    # Local --output-file mode must NOT write global daemon state.
    assert not twitch.state_path(tmp_path).exists()
    _assert_av_stream_ok(out_file)


def test_cli_output_file_and_twitch_stop_shutdown(tmp_path: Path) -> None:
    _make_sample_session(tmp_path)
    out_file = tmp_path / "cli_out.mp4"
    env = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1] / "src")}
    proc = subprocess.Popen(
        [
            sys.executable, "-m", "vibqa.live.twitch",
            "--root", str(tmp_path),
            "--career", "hero",
            "--output-file", str(out_file),
            "--encoder", "libx264",
            "--duration-s", "10",
        ],
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    deadline = time.monotonic() + 20.0
    while not out_file.exists() and proc.poll() is None and time.monotonic() < deadline:
        time.sleep(0.05)
    time.sleep(1.5)  # of recording: on a busy machine the start alone took most of a fixed wait
    sentinel = twitch.stop_sentinel_path(tmp_path)
    sentinel.parent.mkdir(parents=True, exist_ok=True)
    sentinel.write_text("stop\n", encoding="utf-8")
    t0 = time.monotonic()
    rc = proc.wait(timeout=5)
    elapsed = time.monotonic() - t0
    assert rc == 0, proc.stderr.read().decode("utf-8", errors="replace")
    assert elapsed < 2.5
    assert not sentinel.exists()
    _assert_av_stream_ok(out_file)


def test_daemon_writes_state_redacts_error_and_stops_cleanly(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _make_sample_session(tmp_path)
    twitch.save_twitch_settings(tmp_path, twitch.TwitchSettings(career="hero", enabled=True, fps=30))
    twitch.save_twitch_auth(tmp_path, twitch.TwitchAuth(stream_key="live_secret_daemon_key"))
    fake_out = tmp_path / "daemon_sink.flv"
    monkeypatch.setattr(twitch, "_build_rtmp_url", lambda _ingest, _key: str(fake_out))
    # Avoid colliding with any real host daemon mutex during tests.
    monkeypatch.setattr(twitch, "MUTEX_NAME", f"Local\\vibqa_twitch_test_{os.getpid()}")

    def stop_soon() -> None:
        time.sleep(0.8)
        sentinel = twitch.stop_sentinel_path(tmp_path)
        sentinel.parent.mkdir(parents=True, exist_ok=True)
        sentinel.write_text("stop\n", encoding="utf-8")

    stopper = threading.Thread(target=stop_soon, daemon=True)
    stopper.start()
    rc = twitch.run_broadcaster(
        tmp_path,
        encoder_pref="libx264",
        frame_tap_factory=_FakeFrameTap,
        sound_tap_factory=lambda pid: _FakeSoundTap(pid, 440.0),
        discover_fn=lambda _r, _c: (None, tmp_path / "ai_sessions" / "hero_001"),
    )
    stopper.join(timeout=2)
    assert rc == 0
    assert not twitch.stop_sentinel_path(tmp_path).exists()
    st = json.loads(twitch.state_path(tmp_path).read_text(encoding="utf-8"))
    assert st["state"] == "stopped"
    assert st["career"] == "hero"
    assert st["frames_sent"] > 0
    assert st["encoder"] == "libx264"
    assert "live_secret_daemon_key" not in json.dumps(st)
    for key in (
        "pid", "pid_started", "state", "career", "session_id", "character_name", "game_pid",
        "started_at", "uptime_s", "frames_sent", "dropped_frames",
        "encode_dropped_frames", "network_dropped_frames", "actual_fps", "actual_kbps",
        "frame_ms_p50", "frame_ms_p95", "mux_queue_depth", "source_width", "source_height",
        "encoder", "canvas_width", "canvas_height", "fps", "bitrate_kbps", "sound_active",
        "holding_slate", "last_error", "updated_at",
    ):
        assert key in st


# ---- Per-career hi-res & music launch overrides ----


def test_career_command_applies_twitch_overrides_only_to_target_career(tmp_path: Path) -> None:
    sroot = tmp_path / "ai_sessions"
    knight = json.loads((career.CHARACTERS / "knight.json").read_text(encoding="utf-8"))
    ctx = sroot / "_careers" / "hero" / "context" / "hero_001.json"
    other_ctx = sroot / "_careers" / "other" / "context" / "other_001.json"

    twitch.save_twitch_settings(
        tmp_path,
        twitch.TwitchSettings(
            career="hero",
            enabled=False,
            prepare_career=True,
            overlay_layout="sidebar",
            game_width=1440,
            game_height=1080,
            canvas_width=1920,
            canvas_height=1080,
            music_enabled=True,
        ),
    )
    hero_argv = career.command(career.fresh("hero", "knight", 7), knight, "hero_001", ctx)
    assert hero_argv[hero_argv.index("--width") + 1] == "1440"
    assert hero_argv[hero_argv.index("--height") + 1] == "1080"
    assert "--music" in hero_argv

    other_argv = career.command(career.fresh("other", "knight", 7), knight, "other_001", other_ctx)
    assert "--width" not in other_argv and "--height" not in other_argv and "--music" not in other_argv

    # HUD layout uses canvas dimensions; music_enabled=False omits --music.
    twitch.save_twitch_settings(
        tmp_path,
        twitch.TwitchSettings(
            career="hero",
            enabled=True,
            prepare_career=False,
            overlay_layout="hud",
            canvas_width=1920,
            canvas_height=1080,
            music_enabled=False,
        ),
    )
    hud_argv = career.command(career.fresh("hero", "knight", 7), knight, "hero_002", ctx, sessions_root=sroot)
    assert hud_argv[hud_argv.index("--width") + 1] == "1920"
    assert hud_argv[hud_argv.index("--height") + 1] == "1080"
    assert "--music" not in hud_argv

    # Disabled and not preparing -> keep default 640x480 and no music.
    twitch.save_twitch_settings(
        tmp_path,
        twitch.TwitchSettings(career="hero", enabled=False, prepare_career=False, music_enabled=True),
    )
    off_argv = career.command(career.fresh("hero", "knight", 7), knight, "hero_003", ctx, sessions_root=sroot)
    assert "--width" not in off_argv and "--height" not in off_argv and "--music" not in off_argv


def test_session_ini_overrides_and_cli_flags() -> None:
    assert ("Audio", "bMusicEnabled", "0") in session.play_ini_overrides()
    assert ("Audio", "bMusicEnabled", "1") in session.play_ini_overrides(music_enabled=True)
    assert session.PlayOptions().music_enabled is False
    assert (session.PlayOptions().width, session.PlayOptions().height) == (640, 480)

    import argparse

    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="cmd", required=True)
    cli.add_play_parser(sub)
    parsed = parser.parse_args(
        ["play", "start", "--build-id", "408", "--width", "1440", "--height", "1080", "--music"]
    )
    assert (parsed.width, parsed.height, parsed.music) == (1440, 1080, True)
    defaults = parser.parse_args(["play", "start", "--build-id", "408"])
    assert (defaults.width, defaults.height, defaults.music) == (640, 480, False)


def test_decision_feed_engine_uptime_and_pid_reuse_guard(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    sdir = _make_sample_session(tmp_path)
    game_path = tmp_path / "ai_sessions" / "_careers" / "hero" / "game.json"
    since_ts = 1_798_638_589.0  # 2026-12-30T13:49:49+00:00
    born_ticks = int(since_ts * 10_000_000) + overlay._WIN_EPOCH_100NS
    game_path.write_text(
        json.dumps({"pid": 30260, "born": born_ticks, "since": "2026-12-30T13:49:49+00:00"}),
        encoding="utf-8",
    )

    # Exact (pid, born) match uses game.json since timestamp.
    monkeypatch.setattr(
        overlay, "probe_process", lambda pid: ("alive", born_ticks) if pid == 30260 else ("dead", None)
    )
    feed = overlay.DecisionFeed(tmp_path, refresh_interval_s=0.5)
    snap = feed.poll("hero", sdir, force=True, game_pid=30260, wall_now=since_ts + 3725.0)
    assert snap.engine_uptime_s == pytest.approx(3725.0)
    assert snap.uptime_s == pytest.approx(425.0)
    assert overlay._timer_labels(snap) == ("Played 7m 05s", "Engine 1h 02m 05s")

    # Dead process returns 0.0 (never a stale timer).
    monkeypatch.setattr(overlay, "probe_process", lambda _pid: ("dead", None))
    dead_snap = feed.poll("hero", sdir, force=True, game_pid=30260, wall_now=since_ts + 4000.0)
    assert dead_snap.engine_uptime_s == 0.0

    # Without game.json, Windows FILETIME birth timestamp provides exact elapsed runtime.
    game_path.unlink()
    newer_born = int((since_ts + 100.0) * 10_000_000) + overlay._WIN_EPOCH_100NS
    monkeypatch.setattr(overlay, "probe_process", lambda _pid: ("alive", newer_born))
    monkeypatch.setattr(overlay.sys, "platform", "win32")
    filetime_snap = overlay.DecisionFeed(tmp_path).poll(
        "hero", sdir, force=True, game_pid=40001, wall_now=since_ts + 400.0
    )
    assert filetime_snap.engine_uptime_s == pytest.approx(300.0)

    # Mismatched born in game.json (PID reused) must ignore game.json since timestamp.
    game_path.write_text(
        json.dumps({"pid": 40001, "born": born_ticks, "since": "2026-12-30T13:49:49+00:00"}),
        encoding="utf-8",
    )
    reuse_snap = overlay.DecisionFeed(tmp_path).poll(
        "hero", sdir, force=True, game_pid=40001, wall_now=since_ts + 400.0
    )
    assert reuse_snap.engine_uptime_s == pytest.approx(300.0)


def test_overlay_compositor_renders_engine_timer_and_invalidates_cache(tmp_path: Path) -> None:
    from dataclasses import replace

    sdir = _make_sample_session(tmp_path)
    base_snap = overlay.DecisionFeed(tmp_path).poll("hero", sdir, force=True)
    snap_zero = replace(base_snap, uptime_s=266_551.0, engine_uptime_s=0.0)
    snap_live = replace(base_snap, uptime_s=266_551.0, engine_uptime_s=27_668.0)
    snap_tick = replace(base_snap, uptime_s=266_551.0, engine_uptime_s=27_669.0)
    assert snap_live.display_key() != snap_zero.display_key()
    assert snap_tick.display_key() != snap_live.display_key()

    game_sb = _solid_game_frame(1440, 1080, (25, 110, 60))
    comp = overlay.OverlayCompositor(
        canvas_width=1920, canvas_height=1080, game_width=1440, game_height=1080,
        overlay_enabled=True, overlay_layout="sidebar",
    )
    sb_zero = comp.compose(game_sb, snap_zero)
    sb_live = comp.compose(game_sb, snap_live)
    assert sb_live.shape == (1080, 1920, 3) and sb_live.dtype == np.uint8
    assert not np.array_equal(sb_zero[:, 1440:], sb_live[:, 1440:])

    comp.update_config(overlay_enabled=True, overlay_layout="hud")
    game_hud = _solid_game_frame(1920, 1080, (25, 110, 60))
    hud_zero = comp.compose(game_hud, snap_zero)
    hud_live = comp.compose(game_hud, snap_live)
    assert hud_live.shape == (1080, 1920, 3) and hud_live.dtype == np.uint8
    assert not np.array_equal(hud_zero[:300, 1400:], hud_live[:300, 1400:])
