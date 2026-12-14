"""Direction changes in consecutive captured frames on a straight road."""

import numpy as np
import pytest

from tools.motion_lab.reversal import crossing

OUT = (-0.2, 0.2)
IN = (0.2, -0.2)
DRIFT = (0.02, -0.02)


def detect(steps):
    return crossing(np.array(steps), np.arange(101, 101 + len(steps)))


def test_first_sustained_inward_frame():
    assert detect([OUT, OUT, IN, DRIFT, OUT, DRIFT, IN, IN]) == (105, 107)


@pytest.mark.parametrize(
    "steps",
    [
        [OUT, OUT, IN],
        [OUT, OUT, IN, DRIFT, IN],
        [OUT, OUT, (0.2, 0.2), (0.2, 0.2)],
        [OUT, IN, IN],
        [OUT, OUT, IN, IN, OUT],
    ],
)
def test_reject_unconfirmed_or_ambiguous_turn(steps):
    with pytest.raises(ValueError):
        detect(steps)
