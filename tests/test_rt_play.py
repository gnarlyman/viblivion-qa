"""End-to-end unit and integration tests for `vibqa.rt_play` and WebUI Provider/Token Vault routes."""

from __future__ import annotations

import ctypes
import io
import json
import os
from pathlib import Path
from types import SimpleNamespace

import httpx
import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from vibqa.config import load_config
from vibqa.db import Database
from vibqa.rt_play import runner as rt_runner
from vibqa.rt_play.blackboard import StrategicBlackboard
from vibqa.rt_play.broker import InferenceBroker
from vibqa.rt_play.flight_recorder import FlightRecorder
from vibqa.rt_play.intents import CuriosityMemory, enumerate_intents
from vibqa.rt_play.motor import MotorController
from vibqa.rt_play.providers import ProviderExecutor, provider_readiness
from vibqa.rt_play.repro_packager import IncidentPackager
from vibqa.rt_play.runner import _read_stop_requested
from vibqa.rt_play.shm_bridge import (
    DIK_F5_QUICKSAVE,
    DIK_LSHIFT_RUN,
    DIK_SPACE_ACTIVATE,
    DIK_W,
    FLAG_ENTERED_WORLD,
    FLAG_SAMPLE_VALID,
    FLAG_WORLD_ANCHORED,
    MOUSE_RIGHT,
    RT_OBS_OFFSET,
    TAP_KEY,
    TAP_REQUEST_QUIT,
    CapturedVideoFrame,
    RtHeaderStruct,
    RtStreamBridge,
    RtTapCmdStruct,
    adaptive_video_target,
)
from vibqa.rt_play.watchdog import QaWatchdog, WatchdogThresholds
from vibqa.web import ai, ai_start, provider_settings

HEADERS = {"X-Vibqa-Action": "play"}


def _make_jpeg(color: tuple[int, int, int] = (40, 90, 160), size: tuple[int, int] = (320, 240)) -> bytes:
    im = Image.new("RGB", size, color)
    buf = io.BytesIO()
    im.save(buf, format="JPEG", quality=75)
    return buf.getvalue()


def test_shm_abi_offsets_and_controls():
    assert ctypes.sizeof(RtTapCmdStruct) == 16
    assert ctypes.sizeof(RtHeaderStruct) == 1024
    assert RtHeaderStruct.obs_gen.offset == 72
    assert RtHeaderStruct.ctrl_seq.offset == 256
    assert RtHeaderStruct.taps.offset == 512

    bridge = RtStreamBridge.from_buffer(pid=9999)
    bridge.hdr.main_beat = 420
    bridge.hdr.world_frame = 180
    bridge.hdr.flags = FLAG_WORLD_ANCHORED | FLAG_ENTERED_WORLD | FLAG_SAMPLE_VALID
    bridge.hdr.mode = 1
    bridge.hdr.cell_id = 0x00009777
    bridge.hdr.pos[0], bridge.hdr.pos[1], bridge.hdr.pos[2] = 100.0, 200.0, 50.0
    bridge.hdr.hp, bridge.hdr.max_hp = 85.0, 100.0

    fast = bridge.read_fast()
    assert fast.valid and fast.entered_world
    assert fast.cell_id == 0x00009777
    assert fast.pos == (100.0, 200.0, 50.0)

    # Test seqlock JSON read + cached possessions hydration
    payload1 = json.dumps(
        {"seq": 1, "nearby": [{"ref": "0x000226A2", "form_type": 24}], "possessions": {"gold": 55}}
    ).encode()
    ctypes.memmove(bridge._addr + RT_OBS_OFFSET, payload1, len(payload1))
    bridge.hdr.obs_len = len(payload1)
    bridge.hdr.obs_gen = 2
    obs1 = bridge.read_json_obs()
    assert obs1 is not None and obs1["possessions"] == {"gold": 55}

    payload2 = json.dumps({"seq": 2, "nearby": [], "possessions_cached": True}).encode()
    ctypes.memmove(bridge._addr + RT_OBS_OFFSET, payload2, len(payload2))
    bridge.hdr.obs_len = len(payload2)
    bridge.hdr.obs_gen = 4
    obs2 = bridge.read_json_obs()
    assert obs2 is not None and obs2["possessions"] == {"gold": 55}

    # Virtual controller bitmasks + tap ring wraparound
    logged: list[tuple[int, str]] = []
    bridge.input_audit_hook = lambda wf, line: logged.append((wf, line))
    bridge.set_controls(
        held_diks={DIK_W, DIK_LSHIFT_RUN, 70},
        held_mouse_buttons={MOUSE_RIGHT},
        mouse_dx=15,
        mouse_dy=-4,
    )
    assert bridge.hdr.held_dik_lo & (1 << DIK_W)
    assert bridge.hdr.held_dik_hi & (1 << (70 - 64))
    assert bridge.hdr.held_mouse_mask == (1 << MOUSE_RIGHT)
    assert bridge.hdr.accum_mouse_dx == 15
    assert bridge.hdr.accum_mouse_dy == -4

    for _ in range(36):
        seq = bridge.tap_key(DIK_SPACE_ACTIVATE, hold_frames=3)
    assert seq == 36
    slot = bridge.hdr.taps[36 & 31]
    assert slot.seq == 36 and slot.kind == TAP_KEY and slot.arg0 == DIK_SPACE_ACTIVATE
    q_seq = bridge.request_quit()
    assert bridge.hdr.taps[q_seq & 31].kind == TAP_REQUEST_QUIT
    assert len(logged) >= 37

    assert adaptive_video_target(1) == (10, 480)
    assert adaptive_video_target(6) == (6, 360)
    assert adaptive_video_target(12) == (4, 360)


