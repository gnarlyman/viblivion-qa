"""Tests for Tier-0 viblivion runner overrides, live active run tracking, and API job queueing."""

from __future__ import annotations

import concurrent.futures
import hashlib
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
from vibqa.runners.retail_oracle import (
    _resolve_retail_thread_mode,
    build_retail_input_with_saves,
    capture_inputs_fingerprint,
)
from vibqa.runners.viblivion_runner import (
    _fmt_sec_floor,
    build_tier0_harness_overrides,
    extract_tier0_actions_from_retail_script,
    shim_headless,
)
from vibqa.sandbox import compute_retail_oracle_fingerprint
from vibqa.scenarios import resolve_save_checkpoints
from vibqa.web.app import create_app
from vibqa.worker import execute_job

# H-152: runs match on the shim DLL's sha; the test env's default DLL is the 2-byte b"MZ".
_TEST_SHIM_SHA = hashlib.sha256(b"MZ").hexdigest()

# A default shim run summary (H-109: the Retail clock is the default).
_SHIM_SUMMARY = {
    "harness_mode": "shim",
    "shim_fps": 60,
    "ini_overrides": {},
    "load_pause": True,
    "retail_clock": True,
    "shim_dll_sha256": _TEST_SHIM_SHA,
    "headless": shim_headless(),
}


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


def test_multiple_workers_share_queue_without_orphaning_each_other(tmp_path: Path) -> None:
    """H-27: a starting worker must not fail jobs held by another live worker."""
    db = Database(tmp_path / "q.sqlite")
    db.init_schema()
    j_live = db.enqueue_job("doctor")
    j_dead = db.enqueue_job("doctor")
    j_self = db.enqueue_job("doctor")
    j_queued = db.enqueue_job("doctor")
    assert db.claim_next_job(111)["id"] == j_live  # live worker
    assert db.claim_next_job(222)["id"] == j_dead  # worker that died
    assert db.claim_next_job(333)["id"] == j_self  # previous incarnation of the starting pid
    db.upsert_worker_heartbeat(111, state="running", current_job_id=j_live, phase="1/2 retail")
    db.upsert_worker_heartbeat(333, state="running", current_job_id=j_self)
    old_iso = (datetime.now(UTC) - timedelta(seconds=120)).replace(microsecond=0).isoformat()
    db.upsert_worker_heartbeat(222, state="running", current_job_id=j_dead)
    with db.connect() as conn:
        conn.execute("UPDATE worker_heartbeats SET updated_at = ? WHERE worker_pid = 222", (old_iso,))

    assert db.recover_orphaned_jobs(own_pid=333) == 2
    status = {j["id"]: j["status"] for j in db.list_jobs()}
    assert status == {j_live: "running", j_dead: "failed", j_self: "failed", j_queued: "queued"}

    db.upsert_worker_heartbeat(444, state="idle")
    ws = db.get_worker_status(stale_after_s=15)
    assert ws["online"] is True
    assert ws["online_count"] == 3  # 111, 333, 444 (222 is stale)
    assert sorted(w["pid"] for w in ws["workers"]) == [111, 333, 444]
    assert sorted(ws["running_job_ids"]) == sorted([j_live, j_self])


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
        d.finish_run(
            rid,
            status="ok",
            frames_run=1728,
            summary={"oracle_fingerprint": fp, "capture_inputs": capture_inputs_fingerprint(c, sc)},
        )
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
    fresh_rid = int(calls[1].split(":")[1].split("->")[0])

    # H-33: a viblivion_run job compares only against a current golden, never a stale fallback.
    with db.connect() as conn:
        conn.execute("UPDATE runs SET status = 'failed' WHERE id = ?", (fresh_rid,))
    calls.clear()
    db.enqueue_job("viblivion_run", {"scenario": "s_look_around", "auto_compare": True})
    job3 = db.claim_next_job(111)
    assert job3 is not None
    execute_job(cfg, db, job3)
    assert calls == ["viblivion"]  # only the stale golden is left: run, but no compare
    with db.connect() as conn:
        conn.execute("UPDATE runs SET status = 'ok' WHERE id = ?", (fresh_rid,))
    calls.clear()
    db.enqueue_job("viblivion_run", {"scenario": "s_look_around", "auto_compare": True})
    job4 = db.claim_next_job(111)
    assert job4 is not None
    execute_job(cfg, db, job4)
    assert calls == ["viblivion", f"compare:{fresh_rid}->{calls[1].split('->')[1]}"]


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
        summary={
            "oracle_fingerprint": compute_retail_oracle_fingerprint(cfg.sandbox_config_dir),
            "capture_inputs": capture_inputs_fingerprint(cfg, "s_look_around"),
        },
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
                ),
                "capture_inputs": capture_inputs_fingerprint(cfg_arg, sc_name),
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

    # 4. H-03: s_menus_tour ControlsMenu Return click targets Page 1 button (530, 405) -> 530 -75
    # Works both unshifted (3657) and after upstream frame shifts (e.g. 3825).
    mt_txt = (scripts_dir / "s_menus_tour.txt").read_text(encoding="utf-8")
    mt_lines = extract_shim_script_from_retail_script(
        mt_txt, world_anchor_frame=750, scenario_name="s_menus_tour"
    ).splitlines()
    assert any(ln.endswith("mouse_move 530 -75") for ln in mt_lines)
    assert not any("416 -120" in ln for ln in mt_lines)

    mt_shifted_txt = mt_txt.replace("3657 mouse_move 416 -120", "3825 mouse_move 416 -120")
    mt_shifted_lines = extract_shim_script_from_retail_script(
        mt_shifted_txt, world_anchor_frame=750, scenario_name="s_menus_tour"
    ).splitlines()
    assert any(ln.endswith("mouse_move 530 -75") for ln in mt_shifted_lines)
    assert not any("416 -120" in ln for ln in mt_shifted_lines)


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
        "fw 00038EEE 1",
    ]
    bt_lines = [
        ln
        for ln in extract_shim_script_from_retail_script(bt_txt, world_anchor_frame=750).splitlines()
        if ln and not ln.startswith("#")
    ]
    assert any("key_down 0x11" in ln for ln in bt_lines)
    assert any("key_up 0x11" in ln for ln in bt_lines)

    assert "s_triangle_pick_distance_scaling" in idx
    tp_entry = idx["s_triangle_pick_distance_scaling"]
    assert tp_entry["subsystem"] == "Physics & Traps"
    tp_txt = (scripts_dir / "s_triangle_pick_distance_scaling.txt").read_text(encoding="utf-8")
    from vibqa.runners.micro_fuzz import BROKEN_OPCODES_GE_0X157, extract_console_commands
    from vibqa.weather_sync import inject_weather_pins_into_script

    tp_cmds = [cmd for _, cmd in extract_console_commands(tp_txt)]
    assert len(tp_cmds) > 0
    for cmd in tp_cmds:
        head = cmd.split()[0].split(".")[-1].lower()
        assert head not in BROKEN_OPCODES_GE_0X157, f"Broken opcode in {cmd}"
    _, tp_extra_pins = inject_weather_pins_into_script(
        tp_txt, scenario_name="s_triangle_pick_distance_scaling", world_anchor_frame=750
    )
    assert tp_extra_pins == []
    tp_lines = [
        ln
        for ln in extract_shim_script_from_retail_script(
            tp_txt, world_anchor_frame=750, scenario_name="s_triangle_pick_distance_scaling"
        ).splitlines()
        if ln and not ln.startswith("#")
    ]
    assert any("text SetScale 2.0" in ln for ln in tp_lines)
    assert any("text SetScale 0.6" in ln for ln in tp_lines)
    assert any("text GetDisposition player" in ln for ln in tp_lines)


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
            FaceCheck(frame=2001, form_id=0x0001D20A, ok=1, dist=1.2, yaw=math.radians(135.0))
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
        summary=_SHIM_SUMMARY,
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
            shim_dll_sha=_TEST_SHIM_SHA,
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
        shim_dll_sha=_TEST_SHIM_SHA,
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
    assert "7099 mouse_move 145 -36" in w3_txt
    assert "8416 mouse_move 258 -36" in w3_txt
    shim_txt = extract_shim_script_from_retail_script(w3_txt)
    # Tab (0x0F) must close MapMenu after the final 8987 mouse release and before 9243 console cmd
    lines = [ln.strip() for ln in shim_txt.splitlines() if ln.strip() and not ln.startswith("#")]
    close_idx = next(i for i, ln in enumerate(lines) if "key_down 0x0F" in ln and int(ln.split()[0]) > 7500)
    assert "mouse_button 0 up" in lines[close_idx - 1]
    assert "key_up 0x0F" in lines[close_idx + 1]
    assert "text player.setcrimegold 0" in "\n".join(lines[close_idx + 2 :])


def test_alt_f4_quit_flash_disables_end_save_and_preserves_alt_f4() -> None:
    import json

    cp_cfg_path = DEFAULT_REPO_ROOT / "scenarios" / "save_checkpoints.json"
    idx = {
        s["name"]: s
        for s in json.loads(
            (DEFAULT_REPO_ROOT / "scenarios" / "index.json").read_text(encoding="utf-8")
        )["scenarios"]
    }
    assert "s_alt_f4_quit_flash" in idx
    sc = idx["s_alt_f4_quit_flash"]

    # Both scenario flag and save_checkpoints.json disable_end_save_scenarios disable qa_end
    assert resolve_save_checkpoints(sc, config_path=cp_cfg_path) == []
    sc_no_flag = {k: v for k, v in sc.items() if k != "disable_end_save"}
    assert resolve_save_checkpoints(sc_no_flag, config_path=cp_cfg_path) == []

    script_txt = (
        DEFAULT_REPO_ROOT / "scenarios" / "scripts" / "s_alt_f4_quit_flash.txt"
    ).read_text(encoding="utf-8")

    # Retail input builder must not inject `save qa_end` or bump exit_frame
    retail_in, eff_exit, cp_frames, cp_kinds = build_retail_input_with_saves(
        script_txt,
        exit_frame=int(sc["exit_frame"]),
        shot_frames=list(sc["shot_frames"]),
        save_checkpoints=resolve_save_checkpoints(sc_no_flag, config_path=cp_cfg_path),
    )
    assert eff_exit == int(sc["exit_frame"])
    assert cp_frames == {}
    assert cp_kinds == {}
    assert "save qa_end" not in retail_in
    assert "900 alt_f4" in retail_in

    # Viblivion overrides must not inject `save qa_end` or sHarnessConsole when disabled
    ov, _ = build_tier0_harness_overrides(
        sc_no_flag,
        script_text=script_txt,
        save_checkpoints=resolve_save_checkpoints(sc_no_flag, config_path=cp_cfg_path),
        harness_mode="shim",
    )
    ov_dict = {f"{s}:{k}": v for s, k, v in ov}
    assert "save qa_end" not in ov_dict.get("General:sHarnessConsole", "")
    assert "General:sHarnessConsole" not in ov_dict

    # extract_shim_script_from_retail_script preserves `alt_f4` with exact frame mapping
    from vibqa.runners.viblivion_runner import extract_shim_script_from_retail_script

    shim_default = extract_shim_script_from_retail_script(script_txt, world_anchor_frame=750)
    shim_lines = [
        ln.strip() for ln in shim_default.splitlines() if ln.strip() and not ln.startswith("#")
    ]
    assert "30 key_down 0x13" in shim_lines
    assert "33 key_up 0x13" in shim_lines
    assert "150 alt_f4" in shim_lines

    samples = [
        StateSample(
            frame=742, world_frame=0, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        ),
        StateSample(
            frame=900, world_frame=158, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        ),
    ]
    shim_retail = extract_shim_script_from_retail_script(
        script_txt,
        world_anchor_frame=750,
        retail_state_samples=samples,
    )
    shim_retail_lines = [
        ln.strip() for ln in shim_retail.splitlines() if ln.strip() and not ln.startswith("#")
    ]
    assert "38 key_down 0x13" in shim_retail_lines
    assert "41 key_up 0x13" in shim_retail_lines
    assert "158 alt_f4" in shim_retail_lines


def test_scenario_viblivion_ini_overrides_and_retail_filter(tmp_path: Path) -> None:
    from vibqa.runners.viblivion_runner import _resolve_scenario_viblivion_ini_overrides
    from vibqa.sandbox import filter_retail_ini_overrides, normalize_ini_overrides

    # VIBLIVION_ONLY_INI_KEYS must strip Display:iRHIWorkerThreads and Display:iRHIQueueDepth for Retail
    raw_ov = normalize_ini_overrides(
        [
            "Display:iRHIWorkerThreads=0",
            "Display:iRHIQueueDepth=1",
            "Display:iMaxFPS=60",
            "General:bUseEyeEnvMapping=1",
        ]
    )
    assert filter_retail_ini_overrides(raw_ov) == [("General", "bUseEyeEnvMapping", "1")]

    # Per-scenario viblivion_ini_overrides resolves Display:iRHIWorkerThreads=0 for s_alt_f4_quit_flash
    cfg = AppConfig(
        repo_root=DEFAULT_REPO_ROOT,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path,
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "artifacts",
    )
    assert _resolve_scenario_viblivion_ini_overrides(cfg, "s_alt_f4_quit_flash") == [
        ("Display", "iRHIWorkerThreads", "0")
    ]
    assert _resolve_scenario_viblivion_ini_overrides(cfg, "s_walk") == []


