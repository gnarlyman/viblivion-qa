"""Tests for retail state.log / input.log parsing and viblivion state.jsonl comparison."""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

from vibqa.compare.state_diff import (
    StateSample,
    _cells_compatible,
    build_shim_frame_lookup,
    compare_run_state,
    compare_state_tracks,
    parse_retail_input_log,
    parse_retail_state_log,
    parse_shim_state_jsonl,
    parse_viblivion_harness_log,
    parse_viblivion_state_jsonl,
)


def _fhex(v: float) -> str:
    return f"{struct.unpack('<I', struct.pack('<f', v))[0]:08X}"


def test_parse_retail_and_compare_viblivion(tmp_path: Path) -> None:
    st_path = tmp_path / "state.log"
    st_path.write_text(
        "\n".join(
            [
                f"ST frame=600 mode=2 cellid=00000000 cflags=0 f24={_fhex(0.0)} "
                f"f28={_fhex(0.0)} f2c={_fhex(0.0)} f30={_fhex(0.0)} f34={_fhex(0.0)}",
                f"ST frame=750 mode=1 cellid=000313B2 cflags=1 f24={_fhex(0.0)} "
                f"f28={_fhex(1.5)} f2c={_fhex(100.0)} f30={_fhex(200.0)} f34={_fhex(50.0)}",
                f"ST frame=760 mode=1 cellid=000313B2 cflags=1 f24={_fhex(0.0)} "
                f"f28={_fhex(1.5)} f2c={_fhex(105.0)} f30={_fhex(200.0)} f34={_fhex(50.0)}",
            ]
        ),
        encoding="utf-8",
    )

    in_path = tmp_path / "input.log"
    in_path.write_text(
        "\n".join(
            [
                "FACE frame=1195 form=12345 ok=1",
                "FACE frame=1195 yaw_milli=300 id=4278192381",
                "FACE frame=1195 dist_milli=90000 dz_milli=0",
            ]
        ),
        encoding="utf-8",
    )

    vib_path = tmp_path / "state.jsonl"
    # Viblivion finished loading slightly earlier at boot frame 680 (W=0), then moved at W=10 (frame 690)
    vib_rows = [
        {"frame": 500, "mode": 2, "cell_id": "00000000", "pos": [0, 0, 0], "rot": [0, 0]},
        {"frame": 680, "mode": 1, "cell_id": "000313B2", "pos": [100.0, 200.0, 50.0], "rot": [0.0, 1.5]},
        {"frame": 690, "mode": 1, "cell_id": "000313B2", "pos": [112.0, 200.0, 50.0], "rot": [0.0, 1.5]},
    ]
    vib_path.write_text("\n".join(json.dumps(r) for r in vib_rows), encoding="utf-8")

    retail = parse_retail_state_log(st_path)
    faces = parse_retail_input_log(in_path)
    vib = parse_viblivion_state_jsonl(vib_path)

    assert len(faces) == 1 and faces[0].ok == 1 and faces[0].dist == 90.0
    assert retail[1].world_frame == 0 and vib[1].world_frame == 0

    cmp_res = compare_state_tracks(retail, vib, pos_eps=1.0)
    assert cmp_res["comparable"] is True
    assert cmp_res["aligned_by"] == "world_frame"
    assert cmp_res["metrics"]["cell_mismatches"] == 0
    assert cmp_res["metrics"]["max_pos_drift"] == 7.0
    assert any(f["metric"] == "max_pos_drift" for f in cmp_res["findings"])


def test_parse_viblivion_harness_log_and_align_with_retail(tmp_path: Path) -> None:
    st_path = tmp_path / "state.log"
    st_path.write_text(
        "\n".join(
            [
                f"ST frame=700 mode=2 cellid=00000000 cflags=0 f24={_fhex(0.0)} "
                f"f28={_fhex(0.0)} f2c={_fhex(0.0)} f30={_fhex(0.0)} f34={_fhex(0.0)}",
                f"ST frame=750 mode=1 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(-0.0416)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
                f"ST frame=1290 mode=1 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(math.pi / 2)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
                f"ST frame=1300 mode=1 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(math.pi / 2)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
            ]
        ),
        encoding="utf-8",
    )

    fps_path = tmp_path / "FPSFrames.csv"
    fps_path.write_text(
        "\n".join(
            [
                "t_ms,frame_ms,in_world",
                "10.0,10.0,0",
                "1000.0,990.0,0",
                "2152.0,1152.0,1",
                "11152.0,16.0,1",
            ]
        ),
        encoding="utf-8",
    )

    harness_path = tmp_path / "Harness.log"
    harness_path.write_text(
        "\n".join(
            [
                "100.000 main menu up",
                "102.000 load 'weye': started",
                "102.150 in world",
                "102.150 player at -2 -147 -79 (cell -1,-1) heading 358",
                "111.200 player at -2 -147 -79 (cell -1,-1) heading 90",
            ]
        ),
        encoding="utf-8",
    )

    retail = parse_retail_state_log(st_path)
    harness = parse_viblivion_harness_log(harness_path, fps_frames_path=fps_path)
    world_harness = [s for s in harness if s.world_frame is not None]
    assert len(world_harness) == 2
    assert world_harness[0].world_frame == 0
    assert world_harness[0].frame == 3
    assert world_harness[0].cell_id == "cell:-1,-1"
    # +9.05s = +543 world_frame -> aligns within 3 frames of Retail wf=540 (frame=1290)
    assert world_harness[1].world_frame == 543

    cmp_res = compare_state_tracks(retail, harness, pos_eps=1.0, max_frame_gap=15)
    assert cmp_res["comparable"] is True
    assert cmp_res["aligned_by"] == "world_frame"
    assert cmp_res["cand_source"] == "harness_log"
    assert cmp_res["ref_world_entry"] == 750
    assert cmp_res["cand_world_entry"] == 3
    assert cmp_res["shared_samples"] == 2
    assert cmp_res["metrics"]["cell_mismatches"] == 0
    assert cmp_res["metrics"]["mode_mismatches"] == 0
    assert cmp_res["metrics"]["start_pos_drift"] < 1.0
    assert cmp_res["metrics"]["max_pos_drift"] < 1.0
    assert cmp_res["metrics"]["max_yaw_drift"] < 0.02
    assert len(cmp_res["matched_samples"]) == 2


