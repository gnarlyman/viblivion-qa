"""Tests for Tier-0 viblivion runner overrides, live active run tracking, and API job queueing."""

from __future__ import annotations

import math
import shutil
from datetime import UTC, datetime, timedelta
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from vibqa.compare.image_diff import save_opaque_png
from vibqa.compare.state_diff import StateSample
from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.db import Database
from vibqa.runners.retail_oracle import _resolve_retail_thread_mode, build_retail_input_with_saves
from vibqa.runners.viblivion_runner import (
    build_tier0_harness_overrides,
    extract_tier0_actions_from_retail_script,
)
from vibqa.sandbox import compute_retail_oracle_fingerprint
from vibqa.scenarios import resolve_save_checkpoints
from vibqa.web.app import create_app
from vibqa.worker import execute_job


def test_tier0_harness_overrides_and_shot_mapping() -> None:
    sc = {
        "name": "s_look_around",
        "exit_frame": 1728,
        "world_anchor_frame": 750,
        "shot_frames": [805, 1261, 1307, 1353, 1399, 1445, 1491, 1537, 1583, 1629, 1689],
    }
    overrides, shot_map = build_tier0_harness_overrides(sc)
    ov_dict = {f"{s}:{k}": v for s, k, v in overrides}

    assert ov_dict["General:sHarnessLoadSave"] == "weye"
    assert ov_dict["General:iHarnessShotMethod"] == "1"
    assert ov_dict["Display:iMaxFPS"] == "0"
    assert ov_dict["General:fHarnessGameHour"] == "-1"
    assert ov_dict["General:bHarnessGodMode"] == "0"
    assert "Heading 45" in ov_dict["General:sHarnessConsole"]
    assert "Heading 360" in ov_dict["General:sHarnessConsole"]
    assert "save qa_end" in ov_dict["General:sHarnessConsole"]
    assert float(ov_dict["General:fHarnessQuitAfter"]) > 15.0

    # Configurable parity_fps override remains supported
    ov62, _ = build_tier0_harness_overrides(sc, parity_fps=62)
    assert dict(((f"{s}:{k}", v) for s, k, v in ov62))["Display:iMaxFPS"] == "62"

    # Verify shot_map preserves 1:1 count and valid HarnessShot_<sec>.png keys
    assert len(shot_map) == len(sc["shot_frames"])
    for fname, fr in shot_map.items():
        assert fname.startswith("HarnessShot_") and fname.endswith(".png")
        assert fr in sc["shot_frames"]


def test_tier0_harness_overrides_replay_retail_state() -> None:
    sc = {
        "name": "s_look_around",
        "exit_frame": 1728,
        "world_anchor_frame": 750,
        "shot_frames": [805, 1261, 1307],
    }
    samples = [
        StateSample(
            frame=750, world_frame=0, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 6.2416),
        ),
        StateSample(
            frame=805, world_frame=55, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 6.2416),
        ),
        StateSample(
            frame=1260, world_frame=510, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.2584),
        ),
        StateSample(
            frame=1266, world_frame=516, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.5584),
        ),
        StateSample(
            frame=1306, world_frame=556, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.8584),
        ),
    ]
    overrides, shot_map = build_tier0_harness_overrides(sc, retail_state_samples=samples)
    ov_dict = {f"{s}:{k}": v for s, k, v in overrides}

    # Exact 60.0 Hz (1/60 s/frame) timestamps preserved (55/60=0.9167, 511/60=8.5167, 557/60=9.2833)
    assert ov_dict["General:sHarnessShots"] == "0.9167,8.5167,9.2833"
    assert shot_map["HarnessShot_0.9167.png"] == 805
    assert shot_map["HarnessShot_8.5167.png"] == 1261
    # Replay exact Retail mouse step transitions with 1 frame (1/60 s) heading lead: (510-1)/60 = 8.4833
    deg0 = math.degrees(0.2584) % 360.0
    deg1 = math.degrees(0.5584) % 360.0
    assert f"8.4833:Heading {deg0:.3f}" in ov_dict["General:sHarnessConsole"]
    assert f"8.5833:Heading {deg1:.3f}" in ov_dict["General:sHarnessConsole"]
    assert ":LogPlayerStats" in ov_dict["General:sHarnessConsole"]
    assert ":save qa_end" in ov_dict["General:sHarnessConsole"]
    times = [float(part.split(":", 1)[0]) for part in ov_dict["General:sHarnessConsole"].split(";")]
    assert times == sorted(times) and len(times) == len(set(times))


def test_tier0_unpaused_mode1_timing_excludes_console_pauses() -> None:
    sc = {
        "name": "s_cell_tour",
        "exit_frame": 1410,
        "world_anchor_frame": 742,
        "shot_frames": [997, 1100, 1250, 1354],
    }
    samples = [
        StateSample(
            frame=742, world_frame=0, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        ),
        StateSample(
            frame=997, world_frame=255, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        ),
        # Console paused across 998..1328 (331 frames)
        StateSample(
            frame=998, world_frame=256, mode=2, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        ),
        StateSample(
            frame=1328, world_frame=586, mode=2, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        ),
        # Unpaused again at 1329..1400
        StateSample(
            frame=1329, world_frame=587, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        ),
        StateSample(
            frame=1400, world_frame=658, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        ),
    ]
    script_txt = "\n".join(
        [
            "1190 text coc ICMarketDistrictThreeBrothersTradeGoods",
            "1194 key_down 0x1c",
            "1220 key_down 0x29",
        ]
    )
    overrides, _shot_map = build_tier0_harness_overrides(
        sc,
        retail_state_samples=samples,
        retail_save_frames={"qa_end": 1400},
        script_text=script_txt,
        parity_fps=60,
    )
    ov = {f"{s}:{k}": v for s, k, v in overrides}
    assert ov["Display:iMaxFPS"] == "60"

    shot_vals = [float(x) for x in ov["General:sHarnessShots"].split(",")]
    # f997 = 255/60 = 4.25s; f1100 paused at same 255f -> 4.30s; f1250 -> 4.35s; f1354 = 281/60 = 4.6833s
    assert shot_vals[0] == 4.25
    assert shot_vals[1] == 4.3
    assert shot_vals[2] == 4.35
    assert shot_vals[3] == 4.6833

    cmds = [
        (float(p.split(":", 1)[0]), p.split(":", 1)[1])
        for p in ov["General:sHarnessConsole"].split(";")
    ]
    coc_t = next(t for t, c in cmds if c.startswith("coc "))
    save_t = next(t for t, c in cmds if c == "save qa_end")
    # Pause-ordering guard ensures coc (f1194) executes strictly after f1100 shot (4.30s)
    assert shot_vals[1] < coc_t < shot_vals[3]
    # qa_end save (f1400 = 327 unpaused frames = 5.45s) stays aligned to unpaused time
    assert abs(save_t - 5.45) < 0.05