def test_flight_recorder_and_watchdog_incident_bundles(tmp_path, monkeypatch):
    saves_dir = tmp_path / "sandbox" / "Saves"
    saves_dir.mkdir(parents=True)
    session_dir = tmp_path / "session_rt1"

    rec = FlightRecorder(
        session_dir,
        session_id="session_rt1",
        goal_id="soak_explore",
        goal_text="QA Soak",
        decision_provider="gemini-decision",
        decision_model="gemini-decision-2",
        planner_provider="agy-cli",
        planner_model="Gemini Neon (High)",
        sandbox_saves_dir=saves_dir,
        checkpoint_interval_s=15.0,
    )
    bridge = RtStreamBridge.from_buffer(pid=4444)
    bridge.input_audit_hook = rec.record_input_line
    bridge.hdr.flags = FLAG_WORLD_ANCHORED | FLAG_ENTERED_WORLD | FLAG_SAMPLE_VALID
    bridge.hdr.mode = 1
    bridge.hdr.world_frame = 600
    bridge.hdr.cell_id = 0x00009777
    bridge.hdr.pos[0], bridge.hdr.pos[1], bridge.hdr.pos[2] = 512.0, -240.0, 128.0
    bridge.hdr.hp, bridge.hdr.max_hp = 90.0, 100.0
    bridge.hdr.target_ref = 0x000226A2
    bridge.hdr.target_form_type = 24  # DOOR

    # Push synthetic JPEG frames into the 60s RAM ring
    jpg1 = _make_jpeg((30, 110, 180))
    jpg2 = _make_jpeg((180, 70, 50))
    kf_rel = rec.push_video_frame(CapturedVideoFrame(1, 1000, 580, 320, 240, jpg1))
    rec.push_video_frame(CapturedVideoFrame(2, 2000, 600, 320, 240, jpg2))
    assert kf_rel == "frames/t0001.png"
    assert (session_dir / "frames" / "t0001.png").is_file()

    # Trigger rolling checkpoint and simulate engine writing quicksave.ess
    fast = bridge.read_fast()
    assert rec.maybe_request_rolling_checkpoint(bridge, fast, pre_door=True)
    assert bridge.hdr.taps[bridge.hdr.tap_write_seq & 31].arg0 == DIK_F5_QUICKSAVE
    qs = saves_dir / "quicksave.ess"
    qs.write_bytes(b"TES4SAVEGAME" + b"\x00" * 8192)
    old_ts = os.path.getmtime(qs) - 0.5
    os.utime(qs, (old_ts, old_ts))
    bridge.set_controls(held_diks={DIK_W}, mouse_dx=12)
    rec.record_telemetry(fast)
    ckpt = rec.newest_checkpoint()
    assert ckpt is not None and ckpt.path.is_file()

    # Test QaWatchdog: console error, visual QA 3-streak, and infinite loading hang!
    packager = IncidentPackager(
        rec,
        build_info={"id": 151, "label": "main", "git_sha": "a" * 40, "exe_path": "C:/Games/Oblivion64.exe"},
        cell_name_fn=lambda c: "Chorrol",
    )
    fake_dumps: list[Path] = []
    monkeypatch.setattr(
        "vibqa.rt_play.watchdog.freeze_dump.write",
        lambda pid, path: (path.write_bytes(b"MDMP_FAKE"), fake_dumps.append(path), True)[-1],
    )

    wd = QaWatchdog(
        packager=packager,
        sandbox_dir=tmp_path / "sandbox",
        game_pid=4444,
        thresholds=WatchdogThresholds(loading_hang_s=5.0, main_freeze_s=8.0, render_hang_s=8.0),
    )
    bridge.hdr.main_beat = 100
    assert wd.check_live(bridge.read_fast(), published_presents=10, now_mono=100.0) is None

    # 1. Harness.log console error detection
    (tmp_path / "sandbox" / "Harness.log").write_text(
        "12.340 con: Invalid reference 'ff001234'\n", encoding="utf-8"
    )
    bridge.hdr.main_beat = 101
    assert wd.check_live(bridge.read_fast(), published_presents=11, now_mono=101.0) is None
    assert any(r.kind == "console_script_error" for r in packager.records)

    # 2. Visual QA 3-frame confirmation filter (2 frames does NOT fire; 3rd frame fires!)
    f_now = bridge.read_fast()
    assert wd.observe_visual_qa({"qa_missing_asset": 0.88}, f_now, now_mono=102.0) is None
    assert wd.observe_visual_qa({"qa_missing_asset": 0.91}, f_now, now_mono=102.2) is None
    vis_inc = wd.observe_visual_qa({"qa_missing_asset": 0.93}, f_now, now_mono=102.4)
    assert vis_inc is not None and vis_inc.kind == "visual_missing_asset"

    # 3. Infinite loading screen hang (`top_menu == 1007` > 5.0s)
    bridge.hdr.mode = 2
    bridge.hdr.top_menu = 1007
    bridge.hdr.main_beat = 110
    assert wd.check_live(bridge.read_fast(), published_presents=20, now_mono=110.0) is None
    bridge.hdr.main_beat = 120
    hang_inc = wd.check_live(bridge.read_fast(), published_presents=25, now_mono=116.0)
    assert hang_inc is not None and hang_inc.fatal and hang_inc.kind == "loading_hang"
    assert (hang_inc.folder / "clip_60s.mp4").is_file()
    assert (hang_inc.folder / "pre_incident.ess").is_file()
    assert (hang_inc.folder / "repro_inputs.txt").is_file()
    repro_text = (hang_inc.folder / "standalone_repro.md").read_text(encoding="utf-8")
    assert "Oblivion64.exe" in repro_text and "000226A2" in repro_text and "Chorrol" in repro_text
    assert len(fake_dumps) == 1

    st = rec.write_status("finished", world_frame=600, stop_reason="loading_hang", verdict="incident_found")
    rec.finalize(st, {"session_id": "session_rt1", "verdict": "incident_found"})
    assert (session_dir / "timeline.html").is_file()