def test_retail_render_window_zero_and_shim_clock_high_va(tmp_path: Path, monkeypatch) -> None:
    import json

    import vibqa.runners.retail_oracle as retail_mod
    from vibqa.runners.retail_oracle import STANDIN_DLLS, run_retail_capture
    from vibqa.scenarios import load_scenario_index

    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", tmp_path / "scenarios")
    (tmp_path / "Data").mkdir()
    retail_exe = tmp_path / "Oblivion.exe"
    retail_exe.write_bytes(b"MZ")
    standins_dir = tmp_path / "standins"
    standins_dir.mkdir()
    for dll in STANDIN_DLLS:
        (standins_dir / dll).write_bytes(b"MZ")

    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path,
        retail_exe=retail_exe,
        standins_dir=standins_dir,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    db.sync_scenarios_from_index(load_scenario_index(cfg.scenarios_dir))

    captured: dict[str, object] = {}

    class _FakeProc:
        def __init__(self, cmd, cwd=None, env=None, stdout=None, stderr=None) -> None:
            captured["cmd"] = cmd
            captured["cwd"] = cwd
            captured["env"] = dict(env or {})
            self.returncode = 0

        def poll(self) -> int:
            return 0

    monkeypatch.setattr(
        retail_mod,
        "create_junction",
        lambda link, _target: Path(link).mkdir(parents=True, exist_ok=True),
    )
    monkeypatch.setattr(retail_mod.subprocess, "Popen", _FakeProc)

    monkeypatch.delenv("VIBQA_RETAIL_FPU_PRESERVE", raising=False)
    monkeypatch.setenv("OBLIVION_D3D_FPU_PRESERVE", "1")  # stray parent env must not leak (H-141)
    run = run_retail_capture(cfg, db, "s_look_around")
    env = captured["env"]
    assert isinstance(env, dict)
    assert env["OBLIVION_D3D_DEVTYPE"] == "hal"
    assert env["OBLIVION_D3D_RENDER_WINDOW"] == "0"
    assert "OBLIVION_D3D_FPU_PRESERVE" not in env  # default: D3D9-like 24-bit x87 (H-141)
    summary0 = json.loads(run["summary_json"]) if isinstance(run.get("summary_json"), str) else run["summary"]
    assert "fpu_preserve" not in summary0["capture_inputs"]
    monkeypatch.setenv("VIBQA_RETAIL_FPU_PRESERVE", "1")
    run_p = run_retail_capture(cfg, db, "s_look_around")
    assert captured["env"]["OBLIVION_D3D_FPU_PRESERVE"] == "1"  # type: ignore[index]
    raw_p = run_p.get("summary_json")
    summary_p = json.loads(raw_p) if isinstance(raw_p, str) else run_p["summary"]
    assert summary_p["capture_inputs"]["fpu_preserve"] is True
    monkeypatch.delenv("VIBQA_RETAIL_FPU_PRESERVE")

    summary = json.loads(run["summary_json"]) if isinstance(run.get("summary_json"), str) else run["summary"]
    fp = summary["oracle_fingerprint"]
    assert fp["version"] == 7
    assert fp["render_window"] == 0
    assert fp["havok_max_time"] == "0.0166667"

    shim_cpp = (DEFAULT_REPO_ROOT / "tools" / "vib_shim" / "vib_sdl2_shim.cpp").read_text(encoding="utf-8")
    tokens = ("g_baseTick = GetTickCount64()", "HkQPF", "VIBQA_FILETIME_FRAME_OFFSET", "VIBQA_FORCE_HIGH_VA")
    for token in tokens:
        assert token in shim_cpp
    assert (DEFAULT_REPO_ROOT / "tools" / "vib_shim" / "out" / "vib_sdl2_shim.dll").is_file()


def test_viblivion_runner_and_cli_wire_weather_sync_high_va_and_guard_heap(
    tmp_path: Path, monkeypatch
) -> None:
    import json

    import vibqa.cli as cli_mod
    import vibqa.runners.viblivion_runner as vr_mod
    from vibqa.runners.viblivion_runner import run_viblivion_scenario
    from vibqa.scenarios import load_scenario_index

    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", tmp_path / "scenarios")
    (tmp_path / "Data").mkdir()
    retail_exe = tmp_path / "Oblivion.exe"
    retail_exe.write_bytes(b"MZ")

    vib_dir = tmp_path / "vib_build"
    (vib_dir / "viblivion").mkdir(parents=True)
    vib_exe = vib_dir / "Oblivion64.exe"
    vib_exe.write_bytes(b"MZ")
    (vib_dir / "viblivion" / "SDL2.dll").write_bytes(b"MZ")
    shim_dll = tmp_path / "tools" / "vib_shim" / "out" / "vib_sdl2_shim.dll"
    shim_dll.parent.mkdir(parents=True)
    shim_dll.write_bytes(b"MZ")

    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path,
        retail_exe=retail_exe,
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    db.sync_scenarios_from_index(load_scenario_index(cfg.scenarios_dir))
    r_build = db.create_build(engine_kind="retail", label="retail", exe_path=str(retail_exe))
    v_build = db.create_build(engine_kind="viblivion", label="v0.0.3", exe_path=str(vib_exe))

    # Create a matching weather_sync Retail reference run with state.log world_frame=0 @ frame 744
    r_run = db.create_run(build_id=r_build, engine_kind="retail", scenario_name="s_city_chorrol")
    r_art_dir = cfg.golden_dir / "s_city_chorrol" / f"run_{r_run}"
    r_art_dir.mkdir(parents=True, exist_ok=True)
    st_p = r_art_dir / "state.log"
    st_p.write_text(
        "ST frame=744 mode=1 cflags=0x00 cellid=000313B2 f24=0 f28=0 f2c=0 f30=0 f34=0\n"
        "ST frame=2000 mode=1 cflags=0x00 cellid=0003C123 f24=0 f28=3f800000 f2c=0 f30=0 f34=0\n",
        encoding="utf-8",
    )
    db.add_artifact(
        run_id=r_run,
        kind="state_log",
        rel_path=str(st_p.relative_to(cfg.artifacts_root)),
        sha256="abc",
    )
    db.finish_run(r_run, status="ok", summary={"weather_sync": True})

    captured: dict[str, object] = {}

    class _FakeProc:
        def __init__(self, cmd, cwd=None, env=None, stdout=None, stderr=None) -> None:
            captured["env"] = dict(env or {})
            captured["shim_input"] = (Path(str(cwd)) / "shim_input.txt").read_text(encoding="utf-8")
            self.returncode = 0

        def poll(self) -> int:
            return 0

    monkeypatch.setattr(
        vr_mod,
        "create_junction",
        lambda link, _target: Path(link).mkdir(parents=True, exist_ok=True),
    )
    monkeypatch.setattr(vr_mod.subprocess, "Popen", _FakeProc)

    monkeypatch.setenv("VIBQA_FILETIME_WORLD_FRAME", "9999")
    monkeypatch.setenv("VIBQA_STATE_LOG", "stale.jsonl")
    monkeypatch.setenv("VIBQA_PDB_RVAS", '{"pPlayer":"0x1"}')
    monkeypatch.setenv("TES4_ALLOW_MULTI", "0")

    v_run = run_viblivion_scenario(
        cfg,
        db,
        "s_city_chorrol",
        build_id=v_build,
        harness_mode="shim",
        weather_sync=True,
        force_high_va=True,
        guard_heap=2,
        retail_run_id=r_run,
    )
    env = captured["env"]
    assert isinstance(env, dict)
    assert env["VIBQA_SHIM_ENABLED"] == "1"
    assert "VIBQA_RETAIL_WORLD_FRAME" not in env
    assert env["VIBQA_FILETIME_WORLD_FRAME"] == "744"
    assert env["VIBQA_FILETIME_FRAME_OFFSET"] == "631"
    assert "VIBQA_PDB_RVAS" not in env
    assert "VIBQA_STATE_LOG" not in env
    assert env["VIBQA_FORCE_HIGH_VA"] == "1"
    assert env["TES4_GUARD_HEAP"] == "2"
    assert env["TES4_ALLOW_MULTI"] == "1"
    assert Path(env["TES4_USER_DIR"]).parent == cfg.sandboxes_dir
    assert "text fw 00038EEE 1" in str(captured["shim_input"])
    assert "text set gamehour to 12" in str(captured["shim_input"])

    summary = (
        json.loads(v_run["summary_json"])
        if isinstance(v_run.get("summary_json"), str)
        else v_run["summary"]
    )
    assert summary["weather_sync"] is True
    assert summary["force_high_va"] is True
    assert summary["guard_heap"] == 2
    assert summary["gpu_profile"] == "default"
    assert len(summary["weather_pin_events"]) == 2

    # CLI flag forwarding sanity check on `run-ab`
    cli_calls: list[dict[str, object]] = []
    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(
        cli_mod,
        "run_retail_capture",
        lambda *_a, **kw: cli_calls.append({"fn": "retail", **kw}) or {"id": r_run, "status": "ok"},
    )
    monkeypatch.setattr(
        cli_mod,
        "run_viblivion_scenario",
        lambda *_a, **kw: cli_calls.append({"fn": "vib", **kw}) or {"id": 999, "status": "ok", "summary": {}},
    )
    monkeypatch.setattr(cli_mod, "compare_runs", lambda *_a, **_kw: {"scorecard": {"headline_pct": 100.0}})
    rc = cli_mod.main(
        [
            "run-ab",
            "s_city_chorrol",
            "--shim",
            "--weather-sync",
            "--high-va",
            "--guard-heap",
            "2",
            "--refresh-retail",
        ]
    )
    assert rc == 0
    assert cli_calls[0]["weather_sync"] is True
    assert cli_calls[1]["weather_sync"] is True
    assert cli_calls[1]["force_high_va"] is True
    assert cli_calls[1]["guard_heap"] == 2
    assert cli_calls[1]["retail_run_id"] == r_run


def _make_minimal_vib_env(tmp_path: Path) -> tuple[AppConfig, Database, int, Path]:
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", tmp_path / "sandbox_config")
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", tmp_path / "scenarios")
    (tmp_path / "Data").mkdir()
    retail_exe = tmp_path / "Oblivion.exe"
    retail_exe.write_bytes(b"MZ")

    vib_dir = tmp_path / "vib_build"
    (vib_dir / "viblivion").mkdir(parents=True)
    vib_exe = vib_dir / "Oblivion64.exe"
    vib_exe.write_bytes(b"MZ")
    (vib_dir / "viblivion" / "SDL2.dll").write_bytes(b"MZ")
    shim_dll = tmp_path / "tools" / "vib_shim" / "out" / "vib_sdl2_shim.dll"
    shim_dll.parent.mkdir(parents=True, exist_ok=True)
    shim_dll.write_bytes(b"MZ")

    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path,
        retail_exe=retail_exe,
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()
    from vibqa.scenarios import load_scenario_index

    db.sync_scenarios_from_index(load_scenario_index(cfg.scenarios_dir))
    v_build = db.create_build(engine_kind="viblivion", label="v-test", exe_path=str(vib_exe))
    return cfg, db, v_build, vib_exe


def test_pdb_resolver_noop_without_pdb_and_shim_face_state_ingestion(
    tmp_path: Path, monkeypatch
) -> None:
    import json

    import pytest

    import vibqa.runners.viblivion_runner as vr_mod
    from vibqa.compare.state_diff import FaceCheck
    from vibqa.runners.viblivion_runner import (
        _resolve_pdb_rvas_for_exe,
        extract_shim_script_from_retail_script,
        run_viblivion_scenario,
    )
    from vibqa.scenarios import load_scenario_index

    cfg, db, v_build, vib_exe = _make_minimal_vib_env(tmp_path)

    # 1. Stripped release build without sibling .pdb -> immediate {}
    assert _resolve_pdb_rvas_for_exe(vib_exe) == {}
    assert _resolve_pdb_rvas_for_exe(tmp_path / "does_not_exist.exe") == {}

    # Corrupt sibling .pdb must also fail cleanly without crashing
    corrupt_pdb = vib_exe.with_suffix(".pdb")
    corrupt_pdb.write_bytes(b"NOT_A_VALID_PDB")
    assert _resolve_pdb_rvas_for_exe(vib_exe) == {}
    corrupt_pdb.unlink()

    # Optional read-only smoke test against local Oblivion.pdb if present
    local_exe = DEFAULT_REPO_ROOT.parent / "viblivion" / "build" / "x64" / "Oblivion.exe"
    if local_exe.is_file() and local_exe.with_suffix(".pdb").is_file():
        real_rvas = _resolve_pdb_rvas_for_exe(local_exe)
        assert {"pPlayer", "im", "sky", "get_form"} <= set(real_rvas)
        assert all(isinstance(v, int) and v > 0 for v in real_rvas.values())

    # 2. emit_shim_face keeps console typing 1:1 and preserves default Heading fallback when False
    db_txt = (DEFAULT_REPO_ROOT / "scenarios" / "scripts" / "s_dialogue_barter.txt").read_text(
        encoding="utf-8"
    )
    shim_no_face = extract_shim_script_from_retail_script(
        db_txt, world_anchor_frame=742, scenario_name="s_dialogue_barter", emit_shim_face=False
    )
    assert " face " not in shim_no_face
    shim_with_face = extract_shim_script_from_retail_script(
        db_txt, world_anchor_frame=742, scenario_name="s_dialogue_barter", emit_shim_face=True
    )
    assert "1259 face 0001D20A" in shim_with_face
    assert "text coc ICMarketDistrictThreeBrothersTradeGoods" in shim_with_face

    idx = {e["name"]: e for e in load_scenario_index(cfg.scenarios_dir)}
    ov_face, _ = build_tier0_harness_overrides(
        idx["s_dialogue_barter"],
        script_text=db_txt,
        retail_face_checks=[
            FaceCheck(frame=2001, form_id=0x0001D20A, ok=1, dist=1.2, yaw=math.radians(135.0))
        ],
        harness_mode="shim",
        emit_shim_face=True,
    )
    assert "Heading " not in dict((f"{s}:{k}", v) for s, k, v in ov_face).get(
        "General:sHarnessConsole", ""
    )

    # 3. Mocked PDB RVAs enable VIBQA_PDB_RVAS, VIBQA_STATE_LOG, shim_face, and non-empty ingestion
    fake_rvas = {
        "pPlayer": 0x10511F8,
        "im": 0x1053970,
        "sky": 0x1052B70,
        "get_form": 0x7B6B0,
    }
    monkeypatch.setattr(vr_mod, "_resolve_pdb_rvas_for_exe", lambda _p: dict(fake_rvas))
    monkeypatch.setattr(
        vr_mod,
        "create_junction",
        lambda link, _target: Path(link).mkdir(parents=True, exist_ok=True),
    )

    state_payload = json.dumps(
        {
            "frame": 750,
            "world_frame": 0,
            "mode": 1,
            "cell_id": "0x000313B2",
            "cflags": 0,
            "pos": [0, 0, 0],
            "rot": [0, 0],
        },
        separators=(",", ":"),
    ) + "\n"
    captured: dict[str, object] = {}

    def _make_popen(write_state: str):
        class _FakeProc:
            def __init__(self, cmd, cwd=None, env=None, stdout=None, stderr=None) -> None:
                sb = Path(str(cwd))
                captured["env"] = dict(env or {})
                captured["shim_input"] = (sb / "shim_input.txt").read_text(encoding="utf-8")
                captured["ini"] = (sb / "Oblivion.ini").read_text(encoding="latin-1")
                (sb / "Harness.log").write_text("main menu up\nin world\nquit\n", encoding="utf-8")
                (sb / "shim_state.jsonl").write_text(write_state, encoding="utf-8")
                (sb / "shim.log").write_text(f"window: headless={env['VIBQA_HEADLESS']}\n")
                (sb / "Repro.log").write_text("road: PASS\n")
                (sb / "Repro_ahead.png").write_bytes(b"test capture")
                self.returncode = 0

            def poll(self) -> int:
                return 0

        return _FakeProc

    monkeypatch.delenv("VIBQA_HEADLESS", raising=False)
    monkeypatch.setattr(vr_mod.subprocess, "Popen", _make_popen(state_payload))
    r_ok = run_viblivion_scenario(cfg, db, "s_dialogue_barter", build_id=v_build, harness_mode="shim")
    env = captured["env"]
    assert isinstance(env, dict)
    assert env["VIBQA_PDB_RVAS"] == json.dumps(
        {k: hex(v) for k, v in fake_rvas.items()}, separators=(",", ":")
    )
    assert env["VIBQA_STATE_LOG"].endswith("shim_state.jsonl")
    assert "face 0001D20A" in str(captured["shim_input"])
    assert "Heading " not in str(captured["ini"])
    kinds = {a["kind"] for a in r_ok["artifacts"]}
    assert {"shim_state_jsonl", "repro_log", "repro_png"} <= kinds
    assert "shot_png" not in kinds
    assert r_ok["summary"]["headless"] is True
    assert r_ok["summary"]["headless_active"] is True

    # Empty 0-byte shim_state.jsonl must NOT be registered in db
    monkeypatch.setenv("VIBQA_HEADLESS", "0")
    monkeypatch.setattr(vr_mod.subprocess, "Popen", _make_popen(""))
    r_empty = run_viblivion_scenario(
        cfg, db, "s_dialogue_barter", build_id=v_build, harness_mode="shim"
    )
    assert not any(a["kind"] == "shim_state_jsonl" for a in r_empty["artifacts"])
    assert r_empty["summary"]["headless"] is False
    assert r_empty["summary"]["headless_active"] is False

    # Invalid gpu_profile raises ValueError before creating a run
    with pytest.raises(ValueError, match="Unsupported gpu_profile"):
        run_viblivion_scenario(
            cfg, db, "s_dialogue_barter", build_id=v_build, gpu_profile="invalid_profile"
        )


