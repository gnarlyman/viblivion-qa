"""Tests for audited exemptions, HUD-protection, nuanced visual scoring, and subsystem checks."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from vibqa.compare.exemptions import (
    default_hud_regions,
    load_exemptions_manifest,
    resolve_visual_exemptions,
)
from vibqa.compare.hud_template import load_hud_template
from vibqa.compare.image_diff import compare_images, save_opaque_png
from vibqa.compare.orchestrator import (
    COMPARE_REPORT_CACHE_VERSION,
    _load_run_state,
    compare_runs,
)
from vibqa.compare.subsystem_diff import (
    compare_renderer_info,
    evaluate_stability_and_rhi,
    parse_harness_audio_and_stats,
)
from vibqa.config import DEFAULT_REPO_ROOT, AppConfig
from vibqa.runners.retail_oracle import build_retail_input_with_saves
from vibqa.scenarios import load_scenario_index, resolve_save_checkpoints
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


def test_shim_profile_exemptions_and_hud_subpixel_removed() -> None:
    manifest = load_exemptions_manifest(DEFAULT_REPO_ROOT / "scenarios" / "exemptions.json")
    excl_ids = {item["id"] for item in manifest["structural_exclusions"]}
    assert "hud_subpixel_y_edge" not in excl_ids
    assert manifest["visual_regions"]
    for region in manifest["visual_regions"]:
        assert "shim_60hz" in region["applies_profiles"]

    ex_shim60 = resolve_visual_exemptions(
        manifest, "s_look_around", 805, 640, 480, profile="shim_60hz"
    )
    assert len(ex_shim60) == 1
    assert ex_shim60[0]["id"] == "weye_bedside_candle_f00805"

    # shim_*hz profiles also match regions targeting 60hz_parity or shim_60hz
    synthetic = {
        "visual_regions": [
            {
                "id": "only_60hz",
                "scenario": "s_test",
                "frame": 100,
                "rect": {"x": 10, "y": 10, "w": 20, "h": 20},
                "applies_profiles": ["60hz_parity"],
            },
            {
                "id": "only_unlocked",
                "scenario": "s_test",
                "frame": 100,
                "rect": {"x": 40, "y": 40, "w": 20, "h": 20},
                "applies_profiles": ["unlocked"],
            },
        ]
    }
    matched = resolve_visual_exemptions(synthetic, "s_test", 100, 640, 480, profile="shim_120hz")
    assert [m["id"] for m in matched] == ["only_60hz"]


def test_harness_console_errors_and_player_stats_count(tmp_path: Path) -> None:
    missing = parse_harness_audio_and_stats(tmp_path / "does_not_exist.log")
    assert missing["console_errors"] == []
    assert missing["player_stats_count"] == 0

    # Early return (no audio counters) still exposes console_errors and player_stats_count
    no_audio = tmp_path / "no_audio.Harness.log"
    no_audio.write_text(
        "1.0 in world\n"
        "2.0 player: run speed 250.00 walk 100.00 magic effectiveness 1.000\n"
        "3.0 con: Game Saved\n"
        "4.0 con: The NPC will speak the sound now.\n"
        "5.0 con: Missing parameter Integer.\n"
        "6.0 con: Compiled script not saved!\n"
        "7.0 con: You cannot save right now.\n"
        "8.0 con: Bye.\n",
        encoding="utf-8",
    )
    res_no_audio = parse_harness_audio_and_stats(no_audio)
    assert res_no_audio["available"] is False
    assert res_no_audio["player_stats_count"] == 1
    assert len(res_no_audio["console_errors"]) == 4

    # Full audio return: late critical console error after >50 benign lines + continuation line
    benign = "\n".join(f"{10 + i}.0 con: info line {i}" for i in range(55))
    with_audio = tmp_path / "with_audio.Harness.log"
    with_audio.write_text(
        f"{benign}\n"
        "90.0 con: Invalid actor 'bad' for parameter Target.\n"
        "Compiled script not saved!\n"
        "95.0 con: You cannot save right now.\n"
        "99.0 audio created 10 loadfail 0 played 10 playfail 0 voices 0 music 1 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    res_audio = parse_harness_audio_and_stats(with_audio)
    assert res_audio["available"] is True
    assert res_audio["match_pct"] == 100.0
    assert res_audio["error_count"] == 0
    assert res_audio["player_stats_count"] == 0
    assert len(res_audio["console_errors"]) == 2
    assert any("Compiled script not saved" in e for e in res_audio["console_errors"])
    assert any("You cannot save right now" in e for e in res_audio["console_errors"])


def test_orchestrator_forwards_scenario_name_and_aggregates_worker1_defensively(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import vibqa.compare.orchestrator as orch_mod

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
    sc_name = "s_wave2_services_progression_ui"
    rid = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name=sc_name)
    vid = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name=sc_name)

    for tag, run_id in [("r", rid), ("v", vid)]:
        save_dst = cfg.artifacts_dir / f"{tag}_qa_end.ess"
        shutil.copy2(DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess", save_dst)
        db.add_artifact(
            run_id=run_id,
            kind="save_ess",
            frame=1000,
            rel_path=str(save_dst.relative_to(cfg.artifacts_root)),
            sha256="b" * 64,
            meta={"checkpoint": "qa_end", "kind": "end"},
        )

    # No sibling manifest.json next to Harness.log: scenario_name must be forwarded from compare_runs!
    hlog = cfg.artifacts_dir / "Harness.log"
    hlog.write_text(
        "1.0 in world\n"
        "80.0 audio created 120 loadfail 1 played 124 playfail 0 voices 6 music 3 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    db.add_artifact(
        run_id=vid,
        kind="harness_log",
        rel_path=str(hlog.relative_to(cfg.artifacts_root)),
        sha256="c" * 64,
    )
    db.finish_run(rid, status="ok", exit_code=0, frames_run=1000, premise_ok=True, host_clean=True)
    db.finish_run(vid, status="ok", exit_code=0, frames_run=1000, premise_ok=True, host_clean=True)

    # 1. Mocked minimal ess_diff dict without optional Worker 1 keys must not crash
    def _minimal_ess(*_args: object, **_kwargs: object) -> dict[str, object]:
        return {
            "checkpoint": "qa_end",
            "comparable": True,
            "save_match_pct": 100.0,
            "discrete_failures": 0,
            "core_checks": [],
            "globals_summary": {"matched": 1, "total": 1, "diffs": []},
            "records_summary": {"matched": 1, "total": 1},
        }

    monkeypatch.setattr(orch_mod, "compare_ess_files", _minimal_ess)
    rep_min = compare_runs(cfg, db, rid, vid, persist_observations=False)
    assert rep_min["subsystem_checks"]["audio_and_stats"]["expected_loadfail"] == 1
    assert rep_min["subsystem_checks"]["audio_and_stats"]["match_pct"] == 100.0
    assert rep_min["scorecard"]["hard_gate_failed"] is False
    assert rep_min["console_errors"] == []
    assert rep_min["environment_drift"]["weather_mismatch"] is False
    assert rep_min["environment_drift"]["skill_usage_diff_count"] == 0

    # 2. Full Worker 1 keys + console error emit diagnostic observations & populate summaries
    hlog.write_text(
        "1.0 in world\n"
        "50.0 con: Bye.\n"
        "80.0 audio created 120 loadfail 1 played 124 playfail 0 voices 6 music 3 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )

    def _full_ess(*_args: object, **_kwargs: object) -> dict[str, object]:
        return {
            **_minimal_ess(),
            "environment_drift": {
                "weather_mismatch": True,
                "ref_weather": "0x00038EEE",
                "cand_weather": "0x00038EEF",
                "game_hour_delta": 1.25,
                "game_ticks_delta_ms": 2500,
            },
            "skill_usage_diffs": [{"skill": "Blade", "ref": 1.0, "cand": 2.0}],
            "skill_level_diffs": [{"skill": "Blade", "ref": 30, "cand": 31}],
            "created_form_diffs": [{"form_id": "0xFF000100", "reason": "extra"}],
        }

    monkeypatch.setattr(orch_mod, "compare_ess_files", _full_ess)
    rep_full = compare_runs(cfg, db, rid, vid, persist_observations=False)
    assert rep_full["console_errors"] == ["50.0s: Bye."]
    env = rep_full["environment_drift"]
    assert env["weather_mismatch"] is True
    assert env["game_hour_delta"] == 1.25
    assert env["game_ticks_delta_ms"] == 2500
    assert env["skill_usage_diff_count"] == 1
    assert env["skill_level_diff_count"] == 1
    assert env["created_form_diff_count"] == 1
    obs_metrics = {o["metric"] for o in rep_full["observations"]}
    assert {
        "save.environment_drift@qa_end",
        "save.skill_usage_diffs@qa_end",
        "save.skill_level_diffs@qa_end",
        "save.created_form_diffs@qa_end",
        "audio.console_errors@global",
    } <= obs_metrics


def _make_orchestrator_cfg(tmp_path: Path) -> tuple[AppConfig, object]:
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
    return cfg, app.state.db


def test_load_run_state_prioritizes_shim_state_jsonl_and_falls_back(tmp_path: Path) -> None:
    assert COMPARE_REPORT_CACHE_VERSION == 10
    cfg, db = _make_orchestrator_cfg(tmp_path)

    r_bid = db.create_build(engine_kind="retail", label="retail")
    v_bid = db.create_build(engine_kind="viblivion", label="vib")
    rid = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    vid = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name="s_look_around")

    # Populate Retail state.log (mode=1 at frame 10 -> world_frame 0)
    r_state = cfg.artifacts_dir / "retail_state.log"
    r_state.parent.mkdir(parents=True, exist_ok=True)
    r_state.write_text(
        "ST frame=10 mode=1 cellid=00024E95 cflags=0 "
        "f24=00000000 f28=00000000 f2c=42C80000 f30=43480000 f34=C2480000\n",
        encoding="utf-8",
    )
    db.add_artifact(
        run_id=rid,
        kind="state_log",
        rel_path=str(r_state.relative_to(cfg.artifacts_root)),
        sha256="1" * 64,
    )

    # Populate ALL candidate telemetry sources (intentional reverse registration order)
    hlog = cfg.artifacts_dir / "vib_Harness.log"
    hlog.write_text(
        "1.0 in world\n1.0 player at 999.0 999.0 999.0 (cell 0,0) heading 90\n",
        encoding="utf-8",
    )
    s_log = cfg.artifacts_dir / "vib_state.log"
    s_log.write_text(
        "ST frame=10 mode=1 cellid=00000001 cflags=0 "
        "f24=00000000 f28=00000000 f2c=00000000 f30=00000000 f34=00000000\n",
        encoding="utf-8",
    )
    s_jsonl = cfg.artifacts_dir / "state.jsonl"
    s_jsonl.write_text(
        json.dumps(
            {
                "frame": 10,
                "world_frame": 0,
                "mode": 1,
                "cell_id": "00000002",
                "pos": [500.0, 500.0, 500.0],
                "rot": [0.0, 0.0],
            }
        )
        + "\n",
        encoding="utf-8",
    )
    shim_jsonl = cfg.artifacts_dir / "shim_state.jsonl"
    shim_jsonl.write_text(
        json.dumps(
            {
                "frame": 10,
                "world_frame": 0,
                "mode": 1,
                "cell_id": "00024E95",
                "pos": [100.0, 200.0, -50.0],
                "rot": [0.0, 0.0],
                "hp": 120.0,
            }
        )
        + "\n",
        encoding="utf-8",
    )

    for kind, p in (
        ("harness_log", hlog),
        ("state_log", s_log),
        ("state_jsonl", s_jsonl),
        ("shim_state_jsonl", shim_jsonl),
    ):
        db.add_artifact(
            run_id=vid,
            kind=kind,
            rel_path=str(p.relative_to(cfg.artifacts_root)),
            sha256="2" * 64,
        )

    db.finish_run(rid, status="ok", exit_code=0, frames_run=10, premise_ok=True, host_clean=True)
    db.finish_run(vid, status="ok", exit_code=0, frames_run=10, premise_ok=True, host_clean=True)

    loaded = _load_run_state(cfg, db.get_run(vid))
    assert len(loaded) == 1
    assert loaded[0].extra["source"] == "shim_state_jsonl"
    assert loaded[0].cell_id == "00024E95"
    assert loaded[0].pos == (100.0, 200.0, -50.0)
    assert loaded[0].hp == 120.0

    rep = compare_runs(cfg, db, rid, vid, persist_observations=False)
    assert rep["state_comparison"]["comparable"] is True
    assert rep["state_comparison"]["cand_source"] == "shim_state_jsonl"
    assert rep["scorecard"]["tracks"]["state_memory"]["track_pct"] == 100.0

    # Empty/corrupt shim_state_jsonl falls back cleanly to state_jsonl
    shim_jsonl.write_text("{not valid json}\n", encoding="utf-8")
    fallback = _load_run_state(cfg, db.get_run(vid))
    assert len(fallback) == 1
    assert fallback[0].cell_id == "00000002"
    assert fallback[0].pos == (500.0, 500.0, 500.0)


def _boot_only_state_runs(cfg: AppConfig, db: Any, scenario_name: str) -> tuple[int, int]:
    """Retail and viblivion runs that stay on the main menu, with the boot rows of R#5577 / V#5644."""
    r_bid = db.create_build(engine_kind="retail", label=f"retail-{scenario_name}")
    v_bid = db.create_build(engine_kind="viblivion", label=f"vib-{scenario_name}")
    rid = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name=scenario_name)
    vid = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name=scenario_name)
    cfg.artifacts_dir.mkdir(parents=True, exist_ok=True)
    r_state = cfg.artifacts_dir / f"{scenario_name}_state.log"
    r_lines = []
    for fr in range(1, 40):
        mode = {1: 3, 2: 5}.get(fr, 2)
        r_lines.append(
            f"ST frame={fr} mode={mode} cellid=00000000 cflags=0 "
            "f24=0 f28=0 f2c=45000000 f30=45000000 f34=43000000"
        )
    r_state.write_text("\n".join(r_lines) + "\n", encoding="utf-8")
    c_state = cfg.artifacts_dir / f"{scenario_name}_shim_state.jsonl"
    c_rows = []
    for fr in range(0, 40):
        mode = {10: 1, 11: 1, 12: 3, 13: 5}.get(fr, 2)
        pos = [0.0, 0.0, 0.0] if fr < 10 else [2048.0, 2048.0, 128.0]
        c_rows.append(
            json.dumps(
                {"frame": fr, "world_frame": fr, "mode": mode, "cell_id": "0x00000000",
                 "cflags": 0, "pos": pos, "rot": [0.0, 0.0]}
            )
        )
    c_state.write_text("\n".join(c_rows) + "\n", encoding="utf-8")
    db.add_artifact(
        run_id=rid, kind="state_log", rel_path=str(r_state.relative_to(cfg.artifacts_root)),
        sha256="3" * 64,
    )
    db.add_artifact(
        run_id=vid, kind="shim_state_jsonl",
        rel_path=str(c_state.relative_to(cfg.artifacts_root)), sha256="4" * 64,
    )
    for run_id in (rid, vid):
        db.finish_run(
            run_id, status="ok", exit_code=0, frames_run=40, world_entered_frame=None,
            premise_ok=True, host_clean=True,
        )
    return rid, vid


