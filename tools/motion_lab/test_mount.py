"""Reject bad mount traces and distinguish blend startup from a lost step."""

import numpy as np
import pytest

from tools.motion_lab.coverage import mount_notes
from tools.motion_lab.mount import launch_speed, measure_gaits, measure_start, release_speed, travel_window


def ride():
    v = np.zeros(7, dtype=[(key, "d") for key in ("frame", "keys", "mount", "dt", "x", "y", "z")])
    v["frame"] = np.arange(10, 17)
    v["keys"][1:] = 1
    v["mount"] = 1
    v["dt"] = 1 / 120
    v["x"] = [0, 0, 0, 1, 3, 3, 5]
    rows = []
    for i, pose in enumerate(v):
        rows.append(
            dict(
                frame=i + 10,
                stage="sample",
                dt=pose["dt"],
                flags=int(i > 1),
                dy=pose["x"] - v["x"][max(0, i - 1)],
            )
        )
        rows.append(
            dict(
                frame=i + 10,
                stage="draw",
                flags=int(i > 0),
                x=pose["x"],
                y=0,
                z=0,
                rigX=pose["x"],
                rigY=0,
                rigZ=0,
            )
        )
    return v, rows


def test_mounted_handoff():
    v, rows = ride()
    m = measure_start(v, rows)
    assert m["delay"] == 2 and m["delay_ms"] == pytest.approx(1000 / 60)
    assert m["stale_input_frames"] == [11]
    assert m["stall_frames"] == m["zero_animation_at_stall"] == [15]
    assert m["travel"] == 5 and m["max_rider_xy_error"] == m["max_model_xy_error"] == 0
    rows[-4]["dy"] = 0.25
    rows[-3]["rigX"] = 4
    assert measure_start(v, rows)["zero_animation_at_stall"] == []
    assert measure_start(v, rows)["max_model_xy_error"] == 1


def test_launch_peak_uses_elapsed_time():
    dt = np.array([1 / 30, 1 / 120] * 10)
    speed = np.full(len(dt), 80.0)
    speed[5] = 88
    assert launch_speed(speed * dt, dt) == pytest.approx(dict(peak=88, pace=80, ratio=1.1))
    assert launch_speed(speed[:5] * dt[:5], dt[:5]) is None
    assert launch_speed(np.zeros_like(dt), dt)["ratio"] is None
    dt[0] = 0
    with pytest.raises(ValueError, match="duration"):
        launch_speed(speed * dt, dt)


def test_slow_frame_substeps():
    v, rows = ride()
    v["dt"][1] = 1 / 60
    with pytest.raises(ValueError, match="elapsed"):
        measure_start(v, rows)
    rows.insert(3, rows[2].copy())
    assert measure_start(v, rows)["delay_ms"] == pytest.approx(25)


@pytest.mark.parametrize("key", ["frame", "mount", "keys"])
def test_missing_riding_input(key):
    v, rows = ride()
    v[key][3] = 0
    with pytest.raises(ValueError):
        measure_start(v, rows)


def test_missing_draw():
    v, rows = ride()
    with pytest.raises(ValueError, match="sample"):
        measure_start(v, rows[:-1])


def test_coverage_never_converts_a_missing_trace_to_a_pass():
    assert mount_notes(None)
    m = measure_start(*ride())
    assert len(mount_notes(m)) == 3
    m.update(stale_input_frames=[], delay=0, stall_frames=[])
    assert mount_notes(m) == []
    m["max_rider_xy_error"] = 0.2
    assert mount_notes(m) == ["check rider and horse alignment"]


def test_travel_includes_stop_and_flags_motion_at_window_end():
    pos = np.zeros((13, 3))
    pos[:, 0] = [0, 0, 1, 1, 2, 2.4, 2.5, 2.5, 2.5, 2.5, 2.5, 2.5, 2.5]
    m = travel_window(pos, 4, 10)
    assert m["delay"] == 1 and m["holds"] == 1
    assert m["held"] == 2 and m["coast"] == 0.5 and m["travel"] == 2.5 and m["settled"]
    pos[-1, 0] = 3
    assert not travel_window(pos, 4, 10)["settled"]
    with pytest.raises(ValueError, match="Incomplete"):
        travel_window(pos[:-1], 4, 10)


def test_change_of_gait_separates_peak_and_cruising_speeds():
    dt = np.full(72, 1 / 60)
    flags = np.repeat([False, True, False], [18, 36, 18])
    speed = np.where(flags, 500.0, 80.0)
    speed[20] = 510.0
    speed[54] = 420.0
    phases = measure_gaits(speed * dt, dt, flags)
    assert [s["frames"] for s in phases] == [18, 36, 18]
    assert [s["gallop"] for s in phases] == [False, True, False]
    assert phases[0]["launch"]["ratio"] == pytest.approx(1.0)
    assert phases[1]["launch"]["ratio"] == pytest.approx(1.02)
    assert phases[2]["first"] == pytest.approx(420.0)
    assert phases[2]["launch"]["pace"] == pytest.approx(80.0)


def test_release_speed_uses_elapsed_time_on_both_sides():
    dt = np.array([1 / 60, 1 / 120, 1 / 30, 1 / 60])
    speed = np.array([80, 82, 42, 0])
    assert release_speed(speed * dt, dt, 1) == pytest.approx(
        dict(last_held=80, first_released=82, peak_increase=2)
    )
    assert release_speed(speed * dt, dt, 2)["peak_increase"] == 0
    with pytest.raises(ValueError, match="release interval"):
        release_speed(speed * dt, dt, 4)
