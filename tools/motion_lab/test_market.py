"""Regression checks for the moving-actor measurements."""

from pathlib import Path

import numpy as np
import pytest

from tools.motion_lab.coverage import market_notes
from tools.motion_lab.market import check_clock, project, relative_motion, stats
from tools.motion_lab.terrain import stage


def test_actor_relative_motion():
    # Same actor travel, once on alternate frames and once on every frame.
    camera = np.arange(7)
    valid = np.ones(7, dtype=bool)
    for travel, count in [(camera * 2, 0), (camera // 2 * 4, 3)]:
        result = relative_motion(travel - camera, valid)
        assert result == dict(intervals=6, backward=count, holds=0)
        assert stats(travel[:, None], valid)["holds"] == count


def test_no_bridging_across_unseen_frames():
    valid = np.array([True, True, False, True, True])
    assert relative_motion(np.array([0, 2, 1, 0, 1]), valid) == dict(intervals=2, backward=0, holds=0)
    assert stats(np.zeros((5, 3)), valid)["median_change"] is None


def test_projection_axes():
    eye = np.zeros((3, 3))
    right = np.tile([1, 0, 0], (3, 1))
    forward = np.tile([0, 1, 0], (3, 1))
    xy, depth, _ = project(eye, right, forward, np.array([[0, 10, 0], [1, 10, 1], [0, -10, 0]]))
    assert np.allclose(xy[0], [320, 240])
    assert xy[1, 0] > 320 and xy[1, 1] < 240
    assert depth[-1] < 0


@pytest.mark.parametrize("name", ["street", "sprint", "stop", "observe"])
def test_travel_setup(name):
    script = stage(Path(__file__).with_name("bridge.txt").read_text(), "market_" + name)
    frames = [int(s.split()[0]) for s in script.splitlines() if s[:1].isdigit()]
    assert frames == sorted(frames)
    assert (
        script.index("prid 00085E49")
        < script.index("prid 0001FDDA")
        < script.index("AddScriptPackage 00085E4D")
    )
    assert script.count("SetPos Z 3512") == 2
    assert "3240 key_down 0x1E\n3312 key_up 0x1E" in script


def test_clock_accepts_quantization_but_rejects_drift():
    check_clock(np.tile([0.016, 0.017, 0.017], 24), 60)
    check_clock(np.full(144, 1 / 120), 120)
    for dt in (np.full(72, 0.017), np.array([1 / 120, 1 / 60]), np.array([np.nan])):
        with pytest.raises(ValueError, match="frame time"):
            check_clock(dt, 60 if len(dt) == 72 else 120)


def test_no_false_clear_for_failed_staging():
    case = {"fixture": "market_sprint"}
    assert market_notes(case, None)
    assert market_notes(case, {"visible": 8})
    metrics = {"visible": 0, "cloth": {"triples": 0}}
    assert market_notes(case, metrics)
    metrics.update(visible=12, cloth={"triples": 8})
    assert market_notes(case, metrics) == ["overtake not verified"]
    metrics.update(crosses_player=True)
    assert not market_notes(case, metrics)
    metrics.update(relative={"backward": 3}, visible_draw={"holds": 2})
    assert len(market_notes(case, metrics)) == 2


@pytest.mark.parametrize("cycle", [[90, 180], [80, 240]])
def test_jitter_normalizes_motion_without_hiding_real_holds(cycle):
    intervals = np.tile(120 / np.asarray(cycle), 6)
    points = np.cumsum(intervals)[:, None]
    seen = np.ones(len(points), dtype=bool)
    assert stats(points, seen)["median_change"] > 0.5
    normalized = stats(points, seen, intervals)
    assert normalized["p95_change"] < 1e-10 and not normalized["holds"]
    points[5] = points[4]
    assert stats(points, seen, intervals)["holds"] == 1
    with pytest.raises(ValueError, match="interval"):
        stats(points, seen, intervals[1:])