def test_main_menu_only_scenario_has_no_state_track(tmp_path: Path) -> None:
    """H-153: boot-frame player defaults on a main-menu-only scenario are not game state."""
    cfg, db = _make_orchestrator_cfg(tmp_path)
    entry = next(e for e in load_scenario_index(cfg.scenarios_dir) if e["name"] == "s_startup_main_menu")
    assert entry.get("main_menu_only") is True

    rid, vid = _boot_only_state_runs(cfg, db, "s_startup_main_menu")
    rep = compare_runs(cfg, db, rid, vid, persist_observations=False)
    assert rep["state_comparison"]["comparable"] is False
    assert rep["state_comparison"]["reason"] == "neither_run_reached_world"
    sm = rep["scorecard"]["tracks"]["state_memory"]
    assert sm["pct"] is None and sm["discrete_failures"] == 0
    assert not any("game-state" in r for r in rep["scorecard"]["hard_gate_reasons"])

    # The same boot rows on a scenario that is not main-menu-only are still compared.
    rid2, vid2 = _boot_only_state_runs(cfg, db, "s_look_around")
    rep2 = compare_runs(cfg, db, rid2, vid2, persist_observations=False)
    assert rep2["state_comparison"]["comparable"] is True
    assert rep2["scorecard"]["tracks"]["state_memory"]["discrete_failures"] == 1


