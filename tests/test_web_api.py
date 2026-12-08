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

    index_entries = load_scenario_index(DEFAULT_REPO_ROOT / "scenarios")
    expected_total = len(index_entries)
    expected_confirmed = sum(1 for e in index_entries if e.get("status", "confirmed") == "confirmed")
    expected_unconfirmed = sum(1 for e in index_entries if e.get("status") == "unconfirmed")
    assert expected_confirmed >= 51

    ov = client.get("/api/overview").json()
    assert ov["confirmed_total"] == expected_confirmed
    assert ov["scenario_counts"].get("unconfirmed", 0) == expected_unconfirmed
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


def test_comparisons_list_keeps_each_scenarios_latest_beyond_the_limit(tmp_path: Path) -> None:
    """A scenario last compared before the newest ``limit`` comparisons still gets its latest one."""
    cfg = _make_test_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)
    db = app.state.db
    r_bid = db.create_build(engine_kind="retail", label="retail")
    v_bid = db.create_build(engine_kind="viblivion", label="vib", branch="main")

    def pair(sc: str, pct: float) -> tuple[int, int]:
        r = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name=sc)
        v = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name=sc)
        db.finish_run(r, status="ok", frames_run=900, premise_ok=True, host_clean=True)
        db.finish_run(v, status="ok", frames_run=900, premise_ok=True, host_clean=True,
                      summary={"harness_mode": "shim", "shim_fps": 60})
        sig = db.get_or_create_signature(
            scenario_name=sc, layer="visual", metric="tile_max_rmse", region_key="f805"
        )
        db.record_observation(
            run_id=v, baseline_run_id=r, signature_id=sig, observed_value=pct,
            default_threshold=18.0, detail={"frame": 805},
        )
        return r, v

    old = pair("s_fight", 70.0)
    pair("s_look_around", 80.0)
    newest = pair("s_look_around", 90.0)

    got = client.get("/api/comparisons?limit=1").json()["comparisons"]
    keys = [(c["scenario_name"], c["retail_run_id"], c["viblivion_run_id"]) for c in got]
    assert keys[0] == ("s_look_around", *newest)
    assert ("s_fight", *old) in keys
    assert len(keys) == 2  # the older s_look_around pair stays cut
    # A per-scenario query is unaffected by the extension.
    one = client.get("/api/comparisons?scenario=s_look_around&limit=1").json()["comparisons"]
    assert [(c["retail_run_id"], c["viblivion_run_id"]) for c in one] == [newest]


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
    from vibqa.runners.retail_oracle import capture_inputs_fingerprint

    # Real captures record their inputs (H-33); only such goldens are paired with new viblivion runs.
    db.finish_run(
        r_run,
        status="ok",
        frames_run=1728,
        summary={"capture_inputs": capture_inputs_fingerprint(cfg, "s_look_around")},
    )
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