def test_extract_tier0_actions_and_scenario_scripts() -> None:
    scripts_dir = DEFAULT_REPO_ROOT / "scenarios" / "scripts"
    cp_cfg_path = DEFAULT_REPO_ROOT / "scenarios" / "save_checkpoints.json"
    import json

    idx = {
        s["name"]: s
        for s in json.loads(
            (DEFAULT_REPO_ROOT / "scenarios" / "index.json").read_text(encoding="utf-8")
        )["scenarios"]
    }

    # 1. s_quest_stages: translates quests, sqt, CloseMenus dismissals, and qa_end
    qs_txt = (scripts_dir / "s_quest_stages.txt").read_text(encoding="utf-8")
    qs_parsed = extract_tier0_actions_from_retail_script(qs_txt)
    assert qs_parsed["wants_first_person"] is False
    assert len(qs_parsed["console_commands"]) == 13
    assert len(qs_parsed["popup_dismiss_frames"]) == 8
    qs_ov, _ = build_tier0_harness_overrides(
        idx["s_quest_stages"],
        script_text=qs_txt,
        save_checkpoints=resolve_save_checkpoints(idx["s_quest_stages"], config_path=cp_cfg_path),
    )
    qs_dict = {f"{s}:{k}": v for s, k, v in qs_ov}
    assert "General:sHarnessPadScript" not in qs_dict
    qs_con = qs_dict["General:sHarnessConsole"]
    for token in ("tgm", "startquest MQ01", "setstage MS13 10", "sqt", "CloseMenus", "save qa_end"):
        assert token in qs_con
    qs_times = [float(p.split(":", 1)[0]) for p in qs_con.split(";")]
    assert qs_times == sorted(qs_times) and len(qs_times) == len(set(qs_times))

    # 2. s_spell_cast: 1st person key:13 + 7 spells + casts
    sp_txt = (scripts_dir / "s_spell_cast.txt").read_text(encoding="utf-8")
    sp_ov, _ = build_tier0_harness_overrides(
        idx["s_spell_cast"],
        script_text=sp_txt,
        save_checkpoints=resolve_save_checkpoints(idx["s_spell_cast"], config_path=cp_cfg_path),
    )
    sp_dict = {f"{s}:{k}": v for s, k, v in sp_ov}
    assert sp_dict["General:sHarnessPadScript"] == "key:13"
    assert "player.addspell 000a97a7" in sp_dict["General:sHarnessConsole"]
    assert "player.cast 000a97ac player" in sp_dict["General:sHarnessConsole"]
    assert "save qa_end" in sp_dict["General:sHarnessConsole"]

    # 3. s_cell_tour: 4 coc transitions + 5 non-colliding save checkpoints
    ct_txt = (scripts_dir / "s_cell_tour.txt").read_text(encoding="utf-8")
    ct_cps = resolve_save_checkpoints(idx["s_cell_tour"], config_path=cp_cfg_path)
    assert [c["name"] for c in ct_cps] == ["qa_shop1", "qa_bridge", "qa_shop2", "qa_wild", "qa_end"]
    ct_ov, _ = build_tier0_harness_overrides(
        idx["s_cell_tour"],
        script_text=ct_txt,
        save_checkpoints=ct_cps,
    )
    ct_dict = {f"{s}:{k}": v for s, k, v in ct_ov}
    for token in (
        "coc ICMarketDistrictThreeBrothersTradeGoods",
        "coc OldBridgeExterior",
        "coc ICMarketDistrictDivineElegance",
        "coc Wilderness02",
        "save qa_shop1",
        "save qa_bridge",
        "save qa_shop2",
        "save qa_wild",
        "save qa_end",
    ):
        assert token in ct_dict["General:sHarnessConsole"]


def test_retail_dismiss_modal_post_shot_save() -> None:
    out_txt, eff_exit, cp_frames, _ = build_retail_input_with_saves(
        "750 key_down 0x11\n800 key_up 0x11\n",
        exit_frame=3241,
        shot_frames=[800, 3181],
        save_checkpoints=[
            {"name": "qa_end", "frame": None, "kind": "end", "dismiss_modal": True}
        ],
    )
    lines = [ln.strip() for ln in out_txt.splitlines() if ln.strip()]
    move_lines = [ln for ln in lines if "mouse_move 320 -167" in ln]
    save_line = next(ln for ln in lines if "text save qa_end" in ln)
    assert len(move_lines) == 4
    first_move_fr = int(move_lines[0].split()[0])
    last_move_fr = int(move_lines[-1].split()[0])
    save_fr = int(save_line.split()[0])
    assert first_move_fr > 3181
    assert save_fr > last_move_fr
    assert cp_frames["qa_end"] is not None and cp_frames["qa_end"] > last_move_fr
    assert eff_exit > save_fr