def test_gpu_profile_wiring_and_error_handling(tmp_path: Path, monkeypatch) -> None:
    import pytest

    import vibqa.cli as cli_mod
    import vibqa.runners.viblivion_runner as vr_mod
    from vibqa.compare.gpu_profiles import LAYER_PROFILES, VulkanLayerUnavailableError
    from vibqa.runners.viblivion_runner import run_viblivion_scenario

    cfg, db, v_build, _ = _make_minimal_vib_env(tmp_path)
    monkeypatch.setattr(
        vr_mod,
        "create_junction",
        lambda link, _target: Path(link).mkdir(parents=True, exist_ok=True),
    )

    seen: dict[str, object] = {}

    def _fake_build_gpu_env(profile, sb_dir, base_env=None, **_kw):
        seen["profile"] = profile
        seen["sb_dir"] = sb_dir
        out = dict(base_env or {})
        out["VK_INSTANCE_LAYERS"] = LAYER_PROFILES
        out["VK_KHRONOS_PROFILES_PROFILE_NAME"] = "VP_VIBLIVION_amd_d32fs8"
        return out

    class _FakeProc:
        def __init__(self, cmd, cwd=None, env=None, stdout=None, stderr=None) -> None:
            seen["env"] = dict(env or {})
            (Path(str(cwd)) / "Harness.log").write_text("in world\nquit\n", encoding="utf-8")
            self.returncode = 0

        def poll(self) -> int:
            return 0

    monkeypatch.setattr(vr_mod, "build_gpu_profile_env", _fake_build_gpu_env)
    monkeypatch.setattr(vr_mod.subprocess, "Popen", _FakeProc)

    run = run_viblivion_scenario(
        cfg,
        db,
        "s_walk",
        build_id=v_build,
        harness_mode="shim",
        gpu_profile="amd_d32fs8",
    )
    assert seen["profile"] == "amd_d32fs8"
    assert isinstance(seen["env"], dict)
    assert seen["env"]["VK_INSTANCE_LAYERS"] == LAYER_PROFILES
    assert run["summary"]["gpu_profile"] == "amd_d32fs8"

    # Missing Vulkan layer marks DB run failed (no orphan running row) and CLI returns 1 cleanly
    def _raise_missing(*_a, **_kw):
        raise VulkanLayerUnavailableError("Missing VK_LAYER_KHRONOS_profiles")

    monkeypatch.setattr(vr_mod, "build_gpu_profile_env", _raise_missing)
    with pytest.raises(VulkanLayerUnavailableError, match="VK_LAYER_KHRONOS_profiles"):
        run_viblivion_scenario(cfg, db, "s_walk", build_id=v_build, gpu_profile="amd_d32fs8")
    assert db.active_runs() == []

    # CLI forwarding for --gpu-profile on run-viblivion, run-ab, and sweep
    cli_calls: list[dict[str, object]] = []
    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(
        cli_mod,
        "run_viblivion_scenario",
        lambda *_a, **kw: cli_calls.append(dict(kw)) or {"id": 1, "status": "ok", "summary": {}},
    )
    assert cli_mod.main(["run-viblivion", "s_walk", "--gpu-profile", "vk_validation"]) == 0
    assert cli_calls[-1]["gpu_profile"] == "vk_validation"

    monkeypatch.setattr(
        cli_mod,
        "run_retail_capture",
        lambda *_a, **_kw: {"id": 10, "status": "ok"},
    )
    monkeypatch.setattr(cli_mod, "compare_runs", lambda *_a, **_kw: {"scorecard": {}})
    assert (
        cli_mod.main(
            ["run-ab", "s_walk", "--refresh-retail", "--gpu-profile", "amd_d32fs8_validation"]
        )
        == 0
    )
    assert cli_calls[-1]["gpu_profile"] == "amd_d32fs8_validation"

    sweep_ns: list[object] = []
    monkeypatch.setattr(cli_mod, "_run_sweep_cmd", lambda _c, a: sweep_ns.append(a) or 0)
    assert cli_mod.main(["sweep", "--gpu-profile", "amd_d32fs8"]) == 0
    assert sweep_ns[0].gpu_profile == "amd_d32fs8"

    # Clean JSON error when run-viblivion hits VulkanLayerUnavailableError
    monkeypatch.setattr(cli_mod, "run_viblivion_scenario", _raise_missing)
    assert cli_mod.main(["run-viblivion", "s_walk", "--gpu-profile", "amd_d32fs8"]) == 1


def test_cli_new_subcommands_audit_coverage_micro_fuzz_and_cross_save(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    import json

    import vibqa.cli as cli_mod

    cfg, _db, _, _ = _make_minimal_vib_env(tmp_path)
    src_dir = tmp_path / "vib_src"
    (src_dir / "TESShared").mkdir(parents=True)
    (src_dir / "TESShared" / "Test.cpp").write_text("#ifdef TES4_PTR64\n#endif\n", encoding="utf-8")
    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)

    # 1. audit-coverage --json
    assert cli_mod.main(["audit-coverage", "--src-dir", str(src_dir), "--top", "5", "--json"]) == 0
    cov_out = json.loads(capsys.readouterr().out)
    assert cov_out["scenarios_count"] >= 1
    assert "menus" in cov_out and "commands" in cov_out and "macro_hotspots" in cov_out
    assert cov_out["macro_hotspots"]["available"] is True

    # 2. micro-fuzz --dry-run --json
    assert (
        cli_mod.main(
            [
                "micro-fuzz",
                "--category",
                "av_math,magic_effects",
                "--seeds",
                "2",
                "--fps-list",
                "60,240",
                "--dry-run",
                "--json",
            ]
        )
        == 0
    )
    mf_dry = json.loads(capsys.readouterr().out)
    assert mf_dry["ok"] is True
    assert mf_dry["dry_run"] is True
    assert mf_dry["seeds"] == [1, 2]
    assert mf_dry["categories"] == ["av_math", "magic_effects"]
    assert mf_dry["fps_list"] == [60, 240]
    assert mf_dry["case_count"] == 4
    assert mf_dry["run_count"] == 8
    assert all(c["opcode_violations"] == [] for c in mf_dry["cases"])

    # Mocked non-dry-run micro-fuzz --json
    mf_calls: list[dict[str, object]] = []

    def _fake_mf_batch(**kw):
        mf_calls.append(dict(kw))
        return {
            "ok": True,
            "total_count": 1,
            "passed_count": 1,
            "failed_count": 0,
            "failures": [],
            "results": [],
        }

    monkeypatch.setattr(cli_mod, "run_micro_fuzz_batch", _fake_mf_batch)
    assert (
        cli_mod.main(
            [
                "micro-fuzz",
                "--category",
                "all",
                "--seeds",
                "3",
                "--fps-list",
                "60,240",
                "--build-id",
                "7",
                "--json",
            ]
        )
        == 0
    )
    mf_live = json.loads(capsys.readouterr().out)
    assert mf_live["ok"] is True
    assert mf_calls[0]["seeds"] == [1, 2, 3]
    assert mf_calls[0]["fps_list"] == [60, 240]
    assert mf_calls[0]["build_id"] == 7
    assert len(mf_calls[0]["categories"]) == 5

    # 3. Mocked cross-save --json
    seed_save = tmp_path / "seed.ess"
    seed_save.write_bytes(b"TES4SAVEGAME")
    cs_calls: list[dict[str, object]] = []

    def _fake_cross_save(c, save_path, direction, **kw):
        cs_calls.append({"save_path": save_path, "direction": direction, **kw})
        return {
            "ok": True,
            "direction": direction,
            "src_save": str(save_path),
            "roundtrip_save": str(tmp_path / "out.ess"),
            "ess_diff": {"comparable": True, "save_match_pct": 100.0, "discrete_failures": 0},
            "error": None,
        }

    monkeypatch.setattr(cli_mod, "run_cross_save_roundtrip", _fake_cross_save)
    assert (
        cli_mod.main(
            [
                "cross-save",
                str(seed_save),
                "--direction",
                "retail_to_viblivion",
                "--build-id",
                "4",
                "--timeout",
                "120",
                "--keep-sandbox",
                "--json",
            ]
        )
        == 0
    )
    cs_out = json.loads(capsys.readouterr().out)
    assert cs_out["ok"] is True
    assert cs_calls[0]["save_path"] == seed_save
    assert cs_calls[0]["direction"] == "retail_to_viblivion"
    assert cs_calls[0]["build_id"] == 4
    assert cs_calls[0]["timeout_s"] == 120
    assert cs_calls[0]["keep_sandbox"] is True
    assert cs_calls[0]["db"] is not None

    monkeypatch.setattr(
        cli_mod,
        "run_cross_save_roundtrip",
        lambda *_a, **_kw: {"ok": False, "direction": "viblivion_to_retail", "error": "diff"},
    )
    assert cli_mod.main(["cross-save", str(seed_save), "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False


def test_sweep_parallel_defaults_and_clamping(tmp_path: Path, monkeypatch, capsys) -> None:
    import json

    import vibqa.cli as cli_mod

    # Parser defaults
    parsed: list[object] = []
    monkeypatch.setattr(cli_mod, "_run_sweep_cmd", lambda _c, a: parsed.append(a) or 0)
    assert cli_mod.main(["sweep"]) == 0
    assert parsed[0].parallel_retail == 4
    assert parsed[0].parallel_viblivion is None
    monkeypatch.undo()

    cfg, db, _v_build, _ = _make_minimal_vib_env(tmp_path)
    with db.connect() as conn:
        assert conn.execute("PRAGMA busy_timeout").fetchone()[0] == 30000

    ret_b = db.create_build(engine_kind="retail", label="retail")
    fp = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir,
        width=640,
        height=480,
        ffdup=0,
        state_every=1,
        ini_overrides=None,
        weather_sync=False,
    )
    r_ret = db.create_run(build_id=ret_b, engine_kind="retail", scenario_name="s_walk")
    db.finish_run(
        r_ret,
        status="ok",
        summary={"oracle_fingerprint": fp, "capture_inputs": capture_inputs_fingerprint(cfg, "s_walk")},
    )

    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(
        cli_mod,
        "run_viblivion_scenario",
        lambda *_a, **_kw: {
            "id": 77,
            "status": "ok",
            "summary": {"wall_seconds": 0.1, "shots_captured": 1, "shots_expected": 1},
        },
    )
    monkeypatch.setattr(
        cli_mod,
        "compare_runs",
        lambda *_a, **_kw: {
            "scorecard": {
                "headline_pct": 100.0,
                "verdict_label": "MATCH",
                "hard_gate_failed": False,
                "tracks": {
                    "visual": {"pct": 100.0},
                    "state_memory": {"pct": 100.0},
                    "audio_config": {"pct": 100.0},
                    "stability_rhi": {"pct": 100.0},
                },
            }
        },
    )
    monkeypatch.setattr(cli_mod, "_SWEEP_COMPARE_EXECUTOR", concurrent.futures.ThreadPoolExecutor)

    cases = [
        (["--shim"], 4, 8),
        ([], 4, 1),
        (["--parallel-retail", "0", "--parallel-viblivion", "99"], 1, 16),
        (["--shim", "--parallel-retail", "25", "--parallel-viblivion", "-3"], 16, 1),
    ]
    for idx, (extra_args, exp_pr, exp_pv) in enumerate(cases):
        rep_path = tmp_path / f"rep_{idx}.json"
        rc = cli_mod.main(
            ["sweep", "--scenarios", "s_walk", "--report-out", str(rep_path), *extra_args]
        )
        assert rc == 0
        out_txt = capsys.readouterr().out
        assert f"parallel_retail={exp_pr} parallel_viblivion={exp_pv}" in out_txt
        rep = json.loads(rep_path.read_text(encoding="utf-8"))
        assert rep["parallel_retail"] == exp_pr
        assert rep["parallel_viblivion"] == exp_pv
        assert rep["results"]["s_walk"]["status"] == "ok"


def test_sweep_pipelined_overlap_and_parallel_viblivion(tmp_path: Path, monkeypatch) -> None:
    import json
    import threading

    import vibqa.cli as cli_mod

    cfg, db, v_build, _ = _make_minimal_vib_env(tmp_path)
    confirmed = db.list_scenarios(status="confirmed")
    assert len(confirmed) >= 4
    sc_cached, sc_fast, sc_slow, sc_ret_fail = (str(s["name"]) for s in confirmed[:4])

    ret_b = db.create_build(engine_kind="retail", label="retail")
    fp = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir,
        width=640,
        height=480,
        ffdup=0,
        state_every=1,
        ini_overrides=None,
        weather_sync=False,
    )
    r_cached = db.create_run(build_id=ret_b, engine_kind="retail", scenario_name=sc_cached)
    db.finish_run(
        r_cached,
        status="ok",
        summary={"oracle_fingerprint": fp, "capture_inputs": capture_inputs_fingerprint(cfg, sc_cached)},
    )

    cached_vib_entered = threading.Event()
    two_vib_concurrent = threading.Event()
    slow_retail_done = threading.Event()
    vib_barrier = threading.Barrier(2, timeout=5.0)
    state_lock = threading.Lock()
    active_vib = 0
    max_active_vib = 0
    vib_before_slow_retail: list[str] = []

    def _fake_retail(_cfg, database: Database, sc_name: str, **_kw):
        if sc_name == sc_ret_fail:
            return {"id": 9001, "status": "error", "summary": {"diagnostic": "retail boom"}}
        if sc_name == sc_fast:
            assert cached_vib_entered.wait(timeout=5.0), "cached scenario did not start before retail"
        elif sc_name == sc_slow:
            assert two_vib_concurrent.wait(timeout=5.0), "viblivion workers did not overlap"
            slow_retail_done.set()
        rid = database.create_run(build_id=ret_b, engine_kind="retail", scenario_name=sc_name)
        database.finish_run(
            rid,
            status="ok",
            summary={
                "oracle_fingerprint": fp,
                "wall_seconds": 0.1,
                "capture_inputs": capture_inputs_fingerprint(_cfg, sc_name),
            },
        )
        ret_run = database.get_run(rid)
        assert ret_run is not None
        return ret_run

    def _fake_vib(_cfg, database: Database, sc_name: str, build_id: int, **_kw):
        nonlocal active_vib, max_active_vib
        with state_lock:
            active_vib += 1
            max_active_vib = max(max_active_vib, active_vib)
            if not slow_retail_done.is_set():
                vib_before_slow_retail.append(sc_name)
        try:
            if sc_name == sc_cached:
                cached_vib_entered.set()
                vib_barrier.wait()
            elif sc_name == sc_fast:
                vib_barrier.wait()
                two_vib_concurrent.set()
            vid = database.create_run(build_id=build_id, engine_kind="viblivion", scenario_name=sc_name)
            database.finish_run(
                vid,
                status="ok",
                summary={
                    "wall_seconds": 0.2,
                    "shots_captured": 1,
                    "shots_expected": 1,
                    "saves_captured": 0,
                    "perf": {"avg_fps": 60.0},
                },
            )
            vib_run = database.get_run(vid)
            assert vib_run is not None
            return vib_run
        finally:
            with state_lock:
                active_vib -= 1

    def _fake_compare(_cfg, _db, _base_id: int, _cand_id: int, **_kw):
        return {
            "scorecard": {
                "headline_pct": 99.0,
                "verdict_label": "MATCH",
                "hard_gate_failed": False,
                "tracks": {
                    "visual": {"pct": 99.0},
                    "state_memory": {"pct": 100.0},
                    "audio_config": {"pct": 100.0},
                    "stability_rhi": {"pct": 100.0},
                },
            }
        }

    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(cli_mod, "run_retail_capture", _fake_retail)
    monkeypatch.setattr(cli_mod, "run_viblivion_scenario", _fake_vib)
    monkeypatch.setattr(cli_mod, "compare_runs", _fake_compare)
    monkeypatch.setattr(cli_mod, "_SWEEP_COMPARE_EXECUTOR", concurrent.futures.ThreadPoolExecutor)

    rep_path = tmp_path / "pipelined_report.json"
    rc = cli_mod.main(
        [
            "sweep",
            "--build-id",
            str(v_build),
            "--shim",
            "--scenarios",
            ",".join([sc_cached, sc_fast, sc_slow, sc_ret_fail]),
            "--overlap-retail",
            "--report-out",
            str(rep_path),
        ]
    )
    assert rc == 0
    assert sc_cached in vib_before_slow_retail
    assert sc_fast in vib_before_slow_retail
    assert two_vib_concurrent.is_set()
    assert max_active_vib >= 2

    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert rep["parallel_retail"] == 4
    assert rep["parallel_viblivion"] == 8
    assert rep["finished_at"]
    assert rep["results"][sc_cached]["status"] == "ok"
    assert rep["results"][sc_fast]["status"] == "ok"
    assert rep["results"][sc_slow]["status"] == "ok"
    assert rep["results"][sc_ret_fail]["status"] == "retail_failed"
    assert "retail boom" in rep["results"][sc_ret_fail]["error"]