def test_orchestrator_visual_region_scores_and_hud_pixel_gate_tracking(tmp_path: Path) -> None:
    cfg, db = _make_orchestrator_cfg(tmp_path)
    r_bid = db.create_build(engine_kind="retail", label="retail")
    v_bid = db.create_build(engine_kind="viblivion", label="vib")
    rid = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    vid = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name="s_look_around")

    # Retail shot showing the shipped opaque-HUD template over a flat world (H-77).
    tmpl = load_hud_template(640, 480)
    assert tmpl is not None
    base_img = np.full((480, 640, 3), 100, dtype=np.uint8)
    base_img[tmpl.mask] = tmpl.rgb[tmpl.mask]
    compass = np.zeros((480, 640), dtype=bool)
    compass[423:465, 240:350] = True
    # Shot 805: clean match (HUD max diff 0 <= 4 -> gate passes)
    # Shot 810: 6-level diff on the opaque compass frame -> gate fails
    cand_fail_hud = base_img.copy()
    frame_px = compass & tmpl.mask
    red = cand_fail_hud[..., 0]
    red[frame_px] = np.where(red[frame_px] > 128, red[frame_px] - 6, red[frame_px] + 6)
    # Shot 815: world seen through the compass rectangle differs -> not a HUD diff, gate passes
    cand_world = base_img.copy()
    cand_world[compass & ~tmpl.mask] = 160
    # Shot 820: size mismatch -> hud_pixel_gate_passed is None (not counted in checked shots)
    small_img = np.full((64, 64, 3), 100, dtype=np.uint8)

    shots_spec = [
        (805, base_img, base_img),
        (810, base_img, cand_fail_hud),
        (815, base_img, cand_world),
        (820, base_img, small_img),
    ]
    for fr, r_arr, c_arr in shots_spec:
        for run_id, arr, tag in ((rid, r_arr, "r"), (vid, c_arr, "v")):
            p = cfg.artifacts_dir / f"{tag}_{fr}.png"
            sha, w, h = save_opaque_png(arr, p)
            db.add_artifact(
                run_id=run_id,
                kind="shot_png",
                frame=fr,
                rel_path=str(p.relative_to(cfg.artifacts_root)),
                sha256=sha,
                width=w,
                height=h,
            )

    db.finish_run(rid, status="ok", exit_code=0, frames_run=900, premise_ok=True, host_clean=True)
    db.finish_run(vid, status="ok", exit_code=0, frames_run=900, premise_ok=True, host_clean=True)

    rep = compare_runs(cfg, db, rid, vid, persist_observations=False)
    vis_track = rep["scorecard"]["tracks"]["visual"]
    assert vis_track["shots"] == 4
    assert vis_track["hud_pixel_gate_checked_shots"] == 3
    assert vis_track["hud_pixel_gate_failed_shots"] == 1

    obs_by_rk = {o["region_key"]: o for o in rep["observations"] if o["layer"] == "visual"}
    assert obs_by_rk["f805"]["detail"]["hud_pixel_gate_passed"] is True
    assert set(obs_by_rk["f805"]["detail"]["region_scores"]) == {
        "hud",
        "sky",
        "static_world",
        "dynamic",
    }
    assert obs_by_rk["f810"]["detail"]["hud_pixel_gate_passed"] is False
    assert obs_by_rk["f810"]["detail"]["region_scores"]["hud"]["max_abs_diff"] == 6
    assert obs_by_rk["f810"]["detail"]["hud_gate_mode"] == "template"
    assert obs_by_rk["f815"]["detail"]["hud_pixel_gate_passed"] is True
    assert obs_by_rk["f815"]["detail"]["hud_gate_max_abs_diff"] == 0
    assert obs_by_rk["f820"]["detail"]["hud_pixel_gate_passed"] is None
    assert obs_by_rk["f820"]["detail"]["region_scores"] == {}

    shots_by_f = {s["frame"]: s for s in rep["shots"]}
    assert shots_by_f[805]["metrics"]["hud_pixel_gate_passed"] is True
    assert shots_by_f[810]["metrics"]["hud_pixel_gate_passed"] is False
    assert shots_by_f[820]["metrics"]["hud_pixel_gate_passed"] is None


