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

    from vibqa.scenarios import load_scenario_index

    expected_total = len(load_scenario_index(DEFAULT_REPO_ROOT / "scenarios"))
    assert expected_total >= 51

    ov = client.get("/api/overview").json()
    assert ov["confirmed_total"] == expected_total
    assert ov["worker"]["online"] is True

    sc = client.get("/api/scenarios").json()
    assert sc["total"] == expected_total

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


def test_comparisons_api_and_strict_compare_validation(tmp_path: Path) -> None:
    from vibqa.sandbox import compute_retail_oracle_fingerprint

    cfg = _make_test_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)
    db = app.state.db

    r_bid = db.create_build(engine_kind="retail", label="retail-1.2.0416")
    v_bid = db.create_build(engine_kind="viblivion", label="release-v0.0.2", branch="v0.0.2")

    fp_fresh = compute_retail_oracle_fingerprint(
        cfg.sandbox_config_dir, width=640, height=480, ffdup=0, state_every=1
    )

    r_old = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    r_fresh = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    r_fight = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_fight")
    v_1 = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name="s_look_around")
    v_2 = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name="s_look_around")

    for idx, (rid, val) in enumerate(
        [(r_old, 10), (r_fresh, 20), (r_fight, 30), (v_1, 40), (v_2, 50)], start=1
    ):
        arr = np.full((16, 16, 3), val, dtype=np.uint8)
        shot_p = cfg.artifacts_dir / f"run_{idx}_f805.png"
        sha, w, h = save_opaque_png(arr, shot_p)
        db.add_artifact(
            run_id=rid,
            kind="shot_png",
            frame=805,
            rel_path=str(shot_p.relative_to(cfg.artifacts_root)),
            sha256=sha,
            width=w,
            height=h,
        )

    db.finish_run(r_old, status="ok", frames_run=1728, summary={"ffdup": 1})
    db.finish_run(
        r_fresh,
        status="ok",
        frames_run=1728,
        summary={"oracle_fingerprint": fp_fresh},
    )
    db.finish_run(r_fight, status="ok", frames_run=900, summary={"oracle_fingerprint": fp_fresh})
    db.finish_run(v_1, status="ok", frames_run=2000, summary={"shots_captured": 1})
    db.finish_run(v_2, status="ok", frames_run=2100, summary={"shots_captured": 1})

    sig_vis = db.get_or_create_signature(
        scenario_name="s_look_around",
        layer="visual",
        metric="tile_max_rmse",
        region_key="f805",
    )
    sig_state = db.get_or_create_signature(
        scenario_name="s_look_around",
        layer="state",
        metric="max_yaw_drift",
        region_key="global",
    )

    # Pair (r_old, v_1) with a state diff + older visual obs, plus duplicate re-diff visual obs
    db.record_observation(
        run_id=v_1,
        baseline_run_id=r_old,
        signature_id=sig_vis,
        observed_value=30.0,
        default_threshold=18.0,
        detail={"frame": 805, "ssim": 0.5},
    )
    db.record_observation(
        run_id=v_1,
        baseline_run_id=r_old,
        signature_id=sig_vis,
        observed_value=28.0,
        default_threshold=18.0,
        detail={"frame": 805, "ssim": 0.65},
    )
    db.record_observation(
        run_id=v_1,
        baseline_run_id=r_old,
        signature_id=sig_state,
        observed_value=0.5,
        default_threshold=0.02,
    )
    # Pair (r_fresh, v_2) matching cleanly
    db.record_observation(
        run_id=v_2,
        baseline_run_id=r_fresh,
        signature_id=sig_vis,
        observed_value=12.0,
        default_threshold=18.0,
        detail={"frame": 805, "ssim": 0.9812},
    )

    # Seed one running job + one queued job
    j_run = db.enqueue_job(
        "scenario_ab_test",
        {"scenario": "s_look_around", "build_id": v_bid},
        priority=60,
    )
    claimed = db.claim_next_job(1234)
    assert claimed is not None and claimed["id"] == j_run
    j_q = db.enqueue_job("scenario_ab_test", {"scenario": "s_fight"}, priority=50)

    cmps = client.get("/api/comparisons")
    assert cmps.status_code == 200
    body = cmps.json()

    assert [j["job_id"] for j in body["running"]] == [j_run, j_q]
    assert body["running"][0]["status"] == "running"
    assert body["running"][1]["status"] == "queued"

    pairs = body["comparisons"]
    assert len(pairs) == 2

    newest, older = pairs[0], pairs[1]
    assert newest["retail_run_id"] == r_fresh
    assert newest["viblivion_run_id"] == v_2
    assert newest["is_global_latest"] is True
    assert newest["is_latest_for_scenario"] is True
    assert newest["age_rank"] == 0
    assert newest["scenario_total_comparisons"] == 2
    assert newest["retail_oracle_stale"] is False
    assert newest["overall_status"] == "MATCH"
    assert newest["mean_ssim"] == 0.9812
    assert newest["visual_count"] == 1

    assert older["retail_run_id"] == r_old
    assert older["viblivion_run_id"] == v_1
    assert older["is_global_latest"] is False
    assert older["is_latest_for_scenario"] is False
    assert older["age_rank"] == 1
    assert older["retail_oracle_stale"] is True
    assert older["overall_status"] == "NEW_DIFF"
    # Deduplicated to the second visual observation (0.65), not averaged with 0.5!
    assert older["visual_count"] == 1
    assert older["mean_ssim"] == 0.65

    # Strict validation on GET /api/compare
    ok_res = client.get(f"/api/compare?baseline_run_id={r_fresh}&candidate_run_id={v_2}")
    assert ok_res.status_code == 200
    assert ok_res.json()["baseline_run"]["engine_kind"] == "retail"
    assert ok_res.json()["candidate_run"]["engine_kind"] == "viblivion"
    assert "scorecard" in ok_res.json()

    # Swapped (viblivion left vs retail right) -> 422
    assert (
        client.get(f"/api/compare?baseline_run_id={v_2}&candidate_run_id={r_fresh}").status_code
        == 422
    )
    # Same-engine (retail vs retail) -> 422
    assert (
        client.get(f"/api/compare?baseline_run_id={r_old}&candidate_run_id={r_fresh}").status_code
        == 422
    )
    # Cross-scenario (retail s_fight vs viblivion s_look_around) -> 422
    assert (
        client.get(f"/api/compare?baseline_run_id={r_fight}&candidate_run_id={v_2}").status_code
        == 422
    )

    # include_observations=true + live classification propagation across comparisons
    cl_vis = client.post(
        f"/api/ledger/{sig_vis}/classify",
        json={"status": "KNOWN_BUG", "max_delta": 50.0, "note": "known HUD diff"},
    )
    assert cl_vis.status_code == 200

    obs_res = client.get("/api/comparisons?include_observations=true").json()["comparisons"]
    assert obs_res[0]["matched_count"] == 1
    assert obs_res[0]["unmatched_count"] == 0
    assert obs_res[0]["observations"][0]["matched"] is True
    assert obs_res[0]["observations"][0]["effective_status"] == "MATCH"

    assert obs_res[1]["matched_count"] == 0
    assert obs_res[1]["unmatched_count"] == 2
    assert obs_res[1]["needs_triage_count"] == 1  # sig_state still NEW_DIFF, sig_vis -> KNOWN_BUG
    assert obs_res[1]["status_counts"]["KNOWN_BUG"] == 1
    assert obs_res[1]["observations"][0]["frame"] == 805
    assert obs_res[1]["observations"][0]["effective_status"] == "KNOWN_BUG"
    assert obs_res[1]["observations"][0]["matched"] is False
    assert obs_res[1]["observations"][1]["effective_status"] == "NEW_DIFF"

    # include_baseline + include_candidate preserves requested pair even when limit=1
    deep_res = client.get(
        f"/api/comparisons?limit=1&include_baseline={r_old}&include_candidate={v_1}"
    ).json()["comparisons"]
    assert [(c["retail_run_id"], c["viblivion_run_id"]) for c in deep_res] == [
        (r_fresh, v_2),
        (r_old, v_1),
    ]
    assert deep_res[1]["age_rank"] == 1 and deep_res[1]["is_latest_for_scenario"] is False

    # Overview, scenarios list, and scenario detail expose scenario-comparison summaries
    ov = client.get("/api/overview").json()
    assert ov["latest_ledger_counts"]["total_latest_comparisons"] == 1
    assert ov["latest_ledger_counts"]["matched_comparisons"] == 1
    assert ov["latest_ledger_counts"]["MATCH"] == 1
    assert len(ov["recent_comparisons"]) == 2
    assert ov["triage_comparisons"] == []  # latest comparison (r_fresh, v_2) is MATCH

    sc_list = client.get("/api/scenarios?q=s_look_around").json()["scenarios"]
    assert len(sc_list) == 1
    assert sc_list[0]["latest_comparison"]["viblivion_run_id"] == v_2

    sc_det = client.get("/api/scenarios/s_look_around").json()
    assert len(sc_det["comparisons"]) == 2

    rec_res = client.post(f"/api/comparisons/{r_fresh}/{v_2}/recompute")
    assert rec_res.status_code == 200
    assert rec_res.json()["scorecard"]["headline_pct"] >= 0.0