def test_sweep_captures_missing_retail_before_any_viblivion(tmp_path: Path, monkeypatch) -> None:
    """H-38: by default no viblivion game runs while a Retail golden is being captured."""
    import json
    import threading

    import vibqa.cli as cli_mod

    cfg, db, v_build, _ = _make_minimal_vib_env(tmp_path)
    confirmed = db.list_scenarios(status="confirmed")
    assert len(confirmed) >= 3
    sc_cached, sc_new1, sc_new2 = (str(s["name"]) for s in confirmed[:3])

    ret_b = db.create_build(engine_kind="retail", label="retail")
    fp = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir, width=640, height=480, ffdup=0, state_every=1,
        ini_overrides=None, weather_sync=False,
    )
    r_cached = db.create_run(build_id=ret_b, engine_kind="retail", scenario_name=sc_cached)
    db.finish_run(
        r_cached,
        status="ok",
        summary={"oracle_fingerprint": fp, "capture_inputs": capture_inputs_fingerprint(cfg, sc_cached)},
    )

    lock = threading.Lock()
    events: list[str] = []
    retail_active = 0
    overlap_seen: list[str] = []

    def _fake_retail(_cfg, database: Database, sc_name: str, **_kw):
        nonlocal retail_active
        with lock:
            retail_active += 1
            events.append(f"retail:{sc_name}")
        try:
            threading.Event().wait(0.2)
            rid = database.create_run(build_id=ret_b, engine_kind="retail", scenario_name=sc_name)
            database.finish_run(
                rid,
                status="ok",
                summary={"oracle_fingerprint": fp, "wall_seconds": 0.2,
                         "capture_inputs": capture_inputs_fingerprint(_cfg, sc_name)},
            )
            return database.get_run(rid)
        finally:
            with lock:
                retail_active -= 1

    def _fake_vib(_cfg, database: Database, sc_name: str, build_id: int, **_kw):
        with lock:
            events.append(f"vib:{sc_name}")
            if retail_active:
                overlap_seen.append(sc_name)
        vid = database.create_run(build_id=build_id, engine_kind="viblivion", scenario_name=sc_name)
        database.finish_run(vid, status="ok", summary={"wall_seconds": 0.1, "perf": {"avg_fps": 60.0}})
        return database.get_run(vid)

    def _fake_compare(_cfg, _db, _base_id: int, _cand_id: int, **_kw):
        return {"scorecard": {"headline_pct": 99.0, "verdict_label": "MATCH", "tracks": {}}}

    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(cli_mod, "run_retail_capture", _fake_retail)
    monkeypatch.setattr(cli_mod, "run_viblivion_scenario", _fake_vib)
    monkeypatch.setattr(cli_mod, "compare_runs", _fake_compare)
    monkeypatch.setattr(cli_mod, "_SWEEP_COMPARE_EXECUTOR", concurrent.futures.ThreadPoolExecutor)

    rep_path = tmp_path / "retail_first.json"
    rc = cli_mod.main(
        ["sweep", "--build-id", str(v_build), "--shim",
         "--scenarios", ",".join([sc_cached, sc_new1, sc_new2]), "--report-out", str(rep_path)]
    )
    assert rc == 0
    assert overlap_seen == []
    first_vib = min(i for i, e in enumerate(events) if e.startswith("vib:"))
    assert all(e.startswith("retail:") for e in events[:first_vib])
    assert sorted(e for e in events if e.startswith("vib:")) == sorted(
        f"vib:{s}" for s in (sc_cached, sc_new1, sc_new2)
    )
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert all(rep["results"][s]["status"] == "ok" for s in (sc_cached, sc_new1, sc_new2))


def test_sweep_longest_first_and_compare_off_the_viblivion_slot(tmp_path: Path, monkeypatch) -> None:
    """H-27: longest scenarios start first, a running comparison does not hold the viblivion slot,
    and a comparison exception is recorded per scenario instead of aborting the sweep."""
    import json
    import threading

    import vibqa.cli as cli_mod

    cfg, db, v_build, _ = _make_minimal_vib_env(tmp_path)
    confirmed = db.list_scenarios(status="confirmed")[:3]
    assert len(confirmed) == 3
    names = [str(s["name"]) for s in confirmed]
    exit_frames = {str(s["name"]): int(s.get("exit_frame") or 1800) for s in confirmed}
    expected_order = sorted(names, key=lambda n: (-exit_frames[n], n))

    ret_b = db.create_build(engine_kind="retail", label="retail")
    fp = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir,
        width=640,
        height=480,
        ffdup=0,
        state_every=1,
        ini_overrides=None,
        weather_sync=False,
    )
    for n in names:
        rid = db.create_run(build_id=ret_b, engine_kind="retail", scenario_name=n)
        db.finish_run(
            rid,
            status="ok",
            summary={"oracle_fingerprint": fp, "capture_inputs": capture_inputs_fingerprint(cfg, n)},
        )

    vib_order: list[str] = []
    second_vib_started = threading.Event()

    def _fake_vib(_cfg, database: Database, sc_name: str, build_id: int, **_kw):
        vib_order.append(sc_name)
        if len(vib_order) == 2:
            second_vib_started.set()
        vid = database.create_run(build_id=build_id, engine_kind="viblivion", scenario_name=sc_name)
        database.finish_run(vid, status="ok", summary={"shots_captured": 1, "shots_expected": 1})
        out = database.get_run(vid)
        assert out is not None
        return out

    first_cmp_saw_next_vib: list[bool] = []

    def _fake_compare(_cfg, database: Database, _base_id: int, cand_id: int, **_kw):
        run = database.get_run(cand_id)
        assert run is not None
        if run["scenario_name"] == expected_order[0]:
            # With one viblivion slot, the next game can only start if this comparison
            # is not occupying that slot.
            first_cmp_saw_next_vib.append(second_vib_started.wait(timeout=5.0))
        if run["scenario_name"] == expected_order[2]:
            raise RuntimeError("compare boom")
        return {"scorecard": {"headline_pct": 99.0, "verdict_label": "MATCH", "tracks": {}}}

    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(cli_mod, "run_viblivion_scenario", _fake_vib)
    monkeypatch.setattr(cli_mod, "compare_runs", _fake_compare)
    monkeypatch.setattr(cli_mod, "_SWEEP_COMPARE_EXECUTOR", concurrent.futures.ThreadPoolExecutor)

    rep_path = tmp_path / "lpt_report.json"
    rc = cli_mod.main(
        [
            "sweep",
            "--build-id",
            str(v_build),
            "--shim",
            "--scenarios",
            ",".join(names),
            "--parallel-viblivion",
            "1",
            "--parallel-compare",
            "2",
            "--report-out",
            str(rep_path),
        ]
    )
    assert rc == 0
    assert vib_order == expected_order
    assert first_cmp_saw_next_vib == [True]
    rep = json.loads(rep_path.read_text(encoding="utf-8"))
    assert rep["parallel_compare"] == 2
    assert rep["finished_at"]
    assert rep["results"][expected_order[0]]["status"] == "ok"
    assert rep["results"][expected_order[1]]["status"] == "ok"
    assert rep["results"][expected_order[2]]["status"] == "compare_exception"
    assert "compare boom" in rep["results"][expected_order[2]]["error"]

    # H-32: the sweep is recorded as a finished batch with its progress.
    batch = db.list_batches(limit=1)[0]
    assert batch["kind"] == "sweep"
    assert batch["status"] == "done"
    assert (batch["total"], batch["done"], batch["failed"]) == (3, 2, 1)
    assert batch["params"]["parallel_viblivion"] == 1
    assert batch["finished_at"]

    client = TestClient(create_app(cfg))
    body = client.get("/api/batches?hours=24").json()
    assert body["batches"][0]["id"] == batch["id"]
    assert body["counts"]["runs_by_engine"]["viblivion"]["ok"] == 3


def test_batches_report_stalled_and_activity_counts(tmp_path: Path) -> None:
    """H-32: a 'running' batch without a heartbeat shows as stalled; counts are real totals."""
    db = Database(tmp_path / "b.sqlite")
    db.init_schema()
    bid = db.create_batch("sweep", label="x", total=5)
    db.update_batch(bid, done=2, failed=1, last_item="s_walk")
    b = db.list_batches()[0]
    assert (b["status"], b["done"], b["failed"], b["last_item"]) == ("running", 2, 1, "s_walk")
    old_iso = (datetime.now(UTC) - timedelta(seconds=300)).replace(microsecond=0).isoformat()
    with db.connect() as conn:
        conn.execute("UPDATE batches SET updated_at = ? WHERE id = ?", (old_iso, bid))
    assert db.list_batches()[0]["status"] == "stalled"
    db.finish_batch(bid, status="interrupted")
    assert db.list_batches()[0]["status"] == "interrupted"

    from vibqa.scenarios import load_scenario_index

    db.sync_scenarios_from_index(load_scenario_index(DEFAULT_REPO_ROOT / "scenarios"))
    since = (datetime.now(UTC) - timedelta(hours=1)).replace(microsecond=0).isoformat()
    b_id = db.create_build(engine_kind="viblivion", label="b")
    for status in ("ok", "ok", "failed"):
        rid = db.create_run(build_id=b_id, engine_kind="viblivion", scenario_name="s_walk")
        db.finish_run(rid, status=status)
    c = db.activity_counts(since)
    assert (c["runs_ok"], c["runs_failed"]) == (2, 1)


def test_sweep_compare_job_runs_in_a_spawned_process(tmp_path: Path) -> None:
    """The default compare executor is a process pool, so its job and arguments must pickle."""
    import pickle

    import vibqa.cli as cli_mod

    assert cli_mod._SWEEP_COMPARE_EXECUTOR is concurrent.futures.ProcessPoolExecutor
    cfg, _db, _v_build, _ = _make_minimal_vib_env(tmp_path)
    pickle.dumps((cli_mod._sweep_compare_job, cfg, 1, 2))


def test_cross_save_and_micro_fuzz_set_tes4_allow_multi(tmp_path: Path, monkeypatch) -> None:
    import vibqa.runners.cross_save as cs_mod
    import vibqa.runners.micro_fuzz as mf_mod

    cfg, _db, _v_build, vib_exe = _make_minimal_vib_env(tmp_path)
    monkeypatch.setenv("TES4_ALLOW_MULTI", "0")

    cs_sb = cfg.sandboxes_dir / "cs_allow_multi"
    cs_sb.mkdir(parents=True)
    _cmd, cs_env, _stdout_log = cs_mod._build_viblivion_launch(
        cfg,
        cs_sb,
        exe_src=vib_exe,
        staged_stem="weye",
        roundtrip_name="rt",
        width=640,
        height=480,
        ini_overrides=[],
        load_delay_s=1.0,
        save_delay_s=0.5,
        quit_after_s=3.0,
        extra_env=None,
    )
    assert cs_env["TES4_USER_DIR"] == str(cs_sb)
    assert cs_env["TES4_ALLOW_MULTI"] == "1"

    mf_captured: dict[str, object] = {}
    monkeypatch.setattr(
        mf_mod,
        "create_junction",
        lambda link, _target: Path(link).mkdir(parents=True, exist_ok=True),
    )
    monkeypatch.setattr(mf_mod, "host_watch_roots", lambda _g: [])
    monkeypatch.setattr(mf_mod, "snapshot_host_dirs", lambda _r: {})

    def _fake_bounded(_cmd, *, cwd: Path, env: dict[str, str], **_kw):
        mf_captured["cwd"] = cwd
        mf_captured["env"] = dict(env)
        return 0, False, False

    monkeypatch.setattr(mf_mod, "_run_subprocess_bounded", _fake_bounded)
    case = mf_mod.generate_micro_fuzz_script(1, "av_math")
    res = mf_mod._default_viblivion_runner(
        case,
        cfg=cfg,
        viblivion_exe=vib_exe,
        fps=60,
        harness_mode="shim",
    )
    assert res["status"] == "ok"
    mf_env = mf_captured["env"]
    assert isinstance(mf_env, dict)
    assert mf_env["TES4_USER_DIR"] == str(mf_captured["cwd"])
    assert mf_env["TES4_ALLOW_MULTI"] == "1"


