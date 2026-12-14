"""Frame-indexed SDL controller tests. Axis order is LX, LY, RX, RY."""

import argparse
import csv
import json
import os
import re
from pathlib import Path

import numpy as np

if __package__:
    from . import camera, directions, stop
else:
    import camera
    import directions
    import stop

SETTINGS = {
    "Controls:" + k: v
    for k, v in {
        "bUse Joystick": "1",
        "bAnalogMovement": "1",
        "iJoystickMoveLeftRight": "1",
        "iJoystickMoveFrontBack": "2",
        "iJoystickLookLeftRight": "3",
        "iJoystickLookUpDown": "6",
        "fJoystickMoveLRMult": "0.97",
        "fJoystickMoveFBMult": "0.97",
        "fJoystickLookLRMult": "0.25",
        "fJoystickLookUDMult": "0.15",
        "fJoystickLookSensitivity": "0.002",
        "bInvertYValues": "0",
        "fJoystickLookAccelStart": "0.5",
        "fJoystickLookAccelTime": "0.4",
    }.items()
}

NEUTRAL = (0, 0, 0, 0)
# Each leg holds the stick for an equal fraction of the capture.
ROUTES = {
    "pad_turn": [(0, 0, 22000, 0), (0, 0, -22000, 0)],
    "pad_fine": [(0, 0, 4000, 0), (0, 0, -4000, 0)],
    "pad_pitch": [(0, 0, 0, -18000), (0, 0, 0, 18000)],
    "pad_arc": [(0, -18000, 22000, 0), (0, -18000, -22000, 0)],
    "pad_run": [(0, -32767, 22000, 0), (0, -32767, -22000, 0)],
    "pad_strafe": [(-18000, 0, 0, 0), (18000, 0, 0, 0)],
    "pad_diagonal": [(20000, -20000, 0, 0), (-20000, -20000, 0, 0)],
    "pad_gait": [(0, -29500, 0, 0), (0, -30200, 0, 0), (0, -29500, 0, 0)],
}
ROUTES["pad_flat"] = ROUTES["pad_run"]


def commands(action, length, fps):
    legs = ROUTES[action]
    # Attach while the player is idle, after setup and before recording.
    events = [(-round(0.5 * fps), "pad_axis 0 0")]
    last = NEUTRAL
    for i, state in enumerate([*legs, NEUTRAL]):
        frame = round(length * i / len(legs))
        for k, value in enumerate(state):
            if last[k] != value:
                events.append((frame, f"pad_axis {k} {value}"))
        last = state
    return events


def expected(action, length):
    """Independently expand each hold, including idle samples on either side."""
    legs = ROUTES[action]
    raw = np.zeros((length + 2, 4), dtype=int)
    for i, axes in enumerate(legs):
        start = round(length * i / len(legs))
        end = round(length * (i + 1) / len(legs))
        raw[start + 1 : end + 1] = axes
    # InputSDL uses a 10% dead zone per axis and rounds to the nearest integer.
    scaled = np.maximum(0, (abs(raw) / 32767 - 0.1) / 0.9)
    effective = np.sign(raw) * np.floor(scaled * 100 + 0.5)
    return raw, effective


def validate_input(action, poses):
    raw, effective = expected(action, len(poses["pad"]) - 2)
    if not np.all(poses["pad"]) or any(np.any(poses[k]) for k in ("keys", "dx", "dy")):
        raise ValueError("Missing controller or mixed input")
    state = np.column_stack([poses[k] for k in ("lx", "ly", "rx", "ry")])
    if not np.array_equal(raw, state * [1, -1, 1, -1]):
        raise ValueError("Raw controller mismatch")
    axes = np.column_stack([poses[k] for k in ("joyX", "joyY", "lookX", "lookY")])
    if not np.array_equal(effective, axes):
        raise ValueError("Gameplay axes mismatch")
    return axes[1:-1]