def test_parse_viblivion_harness_log_post_heading_offset(tmp_path: Path) -> None:
    st_path = tmp_path / "state.log"
    st_path.write_text(
        "\n".join(
            [
                f"ST frame=742 mode=1 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(6.2416)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
                f"ST frame=1260 mode=1 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(6.2416)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
                f"ST frame=1261 mode=1 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(0.2584)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
                f"ST frame=1728 mode=1 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(0.2584)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
            ]
        ),
        encoding="utf-8",
    )

    harness_path = tmp_path / "Harness.log"
    harness_path.write_text(
        "\n".join(
            [
                "100.000 main menu up",
                "102.000 in world",
                "102.000 player at -2 -147 -79 (cell -1,-1) heading 358",
                "102.000 god mode on",
                # Scheduled at (1261 - 742) * 0.016 - 0.016 = 8.288s (dt=518 -> +1 => wf=519)
                "110.288 player at -2 -147 -79 (cell -1,-1) heading 15",
                "110.288 console: Heading 14.806",
                # Trailing quit sample has no console: Heading after it -> stays unshifted (wf=986)
                "117.776 player at -2 -147 -79 (cell -1,-1) heading 15",
                "117.776 quit",
            ]
        ),
        encoding="utf-8",
    )

    retail = parse_retail_state_log(st_path)
    harness = parse_viblivion_harness_log(harness_path, frame_sec=0.016)
    world_harness = [s for s in harness if s.world_frame is not None]
    assert [s.world_frame for s in world_harness] == [0, 519, 986]

    cmp_res = compare_state_tracks(retail, harness, pos_eps=1.0, max_frame_gap=0)
    assert cmp_res["comparable"] is True
    assert cmp_res["shared_samples"] == 3
    assert cmp_res["metrics"]["max_frame_gap_used"] == 0
    assert cmp_res["metrics"]["max_yaw_drift"] < 0.01


def test_compare_state_tracks_align_unpaused_skips_console_pauses(tmp_path: Path) -> None:
    st_path = tmp_path / "state.log"
    st_path.write_text(
        "\n".join(
            [
                f"ST frame=742 mode=1 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(6.2416)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
                # 200 frames paused in console (mode=2) from 802..1001
                f"ST frame=802 mode=2 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(6.2416)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
                f"ST frame=1002 mode=1 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(6.2416)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
                # Turn occurs at frame 1062 => active_world_frame = 60 + 60 = 120 (2.0s @ 60Hz)
                f"ST frame=1062 mode=1 cellid=000313B2 cflags=60011 f24={_fhex(0.0)} "
                f"f28={_fhex(1.5708)} f2c={_fhex(-2.229)} f30={_fhex(-147.048)} f34={_fhex(-79.315)}",
            ]
        ),
        encoding="utf-8",
    )

    harness_path = tmp_path / "Harness.log"
    harness_path.write_text(
        "\n".join(
            [
                "10.000 in world",
                "10.000 player at -2 -147 -79 (cell -1,-1) heading 358",
                "12.000 player at -2 -147 -79 (cell -1,-1) heading 90",
                "12.000 quit",
            ]
        ),
        encoding="utf-8",
    )

    retail = parse_retail_state_log(st_path)
    harness = parse_viblivion_harness_log(harness_path, frame_sec=1.0 / 60.0)

    cmp_res = compare_state_tracks(
        retail, harness, pos_eps=1.0, max_frame_gap=0, align_unpaused=True
    )
    assert cmp_res["comparable"] is True
    assert cmp_res["aligned_by"] == "unpaused_world_frame"
    assert cmp_res["shared_samples"] == 2
    assert cmp_res["metrics"]["mode_mismatches"] == 0
    assert cmp_res["metrics"]["max_frame_gap_used"] == 0
    assert cmp_res["metrics"]["max_yaw_drift"] < 0.01


