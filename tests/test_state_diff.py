"""Tests for retail state.log / input.log parsing and viblivion state.jsonl comparison."""

from __future__ import annotations

import json
import struct
from pathlib import Path

from vibqa.compare.state_diff import (
    compare_state_tracks,
    parse_retail_input_log,
    parse_retail_state_log,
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