def test_worker_heartbeats_and_scenario_ab_test(tmp_path: Path, monkeypatch) -> None:
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", tmp_path / "scenarios")
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path / "MissingGame",
        retail_exe=tmp_path / "MissingRetail.exe",
        standins_dir=tmp_path / "MissingStandins",
        artifacts_root=tmp_path / "qa_data",
        web_host="127.0.0.1",
        web_port=8770,
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    from vibqa.scenarios import load_scenario_index

    db.sync_scenarios_from_index(load_scenario_index(cfg.scenarios_dir))

    # Heartbeat online vs stale detection
    db.upsert_worker_heartbeat(4321, state="running", current_job_id=9, phase="2/3 viblivion")
    ws = db.get_worker_status(stale_after_s=15)
    assert ws["online"] is True
    assert ws["state"] == "running"
    assert ws["phase"] == "2/3 viblivion"

    old_iso = (datetime.now(UTC) - timedelta(seconds=60)).replace(microsecond=0).isoformat()
    with db.connect() as conn:
        conn.execute("UPDATE worker_heartbeats SET updated_at = ?", (old_iso,))
    ws_stale = db.get_worker_status(stale_after_s=15)
    assert ws_stale["online"] is False
    assert ws_stale["state"] == "offline"

    # Seed a stale Retail run (missing oracle_fingerprint) and verify scenario_ab_test refreshes it
    r_bid = db.create_build(engine_kind="retail", label="retail-1.2.0416")
    stale_rid = db.create_run(
        build_id=r_bid, engine_kind="retail", scenario_name="s_look_around", status="ok"
    )
    db.finish_run(stale_rid, status="ok", frames_run=1728, summary={"ffdup": 1})

    calls: list[str] = []
    fp = compute_retail_oracle_fingerprint(cfg.sandbox_config_dir)

    def _fake_retail(c, d, sc, **kw):
        calls.append("retail")
        rid = d.create_run(build_id=r_bid, engine_kind="retail", scenario_name=sc, status="ok")
        d.finish_run(rid, status="ok", frames_run=1728, summary={"oracle_fingerprint": fp})
        return d.get_run(rid)

    v_bid = db.create_build(engine_kind="viblivion", label="v0.0.2")

    def _fake_vib(c, d, sc, **kw):
        calls.append("viblivion")
        rid = d.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name=sc, status="ok")
        d.finish_run(rid, status="ok", frames_run=1000, summary={})
        return d.get_run(rid)

    def _fake_cmp(c, d, base_id, cand_id, **kw):
        calls.append(f"compare:{base_id}->{cand_id}")
        return {
            "baseline_run": {"id": base_id},
            "candidate_run": {"id": cand_id, "scenario_name": "s_look_around"},
        }

    import vibqa.worker as worker_mod

    monkeypatch.setattr(worker_mod, "run_retail_capture", _fake_retail)
    monkeypatch.setattr(worker_mod, "run_viblivion_scenario", _fake_vib)
    monkeypatch.setattr(worker_mod, "compare_runs", _fake_cmp)

    jid = db.enqueue_job("scenario_ab_test", {"scenario": "s_look_around", "refresh_retail": False})
    job = db.claim_next_job(111)
    assert job is not None and job["id"] == jid
    execute_job(cfg, db, job)
    assert calls[0] == "retail"
    assert calls[1] == "viblivion"
    assert calls[2].startswith("compare:") and not calls[2].startswith(f"compare:{stale_rid}->")

    # Second run with refresh_retail=False should reuse the fresh Retail run cleanly
    calls.clear()
    db.enqueue_job("scenario_ab_test", {"scenario": "s_look_around", "refresh_retail": False})
    job2 = db.claim_next_job(111)
    assert job2 is not None
    execute_job(cfg, db, job2)
    assert calls[0] == "viblivion"
    assert calls[1].startswith("compare:")


def test_update_run_progress_and_active_runs(tmp_path: Path) -> None:
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    db.sync_scenarios_from_index(
        [
            {
                "name": "s_look_around",
                "subsystem": "World & Cells",
                "intent": "Turn full circle",
                "status": "confirmed",
                "exit_frame": 1728,
                "shot_frames": [805, 1261],
                "world_anchor_frame": 750,
                "owner_note": "",
                "source_sha256": "abc",
            }
        ]
    )
    bid = db.create_build(engine_kind="viblivion", label="release-v0.0.2")
    rid = db.create_run(
        build_id=bid, engine_kind="viblivion", scenario_name="s_look_around", status="running"
    )

    shot_p = tmp_path / "shot.png"
    sha, w, h = save_opaque_png(np.zeros((8, 8, 3), dtype=np.uint8), shot_p)
    db.add_artifact(
        run_id=rid,
        kind="shot_png",
        frame=805,
        rel_path="shot.png",
        sha256=sha,
        width=w,
        height=h,
    )
    db.update_run_progress(rid, frames_run=900, world_entered_frame=650, summary={"shots_captured": 1})

    active = db.active_runs()
    assert len(active) == 1
    assert active[0]["id"] == rid
    assert active[0]["frames_run"] == 900
    assert active[0]["target_exit_frame"] == 1728
    assert active[0]["latest_shot_sha"] == sha
    assert active[0]["shots_captured"] == 1

    jid = db.enqueue_job("viblivion_run", {"scenario": "s_look_around"})
    assert db.is_job_cancelled(jid) is False
    db.cancel_job(jid)
    assert db.is_job_cancelled(jid) is True