def test_same_engine_compare_recompute_and_builds_compare_api(tmp_path: Path) -> None:
    cfg = _make_test_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)
    db = app.state.db

    r_bid = db.create_build(engine_kind="retail", label="retail-1.2.0416")
    v_a_bid = db.create_build(engine_kind="viblivion", label="build-a", branch="main")
    v_b_bid = db.create_build(engine_kind="viblivion", label="build-b", branch="pr-10")

    r_look = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    r_look2 = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    v_a_look = db.create_run(build_id=v_a_bid, engine_kind="viblivion", scenario_name="s_look_around")
    v_b_look = db.create_run(build_id=v_b_bid, engine_kind="viblivion", scenario_name="s_look_around")
    v_a_walk = db.create_run(build_id=v_a_bid, engine_kind="viblivion", scenario_name="s_walk")
    v_b_walk = db.create_run(build_id=v_b_bid, engine_kind="viblivion", scenario_name="s_walk")
    v_a_fight = db.create_run(build_id=v_a_bid, engine_kind="viblivion", scenario_name="s_fight")
    v_b_fight = db.create_run(build_id=v_b_bid, engine_kind="viblivion", scenario_name="s_fight")

    for rid, px in (
        (r_look, 20),
        (r_look2, 20),
        (v_a_look, 25),
        (v_b_look, 130),
        (v_a_walk, 60),
        (v_b_walk, 60),
    ):
        shot_p = cfg.artifacts_dir / f"shot_{rid}_f805.png"
        sha, w, h = save_opaque_png(np.full((32, 32, 3), px, dtype=np.uint8), shot_p)
        db.add_artifact(
            run_id=rid,
            kind="shot_png",
            frame=805,
            rel_path=str(shot_p.relative_to(cfg.artifacts_root)),
            sha256=sha,
            width=w,
            height=h,
        )

    # Seed a save_ess on v_a_look (qa_shop1) and v_b_look (qa_shop2) + r_look (qa_shop1)
    ess_src = cfg.sandbox_config_dir / "Saves" / "weye.ess"
    ess_a = cfg.artifacts_dir / "v_a_look_qa_shop1.ess"
    ess_b = cfg.artifacts_dir / "v_b_look_qa_shop2.ess"
    shutil.copy2(ess_src, ess_a)
    shutil.copy2(ess_src, ess_b)
    db.add_artifact(
        run_id=v_a_look,
        kind="save_ess",
        frame=900,
        rel_path=str(ess_a.relative_to(cfg.artifacts_root)),
        sha256="ess_a_sha",
        meta={"checkpoint": "qa_shop1"},
    )
    db.add_artifact(
        run_id=v_b_look,
        kind="save_ess",
        frame=950,
        rel_path=str(ess_b.relative_to(cfg.artifacts_root)),
        sha256="ess_b_sha",
        meta={"checkpoint": "qa_shop2"},
    )
    db.add_artifact(
        run_id=r_look,
        kind="save_ess",
        frame=900,
        rel_path=str(ess_a.relative_to(cfg.artifacts_root)),
        sha256="ess_r_sha",
        meta={"checkpoint": "qa_shop1"},
    )

    db.finish_run(r_look, status="ok", frames_run=1728, premise_ok=True, host_clean=True)
    db.finish_run(r_look2, status="ok", frames_run=1728, premise_ok=True, host_clean=True)
    db.finish_run(
        v_a_look,
        status="ok",
        frames_run=1728,
        premise_ok=True,
        host_clean=True,
        summary={"harness_mode": "shim", "shim_fps": 60},
    )
    db.finish_run(
        v_b_look,
        status="ok",
        frames_run=1728,
        premise_ok=True,
        host_clean=True,
        summary={"harness_mode": "shim", "shim_fps": 60},
    )
    db.finish_run(
        v_a_walk,
        status="ok",
        frames_run=900,
        premise_ok=True,
        host_clean=True,
        summary={"harness_mode": "shim", "shim_fps": 60},
    )
    db.finish_run(
        v_b_walk,
        status="ok",
        frames_run=900,
        premise_ok=True,
        host_clean=True,
        summary={"harness_mode": "shim", "shim_fps": 60},
    )
    db.finish_run(
        v_a_fight,
        status="failed",
        exit_code=-1,
        frames_run=50,
        summary={"harness_mode": "shim", "shim_fps": 60},
    )
    db.finish_run(
        v_b_fight,
        status="ok",
        frames_run=900,
        premise_ok=True,
        host_clean=True,
        summary={"harness_mode": "shim", "shim_fps": 60},
    )

    # Seed Retail comparisons for s_look_around on Build A and Build B
    db.upsert_comparison_summary(
        baseline_run_id=r_look,
        candidate_run_id=v_a_look,
        scenario_name="s_look_around",
        scorecard={
            "headline_pct": 89.0,
            "verdict_label": "PARTIAL_MATCH",
            "hard_gate_failed": False,
            "tracks": {
                "visual": {"pct": 84.0},
                "state_memory": {"pct": 94.0},
                "audio_config": {"pct": 100.0},
                "stability_rhi": {"pct": 100.0},
            },
        },
    )
    db.upsert_comparison_summary(
        baseline_run_id=r_look2,
        candidate_run_id=v_b_look,
        scenario_name="s_look_around",
        scorecard={
            "headline_pct": 94.5,
            "verdict_label": "NEAR_MATCH",
            "hard_gate_failed": False,
            "tracks": {
                "visual": {"pct": 92.0},
                "state_memory": {"pct": 97.0},
                "audio_config": {"pct": 100.0},
                "stability_rhi": {"pct": 100.0},
            },
        },
    )

    # GET /api/builds/compare before direct diff runs:
    # cached=False, UNDIFFED for walk, CRASH_FIXED for fight
    assert (
        client.get(
            f"/api/builds/compare?baseline_build_id=9999&candidate_build_id={v_b_bid}"
        ).status_code
        == 404
    )
    assert (
        client.get(
            f"/api/builds/compare?baseline_build_id={r_bid}&candidate_build_id={v_b_bid}"
        ).status_code
        == 422
    )
    assert (
        client.get(
            f"/api/builds/compare?baseline_build_id={v_a_bid}"
            f"&candidate_build_id={v_b_bid}&scenarios=no_such"
        ).status_code
        == 404
    )

    bc_pre = client.get(
        f"/api/builds/compare?baseline_build_id={v_a_bid}"
        f"&candidate_build_id={v_b_bid}&scenarios=s_look_around,s_walk,s_fight"
    )
    assert bc_pre.status_code == 200
    pre_rows = {r["scenario_name"]: r for r in bc_pre.json()["scenarios"]}
    assert pre_rows["s_look_around"]["direct_compare_cached"] is False
    assert pre_rows["s_look_around"]["status"] == "UNDIFFED"
    assert pre_rows["s_look_around"]["retail_delta"]["headline_delta_pp"] == 5.5
    assert pre_rows["s_walk"]["status"] == "UNDIFFED"
    assert pre_rows["s_fight"]["status"] == "CRASH_FIXED"

    # Same-engine GET /api/compare succeeds, writes diff PNG + cache,
    # uses missing_in_candidate/baseline, and writes ZERO DB ledger rows
    cmp_same = client.get(f"/api/compare?baseline_run_id={v_a_look}&candidate_run_id={v_b_look}")
    assert cmp_same.status_code == 200
    same_body = cmp_same.json()
    assert same_body["is_cross_engine"] is False
    assert same_body["baseline_run"]["id"] == v_a_look
    assert same_body["candidate_run"]["id"] == v_b_look
    same_saves = {s["checkpoint"]: s["reason"] for s in same_body["save_comparisons"]}
    assert same_saves == {"qa_shop1": "missing_in_candidate", "qa_shop2": "missing_in_baseline"}
    diff_dir = cfg.artifacts_dir / f"cmp_{v_a_look}_{v_b_look}"
    assert (diff_dir / "diff_f00805.png").is_file()
    assert (diff_dir / "compare_report_cache.json").is_file()

    # Cross-engine missing save still uses missing_in_viblivion / missing_in_retail
    cmp_cross = client.get(f"/api/compare?baseline_run_id={r_look}&candidate_run_id={v_b_look}")
    assert cmp_cross.status_code == 200
    assert cmp_cross.json()["is_cross_engine"] is True
    cross_saves = {s["checkpoint"]: s["reason"] for s in cmp_cross.json()["save_comparisons"]}
    assert cross_saves == {"qa_shop1": "missing_in_viblivion", "qa_shop2": "missing_in_retail"}
    # H-36: a save only the Retail golden lacks is listed but not scored; viblivion missing one still fails.
    cross_by_cp = {s["checkpoint"]: s for s in cmp_cross.json()["save_comparisons"]}
    assert cross_by_cp["qa_shop2"]["scored"] is False
    assert cross_by_cp["qa_shop2"]["discrete_failures"] == 0
    assert cross_by_cp["qa_shop1"]["discrete_failures"] == 1
    cross_sm = cmp_cross.json()["scorecard"]["tracks"]["state_memory"]
    assert cross_sm["save_pct"] == 0.0  # only qa_shop1 (missing in viblivion) is scored

    # Kept-strict 422 cases on both /api/compare and /recompute
    for bad_base, bad_cand in (
        (v_a_look, v_a_look),  # same run ID
        (v_a_walk, v_b_look),  # cross-scenario same-engine
        (v_a_look, r_look),  # viblivion left vs retail right
        (r_look, r_look2),  # retail vs retail
    ):
        assert (
            client.get(
                f"/api/compare?baseline_run_id={bad_base}&candidate_run_id={bad_cand}"
            ).status_code
            == 422
        )
        assert (
            client.post(f"/api/comparisons/{bad_base}/{bad_cand}/recompute").status_code == 422
        )

    # Same-engine POST /recompute returns 200 with is_cross_engine=False
    # and does NOT persist to comparison_summaries / run_observations
    rec_same = client.post(f"/api/comparisons/{v_a_look}/{v_b_look}/recompute")
    assert rec_same.status_code == 200
    assert rec_same.json()["is_cross_engine"] is False
    assert db.get_comparison_summary(v_a_look, v_b_look) is None
    with db.connect() as conn:
        obs_same_cnt = conn.execute(
            "SELECT COUNT(*) FROM run_observations WHERE baseline_run_id = ? AND run_id = ?",
            (v_a_look, v_b_look),
        ).fetchone()[0]
    assert obs_same_cnt == 0

    # GET /api/builds/compare now sees direct cached scorecard + IMPROVED_VS_RETAIL for s_look_around
    bc_post = client.get(
        f"/api/builds/compare?baseline_build_id={v_a_bid}"
        f"&candidate_build_id={v_b_bid}&scenarios=s_look_around,s_walk,s_fight"
    )
    assert bc_post.status_code == 200
    post_body = bc_post.json()
    post_rows = {r["scenario_name"]: r for r in post_body["scenarios"]}
    look_row = post_rows["s_look_around"]
    assert look_row["direct_compare_cached"] is True
    assert look_row["direct_diff_dir"] == str(diff_dir)
    assert look_row["direct_scorecard"] is not None
    assert look_row["status"] == "IMPROVED_VS_RETAIL"
    assert look_row["retail_delta"]["verdict_change"] == "PARTIAL_MATCH -> NEAR_MATCH"
    assert post_body["counts"]["IMPROVED_VS_RETAIL"] == 1
    assert post_body["counts"]["UNDIFFED"] == 1
    assert post_body["counts"]["CRASH_FIXED"] == 1

    # Cross-engine POST /recompute STILL persists observations + comparison_summaries
    rec_cross = client.post(f"/api/comparisons/{r_look}/{v_b_look}/recompute")
    assert rec_cross.status_code == 200
    assert rec_cross.json()["is_cross_engine"] is True
    assert db.get_comparison_summary(r_look, v_b_look) is not None


