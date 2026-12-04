"""FastAPI REST, SSE, artifact serving, and static UI tests."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
from fastapi.testclient import TestClient

from vibqa.compare.image_diff import save_opaque_png
from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.web.app import create_app


def _make_test_cfg(tmp_path: Path) -> AppConfig:
    sc_dir = tmp_path / "scenarios"
    shutil.copytree(DEFAULT_REPO_ROOT / "scenarios", sc_dir)
    sb_dir = tmp_path / "sandbox_config"
    shutil.copytree(DEFAULT_REPO_ROOT / "sandbox_config", sb_dir)
    return AppConfig(
        repo_root=tmp_path,
        viblivion_repo=DEFAULT_REPO_ROOT,  # non-mutated placeholder
        oblivion_host_repo=DEFAULT_REPO_ROOT,
        game_dir=tmp_path / "MissingGame",
        retail_exe=tmp_path / "MissingRetail.exe",
        standins_dir=tmp_path / "MissingStandins",
        artifacts_root=tmp_path / "qa_data",
        web_host="127.0.0.1",
        web_port=8770,
    )


def test_web_api_endpoints(tmp_path: Path) -> None:
    cfg = _make_test_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)

    assert client.get("/").status_code == 200
    health = client.get("/api/health").json()
    assert health["ok"] is True
    assert health["worker"]["online"] is False

    app.state.db.upsert_worker_heartbeat(999, state="idle")
    assert client.get("/api/health").json()["worker"]["online"] is True

    ov = client.get("/api/overview").json()
    assert ov["confirmed_total"] == 50
    assert ov["worker"]["online"] is True

    sc = client.get("/api/scenarios").json()
    assert sc["total"] == 50

    upd = client.post(
        "/api/scenarios/s_fight/status",
        json={"status": "needs_work", "owner_note": "check camera"},
    )
    assert upd.status_code == 200
    assert upd.json()["scenario"]["status"] == "needs_work"

    # Enqueue scenario_ab_test and cancel job; unknown scenario returns 404
    jq_ab = client.post(
        "/api/jobs",
        json={"kind": "scenario_ab_test", "payload": {"scenario": "s_look_around"}},
    )
    assert jq_ab.status_code == 200
    assert (
        client.post(
            "/api/jobs",
            json={"kind": "scenario_ab_test", "payload": {"scenario": "no_such_scenario"}},
        ).status_code
        == 404
    )
    jq = client.post("/api/jobs", json={"kind": "doctor", "payload": {}, "priority": 70})
    assert jq.status_code == 200
    jid = jq.json()["job_id"]
    assert client.post(f"/api/jobs/{jid}/cancel").status_code == 200

    # Artifacts + path safety
    db = app.state.db
    build_id = db.create_build(engine_kind="retail", label="retail")
    run_id = db.create_run(build_id=build_id, engine_kind="retail", scenario_name="s_fight")
    shot_p = cfg.artifacts_dir / "shot.png"
    sha, w, h = save_opaque_png(np.zeros((16, 16, 3), dtype=np.uint8), shot_p)
    db.add_artifact(
        run_id=run_id,
        kind="shot_png",
        frame=800,
        rel_path=str(shot_p.relative_to(cfg.artifacts_root)),
        sha256=sha,
        width=w,
        height=h,
    )
    assert client.get(f"/api/artifacts/{sha}").status_code == 200
    assert client.get("/api/artifacts/not-a-sha").status_code == 400

    # Ledger signature + classify
    sig_id = db.get_or_create_signature(
        scenario_name="s_fight", layer="visual", metric="ssim", region_key="f800"
    )
    cl = client.post(
        f"/api/ledger/{sig_id}/classify",
        json={"status": "INTENTIONAL", "max_delta": 0.03, "note": "intentional"},
    )
    assert cl.status_code == 200
    assert cl.json()["entry"]["status"] == "INTENTIONAL"

    # SSE finite poll
    sse = client.get("/api/events?since_id=0&max_polls=1")
    assert sse.status_code == 200
    assert "event: ready" in sse.text
