"""Unit tests for player_stats diffs, console query assertions, and backward compatibility."""

from __future__ import annotations

import math
from pathlib import Path

from vibqa.compare.subsystem_diff import (
    compare_console_assertions,
    compare_player_stats,
    compare_renderer_info,
    evaluate_stability_and_rhi,
    parse_harness_audio_and_stats,
)


def test_compare_player_stats_exact_tolerance_and_per_field_diffs(tmp_path: Path) -> None:
    empty = compare_player_stats([], [])
    assert empty["comparable"] is False
    assert empty["match"] is True
    assert empty["match_pct"] is None
    assert empty["diffs"] == []

    ref = [{"timestamp": "148.783", "run_speed": 972.5, "walk_speed": 182.8, "magic_effectiveness": 1.0}]
    cand_within = [
        {
            "timestamp": "125.117",
            "run_speed": 972.5004,
            "walk_speed": 182.7995,
            "magic_effectiveness": 1.0002,
        }
    ]
    ok_res = compare_player_stats(ref, cand_within, tol=1e-3)
    assert ok_res["comparable"] is True
    assert ok_res["match"] is True
    assert ok_res["match_pct"] == 100.0
    assert ok_res["matched_fields"] == 3
    assert ok_res["total_fields"] == 3
    assert ok_res["diffs"] == []
    assert ok_res["samples"][0]["fields"]["run_speed"]["match"] is True

    # Out-of-tolerance diffs on walk_speed and magic_effectiveness
    cand_bad = [
        {
            "timestamp": "125.117",
            "run_speed": 972.5,
            "walk_speed": 185.0,
            "magic_effectiveness": 0.95,
        }
    ]
    bad_res = compare_player_stats(ref, cand_bad, tol=1e-3)
    assert bad_res["comparable"] is True
    assert bad_res["match"] is False
    assert bad_res["matched_fields"] == 1
    assert bad_res["total_fields"] == 3
    assert abs(bad_res["match_pct"] - 33.33) < 0.01
    assert len(bad_res["field_diffs"]) == 2
    assert {d["field"] for d in bad_res["field_diffs"]} == {"walk_speed", "magic_effectiveness"}
    walk_diff = next(d for d in bad_res["field_diffs"] if d["field"] == "walk_speed")
    assert walk_diff["ref"] == 182.8
    assert walk_diff["cand"] == 185.0
    assert abs(walk_diff["delta"] - 2.2) < 1e-6

    # Accepts single dicts, parse_harness_audio_and_stats payloads, and Harness.log Paths
    single = compare_player_stats(
        ref[0],
        {"run_speed": 900.0, "walk_speed": 182.8, "magic_effectiveness": 1.0},
    )
    assert single["match"] is False
    assert [d["field"] for d in single["diffs"]] == ["run_speed"]

    hlog = tmp_path / "Harness.log"
    hlog.write_text(
        "148.783 player: run speed 972.50 walk 182.80 magic effectiveness 1.000\n"
        "148.900 audio created 10 loadfail 0 played 10 playfail 0 "
        "voices 0 music 1 musicfail 0 backenderr 0\n",
        encoding="utf-8",
    )
    parsed = parse_harness_audio_and_stats(hlog)
    assert compare_player_stats(parsed, hlog)["match"] is True

    # Count mismatch & missing side & NaN guard
    multi_ref = [
        {"run_speed": 250.0, "walk_speed": 100.0, "magic_effectiveness": 1.0},
        {"run_speed": 500.0, "walk_speed": 120.0, "magic_effectiveness": 0.9},
    ]
    mismatch = compare_player_stats(multi_ref, multi_ref[:1])
    assert mismatch["count_mismatch"] is True
    assert mismatch["match"] is False
    assert len(mismatch["diffs"]) == 3

    nan_res = compare_player_stats(
        {"run_speed": 250.0, "walk_speed": 100.0, "magic_effectiveness": 1.0},
        {"run_speed": math.nan, "walk_speed": 100.0, "magic_effectiveness": 1.0},
    )
    assert nan_res["match"] is False
    assert [d["field"] for d in nan_res["diffs"]] == ["run_speed"]