def test_web_api_viblivion_run_job_and_active(tmp_path: Path) -> None:
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", tmp_path / "scenarios")
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path / "MissingGame",
        retail_exe=tmp_path / "MissingRetail.exe",
        standins_dir=tmp_path / "MissingStandins",
        artifacts_root=tmp_path / "qa_data",
        web_host="127.0.0.1",
        web_port=8770,
    )
    app = create_app(cfg)
    client = TestClient(app)

    res = client.post(
        "/api/jobs",
        json={"kind": "viblivion_run", "payload": {"scenario": "s_look_around", "auto_compare": True}},
    )
    assert res.status_code == 200
    assert res.json()["status"] == "queued"

    act = client.get("/api/active")
    assert act.status_code == 200
    body = act.json()
    assert "active_runs" in body
    assert len(body["jobs"]) == 1
    assert body["jobs"][0]["kind"] == "viblivion_run"


def test_worker_forwards_parity_fps_and_ini_overrides(tmp_path: Path, monkeypatch) -> None:
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", tmp_path / "scenarios")
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path / "MissingGame",
        retail_exe=tmp_path / "FakeRetail.exe",
        standins_dir=tmp_path / "FakeStandins",
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    db.sync_scenarios_from_index(
        [
            {
                "name": "s_look_around",
                "subsystem": "World & Cells",
                "intent": "Turn full circle",
                "status": "confirmed",
                "exit_frame": 1728,
                "shot_frames": [805],
                "world_anchor_frame": 750,
                "owner_note": "",
                "source_sha256": "abc",
            }
        ]
    )

    r_build = db.create_build(engine_kind="retail", label="retail-1.2.0416")
    v_build = db.create_build(engine_kind="viblivion", label="v0.0.2")
    # Default fresh retail golden already exists
    default_rid = db.create_run(build_id=r_build, engine_kind="retail", scenario_name="s_look_around")
    db.finish_run(
        default_rid,
        status="ok",
        summary={"oracle_fingerprint": compute_retail_oracle_fingerprint(cfg.sandbox_config_dir)},
    )

    recorded: list[tuple[str, dict[str, object]]] = []

    def _fake_retail(cfg_arg, db_arg, sc_name, **kwargs):
        recorded.append(("retail", dict(kwargs)))
        rid = db_arg.create_run(build_id=r_build, engine_kind="retail", scenario_name=sc_name)
        db_arg.finish_run(
            rid,
            status="ok",
            summary={
                "oracle_fingerprint": compute_retail_oracle_fingerprint(
                    cfg_arg.sandbox_config_dir, ini_overrides=kwargs.get("ini_overrides")
                )
            },
        )
        return db_arg.get_run(rid)

    def _fake_vib(cfg_arg, db_arg, sc_name, **kwargs):
        recorded.append(("viblivion", dict(kwargs)))
        vid = db_arg.create_run(build_id=v_build, engine_kind="viblivion", scenario_name=sc_name)
        db_arg.finish_run(vid, status="ok", summary={"parity_fps": kwargs.get("parity_fps", 0)})
        return db_arg.get_run(vid)

    def _fake_cmp(cfg_arg, db_arg, base_id, cand_id, **kwargs):
        recorded.append(("compare", {"base_id": base_id, "cand_id": cand_id}))
        return {
            "baseline_run": {"id": base_id},
            "candidate_run": {"id": cand_id, "scenario_name": "s_look_around"},
        }

    import vibqa.worker as worker_mod

    monkeypatch.setattr(worker_mod, "run_retail_capture", _fake_retail)
    monkeypatch.setattr(worker_mod, "run_viblivion_scenario", _fake_vib)
    monkeypatch.setattr(worker_mod, "compare_runs", _fake_cmp)

    # 1. Toggling parity_fps=60 alone reuses default Retail golden and passes parity_fps=60 to viblivion
    db.enqueue_job(
        "scenario_ab_test",
        {"scenario": "s_look_around", "build_id": v_build, "parity_fps": 60},
    )
    j1 = db.claim_next_job(1)
    assert j1 is not None
    execute_job(cfg, db, j1)
    assert [c[0] for c in recorded] == ["viblivion", "compare"]
    assert recorded[0][1]["parity_fps"] == 60
    assert recorded[1][1]["base_id"] == default_rid

    # 2. Adding a shared INI override triggers a matching Retail capture with only Retail-applicable keys
    recorded.clear()
    db.enqueue_job(
        "scenario_ab_test",
        {
            "scenario": "s_look_around",
            "build_id": v_build,
            "parity_fps": 60,
            "ini_overrides": {"BlurShaderHDR:bDoHighDynamicRange": "0", "Display:iMaxFPS": "60"},
        },
    )
    j2 = db.claim_next_job(1)
    assert j2 is not None
    execute_job(cfg, db, j2)
    assert [c[0] for c in recorded] == ["retail", "viblivion", "compare"]
    assert recorded[0][1]["ini_overrides"] == [("BlurShaderHDR", "bDoHighDynamicRange", "0")]
    assert recorded[1][1]["parity_fps"] == 60
    assert recorded[1][1]["ini_overrides"] == [
        ("BlurShaderHDR", "bDoHighDynamicRange", "0"),
        ("Display", "iMaxFPS", "60"),
    ]