def test_orchestrator_aggregates_deep_ess_diffs_without_false_hard_gate(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    import vibqa.compare.orchestrator as orch_mod

    cfg, db = _make_orchestrator_cfg(tmp_path)
    r_bid = db.create_build(engine_kind="retail", label="retail")
    v_bid = db.create_build(engine_kind="viblivion", label="vib")
    rid = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    vid = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name="s_look_around")

    for tag, run_id in (("r", rid), ("v", vid)):
        for cp, fr in (("qa_start", 900), ("qa_end", 1738)):
            save_dst = cfg.artifacts_dir / f"{tag}_{cp}.ess"
            save_dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(DEFAULT_REPO_ROOT / "sandbox_config" / "Saves" / "weye.ess", save_dst)
            db.add_artifact(
                run_id=run_id,
                kind="save_ess",
                frame=fr,
                rel_path=str(save_dst.relative_to(cfg.artifacts_root)),
                sha256="b" * 64,
                meta={"checkpoint": cp, "kind": "end"},
            )

    db.finish_run(rid, status="ok", exit_code=0, frames_run=1800, premise_ok=True, host_clean=True)
    db.finish_run(vid, status="ok", exit_code=0, frames_run=1800, premise_ok=True, host_clean=True)

    def _fake_ess(_r: Path, _c: Path, *, checkpoint: str = "qa_end", **_kw: object) -> dict[str, object]:
        if checkpoint == "qa_start":
            return {
                "checkpoint": "qa_start",
                "comparable": True,
                "save_match_pct": 99.5,
                "discrete_failures": 0,
                "core_checks": [],
                "globals_summary": {"matched": 1, "total": 1, "diffs": []},
                "records_summary": {"matched": 1, "total": 1},
                "attribute_bonus_diffs": [
                    {"level_index": 0, "attribute": "Strength", "ref_count": 5, "cand_count": 4}
                ],
                "active_effect_diffs": [],
                "world_record_payload_diffs": [
                    {"form_id": f"0x0001{i:04X}", "rec_type": "REFR", "reasons": ["scale_mismatch"]}
                    for i in range(30)
                ],
            }
        return {
            "checkpoint": "qa_end",
            "comparable": True,
            "save_match_pct": 99.0,
            "discrete_failures": 0,
            "core_checks": [],
            "globals_summary": {"matched": 1, "total": 1, "diffs": []},
            "records_summary": {"matched": 1, "total": 1},
            "attribute_bonus_diffs": [],
            "active_effect_diffs": [
                {"spell_id": "0x00012345", "effect_index": 0, "reason": "missing_in_cand"},
                {"spell_id": "0x00012346", "effect_index": 0, "reason": "duration(10.0!=5.0)"},
            ],
            "world_record_payload_diffs": [
                {"form_id": f"0x0002{i:04X}", "rec_type": "ACHR", "reasons": ["package_mismatch"]}
                for i in range(25)
            ],
        }

    monkeypatch.setattr(orch_mod, "compare_ess_files", _fake_ess)
    rep = compare_runs(cfg, db, rid, vid, persist_observations=False)

    assert rep["scorecard"]["hard_gate_failed"] is False
    env = rep["environment_drift"]
    assert env["attribute_bonus_diff_count"] == 1
    assert env["active_effect_diff_count"] == 2
    assert env["world_record_payload_diff_count"] == 55
    assert len(env["attribute_bonus_diffs"]) == 1
    assert env["attribute_bonus_diffs"][0]["checkpoint"] == "qa_start"
    assert len(env["active_effect_diffs"]) == 2
    assert env["active_effect_diffs"][0]["checkpoint"] == "qa_end"
    assert len(env["world_record_payload_diffs"]) == 50  # capped sample list [:50]

    obs_metrics = {o["metric"] for o in rep["observations"]}
    assert "save.attribute_bonus_diffs@qa_start" in obs_metrics
    assert "save.active_effect_diffs@qa_end" in obs_metrics
    assert "save.attribute_bonus_diffs@qa_end" not in obs_metrics
    assert "save.active_effect_diffs@qa_start" not in obs_metrics
    assert not any(m.startswith("save.world_record_payload_diffs") for m in obs_metrics)