def test_parse_shim_state_jsonl_fields_and_crash_resilience(tmp_path: Path) -> None:
    shim_path = tmp_path / "shim_state.jsonl"
    assert parse_shim_state_jsonl(shim_path) == []

    rows = [
        json.dumps(
            {
                "frame": 40,
                "world_frame": 0,
                "mode": 1,
                "cell_id": "0x000313B2",
                "cflags": "0x60011",
                "pos": [-2.229125, -147.04834, -79.315125],
                "rot": [0.125, 6.2416],
                "hp": 100.0,
                "mp": 85.5,
                "fatigue": 210.25,
                "weather_id": "0x00038eee",
                "game_hour": 8.5,
            }
        ),
        "",
        json.dumps(
            {
                "frame": 41,
                "world_frame": 1,
                "mode": 2,
                "cell_id": "0x313b2",
                "cflags": 1,
                "pos": [-2.229125, -147.04834, -79.315125],
                "rot": [0.125, 6.2416],
            }
        ),
        json.dumps(
            {
                "frame": 51,
                "world_frame": 11,
                "mode": 1,
                "cell_id": "000313b2",
                "cflags": 1,
                "pos": [1.5, -140.25, -79.0],
                "rot": [-0.05, 1.5708],
            }
        ),
        '{"frame": 52, "world_frame":',  # truncated tail line must be ignored cleanly
    ]
    shim_path.write_text("\n".join(rows) + "\n", encoding="utf-8")

    samples = parse_shim_state_jsonl(shim_path)
    assert len(samples) == 3

    s0, s1, s2 = samples
    assert s0.frame == 40
    assert s0.world_frame == 0
    assert s0.mode == 1
    assert s0.cell_id == "000313B2"
    assert s0.cflags == 0x60011
    assert s0.pos == (-2.229125, -147.04834, -79.315125)
    assert s0.rot == (0.125, 6.2416)
    assert s0.hp == 100.0
    assert s0.mp == 85.5
    assert s0.fatigue == 210.25
    assert s0.weather_id == "00038EEE"
    assert s0.game_hour == 8.5
    assert s0.extra["source"] == "shim_state_jsonl"
    assert s0.extra["has_pitch"] is True
    assert s0.extra["active_world_frame"] == 0

    assert s1.cell_id == "000313B2"
    assert s1.hp is None
    assert s1.weather_id is None
    assert s1.extra["active_world_frame"] == 1

    # Frames 41..51 were paused in mode=2, so active_world_frame remains 1.
    assert s2.world_frame == 11
    assert s2.extra["active_world_frame"] == 1


