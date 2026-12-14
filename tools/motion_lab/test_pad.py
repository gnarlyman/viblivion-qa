"""Exercise real and missing controller transitions without a GPU."""

import numpy as np
import pytest

from tools.motion_lab import pad
from tools.motion_lab.coverage import pad_notes


@pytest.mark.parametrize("action", pad.ROUTES)
@pytest.mark.parametrize("fps", [30, 60, 120, 144, 240])
def test_script(action, fps):
    n = round(1.2 * fps)
    events = pad.commands(action, n, fps)
    assert events.pop(0) == (-round(0.5 * fps), "pad_axis 0 0")
    state = np.zeros((n + 2, 4), dtype=int)
    for frame, cmd in events:
        verb, axis, value = cmd.split()
        assert verb == "pad_axis" and 0 <= frame <= n
        state[frame + 1 :, int(axis)] = int(value)
    assert not state[-1].any()
    np.testing.assert_array_equal(pad.expected(action, n)[0], state)


@pytest.mark.parametrize(
    "action,axis,levels",
    [
        ("pad_gait", 1, [-89, -91, -89]),
        ("pad_fine", 2, [2, -2]),
        ("pad_flat", 1, [-100, -100]),
        ("pad_flat", 2, [63, -63]),
    ],
)
def test_game_axes(action, axis, levels):
    raw, adjusted = pad.expected(action, 36)
    np.testing.assert_array_equal(adjusted[1:-1, axis], np.repeat(levels, 36 // len(levels)))
    poses = dict(pad=np.ones(38), keys=0, dx=0, dy=0)
    poses.update(zip(("lx", "ly", "rx", "ry"), (raw * [1, -1, 1, -1]).T, strict=True))
    poses.update(zip(("joyX", "joyY", "lookX", "lookY"), adjusted.T, strict=True))
    np.testing.assert_array_equal(pad.validate_input(action, poses), adjusted[1:-1])
    with pytest.raises(ValueError, match="mixed"):
        pad.validate_input(action, dict(poses, dx=1))
    with pytest.raises(ValueError, match="Raw"):
        pad.validate_input(action, dict(poses, lx=np.ones(38)))
    with pytest.raises(ValueError, match="Gameplay"):
        pad.validate_input(action, dict(poses, lookY=np.ones(38)))


def test_partial_frame():
    # 50 ms of ramp ending at 1 and another 50 ms at full speed.
    a, b = pad.ramp_integral([0.35, 0.45])
    assert b - a == pytest.approx(0.05 * (0.9375 + 1) / 2 + 0.05)
    assert pad.ramp_integral(0.6) == pytest.approx(0.5)
    assert pad.ramp_integral(0.6, 0) == pytest.approx(0.6)


def test_first_and_reversed_turn():
    dt = np.tile([1 / 80, 1 / 240], 72)
    axis = np.repeat([63, -63], 72)
    delta = 0.03 * axis * np.diff(pad.ramp_integral(np.r_[0, np.cumsum(dt)]))
    body = np.cumsum(np.r_[0, delta, 0])
    view = body.copy()
    flow = -np.sign(axis)

    def measure():
        poses = dict(dt=np.r_[0, dt, 0], yaw=body, r01=np.sin(view), r11=np.cos(view))
        return dict(run_mismatches=0, airborne=0, **pad.look_metrics(poses, axis, flow, False))

    r = measure()
    assert not pad_notes(r)
    assert r["first_leg_deg"] == pytest.approx(np.degrees(0.945))
    assert r["end_deg"] == pytest.approx(np.degrees(-0.189))
    view[73] = view[72]
    flow[0] = 0
    late = measure()
    assert late["turns"][1]["camera_delay"] == 1
    assert late["turns"][0]["image_delay"] == 1
    assert len(pad_notes(late)) == 3
    view[73] = np.nan
    with pytest.raises(ValueError, match="Non-finite"):
        measure()
    assert pad_notes(None)
    assert pad_notes(dict(r, peak_error_deg=0.1))
    assert pad_notes(dict(r, release_step_deg=0.01))
    assert pad_notes(dict(r, stops=1))


def test_neutral_release():
    names = "frame pad dt x y lx ly rx ry joyX joyY lookX lookY keys dx dy".split()
    tail = np.zeros(6, dtype=[(name, float) for name in names])
    tail["frame"] = np.arange(6)
    tail["pad"] = 1
    tail["lx"][0] = 18000
    tail["dt"] = 1 / 30
    tail["x"] = [0, 2, 3, 3, 3, 3]
    r = pad.release_metrics(tail)
    assert r["distance"] == 3 and r["stopped"] and not r["restarts"]
    assert r["last_move_ms"] == pytest.approx(2000 / 30)
    tail["x"][-1] = 4
    r = pad.release_metrics(tail)
    assert not r["stopped"] and r["restarts"] == 1
    tail["rx"][-1] = 1
    with pytest.raises(ValueError, match="Unexpected input"):
        pad.release_metrics(tail)
