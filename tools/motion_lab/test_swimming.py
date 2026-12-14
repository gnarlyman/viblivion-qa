"""Tests for detecting missed movement and waterline reversals."""

import numpy as np
import pytest

from tools.motion_lab.swimming import jump_window, stroke


@pytest.mark.parametrize("delay", [None, 0, 1])
def test_jump_response(delay):
    z = np.full(62, -100.0)
    if delay is not None:
        z[1 + delay] += 4.5
    z[-1] = 10  # Outside the measured second.
    m = jump_window(np.arange(62), z, 1, 60)
    assert m == dict(start_z=-100, height=0 if delay is None else 4.5, delay=delay)


def test_missing_jump_sample():
    with pytest.raises(ValueError, match="Incomplete"):
        jump_window(np.arange(60), np.zeros(60), 1, 60)


def ascent():
    v = np.zeros(7, dtype=[(k, "d") for k in ("frame", "dt", "pitch", "swim", "keys", "z", "cz")])
    v["frame"] = np.arange(10, 17)
    v["dt"] = 1 / 120
    v["pitch"] = np.radians(-70)
    v["swim"] = 1
    v["keys"][1:] = 1
    v["z"] = [-112, -109, -105, -102, -102, -102.1, -100]
    return v


def test_reversal_after_rest():
    m = stroke(ascent(), "surface")
    assert m["reversal_frames"] == [15, 16]
    assert m["upward_travel"] == pytest.approx(12.1)
    assert m["downward_travel"] == pytest.approx(0.1)
    assert m["mean_vertical_speed"] == pytest.approx(240)


def test_stops_at_surface():
    v = ascent()
    v["z"][4:] = -102
    assert stroke(v, "surface")["reversal_frames"] == []


@pytest.mark.parametrize("key", ["frame", "swim", "pitch", "keys", "dt"])
def test_incomplete_swim(key):
    v = ascent()
    v[key][2] = 0
    with pytest.raises(ValueError):
        stroke(v, "surface")


def test_surface_jump_rises_before_state_flag():
    a = ascent()
    v = np.zeros(len(a), dtype=[*a.dtype.descr, ("jump", "d")])
    for key in a.dtype.names:
        v[key] = a[key]
    v["keys"][3:5] = 17
    v["jump"][4:6] = 1
    m = stroke(v, "surface_jump")
    assert m["jump_rise"] == pytest.approx(5)
    assert m["jump_delay_frames"] == 0
    assert m["jump_state_ms"] == pytest.approx(1000 / 60)
