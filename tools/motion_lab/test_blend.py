"""Release timing and distance based on the actual walk input."""

import numpy as np
import pytest

from tools.motion_lab.blend import measure_taps, outgoing_motion


def clips():
    v = np.zeros(200, dtype=[(k, "d") for k in ("frame", "dt", "yaw", "jump", "keys", "x")])
    v["dt"] = 1 / 60
    v["frame"] = np.arange(200)
    v["yaw"] = -np.pi / 2
    groups = []
    for i in range(10, 170, 20):
        v["keys"][i : i + 6] = 1
        v["x"][i : i + 6] = -1
        v["x"][i + 6] = -0.25
        for first in (0, 1):
            groups.append(
                dict(first=first, old="forward", new="idle", state=1, frame=i + 6, time=1.0, end=1.0)
            )
    v["x"] = np.cumsum(v["x"])
    return v, groups


def test_separates_active_from_blended_distance():
    v, groups = clips()
    v["frame"][2] = -1
    taps = measure_taps(v, groups)
    assert len(taps) == 8
    assert all(r["held_ms"] == 100 and r["immediate"] for r in taps)
    assert all(r["held_distance"] == 6 and r["tail_distance"] == 0.25 for r in taps)


@pytest.mark.parametrize("failure", ["pose", "animation", "edge", "drift"])
def test_incomplete_control(failure):
    v, groups = clips()
    if failure == "pose":
        v["frame"][18] = 10
    if failure == "animation":
        groups.pop(0)
    if failure == "edge":
        v["keys"][10:16] = 0
    if failure == "drift":
        v["x"][28] -= 1
    with pytest.raises(ValueError):
        measure_taps(v, groups)


def test_root_translation_uses_only_body_and_current_release():
    fields = [(k, "d") for k in ("frame", "first", "y", "norm")]
    a = np.array(
        [(9, 0, 10, 1), (10, 0, 2, 0.5), (10, 1, 3, 1), (11, 0, 2, 0.25), (12, 0, 10, 1)],
        dtype=fields,
    )
    assert outgoing_motion(a, 10, 12) == 1.5
    with pytest.raises(ValueError):
        outgoing_motion(a, 20, 24)
    a["norm"][1] = np.nan
    with pytest.raises(ValueError):
        outgoing_motion(a, 10, 12)
