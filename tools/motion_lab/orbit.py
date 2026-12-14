"""Measure manual orbit separately from player yaw and from camera return."""

import argparse
import json
import os
import sqlite3
from pathlib import Path

import numpy as np


def angles(a):
    # Use the screen-right axis to distinguish a real roll from a
    # vanishing horizontal component when looking straight up/down.
    yaw = np.unwrap(np.arctan2(-a["r10"], a["r00"]))
    pitch = np.arctan2(-a["r21"], np.hypot(a["r01"], a["r11"]))
    return np.degrees(np.column_stack([yaw, pitch]))


def exit_response(a, release, end, action):
    """Check where the last free-look pulse and the first two gameplay pulses went."""
    pitch = action in ("orbit_exit_pitch", "orbit_exit_limit", "orbit_exit_up")
    side = action == "orbit_exit_side"
    axis = int(pitch)
    body = np.degrees(np.column_stack([np.unwrap(a["yaw"]), a["pitch"]]))
    view = angles(a)
    signal = a["dy" if pitch else "dx"]
    pulses = signal[release - 1 : release + 2]
    upward = action == "orbit_exit_up"
    expected = np.array([4, 48 if action == "orbit_exit_limit" or upward else 9, 5]) * (
        -1 if side or upward else 1
    )
    if not np.array_equal(pulses, expected):
        raise ValueError("Release pulses were not delivered exactly once")
    if np.any(a["dx" if pitch else "dy"][release - 1 : release + 2]):
        raise ValueError("Unexpected second mouse axis")
    motion = np.array(a["keys"][release - 1 : release + 2], dtype=int)
    mask = 8 if side else 1 if action == "orbit_exit_walk" else 0
    if not np.array_equal(motion, np.array([128 | mask, mask, mask])):
        raise ValueError("Locomotion changed at release")
    if mask and np.any(
        np.hypot(np.diff(a["x"][release - 2 : release + 2]), np.diff(a["y"][release - 2 : release + 2]))
        < 0.001
    ):
        raise ValueError("Movement stopped at release")
    # Compare the pulse received on release to a normal gameplay pulse
    # on the next frame, independent of the sensitivity setting.
    steps = np.diff(body[release - 2 : release + 2, axis])
    gain = steps[2] / pulses[2]
    if gain <= 0 or abs(steps[0]) > 0.001:
        raise ValueError("Expected free look before release and normal input afterward")
    residual = (view - body + 180) % 360 - 180
    pre = residual[release - 1]
    elapsed = np.cumsum(a["dt"][release : end + 1])
    remaining = np.maximum(0, 1 - 2 * elapsed)
    expected_offset = pre[None, :] * (remaining**2 * (3 - 2 * remaining))[:, None]
    tilt = body[release : end + 1, 1]
    expected_offset[:, 1] = np.clip(tilt + expected_offset[:, 1], -90, 90) - tilt
    error = (residual[release : end + 1] - expected_offset + 180) % 360 - 180
    # Near a pitch pole, apparent yaw can flip 180 degrees. Also
    # measure the physical angle between adjacent camera directions.
    rays = np.column_stack([a[k] for k in ("r01", "r11", "r21")])[release - 1 : end + 1]
    sweep = np.degrees(
        np.arctan2(np.linalg.norm(np.cross(rays[:-1], rays[1:]), axis=1), (rays[:-1] * rays[1:]).sum(axis=1))
    )
    return dict(
        pulses=pulses.tolist(),
        body_steps_deg=steps.tolist(),
        expected_release_deg=float(gain * pulses[1]),
        release_input_error_deg=float(abs(steps[1] - gain * pulses[1])),
        peak_offset_error_deg=np.max(abs(error), axis=0).tolist(),
        peak_forward_step_deg=float(max(sweep)),
        first_forward_step_deg=float(sweep[0]),
        peak_heading_step_deg=float(max(abs(np.diff(view[release - 1 : end + 1, 0])))),
        end_relative_deg=residual[end].tolist(),
    )


