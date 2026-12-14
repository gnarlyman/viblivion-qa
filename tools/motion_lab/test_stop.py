"""Checks for timing, stop scripts and movement measurement."""

import numpy as np
import pytest

from tools.motion_lab.controls import STOPS, script
from tools.motion_lab.stop import motion
from tools.motion_lab.test_controls import TEMPLATE


@pytest.mark.parametrize("route", STOPS)
@pytest.mark.parametrize("prefix", ["", "pov_"])
def test_stop_script(prefix, route):
    raw, shots = script(TEMPLATE, prefix + route)
    lines = raw.decode().splitlines()
    assert shots == [2399, *range(2468, 2495)]
    assert ("2270 key_down 0x13" in lines) == bool(prefix)
    assert ("2290 key_down 0x21" in lines) == (route == "stop_lowered")
    assert "2400 key_down 0x11" in lines and "2472 key_up 0x11" in lines
    for event in ["2400 key_down 0x2A", "2472 key_up 0x2A"]:
        assert (event in lines) == (route != "stop_walk")
    dx = [x for x in lines if " mouse_move " in x]
    assert dx == (
        [f"{i} mouse_move {12 if i < 2436 else -12} 0" for i in range(2400, 2472)]
        if route == "stop_turn"
        else []
    )


def positions(steps):
    a = np.zeros((103, 3))
    a[1:, 0] = np.cumsum(np.pad(steps, (0, 102 - len(steps))))
    return a


def test_latency_and_distance_are_reported_separately():
    steps = [10] * 72 + [4, 2, 1]
    r = motion(positions([0, *steps]))
    v = motion(positions(steps))
    assert (r["onset"], v["onset"]) == (1, 0)
    assert (r["release_distance"], v["release_distance"]) == (17, 7)
    assert r["aligned_distance"] == v["aligned_distance"] == 7
    assert r["aligned_steps"] == v["aligned_steps"] == 3


def test_reject_interrupted_movement():
    with pytest.raises(ValueError, match="held"):
        motion(positions([10] * 72 + [4, 0, 1]))
    with pytest.raises(ValueError, match="No start"):
        motion(positions([0] * 102))
    with pytest.raises(ValueError, match="level"):
        motion(positions([1] * 72)[:-1])


def test_underlying_30fps_substeps():
    from tools.motion_lab.stop import source_profile

    tail = np.zeros(3, dtype=[(name, float) for name in ("frame", "x", "y", "dt")])
    tail["frame"] = [100, 101, 102]
    tail["x"] = [0, 3, 3.5]
    tail["dt"] = 1 / 30
    rows = [
        dict(
            frame=101 + i // 2,
            dt=1 / 60,
            clip="turn" if i < 3 else "idle",
            first=1,
            blend=9 if i < 3 else 0,
            x=x,
            y=0,
        )
        for i, x in enumerate([2, 1, 0.5, 0])
    ]
    result = source_profile(rows, tail)
    assert result["substeps"] == 4 and result["max_step_gap"] == 0
    assert result["transitions"][1]["ms"] == pytest.approx(50)
    with pytest.raises(ValueError, match="clock"):
        source_profile(rows[1:], tail)
    with pytest.raises(ValueError, match="Missing"):
        source_profile(rows[:2], tail)