def ramp_integral(seconds, duration=0.4, start=0.5):
    """Integral of a linear sensitivity ramp followed by full sensitivity."""
    seconds = np.asarray(seconds)
    if duration <= 0:
        return seconds
    rising = np.minimum(seconds, duration)
    return seconds - (1 - start) * rising * (1 - rising / (2 * duration))


def look_metrics(poses, axis, flow, pitch):
    # The gain ramps only while the stick is held. These reversal fixtures
    # do not pass through neutral until after the second leg.
    if np.any(axis == 0):
        raise ValueError("Expected a continuous look")
    if pitch:
        body = poses["pitch"]
        view = np.arctan2(-poses["r21"], np.hypot(poses["r01"], poses["r11"]))
    else:
        body = np.unwrap(poses["yaw"])
        view = np.unwrap(np.arctan2(poses["r01"], poses["r11"]))
    if not np.isfinite([body, view]).all():
        raise ValueError("Non-finite turn pose")
    elapsed = np.r_[0, np.cumsum(poses["dt"][1:-1])]
    speed = axis * 60 * 0.002 * (0.15 if pitch else 0.25)
    ideal = np.cumsum(speed * np.diff(ramp_integral(elapsed)))
    actual = body[1:-1] - body[0]
    turns = camera.turn_response(axis, np.diff(view[:-1]), flow)
    valid = np.asarray(flow, dtype=float)
    projected = -valid * np.sign(axis)
    # Camera angles are accumulated in floats. Bound roundoff with one
    # float32 spacing per update, allowing for wraparound at 2*pi.
    tolerance = np.degrees(len(axis) * float(np.spacing(np.float32(2 * np.pi))))
    return dict(
        turns=turns,
        first_leg_deg=float(np.degrees(actual[turns[1]["offset"] - 1])),
        end_deg=float(np.degrees(actual[-1])),
        peak_error_deg=float(np.degrees(max(abs(actual - ideal)))),
        camera_step_error_deg=float(np.degrees(max(abs(np.diff(view) - np.diff(body))))),
        step_tolerance_deg=float(np.degrees(np.spacing(np.float32(2 * np.pi)))),
        tolerance_deg=float(tolerance),
        image_held_or_opposed=int(np.sum(~np.isfinite(projected) | (projected <= 0.04))),
        release_step_deg=float(np.degrees(body[-1] - body[-2])),
        body_held_or_opposed=int(np.sum(np.diff(body[:-1]) * axis <= 0)),
    )


def release_metrics(tail):
    """Start at the final held pose and follow the next 0.5 seconds."""
    if len(tail) < 3 or np.any(np.diff(tail["frame"]) != 1) or not np.all(tail["pad"]):
        raise ValueError("Incomplete controller release")
    neutral = tail[1:]
    for field in ("lx", "ly", "rx", "ry", "joyX", "joyY", "lookX", "lookY", "keys", "dx", "dy"):
        if np.any(neutral[field]):
            raise ValueError("Unexpected input after release")
    distance = np.hypot(np.diff(tail["x"]), np.diff(tail["y"]))
    elapsed = np.cumsum(neutral["dt"])
    if not np.isfinite([elapsed, distance]).all() or np.any(neutral["dt"] <= 0):
        raise ValueError("Invalid release sample")
    moving = np.flatnonzero(distance >= 0.001)
    return dict(
        distance=float(distance.sum()),
        last_move_ms=float(1000 * elapsed[moving[-1]]) if moving.size else 0.0,
        stopped=bool(np.all(distance[-2:] < 0.001)),
        restarts=int(np.sum((distance[:-1] < 0.001) & (distance[1:] >= 0.001))),
    )