def test_compare_plugins_static_assets_present(tmp_path: Path) -> None:
    cfg = _make_test_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)

    js_res = client.get("/static/views/compare.js")
    assert js_res.status_code == 200
    assert "renderPluginsCoreRows" in js_res.text
    assert "plugins-disclosure" in js_res.text

    css_res = client.get("/static/styles.css")
    assert css_res.status_code == 200
    assert ".plugins-disclosure" in css_res.text
    assert ".plugins-grid" in css_res.text
    assert ".cmp-layout" in css_res.text


def test_compare_cache_live_classification_and_thumbs(tmp_path: Path) -> None:
    cfg = _make_test_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)
    db = app.state.db

    r_bid = db.create_build(engine_kind="retail", label="retail-1.2.0416")
    v_bid = db.create_build(engine_kind="viblivion", label="release-v0.0.2", branch="v0.0.2")
    r_run = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    v_run = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name="s_look_around")

    arr_a = np.zeros((32, 32, 3), dtype=np.uint8)
    arr_b = np.full((32, 32, 3), 120, dtype=np.uint8)
    p_a = cfg.artifacts_dir / "ret_f805.png"
    p_b = cfg.artifacts_dir / "vib_f805.png"
    sha_a, w_a, h_a = save_opaque_png(arr_a, p_a)
    sha_b, w_b, h_b = save_opaque_png(arr_b, p_b)
    db.add_artifact(
        run_id=r_run,
        kind="shot_png",
        frame=805,
        rel_path=str(p_a.relative_to(cfg.artifacts_root)),
        sha256=sha_a,
        width=w_a,
        height=h_a,
    )
    db.add_artifact(
        run_id=v_run,
        kind="shot_png",
        frame=805,
        rel_path=str(p_b.relative_to(cfg.artifacts_root)),
        sha256=sha_b,
        width=w_b,
        height=h_b,
    )
    db.finish_run(r_run, status="ok", frames_run=1728)
    db.finish_run(v_run, status="ok", frames_run=1728)

    # Thumbnail endpoint generates and caches a compact JPEG
    th_res = client.get(f"/api/artifacts/{sha_a}/thumb")
    assert th_res.status_code == 200
    assert th_res.headers["content-type"] == "image/jpeg"
    assert len(th_res.content) > 50

    # include_scenarios=true bundles all scenarios in one round-trip
    from vibqa.scenarios import load_scenario_index

    expected_total = len(load_scenario_index(DEFAULT_REPO_ROOT / "scenarios"))
    cmps_sc = client.get("/api/comparisons?include_scenarios=true").json()
    assert len(cmps_sc["scenarios"]) == expected_total
    assert cmps_sc["comparisons"][0]["scenario_intent"] != ""

    # First /api/compare computes & caches; shot differs -> NEW_DIFF
    c1 = client.get(f"/api/compare?baseline_run_id={r_run}&candidate_run_id={v_run}").json()
    assert c1["shots"][0]["effective_status"] == "NEW_DIFF"
    sig_id = c1["shots"][0]["signature_id"]
    cache_file = cfg.artifacts_dir / f"cmp_{r_run}_{v_run}" / "compare_report_cache.json"
    assert cache_file.is_file()

    # Classify signature -> cached /api/compare reflects INTENTIONAL immediately without recompute
    cl = client.post(
        f"/api/ledger/{sig_id}/classify",
        json={"status": "INTENTIONAL", "note": "audited test diff"},
    )
    assert cl.status_code == 200

    c2 = client.get(f"/api/compare?baseline_run_id={r_run}&candidate_run_id={v_run}").json()
    assert c2["shots"][0]["effective_status"] == "INTENTIONAL"
    assert c2["shots"][0]["classification_note"] == "audited test diff"


