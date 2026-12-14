"""Turn duration from simulation intervals, including split frames."""

import pytest

from tools.motion_lab.release import handoff


def sequence(dt, count, side="left"):
    return [
        dict(
            dt=t,
            flags=(16 if side == "left" else 32) if i < count else 0,
            clip="handtohandturn" + side + ".kf" if i < count else "idle.kf",
            blend=9 if i < count else 0,
        )
        for i, t in enumerate(dt)
    ]


@pytest.mark.parametrize("rate,pick", [(60, 4), (120, 8), (144, 10), (240, 16)])
def test_switch_boundary(rate, pick):
    result = handoff(sequence([1 / rate] * (pick + 5), pick), "left")
    assert result["nearest"] and result["blend"] == 9
    assert result["switch_ms"] == pytest.approx(1000 * pick / rate)


def test_slow_frame_mouse_edge():
    # The last held 30 Hz frame has two 60 Hz simulation passes.
    dt = [1 / 60] * 12
    assert not handoff(sequence(dt, 3, "right"), "right")["nearest"]
    assert handoff(sequence(dt, 4, "right"), "right")["nearest"]


def test_variable_and_retail_intervals():
    for dt, n in [([0.016, 0.017, 0.017] * 4, 4), ([1 / 80, 1 / 240] * 10, 8), ([1 / 240, 1 / 80] * 10, 8)]:
        assert handoff(sequence(dt, n), "left")["nearest"]
        assert not handoff(sequence(dt, n + 1), "left")["nearest"]


def test_grace_uses_configured_minimum():
    assert handoff(sequence([1 / 120] * 24, 14), "left", minimum=0.15)["nearest"]


def test_incomplete_or_unrelated_motion_cannot_pass():
    s = sequence([1 / 60] * 10, 4)
    s[3]["flags"] = 0
    with pytest.raises(ValueError, match="flags"):
        handoff(s, "left")
    s[3]["clip"] = "idle.kf"
    s[5]["clip"] = "turnleft.kf"
    with pytest.raises(ValueError, match="interrupted"):
        handoff(s, "left")
    with pytest.raises(ValueError, match="intervals"):
        handoff([], "left")


def test_mouse_delta_is_applied_once_even_during_a_slow_frame():
    import numpy as np

    from tools.motion_lab.release import check_mouse

    x = np.array([0, 24, 12, 3, 9])
    angle = 6.25 + x.cumsum() * 0.002
    traces = dict(dx=x, dt=x / 720, yaw=angle % (2 * np.pi), r01=np.sin(angle), r11=np.cos(angle))
    frames = [dict(same_luma=False, flow=[-1, 0])] * 4
    assert check_mouse(traces, frames) < 1e-6
    with pytest.raises(ValueError, match="screen motion"):
        check_mouse(traces, [dict(same_luma=True, flow=None), *frames[1:]])
    with pytest.raises(ValueError, match="exactly once"):
        check_mouse(dict(traces, yaw=angle + x[1] * 0.002 * (x > 0)), frames)
    with pytest.raises(ValueError, match="counts"):
        check_mouse(dict(traces, dx=np.array([0, 12, 24, 3, 9])), frames)