def test_cells_compatible_exact_hex_and_coarse_fallback(tmp_path: Path) -> None:
    # Identical hex IDs with/without 0x and case differences
    assert _cells_compatible("0x000313B2", "0x000313B2") is True
    assert _cells_compatible("000313B2", "0x000313b2") is True
    assert _cells_compatible("0x313b2", "000313B2") is True

    # Different hex IDs must NEVER wildcard (including with 0x prefixes)
    assert _cells_compatible("0x000313B2", "0x00007BC4") is False
    assert _cells_compatible("000313B2", "0x00007BC4") is False
    assert _cells_compatible("0x313b2", "0x7bc4") is False

    # Empty / unpopulated handling
    assert _cells_compatible("", "0x000313B2") is None
    assert _cells_compatible("0x00000000", "00000000") is True
    assert _cells_compatible("0x000313B2", "0x00000000") is False
    assert _cells_compatible("00000000", "cell:-1,-1") is False

    # Coarse cell:-1,-1 fallback applies ONLY when candidate lacks hex ID and uses `cell:`
    assert _cells_compatible("000313B2", "cell:-1,-1") is True
    assert _cells_compatible("0x000313B2", "cell:-1,-1") is True
    assert _cells_compatible("cell:-1,-1", "0x000313B2") is False
    assert _cells_compatible("cell:-1,-1", "cell:-1,-1") is True
    assert _cells_compatible("cell:-1,-1", "cell:0,0") is False
    assert _cells_compatible("0x000313B2", "interior:TestCell") is False
    assert _cells_compatible("0x000313B2", "cell:") is False

    # Verify compare_state_tracks reports exact 0x hex cell mismatch
    ref = [
        StateSample(
            frame=100, world_frame=0, mode=1, cell_id="0x000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        )
    ]
    cand = [
        StateSample(
            frame=20, world_frame=0, mode=1, cell_id="0x00007BC4",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        )
    ]
    res = compare_state_tracks(ref, cand)
    assert res["metrics"]["cell_mismatches"] == 1
    assert any(f["metric"] == "cell_mismatch_count" for f in res["findings"])


def test_compare_run_state_priority_and_harness_fallback(tmp_path: Path) -> None:
    st_path = tmp_path / "state.log"
    st_path.write_text(
        "\n".join(
            [
                f"ST frame=750 mode=1 cellid=000313B2 cflags=1 f24={_fhex(0.1)} "
                f"f28={_fhex(1.5)} f2c={_fhex(100.125)} f30={_fhex(200.25)} f34={_fhex(50.5)}",
                f"ST frame=760 mode=1 cellid=00007BC4 cflags=1 f24={_fhex(0.1)} "
                f"f28={_fhex(1.5)} f2c={_fhex(105.0)} f30={_fhex(200.25)} f34={_fhex(50.5)}",
            ]
        ),
        encoding="utf-8",
    )

    harness_path = tmp_path / "Harness.log"
    harness_path.write_text(
        "\n".join(
            [
                "10.000 in world",
                f"10.000 player at 100 200 51 (cell -1,-1) heading {math.degrees(1.5):.3f}",
                f"{10.0 + 10 / 60.0:.6f} player at 105 200 51 (cell -1,-1) heading {math.degrees(1.5):.3f}",
            ]
        ),
        encoding="utf-8",
    )

    shim_path = tmp_path / "shim_state.jsonl"
    shim_rows = [
        {
            "frame": 500, "world_frame": 0, "mode": 1, "cell_id": "0x000313B2",
            "pos": [100.125, 200.25, 50.5], "rot": [0.1, 1.5],
        },
        {
            "frame": 510, "world_frame": 10, "mode": 1, "cell_id": "0x000313B2",
            "pos": [105.0, 200.25, 50.5], "rot": [0.1, 1.5],
        },
    ]
    shim_path.write_text("\n".join(json.dumps(r) for r in shim_rows), encoding="utf-8")

    # 1. shim_state_path takes highest priority over Harness.log and catches hex cell mismatch
    res_shim = compare_run_state(
        st_path,
        shim_state_path=shim_path,
        harness_log_path=harness_path,
        max_frame_gap=0,
    )
    assert res_shim["comparable"] is True
    assert res_shim["cand_source"] == "shim_state_jsonl"
    assert res_shim["metrics"]["max_pos_drift"] == 0.0
    assert res_shim["metrics"]["max_pitch_drift"] < 1e-5
    assert res_shim["metrics"]["cell_mismatches"] == 1
    assert res_shim["metrics"]["first_cell_mismatch"] == 10

    # 2. Missing, empty, whitespace-only, or malformed shim_state_path falls back to Harness.log
    missing_shim = tmp_path / "missing_shim.jsonl"
    res_fb_missing = compare_run_state(
        st_path, shim_state_path=missing_shim, harness_log_path=harness_path, max_frame_gap=0
    )
    assert res_fb_missing["comparable"] is True
    assert res_fb_missing["cand_source"] == "harness_log"
    assert res_fb_missing["metrics"]["cell_mismatches"] == 0

    shim_path.write_text("", encoding="utf-8")
    res_fb_empty = compare_run_state(
        st_path, shim_state_path=shim_path, harness_log_path=harness_path, max_frame_gap=0
    )
    assert res_fb_empty["comparable"] is True
    assert res_fb_empty["cand_source"] == "harness_log"

    shim_path.write_text("   \nnot-json\n", encoding="utf-8")
    res_fb_bad = compare_run_state(
        st_path, shim_state_path=shim_path, harness_log_path=harness_path, max_frame_gap=0
    )
    assert res_fb_bad["comparable"] is True
    assert res_fb_bad["cand_source"] == "harness_log"


def test_build_shim_frame_lookup_sparse_and_inverted_console_intervals() -> None:
    # Sparse 25-frame samples mirroring Retail st_tick cadence:
    # 750..800 gameplay (50f), 800..840 console pause (40f excluded),
    # 840..875 interactive menu (35f preserved 1:1), 875..900 gameplay (25f)
    sparse_samples = [
        StateSample(
            frame=fr,
            world_frame=fr - 750,
            mode=mode,
            cell_id="000313B2",
            cflags=0,
            pos=(0.0, 0.0, 0.0),
            rot=(0.0, 0.0),
        )
        for fr, mode in [
            (750, 1),
            (775, 1),
            (800, 2),
            (825, 2),
            (850, 2),
            (875, 1),
            (900, 1),
        ]
    ]

    # Pass inverted bounds (839, 799) to verify normalization.
    ws, shim_at = build_shim_frame_lookup(sparse_samples, console_intervals=[(839, 799)])
    assert ws == 750
    assert shim_at(800) == 50
    assert shim_at(825) == 50  # mid-console query stays pinned
    assert shim_at(840) == 50  # end of console [800, 840)
    assert shim_at(850) == 60  # 10f into interactive menu past console close
    assert shim_at(875) == 85  # 35f menu preserved cleanly across sparse tick boundary
    assert shim_at(900) == 110

    # Trailing EOF inside an open console pause stays pinned past the last logged frame.
    eof_console_samples = [
        StateSample(
            frame=750, world_frame=0, mode=1, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        ),
        StateSample(
            frame=800, world_frame=50, mode=3, cell_id="000313B2",
            cflags=0, pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0),
        ),
    ]
    _, eof_at = build_shim_frame_lookup(eof_console_samples, console_intervals=[(800, 840)])
    assert eof_at(800) == 50
    assert eof_at(860) == 50