def test_compare_builds_cli_validation_and_no_run_classification(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    import json

    import vibqa.cli as cli_mod

    cfg, db, build_a, _ = _make_minimal_vib_env(tmp_path)
    build_r = db.create_build(engine_kind="retail", label="retail-1.2")
    build_b = db.create_build(engine_kind="viblivion", label="v-cand")
    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)

    # Validation errors return 1 + JSON error
    for bad_argv in (
        ["compare-builds", "9999", str(build_b), "--no-run", "--json"],
        ["compare-builds", str(build_a), "9999", "--no-run", "--json"],
        ["compare-builds", str(build_r), str(build_b), "--no-run", "--json"],
        ["compare-builds", str(build_a), str(build_r), "--no-run", "--json"],
        ["compare-builds", str(build_a), str(build_b), "--shim", "--shim-fps", "2000", "--json"],
        ["compare-builds", str(build_a), str(build_b), "--scenarios", "no_such_sc", "--no-run", "--json"],
    ):
        assert cli_mod.main(bad_argv) == 1
        err_out = json.loads(capsys.readouterr().out)
        assert "error" in err_out

    confirmed = db.list_scenarios(status="confirmed")
    assert len(confirmed) >= 8
    (
        sc_ident,
        sc_impr,
        sc_impr_verdict,
        sc_regr,
        sc_changed,
        sc_crash_fix,
        sc_new_crash,
        sc_both_fail,
        sc_missing,
    ) = (str(s["name"]) for s in confirmed[:9])

    # Helper to attach PNG + Harness.log artifacts to a finished run
    def _seed_vib_run(
        b_id: int,
        sc_name: str,
        *,
        px_val: int = 42,
        status: str = "ok",
        harness_mode: str = "tier0",
        shim_fps: int | None = None,
        weather_sync: bool = False,
        guard_heap: int = 0,
        gpu_profile: str = "default",
        stats_line: str = "1.000 player: run speed 100.0 walk 50.0 magic effectiveness 1.00",
    ) -> int:
        rid = db.create_run(build_id=b_id, engine_kind="viblivion", scenario_name=sc_name)
        art_dir = cfg.artifacts_dir / f"vib_run_{rid}"
        art_dir.mkdir(parents=True, exist_ok=True)
        shot_p = art_dir / f"shot_{rid}_f800.png"
        sha, w, h = save_opaque_png(np.full((32, 32, 3), px_val, dtype=np.uint8), shot_p)
        db.add_artifact(
            run_id=rid,
            kind="shot_png",
            frame=800,
            rel_path=str(shot_p.relative_to(cfg.artifacts_root)),
            sha256=sha,
            width=w,
            height=h,
        )
        hlog_p = art_dir / "Harness.log"
        hlog_p.write_text(
            f"0.100 in world\n{stats_line}\n2.000 con: GetAV Health >> 100.00\n3.000 quit\n",
            encoding="utf-8",
        )
        db.add_artifact(
            run_id=rid,
            kind="harness_log",
            rel_path=str(hlog_p.relative_to(cfg.artifacts_root)),
            sha256=f"hlog_{rid}",
        )
        db.finish_run(
            rid,
            status=status,
            exit_code=0 if status == "ok" else -1073741819,
            frames_run=900 if status == "ok" else 120,
            premise_ok=(status == "ok"),
            host_clean=True,
            summary={
                "harness_mode": harness_mode,
                "shim_fps": shim_fps,
                "retail_clock": True,  # H-109: the default clock
                "parity_fps": 0,
                "ini_overrides": {},
                "weather_sync": weather_sync,
                "force_high_va": False,
                # Real shim runs record the requested load_pause (default on, H-23).
                "load_pause": harness_mode == "shim",
                "shim_dll_sha256": _TEST_SHIM_SHA if harness_mode == "shim" else "",
                "headless": harness_mode == "shim" and shim_headless(),
                "guard_heap": guard_heap,
                "gpu_profile": gpu_profile,
                "shots_captured": 1 if status == "ok" else 0,
                "shots_expected": 1,
            },
        )
        return rid

    # _find_matching_vib_run matches config strictly and picks newest matching ok run
    r_old_mismatch = _seed_vib_run(build_a, sc_ident, px_val=99, guard_heap=1)
    r_ident_a = _seed_vib_run(build_a, sc_ident, px_val=50)
    r_ident_b = _seed_vib_run(build_b, sc_ident, px_val=50)
    assert cli_mod._find_matching_vib_run(db, sc_ident, build_id=build_a)["id"] == r_ident_a
    assert (
        cli_mod._find_matching_vib_run(db, sc_ident, build_id=build_a, guard_heap=1)["id"]
        == r_old_mismatch
    )

    # 2. IMPROVED_VS_RETAIL (+3.5 pp direct retail comparison)
    r_impr_a = _seed_vib_run(build_a, sc_impr, px_val=30, harness_mode="shim", shim_fps=60)
    r_impr_b = _seed_vib_run(build_b, sc_impr, px_val=120, harness_mode="shim", shim_fps=60)
    # 3. IMPROVED_VS_RETAIL (verdict upgrade +0.2 pp)
    r_iv_a = _seed_vib_run(build_a, sc_impr_verdict, px_val=30, harness_mode="shim", shim_fps=60)
    r_iv_b = _seed_vib_run(build_b, sc_impr_verdict, px_val=110, harness_mode="shim", shim_fps=60)
    # 4. REGRESSED_VS_RETAIL (-5.0 pp via build/mode fallback lookup!)
    r_regr_older_a = _seed_vib_run(build_a, sc_regr, px_val=10, harness_mode="shim", shim_fps=60)
    r_regr_a = _seed_vib_run(build_a, sc_regr, px_val=30, harness_mode="shim", shim_fps=60)
    r_regr_older_b = _seed_vib_run(build_b, sc_regr, px_val=10, harness_mode="shim", shim_fps=60)
    r_regr_b = _seed_vib_run(build_b, sc_regr, px_val=160, harness_mode="shim", shim_fps=60)
    # 5. CHANGED (direct visual diff, only baseline has retail summary)
    r_chg_a = _seed_vib_run(build_a, sc_changed, px_val=20, harness_mode="shim", shim_fps=60)
    _seed_vib_run(build_b, sc_changed, px_val=180, harness_mode="shim", shim_fps=60)
    # 6. CRASH_FIXED / NEW_CRASH / BOTH_FAILED
    _seed_vib_run(build_a, sc_crash_fix, status="failed", harness_mode="shim", shim_fps=60)
    _seed_vib_run(build_b, sc_crash_fix, status="ok", harness_mode="shim", shim_fps=60)
    _seed_vib_run(build_a, sc_new_crash, status="ok", harness_mode="shim", shim_fps=60)
    _seed_vib_run(build_b, sc_new_crash, status="timeout", harness_mode="shim", shim_fps=60)
    _seed_vib_run(build_a, sc_both_fail, status="failed", harness_mode="shim", shim_fps=60)
    _seed_vib_run(build_b, sc_both_fail, status="failed", harness_mode="shim", shim_fps=60)

    # Seed Retail comparisons in comparison_summaries
    def _seed_retail_cmp(
        sc_name: str,
        vib_run_id: int,
        *,
        headline: float,
        visual: float,
        state: float,
        verdict: str,
        hard_gate: bool = False,
    ) -> None:
        r_ret = db.create_run(build_id=build_r, engine_kind="retail", scenario_name=sc_name)
        db.finish_run(r_ret, status="ok", frames_run=900, premise_ok=True, host_clean=True)
        db.upsert_comparison_summary(
            baseline_run_id=r_ret,
            candidate_run_id=vib_run_id,
            scenario_name=sc_name,
            scorecard={
                "headline_pct": headline,
                "verdict_label": verdict,
                "hard_gate_failed": hard_gate,
                "tracks": {
                    "visual": {"pct": visual},
                    "state_memory": {"pct": state},
                    "audio_config": {"pct": 100.0},
                    "stability_rhi": {"pct": 100.0},
                },
            },
        )

    _seed_retail_cmp(sc_impr, r_impr_a, headline=90.0, visual=85.0, state=95.0, verdict="PARTIAL_MATCH")
    _seed_retail_cmp(sc_impr, r_impr_b, headline=93.5, visual=91.0, state=96.5, verdict="NEAR_MATCH")
    _seed_retail_cmp(
        sc_impr_verdict,
        r_iv_a,
        headline=98.1,
        visual=98.0,
        state=99.0,
        verdict="STATE/SYSTEM FAILURE",
        hard_gate=True,
    )
    _seed_retail_cmp(
        sc_impr_verdict, r_iv_b, headline=98.3, visual=98.4, state=99.0, verdict="CLEAN_MATCH"
    )
    _seed_retail_cmp(sc_regr, r_regr_older_a, headline=96.0, visual=95.0, state=97.0, verdict="NEAR_MATCH")
    _seed_retail_cmp(sc_regr, r_regr_older_b, headline=91.0, visual=86.0, state=95.0, verdict="PARTIAL_MATCH")
    _seed_retail_cmp(sc_changed, r_chg_a, headline=88.0, visual=84.0, state=92.0, verdict="PARTIAL_MATCH")

    # Run tier0 identical test first
    rep_ident = tmp_path / "cmp_ident.json"
    assert (
        cli_mod.main(
            [
                "compare-builds",
                str(build_a),
                str(build_b),
                "--scenarios",
                sc_ident,
                "--no-run",
                "--report-out",
                str(rep_ident),
                "--json",
            ]
        )
        == 0
    )
    out_ident = json.loads(capsys.readouterr().out)
    assert out_ident == json.loads(rep_ident.read_text(encoding="utf-8"))
    ident_row = out_ident["results"][sc_ident]
    assert ident_row["status"] == "IDENTICAL"
    assert ident_row["direct_headline_pct"] >= 99.9
    assert ident_row["player_stats_diff_ok"] is True
    assert ident_row["console_assertions_diff_ok"] is True
    assert ident_row["diff_dir"] == str(cfg.artifacts_dir / f"cmp_{r_ident_a}_{r_ident_b}")
    assert (Path(ident_row["diff_dir"]) / "diff_f00800.png").is_file()
    assert (Path(ident_row["diff_dir"]) / "compare_report_cache.json").is_file()

    # Run shim --no-run batch covering remaining classifications + retail_delta
    rep_shim = tmp_path / "cmp_shim.json"
    shim_scs = ",".join(
        [sc_impr, sc_impr_verdict, sc_regr, sc_changed, sc_crash_fix, sc_new_crash, sc_both_fail, sc_missing]
    )
    assert (
        cli_mod.main(
            [
                "compare-builds",
                str(build_a),
                str(build_b),
                "--shim",
                "--scenarios",
                shim_scs,
                "--no-run",
                "--report-out",
                str(rep_shim),
                "--json",
            ]
        )
        == 0
    )
    out_shim = json.loads(capsys.readouterr().out)
    res = out_shim["results"]
    assert res[sc_impr]["status"] == "IMPROVED_VS_RETAIL"
    assert res[sc_impr]["retail_delta"]["base_vs_retail_headline"] == 90.0
    assert res[sc_impr]["retail_delta"]["cand_vs_retail_headline"] == 93.5
    assert res[sc_impr]["retail_delta"]["headline_delta_pp"] == 3.5
    assert res[sc_impr]["retail_delta"]["visual_delta_pp"] == 6.0
    assert res[sc_impr]["retail_delta"]["state_delta_pp"] == 1.5
    assert res[sc_impr]["retail_delta"]["verdict_change"] == "PARTIAL_MATCH -> NEAR_MATCH"

    assert res[sc_impr_verdict]["status"] == "IMPROVED_VS_RETAIL"
    assert res[sc_impr_verdict]["retail_delta"]["headline_delta_pp"] == 0.2
    assert res[sc_impr_verdict]["retail_delta"]["verdict_change"] == "STATE/SYSTEM FAILURE -> CLEAN_MATCH"

    assert res[sc_regr]["status"] == "REGRESSED_VS_RETAIL"
    assert res[sc_regr]["run_a_id"] == r_regr_a
    assert res[sc_regr]["run_b_id"] == r_regr_b
    assert res[sc_regr]["retail_delta"]["headline_delta_pp"] == -5.0

    assert res[sc_changed]["status"] == "CHANGED"
    assert res[sc_changed]["retail_delta"]["base_vs_retail_headline"] == 88.0
    assert res[sc_changed]["retail_delta"]["cand_vs_retail_headline"] is None
    assert res[sc_changed]["retail_delta"]["headline_delta_pp"] is None
    assert res[sc_changed]["retail_delta"]["verdict_change"] is None

    assert res[sc_crash_fix]["status"] == "CRASH_FIXED"
    assert res[sc_new_crash]["status"] == "NEW_CRASH"
    assert res[sc_both_fail]["status"] == "BOTH_FAILED"
    assert res[sc_missing]["status"] == "MISSING_RUNS"

    # Zero pollution of Retail-parity comparison_summaries / run_observations
    with db.connect() as conn:
        same_cmp_cnt = conn.execute(
            """
            SELECT COUNT(*) FROM comparison_summaries cs
            JOIN runs b ON b.id = cs.baseline_run_id
            WHERE b.engine_kind = 'viblivion'
            """
        ).fetchone()[0]
        same_obs_cnt = conn.execute(
            """
            SELECT COUNT(*) FROM run_observations ro
            JOIN runs b ON b.id = ro.baseline_run_id
            WHERE b.engine_kind = 'viblivion'
            """
        ).fetchone()[0]
    assert same_cmp_cnt == 0
    assert same_obs_cnt == 0


def test_compare_builds_compares_its_runs_against_retail_and_flags_borrowed_scores(tmp_path: Path) -> None:
    """H-52: runs used by compare-builds get their own Retail comparison; borrowed scores are flagged."""
    import vibqa.cli as cli_mod

    cfg, db, v_build, _ = _make_minimal_vib_env(tmp_path)
    ret_b = db.create_build(engine_kind="retail", label="retail")
    fp = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir, width=640, height=480, ffdup=0, state_every=1,
        ini_overrides=None, weather_sync=False,
    )
    stale = db.create_run(build_id=ret_b, engine_kind="retail", scenario_name="s_walk")
    db.finish_run(stale, status="ok", summary={"oracle_fingerprint": {"other": 1}})
    golden = db.create_run(build_id=ret_b, engine_kind="retail", scenario_name="s_walk")
    db.finish_run(
        golden,
        status="ok",
        summary={"oracle_fingerprint": fp, "capture_inputs": capture_inputs_fingerprint(cfg, "s_walk")},
    )
    newer_stale = db.create_run(build_id=ret_b, engine_kind="retail", scenario_name="s_walk")
    db.finish_run(newer_stale, status="ok", summary={"oracle_fingerprint": {"other": 2}})

    def vib(status: str = "ok") -> int:
        rid = db.create_run(build_id=v_build, engine_kind="viblivion", scenario_name="s_walk")
        db.finish_run(rid, status=status, summary={"harness_mode": "shim"})
        return rid

    old_run, new_run, failed_run = vib(), vib(), vib("failed")
    db.upsert_comparison_summary(
        baseline_run_id=golden, candidate_run_id=old_run, scenario_name="s_walk",
        scorecard={"headline_pct": 50.0},
    )
    pairs = [("s_walk", db.get_run(r)) for r in (old_run, new_run, failed_run, new_run)]
    # Only the uncompared ok run is queued, once, against the matching golden (not the newer stale capture).
    assert cli_mod.retail_comparisons_needed(db, cfg, pairs, fp) == [(golden, new_run)]
    # No matching golden: nothing to compare.
    assert cli_mod.retail_comparisons_needed(db, cfg, pairs, {"no": "match"}) == []

    assert cli_mod._from_other_run({"candidate_run_id": old_run}, new_run) is True
    assert cli_mod._from_other_run({"candidate_run_id": new_run}, new_run) is False
    assert cli_mod._from_other_run(None, new_run) is False