def test_weather_sync_oracle_freshness_last_thumb_and_register_build(
    tmp_path: Path, monkeypatch
) -> None:
    import struct

    import vibqa.config as cfg_mod
    from vibqa.config import load_config, write_default_config
    from vibqa.sandbox import compute_retail_oracle_fingerprint, is_retail_oracle_stale

    cfg = _make_test_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)
    db = app.state.db

    base_fp = compute_retail_oracle_fingerprint(cfg.sandbox_config_dir)
    ws_fp = compute_retail_oracle_fingerprint(cfg.sandbox_config_dir, weather_sync=True)
    assert is_retail_oracle_stale(ws_fp, base_fp) is False
    assert is_retail_oracle_stale({**base_fp, "version": 1}, base_fp) is True

    r_bid = db.create_build(engine_kind="retail", label="retail-1.2.0416")
    v_bid = db.create_build(engine_kind="viblivion", label="release-v0.0.3", branch="v0.0.3")
    r_run = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    v_run = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name="s_look_around")

    arr1 = np.zeros((16, 16, 3), dtype=np.uint8)
    arr2 = np.full((16, 16, 3), 200, dtype=np.uint8)
    sha1, w1, h1 = save_opaque_png(arr1, cfg.artifacts_dir / "f800.png")
    sha2, w2, h2 = save_opaque_png(arr2, cfg.artifacts_dir / "f1200.png")
    for rid in (r_run, v_run):
        db.add_artifact(
            run_id=rid,
            kind="shot_png",
            frame=800,
            rel_path="artifacts/f800.png",
            sha256=sha1,
            width=w1,
            height=h1,
        )
        db.add_artifact(
            run_id=rid,
            kind="shot_png",
            frame=1200,
            rel_path="artifacts/f1200.png",
            sha256=sha2,
            width=w2,
            height=h2,
        )
    from vibqa.runners.retail_oracle import capture_inputs_fingerprint

    db.finish_run(
        r_run,
        status="ok",
        frames_run=1728,
        summary={
            "oracle_fingerprint": ws_fp,
            "weather_sync": True,
            "capture_inputs": capture_inputs_fingerprint(cfg, "s_look_around"),
        },
    )
    db.finish_run(v_run, status="ok", frames_run=1728, summary={"weather_sync": True})

    cmps = client.get("/api/comparisons").json()["comparisons"]
    assert len(cmps) == 1
    assert cmps[0]["retail_oracle_stale"] is False
    assert cmps[0]["thumb_sha"] == sha2
    assert cmps[0]["viblivion_run"]["weather_sync"] is True

    scs = client.get("/api/scenarios?q=s_look_around").json()["scenarios"]
    assert scs[0]["retail_oracle_stale"] is False

    # Job options: weather_sync, force_high_va, guard_heap, gpu_profile
    j_ok = client.post(
        "/api/jobs",
        json={
            "kind": "scenario_ab_test",
            "payload": {
                "scenario": "s_look_around",
                "weather_sync": True,
                "force_high_va": True,
                "guard_heap": 1,
                "gpu_profile": "amd_d32fs8",
            },
        },
    )
    assert j_ok.status_code == 200
    saved_payload = client.get("/api/jobs").json()["jobs"][0]["payload"]
    assert saved_payload["weather_sync"] is True
    assert saved_payload["force_high_va"] is True
    assert saved_payload["guard_heap"] == 1
    assert saved_payload["gpu_profile"] == "amd_d32fs8"

    assert (
        client.post(
            "/api/jobs",
            json={"kind": "viblivion_run", "payload": {"scenario": "s_look_around", "guard_heap": 9}},
        ).status_code
        == 422
    )
    assert (
        client.post(
            "/api/jobs",
            json={"kind": "viblivion_run", "payload": {"scenario": "s_look_around", "gpu_profile": "bogus"}},
        ).status_code
        == 422
    )

    # POST /api/builds/register with minimal synthetic x64 PE stub
    pe_dir = tmp_path / "local_vib"
    pe_dir.mkdir()
    pe_exe = pe_dir / "Oblivion64.exe"
    dos = bytearray(0x80)
    dos[0:2] = b"MZ"
    struct.pack_into("<I", dos, 0x3C, 0x80)
    pe_hdr = b"PE\x00\x00" + struct.pack("<HHIIIHH", 0x8664, 0, 0, 0, 0, 0xF0, 0x22)
    opt_hdr = struct.pack("<H", 0x20B) + bytes(0xEE)
    pe_exe.write_bytes(bytes(dos) + pe_hdr + opt_hdr)
    (pe_dir / "SDL2.dll").write_bytes(b"MZ")

    reg_missing = client.post("/api/builds/register", json={"exe_path": str(pe_dir / "missing.exe")})
    assert reg_missing.status_code == 404

    reg_ok = client.post(
        "/api/builds/register", json={"exe_path": str(pe_exe), "label": "my-local-x64"}
    )
    assert reg_ok.status_code == 200
    assert reg_ok.json()["label"] == "my-local-x64"

    # Config portability without config.toml
    clean_ws = tmp_path / "fresh_ws"
    clean_ws.mkdir()
    (clean_ws / "config.example.toml").write_text(
        'artifacts_root = "Z:\\\\NonExistent"\n', encoding="utf-8"
    )
    monkeypatch.setattr(cfg_mod, "DEFAULT_REPO_ROOT", clean_ws)
    monkeypatch.delenv("VIBQA_CONFIG", raising=False)
    monkeypatch.setenv("VIBQA_HOME", str(clean_ws / "home"))
    monkeypatch.chdir(clean_ws)
    loaded = load_config()
    assert loaded.artifacts_root == (clean_ws / "home").resolve()
    out_cfg = clean_ws / "config.toml"
    write_default_config(out_cfg)
    assert out_cfg.is_file()


