"""Tests for retail state.log / input.log parsing and viblivion state.jsonl comparison."""

from __future__ import annotations

import json
import math
import struct
from pathlib import Path

from vibqa.compare.state_diff import (
    compare_state_tracks,
    parse_retail_input_log,
    parse_retail_state_log,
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