def test_orchestrator_cross_run_harness_log_player_stats_and_console_assertions(
    tmp_path: Path,
) -> None:
    cfg, db = _make_orchestrator_cfg(tmp_path)
    v_bid = db.create_build(engine_kind="viblivion", label="vib")
    r_bid = db.create_build(engine_kind="retail", label="retail")

    retail_id = db.create_run(build_id=r_bid, engine_kind="retail", scenario_name="s_look_around")
    base_vib_id = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name="s_look_around")
    cand_vib_id = db.create_run(build_id=v_bid, engine_kind="viblivion", scenario_name="s_look_around")

    for run_id, tag in ((retail_id, "r"), (base_vib_id, "b"), (cand_vib_id, "c")):
        ri = cfg.artifacts_dir / f"{tag}_RendererInfo.txt"
        ri.parent.mkdir(parents=True, exist_ok=True)
        ri.write_text("RenderPath : BSSM_SV_2_A\nHigh dynamic range : yes\n", encoding="utf-8")
        db.add_artifact(
            run_id=run_id,
            kind="renderer_info",
            rel_path=str(ri.relative_to(cfg.artifacts_root)),
            sha256="a" * 64,
        )

    base_hlog = cfg.artifacts_dir / "base_Harness.log"
    base_hlog.write_text(
        "1.0 in world\n"
        "2.0 con: God Mode enabled.\n"
        "2.1 con: GetRandomPercent >> 11.00\n"
        "2.2 con: GetAV >> 100.00\n"
        "2.5 player: run speed 250.00 walk 100.00 magic effectiveness 1.000\n"
        "3.0 audio created 4 loadfail 0 played 4 playfail 0 voices 0 music 1 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    cand_hlog = cfg.artifacts_dir / "cand_Harness.log"
    cand_hlog.write_text(
        "900.0 in world\n"
        "901.0 con: God Mode enabled.\n"
        "901.1 con: GetRandomPercent >> 87.00\n"
        "901.2 con: GetAV >> 100.00\n"
        "901.5 player: run speed 250.00 walk 100.00 magic effectiveness 1.000\n"
        "902.0 audio created 4 loadfail 0 played 4 playfail 0 voices 0 music 1 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    db.add_artifact(
        run_id=base_vib_id,
        kind="harness_log",
        rel_path=str(base_hlog.relative_to(cfg.artifacts_root)),
        sha256="b" * 64,
    )
    db.add_artifact(
        run_id=cand_vib_id,
        kind="harness_log",
        rel_path=str(cand_hlog.relative_to(cfg.artifacts_root)),
        sha256="c" * 64,
    )

    for run_id in (retail_id, base_vib_id, cand_vib_id):
        db.finish_run(run_id, status="ok", exit_code=0, frames_run=1000, premise_ok=True, host_clean=True)

    # 1. Retail vs Viblivion (only candidate has Harness.log) -> both diffs None, no audio_config penalty
    rep_retail = compare_runs(cfg, db, retail_id, cand_vib_id, persist_observations=False)
    assert rep_retail["subsystem_checks"]["player_stats_diff"] is None
    assert rep_retail["subsystem_checks"]["console_assertions_diff"] is None
    assert rep_retail["scorecard"]["tracks"]["audio_config"]["pct"] == 100.0
    assert rep_retail["scorecard"]["hard_gate_failed"] is False

    # 2. Viblivion vs Viblivion (both have Harness.log, matching assertions & stats)
    rep_match = compare_runs(cfg, db, base_vib_id, cand_vib_id, persist_observations=False)
    ps_ok = rep_match["subsystem_checks"]["player_stats_diff"]
    ca_ok = rep_match["subsystem_checks"]["console_assertions_diff"]
    assert ps_ok is not None and ps_ok["comparable"] is True and ps_ok["match"] is True
    assert ca_ok is not None and ca_ok["comparable"] is True and ca_ok["match"] is True
    assert ca_ok["matched_count"] == 2
    assert rep_match["scorecard"]["tracks"]["audio_config"]["pct"] == 100.0
    assert rep_match["scorecard"]["hard_gate_failed"] is False

    # 3. Candidate Harness.log diverges on walk_speed + GetAV -> diffs surfaced cleanly
    cand_hlog.write_text(
        "900.0 in world\n"
        "901.0 con: God Mode enabled.\n"
        "901.2 con: GetAV >> 85.00\n"
        "901.5 player: run speed 250.00 walk 125.00 magic effectiveness 1.000\n"
        "902.0 audio created 4 loadfail 0 played 4 playfail 0 voices 0 music 1 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    rep_div = compare_runs(cfg, db, base_vib_id, cand_vib_id, persist_observations=False)
    ps_bad = rep_div["subsystem_checks"]["player_stats_diff"]
    ca_bad = rep_div["subsystem_checks"]["console_assertions_diff"]
    assert ps_bad is not None and ps_bad["match"] is False
    assert [d["field"] for d in ps_bad["field_diffs"]] == ["walk_speed"]
    assert ca_bad is not None and ca_bad["match"] is False
    assert [d["key"] for d in ca_bad["diffs"]] == ["GetAV"]
    assert rep_div["scorecard"]["tracks"]["audio_config"]["pct"] == 100.0
    assert rep_div["scorecard"]["hard_gate_failed"] is False
