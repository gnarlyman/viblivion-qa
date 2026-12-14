"""Correlate short forward taps with actual animation timing and carry after release."""

import argparse
import csv
import json
import os
from pathlib import Path

import numpy as np


def measure_taps(poses, groups):
    """Match one lower-body walk-to-idle transition to every release in the control."""
    forward = poses["keys"].astype(int) & 1
    if forward[0] or forward[-1]:
        raise ValueError("Truncated press or incomplete trace")
    edges = np.diff(forward)
    starts = np.flatnonzero(edges == 1) + 1
    ends = np.flatnonzero(edges == -1) + 1
    if len(ends) != 8:
        raise ValueError("Expected eight forward taps")
    # Console and load windows can suspend gameplay outside the input block.
    last = ends[-1] + int(round(0.2 / poses["dt"][ends[-1]]))
    if last > len(poses) or np.any(np.diff(poses["frame"][starts[0] - 1 : last]) != 1):
        raise ValueError("Missing gameplay frame during a tap or release")
    rows = []
    for start, end, stop in zip(starts, ends, [*starts[1:], last], strict=True):
        frame = int(poses["frame"][end])
        active = poses[start:stop]
        if np.any(abs(np.sin(active["yaw"]) + 1) > 0.001) or np.any(active["jump"]):
            raise ValueError("Expected a level westward walk")
        outgoing = [
            r
            for r in groups
            if int(r["frame"]) == frame
            and not int(r["first"])
            and "forward" in r["old"].lower()
            and "idle" in r["new"].lower()
        ]
        if len(outgoing) != 1:
            raise ValueError(f"Missing or ambiguous release at {frame}")
        group = outgoing[0]
        x = poses["x"]
        if np.ptp(x[stop - 3 : stop]) > 0.001:
            raise ValueError("Still moving before the next press")
        hold = float(x[start - 1] - x[end - 1])
        tail = float(x[end - 1] - x[stop - 1])
        rows.append(
            dict(
                release=frame,
                held_ms=round(1000 * float(sum(poses["dt"][start:end])), 4),
                state=int(group["state"]),
                remaining_us=round(1e6 * (float(group["end"]) - float(group["time"])), 2),
                held_distance=hold,
                tail_distance=tail,
                total=hold + tail,
                immediate=bool(x[start] < x[start - 1]),
            )
        )
    return rows


def outgoing_motion(weights, start, end):
    """Lower-body translation in the paired unarmed bridge control, before collision."""
    block = weights[(weights["first"] == 0) & (weights["frame"] >= start) & (weights["frame"] < end)]
    if not len(block) or not np.isfinite(block["norm"]).all():
        raise ValueError("Missing or invalid animation weights")
    # A pose can be evaluated twice at the transition. Include each root
    # displacement exactly once and retain zero-motion evaluations.
    if np.any((block["norm"] < 0) | (block["norm"] > 1.00001)):
        raise ValueError("Invalid normalized weight")
    return float(np.dot(block["y"], block["norm"]))


def measure(home, run):
    path = home / f"artifacts/vib_run_{run}/manifest.json"
    scenario = json.loads(path.read_text())["scenario_name"]
    if scenario not in (
        "s_edge_control_blend_retail",
        "s_motion_fp_blend_6",
        "s_motion_tp_blend_6",
    ):
        raise ValueError("Expected the short walking control")
    poses = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    with (home / f"traces/vib_run_{run}_anim.csv").open() as f:
        result = measure_taps(poses, list(csv.DictReader(f)))
    weights = home / f"traces/vib_run_{run}_blend.csv"
    if weights.exists() and scenario == "s_edge_control_blend_retail":
        logged = np.genfromtxt(weights, names=True, delimiter=",")
        presses = np.flatnonzero(np.diff(poses["keys"].astype(int) & 1) == 1) + 1
        ends = [
            *poses["frame"][presses[1:]],
            poses["frame"][presses[-1]] + round(0.33 / poses["dt"][presses[-1]]),
        ]
        for row, end in zip(result, ends, strict=True):
            if row["state"] != 1:
                continue
            distance = outgoing_motion(logged, row["release"], end)
            row["weighted_distance"] = distance
            row["difference_after_movement"] = row["tail_distance"] - distance
    (home / f"motion/blend-{run}.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", type=int, nargs="+")
    for run in parser.parse_args().runs:
        taps = measure(Path(os.environ["VIBQA_HOME"]), run)
        print(run, [(r["held_ms"], r["state"], round(r["total"], 3)) for r in taps])