def measure(home, run):
    recording = json.loads((home / f"motion/{run}.json").read_text())
    s = recording["summary"]
    folder = home / f"artifacts/vib_run_{run}"
    manifest = json.loads((folder / "manifest.json").read_text())
    case = manifest["harness_shots_encoding"]["motion"]
    action = case["action"]
    if any(manifest["harness_overrides"].get(k) != v for k, v in SETTINGS.items()):
        raise ValueError("Wrong controller settings")
    first, last = s["start_label"], s["end_label"]
    n = last - first
    if s.get("samples") != n or abs(n - s["fps"] * case.get("hold_seconds", 1.2)) >= 1:
        raise ValueError("Wrong input length")
    log = (folder / "shim.log").read_text(errors="replace")
    events = re.findall(r"IN f=\d+ rel=(\d+) pad axis=(\d+) value=(-?\d+) ok=(\d+)", log)
    scheduled = [(first + 1 + i, *map(int, e.split()[1:]), 1) for i, e in commands(action, n, s["fps"])]
    if "pad: virtual device index=0" not in log or [tuple(map(int, e)) for e in events] != scheduled:
        raise ValueError("Controller script or device mismatch")
    data = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    poses = data[(data["frame"] >= s["start"] - 1) & (data["frame"] <= s["start"] + n)]
    if len(poses) != n + 2 or np.any(np.diff(poses["frame"]) != 1):
        raise ValueError("Incomplete controller pose trace")
    if np.any(poses["third"] != int(case["view"] == "tp")) or np.any(poses["mode"] != case["mode"]):
        raise ValueError("Wrong camera or clock mode")
    axes = validate_input(action, poses)
    # The proxy samples on present. Match it to the drawn pose, so shifting
    # the entire controller trace by one frame cannot pass unnoticed.
    states = [json.loads(line) for line in (folder / "shim_state.jsonl").read_text().splitlines()]
    states = [r for r in states if first <= r["script_frame"] <= last + 1]
    if [r["script_frame"] for r in states] != list(range(first, last + 2)):
        raise ValueError("Missing present state")
    drawn = np.column_stack([poses[k] for k in ("x", "y", "z", "pitch", "yaw")])
    if not np.allclose(drawn, [r["pos"] + r["rot"] for r in states], rtol=0, atol=0.000002):
        raise ValueError("Controller pose and presentation disagree")
    rows = [r for r in recording["frames"] if first <= r["label"] <= last]
    if [r["label"] for r in rows] != list(range(first, last + 1)):
        raise ValueError("Missing captured image")
    directions.validate_clock(poses["dt"][1:-1], [r["time"] for r in rows], s["rates"] or [s["fps"]])
    run_mask = np.sum(axes[:, :2] ** 2, axis=1) >= 90**2
    result = dict(
        run=run,
        action=action,
        fps=s["fps"],
        run_mismatches=int(np.sum(poses["run"][1:-1] != run_mask)),
        airborne=int(np.sum(poses["jump"][1:-1])),
    )
    if np.any(axes[:, :2]):
        dx, dy = (np.diff(poses[k][:-1]) for k in ("x", "y"))
        yaw = poses["yaw"][1:-1]
        forward = dx * np.sin(yaw) + dy * np.cos(yaw)
        side = dx * np.cos(yaw) - dy * np.sin(yaw)
        result["travel"] = float(np.hypot(dx, dy).sum())
        last_held = int(poses["frame"][-2])
        count = round(0.5 * s["fps"])
        tail = data[(data["frame"] >= last_held) & (data["frame"] <= last_held + count)]
        if len(tail) != count + 1:
            raise ValueError("Missing controller release samples")
        result["release"] = release_metrics(tail)
        root = home / f"traces/vib_run_{run}_root.csv"
        if root.exists():
            with root.open() as stream:
                result["animation"] = stop.source_profile(csv.DictReader(stream), tail)
        result["stops"] = int(np.sum(np.hypot(dx, dy) < 0.001))
        result["wrong_direction"] = int(np.sum((side * axes[:, 0] < 0) | (forward * axes[:, 1] > 0)))
    if np.any(axes[:, 2:]):
        pitch = action == "pad_pitch"
        flow = [None if r["flow"] is None else r["flow"][int(pitch)] for r in rows[1:]]
        result.update(look_metrics(poses, axes[:, 3 if pitch else 2], flow, pitch))
    (home / f"motion/pad-{run}.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=int, nargs="+")
    for run_id in parser.parse_args().runs:
        print(json.dumps(measure(Path(os.environ["VIBQA_HOME"]), run_id)))