def test_shim_script_extraction_and_overrides() -> None:
    from vibqa.runners.viblivion_runner import extract_shim_script_from_retail_script
    from vibqa.scenarios import load_scenario_index

    scripts_dir = DEFAULT_REPO_ROOT / "scenarios" / "scripts"
    idx = {e["name"]: e for e in load_scenario_index(DEFAULT_REPO_ROOT / "scenarios")}
    cp_cfg_path = DEFAULT_REPO_ROOT / "scenarios" / "save_checkpoints.json"

    # 1. s_look_around in shim mode: raw mouse_move events preserved, no Heading console hack, iMaxFPS=0
    la_txt = (scripts_dir / "s_look_around.txt").read_text(encoding="utf-8")
    la_shim = extract_shim_script_from_retail_script(la_txt, world_anchor_frame=742)
    la_lines = [ln for ln in la_shim.splitlines() if ln and not ln.startswith("#")]
    assert len(la_lines) == 16
    assert all("mouse_move 150 0" in ln for ln in la_lines)
    assert la_lines[0] == "518 mouse_move 150 0"  # 1260 - 742

    la_ov, _ = build_tier0_harness_overrides(
        idx["s_look_around"],
        script_text=la_txt,
        save_checkpoints=resolve_save_checkpoints(idx["s_look_around"], config_path=cp_cfg_path),
        parity_fps=60,
        harness_mode="shim",
    )
    la_dict = {f"{s}:{k}": v for s, k, v in la_ov}
    assert la_dict["Display:iMaxFPS"] == "0"
    assert "Heading " not in la_dict.get("General:sHarnessConsole", "")
    assert "save qa_start" in la_dict["General:sHarnessConsole"]
    assert "save qa_end" in la_dict["General:sHarnessConsole"]

    # 2. s_spell_cast in shim mode: real Console typing stays in shim script;
    #    sHarnessConsole keeps only Heading/save/stats
    sp_txt = (scripts_dir / "s_spell_cast.txt").read_text(encoding="utf-8")
    sp_shim = extract_shim_script_from_retail_script(
        sp_txt, world_anchor_frame=742, scenario_name="s_spell_cast"
    )
    sp_lines = [ln for ln in sp_shim.splitlines() if ln and not ln.startswith("#")]
    assert any("key_down 0x29" in ln for ln in sp_lines)
    assert any("text player.addspell 000a97a7" in ln for ln in sp_lines)
    assert any("key_down 0x1c" in ln.lower() for ln in sp_lines)
    assert sp_lines[-2:] == ["28 key_down 0x13", "32 key_up 0x13"] or any(
        "key_down 0x13" in ln for ln in sp_lines
    )
    assert any("key_up 0x13" in ln for ln in sp_lines)

    sp_ov, _ = build_tier0_harness_overrides(
        idx["s_spell_cast"],
        script_text=sp_txt,
        save_checkpoints=resolve_save_checkpoints(idx["s_spell_cast"], config_path=cp_cfg_path),
        harness_mode="shim",
    )
    sp_dict = {f"{s}:{k}": v for s, k, v in sp_ov}
    assert "General:sHarnessPadScript" not in sp_dict
    assert "player.addspell 000a97a7" not in sp_dict.get("General:sHarnessConsole", "")
    assert "CloseMenus" not in sp_dict.get("General:sHarnessConsole", "")
    assert "save qa_end" in sp_dict["General:sHarnessConsole"]
    assert "LogPlayerStats" in sp_dict["General:sHarnessConsole"]

    # Tier-0 fallback (without --shim) still drives console commands via sHarnessConsole
    sp_t0_ov, _ = build_tier0_harness_overrides(
        idx["s_spell_cast"],
        script_text=sp_txt,
        save_checkpoints=resolve_save_checkpoints(idx["s_spell_cast"], config_path=cp_cfg_path),
        harness_mode="tier0",
    )
    sp_t0_dict = {f"{s}:{k}": v for s, k, v in sp_t0_ov}
    assert "player.addspell 000a97a7" in sp_t0_dict["General:sHarnessConsole"]

    # 3. H-01/H-07: redundant trailing 0x29 after auto-closing coc/coe/cow/player.moveto is stripped
    autoclose_sample = (
        "810 key_down 0x29\n"
        "814 key_up 0x29\n"
        "829 text coc WeyeExterior\n"
        "870 key_down 0x1C\n"
        "874 key_up 0x1C\n"
        "900 key_down 0x29\n"
        "904 key_up 0x29\n"
        "950 key_down 0x29\n"
        "954 key_up 0x29\n"
        "970 text tgm\n"
        "990 key_down 0x1C\n"
        "994 key_up 0x1C\n"
        "1010 key_down 0x29\n"
        "1014 key_up 0x29\n"
    )
    ac_lines = [
        ln
        for ln in extract_shim_script_from_retail_script(
            autoclose_sample, world_anchor_frame=750
        ).splitlines()
        if ln and not ln.startswith("#")
    ]
    assert "60 key_down 0x29" in ac_lines
    assert "150 key_down 0x29" not in ac_lines
    assert "154 key_up 0x29" not in ac_lines
    assert "200 key_down 0x29" in ac_lines
    assert "260 key_down 0x29" in ac_lines

    # 4. H-03: s_menus_tour frame 3657 ControlsMenu Return click targets Page 1 button (530, 405) -> 530 -75
    mt_txt = (scripts_dir / "s_menus_tour.txt").read_text(encoding="utf-8")
    mt_lines = extract_shim_script_from_retail_script(
        mt_txt, world_anchor_frame=750, scenario_name="s_menus_tour"
    ).splitlines()
    assert any(ln.endswith("mouse_move 530 -75") for ln in mt_lines)
    assert not any("416 -120" in ln for ln in mt_lines)


