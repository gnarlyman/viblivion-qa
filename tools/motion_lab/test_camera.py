"""Treat the measured chase state and the screen response as separate checks."""

import numpy as np
import pytest

from tools.motion_lab.camera import check_cast, check_gate_turn, open_path_dip, radius_bound, turn_response


def test_offline_radius_bound_uses_elapsed_time():
    elapsed = np.array([0.02, 0.05, 0.1])
    clearance = np.array([182, 100, 90])
    r = radius_bound(clearance, elapsed, 182, elapsed * 300)
    assert r["bound"] == 115
    assert r["limiting_pair"] == 2
    assert r["minimum_peak_speed_from_full"] == pytest.approx(1640)
    with pytest.raises(ValueError, match="timeline"):
        radius_bound(clearance, elapsed[::-1], 182, elapsed * 300)


def test_dip_requires_both_sides_of_a_valley_in_the_same_clear_window():
    r = np.array([140, 95, 110, 60, 150, 98, 165, 32])
    assert open_path_dip(r, np.ones(len(r), bool)) == (80, 3)
    assert open_path_dip(r, r > 60) == (52, 5)
    assert open_path_dip(r, r > 100) == (0, None)
    assert open_path_dip(r, r < 0) == (0, None)


def test_turn_back_checks_input_and_phase():
    a = np.zeros(288, dtype=[(k, float) for k in "dt dx dy keys x y".split()])
    a["keys"] = 2
    a["x"] = np.arange(len(a))
    a["dt"] = np.resize([1 / 80, 1 / 240], len(a))
    a["dx"] = np.resize([9, 3], len(a))
    a["dx"][144:] *= -1
    check_gate_turn("gate_slide_back", a, 120)
    with pytest.raises(ValueError, match="movement"):
        check_gate_turn("gate_turn_back", a, 120)
    with pytest.raises(ValueError, match="timing"):
        check_gate_turn("gate_slide_long", a, 120)
    a["dt"] = np.roll(a["dt"], 1)
    with pytest.raises(ValueError, match="timing"):
        check_gate_turn("gate_slide_back", a, 120)


def test_response():
    first, second = turn_response(
        [1, 1, -1, -1, -1], np.array([0.01, 0.01, 0.01, 0, -0.01]), [-1, -1, -1, 1, 1]
    )
    assert first["camera_delay"] == first["image_delay"] == 0
    assert second["camera_delay"] == 2 and second["image_delay"] == 1
    assert second["opposed"] == second["held"] == 1


def test_missing_pair_does_not_certify_delay():
    result = turn_response(np.array([1, 1]), np.array([0, 0]), [None, -2])[0]
    assert result["image_delay"] is None and result["camera_delay"] is None
    assert result["image_missing"] == 1


def samples():
    a = np.zeros(5, dtype=[(k, float) for k in "cx cy cz frame third dt vanity".split()])
    b = np.zeros(
        5,
        dtype=[
            (k, float)
            for k in (
                "px py pz ax ay az frame sampled snap dt before after desired hit "
                "clearance zoom minDist maxDist fade"
            ).split()
        ],
    )
    a["frame"] = b["frame"] = np.arange(5)
    a["third"] = b["sampled"] = 1
    a["dt"] = b["dt"] = 1 / 60
    b["desired"] = 182
    b["clearance"] = [182, 182, 51, 182, 182]
    b["hit"] = [0, 1, 1, 0, 0]
    b["before"] = [182, 182, 182, 51, 56]
    b["after"] = b["px"] = a["cx"] = [182, 182, 51, 56, 61]
    b["zoom"] = 5
    b["minDist"] = 30
    b["maxDist"] = 600
    return a, b


def test_cast_recovery():
    result = check_cast(*samples())
    assert result["raw_hits"] == 2 and result["shortened"] == 1
    assert result["max_expansion"] == 5
    assert result["largest_pull_in"] == 131 and result["pair_end"] == 2
    assert result["clipped_at_peak"]
    assert result["mean_radius_fraction"] == pytest.approx((182 + 51 + 56 + 61) / (4 * 182))
    assert result["center_clear_seconds"] == pytest.approx(3 / 60)
    assert result["margin_while_clear_seconds"] == 0
    assert result["expanding_while_clear_seconds"] == pytest.approx(2 / 60)
    assert result["peak_pull_speed"] == pytest.approx(131 * 60)
    assert result["peak_speed_change"] == pytest.approx(136 * 60)


def test_margin_cost_on_uneven_frames():
    import numpy.lib.recfunctions as rf

    a, b = samples()
    a["dt"] = b["dt"] = [1 / 60, 1 / 80, 1 / 240, 1 / 80, 1 / 240]
    b = rf.append_fields(b, ["center", "probes"], [b["desired"], np.ones(5)], usemask=False)
    m = check_cast(a, b)
    assert m["margin_while_clear_seconds"] == pytest.approx(1 / 240)
    assert m["expanding_while_clear_seconds"] == pytest.approx(1 / 60)
    assert m["mean_radius_fraction"] == pytest.approx((182 * 3 + 51 + 56 * 3 + 61) / (8 * 182))


@pytest.mark.parametrize(
    "field", ["frame", "px", "before", "after", "dt", "snap", "sampled", "hit", "clearance"]
)
def test_reject_broken_camera_trace(field):
    a, b = samples()
    b[field][2] = 0 if b[field][2] else 1
    with pytest.raises(ValueError):
        check_cast(a, b)


def test_multiple_camera_updates_per_render():
    v, c = samples()
    v = v[::2].copy()
    v["frame"] = [0, 1, 2]
    v["dt"][1:] = 1 / 30
    c["frame"] = [0, 1, 1, 2, 2]
    result = check_cast(v, c)
    assert result["passes"] == 4 and result["max_expansion"] == 10
    c["dt"][2] = 1 / 30
    with pytest.raises(ValueError, match="clock"):
        check_cast(v, c)


def test_margin_respects_center():
    import numpy.lib.recfunctions as rf

    a, b = samples()
    b = rf.append_fields(b, ["center", "probes"], [b["clearance"] + 10, np.ones(5)], usemask=False)
    assert check_cast(a, b)["max_margin"] == 10
    b["center"][2] = 50
    with pytest.raises(ValueError, match="exceeded original"):
        check_cast(a, b)


def test_camera_review_flags():
    from tools.motion_lab.coverage import camera_notes

    assert camera_notes(None)
    result = check_cast(*samples())
    assert len(camera_notes(result)) == 1
    result["turns"] = turn_response([1, -1], np.array([0.01, 0.01]), [-1, None])
    assert len(camera_notes(result)) == 3