def test_job_settings_validation_and_ui_controls(tmp_path: Path) -> None:
    cfg = _make_test_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)

    # Defaults omit parity_fps and ini_overrides cleanly
    r_def = client.post(
        "/api/jobs",
        json={
            "kind": "scenario_ab_test",
            "payload": {"scenario": "s_look_around", "parity_fps": 0, "ini_overrides": ""},
        },
    )
    assert r_def.status_code == 200
    jobs = client.get("/api/jobs").json()["jobs"]
    assert "parity_fps" not in jobs[0]["payload"]
    assert "ini_overrides" not in jobs[0]["payload"]

    # Valid 60 FPS lock + INI overrides normalize cleanly
    r_ok = client.post(
        "/api/jobs",
        json={
            "kind": "scenario_ab_test",
            "payload": {
                "scenario": "s_look_around",
                "parity_fps": 60,
                "ini_overrides": "BlurShaderHDR:bDoHighDynamicRange=0",
            },
        },
    )
    assert r_ok.status_code == 200
    jobs = client.get("/api/jobs").json()["jobs"]
    assert jobs[0]["payload"]["parity_fps"] == 60
    assert jobs[0]["payload"]["ini_overrides"] == {"BlurShaderHDR:bDoHighDynamicRange": "0"}

    # Invalid parity_fps, harness_mode, or forbidden/malformed ini_overrides return HTTP 422
    for bad_payload in (
        {"scenario": "s_look_around", "parity_fps": -1},
        {"scenario": "s_look_around", "parity_fps": 5000},
        {"scenario": "s_look_around", "parity_fps": True},
        {"scenario": "s_look_around", "harness_mode": "invalid_mode"},
        {"scenario": "s_look_around", "harness_mode": "shim", "shim_fps": 0},
        {"scenario": "s_look_around", "harness_mode": "shim", "shim_fps": 2000},
        {"scenario": "s_look_around", "harness_mode": "shim", "shim_fps": True},
        {"scenario": "s_look_around", "ini_overrides": "General:bUseMyGamesDirectory=1"},
        {"scenario": "s_look_around", "ini_overrides": "NotAnIniLine"},
    ):
        bad = client.post(
            "/api/jobs",
            json={"kind": "scenario_ab_test", "payload": bad_payload},
        )
        assert bad.status_code == 422

    # Valid harness_mode="shim" accepted and clears parity_fps
    shim_res = client.post(
        "/api/jobs",
        json={
            "kind": "scenario_ab_test",
            "payload": {"scenario": "s_look_around", "harness_mode": "shim", "parity_fps": 60},
        },
    )
    assert shim_res.status_code == 200
    shim_job = client.get("/api/jobs").json()["jobs"][0]
    assert shim_job["payload"]["harness_mode"] == "shim"
    assert "parity_fps" not in shim_job["payload"]

    # Static UI assets include Lock 60 FPS, Shim 60Hz, and INI override controls
    api_js = client.get("/static/api.js").text
    sc_js = client.get("/static/views/scenarios.js").text
    live_js = client.get("/static/views/live.js").text
    cmp_js = client.get("/static/views/compare.js").text
    css = client.get("/static/styles.css").text
    assert "buildRunSettingsPayload" in api_js
    assert "sc-lock60" in sc_js and "sc-shim" in sc_js and "sc-ini-text" in sc_js
    assert "live-lock60" in live_js and "live-shim" in live_js and "live-ini-text" in live_js
    assert "cmp-lock60" in cmp_js and "cmp-shim" in cmp_js and "cmp-unrun-lock60" in cmp_js
    assert ".toggle-pill" in css and ".ini-override-panel" in css
