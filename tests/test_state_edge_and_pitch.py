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


def _tour(changes: list[int], n: int = 400) -> list[StateSample]:
    """One sample per key; the cell changes (with a 5000 u teleport) at each key in ``changes``."""
    out = []
    for i in range(n):
        seg = sum(1 for c in changes if i >= c)
        out.append(
            StateSample(
                frame=100 + i, world_frame=i, mode=1, cell_id=f"0000A00{seg}", cflags=0,
                pos=(5000.0 * seg + 0.1 * (i - (changes[seg - 1] if seg else 0)), 0.0, 0.0),
                rot=(0.0, 0.0),
            )
        )
    return out


def test_key_drift_growing_by_one_per_load_is_reanchored() -> None:
    """H-67: each load shifts the keys by one more; the last gap (4) is past the edge rule."""
    ref, cand = _tour([100, 200, 300]), _tour([101, 202, 304])
    m = compare_state_tracks(ref, cand, align_unpaused=True)["metrics"]
    assert m["cell_mismatches"] == 0
    assert m["max_pos_drift"] < 1.0
    assert m["cell_anchor_offsets"] == [-1, -2, -4]


def test_different_cell_route_is_not_reanchored() -> None:
    ref = _tour([100, 200, 300])
    cand = [s for s in _tour([101, 202, 304])]
    for s in cand[304:]:
        s.cell_id = "0000BEEF"
    m = compare_state_tracks(ref, cand, align_unpaused=True)["metrics"]
    assert m["cell_anchor_offsets"] == []
    assert m["cell_mismatches"] > 0


def test_cell_change_on_the_frame_that_ends_a_console_run_starts_a_load() -> None:
    """A `coc` typed in the console: the cell changes on the single gameplay frame between the
    console run and the load screen. That load is still excluded (W1, worker w12)."""
    from vibqa.compare.state_diff import build_shim_frame_lookup

    def s(fr: int, mode: int, cell: str) -> StateSample:
        return StateSample(frame=fr, world_frame=None, mode=mode, cell_id=cell, cflags=0,
                           pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0))

    samples = [s(100, 1, "0000A001")]
    samples += [s(f, 1, "0000A001") for f in range(101, 150)]
    samples += [s(f, 3, "0000A001") for f in range(150, 170)]   # console
    samples += [s(170, 1, "0000B002")]                          # one gameplay frame, new cell
    samples += [s(f, 4, "0000B002") for f in range(171, 290)]   # loading screen
    samples += [s(f, 1, "0000B002") for f in range(290, 320)]
    samples[0] = StateSample(frame=100, world_frame=0, mode=1, cell_id="0000A001", cflags=0,
                             pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0))
    _ws, at = build_shim_frame_lookup(samples, console_intervals=[(150, 169)], load_from_cell_change=True)
    assert at(289) - at(171) <= 1  # the load does not advance the shim clock


def test_created_spel_spit_padding_is_masked() -> None:
    """SPIT's 3 bytes after the flags byte are uninitialized padding (Retail `00ff7f7f`, viblivion zeros)."""
    from vibqa.compare.ess_diff import _mask_created_form_subrecord

    head = bytes(12)
    r = _mask_created_form_subrecord("SPIT", head + bytes.fromhex("00ff7f7f"))
    v = _mask_created_form_subrecord("SPIT", head + bytes.fromhex("00000000"))
    assert r == v
    assert _mask_created_form_subrecord("SPIT", head + bytes.fromhex("01000000")) != v  # flags kept


def test_shim_shot_requested_one_frame_before_retail_present_number() -> None:
    """H-74: Retail shot N is Present N (1-based), rendered at clock frame N-1."""
    from vibqa.runners.viblivion_runner import RETAIL_FRAME_SEC, build_tier0_harness_overrides

    samples = [
        StateSample(frame=f, world_frame=f - 742, mode=1, cell_id="0000A001", cflags=0,
                    pos=(0.0, 0.0, 0.0), rot=(0.0, 0.0))
        for f in range(742, 1300)
    ]
    sc = {"name": "s_probe", "world_anchor_frame": 742, "exit_frame": 1290, "shot_frames": [1000]}
    _ov, shot_map = build_tier0_harness_overrides(sc, retail_state_samples=samples, harness_mode="shim")
    (name,) = [k for k, v in shot_map.items() if v == 1000]
    sec = float(name[len("HarnessShot_"):-len(".png")])
    assert abs(sec - 257 * RETAIL_FRAME_SEC) < 0.002