def test_shim_script_extraction_all_scenarios() -> None:
    from vibqa.runners.viblivion_runner import extract_shim_script_from_retail_script
    from vibqa.scenarios import load_scenario_index

    scripts_dir = DEFAULT_REPO_ROOT / "scenarios" / "scripts"
    idx = {e["name"]: e for e in load_scenario_index(DEFAULT_REPO_ROOT / "scenarios")}
    assert len(idx) >= 51
    assert "s_broadphase_transition_crash" in idx

    for name, entry in idx.items():
        script_p = scripts_dir / f"{name}.txt"
        assert script_p.is_file(), f"Missing script {script_p}"
        txt = script_p.read_text(encoding="utf-8", errors="replace")
        shim_txt = extract_shim_script_from_retail_script(
            txt,
            world_anchor_frame=int(entry.get("world_anchor_frame") or 750),
            scenario_name=name,
        )
        lines = [ln for ln in shim_txt.splitlines() if ln and not ln.startswith("#")]
        for ln in lines:
            assert " face " not in f" {ln} ", f"Leaked face op in {name}: {ln}"
        parsed = extract_tier0_actions_from_retail_script(txt)
        con_cmds = [cmd for _, cmd in parsed["console_commands"]]
        assert not any(c in ("SigilBlade", "ToxicVial", "SparkBlade") for c in con_cmds)
        if con_cmds:
            assert any(" text " in f" {ln} " for ln in lines), f"Missing console typing in {name}"

    ct_lines = [
        ln
        for ln in extract_shim_script_from_retail_script(
            (scripts_dir / "s_cell_tour.txt").read_text(encoding="utf-8"),
            world_anchor_frame=742,
        ).splitlines()
        if ln and not ln.startswith("#")
    ]
    assert sum("key_down 0x11" in ln for ln in ct_lines) == 4
    assert sum("key_up 0x11" in ln for ln in ct_lines) == 4

    sw_lines = [
        ln
        for ln in extract_shim_script_from_retail_script(
            (scripts_dir / "s_shop_wait.txt").read_text(encoding="utf-8"),
            world_anchor_frame=742,
        ).splitlines()
        if ln and not ln.startswith("#")
    ]
    assert any("key_down 0x14" in ln for ln in sw_lines)
    assert sum("mouse_button 0 down" in ln for ln in sw_lines) >= 8

    db_lines = [
        ln
        for ln in extract_shim_script_from_retail_script(
            (scripts_dir / "s_dialogue_barter.txt").read_text(encoding="utf-8"),
            world_anchor_frame=742,
            scenario_name="s_dialogue_barter",
        ).splitlines()
        if ln and not ln.startswith("#")
    ]
    assert any("key_down 0x39" in ln for ln in db_lines)
    assert any("mouse_button 0 down" in ln for ln in db_lines)
    assert any("text coc ICMarketDistrictThreeBrothersTradeGoods" in ln for ln in db_lines)
    # Redundant post-coc closing 0x29 at 1369/1373 (rel 627/631) is omitted
    assert not any(ln in ("627 key_down 0x29", "631 key_up 0x29") for ln in db_lines)

    qs_lines = [
        ln
        for ln in extract_shim_script_from_retail_script(
            (scripts_dir / "s_quest_stages.txt").read_text(encoding="utf-8"),
            world_anchor_frame=742,
            scenario_name="s_quest_stages",
        ).splitlines()
        if ln and not ln.startswith("#")
    ]
    assert any("text startquest " in ln for ln in qs_lines)
    assert any("mouse_button 0 down" in ln for ln in qs_lines)

    bt_txt = (scripts_dir / "s_broadphase_transition_crash.txt").read_text(encoding="utf-8")
    bt_cmds = [cmd for _, cmd in extract_tier0_actions_from_retail_script(bt_txt)["console_commands"]]
    assert bt_cmds == [
        "tgm",
        "player.moveto 000270e2",
        "player.placeatme 00005169 360",
        "player.moveto 000666b7",
        "player.moveto 0000a395",
        "coc ICImperialLegionHQExit01",
    ]
    bt_lines = [
        ln
        for ln in extract_shim_script_from_retail_script(bt_txt, world_anchor_frame=750).splitlines()
        if ln and not ln.startswith("#")
    ]
    assert any("key_down 0x11" in ln for ln in bt_lines)
    assert any("key_up 0x11" in ln for ln in bt_lines)


def test_import_confirmed_scenarios_preserves_native_viblivion_qa(tmp_path) -> None:
    import hashlib
    import json

    from vibqa.scenarios import import_confirmed_scenarios

    host_repo = tmp_path / "host"
    (host_repo / "data" / "scenarios").mkdir(parents=True)
    (host_repo / "data" / "scenarios_status.json").write_text(
        json.dumps({"s_host_one": {"status": "confirmed", "note": "from host"}}),
        encoding="utf-8",
    )
    (host_repo / "data" / "scenarios" / "s_host_one.txt").write_bytes(
        b"400 mouse_move -400 400\n800 key_down 0x11\n"
    )

    scenarios_dir = tmp_path / "scenarios"
    (scenarios_dir / "scripts").mkdir(parents=True)
    native_bytes = b"# native test\n800 key_down 0x11\n820 key_up 0x11\n"
    (scenarios_dir / "scripts" / "s_broadphase_transition_crash.txt").write_bytes(native_bytes)
    native_entry = {
        "name": "s_broadphase_transition_crash",
        "subsystem": "Physics & Traps",
        "intent": "native test",
        "status": "confirmed",
        "exit_frame": 900,
        "shot_frames": [800],
        "world_anchor_frame": 750,
        "owner_note": "native",
        "source": "viblivion-qa",
        "source_sha256": "stale_hash",
    }
    (scenarios_dir / "index.json").write_text(
        json.dumps({"scenarios": [native_entry]}, indent=2) + "\n",
        encoding="utf-8",
    )

    entries = import_confirmed_scenarios(host_repo, scenarios_dir)
    by_name = {e["name"]: e for e in entries}
    assert sorted(by_name) == ["s_broadphase_transition_crash", "s_host_one"]
    assert by_name["s_broadphase_transition_crash"]["source"] == "viblivion-qa"
    expected_sha = hashlib.sha256(native_bytes).hexdigest()
    assert by_name["s_broadphase_transition_crash"]["source_sha256"] == expected_sha


def test_resolve_retail_thread_mode(tmp_path: Path) -> None:
    cfg = AppConfig(
        repo_root=DEFAULT_REPO_ROOT,
        viblivion_repo=tmp_path,
        oblivion_host_repo=tmp_path,
        game_dir=tmp_path,
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path,
        artifacts_root=tmp_path,
    )
    assert _resolve_retail_thread_mode(cfg, "s_broadphase_transition_crash") == "free"
    assert _resolve_retail_thread_mode(cfg, "s_cell_tour") == "sched"
    assert _resolve_retail_thread_mode(cfg, "s_broadphase_transition_crash", "sched") == "sched"
    assert _resolve_retail_thread_mode(cfg, "s_cell_tour", "free") == "free"