def test_weather_sync_mismatch_enforced_with_override(tmp_path: Path) -> None:
    import pytest

    from vibqa.compare.orchestrator import WeatherSyncMismatchError, compare_runs
    from vibqa.runners.viblivion_runner import run_viblivion_scenario

    cfg = _make_test_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)
    db = app.state.db

    rb = db.create_build(engine_kind="retail", label="retail-1.2.0416")
    vb = db.create_build(engine_kind="viblivion", label="vib-test")

    r_run = db.create_run(
        build_id=rb,
        engine_kind="retail",
        scenario_name="s_look_around",
        artifact_dir=str(cfg.golden_dir / "s_look_around"),
    )
    db.finish_run(r_run, status="ok", frames_run=1000, summary={"weather_sync": True})

    v_run = db.create_run(
        build_id=vb,
        engine_kind="viblivion",
        scenario_name="s_look_around",
        artifact_dir=str(cfg.artifacts_dir / "vib_mismatch"),
    )
    db.finish_run(v_run, status="ok", frames_run=1000, summary={"weather_sync": False})

    # list_comparisons must not synthesize a weather_sync-mismatched pair
    cmps_resp = client.get("/api/comparisons?scenario=s_look_around").json()["comparisons"]
    assert not any(
        c["retail_run_id"] == r_run and c["viblivion_run_id"] == v_run for c in cmps_resp
    )

    # Comparator enforces matching weather_sync by default
    with pytest.raises(WeatherSyncMismatchError):
        compare_runs(cfg, db, r_run, v_run, persist_observations=False)

    # Explicit override allows comparing mismatched runs
    rep = compare_runs(
        cfg,
        db,
        r_run,
        v_run,
        persist_observations=False,
        allow_weather_sync_mismatch=True,
    )
    assert rep["baseline_run"]["id"] == r_run
    assert rep["candidate_run"]["id"] == v_run

    # Web API returns 422 by default and 200 with allow_weather_sync_mismatch=1
    bad = client.get(f"/api/compare?baseline_run_id={r_run}&candidate_run_id={v_run}")
    assert bad.status_code == 422
    assert "weather_sync mismatch" in bad.json()["detail"]

    ok = client.get(
        f"/api/compare?baseline_run_id={r_run}&candidate_run_id={v_run}&allow_weather_sync_mismatch=1"
    )
    assert ok.status_code == 200

    # Runner enforces matching weather_sync against Retail baseline before launching
    with pytest.raises(WeatherSyncMismatchError):
        run_viblivion_scenario(
            cfg,
            db,
            "s_look_around",
            build_id=vb,
            weather_sync=False,
        )