def test_compare_console_assertions_strips_timestamps_and_chatter() -> None:
    empty = compare_console_assertions([], [])
    assert empty["comparable"] is False
    assert empty["match"] is True
    assert empty["match_pct"] is None
    assert empty["diffs"] == []

    ref_log = [
        "100.050 main menu up",
        "101.883 in world",
        "101.883 player at -2 -147 -79 (cell -1,-1) heading 358",
        "103.933 con: God Mode enabled.",
        "104.583 con: set global >> 12.00",
        "110.000 con:  is in an Interior",
        "110.100 con: The player is not in the SE world",
        "110.200 con: GetRandomPercent >> 42.00",
        "110.300 con: GetCurrentTime >> 17.79",
        "110.400 con: GetDistance >> 123.45",
        "110.500 con: MenuMode 0 >> 1.00",
        "110.600 con: Procedure >> 8.00",
        "111.000 con: GetAV >> 100.00",
        "111.100 con: GetLevel >> 3.00",
        "111.200 con: GetStage >> 80.00",
        "111.300 con: GetStageDone >> 1.00",
        "111.400 con: GetGlobalValue >> 12.00",
        "111.500 con: GetCrimeGold >> 0.00",
        "111.600 con: GetLocked >> 1.00",
        "111.700 con: GetDisabled >> 0.00",
        "148.783 console: LogPlayerStats",
        "148.900 con: Game Saved",
        "151.383 pump avg 5.4 us max 16666.7 us calls 3076",
    ]
    # Candidate has completely shifted uptime timestamps + extra benign chatter, same deterministic assertions
    cand_log = [
        "480540.559 con: God Mode enabled.",
        "480541.000 con: GetRandomPercent >> 99.00",
        "480541.100 con:  is not an Interior",
        "480541.200 con: Actor '' MoveToNextLowPathStep: SUCCESS.",
        "480542.000s: GetAV >> 100.00",
        "480542.100 con: GetLevel >> 3.00",
        "480542.200 con: GetStage >> 80.00",
        "480542.300 con: GetStageDone >> 1.00",
        "480542.400 con: GetGlobalValue >> 12.00",
        "480542.500 con: GetCrimeGold >> 0.00",
        "480542.600 con: GetLocked >> 1.00",
        "480542.700 con: GetDisabled >> 0.00",
        "480548.900 con: You cannot save right now",
    ]

    same = compare_console_assertions(ref_log, cand_log)
    assert same["comparable"] is True
    assert same["match"] is True
    assert same["match_pct"] == 100.0
    assert same["matched_count"] == 9
    assert same["total_count"] == 9
    assert same["ignored_ref_count"] == len(ref_log) - 9
    assert same["ignored_cand_count"] == len(cand_log) - 9
    assert same["ref_assertions"] == [
        "God Mode enabled.",
        "GetAV >> 100.00",
        "GetLevel >> 3.00",
        "GetStage >> 80.00",
        "GetStageDone >> 1.00",
        "GetGlobalValue >> 12.00",
        "GetCrimeGold >> 0.00",
        "GetLocked >> 1.00",
        "GetDisabled >> 0.00",
    ]
    assert same["diffs"] == []

    # Value mismatch + inserted assertion in middle must NOT cascade onto trailing assertions
    cand_div = [
        "500.000 con: God Mode enabled.",
        "500.100 con: GetAV >> 85.00",  # mismatch
        "500.150 con: God Mode disabled.",  # extra inserted assertion
        "500.200 con: GetLevel >> 3.00",
        "500.300 con: GetStage >> 80.00",
        "500.400 con: GetStageDone >> 1.00",
        "500.500 con: GetGlobalValue >> 12.00",
        "500.600 con: GetCrimeGold >> 40.00",  # mismatch
        "500.700 con: GetLocked >> 1.00",
        "500.800 con: GetDisabled >> 0.00",
    ]
    div = compare_console_assertions(ref_log, cand_div)
    assert div["comparable"] is True
    assert div["match"] is False
    assert div["matched_count"] == 7
    assert div["total_count"] == 10
    assert len(div["diffs"]) == 3
    kinds = [(d["kind"], d["key"]) for d in div["diffs"]]
    assert kinds == [
        ("mismatch", "GetAV"),
        ("extra", "God Mode"),
        ("mismatch", "GetCrimeGold"),
    ]
    assert div["diffs"][0]["ref_value"] == 100.0
    assert div["diffs"][0]["cand_value"] == 85.0
    assert div["diffs"][2]["ref_value"] == 0.0
    assert div["diffs"][2]["cand_value"] == 40.0


def test_existing_subsystem_diff_backward_compatibility(tmp_path: Path) -> None:
    ri_a = tmp_path / "ra.txt"
    ri_b = tmp_path / "rb.txt"
    ri_a.write_text("RenderPath : BSSM_SV_2_A\nHigh dynamic range : yes\n", encoding="utf-8")
    ri_b.write_text("RenderPath : BSSM_SV_2_A\nHigh dynamic range : no\n", encoding="utf-8")
    ri = compare_renderer_info(ri_a, ri_b)
    assert ri["comparable"] is True
    assert ri["match_pct"] == 50.0
    assert ri["diffs"][0]["key"] == "High dynamic range"

    stab = evaluate_stability_and_rhi(
        {"status": "ok", "exit_code": 0, "premise_ok": True, "host_clean": True},
        {"status": "ok", "exit_code": 0, "premise_ok": True, "host_clean": True},
    )
    assert stab["hard_gate_ok"] is True
    assert stab["match_pct"] == 100.0
