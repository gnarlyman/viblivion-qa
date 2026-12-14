"""Input edge handling including modes that respond after release."""

import numpy as np
import pytest

from tools.motion_lab.coverage import notes
from tools.motion_lab.response import key_track, transitions


def poses(keys):
    v = np.zeros(len(keys) + 1, dtype=[(k, "d") for k in ("frame", "keys", "yaw", "x", "cx")])
    v["frame"] = np.arange(len(v))
    v["keys"][1:] = keys
    v["yaw"] = -np.pi / 2
    return v


@pytest.mark.parametrize("fps,count", [(30, 6), (60, 5), (120, 5), (144, 5), (240, 5)])
@pytest.mark.parametrize("lag", [0, 1])
def test_taps_including_last_release(fps, count, lag):
    n = round(fps * 1.2)
    press = np.arange(0, n, fps // 4)
    masks = np.zeros(n + 4, dtype=int)
    masks[press] = 1
    v = poses(masks)
    v["cx"][1:] = v["x"][1:] = -np.cumsum(np.roll(masks, lag))
    result = transitions(v, masks, "tap", 20, fps, n)
    assert result["path"] == count
    assert result["settled_after_frames"] == lag
    assert [edge["actor_delay"] for edge in result["edges"][::2]] == [lag] * count


def test_reverse_at_release_and_delayed_camera():
    masks = key_track(
        "IN f=1 rel=20 kbd dik=0x10 sc=20 down\n"
        "IN f=2 rel=21 kbd dik=0x10 sc=20 up\n"
        "IN f=3 rel=22 kbd dik=0x1F sc=22 down\n"
        "IN f=5 rel=24 kbd dik=0x1F sc=22 up\n",
        20,
        26,
    )
    v = poses(masks)
    v["x"] = [0, -1, -2, -1, 0, 0, 0, 0]
    v["cx"] = [0, -1, -2, -3, -2, -1, 0, 0]
    reverse = transitions(v, masks, "auto", 20, 60, 4)["edges"][2]
    assert reverse["actor_delay"] == 0
    assert reverse["camera_direction_delay"] == 1
    v["keys"][3] = 0
    with pytest.raises(ValueError, match="disagree"):
        transitions(v, masks, "auto", 20, 60, 4)


def test_curb_is_not_a_level_turn():
    s = dict(
        active_flags=["run", "jump"],
        samples=144,
        fps=120,
        start_label=4787,
        end_label=4931,
        dx_zero=0,
        missing_flow=0,
        actor_z_span=40,
        actor_xy_distance=910,
        dx_total=864,
    )
    assert notes(s, dict(action="run_turn", fixture="flat_turn")) == ["running turn left level ground"]
    assert notes(s, dict(action="run_turn")) == ["airborne during turn / check obstacle contact"]
    s.update(active_flags=["run"], actor_z_span=0)
    assert not notes(s, dict(action="run_turn", fixture="flat_turn"))


def test_full_arc_uses_scheduled_duration():
    case = dict(action="run_turn", fixture="flat_turn")
    s = dict(
        active_flags=["run"],
        samples=172,
        fps=144,
        start_label=5745,
        end_label=5917,
        dx_zero=0,
        missing_flow=0,
        actor_z_span=0,
        actor_xy_distance=1150,
        dx_total=860,
    )
    assert not notes(s, case)
    for change in [
        dict(samples=171),
        dict(dx_total=859),
        dict(dx_zero=1),
        dict(end_label=5916, samples=171, dx_total=855),
    ]:
        assert notes({**s, **change}, case) == ["full running arc unconfirmed"]
