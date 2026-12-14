"""Test clock recovery on the timestamps used for optical measurements."""

import numpy as np
import pytest

from tools.motion_lab.landmarks import intervals


@pytest.mark.parametrize("rates", [[90, 180], [80, 240], [240, 80], [120], [30], [144]])
def test_steady_velocity_with_rounded_stamps(rates):
    dt = np.resize(1 / np.asarray(rates, float), 50)
    fps = 1 / np.mean(dt)
    frames = [{"time": round(t, 3)} for t in np.cumsum([142.245, *dt])]
    scale = intervals(frames, {"fps": fps, "rates": rates if len(rates) > 1 else []})
    # Scenery moves at 600 px/s. The source frames take turns moving by
    # 2.5 and 7.5 px for the 240/80 cycle, but the velocity stays constant.
    np.testing.assert_allclose(600 * dt / scale, 600 / fps)


def test_rejects_dropped_or_ambiguous_intervals():
    for rates, stamps in [
        ([90, 180], [0, 0.011, 0.022]),
        ([119, 121], [0, 0.008, 0.017]),
        ([120], [0, 0.008, 0.025]),
    ]:
        with pytest.raises(ValueError, match="clock"):
            intervals([{"time": t} for t in stamps], {"fps": 120, "rates": rates})
