"""State-track scoring: step edges 1..3 keys apart (H-31 jitter) and Retail logs without pitch."""

from __future__ import annotations

import math
import struct
from pathlib import Path

from vibqa.compare.state_diff import StateSample, compare_state_tracks, parse_retail_state_log


def _track(yaw_step_at: int, n: int = 60, yaw_after: float = 0.8, pitch: float = 0.0) -> list[StateSample]:
    return [
        StateSample(
            frame=100 + i,
            world_frame=i,
            mode=1,
            cell_id="0000ABCD",
            cflags=0,
            pos=(0.0, float(i >= yaw_step_at) * 0.0, 0.0),
            rot=(pitch, yaw_after if i >= yaw_step_at else 0.0),
        )
        for i in range(n)
    ]


def test_yaw_step_two_keys_late_is_not_a_drift() -> None:
    m = compare_state_tracks(_track(20), _track(22))["metrics"]
    assert m["max_yaw_drift"] < 1e-9
    assert m["motion_edge_pairs_adjusted"] == 2


def test_lasting_yaw_offset_still_counts_in_full() -> None:
    ref = _track(20)
    cand = _track(20, yaw_after=0.8 + math.radians(20))
    m = compare_state_tracks(ref, cand)["metrics"]
    assert abs(m["max_yaw_drift"] - math.radians(20)) < 1e-4  # metric is rounded to 5 places


def test_step_more_than_three_keys_late_counts() -> None:
    m = compare_state_tracks(_track(20), _track(25))["metrics"]
    assert m["max_yaw_drift"] > 0.7


def _hex(v: float) -> str:
    return struct.pack(">f", v).hex().upper()


def test_retail_log_without_f20_has_no_pitch(tmp_path: Path) -> None:
    p = tmp_path / "state.log"
    rows = [
        f"ST frame={i} mode=1 cellid=0000ABCD cflags=0 f24={_hex(0.5)} f28={_hex(1.0)} "
        f"f2c={_hex(1.0)} f30={_hex(2.0)} f34={_hex(3.0)}"
        for i in range(1, 5)
    ]
    p.write_text("# state log v1\n" + "\n".join(rows) + "\n", encoding="latin-1")
    samples = parse_retail_state_log(p)
    assert samples and all(s.extra["has_pitch"] is False for s in samples)
    assert all(s.rot == (0.0, 1.0) for s in samples)
    # f24 (Angle.y) must not be read as pitch; a candidate looking 89 deg down is not a pitch miss.
    cand = [
        StateSample(frame=s.frame, world_frame=s.world_frame, mode=1, cell_id="0000ABCD", cflags=0,
                    pos=s.pos, rot=(1.55, 1.0), extra={"has_pitch": True})
        for s in samples
    ]
    assert compare_state_tracks(samples, cand)["metrics"]["max_pitch_drift"] == 0.0


def test_retail_log_with_f20_reads_pitch(tmp_path: Path) -> None:
    p = tmp_path / "state.log"
    p.write_text(
        f"ST frame=1 mode=1 cellid=0000ABCD cflags=0 f20={_hex(0.25)} f24=0 f28={_hex(1.0)} "
        f"f2c=0 f30=0 f34=0\n",
        encoding="latin-1",
    )
    (s,) = parse_retail_state_log(p)
    assert s.extra["has_pitch"] is True and abs(s.rot[0] - 0.25) < 1e-6
