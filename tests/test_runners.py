"""Tests for Tier-0 viblivion runner overrides, live active run tracking, and API job queueing."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from vibqa.compare.image_diff import save_opaque_png
from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.db import Database
from vibqa.runners.viblivion_runner import build_tier0_harness_overrides
from vibqa.web.app import create_app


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
    assert "Heading 45" in ov_dict["General:sHarnessConsole"]
    assert "Heading 360" in ov_dict["General:sHarnessConsole"]
    assert float(ov_dict["General:fHarnessQuitAfter"]) > 15.0

    # Verify shot_map preserves 1:1 count and valid HarnessShot_<sec>.png keys
    assert len(shot_map) == len(sc["shot_frames"])
    for fname, fr in shot_map.items():
        assert fname.startswith("HarnessShot_") and fname.endswith(".png")
        assert fr in sc["shot_frames"]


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