def test_runs_api_flags_retail_captures_that_cannot_be_goldens(tmp_path: Path) -> None:
    """The Board must not call a Retail capture "not compared" when it can never be a golden (H-44, H-40)."""
    from vibqa.runners.retail_oracle import capture_inputs_fingerprint

    cfg = _make_test_cfg(tmp_path)
    app = create_app(cfg)
    client = TestClient(app)
    db = app.state.db
    b = db.create_build(engine_kind="retail", label="retail")
    good = db.create_run(build_id=b, engine_kind="retail", scenario_name="s_look_around")
    current = capture_inputs_fingerprint(cfg, "s_look_around")
    db.finish_run(good, status="ok", summary={"capture_inputs": current})
    fast = db.create_run(build_id=b, engine_kind="retail", scenario_name="s_look_around")
    inputs = {**current, "frame_ms": 0}
    db.finish_run(fast, status="ok", summary={"capture_inputs": inputs})
    flags = {r["id"]: r.get("golden_current") for r in client.get("/api/runs?limit=10").json()["runs"]}
    assert flags[good] is True and flags[fast] is False

    # A viblivion run not compared yet is paired with the newest *usable* golden, not the newer fast capture.
    vb = db.create_build(engine_kind="viblivion", label="vib")
    vib = db.create_run(build_id=vb, engine_kind="viblivion", scenario_name="s_look_around")
    db.finish_run(vib, status="ok", summary={})
    pend = [c for c in client.get("/api/comparisons?limit=50").json()["comparisons"] if c.get("undiffed")]
    assert [(c["retail_run_id"], c["viblivion_run_id"]) for c in pend] == [(good, vib)]