def test_compare_builds_parallel_missing_runs_and_rerun(
    tmp_path: Path, monkeypatch, capsys
) -> None:
    import json
    import threading

    import vibqa.cli as cli_mod

    cfg, db, build_a, _ = _make_minimal_vib_env(tmp_path)
    build_b = db.create_build(engine_kind="viblivion", label="v-b")
    confirmed = db.list_scenarios(status="confirmed")
    sc1, sc2 = str(confirmed[0]["name"]), str(confirmed[1]["name"])

    # Pre-seed an ok run for (build_a, sc1) so only 3 jobs run initially, then 4 on --rerun
    pre_a = db.create_run(build_id=build_a, engine_kind="viblivion", scenario_name=sc1)
    p_pre = cfg.artifacts_dir / f"vib_run_{pre_a}" / "shot_f800.png"
    sha_pre, w, h = save_opaque_png(np.full((16, 16, 3), 25, dtype=np.uint8), p_pre)
    db.add_artifact(
        run_id=pre_a,
        kind="shot_png",
        frame=800,
        rel_path=str(p_pre.relative_to(cfg.artifacts_root)),
        sha256=sha_pre,
        width=w,
        height=h,
    )
    db.finish_run(
        pre_a,
        status="ok",
        frames_run=900,
        premise_ok=True,
        summary=_SHIM_SUMMARY,
    )

    state_lock = threading.Lock()
    barrier = threading.Barrier(2, timeout=5.0)
    launched: list[tuple[int, str]] = []
    max_active = 0
    active = 0

    def _fake_vib(_cfg, database: Database, sc_name: str, *, build_id: int, **_kw):
        nonlocal active, max_active
        with state_lock:
            launched.append((build_id, sc_name))
            active += 1
            max_active = max(max_active, active)
        try:
            if len(launched) <= 2:
                try:
                    barrier.wait()
                except threading.BrokenBarrierError:
                    pass
            rid = database.create_run(build_id=build_id, engine_kind="viblivion", scenario_name=sc_name)
            if sc_name == sc2 and build_id == build_b:
                database.finish_run(
                    rid,
                    status="failed",
                    exit_code=-1,
                    summary=_SHIM_SUMMARY,
                )
            else:
                shot_p = _cfg.artifacts_dir / f"vib_run_{rid}" / "shot_f800.png"
                sha, sw, sh = save_opaque_png(np.full((16, 16, 3), 25, dtype=np.uint8), shot_p)
                database.add_artifact(
                    run_id=rid,
                    kind="shot_png",
                    frame=800,
                    rel_path=str(shot_p.relative_to(_cfg.artifacts_root)),
                    sha256=sha,
                    width=sw,
                    height=sh,
                )
                database.finish_run(
                    rid,
                    status="ok",
                    frames_run=900,
                    premise_ok=True,
                    summary=_SHIM_SUMMARY,
                )
            return database.get_run(rid)
        finally:
            with state_lock:
                active -= 1

    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(cli_mod, "run_viblivion_scenario", _fake_vib)

    assert (
        cli_mod.main(
            [
                "compare-builds",
                str(build_a),
                str(build_b),
                "--shim",
                "--parallel",
                "3",
                "--scenarios",
                f"{sc1},{sc2}",
                "--json",
            ]
        )
        == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert out["parallel"] == 3
    assert max_active >= 2
    # (build_a, sc1) was reused; only 3 missing runs executed
    assert (build_a, sc1) not in launched
    assert sorted(launched) == sorted([(build_b, sc1), (build_a, sc2), (build_b, sc2)])
    assert out["results"][sc1]["run_a_id"] == pre_a
    assert out["results"][sc1]["status"] == "IDENTICAL"
    assert out["results"][sc2]["status"] == "NEW_CRASH"

    # --rerun forces fresh runs for all 4 (sc, build) pairs
    launched.clear()
    barrier.reset()
    assert (
        cli_mod.main(
            [
                "compare-builds",
                str(build_a),
                str(build_b),
                "--shim",
                "--rerun",
                "--scenarios",
                f"{sc1},{sc2}",
                "--json",
            ]
        )
        == 0
    )
    out_rerun = json.loads(capsys.readouterr().out)
    assert len(launched) == 4
    assert out_rerun["results"][sc1]["run_a_id"] != pre_a
    assert out_rerun["results"][sc1]["status"] == "IDENTICAL"
    assert out_rerun["results"][sc2]["status"] == "NEW_CRASH"

    with db.connect() as conn:
        assert conn.execute("SELECT COUNT(*) FROM comparison_summaries").fetchone()[0] == 0
        assert conn.execute("SELECT COUNT(*) FROM run_observations").fetchone()[0] == 0


def test_fetch_open_pr_numbers_filters_drafts_and_sorts(monkeypatch) -> None:
    import json
    import subprocess

    import pytest

    import vibqa.runners.viblivion_builder as vb_mod

    seen_cmds: list[list[str]] = []

    def _fake_run(cmd, **_kw):
        seen_cmds.append(list(cmd))
        payload = [
            {"number": 35, "isDraft": False},
            {"number": 12, "isDraft": True},
            {"number": 9, "isDraft": False},
            {"number": 24, "isDraft": False},
            {"number": 24, "isDraft": False},
        ]
        return subprocess.CompletedProcess(cmd, 0, stdout=json.dumps(payload), stderr="")

    monkeypatch.setattr(vb_mod.subprocess, "run", _fake_run)
    prs = vb_mod.fetch_open_pr_numbers("new-coke/viblivion")
    assert prs == [9, 24, 35]
    assert seen_cmds[0][:7] == [
        "gh",
        "pr",
        "list",
        "--repo",
        "new-coke/viblivion",
        "--state",
        "open",
    ]
    assert "--json" in seen_cmds[0] and "number,isDraft" in seen_cmds[0]

    monkeypatch.setattr(
        vb_mod.subprocess,
        "run",
        lambda cmd, **_kw: subprocess.CompletedProcess(cmd, 1, stdout="", stderr="gh auth failed"),
    )
    with pytest.raises(RuntimeError, match="gh pr list failed"):
        vb_mod.fetch_open_pr_numbers()


def test_prepare_worktree_for_build_and_stage_built_viblivion(tmp_path: Path) -> None:
    import json

    from vibqa.runners.viblivion_builder import (
        _prepare_worktree_for_build,
        _remove_worktree_safely,
        _stage_built_viblivion,
    )

    vib_repo = tmp_path / "vib_repo"
    (vib_repo / ".git").mkdir(parents=True)
    (vib_repo / "toolchain" / "deps" / "SDL2-2.30.12").mkdir(parents=True)
    (vib_repo / "toolchain" / "deps" / "keep_dep.txt").write_text("dep", encoding="utf-8")
    (vib_repo / "toolchain" / "ffmpeg" / "include").mkdir(parents=True)
    (vib_repo / "toolchain" / "ffmpeg" / "bin").mkdir(parents=True)
    (vib_repo / "toolchain" / "ffmpeg" / "bin" / "avcodec-61.dll").write_bytes(b"AVCODEC")
    (vib_repo / "toolchain" / "ffmpeg" / "bin" / "avutil-59.dll").write_bytes(b"AVUTIL")

    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=vib_repo,
        oblivion_host_repo=tmp_path,
        game_dir=tmp_path / "Game",
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()

    # Existing release stage providing UI Glyphs + shaderc + VC runtime DLLs
    rel_dir = cfg.builds_dir / "release-v0.0.3"
    (rel_dir / "Glyphs" / "playstation").mkdir(parents=True)
    (rel_dir / "Glyphs" / "playstation" / "cross.png").write_bytes(b"PNG_PS")
    (rel_dir / "viblivion").mkdir(parents=True)
    for dll_name in (
        "shaderc_shared.dll",
        "msvcp140.dll",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
        "extra_runtime.dll",
    ):
        (rel_dir / "viblivion" / dll_name).write_bytes(dll_name.encode("ascii"))

    wt_dir = cfg.builds_dir / "_worktrees" / "wt_prepare_test"
    (wt_dir / "toolchain" / "glyphs" / "steamdeck").mkdir(parents=True)
    (wt_dir / "toolchain" / "glyphs" / "steamdeck" / "a.png").write_bytes(b"PNG_SD")

    vcvars_env = {"VCToolsInstallDir": r"C:\VS\Tools", "PATH": r"C:\VS\bin"}
    _prepare_worktree_for_build(cfg, wt_dir, vcvars_env)

    assert (wt_dir / "toolchain" / "deps" / "keep_dep.txt").is_file()
    assert (wt_dir / "toolchain" / "ffmpeg" / "bin" / "avcodec-61.dll").is_file()
    env_json = json.loads((wt_dir / "build" / "x64" / "env.json").read_text(encoding="utf-8"))
    assert env_json == vcvars_env
    assert (wt_dir / "build" / "x64" / "shader_precompile" / "shaderc_shared.dll").read_bytes() == (
        b"shaderc_shared.dll"
    )

    # Populate build outputs and verify staging
    build_out = wt_dir / "build" / "x64"
    (build_out / "Oblivion.exe").write_bytes(b"EXE64")
    (build_out / "Oblivion.pdb").write_bytes(b"PDB64")
    (build_out / "VkShaders").mkdir(parents=True)
    (build_out / "VkShaders" / "test.spv").write_bytes(b"SPV")
    (build_out / "viblivion").mkdir(parents=True)
    (build_out / "viblivion" / "SDL2.dll").write_bytes(b"SDL2")
    (build_out / "viblivion" / "OpenAL32.dll").write_bytes(b"OAL")

    stage_dir = cfg.builds_dir / "staged-test"
    staged_exe = _stage_built_viblivion(cfg, wt_dir, stage_dir)
    assert staged_exe == stage_dir / "Oblivion64.exe"
    assert staged_exe.read_bytes() == b"EXE64"
    assert (stage_dir / "Oblivion64.pdb").read_bytes() == b"PDB64"
    assert (stage_dir / "VkShaders" / "test.spv").read_bytes() == b"SPV"
    # Preferred non-empty staged Glyphs (release-v0.0.3) wins over wt_dir/toolchain/glyphs
    assert (stage_dir / "Glyphs" / "playstation" / "cross.png").read_bytes() == b"PNG_PS"
    assert not (stage_dir / "Glyphs" / "steamdeck").exists()
    for dll_name in (
        "SDL2.dll",
        "OpenAL32.dll",
        "avcodec-61.dll",
        "avutil-59.dll",
        "shaderc_shared.dll",
        "msvcp140.dll",
        "vcruntime140.dll",
        "vcruntime140_1.dll",
        "extra_runtime.dll",
    ):
        assert (stage_dir / "viblivion" / dll_name).is_file(), f"Missing staged DLL {dll_name}"

    # Safely remove temporary worktree and verify source repo deps/ffmpeg files were untouched
    _remove_worktree_safely(vib_repo, wt_dir)
    assert not wt_dir.exists()
    assert (vib_repo / "toolchain" / "deps" / "keep_dep.txt").read_text(encoding="utf-8") == "dep"
    assert (vib_repo / "toolchain" / "ffmpeg" / "bin" / "avcodec-61.dll").is_file()

    # Fallback to wt_dir/toolchain/glyphs when no staged builds/*/Glyphs directory has files
    shutil.rmtree(rel_dir / "Glyphs")
    shutil.rmtree(stage_dir / "Glyphs")
    (rel_dir / "Glyphs").mkdir()  # empty directory must be ignored
    wt_fallback = cfg.builds_dir / "_worktrees" / "wt_fallback"
    (wt_fallback / "build" / "x64").mkdir(parents=True)
    (wt_fallback / "build" / "x64" / "Oblivion.exe").write_bytes(b"EXE64")
    (wt_fallback / "toolchain" / "glyphs" / "steamdeck").mkdir(parents=True)
    (wt_fallback / "toolchain" / "glyphs" / "steamdeck" / "a.png").write_bytes(b"PNG_SD")
    stage_fb = cfg.builds_dir / "staged-fallback"
    _stage_built_viblivion(cfg, wt_fallback, stage_fb)
    assert (stage_fb / "Glyphs" / "steamdeck" / "a.png").read_bytes() == b"PNG_SD"


def test_build_viblivion_pr_stack_and_ref_mocked(tmp_path: Path, monkeypatch) -> None:
    import subprocess

    import pytest

    import vibqa.runners.viblivion_builder as vb_mod
    import vibqa.runners.viblivion_runner as vr_mod
    import vibqa.sandbox as sb_mod

    vib_repo = tmp_path / "vib_repo"
    (vib_repo / ".git").mkdir(parents=True)
    (vib_repo / "toolchain" / "deps" / "SDL2-2.30.12").mkdir(parents=True)
    (vib_repo / "toolchain" / "deps" / "sentinel.txt").write_text("safe", encoding="utf-8")
    (vib_repo / "toolchain" / "ffmpeg" / "include").mkdir(parents=True)
    (vib_repo / "toolchain" / "ffmpeg" / "bin").mkdir(parents=True)
    (vib_repo / "toolchain" / "ffmpeg" / "bin" / "avcodec-61.dll").write_bytes(b"AV")

    game_dir = tmp_path / "OblivionGame"
    (game_dir / "Data").mkdir(parents=True)

    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=vib_repo,
        oblivion_host_repo=tmp_path,
        game_dir=game_dir,
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()
    db = Database(cfg.db_path)
    db.init_schema()

    rel_dir = cfg.builds_dir / "release-v0.0.3"
    (rel_dir / "Glyphs" / "playstation").mkdir(parents=True)
    (rel_dir / "Glyphs" / "playstation" / "btn.png").write_bytes(b"PS")
    (rel_dir / "viblivion").mkdir(parents=True)
    for dll in ("shaderc_shared.dll", "msvcp140.dll", "vcruntime140.dll", "vcruntime140_1.dll"):
        (rel_dir / "viblivion" / dll).write_bytes(b"DLL")

    monkeypatch.setattr(
        vb_mod,
        "resolve_vcvars_env",
        lambda _c: {"VCToolsInstallDir": r"C:\VS\Tools", "PATH": r"C:\VS\bin"},
    )
    monkeypatch.setattr(
        vb_mod,
        "audit_viblivion_exe",
        lambda exe: {
            "ok": True,
            "arch": "x64",
            "direct_imports": ["KERNEL32.dll"],
            "delay_imports": ["SDL2.dll", "OpenAL32.dll"],
            "forbidden_imports": [],
            "unisolated_direct_imports": [],
            "runtime_dir": str(exe.parent / "viblivion"),
            "runtime_dlls": sorted(p.name for p in (exe.parent / "viblivion").glob("*.dll")),
            "missing_runtime_dlls": [],
        },
    )
    monkeypatch.setattr(
        vr_mod,
        "_resolve_pdb_rvas_for_exe",
        lambda _exe: {"pPlayer": 0x10511F8, "get_form": 0x7B6B0},
    )

    base_sha = "1111111111111111111111111111111111111111"
    pr9_sha = "9999999999999999999999999999999999999999"
    pr24_sha = "2424242424242424242424242424242424242424"
    head_sha = "abababababababababababababababababababab"

    git_calls: list[list[str]] = []
    build_calls: list[dict[str, object]] = []
    state = {"last_fetch_pr": 0, "conflict_pr": None}
    real_run = subprocess.run

    def _fake_subprocess_run(cmd, cwd=None, env=None, **_kw):
        cmd_l = [str(c) for c in cmd]
        if cmd_l[0] == "cmd.exe":
            return real_run(cmd, cwd=cwd, env=env, **_kw)
        if cmd_l[0] == "git":
            git_calls.append(cmd_l)
            if "fetch" in cmd_l:
                for tok in cmd_l:
                    if tok.startswith("pull/"):
                        state["last_fetch_pr"] = int(tok.split("/")[1])
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            if "rev-parse" in cmd_l:
                target_ref = cmd_l[-1]
                repo_arg = Path(cmd_l[cmd_l.index("-C") + 1]) if "-C" in cmd_l else vib_repo
                if "--abbrev-ref" in cmd_l:
                    return subprocess.CompletedProcess(cmd, 0, stdout="origin/main\n", stderr="")
                if target_ref == "FETCH_HEAD":
                    sha = pr9_sha if state["last_fetch_pr"] == 9 else pr24_sha
                    return subprocess.CompletedProcess(cmd, 0, stdout=sha + "\n", stderr="")
                if target_ref.startswith("refs/pull/34/"):
                    return subprocess.CompletedProcess(cmd, 0, stdout=pr24_sha + "\n", stderr="")
                if target_ref == "HEAD" and repo_arg != vib_repo:
                    return subprocess.CompletedProcess(cmd, 0, stdout=head_sha + "\n", stderr="")
                return subprocess.CompletedProcess(cmd, 0, stdout=base_sha + "\n", stderr="")
            if "worktree" in cmd_l and "add" in cmd_l:
                wt_p = Path(cmd_l[cmd_l.index("--detach") + 1])
                (wt_p / "toolchain").mkdir(parents=True, exist_ok=True)
                (wt_p / "toolchain" / "build_x64.py").write_text("# stub", encoding="utf-8")
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            if "worktree" in cmd_l and "remove" in cmd_l:
                wt_p = Path(cmd_l[-1])
                if wt_p.exists():
                    shutil.rmtree(wt_p, ignore_errors=True)
                return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")
            if "merge" in cmd_l and "--abort" not in cmd_l:
                merge_target = cmd_l[-1]
                if state["conflict_pr"] and merge_target == state["conflict_pr"]:
                    return subprocess.CompletedProcess(
                        cmd, 1, stdout="", stderr="CONFLICT (content): Merge conflict in Actor.cpp"
                    )
                return subprocess.CompletedProcess(cmd, 0, stdout="Merge made\n", stderr="")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        if len(cmd_l) >= 3 and cmd_l[2].endswith("build_x64.py"):
            wt_p = Path(str(cwd))
            assert (wt_p / "build" / "x64" / "env.json").is_file()
            assert (wt_p / "build" / "x64" / "shader_precompile" / "shaderc_shared.dll").is_file()
            build_calls.append({"cmd": cmd_l, "env": dict(env or {}), "cwd": str(cwd)})
            out_dir = wt_p / "build" / "x64"
            (out_dir / "Oblivion.exe").write_bytes(b"BUILT_EXE")
            (out_dir / "Oblivion.pdb").write_bytes(b"BUILT_PDB")
            (out_dir / "VkShaders").mkdir(exist_ok=True)
            (out_dir / "VkShaders" / "main.spv").write_bytes(b"SPV")
            (out_dir / "viblivion").mkdir(exist_ok=True)
            (out_dir / "viblivion" / "SDL2.dll").write_bytes(b"SDL2")
            (out_dir / "viblivion" / "OpenAL32.dll").write_bytes(b"OAL")
            return subprocess.CompletedProcess(cmd, 0, stdout="link exit 0\n", stderr="")

        raise AssertionError(f"Unexpected subprocess.run call: {cmd_l}")

    monkeypatch.setattr(vb_mod.subprocess, "run", _fake_subprocess_run)
    monkeypatch.setattr(sb_mod.subprocess, "run", _fake_subprocess_run)

    # 1. Multi-PR stack with fetch=True, clean=True
    res = vb_mod.build_viblivion_pr_stack(
        cfg,
        db,
        base_ref="origin/main",
        pr_numbers=[9, 24, 9],
        label="stack-9-24",
        fetch=True,
        clean=True,
    )
    assert res["label"] == "stack-9-24"
    assert res["base_ref"] == "origin/main"
    assert res["base_sha"] == base_sha
    assert res["merged_prs"] == [9, 24]
    assert res["pr_commits"] == {"9": pr9_sha, "24": pr24_sha}
    assert res["pdb_rvas"] == {"pPlayer": 0x10511F8, "get_form": 0x7B6B0}
    assert res["pe_audit"]["ok"] is True
    assert Path(res["exe_path"]) == cfg.builds_dir / "stack-9-24" / "Oblivion64.exe"
    assert Path(res["exe_path"]).is_file()
    assert (cfg.builds_dir / "stack-9-24" / "Oblivion64.pdb").is_file()
    assert (cfg.builds_dir / "stack-9-24" / "viblivion" / "avcodec-61.dll").is_file()
    assert (cfg.builds_dir / "stack-9-24" / "viblivion" / "shaderc_shared.dll").is_file()
    assert (cfg.builds_dir / "stack-9-24" / "Glyphs" / "playstation" / "btn.png").is_file()

    # Worktree was created under cfg.builds_dir / "_worktrees" and cleaned up afterwards
    assert Path(str(build_calls[0]["cwd"])).parent == cfg.builds_dir / "_worktrees"
    assert list((cfg.builds_dir / "_worktrees").iterdir()) == []
    assert (vib_repo / "toolchain" / "deps" / "sentinel.txt").read_text(encoding="utf-8") == "safe"
    assert build_calls[0]["cmd"][-1] == "--link"
    assert "--clean" not in build_calls[0]["cmd"]
    assert build_calls[0]["env"]["OBLIVION_DIR"] == str(game_dir)  # type: ignore[index]

    assert any("fetch" in c and "--prune" in c for c in git_calls)
    assert any("fetch" in c and "pull/9/head" in c for c in git_calls)
    assert any("fetch" in c and "pull/24/head" in c for c in git_calls)
    merge_cmds = [c for c in git_calls if "merge" in c and "--abort" not in c]
    assert len(merge_cmds) == 2
    assert all("user.name=vibqa" in c and "--no-edit" in c for c in merge_cmds)

    b_row = next(b for b in db.list_builds() if int(b["id"]) == res["build_id"])
    assert b_row["engine_kind"] == "viblivion"
    assert b_row["pr_number"] is None
    assert b_row["status"] == "ready"
    assert b_row["meta"]["merged_prs"] == [9, 24]
    assert b_row["meta"]["base_sha"] == base_sha

    # 2. Single PR with fetch=False sets pr_number and skips git fetch
    git_calls.clear()
    res_single = vb_mod.build_viblivion_pr_stack(
        cfg,
        db,
        base_ref="origin/main",
        pr_numbers=[34],
        fetch=False,
    )
    assert not any("fetch" in c for c in git_calls)
    assert res_single["merged_prs"] == [34]
    single_row = next(b for b in db.list_builds() if int(b["id"]) == res_single["build_id"])
    assert single_row["pr_number"] == 34
    assert res_single["label"] == f"pr-34-{base_sha[:7]}"

    # 3. Merge conflict aborts merge, removes temporary worktree, preserves deps, and does not create DB row
    git_calls.clear()
    builds_before = len(db.list_builds())
    state["conflict_pr"] = pr24_sha
    with pytest.raises(RuntimeError, match="PR #24"):
        vb_mod.build_viblivion_pr_stack(
            cfg,
            db,
            base_ref="origin/main",
            pr_numbers=[9, 24],
            label="conflict-stack",
            fetch=True,
        )
    assert any("merge" in c and "--abort" in c for c in git_calls)
    assert list((cfg.builds_dir / "_worktrees").iterdir()) == []
    assert (vib_repo / "toolchain" / "deps" / "sentinel.txt").read_text(encoding="utf-8") == "safe"
    assert len(db.list_builds()) == builds_before

    # 4. Existing build_viblivion_ref remains backward compatible and stages output
    ref_res = vb_mod.build_viblivion_ref(cfg, db, ref="HEAD", pr_number=19, clean=True)
    assert Path(ref_res["exe_path"]) == cfg.builds_dir / f"vib-{base_sha[:10]}" / "Oblivion64.exe"
    assert Path(ref_res["exe_path"]).is_file()
    assert ref_res["pe_audit"]["ok"] is True


def test_cli_build_subcommand_parses_prs_and_dispatches(tmp_path: Path, monkeypatch, capsys) -> None:
    import json

    import vibqa.cli as cli_mod

    cfg, _db, _, _ = _make_minimal_vib_env(tmp_path)
    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(cli_mod, "fetch_open_pr_numbers", lambda: [9, 24, 35])

    captured_calls: list[dict[str, object]] = []

    def _fake_build_stack(_cfg, _db, **kw):
        captured_calls.append(dict(kw))
        return {
            "build_id": 42,
            "label": kw.get("label") or "stack-out",
            "status": "ready",
            "exe_path": str(tmp_path / "Oblivion64.exe"),
            "base_ref": kw.get("base_ref"),
            "base_sha": "abc1234567890",
            "head_sha": "def1234567890",
            "merged_prs": list(kw.get("pr_numbers") or []),
            "pr_commits": {str(p): f"sha{p}" for p in (kw.get("pr_numbers") or [])},
            "pe_audit": {"ok": True, "arch": "x64", "missing_runtime_dlls": []},
            "pdb_rvas": {"pPlayer": 0x10511F8},
        }

    monkeypatch.setattr(cli_mod, "build_viblivion_pr_stack", _fake_build_stack)

    rc = cli_mod.main(
        [
            "build",
            "--ref",
            "origin/main",
            "--pr",
            "34,24",
            "--pr",
            "24",
            "--all-open-prs",
            "--label",
            "nightly-stack",
            "--no-fetch",
            "--clean",
            "--json",
        ]
    )
    assert rc == 0
    out_json = json.loads(capsys.readouterr().out)
    assert out_json["build_id"] == 42
    assert out_json["label"] == "nightly-stack"
    assert captured_calls[0]["base_ref"] == "origin/main"
    assert captured_calls[0]["pr_numbers"] == [34, 24, 9, 35]
    assert captured_calls[0]["label"] == "nightly-stack"
    assert captured_calls[0]["fetch"] is False
    assert captured_calls[0]["clean"] is True

    # Human summary output without --json
    rc_human = cli_mod.main(["build", "--pr", "9", "--label", "pr9-human"])
    assert rc_human == 0
    human_txt = capsys.readouterr().out
    assert "Built viblivion #42 (pr9-human)" in human_txt
    assert "merged PRs: #9" in human_txt

    # Invalid --pr specification returns exit code 1 with JSON error
    assert cli_mod.main(["build", "--pr", "not_a_number", "--json"]) == 1
    err_json = json.loads(capsys.readouterr().out)
    assert "error" in err_json

    # Failed PE audit returns exit code 1
    monkeypatch.setattr(
        cli_mod,
        "build_viblivion_pr_stack",
        lambda *_a, **_kw: {
            "build_id": 43,
            "label": "bad-pe",
            "status": "pe_audit_failed",
            "exe_path": str(tmp_path / "Oblivion64.exe"),
            "base_ref": "origin/main",
            "base_sha": "abc1234",
            "merged_prs": [],
            "pe_audit": {"ok": False, "arch": "x64", "forbidden_imports": ["d3d9.dll"]},
            "pdb_rvas": {},
        },
    )
    assert cli_mod.main(["build", "--json"]) == 1
    assert json.loads(capsys.readouterr().out)["status"] == "pe_audit_failed"


def test_resolve_vcvars_env_cold_cache_uses_raw_cmd_string_and_caches(
    tmp_path: Path, monkeypatch
) -> None:
    import json
    import subprocess

    import vibqa.runners.viblivion_builder as vb_mod

    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=tmp_path,
        oblivion_host_repo=tmp_path,
        game_dir=tmp_path,
        retail_exe=tmp_path / "Oblivion.exe",
        standins_dir=tmp_path,
        artifacts_root=tmp_path / "qa_data",
    )
    cfg.ensure_runtime_dirs()

    vcvars_path = (
        r"C:\Program Files (x86)\Microsoft Visual Studio\2022\BuildTools"
        r"\VC\Auxiliary\Build\vcvarsall.bat"
    )
    monkeypatch.setattr(
        vb_mod,
        "detect_vs2022",
        lambda: {
            "found": True,
            "installationVersion": "17.14.37806.7",
            "vcToolsVersion": "14.44.35207",
            "vcvarsall": vcvars_path,
        },
    )

    seen_calls: list[tuple[object, dict[str, object]]] = []

    def _fake_run(cmd, **kw):
        seen_calls.append((cmd, dict(kw)))
        stdout = (
            "=C:=C:\\Users\\builder\n"
            "VCToolsInstallDir=C:\\VS\\VC\\Tools\\MSVC\\14.44.35207\\\n"
            "PATH=C:\\VS\\bin;C:\\Windows\\System32\n"
            "INCLUDE=C:\\VS\\include\n"
        )
        return subprocess.CompletedProcess(cmd, 0, stdout=stdout, stderr="")

    monkeypatch.setattr(vb_mod.subprocess, "run", _fake_run)

    env = vb_mod.resolve_vcvars_env(cfg)
    assert len(seen_calls) == 1
    raw_cmd, kwargs = seen_calls[0]
    assert isinstance(raw_cmd, str)
    assert raw_cmd.startswith('cmd.exe /s /c "')
    assert f'call "{vcvars_path}" x64 >nul && set' in raw_cmd
    assert '\\"' not in raw_cmd
    assert kwargs.get("capture_output") is True
    assert kwargs.get("text") is True
    assert kwargs.get("errors") == "replace"

    assert env == {
        "VCToolsInstallDir": "C:\\VS\\VC\\Tools\\MSVC\\14.44.35207\\",
        "PATH": "C:\\VS\\bin;C:\\Windows\\System32",
        "INCLUDE": "C:\\VS\\include",
    }

    cache_files = list(cfg.builds_dir.glob("vcvars_*.json"))
    assert len(cache_files) == 1
    cached_payload = json.loads(cache_files[0].read_text(encoding="utf-8"))
    assert cached_payload["env"] == env

    # Second call hits warm cache without spawning cmd.exe again
    monkeypatch.setattr(
        vb_mod.subprocess,
        "run",
        lambda *_a, **_kw: (_ for _ in ()).throw(AssertionError("should use cached vcvars json")),
    )
    assert vb_mod.resolve_vcvars_env(cfg) == env