def test_shim_frame_lookup_menu_vs_console_and_face_heading() -> None:
    import math

    from vibqa.compare.state_diff import FaceCheck, build_shim_frame_lookup
    from vibqa.doctor import run_doctor
    from vibqa.scenarios import load_scenario_index

    samples: list[StateSample] = []
    for f in range(750, 1400):
        mode = 1
        cell = "000313B2"
        if 800 <= f < 850:  # console pause
            mode = 3
        elif 900 <= f < 1000:  # interactive menu (must advance 1:1)
            mode = 3
        elif 1100 <= f < 1200:  # cell-changing load screen (must exclude)
            mode = 2
            cell = "00007BC4"
        elif f >= 1200:
            cell = "00007BC4"
        if 1300 <= f < 1365:  # save qa_end pause (must exclude)
            mode = 3
        samples.append(
            StateSample(
                frame=f,
                world_frame=f - 750,
                mode=mode,
                cell_id=cell,
                cflags=0,
                pos=(0.0, 0.0, 0.0),
                rot=(0.0, 0.0),
            )
        )

    ws, shim_at = build_shim_frame_lookup(
        samples,
        console_intervals=[(799, 845)],
        save_frames={"qa_end": 1299},
    )
    assert ws == 750
    assert shim_at(850) == 50  # 100 - 50 console excluded
    assert shim_at(1000) == 200  # 150 + 50 gameplay + 100 interactive menu = 200
    assert shim_at(1200) == 300  # 200 + 100 gameplay, 100 cell-load excluded
    assert shim_at(1365) == 400  # 300 + 100 gameplay, 65 save excluded

    # Console command opening an interactive menu must exclude only console typing, not the menu
    menu_open_samples = [
        StateSample(
            frame=f,
            world_frame=f - 750,
            mode=1 if (f < 801 or f >= 1370) else (3 if f == 801 else 2),
            cell_id="000313B2",
            cflags=0,
            pos=(0.0, 0.0, 0.0),
            rot=(0.0, 0.0),
        )
        for f in range(750, 1500)
    ]
    _, menu_at = build_shim_frame_lookup(menu_open_samples, console_intervals=[(800, 960)])
    assert menu_at(961) == 51  # 51 gameplay frames (750..801); 801..961 console excluded
    assert menu_at(1176) == 266  # 51 + (1176 - 961)
    assert menu_at(1216) == 306  # 40 frames later, not collapsed onto 51
    assert menu_at(1336) == 426
    assert menu_at(1370) == 460

    # Cell change inside a long interactive menu preserves menu timing before and after load
    long_cell_menu = [
        StateSample(
            frame=f,
            world_frame=f - 750,
            mode=1 if f < 800 else 2,
            cell_id="00023D30" if f < 880 else "00007BC4",
            cflags=0,
            pos=(0.0, 0.0, 0.0),
            rot=(0.0, 0.0),
        )
        for f in range(750, 1200)
    ]
    _, lcm_at = build_shim_frame_lookup(long_cell_menu, console_intervals=[(870, 882)])
    assert lcm_at(850) == 100
    assert lcm_at(870) == 120
    # 870..883 console excluded (13f) + 880..1000 load excluded (merged: 870..1000 = 130f)
    assert lcm_at(1000) == 120
    assert lcm_at(1150) == 270  # interactive menu advances 1:1 after load

    # Face translation + shim_fps validation
    idx = {e["name"]: e for e in load_scenario_index(DEFAULT_REPO_ROOT / "scenarios")}
    db_txt = (DEFAULT_REPO_ROOT / "scenarios" / "scripts" / "s_dialogue_barter.txt").read_text(
        encoding="utf-8"
    )
    db_ov, _ = build_tier0_harness_overrides(
        idx["s_dialogue_barter"],
        script_text=db_txt,
        retail_state_samples=[
            StateSample(
                frame=742, world_frame=0, mode=1, cell_id="000313B2",
                cflags=0, pos=(0, 0, 0), rot=(0, 0),
            ),
            StateSample(
                frame=3089, world_frame=2347, mode=1, cell_id="0002C165",
                cflags=0, pos=(0, 0, 0), rot=(0, 0),
            ),
        ],
        retail_face_checks=[
            FaceCheck(frame=1913, form_id=0x0001D20A, ok=1, dist=1.2, yaw=math.radians(135.0))
        ],
        harness_mode="shim",
    )
    ov_map = {f"{s}:{k}": v for s, k, v in db_ov}
    assert "Heading 135.000" in ov_map["General:sHarnessConsole"]

    # Doctor reports optional sdl2_proxy_shim check
    doc_cfg = AppConfig(
        repo_root=DEFAULT_REPO_ROOT,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=DEFAULT_REPO_ROOT,
        retail_exe=DEFAULT_REPO_ROOT / "Oblivion.exe",
        standins_dir=DEFAULT_REPO_ROOT,
        artifacts_root=DEFAULT_REPO_ROOT,
    )
    doc = run_doctor(doc_cfg)
    shim_chk = next((c for c in doc["checks"] if c["name"] == "sdl2_proxy_shim"), None)
    assert shim_chk is not None
    assert shim_chk["required"] is False
    assert shim_chk["status"] == "ok"


