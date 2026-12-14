"""Verify direction changes, camera inertia, input fidelity and clearance checks."""

import numpy as np
import pytest

from tools.motion_lab import directions as d
from tools.motion_lab.response import key_track


@pytest.mark.parametrize("action", d.ROUTES)
@pytest.mark.parametrize("fps", [30, 60, 120, 144, 240])
def test_commands(action, fps):
    n = round(d.ROUTES[action][1] * fps / 60)
    log = []
    down = set()
    for tick, event in d.commands(action, n, fps):
        edge, key = event.split()
        if edge == "key_down":
            assert key not in down
            down.add(key)
        else:
            down.remove(key)
        log.append(f"IN f={tick} rel={tick} kbd dik={key} sc=0 {edge[4:]}")
    assert not down
    held = key_track("\n".join(log), 0, n)
    assert np.array_equal(held[:-1], d.expected_masks(action, n, fps))
    assert set(held[:-1] & 15) == set(d.NAMES)


def track():
    keys = d.expected_masks("eight", 120, 60)
    columns = "frame keys mode third yaw dx dy jump swim vanity mount sneak run dt x y z cx cy vx vy"
    a = np.zeros(122, dtype=[(k, float) for k in columns.split()])
    a["keys"][1:-1] = keys
    a["mode"] = 6
    a["dt"] = 1 / 60
    a["yaw"] = np.pi * 1.5
    a["frame"] = np.arange(122)
    # W S WA SD A D SA WD
    xy = np.repeat([(-1, 0), (1, 0), (-1, -1), (1, 1), (0, -1), (0, 1), (1, -1), (-1, 1)], 15, axis=0)
    a["x"][1:-1], a["y"][1:-1] = np.cumsum(xy, axis=0).T
    a["cx"] = a["x"]
    a["cy"] = a["y"]
    return a, [dict(frame=i, normalZ=1.0) for i in range(1, 121)]


def test_reversal_then_backtrack():
    a, contacts = track()
    a["cx"][16] -= 1.5
    a["cx"][21] -= 1.5
    a["cy"][68] = a["cy"][67]
    result = d.measure_trace(a, "eight", False, 60, 120, contacts)
    assert all(s["delay"] == 0 and not s["lost_direction"] for s in result["actor"]["legs"])
    legs = result["camera"]["legs"]
    assert legs[1]["delay"] == 1 and legs[1]["lost_direction"] == [20]
    assert legs[4]["holds"] == [67]
    assert result["actor"]["residual"] == 0


@pytest.mark.parametrize("field", ["frame", "keys", "third", "mode", "yaw", "dx", "jump", "z", "run"])
def test_reject_invalid_case(field):
    a, contacts = track()
    a[field][35] += 2
    with pytest.raises(ValueError):
        d.measure_trace(a, "eight", False, 60, 120, contacts)


def test_reject_obstruction():
    a, contacts = track()
    with pytest.raises(ValueError, match="Floor missing"):
        d.measure_trace(a, "eight", False, 60, 120, contacts[:-1])
    contacts.append(dict(frame=32, normalZ=0.0))
    with pytest.raises(ValueError, match="side contacts"):
        d.measure_trace(a, "eight", False, 60, 120, contacts)


def test_screen_reversal():
    out, inward, pause = (-1, 1), (1, -1), (0, 0)
    result = d.wall_directions([out, inward, pause, out, inward], 10)
    assert result == dict(first_inward=11, backtracks=[13], uncertain=[12])
    assert d.wall_directions([out, out, pause], 10)["first_inward"] is None
    with pytest.raises(ValueError, match="Forward motion"):
        d.wall_directions([pause, inward, inward], 10)


def test_direction_coverage():
    from tools.motion_lab.coverage import direction_notes

    a, contacts = track()
    result = d.measure_trace(a, "eight", False, 60, 120, contacts)
    case = dict(fixture="eight_run", view="tp")
    assert direction_notes(case, None)
    assert direction_notes(case, result) == ["bridge reversal unverified"]
    leg = result["camera"]["legs"][1]
    leg["delay"] = 2
    result["walls"] = dict(switch=11, thresholds={"0.04": dict(first_inward=12, backtracks=[], uncertain=[])})
    assert not direction_notes(case, result)
    leg["lost_direction"] = [22]
    result["walls"]["thresholds"]["0.04"]["backtracks"] = [14]
    assert len(direction_notes(case, result)) == 2


def test_variable_phase():
    dt = np.array([0.005556, 0.011111] * 6)
    stamps = np.round(np.cumsum(np.r_[0, dt]), 3)
    d.validate_clock(dt, stamps, [90, 180])
    with pytest.raises(ValueError, match="disagree"):
        d.validate_clock(dt[::-1], stamps, [90, 180])
    with pytest.raises(ValueError, match="game clock"):
        d.validate_clock(dt, stamps, [80, 240])
