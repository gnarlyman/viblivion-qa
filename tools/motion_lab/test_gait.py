"""Reject false gait comparisons before interpreting path length."""

import numpy as np
import pytest

from tools.motion_lab.gait import candidate_window, check_retail, phases


def test_retail_gait_keys():
    log = """IN frame=2400 kbd dik=17 down
IN frame=2418 kbd dik=42 down
IN frame=2454 kbd dik=42 up
IN frame=2472 kbd dik=17 up"""
    check_retail(log, 2400)
    with pytest.raises(ValueError, match="input"):
        check_retail(log.replace("2418", "2419"), 2400)


def tracking():
    a = np.zeros(
        121, dtype=[(k, "d") for k in ("frame", "keys", "dt", "mode", "third", "mount", "x", "y", "z")]
    )
    a["frame"] = np.arange(121)
    a["keys"] = np.repeat([0, 1, 33, 1, 0], [1, 18, 36, 18, 48])
    a["dt"] = 1 / 60
    a["mode"] = 6
    a["third"] = 1
    a["x"] = np.minimum(np.arange(121), 72)
    return a


def test_phases_and_repeated_positions():
    a = tracking()
    a["x"][8] = 7
    result = phases(candidate_window(a, True, False))
    assert result["phase_distances"] == [18, 36, 18]
    assert result["stationary_offsets"] == [7]
    assert result["travel"] == 72 and result["settled"]


@pytest.mark.parametrize("field", ["frame", "dt", "mode", "third", "mount", "keys"])
def test_invalid_candidate(field):
    a = tracking()
    a[field][30] += 1
    with pytest.raises(ValueError):
        candidate_window(a, True, False)