def test_compare_state_tracks_shim_unpaused_and_vitals(tmp_path: Path) -> None:
    st_path = tmp_path / "state.log"
    st_path.write_text(
        "\n".join(
            [
                f"ST frame=750 mode=1 cellid=000313B2 cflags=1 f24={_fhex(0.0)} "
                f"f28={_fhex(1.0)} f2c={_fhex(10.0)} f30={_fhex(20.0)} f34={_fhex(30.0)}",
                # 50f console pause on Retail
                f"ST frame=780 mode=2 cellid=000313B2 cflags=1 f24={_fhex(0.0)} "
                f"f28={_fhex(1.0)} f2c={_fhex(10.0)} f30={_fhex(20.0)} f34={_fhex(30.0)}",
                f"ST frame=830 mode=1 cellid=000313B2 cflags=1 f24={_fhex(0.0)} "
                f"f28={_fhex(2.0)} f2c={_fhex(15.0)} f30={_fhex(20.0)} f34={_fhex(30.0)}",
            ]
        ),
        encoding="utf-8",
    )

    shim_path = tmp_path / "shim_state.jsonl"
    # Viblivion shim paused only 10 frames instead of 50, so raw world_frame differs (40 vs 80),
    # while unpaused active_world_frame aligns both at 30.
    shim_rows = [
        {
            "frame": 100, "world_frame": 0, "mode": 1, "cell_id": "0x000313B2",
            "pos": [10.0, 20.0, 30.0], "rot": [0.0, 1.0],
        },
        {
            "frame": 130, "world_frame": 30, "mode": 2, "cell_id": "0x000313B2",
            "pos": [10.0, 20.0, 30.0], "rot": [0.0, 1.0],
        },
        {
            "frame": 140, "world_frame": 40, "mode": 1, "cell_id": "0x000313B2",
            "pos": [15.0, 20.0, 30.0], "rot": [0.0, 2.0],
        },
    ]
    shim_path.write_text("\n".join(json.dumps(r) for r in shim_rows), encoding="utf-8")

    res = compare_run_state(
        st_path,
        shim_state_path=shim_path,
        max_frame_gap=0,
        align_unpaused=True,
    )
    assert res["comparable"] is True
    assert res["aligned_by"] == "unpaused_world_frame"
    assert res["cand_source"] == "shim_state_jsonl"
    assert res["shared_samples"] == 2
    assert res["metrics"]["cell_mismatches"] == 0
    assert res["metrics"]["max_pos_drift"] == 0.0
    assert res["metrics"]["max_yaw_drift"] == 0.0

    # Comparing two shim_state_jsonl tracks also summarizes optional vitals drift
    shim_a = parse_shim_state_jsonl(shim_path)
    shim_b_path = tmp_path / "shim_b.jsonl"
    shim_b_path.write_text(
        json.dumps(
            {
                "frame": 10, "world_frame": 0, "mode": 1, "cell_id": "0x000313B2",
                "pos": [10.0, 20.0, 30.0], "rot": [0.0, 1.0],
                "hp": 95.0, "mp": 40.0, "fatigue": 190.0,
                "weather_id": "0x00038EEE", "game_hour": 12.25,
            }
        ),
        encoding="utf-8",
    )
    shim_a[0].hp = 100.0
    shim_a[0].mp = 45.0
    shim_a[0].fatigue = 200.0
    shim_a[0].weather_id = "0x00038EEF"
    shim_a[0].game_hour = 12.0
    vitals_cmp = compare_state_tracks([shim_a[0]], parse_shim_state_jsonl(shim_b_path), max_frame_gap=0)
    assert vitals_cmp["metrics"]["max_hp_drift"] == 5.0
    assert vitals_cmp["metrics"]["max_mp_drift"] == 5.0
    assert vitals_cmp["metrics"]["max_fatigue_drift"] == 10.0
    assert vitals_cmp["metrics"]["weather_mismatches"] == 1
    assert vitals_cmp["metrics"]["max_game_hour_drift"] == 0.25