def test_shim_times_never_round_past_their_frame():
    """H-24: every 60 Hz frame time up to 600 s, written as %.6g, must not land on frame N+1."""
    for n in range(1, 36001):
        written = float(f"{_fmt_sec_floor(n / 60.0):.6g}")
        assert (n - 1) / 60.0 < written <= n / 60.0, (n, written)
    # s_wave3_underwater_stealth_mounted horse_3p_orbit: rel frame 6535 used to be written as 108.917
    assert f"{_fmt_sec_floor(6535 / 60.0):.6g}" == "108.916"


def test_golden_reuse_requires_current_script_and_standins(tmp_path, monkeypatch):
    """H-33: a Retail golden from an edited script, other stand-ins or the H-34 window is not reused."""
    import os

    import vibqa.runners.retail_oracle as ro
    from vibqa.runners.retail_oracle import STANDIN_DLLS, retail_inputs_current

    scen = tmp_path / "scenarios"
    (scen / "scripts").mkdir(parents=True)
    script = scen / "scripts" / "s_x.txt"
    script.write_text("800 key_down 0x11\n", encoding="utf-8")
    standins = tmp_path / "standins"
    standins.mkdir()
    for dll in STANDIN_DLLS:
        (standins / dll).write_bytes(b"v1-" + dll.encode())
    cfg = AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path / "MissingGame",
        retail_exe=tmp_path / "MissingRetail.exe",
        standins_dir=standins,
        artifacts_root=tmp_path / "qa_data",
        web_host="127.0.0.1",
        web_port=8770,
    )
    assert cfg.scenarios_dir == scen

    run = {
        "scenario_name": "s_x",
        "started_at": "2026-12-07T12:00:00+00:00",
        "summary": {"capture_inputs": capture_inputs_fingerprint(cfg, "s_x")},
    }
    assert retail_inputs_current(cfg, run)
    script.write_text("800 key_down 0x11\n801 key_up 0x11\n", encoding="utf-8")
    assert not retail_inputs_current(cfg, run)  # script edited after capture
    run["summary"]["capture_inputs"] = capture_inputs_fingerprint(cfg, "s_x")
    (standins / "d3d9.dll").write_bytes(b"v2")
    assert not retail_inputs_current(cfg, run)  # stand-in swapped (H-34)

    # Legacy goldens (no recorded inputs): only before the H-34 window, with the trusted legacy
    # stand-ins (H-40) and an unmodified script.
    (standins / "d3d9.dll").write_bytes(b"v1-d3d9.dll")
    trusted = capture_inputs_fingerprint(cfg, "s_x")["standins_sha256"]
    monkeypatch.setattr(ro, "LEGACY_TRUSTED_STANDINS", (trusted,))
    old_ts = 1_765_000_000  # 2025-12-06, before the script's mtime below
    os.utime(script, (old_ts, old_ts))
    legacy_ok = {"scenario_name": "s_x", "started_at": "2026-12-06T18:00:00+00:00", "summary": {}}
    assert retail_inputs_current(cfg, legacy_ok)
    (standins / "dsound.dll").write_bytes(b"rebuilt")
    assert not retail_inputs_current(cfg, legacy_ok)  # stand-ins changed since the legacy capture (H-40)
    (standins / "dsound.dll").write_bytes(b"v1-dsound.dll")
    assert retail_inputs_current(cfg, legacy_ok)
    assert not retail_inputs_current(cfg, {**legacy_ok, "started_at": "2026-12-06T21:00:00+00:00"})

    # H-44: a golden captured with another per-frame sleep is never current, in either direction,
    # and the default 16 ms records nothing (so earlier goldens keep matching).
    import dataclasses

    default_inputs = capture_inputs_fingerprint(cfg, "s_x")
    assert "frame_ms" not in default_inputs
    fast = dataclasses.replace(cfg, retail_frame_ms=0)
    fast_inputs = capture_inputs_fingerprint(fast, "s_x")
    assert fast_inputs["frame_ms"] == 0
    std_run = {
        "scenario_name": "s_x",
        "started_at": "2026-12-07T12:00:00+00:00",
        "summary": {"capture_inputs": default_inputs},
    }
    fast_run = {**std_run, "summary": {"capture_inputs": fast_inputs}}
    assert retail_inputs_current(cfg, std_run) and not retail_inputs_current(cfg, fast_run)
    assert retail_inputs_current(fast, fast_run) and not retail_inputs_current(fast, std_run)
    assert not retail_inputs_current(fast, legacy_ok)  # legacy goldens all used 16 ms

    # H-141: the x87-precision opt-out changes Retail's results with the same DLLs, so it is
    # recorded; the default (D3D9-like 24-bit precision) records nothing.
    monkeypatch.delenv("VIBQA_RETAIL_FPU_PRESERVE", raising=False)
    assert "fpu_preserve" not in capture_inputs_fingerprint(cfg, "s_x")
    monkeypatch.setenv("VIBQA_RETAIL_FPU_PRESERVE", "1")
    preserve_inputs = capture_inputs_fingerprint(cfg, "s_x")
    assert preserve_inputs["fpu_preserve"] is True
    assert not retail_inputs_current(cfg, std_run)
    monkeypatch.setenv("VIBQA_RETAIL_FPU_PRESERVE", "0")
    assert retail_inputs_current(cfg, std_run)

    os.utime(script, None)  # touched now, after the legacy capture
    assert not retail_inputs_current(cfg, legacy_ok)


