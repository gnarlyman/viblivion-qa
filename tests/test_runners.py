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
from vibqa.runners.retail_oracle import build_retail_input_with_saves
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

    # Exact 0.016 s/frame timestamps preserved (55*0.016=0.88, 511*0.016=8.176, 557*0.016=8.912)
    assert ov_dict["General:sHarnessShots"] == "0.88,8.176,8.912"
    assert shot_map["HarnessShot_0.88.png"] == 805
    assert shot_map["HarnessShot_8.176.png"] == 1261
    # Replay exact Retail mouse step transitions with 16ms (1 frame) heading lead: 510*0.016-0.016 = 8.144
    deg0 = math.degrees(0.2584) % 360.0
    deg1 = math.degrees(0.5584) % 360.0
    assert f"8.144:Heading {deg0:.3f}" in ov_dict["General:sHarnessConsole"]
    assert f"8.24:Heading {deg1:.3f}" in ov_dict["General:sHarnessConsole"]
    assert ":LogPlayerStats" in ov_dict["General:sHarnessConsole"]
    assert ":save qa_end" in ov_dict["General:sHarnessConsole"]
    times = [float(part.split(":", 1)[0]) for part in ov_dict["General:sHarnessConsole"].split(";")]
    assert times == sorted(times) and len(times) == len(set(times))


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
