"""Tests for audited exemptions, HUD-protection, nuanced visual scoring, and subsystem checks."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from vibqa.compare.exemptions import (
    default_hud_regions,
    load_exemptions_manifest,
    resolve_visual_exemptions,
)
from vibqa.compare.image_diff import compare_images, save_opaque_png
from vibqa.compare.orchestrator import compare_runs
from vibqa.compare.subsystem_diff import (
    compare_renderer_info,
    evaluate_stability_and_rhi,
    parse_harness_audio_and_stats,
)
from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.runners.retail_oracle import build_retail_input_with_saves
from vibqa.scenarios import resolve_save_checkpoints
from vibqa.web.app import create_app


def test_exemption_manifest_and_hud_overlap_protection(tmp_path: Path) -> None:
    manifest = load_exemptions_manifest(DEFAULT_REPO_ROOT / "scenarios" / "exemptions.json")
    ex805 = resolve_visual_exemptions(manifest, "s_look_around", 805, 640, 480, profile="62hz_parity")
    assert len(ex805) == 1
    assert ex805[0]["x"] == 88

    # Proportional scaling to 1280x960 (2x)
    ex2x = resolve_visual_exemptions(manifest, "s_look_around", 805, 1280, 960, profile="62hz_parity")
    assert ex2x[0]["x"] == 176 and ex2x[0]["y"] == 520

    # HUD overlap guard: an exemption over the HUD bar (y=420..460, x=20..80) must be blocked by default
    hud_regs = default_hud_regions(640, 480)
    assert len(hud_regs) == 6
    assert any(r["id"] == "hud_active_effects" for r in hud_regs)
    assert any(r["id"] == "hud_crosshair" for r in hud_regs)

    h, w = 480, 640
    base = np.full((h, w, 3), 90, dtype=np.uint8)
    cand = base.copy()
    cand[260:290, 90:120] = [255, 220, 40]  # flickering candle flame in scene
    cand[431:433, 40:120] = [240, 20, 20]   # 2-px HUD regression
    p_ref = tmp_path / "ref.png"
    p_cand = tmp_path / "cand.png"
    save_opaque_png(base, p_ref)
    save_opaque_png(cand, p_cand)

    illegal_hud_ex = {"id": "illegal_hud", "x": 30, "y": 420, "w": 100, "h": 40}
    res = compare_images(
        p_ref,
        p_cand,
        exempt_regions=[*ex805, illegal_hud_ex],
        hud_regions=default_hud_regions(w, h),
    )
    # Candle masked, illegal HUD mask blocked, so HUD regression is caught cleanly as LOCALIZED_DIFF
    assert any(ex["id"] == "weye_bedside_candle_f00805" for ex in res.applied_exemptions)
    assert not any(
        ex["id"] == "illegal_hud" and not ex["hud_overlap_blocked"] for ex in res.applied_exemptions
    )
    assert res.hud_match_pct < 99.8
    assert res.hud_tile_max_rmse > 18.0
    assert res.comparable_visual_match_pct > 97.0
    assert res.frame_verdict == "LOCALIZED_DIFF"


def test_clean_match_after_candle_exemption_and_shift_timing_drift(tmp_path: Path) -> None:
    h, w = 480, 640
    rng = np.random.default_rng(7)
    base = rng.integers(30, 210, size=(h, w, 3), dtype=np.uint8)
    cand = base.copy()
    # Exempted scene flicker only
    cand[265:295, 92:120] = [255, 250, 180]
    p_ref = tmp_path / "ref.png"
    p_cand = tmp_path / "cand.png"
    save_opaque_png(base, p_ref)
    save_opaque_png(cand, p_cand)

    res_clean = compare_images(
        p_ref,
        p_cand,
        exempt_regions=[{"id": "candle", "x": 88, "y": 260, "w": 40, "h": 48}],
        hud_regions=default_hud_regions(w, h),
    )
    assert res_clean.frame_verdict == "CLEAN_MATCH"
    assert res_clean.comparable_visual_match_pct == 100.0
    assert res_clean.diff_boxes == []

    # Shifted scene by +3 px -> TIMING_DRIFT diagnostic
    shifted = np.roll(base, shift=-3, axis=1)
    p_shift = tmp_path / "shifted.png"
    save_opaque_png(shifted, p_shift)
    res_shift = compare_images(p_ref, p_shift, hud_regions=default_hud_regions(w, h))
    assert res_shift.frame_verdict == "TIMING_DRIFT"
    assert (
        res_shift.shift_compensated_match_pct is not None
        and res_shift.shift_compensated_match_pct > 95.0
    )
    assert res_shift.shift_best_dx == -3


def test_subsystem_diff_and_rhi_zero_failed_no_false_positive(tmp_path: Path) -> None:
    ri_txt = "RenderPath : BSSM_SV_2_A\nHigh dynamic range : yes\nBloom lighting : no\n"
    p_r1 = tmp_path / "r1.txt"
    p_r2 = tmp_path / "r2.txt"
    p_r1.write_text(ri_txt, encoding="utf-8")
    p_r2.write_text(ri_txt, encoding="utf-8")
    ri_cmp = compare_renderer_info(p_r1, p_r2)
    assert ri_cmp["comparable"] is True
    assert ri_cmp["match_pct"] == 100.0

    hlog = tmp_path / "Harness.log"
    hlog.write_text(
        "1.0 in world\n"
        "2.0 audio created 8 loadfail 0 played 10 playfail 0 voices 0 music 2 musicfail 0 backenderr 0\n"
        "2.1 player: run speed 250.00 walk 100.00 magic effectiveness 1.000\n",
        encoding="utf-8",
    )
    au = parse_harness_audio_and_stats(hlog)
    assert au["available"] is True and au["match_pct"] == 100.0
    assert len(au["player_stats"]) == 1

    rhi = tmp_path / "RHI.log"
    rhi.write_text(
        "Vulkan: GPU NVIDIA GeForce RTX 4090, driver 0x1, API 1.4\n"
        "Vulkan: prewarm: 0 manifest entries (0 shipped), 0 pipelines built, 0 failed, 0 unresolved, 0 ms\n",
        encoding="utf-8",
    )
    sr = evaluate_stability_and_rhi(
        {"status": "ok", "exit_code": 0, "premise_ok": True, "host_clean": True},
        {"status": "ok", "exit_code": 0, "premise_ok": True, "host_clean": True},
        rhi,
        None,
    )
    assert sr["hard_gate_ok"] is True and sr["rhi_error_count"] == 0 and sr["match_pct"] == 100.0

    # Positive error in RHI log MUST fail hard gate
    rhi.write_text("Vulkan: prewarm: 1 failed\n", encoding="utf-8")
    sr_bad = evaluate_stability_and_rhi(
        {"status": "ok", "exit_code": 0, "premise_ok": True, "host_clean": True},
        {"status": "ok", "exit_code": 0, "premise_ok": True, "host_clean": True},
        rhi,
        None,
    )
    assert sr_bad["hard_gate_ok"] is False and sr_bad["rhi_error_count"] == 1


def test_save_checkpoint_guardrail_and_retail_injection() -> None:
    sc_bad = {"name": "s_test", "shot_frames": [905], "save_checkpoints": [{"name": "bad", "frame": 900}]}
    with pytest.raises(ValueError, match="overlaps shot"):
        resolve_save_checkpoints(sc_bad)

    cps = resolve_save_checkpoints(
        {"name": "s_look_around", "shot_frames": [805, 1261]},
        config_path=DEFAULT_REPO_ROOT / "scenarios" / "save_checkpoints.json",
    )
    assert [c["name"] for c in cps] == ["qa_start", "qa_end"]

    out_txt, eff_exit, cp_frames, _ = build_retail_input_with_saves(
        "# header\n400 mouse_move -400 400\n1260 mouse_move 150 0\n",
        exit_frame=1728,
        shot_frames=[805, 1689],
        save_checkpoints=cps,
    )
    assert "924 text save qa_start" in out_txt
    assert "text save qa_end" in out_txt
    assert eff_exit > 1728
    # Verify chronological frame order
    frames = [int(line.split()[0]) for line in out_txt.splitlines() if line and not line.startswith("#")]
    assert frames == sorted(frames)
    assert cp_frames["qa_start"] == 900


def test_orchestrator_end_to_end_always_persists_all_tracks_and_hard_gates(tmp_path: Path) -> None:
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
    db = app.state.db
    r_bid = db.create_build(engine_kind="retail", label="retail")
    v_bid = db.create_build(engine_kind="viblivion", label="vib")
    rid = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    vid = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name="s_look_around")

    # Matching shot
    img = np.full((480, 640, 3), 100, dtype=np.uint8)
    for tag, run_id in [("r", rid), ("v", vid)]:
        p = cfg.artifacts_dir / f"{tag}_805.png"
        sha, w, h = save_opaque_png(img, p)
        db.add_artifact(
            run_id=run_id,
            kind="shot_png",
            frame=805,
            rel_path=str(p.relative_to(cfg.artifacts_root)),
            sha256=sha,
            width=w,
            height=h,
        )
        ri = cfg.artifacts_dir / f"{tag}_ri.txt"
        ri.write_text("RenderPath : BSSM_SV_2_A\nHigh dynamic range : yes\n", encoding="utf-8")
        db.add_artifact(
            run_id=run_id,
            kind="renderer_info",
            rel_path=str(ri.relative_to(cfg.artifacts_root)),
            sha256="a" * 64,
        )
        save_dst = cfg.artifacts_dir / f"{tag}_qa_end.ess"
        shutil.copy2(DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess", save_dst)
        db.add_artifact(
            run_id=run_id,
            kind="save_ess",
            frame=1738,
            rel_path=str(save_dst.relative_to(cfg.artifacts_root)),
            sha256="b"*64,
            meta={"checkpoint": "qa_end", "kind": "end"},
        )

    hlog = cfg.artifacts_dir / "Harness.log"
    hlog.write_text(
        "1.0 in world\n2.0 player at -2 -147 -79 (cell -1,-1) heading 358\n"
        "3.0 audio created 4 loadfail 0 played 4 playfail 0 voices 0 music 1 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    db.add_artifact(
        run_id=vid,
        kind="harness_log",
        rel_path=str(hlog.relative_to(cfg.artifacts_root)),
        sha256="c" * 64,
    )

    db.finish_run(rid, status="ok", exit_code=0, frames_run=1800, premise_ok=True, host_clean=True)
    db.finish_run(
        vid,
        status="ok",
        exit_code=0,
        frames_run=2000,
        premise_ok=True,
        host_clean=True,
        summary={"parity_profile": "62hz_parity"},
    )

    rep = compare_runs(cfg, db, rid, vid, persist_observations=True)
    sc = rep["scorecard"]
    assert sc["headline_pct"] == 100.0
    assert sc["verdict_label"] == "CLEAN_MATCH"
    assert sc["hard_gate_failed"] is False
    # Passing save/config/audio/stability observations MUST be persisted!
    layers = {o["metric"].split(".")[0] for o in rep["observations"]}
    assert {"visual", "save", "config", "audio", "stability"} <= layers

    client = TestClient(app)
    cmps = client.get("/api/comparisons?include_observations=true").json()["comparisons"]
    assert len(cmps) == 1
    assert cmps[0]["headline_pct"] == 100.0
    assert cmps[0]["save_count"] == 1


def test_audio_expected_optional_voice_probe_vs_real_loadfail(tmp_path: Path) -> None:
    import json

    # 1. s_render_debug_cmds: PlaySound3D 0017D406 + SpeakSound UIMenuOK -> 2 expected probes, 100% pass
    rd_dir = tmp_path / "render_debug"
    rd_dir.mkdir()
    (rd_dir / "shim.log").write_text("script: text f=5511 PlaySound3D 0017D406\n", encoding="utf-8")
    rd_hlog = rd_dir / "Harness.log"
    rd_hlog.write_text(
        "1.0 in world\n"
        "13.1 con: The NPC will speak the sound now.\n"
        "18.0 audio created 59 loadfail 2 played 101 playfail 0 voices 1 music 2 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    au_rd = parse_harness_audio_and_stats(rd_hlog)
    assert au_rd["error_count"] == 0
    assert au_rd["raw_error_count"] == 2
    assert au_rd["expected_loadfail"] == 2
    assert au_rd["unexpected_loadfail"] == 0
    assert au_rd["match_pct"] == 100.0
    lf_chk = next(c for c in au_rd["checks"] if c["name"] == "audio.loadfail")
    assert lf_chk["passed"] is True
    assert lf_chk["raw_value"] == 2
    assert lf_chk["expected_optional"] == 2

    # Extra loadfail beyond the 2 documented probes MUST fail hard gate
    rd_hlog.write_text(
        "1.0 in world\n"
        "13.1 con: The NPC will speak the sound now.\n"
        "18.0 audio created 59 loadfail 3 played 101 playfail 0 voices 1 music 2 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    au_rd_bad = parse_harness_audio_and_stats(rd_hlog)
    assert au_rd_bad["expected_loadfail"] == 2
    assert au_rd_bad["unexpected_loadfail"] == 1
    assert au_rd_bad["error_count"] == 1
    assert au_rd_bad["match_pct"] == 75.0

    # 2. s_wave2_services_progression_ui: TestDenyiir 0x000281A3 / 000281b2 missing BSA voice -> 1 expected
    w2_dir = tmp_path / "wave2"
    w2_dir.mkdir()
    (w2_dir / "manifest.json").write_text(
        json.dumps({"scenario_name": "s_wave2_services_progression_ui"}), encoding="utf-8"
    )
    w2_hlog = w2_dir / "Harness.log"
    w2_hlog.write_text(
        "1.0 in world\n"
        "80.0 audio created 120 loadfail 1 played 124 playfail 0 voices 6 music 3 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    au_w2 = parse_harness_audio_and_stats(w2_hlog)
    assert au_w2["error_count"] == 0
    assert au_w2["expected_loadfail"] == 1
    assert au_w2["unexpected_loadfail"] == 0
    assert au_w2["match_pct"] == 100.0

    # 3. Broken BSA/sandbox (created=0) MUST NOT excuse loadfail even on s_render_debug_cmds
    broken_dir = tmp_path / "broken_bsa"
    broken_dir.mkdir()
    (broken_dir / "manifest.json").write_text(
        json.dumps({"scenario_name": "s_render_debug_cmds"}), encoding="utf-8"
    )
    broken_hlog = broken_dir / "Harness.log"
    broken_hlog.write_text(
        "1.0 in world\n"
        "10.0 audio created 0 loadfail 46 played 0 playfail 0 voices 0 music 2 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    au_broken = parse_harness_audio_and_stats(broken_hlog)
    assert au_broken["expected_loadfail"] == 0
    assert au_broken["unexpected_loadfail"] == 46
    assert au_broken["error_count"] == 46
    assert au_broken["match_pct"] == 75.0

    # 4. Strict gates (playfail, musicfail, backenderr) remain strict 0 hard gates
    w2_hlog.write_text(
        "1.0 in world\n"
        "80.0 audio created 120 loadfail 1 played 124 playfail 1 voices 6 music 3 musicfail 1 backenderr 1\n",
        encoding="utf-8",
    )
    au_strict = parse_harness_audio_and_stats(w2_hlog)
    assert au_strict["expected_loadfail"] == 1
    assert au_strict["unexpected_loadfail"] == 0
    assert au_strict["error_count"] == 3
    assert au_strict["match_pct"] == 25.0
    for strict_name in ("audio.playfail", "audio.musicfail", "audio.backenderr"):
        assert next(c for c in au_strict["checks"] if c["name"] == strict_name)["passed"] is False

    # 5. Unexplained loadfail on a normal scenario MUST fail hard gate
    plain_hlog = tmp_path / "plain.Harness.log"
    plain_hlog.write_text(
        "1.0 in world\n"
        "10.0 audio created 50 loadfail 1 played 50 playfail 0 voices 2 music 1 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    au_plain = parse_harness_audio_and_stats(plain_hlog)
    assert au_plain["expected_loadfail"] == 0
    assert au_plain["unexpected_loadfail"] == 1
    assert au_plain["error_count"] == 1
    assert au_plain["match_pct"] == 75.0