def test_extract_retail_extra_render_frames() -> None:
    from vibqa.runners.retail_oracle import extract_retail_extra_render_frames

    tabs_txt = (DEFAULT_REPO_ROOT / "scenarios" / "scripts" / "s_menus_tabs.txt").read_text(
        encoding="utf-8"
    )
    extra = extract_retail_extra_render_frames(tabs_txt)
    # Tab open (800 key_down 0x0F -> 801, 802), Local Map click (948 mouse_button 0 up -> 949),
    # Left arrow back to Local Map (1584 key_down 0xCB -> 1585), Tab close (1624 -> 1625, 1626)
    assert 801 in extra
    assert 802 in extra
    assert 949 in extra
    assert 1585 in extra
    assert extra == sorted(set(extra))


def test_sweep_reuse_any_retail_flag_and_resume_helper(tmp_path: Path, monkeypatch) -> None:
    from vibqa.cli import _find_resumable_comparison, main

    captured: list[object] = []

    def _fake_sweep(cfg, args) -> int:
        captured.append(args)
        return 0

    monkeypatch.setattr("vibqa.cli._run_sweep_cmd", _fake_sweep)
    assert main(["sweep", "--build-id", "8", "--shim", "--reuse-any-retail"]) == 0
    ns = captured[0]
    assert ns.reuse_any_retail is True
    assert ns.build_id == 8
    assert ns.shim is True

    db_path = tmp_path / "vibqa.sqlite"
    db = Database(db_path)
    db.init_schema()
    db.sync_scenarios_from_index(
        [
            {
                "name": "s_walk",
                "subsystem": "World & Cells",
                "intent": "walk test",
                "status": "confirmed",
                "exit_frame": 900,
                "shot_frames": [800],
                "world_anchor_frame": 750,
            }
        ]
    )
    ret_b = db.create_build(engine_kind="retail", label="retail")
    vib_b = db.create_build(engine_kind="viblivion", label="vib")
    v4_fp = {
        "version": 4,
        "ffdup": 0,
        "state_every": 1,
        "width": 640,
        "height": 480,
        "ini_sha256": "abc123",
    }
    v5_fp = {**v4_fp, "version": 5, "render_offscreen_triggers": 1}

    r_ret = db.create_run(build_id=ret_b, engine_kind="retail", scenario_name="s_walk")
    db.finish_run(r_ret, status="ok", summary={"oracle_fingerprint": v4_fp})
    r_vib = db.create_run(build_id=vib_b, engine_kind="viblivion", scenario_name="s_walk")
    db.finish_run(
        r_vib,
        status="ok",
        summary={"harness_mode": "shim", "shim_fps": 60, "ini_overrides": {}},
    )
    db.upsert_comparison_summary(
        baseline_run_id=r_ret,
        candidate_run_id=r_vib,
        scenario_name="s_walk",
        scorecard={
            "headline_pct": 97.5,
            "verdict_label": "NEAR_MATCH",
            "hard_gate_failed": False,
            "tracks": {
                "visual": {"pct": 95.0},
                "state_memory": {"pct": 100.0},
                "audio_config": {"pct": 100.0},
                "stability_rhi": {"pct": 100.0},
            },
        },
    )

    assert (
        _find_resumable_comparison(
            db,
            "s_walk",
            build_id=vib_b,
            harness_mode="shim",
            shim_fps=60,
            parity_fps=0,
            ini_ov_dict={},
            expected_fp=v5_fp,
            refresh_retail=False,
            reuse_any_retail=False,
        )
        is None
    )
    hit = _find_resumable_comparison(
        db,
        "s_walk",
        build_id=vib_b,
        harness_mode="shim",
        shim_fps=60,
        parity_fps=0,
        ini_ov_dict={},
        expected_fp=v5_fp,
        refresh_retail=False,
        reuse_any_retail=True,
    )
    assert hit is not None
    assert hit["baseline_run_id"] == r_ret
    assert hit["candidate_run_id"] == r_vib


def test_build_retail_input_with_saves_clears_fade_lock_and_wave3_script_closes_map() -> None:
    from vibqa.runners.viblivion_runner import extract_shim_script_from_retail_script

    # Ensure build_retail_input_with_saves waits >= 24 frames after console open (clearing
    # Oblivion's 16-frame bLockMenuModeForFade=1 / ClearKeystrokes() truncation race).
    out_txt, eff_exit, cp_frames, _ = build_retail_input_with_saves(
        "# test\n400 mouse_move -400 400\n5300 key_down 0x11\n",
        exit_frame=5380,
        shot_frames=[800, 5242],
        save_checkpoints=[{"name": "qa_end", "frame": None, "kind": "end"}],
    )
    end_f = cp_frames["qa_end"]
    assert end_f is not None
    save_line = next(ln for ln in out_txt.splitlines() if "text save qa_end" in ln)
    type_f = int(save_line.split()[0])
    assert type_f - end_f >= 24
    assert eff_exit >= type_f + 48

    # Verify fixed s_wave3_persuasion_alchemy_crafting.txt uses 6-icon Denyiir coords and closes MapMenu
    w3_path = DEFAULT_REPO_ROOT / "scenarios" / "scripts" / "s_wave3_persuasion_alchemy_crafting.txt"
    w3_txt = w3_path.read_text(encoding="utf-8")
    assert "6717 mouse_move 145 -36" in w3_txt
    assert "8034 mouse_move 258 -36" in w3_txt
    shim_txt = extract_shim_script_from_retail_script(w3_txt)
    # Tab (0x0F) must close MapMenu after the final 8987 mouse release and before 9243 console cmd
    lines = [ln.strip() for ln in shim_txt.splitlines() if ln.strip() and not ln.startswith("#")]
    close_idx = next(i for i, ln in enumerate(lines) if "key_down 0x0F" in ln and int(ln.split()[0]) > 7500)
    assert "mouse_button 0 up" in lines[close_idx - 1]
    assert "key_up 0x0F" in lines[close_idx + 1]
    assert "text player.setcrimegold 0" in "\n".join(lines[close_idx + 2 :])
