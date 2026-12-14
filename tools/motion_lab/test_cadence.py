import numpy as np
import pytest

from tools.motion_lab.cadence import clock_profile, common_path


@pytest.mark.parametrize("fps", [20, 24, 30, 40, 60, 120, 144, 240])
def test_one_second_checks_every_world_update(fps):
    times = np.arange(fps + 1) / fps
    samples = np.zeros(fps, dtype=[(k, "f8") for k in ("dt", "ticks", "executed")])
    samples["dt"] = np.diff(times)
    samples["ticks"] = samples["executed"] = np.diff(np.rint(60 * times))
    assert clock_profile(samples, times, fps)["world_steps"] == 60
    # An early tick and a skipped tick can preserve the total.
    samples["executed"][0] += 1
    samples["executed"][-1] -= 1
    with pytest.raises(ValueError, match="world updates"):
        clock_profile(samples, times, fps)
    with pytest.raises(ValueError, match="one second"):
        clock_profile(samples[:-1], times[:-1], fps)


def test_shared_positions_include_interior_and_endpoint():
    a = np.zeros((61, 2))
    b = np.zeros((25, 2))
    b[1] = 100  # no real 60 FPS sample here
    b[2] = [3, 4]
    b[-1] = [0, -3]
    assert common_path(a, b) == dict(common_samples=13, max_xy=5, final_xy=3)
    b[0] = 1
    with pytest.raises(ValueError, match="starting positions"):
        common_path(a, b)
