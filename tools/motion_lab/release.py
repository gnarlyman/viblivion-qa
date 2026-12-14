"""Check the turn-to-idle handoff on flat, on-foot controller and mouse runs."""

import argparse
import csv
import json
import os
from pathlib import Path

import numpy as np

if __package__:
    from . import pad, stop
else:
    import pad
    import stop


def handoff(samples, direction, minimum=0.1):
    """Find the actual change in turn flags and in the selected lower-body clip."""
    dt = np.array([float(r["dt"]) for r in samples])
    if not len(dt) or np.any(dt <= 0) or not np.isfinite(dt).all():
        raise ValueError("Invalid simulation intervals")
    times = np.r_[0.0, np.cumsum(dt)]
    bit = 16 if direction == "left" else 32
    flags = np.array([int(r["flags"]) & 48 for r in samples])
    clips = [r["clip"].lower() for r in samples]
    turning = np.array([c.endswith(f"turn{direction}.kf") for c in clips])
    n = int(turning.sum())
    if (
        not n
        or n == len(samples)
        or not turning[:n].all()
        or not all(c.endswith("idle.kf") for c in clips[n:])
    ):
        raise ValueError("Missing or interrupted turn-to-idle transition")
    if np.any(flags[:n] != bit) or np.any(flags[n:]):
        raise ValueError("Turn flags disagree with animation")
    # Six default 60 Hz timer charges include the final held sample and
    # expiry sample. Check the four intervening intervals independently.
    target = max(0, minimum - 2 / 60)
    error = abs(times[n] - target)
    return dict(
        switch_ms=float(times[n] * 1000),
        target_ms=target * 1000,
        nearest=bool(error <= min(abs(times - target)) + 1e-6),
        passes=n,
        blend=int(samples[0]["blend"]),
    )


def check_mouse(poses, frames):
    """Test each mouse count against the facing, camera, and displayed scenery."""
    dx = poses["dx"][1:]
    if (
        len(frames) != len(dx)
        or not len(dx)
        or any(row["same_luma"] or not row["flow"] or row["flow"][0] >= -0.04 for row in frames)
    ):
        raise ValueError("Missing or opposing screen motion")
    if max(abs(np.cumsum(dx - 720 * poses["dt"][1:]))) > 0.5:
        raise ValueError("Mouse counts disagree with elapsed time")
    camera = np.unwrap(np.arctan2(poses["r01"], poses["r11"]))
    facing = np.unwrap(poses["yaw"])
    error = np.array([np.diff(camera), np.diff(facing)]) - 0.002 * dx
    # Allow for rounding both ends of a turn near 2*pi.
    if not np.isfinite(error).all() or np.max(abs(error)) > 2 * np.spacing(np.float32(2 * np.pi)):
        raise ValueError("Camera or facing did not apply each mouse step exactly once")
    return float(np.max(abs(error)))


def measure(home, run):
    rec = json.loads((home / f"motion/{run}.json").read_text())
    summary = rec["summary"]
    meta = json.loads((home / f"artifacts/vib_run_{run}/manifest.json").read_text())
    case = meta["harness_shots_encoding"]["motion"]
    controller = case["action"] in ("pad_arc", "pad_flat")
    if controller:
        pad.measure(home, run)
    elif case["fixture"] != "flat_turn":
        raise ValueError("Requires a running mouse turn or a controller arc")
    fps = summary["fps"]
    count = summary["samples"]
    duration = case.get("hold_seconds", 1.2)
    if count != summary["end_label"] - summary["start_label"] or abs(count - duration * fps) >= 1:
        raise ValueError("Incorrect motion duration")
    a = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    start = summary["start"]
    last = start + count - 1
    end = last + round(0.5 * fps)
    v = a[(a["frame"] >= start - 1) & (a["frame"] <= end)]
    if len(v) != end - start + 2 or np.any(np.diff(v["frame"]) != 1):
        raise ValueError("Incomplete motion")
    if (
        np.any(v["third"] != (case["view"] == "tp"))
        or np.any(v["mode"] != 6)
        or np.ptp(v["z"]) > 1
        or any(np.any(v[k]) for k in ("jump", "mount", "swim", "vanity"))
    ):
        raise ValueError("Unexpected movement state")
    if summary["actor_xy_delay"] != 0 or summary["yaw_delay"] != 0:
        raise ValueError("Delayed start")
    if not controller:
        held = v[1 : count + 1]
        if (
            np.any(held["keys"] != 33)
            or not np.all(held["run"])
            or np.any(held["dx"] <= 0)
            or np.any(held["dy"])
        ):
            raise ValueError("Invalid running turn")
        rows = [row for row in rec["frames"] if summary["start_label"] < row["label"] <= summary["end_label"]]
        mouse_error = check_mouse(v[: count + 1], rows)
    tail = v[count:]
    if (
        any(np.any(tail[k][1:]) for k in ("keys", "dx", "dy", "lx", "ly", "rx", "ry"))
        or np.ptp(tail["yaw"]) > 1e-6
    ):
        raise ValueError("Input or yaw after release")
    with (home / f"traces/vib_run_{run}_root.csv").open() as f:
        rows = [r for r in csv.DictReader(f) if last < int(r["frame"]) <= end]
    if any(int(r["first"]) != (case["view"] == "fp") or not int(r["drawn"]) for r in rows):
        raise ValueError("Movement source changed")
    profile = stop.source_profile(rows, tail)
    result = handoff(rows, "left" if controller else "right")
    dx, dy = np.diff(tail["x"]), np.diff(tail["y"])
    forward = dx * np.sin(tail["yaw"][1:]) + dy * np.cos(tail["yaw"][1:])
    active = np.flatnonzero(np.hypot(dx, dy) >= 0.001)
    if (
        not len(active)
        or active[-1] >= len(dx) - 2
        or np.any(forward[active] <= 0)
        or not np.array_equal(active, np.arange(len(active)))
    ):
        raise ValueError("Incomplete coast, reversal or restart")
    result.update(
        run=run,
        view=case["view"],
        fixture=case["fixture"],
        fps=fps,
        rates=summary["rates"],
        mouse_error_rad=None if controller else mouse_error,
        travel=profile["actual"],
        requested=profile["requested"],
        max_step_gap=profile["max_step_gap"],
        substeps=profile["substeps"],
        settled_ms=float(1000 * sum(tail["dt"][active + 1])),
        model_gap=float(max(np.hypot(v["vx"] - v["x"], v["vy"] - v["y"]))),
    )
    (home / f"motion/release-{run}.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=int)
    for run_id in parser.parse_args().runs:
        print(json.dumps(measure(Path(os.environ["VIBQA_HOME"]), run_id)))