def test_shim_script_load_pause_emits_load_marks() -> None:
    """H-23: --load-pause marks each Retail cell-changing load at the cell change itself."""
    from vibqa.runners.viblivion_runner import extract_shim_script_from_retail_script

    def s(f: int) -> StateSample:
        return StateSample(
            frame=f, world_frame=(f - 800) if f >= 800 else None,
            mode=2 if 900 <= f < 960 else 1,
            cell_id="0x000313B2" if f < 910 else "0x0002B578",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        )

    samples = [s(f) for f in range(700, 1100)]
    txt = "850 key_down 0x11\n930 key_up 0x11\n1000 key_down 0x39\n"
    plain = extract_shim_script_from_retail_script(txt, retail_state_samples=samples)
    paused = extract_shim_script_from_retail_script(txt, retail_state_samples=samples, load_pause=True)
    # Legacy: the load is excluded from the menu-mode start (900), no marks.
    assert plain.splitlines()[1:] == ["50 key_down 0x11", "100 key_up 0x11", "140 key_down 0x39"]
    # Load-paused: excluded from the cell change (910) = shim frame 110; the mark precedes the
    # input Retail had inside its load, which collapses onto the mark.
    assert paused.splitlines()[1:] == [
        "50 key_down 0x11", "110 load_mark", "110 key_up 0x11", "150 key_down 0x39",
    ]


def test_load_pause_matching_is_shim_only() -> None:
    """H-23: load_pause (default on) is a shim run identity; tier0 runs match whatever is requested."""
    from vibqa.compare.orchestrator import _vib_run_matches_config
    from vibqa.runners.viblivion_runner import DEFAULT_LOAD_PAUSE

    assert DEFAULT_LOAD_PAUSE is True
    tier0 = {"harness_mode": "tier0"}
    shim_on = {"harness_mode": "shim", "shim_fps": 60, "load_pause": True}
    shim_off = {"harness_mode": "shim", "shim_fps": 60}  # runs from before H-23 record nothing
    assert _vib_run_matches_config(tier0, harness_mode="tier0", load_pause=True)
    assert _vib_run_matches_config(shim_on, harness_mode="shim", load_pause=True)
    assert not _vib_run_matches_config(shim_off, harness_mode="shim", load_pause=True)
    assert _vib_run_matches_config(shim_off, harness_mode="shim", load_pause=False)
    assert not _vib_run_matches_config(shim_on, harness_mode="shim", load_pause=False)
    assert _vib_run_matches_config(shim_on, harness_mode=None, load_pause=True)
    assert _vib_run_matches_config(shim_off, harness_mode="shim", load_pause=None)


def test_capture_retail_timeout_is_sized_to_the_scenario(tmp_path: Path, monkeypatch) -> None:
    """H-41: capture-retail used a fixed 240 s, so scenarios over ~10k frames always timed out."""
    import vibqa.cli as cli_mod

    assert cli_mod._retail_timeout_for({"exit_frame": 1000}) == 380
    assert cli_mod._retail_timeout_for({"exit_frame": 16762}) == 2400  # capped
    assert cli_mod._retail_timeout_for(None) == 540  # unknown scenario: 1,800-frame default

    cfg, db, _v_build, _ = _make_minimal_vib_env(tmp_path)
    sc = db.list_scenarios(status="confirmed")[0]
    seen: list[int] = []

    def _fake_retail(_cfg, _db, _name, **kw):
        seen.append(int(kw["timeout_s"]))
        return {"id": 1, "status": "ok"}

    monkeypatch.setattr(cli_mod, "load_config", lambda _p=None: cfg)
    monkeypatch.setattr(cli_mod, "run_retail_capture", _fake_retail)
    assert cli_mod.main(["capture-retail", str(sc["name"])]) == 0
    assert cli_mod.main(["capture-retail", str(sc["name"]), "--timeout", "999"]) == 0
    assert seen == [cli_mod._retail_timeout_for(sc), 999]


def test_early_stop_note_explains_runs_that_quit_before_their_last_shot() -> None:
    from vibqa.runners.viblivion_runner import early_stop_note

    log = "179.367 con: This function only works in MEM_DEBUG\n179.400 con: Bye.\n"
    note = early_stop_note("ok", False, 12, 7, 4750, log)
    assert note == (
        "game exited (code 0) at frame 4750 before the scenario's end: 7/12 shots; last console line: Bye."
    )
    assert early_stop_note("ok", True, 12, 7, 4750, log) == ""  # reached its scripted quit
    assert early_stop_note("ok", False, 12, 12, 9870, log) == ""  # every shot taken
    assert early_stop_note("failed", False, 12, 7, 4750, log) == ""  # crashes keep their own diagnostic


def test_high_fps_and_vrr_shim_harness_guards() -> None:
    from vibqa.runners.viblivion_runner import (
        DEFAULT_SHIM_JITTER_SPEC,
        effective_retail_clock,
        extract_shim_script_from_retail_script,
        normalize_shim_jitter,
        parse_shim_jitter_rates,
        shim_jitter_frame_for_us,
    )

    # 1. Retail clock auto-gates off whenever shim_fps != 60 or VRR jitter is enabled
    assert effective_retail_clock(True, is_shim=True, shim_fps=60, shim_jitter="") is True
    assert effective_retail_clock(False, is_shim=True, shim_fps=60, shim_jitter="") is False
    assert effective_retail_clock(True, is_shim=False, shim_fps=60, shim_jitter="") is False
    for hi_fps in (90, 120, 144, 240):
        assert effective_retail_clock(True, is_shim=True, shim_fps=hi_fps, shim_jitter="") is False
    assert effective_retail_clock(True, is_shim=True, shim_fps=60, shim_jitter="1") is False
    assert normalize_shim_jitter("1") == DEFAULT_SHIM_JITTER_SPEC
    assert normalize_shim_jitter("off") == ""

    # 2. MainMenu 120 FPS cap bypass (iMaxFPS=1001) activates only for shim_fps > 120 or shim_jitter
    sc = {
        "name": "s_high_fps_probe",
        "exit_frame": 1110,
        "world_anchor_frame": 750,
        "shot_frames": [810, 811, 930],
    }
    ov60, _ = build_tier0_harness_overrides(sc, harness_mode="shim", shim_fps=60)
    ov120, _ = build_tier0_harness_overrides(sc, harness_mode="shim", shim_fps=120)
    ov144, _ = build_tier0_harness_overrides(sc, harness_mode="shim", shim_fps=144)
    ov240, _ = build_tier0_harness_overrides(sc, harness_mode="shim", shim_fps=240)
    ov_vrr, _ = build_tier0_harness_overrides(sc, harness_mode="shim", shim_fps=60, shim_jitter="1")

    assert dict((f"{s}:{k}", v) for s, k, v in ov60)["Display:iMaxFPS"] == "0"
    assert dict((f"{s}:{k}", v) for s, k, v in ov120)["Display:iMaxFPS"] == "0"
    assert dict((f"{s}:{k}", v) for s, k, v in ov144)["Display:iMaxFPS"] == "1001"
    d240 = dict((f"{s}:{k}", v) for s, k, v in ov240)
    assert d240["Display:iMaxFPS"] == "1001"
    assert dict((f"{s}:{k}", v) for s, k, v in ov_vrr)["Display:iMaxFPS"] == "1001"

    # Consecutive 60 Hz reference frames (810, 811) keep distinct sub-1/60s shot timestamps at 240 Hz
    shots_240 = [float(x) for x in d240["General:sHarnessShots"].split(",")]
    assert len(shots_240) == 3
    assert shots_240[0] < shots_240[1] < shots_240[2]
    assert abs((shots_240[1] - shots_240[0]) - (1.0 / 60.0)) < 0.002

    # 3. Deterministic VRR jitter script mapping matches JitterCumUs(n) within half a frame
    rates = parse_shim_jitter_rates("1")
    step_us = [(1_000_000 + r // 2) // r for r in rates]
    script = "810 key_down 0x11\n930 key_up 0x11\n"
    vrr_script = extract_shim_script_from_retail_script(
        script, world_anchor_frame=750, shim_fps=60, shim_jitter="1"
    )
    ev_lines = [ln for ln in vrr_script.splitlines() if ln and not ln.startswith("#")]
    assert len(ev_lines) == 2
    fr_1s = int(ev_lines[0].split()[0])
    fr_3s = int(ev_lines[1].split()[0])
    assert fr_1s == shim_jitter_frame_for_us(rates, 1_000_000.0)
    assert fr_3s == shim_jitter_frame_for_us(rates, 3_000_000.0)
    cum_1s = sum(step_us[i % len(step_us)] for i in range(fr_1s))
    cum_3s = sum(step_us[i % len(step_us)] for i in range(fr_3s))
    assert abs(cum_1s - 1_000_000) <= max(step_us)
    assert abs(cum_3s - 3_000_000) <= max(step_us)