def test_intents_and_motor_60hz_steering():
    bridge = RtStreamBridge.from_buffer(pid=7777)
    bridge.hdr.flags = FLAG_WORLD_ANCHORED | FLAG_ENTERED_WORLD | FLAG_SAMPLE_VALID
    bridge.hdr.mode = 1
    bridge.hdr.cell_id = 0x0001FBB9
    bridge.hdr.pos[0], bridge.hdr.pos[1], bridge.hdr.pos[2] = 0.0, 0.0, 0.0
    bridge.hdr.rot[0], bridge.hdr.rot[1] = 0.0, 0.0
    bridge.hdr.hp, bridge.hdr.max_hp = 100.0, 100.0

    obs = {
        "mode": 1,
        "nearby": [
            {"ref": "0x000226A2", "base": "0x00011111", "form_type": 24, "pos": [0.0, 300.0, 0.0]},
            {"ref": "0x00033333", "form_type": 36, "hostile": 1, "dead": 0, "pos": [150.0, 150.0, 0.0]},
        ],
    }
    cur = CuriosityMemory()
    cands = enumerate_intents(bridge.read_fast(), obs, cur)
    kinds = {c.kind for c in cands}
    assert "combat_engage" in kinds
    assert "approach_interact" in kinds
    assert "roam_heading" in kinds

    motor = MotorController(curiosity=cur)
    door_intent = next(c for c in cands if c.kind == "approach_interact")
    motor.set_intent(door_intent, bridge.read_fast())
    motor.tick(bridge.read_fast(), obs, bridge)
    # Facing +Y (North) with door at (0, 300): forward W should be held!
    assert bridge.hdr.held_dik_lo & (1 << DIK_W)

    # AI-400 Book flick verification: form_type == 21 flicks +180, then -180, then taps Activate
    bridge.hdr.target_ref = 0x00099999
    bridge.hdr.target_form_type = 21
    cands_book = enumerate_intents(bridge.read_fast(), {"mode": 1, "nearby": []}, cur)
    act_intent = next(c for c in cands_book if c.kind == "activate_now")
    motor.set_intent(act_intent, bridge.read_fast())
    assert motor.tick(bridge.read_fast(), {}, bridge) is None
    assert bridge.hdr.accum_mouse_dx == 180
    assert motor.tick(bridge.read_fast(), {}, bridge) is None
    assert bridge.hdr.accum_mouse_dx == 0  # +180 + (-180)
    assert motor.tick(bridge.read_fast(), {}, bridge) == "activated"