def measure(a, fps, case):
    # Bound the window by R, including intentional pauses before mouse input.
    held = np.flatnonzero(a["keys"].astype(int) & 128)
    manual = np.flatnonzero(a["vanity"])
    if not len(held) or not len(manual) or len(manual) != manual[-1] - manual[0] + 1:
        raise ValueError("Expected a single manual orbit")
    start, first, release = held[0], manual[0], manual[-1] + 1
    if not start < first < release == held[-1] + 1:
        raise ValueError("Manual mode did not align with held R")
    if not np.all(a["mode"][start : release + 1] == case["mode"]):
        raise ValueError("Unexpected physics clock")
    end = release + round(0.5 * fps)
    if len(a) <= end or not np.all(np.diff(a["frame"][start - 1 : end + 1]) == 1):
        raise ValueError("Missing pose samples")
    if case["view"] not in ("fp", "tp") or np.any(a["third"][start - 1 : end + 1] != (case["view"] == "tp")):
        raise ValueError("Unexpected player perspective during free look")
    axis = (
        1 if case["action"] in ("orbit_pitch", "orbit_exit_pitch", "orbit_exit_limit", "orbit_exit_up") else 0
    )
    signal = a["dy" if axis else "dx"]
    look = np.flatnonzero(signal[first + 1 : release]) + first + 1
    if not len(look):
        raise ValueError("No free-look input")
    path = angles(a)
    change = np.diff(path, axis=0, prepend=path[:1])
    cam = np.column_stack([a[c] for c in ("cx", "cy", "cz")])
    distances = np.linalg.norm(np.diff(cam, axis=0, prepend=cam[:1]), axis=1)
    counts = float(signal[look].sum())
    expected = {
        "orbit_hold": 120,
        "orbit_left": -120,
        "orbit_pitch": 60,
        "orbit_walk": 120,
        "orbit_back": 360,
        "orbit_exit_walk": 124,
        "orbit_exit_side": -124,
        "orbit_exit_pitch": 64,
        "orbit_exit_limit": 499,
        "orbit_exit_up": -547,
        "orbit_exit_yaw": 124,
    }
    action = case["action"]
    if action in expected and (counts != expected[action] or np.any(signal[start : first + 1])):
        raise ValueError("Wrong mouse displacement or timing")
    xy = np.column_stack([a["x"], a["y"]])
    travel = float(np.linalg.norm(xy[release] - xy[start]))
    if action == "orbit_walk" and travel < 1:
        raise ValueError("Character did not walk")
    gain = change[look, axis] / signal[look]
    # Nominal horizontal and vertical displacement at the Retail 60 FPS settings.
    ref = 1 / 6 if axis else 0.5
    response = np.flatnonzero(abs(change[look[0] : release, axis]) > 1e-5)
    # Continue through the full return, including the last free-look pose.
    # Unwrap first so crossing north cannot masquerade as a full turn.
    returning = slice(release - 1, end + 1)
    steps = np.diff(path[returning, 0])
    residual = abs((path[returning, 0] - np.degrees(a["yaw"][returning]) + 180) % 360 - 180)
    elapsed = np.cumsum(a["dt"][release : end + 1])
    outside = np.flatnonzero(residual > 1.0)
    settle = 0 if not len(outside) else float(elapsed[outside[-1]]) if outside[-1] < len(elapsed) else None
    # Allow the engine's small look-at matrix rounding near the target.
    reversals = int(np.sum(np.diff(residual) > 0.01))
    return dict(
        exit=exit_response(a, release, end, action) if action.startswith("orbit_exit_") else None,
        recenter_within_degree_s=settle,
        return_yaw_reversals=reversals,
        peak_yaw_step_deg=float(np.max(abs(steps))),
        peak_yaw_step_change_deg=float(np.max(abs(np.diff(steps)))),
        peak_return_units=float(np.max(distances[release : end + 1])),
        entry_frame=int(a["frame"][first]),
        release_frame=int(a["frame"][release]),
        entry_yaw_pitch_deg=change[first].tolist(),
        release_yaw_pitch_deg=change[release].tolist(),
        entry_units=float(distances[first]),
        release_units=float(distances[release]),
        end_error_deg=float(
            np.degrees(np.arccos(np.clip(np.cos(np.radians(path[end, 0]) - a["yaw"][end]), -1, 1)))
        ),
        delay_frames=int(response[0]) if len(response) else None,
        input_counts=counts,
        angle_deg=float(change[look, axis].sum()),
        worst_gain_error=float(np.max(abs(gain - ref))),
        wrong_way=int(np.sum(gain <= 0)),
        walk_distance=travel,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ids", type=int, nargs="+")
    p = Path(os.environ["VIBQA_HOME"])
    db = sqlite3.connect((p / "db/vibqa.sqlite").as_uri() + "?mode=ro", uri=True)
    for i in parser.parse_args().ids:
        build, status = db.execute("select build_id,status from runs where id=?", (i,)).fetchone()
        if status != "ok":
            raise ValueError(f"Run {i} is {status}")
        m = json.loads((p / f"artifacts/vib_run_{i}/manifest.json").read_text())
        case = m["harness_shots_encoding"]["motion"]
        if not case["action"].startswith("orbit"):
            continue
        a = np.genfromtxt(p / f"traces/vib_run_{i}.csv", names=True, delimiter=",")
        row = dict(
            run=i, build=build, fps=m["shim_fps"], case=case["action"], mode=case["mode"], view=case["view"]
        )
        row.update(measure(a, row["fps"], case))
        (p / f"motion/orbit-{i}.json").write_text(json.dumps(row, allow_nan=False, indent=2))
        print(
            i,
            row["fps"],
            row["mode"],
            row["case"],
            *[
                round(row[k], 3)
                for k in ("angle_deg", "entry_units", "release_units", "end_error_deg", "wrong_way")
            ],
        )
    db.close()


if __name__ == "__main__":
    main()