def test_compare_run_state_shim_alignment_with_console_intervals(tmp_path: Path) -> None:
    # Retail frames 750..850 with a console pause at 790..820 mapped via build_shim_frame_lookup
    st_lines = []
    for f in (750, 789, 790, 820, 850):
        mode = 2 if 790 <= f < 820 else 1
        x = 0.0 if f < 820 else 42.0
        st_lines.append(
            f"ST frame={f} mode={mode} cellid=000313B2 cflags=1 f24={_fhex(0.0)} "
            f"f28={_fhex(1.0)} f2c={_fhex(x)} f30={_fhex(0.0)} f34={_fhex(0.0)}"
        )
    st_path = tmp_path / "state.log"
    st_path.write_text("\n".join(st_lines), encoding="utf-8")

    # Shim frames skipped the 30f console typing (820 -> shim world_frame=40, 850 -> shim world_frame=70)
    shim_path = tmp_path / "shim_state.jsonl"
    shim_path.write_text(
        "\n".join(
            json.dumps(r)
            for r in [
                {
                    "frame": 200, "world_frame": 0, "mode": 1,
                    "cell_id": "0x000313B2", "pos": [0.0, 0.0, 0.0], "rot": [0.0, 1.0],
                },
                {
                    "frame": 240, "world_frame": 40, "mode": 1,
                    "cell_id": "0x000313B2", "pos": [42.0, 0.0, 0.0], "rot": [0.0, 1.0],
                },
                {
                    "frame": 270, "world_frame": 70, "mode": 1,
                    "cell_id": "0x000313B2", "pos": [42.0, 0.0, 0.0], "rot": [0.0, 1.0],
                },
            ]
        ),
        encoding="utf-8",
    )

    res = compare_run_state(
        st_path,
        shim_state_path=shim_path,
        console_intervals=[(790, 819)],
        align_shim=True,
        max_frame_gap=0,
    )
    assert res["comparable"] is True
    assert res["aligned_by"] == "shim_world_frame"
    assert res["shared_samples"] == 3
    assert res["metrics"]["max_pos_drift"] == 0.0
    assert res["metrics"]["max_frame_gap_used"] == 0


def test_build_shim_frame_lookup_loading_fade_frames() -> None:
    samples = [
        StateSample(
            frame=f,
            world_frame=f - 750,
            mode=2 if 800 <= f < 860 else 1,
            cell_id="000313B2" if f < 810 else "00007BC4",
            cflags=0,
            pos=(0.0, 0.0, 0.0),
            rot=(0.0, 0.0),
        )
        for f in range(750, 900)
    ]

    # Default loading_fade_frames=0 excludes the entire cell load (800..860).
    _, default_at = build_shim_frame_lookup(samples, console_intervals=[(799, 805)])
    assert default_at(860) == 50
    assert default_at(880) == 70

    # Non-zero loading_fade_frames=6 preserves 6 rendered LoadingMenu+fader frames at load end.
    _, fade_at = build_shim_frame_lookup(
        samples,
        console_intervals=[(799, 805)],
        loading_fade_frames=6,
    )
    assert fade_at(854) == 50
    assert fade_at(860) == 56
    assert fade_at(880) == 76


def _cell_track(cells: list[str], far_after: int) -> list[StateSample]:
    """One mode-1 sample per world frame; position jumps far once the cell changes."""
    return [
        StateSample(
            frame=100 + i, world_frame=i, mode=1, cell_id=c, cflags=0,
            pos=(5000.0 if i >= far_after else 0.0, 0.0, 0.0), rot=(0.0, 0.0),
        )
        for i, c in enumerate(cells)
    ]


def test_compare_state_tracks_skips_pairs_straddling_a_cell_change() -> None:
    # Candidate reaches the new cell one key later than Retail (menu-transition jitter, H-31).
    ref = _cell_track(["0x000313B2"] * 10 + ["0x0002B578"] * 10, far_after=10)
    cand = _cell_track(["0x000313B2"] * 11 + ["0x0002B578"] * 9, far_after=11)
    res = compare_state_tracks(ref, cand)
    assert res["metrics"]["cell_mismatches"] == 0
    assert res["metrics"]["cell_edge_pairs_skipped"] == 1
    assert res["metrics"]["max_pos_drift"] == 0.0
    assert not any(f["metric"] == "cell_mismatch_count" for f in res["findings"])


def test_compare_state_tracks_still_counts_a_real_cell_divergence() -> None:
    # Candidate stays in the old cell: only the first CELL_EDGE_KEYS pairs after Retail's change
    # may be skipped; every later pair is a real mismatch.
    from vibqa.compare.state_diff import CELL_EDGE_KEYS

    ref = _cell_track(["0x000313B2"] * 10 + ["0x0002B578"] * 10, far_after=10)
    cand = _cell_track(["0x000313B2"] * 20, far_after=99)
    res = compare_state_tracks(ref, cand)
    assert res["metrics"]["cell_mismatches"] == 10
    assert res["metrics"]["cell_edge_pairs_skipped"] == 0
    assert res["metrics"]["max_pos_drift"] == 5000.0
    assert CELL_EDGE_KEYS < 10