def test_each_menu_is_offered_once_per_session():
    """AI-524: an open menu was counted as `menu_1`, so a run opened and closed the journal 82 times."""
    cur = CuriosityMemory()
    bridge = RtStreamBridge.from_buffer()
    bridge.hdr.flags = FLAG_WORLD_ANCHORED | FLAG_ENTERED_WORLD | FLAG_SAMPLE_VALID
    bridge.hdr.mode = 1
    motor = MotorController(curiosity=cur, screen_width=640, screen_height=480)

    def menus():
        found = enumerate_intents(bridge.read_fast(), {"mode": 1, "nearby": []}, cur)
        return {c.intent_id: c for c in found if c.kind == "tap_hotkey"}

    offered = menus()
    assert set(offered) == {"open_inventory", "open_map_journal", "open_magic"}
    motor.set_intent(offered["open_map_journal"], bridge.read_fast())
    motor.tick(bridge.read_fast(), {"mode": 1}, bridge)
    assert set(menus()) == {"open_inventory", "open_magic"}


def test_providers_and_12_session_broker(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text('artifacts_root="var"\n', encoding="utf-8")
    cfg = load_config(cfg_file)
    cfg.ensure_runtime_dirs()
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")

    assert provider_readiness(cfg, "heuristic-soak")["ready"] is True
    assert provider_readiness(cfg, "gemini-decision")["ready"] is True

    cur = CuriosityMemory()
    bridge = RtStreamBridge.from_buffer()
    bridge.hdr.flags = FLAG_WORLD_ANCHORED | FLAG_ENTERED_WORLD | FLAG_SAMPLE_VALID
    bridge.hdr.mode = 1
    cands = enumerate_intents(bridge.read_fast(), {"mode": 1, "nearby": []}, cur)
    bb = StrategicBlackboard().snapshot().to_hints()

    # Mock Gemini Decision 2 (`POST /v1beta/decisions`) returning calibrated probabilities + visual QA
    def _mock_transport(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("x-goog-api-key") == "test-gemini-key"
        assert request.url.path == "/v1beta/decisions"
        body = json.loads(request.content.decode("utf-8"))
        assert body["model"] == "gemini-decision-2"
        assert [b["type"] for b in body["input"]] == ["text", "image"]
        assert len(body["questions"]["chosen_intent"]["criteria"]) >= 2
        assert "chosen_intent" in body["questions"]
        assert "qa_missing_asset" in body["questions"]
        target_id = cands[1].intent_id
        return httpx.Response(
            200,
            json={
                "answers": {
                    "chosen_intent": {
                        "type": "choice",
                        "choice": target_id,
                        "probabilities": {cands[0].intent_id: 0.10, target_id: 0.85},
                        "confidence": 0.85,
                    },
                    "need_planner": {"noul": 0.20},
                    "qa_missing_asset": {"noul": 0.03},
                    "qa_render_corruption": {"noul": 0.01},
                    "qa_ui_corruption": {"noul": 0.02},
                },
                "usage": {"total_input_tokens": 1400, "total_output_tokens": 0, "total_tokens": 1400},
            },
        )

    exec_p = ProviderExecutor(cfg)
    exec_p._http = httpx.Client(transport=httpx.MockTransport(_mock_transport))
    try:
        res = exec_p.decide(
            provider="gemini-decision",
            model="gemini-decision-2",
            goal_text="QA Soak",
            state_summary={"mode": 1},
            candidates=cands,
            blackboard_hints=bb,
            jpeg_frame=_make_jpeg(),
        )
        assert res.chosen_id == cands[1].intent_id
        assert res.usage == {"input_tokens": 1400, "output_tokens": 0}
        assert res.visual_qa["qa_missing_asset"] == pytest.approx(0.03)

        # A failed call is an error, never an answer from another model under this one's name
        called: list[str] = []

        def _gone(request: httpx.Request) -> httpx.Response:
            called.append(request.url.path)
            return httpx.Response(404)

        exec_p._http.close()
        exec_p._http = httpx.Client(transport=httpx.MockTransport(_gone))
        kw = dict(
            provider="gemini-decision",
            model="gemini-decision-2",
            goal_text="QA Soak",
            state_summary={"mode": 1},
            blackboard_hints=bb,
        )
        failed = exec_p.decide(candidates=cands, **kw)
        assert called == ["/v1beta/decisions"]
        assert failed.error and failed.chosen_id == cands[0].intent_id

        # The API takes 2 to 255 options, so a single one is not asked about
        single = exec_p.decide(candidates=cands[:1], **kw)
        assert single.error is None and single.chosen_id == cands[0].intent_id
        assert len(called) == 1
    finally:
        exec_p.close()

    # Verify 12-session concurrent broker submits & completes across 12 virtual games simultaneously
    broker = InferenceBroker(cfg, max_api_workers=12, max_cli_workers=3)
    try:
        futs = [
            broker.submit_decision(
                provider="heuristic-soak",
                model="curiosity-v1",
                goal_text="12-way soak",
                state_summary={"game": i},
                candidates=cands,
                blackboard_hints=bb,
            )
            for i in range(12)
        ]
        results = [f.result(timeout=5.0) for f in futs]
        assert len(results) == 12
        assert all(r.chosen_id == cands[0].intent_id for r in results)
        # Adaptive cadence scales smoothly from 1 to 12 sessions
        assert broker.recommended_cruise_interval_s("agy-cli", active_sessions=12) > (
            broker.recommended_cruise_interval_s("gemini-decision", active_sessions=1)
        )
    finally:
        broker.close()


@pytest.mark.parametrize(
    ("own_exit", "stop_reason", "verdict"),
    [(None, "rt_shm_timeout", "harness_error"), (0xC0000005, "game_crashed", "incident_found")],
)
def test_a_game_that_never_connects_is_no_game_crash(tmp_path, monkeypatch, own_exit, stop_reason, verdict):
    """AI-523: the harness killed a game it could not reach, and reported exit code 1 as a crash."""
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text('artifacts_root="var"\n', encoding="utf-8")
    cfg = load_config(cfg_file)
    cfg.ensure_runtime_dirs()
    exe = tmp_path / "Oblivion64.exe"
    exe.touch()

    class Game:
        pid = 4242
        code = own_exit

        def poll(self):
            return self.code

        def wait(self, timeout=None):
            raise rt_runner.subprocess.TimeoutExpired("game", timeout)

    game = Game()

    def kill(proc):
        proc.code = 1

    def no_stream(pid):
        raise rt_runner.RtStreamUnavailable("no stream")

    monkeypatch.setattr(rt_runner, "RT_ATTACH_S", 0.1)
    monkeypatch.setattr(rt_runner, "check_symbols", lambda _: SimpleNamespace(shim_rvas=dict, exe_sha256="x"))
    monkeypatch.setattr(rt_runner, "report_crashes", lambda: None)
    monkeypatch.setattr(rt_runner, "kill_process_tree", kill)
    monkeypatch.setattr(rt_runner.subprocess, "Popen", lambda *a, **k: game)
    monkeypatch.setattr(rt_runner.RtStreamBridge, "connect", staticmethod(no_stream))
    monkeypatch.setattr(rt_runner.QaWatchdog, "attach_process", lambda self, pid: None)
    monkeypatch.setattr(rt_runner.RtSessionRunner, "_stage_sandbox", lambda self, exe, save: None)
    build = {"id": 1, "label": "b", "git_sha": "a" * 40, "exe_path": exe}
    monkeypatch.setattr(rt_runner.RtSessionRunner, "_resolve_build", lambda self: build)

    broker = InferenceBroker(cfg)
    try:
        opt = rt_runner.RtSessionOptions(build_id=1, session_id="rt_never")
        out = rt_runner.RtSessionRunner(cfg, opt, broker=broker).run()
    finally:
        broker.close()
    assert (out["stop_reason"], out["verdict"]) == (stop_reason, verdict)
    assert out["incidents_count"] == (1 if own_exit else 0)


def test_webui_provider_token_vault_and_rt_launch(tmp_path, monkeypatch):
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text(
        'artifacts_root="var"\n[play]\nweb_shim="shim.dll"\nmax_total_games=12\n', encoding="utf-8"
    )
    # The play DLL of the config is from before the realtime stream; the harness's own build has it
    (tmp_path / "shim.dll").write_bytes(b"old play shim")
    rt_dll = tmp_path / "rt.dll"
    rt_dll.write_bytes(b"..Local\\vibqa_rt_%lu..")
    monkeypatch.setenv("VIBQA_SHIM_DLL", str(rt_dll))
    cfg = load_config(cfg_file)
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    exe = tmp_path / "Oblivion64.exe"
    exe.touch()
    db.create_build(engine_kind="viblivion", status="ready", exe_path=str(exe), label="b200")

    app = FastAPI()
    ai.register_ai_routes(app, cfg.artifacts_root)
    ai_start.register_start_routes(app, cfg, db)
    provider_settings.register_provider_routes(app, cfg, db)
    client = TestClient(app, base_url="http://127.0.0.1")

    # 1. Token vault requires CSRF header and never echoes secret back
    assert (
        client.put(
            "/api/settings/providers/tokens/GEMINI_API_KEY", json={"api_key": "secret-gem-123"}
        ).status_code
        == 403
    )
    put_r = client.put(
        "/api/settings/providers/tokens/GEMINI_API_KEY",
        headers=HEADERS,
        json={"api_key": "secret-gem-123"},
    )
    assert put_r.status_code == 200
    assert "secret-gem-123" not in put_r.text
    gem_slot = next(t for t in put_r.json()["tokens"] if t["id"] == "GEMINI_API_KEY")
    assert gem_slot["saved"] is True and gem_slot["available"] is True
    assert all(
        str(t.get("key_url") or "").startswith("https://") and t.get("key_url_label")
        for t in put_r.json()["tokens"]
    )

    # 2. Custom URL validation rejects non-HTTPS remote URLs
    bad_url = client.put(
        "/api/settings/providers/urls",
        headers=HEADERS,
        json={"openai_compatible_url": "http://remote.example.com/v1", "jev_api_url": ""},
    )
    assert bad_url.status_code == 422
    ok_url = client.put(
        "/api/settings/providers/urls",
        headers=HEADERS,
        json={
            "openai_compatible_url": "http://127.0.0.1:11434/v1",
            "jev_api_url": "https://api.typesafe.ai/v1",
        },
    )
    assert ok_url.status_code == 200

    # 3. Launch multi-session (4 concurrent instances) via /api/ai/rt-sessions
    spawned: list[tuple[list[str], dict]] = []

    def _fake_popen(argv, **kwargs):
        spawned.append((argv, kwargs))
        return SimpleNamespace(poll=lambda: None, wait=lambda **kw: 0)

    monkeypatch.setattr(provider_settings.subprocess, "Popen", _fake_popen)
    launch_r = client.post(
        "/api/ai/rt-sessions",
        headers=HEADERS,
        json={
            "build_id": 1,
            "goal": "soak_explore",
            "decision_provider": "gemini-decision",
            "decision_model": "gemini-decision-2",
            "planner_provider": "off",
            "instances": 4,
            "wall_minutes": 45,
        },
    )
    assert launch_r.status_code == 201
    assert launch_r.json()["instances"] == 4 and launch_r.json()["batch"] is True
    assert len(spawned) == 1
    argv, kwargs = spawned[0]
    assert "rt-play" in argv and "--instances" in argv and argv[argv.index("--instances") + 1] == "4"
    # Stored key injected strictly into supervisor child env, never argv!
    assert "secret-gem-123" not in " ".join(argv)
    assert kwargs["env"]["GEMINI_API_KEY"] == "secret-gem-123"
    assert kwargs["env"]["VIBQA_SHIM_DLL"] == str(rt_dll)
    # Without any realtime DLL nothing is launched
    rt_dll.write_bytes(b"old")
    refused = client.post(
        "/api/ai/rt-sessions",
        headers=HEADERS,
        json={"build_id": 1, "goal": "soak_explore", "decision_provider": "heuristic-soak"},
    )
    assert refused.status_code == 422 and "build-shim" in refused.text
    assert len(spawned) == 1
    rt_dll.write_bytes(b"..Local\\vibqa_rt_%lu..")

    # 4. Deleting token clears availability
    del_r = client.delete("/api/settings/providers/tokens/GEMINI_API_KEY", headers=HEADERS)
    assert del_r.status_code == 200
    gem_after = next(t for t in del_r.json()["tokens"] if t["id"] == "GEMINI_API_KEY")
    assert gem_after["saved"] is False

    # 5. Live provider connectivity probe endpoint
    assert client.post("/api/settings/providers/test/heuristic-soak").status_code == 403
    assert client.post("/api/settings/providers/test/unknown-provider", headers=HEADERS).status_code == 404
    probe_ok = client.post("/api/settings/providers/test/heuristic-soak", headers=HEADERS)
    assert probe_ok.status_code == 200
    assert probe_ok.json()["ok"] is True and probe_ok.json()["chosen_id"] == "roam_forward"
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    probe_missing = client.post("/api/settings/providers/test/gemini-decision", headers=HEADERS)
    assert probe_missing.status_code == 200 and probe_missing.json()["ok"] is False

    # 6. start_mode="new" passes --start-mode new on launch
    launch_new = client.post(
        "/api/ai/rt-sessions",
        headers=HEADERS,
        json={
            "build_id": 1,
            "goal": "soak_explore",
            "start_mode": "new",
            "decision_provider": "heuristic-soak",
            "planner_provider": "off",
            "instances": 1,
            "wall_minutes": 15,
        },
    )
    assert launch_new.status_code in (201, 202)
    argv_new, _ = spawned[-1]
    assert "--start-mode" in argv_new and argv_new[argv_new.index("--start-mode") + 1] == "new"

    # 7. A goal with a character goes on from a save. A new character is made by the planner
    ready, before = {"build_id": 1, "decision_provider": "heuristic-soak"}, len(spawned)
    for goal, told in (("own_life", "Choose a save"), ("new_game", "Choose a planner"), ("nope", "Unknown")):
        refused = client.post("/api/ai/rt-sessions", headers=HEADERS, json={**ready, "goal": goal})
        assert refused.status_code == 422 and told in refused.text
    assert len(spawned) == before

    # 8. A moral compass goes along with a character, and a soak run has none
    life = {**ready, "goal": "own_life", "from_node": "shara_t00001", "alignment": "neutral_good"}
    assert client.post("/api/ai/rt-sessions", headers=HEADERS, json=life).status_code in (201, 202)
    argv_life, _ = spawned[-1]
    assert argv_life[argv_life.index("--alignment") + 1] == "neutral_good"
    soak = {**ready, "alignment": "neutral_good"}
    assert client.post("/api/ai/rt-sessions", headers=HEADERS, json=soak).status_code in (201, 202)
    assert "--alignment" not in spawned[-1][0]


def test_webui_rt_session_watch_incidents_vitals_and_stop(tmp_path, monkeypatch):
    monkeypatch.setattr("vibqa.play.store.viblivion_processes", lambda: [])
    cfg_file = tmp_path / "config.toml"
    cfg_file.write_text('artifacts_root="var"\n[play]\nweb_shim="shim.dll"\n', encoding="utf-8")
    (tmp_path / "shim.dll").touch()
    cfg = load_config(cfg_file)
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()

    app = FastAPI()
    ai.register_ai_routes(app, cfg.artifacts_root)
    ai_start.register_start_routes(app, cfg, db)
    client = TestClient(app, base_url="http://127.0.0.1")

    sid = "rt_20261225_010000_abcdef"
    sdir = cfg.artifacts_root / "ai_sessions" / sid
    saves_dir = tmp_path / "sb" / "Saves"
    saves_dir.mkdir(parents=True)

    rec = FlightRecorder(
        sdir,
        session_id=sid,
        goal_id="soak_explore",
        goal_text="Autonomous 60 FPS QA soak",
        decision_provider="gemini-decision",
        decision_model="gemini-decision-2",
        planner_provider="agy-cli",
        planner_model="Gemini Neon (High)",
        sandbox_saves_dir=saves_dir,
    )
    (sdir / "manifest.json").write_text(
        json.dumps(
            {
                "session_id": sid,
                "label": "Nightly Soak #1",
                "mode": "rt-play",
                "decision_mode": "rt-play",
                "goal": "soak_explore",
                "goal_text": "Autonomous 60 FPS QA soak",
                "driver": "gemini-decision",
                "model": "gemini-decision-2",
                "planner_driver": "agy-cli",
                "planner_model": "Gemini Neon (High)",
                "vision_mode": "every",
                "cadence_mode": "adaptive",
                "options": {
                    "label": "Nightly Soak #1",
                    "wall_limit_s": 1800,
                    "max_turns": None,
                    "max_active_ms": None,
                },
                "build": {"id": 366, "label": "main", "git_sha": "deadbeef1234567890"},
            }
        ),
        encoding="utf-8",
    )

    bridge = RtStreamBridge.from_buffer(pid=8888)
    bridge.input_audit_hook = rec.record_input_line
    bridge.hdr.flags = FLAG_WORLD_ANCHORED | FLAG_ENTERED_WORLD | FLAG_SAMPLE_VALID
    bridge.hdr.mode = 1
    bridge.hdr.world_frame = 900
    bridge.hdr.frame_dt_us = 16667
    bridge.hdr.cell_id = 0x000097FB
    bridge.hdr.pos[0], bridge.hdr.pos[1], bridge.hdr.pos[2] = 1024.0, -512.0, 64.0
    bridge.hdr.hp, bridge.hdr.max_hp = 72.0, 100.0
    bridge.hdr.mp, bridge.hdr.fatigue = 45.0, 160.0

    rec.push_video_frame(CapturedVideoFrame(1, 1000, 880, 320, 240, _make_jpeg((50, 120, 200))))
    rec.push_video_frame(CapturedVideoFrame(2, 2000, 900, 320, 240, _make_jpeg((200, 90, 60))))
    fast = bridge.read_fast()
    rec.record_telemetry(fast, {"max_mp": 90.0, "max_fatigue": 200.0, "nearby": []})

    rec.record_decision(
        role="planner",
        provider="agy-cli",
        model="Gemini Neon (High)",
        world_frame=850,
        intent={"type": "blackboard_update", "errand": "Cross Wawnet Inn bridge and test interior doors"},
        why="Cross Wawnet Inn bridge and test interior doors",
        latency_s=1.2,
    )
    rec.record_decision(
        role="decision",
        provider="gemini-decision",
        model="gemini-decision-2",
        world_frame=900,
        intent={"type": "roam_heading", "intent": "roam_heading", "id": "roam_forward", "rel_yaw_deg": 0.0},
        why="Explore straight ahead",
        probabilities={"roam_forward": 0.84, "open_inventory": 0.16},
        visual_qa={"qa_missing_asset": 0.02, "qa_render_corruption": 0.01},
        latency_s=0.142,
        model_obs_summary={
            "cell": "0x000097FB",
            "pos": [1024.0, -512.0, 64.0],
            "hp": 72.0,
            "max_hp": 100.0,
            "mp": 45.0,
            "fatigue": 160.0,
            "mode": "game",
            "visited_cells": 4,
        },
    )

    # Package an incident and write active status
    packager = IncidentPackager(
        rec,
        build_info={"id": 366, "label": "main", "git_sha": "deadbeef1234", "exe_path": "Oblivion64.exe"},
        cell_name_fn=lambda _: "Weye",
    )
    inc = packager.package(
        kind="visual_missing_asset",
        severity="medium",
        summary="Sustained missing texture mesh detected near Weye dock",
        fast=fast,
        fatal=False,
    )
    rec.write_status("playing", world_frame=900)

    # Verify /api/ai/sessions active list
    lst = client.get("/api/ai/sessions").json()
    active_card = next(c for c in lst["active"] if c["session_id"] == sid)
    assert active_card["decision_mode"] == "rt-play"
    assert active_card["label"] == "Nightly Soak #1"
    assert active_card["incidents_count"] == 1
    assert active_card["world_frames"] == 900
    assert active_card["vitals"]["hp"] == 72.0 and active_card["vitals"]["max_mp"] == 90.0
    assert active_card["now"]["action"]["type"] == "roam_heading"

    # Verify /api/ai/sessions/{sid} watch payload + RT telemetry + Incidents list
    detail = client.get(f"/api/ai/sessions/{sid}").json()
    assert detail["decision_mode"] == "rt-play"
    assert detail["rt"]["telemetry"]["world_frame"] == 900
    assert detail["rt"]["decision"]["probabilities"]["roam_forward"] == pytest.approx(0.84)
    assert "Wawnet Inn" in detail["rt"]["planner_decision"]["why"]
    assert len(detail["incidents"]) == 1
    inc_doc = detail["incidents"][0]
    assert inc_doc["incident_id"] == inc.incident_id
    assert "Oblivion64.exe" in inc_doc["repro_markdown"]
    assert "clip_60s.mp4" in inc_doc["urls"]

    # Verify incident artifact endpoints + path traversal rejection
    mp4_r = client.get(inc_doc["urls"]["clip_60s.mp4"])
    assert mp4_r.status_code == 200 and mp4_r.headers["content-type"] == "video/mp4"
    assert len(mp4_r.content) > 256
    jpg_r = client.get(inc_doc["urls"]["incident_frame.jpg"])
    assert jpg_r.status_code == 200 and jpg_r.headers["content-type"] == "image/jpeg"
    assert client.get(f"/api/ai/sessions/{sid}/incidents/../status.jsonl/incident.json").status_code == 404
    assert client.get(f"/api/ai/sessions/{sid}/incidents/{inc.incident_id}/shim.log").status_code == 404

    # Verify WebUI Stop button (`POST /api/ai/sessions/{sid}/stop`) signals _read_stop_requested!
    assert _read_stop_requested(sdir) is False
    stop_r = client.post(f"/api/ai/sessions/{sid}/stop", headers=HEADERS)
    assert stop_r.status_code == 200
    assert _read_stop_requested(sdir) is True

    # Finalize session and verify finished outcome_headline synthesis
    final_st = rec.write_status(
        "finished", world_frame=900, stop_reason="operator_stopped", verdict="incident_found"
    )
    rec.finalize(
        final_st,
        {
            "session_id": sid,
            "mode": "rt-play",
            "verdict": "incident_found",
            "stop_reason": "operator_stopped",
            "records": 1,
            "world_frames": 900,
            "wall_s": 15.0,
            "incidents_count": 1,
        },
    )
    done_detail = client.get(f"/api/ai/sessions/{sid}").json()
    assert "1 issue caught" in done_detail["session"]["outcome_headline"]
    assert "900 frames" in done_detail["session"]["outcome_headline"]