def test_cross_fps_and_vrr_time_normalized_trajectory_alignment(tmp_path: Path) -> None:
    from vibqa.compare.state_diff import compare_multi_fps_trajectories

    # Constant-velocity motion (300 u/s X, -100 u/s Z) over 2.0 seconds, with a 15-frame console pause
    def _write_constant_fps_run(run_dir: Path, fps: int, *, z_bias_rate: float = 0.0) -> None:
        run_dir.mkdir(parents=True, exist_ok=True)
        rows = []
        active = 0
        total_active = 2 * fps
        f = 100
        paused_emitted = False
        while active <= total_active:
            t = active / float(fps)
            rows.append(
                {
                    "frame": f,
                    "world_frame": f - 100,
                    "mode": 1,
                    "cell_id": "0x000313B2",
                    "pos": [300.0 * t, 0.0, -100.0 * t + z_bias_rate * t],
                    "rot": [0.0, 0.5 * t],
                    "hp": 100.0 - 5.0 * t,
                }
            )
            f += 1
            if active == fps and not paused_emitted:
                paused_emitted = True
                # 15 frames paused in MenuConsole (mode=2): active time freezes at t = 1.0 s
                for pf in range(15):
                    rows.append(
                        {
                            "frame": f + pf,
                            "world_frame": (f + pf) - 100,
                            "mode": 2,
                            "cell_id": "0x000313B2",
                            "pos": [300.0 * t, 0.0, -100.0 * t + z_bias_rate * t],
                            "rot": [0.0, 0.5 * t],
                            "hp": 100.0 - 5.0 * t,
                        }
                    )
                f += 15
            active += 1
        (run_dir / "shim_state.jsonl").write_text(
            "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
        )
        (run_dir / "Harness.log").write_text("10.000 in world\n12.000 quit\n", encoding="utf-8")
        (run_dir / "FPSFrames.csv").write_text(
            "t_ms,frame_ms,in_world\n"
            + "\n".join(f"{(i + 1) * 1000.0 / fps:.3f},{1000.0 / fps:.3f},1" for i in range(len(rows)))
            + "\n",
            encoding="utf-8",
        )

    # VRR run with cyclic dt_us steps and a 10-frame console pause
    def _write_vrr_run(run_dir: Path) -> None:
        run_dir.mkdir(parents=True, exist_ok=True)
        rates = [60, 144, 240, 90, 120, 200, 75, 165]
        step_us = [(1_000_000 + r // 2) // r for r in rates]
        rows = []
        t_us = 0
        f = 50
        rows.append(
            {
                "frame": f,
                "world_frame": 0,
                "mode": 1,
                "cell_id": "0x000313B2",
                "pos": [0.0, 0.0, 0.0],
                "rot": [0.0, 0.0],
                "hp": 100.0,
                "dt_us": step_us[0],
            }
        )
        paused_done = False
        idx = 0
        while t_us < 2_050_000:
            if not paused_done and t_us >= 1_000_000:
                paused_done = True
                t = t_us / 1_000_000.0
                for _ in range(10):
                    f += 1
                    du = step_us[idx % len(step_us)]
                    idx += 1
                    rows.append(
                        {
                            "frame": f,
                            "world_frame": f - 50,
                            "mode": 2,
                            "cell_id": "0x000313B2",
                            "pos": [300.0 * t, 0.0, -100.0 * t],
                            "rot": [0.0, 0.5 * t],
                            "hp": 100.0 - 5.0 * t,
                            "dt_us": du,
                        }
                    )
            f += 1
            du = step_us[idx % len(step_us)]
            idx += 1
            t_us += du
            t = t_us / 1_000_000.0
            rows.append(
                {
                    "frame": f,
                    "world_frame": f - 50,
                    "mode": 1,
                    "cell_id": "0x000313B2",
                    "pos": [300.0 * t, 0.0, -100.0 * t],
                    "rot": [0.0, 0.5 * t],
                    "hp": 100.0 - 5.0 * t,
                    "dt_us": du,
                }
            )
        (run_dir / "shim_state.jsonl").write_text(
            "\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8"
        )
        (run_dir / "Harness.log").write_text("10.000 in world\n12.000 quit\n", encoding="utf-8")
        (run_dir / "FPSFrames.csv").write_text(
            "t_ms,frame_ms,in_world\n10.0,8.5,1\n2010.0,8.5,1\n",
            encoding="utf-8",
        )

    d60 = tmp_path / "r60"
    _write_constant_fps_run(d60, 60)
    cand_dirs: dict[str, tuple[Path, float]] = {}
    for rate in (90, 120, 144, 240):
        dr = tmp_path / f"r{rate}"
        _write_constant_fps_run(dr, rate)
        cand_dirs[f"{rate}hz"] = (dr, float(rate))
    dvrr = tmp_path / "rvrr"
    _write_vrr_run(dvrr)
    cand_dirs["vrr"] = (dvrr, 118.0)

    multi = compare_multi_fps_trajectories(d60, cand_dirs, pos_eps=1.0)
    assert multi["all_passed"] is True
    for label, entry in multi["rates"].items():
        assert entry["aligned_by"] == "time_sec", label
        assert entry["max_pos_drift"] < 0.01, (label, entry)
        assert entry["end_pos_drift"] < 0.01, (label, entry)
        assert entry["max_hp_drift"] < 0.01, (label, entry)

    # Injecting a 2.5 u/s Z drift (5.0 u at 2.0 s) at 240 Hz must fail the multi-FPS gate cleanly
    d240_bad = tmp_path / "r240_bad"
    _write_constant_fps_run(d240_bad, 240, z_bias_rate=-2.5)
    bad_cmp = compare_multi_fps_trajectories(
        d60, {"240hz": (d240_bad, 240.0)}, pos_eps=2.0, rel_travel_eps=0.0
    )
    assert bad_cmp["all_passed"] is False
    assert abs(bad_cmp["rates"]["240hz"]["max_pos_drift"] - 5.0) < 0.1


def test_vrr_elided_pause_and_subframe_teleport_transient(tmp_path: Path) -> None:
    # 1. Elided paused frames (span_f > 1 from mode=2 to mode=1) must only advance active_t_sec by 1 frame.
    vrr_sparse = tmp_path / "vrr_sparse.jsonl"
    vrr_sparse.write_text(
        "\n".join(
            json.dumps(r)
            for r in [
                {
                    "frame": 10, "world_frame": 0, "mode": 1,
                    "cell_id": "0x000313B2", "pos": [0.0, 0.0, 0.0], "dt_us": 10000,
                },
                {
                    "frame": 11, "world_frame": 1, "mode": 2,
                    "cell_id": "0x000313B2", "pos": [0.0, 0.0, 0.0], "dt_us": 10000,
                },
                # 25 paused console frames elided before mode=1 resumes at frame=36:
                {
                    "frame": 36, "world_frame": 26, "mode": 1,
                    "cell_id": "0x000313B2", "pos": [5.0, 0.0, 0.0], "dt_us": 8000,
                },
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    parsed = parse_shim_state_jsonl(vrr_sparse)
    assert parsed[-1].extra["active_t_sec"] == 0.008

    # 2. Sub-16.7ms 240 Hz intermediate teleport transient (-25 -> +97.25 = 122.25 u) between 60 Hz grid ticks
    # must not interpolate across >100 u or report a false 122 u max_pos_drift spike.
    ref_60 = [
        StateSample(frame=i, world_frame=i, mode=1, cell_id="00007BC4", cflags=0, pos=p, rot=(0.0, 0.0))
        for i, p in enumerate(
            [(0.0, 0.0, -275.0)] * 5
            + [(3620.0, 63488.0, -25.0), (3620.0, 63488.0, -25.1)]
            + [(3620.0, 63488.0, 97.25)] * 8
        )
    ]
    cand_240 = []
    for j in range(60):
        if j < 20:
            p = (0.0, 0.0, -275.0)
        elif j in (21, 22):  # sub-frame between j=20 (k=5) and j=24 (k=6)!
            p = (3620.0, 63488.0, -25.0)
        else:
            p = (3620.0, 63488.0, 97.25)
        cand_240.append(
            StateSample(frame=j, world_frame=j, mode=1, cell_id="00007BC4", cflags=0, pos=p, rot=(0.0, 0.0))
        )
    cmp_res = compare_state_tracks(
        ref_60, cand_240, align_unpaused=True, ref_fps=60.0, cand_fps=240.0, align_time=True
    )
    assert cmp_res["metrics"]["max_pos_drift"] < 0.2



def test_present_phase_pairs_the_same_completed_update_without_retiming_input(tmp_path):
    # Retail numbers state after incrementing the Present counter. An input at
    # tick zero first appears in Retail ST 1 and in the shim's state row 0.
    st = tmp_path / "state.log"
    st.write_text("\n".join(
        f"ST frame={n} mode=1 cellid=00000001 f2c={_fhex(float(5 * n))}"
        for n in range(17)
    ))
    shim = tmp_path / "shim_state.jsonl"
    shim.write_text("\n".join(json.dumps({
        "frame": 44 + n, "world_frame": n, "script_frame": n, "mode": 1,
        "cell_id": "00000001", "pos": [5 * (n + 1), 0, 0], "rot": [0, 0],
    }) for n in range(17)))
    ref, cand = parse_retail_state_log(st), parse_shim_state_jsonl(shim)
    for unpaused in (False, True):
        cmp = compare_state_tracks(ref, cand, align_unpaused=unpaused)
        pairs = [(s["ref_frame"], s["cand_frame"]) for s in cmp["matched_samples"]]
        assert pairs == [(i + 1, i + 44) for i in range(16)]
        assert cmp["metrics"]["retail_present_offset"] == 1
        assert cmp["metrics"]["max_paired_pos_drift"] == 0
        assert cmp["metrics"]["motion_edge_pairs_adjusted"] == 0
    # No mutation, double adjustment, or data-dependent search for a better match.
    assert ref[0].world_frame == cand[0].world_frame == 0
    assert build_shim_frame_lookup(ref)[1](10) == 10
    for left, right in [(ref, ref), (cand, cand)]:
        cmp = compare_state_tracks(left, right)
        assert cmp["shared_samples"] == 17 and cmp["metrics"]["retail_present_offset"] == 0
    assert compare_state_tracks(ref, cand, cand_fps=120)["metrics"]["retail_present_offset"] == 0
    assert compare_state_tracks(ref, cand, align_time=True)["metrics"]["retail_present_offset"] == 0
    for sample in cand[4:]:
        sample.pos = (600, 0, 0)
    drift = compare_state_tracks(ref, cand)["metrics"]
    assert drift["max_pos_drift"] > 500
    assert drift["max_paired_pos_drift"] == 575
