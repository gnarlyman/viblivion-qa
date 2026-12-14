"""Compare one second of real player poses at common elapsed times across frame rates."""

import argparse
import json
import math
import os
from pathlib import Path

import numpy as np

if __package__:
    from . import directions, release
else:
    import directions
    import release


def clock_profile(held, stamps, fps):
    if len(held) != fps or fps <= 0:
        raise ValueError("Expected one second of input")
    directions.validate_clock(held["dt"], stamps, [fps])
    if abs(sum(held["dt"]) - 1) > 1e-5:
        raise ValueError("Wrong elapsed duration")
    ticks = held["executed"]
    if not np.array_equal(ticks, held["ticks"]) or ticks.sum() != 60 or np.any(ticks < 0):
        raise ValueError("Missing or extra world updates")
    return dict(first_ticks=int(ticks[0]), world_steps=int(ticks.sum()))


def common_path(reference, candidate):
    """Use shared timestamps only. Never invent positions between frames."""
    rates = [len(x) - 1 for x in (reference, candidate)]
    if min(rates) < 1:
        raise ValueError("Missing motion interval")
    shared = math.gcd(*rates)
    x, y = (a[:: rate // shared] for a, rate in zip((reference, candidate), rates, strict=True))
    if x.shape != (shared + 1, 2) or y.shape != x.shape or not np.isfinite([x, y]).all():
        raise ValueError("Invalid position samples")
    if np.linalg.norm(x[0] - y[0]) > 0.01:
        raise ValueError("Different starting positions")
    distance = np.linalg.norm((x - x[0]) - (y - y[0]), axis=1)
    return dict(common_samples=shared + 1, max_xy=float(max(distance)), final_xy=float(distance[-1]))


def read(home, run):
    record = json.loads((home / f"motion/{run}.json").read_text())
    s = record["summary"]
    if s["rates"] or s["samples"] != s["fps"]:
        raise ValueError("Need a constant-rate one-second recording")
    result = release.measure(home, run)
    frames = [r for r in record["frames"] if s["start_label"] <= r["label"] <= s["end_label"]]
    if [r["label"] for r in frames] != list(range(s["start_label"], s["end_label"] + 1)):
        raise ValueError("Missing capture")
    if any(r["same_luma"] or not r["flow"] for r in frames[1:]):
        raise ValueError("Missing or repeated screen movement")
    a = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    v = a[(a["frame"] >= s["start"] - 1) & (a["frame"] < s["start"] + s["fps"])]
    result.update(clock_profile(v[1:], [r["time"] for r in frames], s["fps"]))
    return result, np.column_stack((v["x"], v["y"]))


def compare(home, reference, candidate):
    a, x = read(home, reference)
    b, y = read(home, candidate)
    if a["fps"] != 60 or any(a[k] != b[k] for k in ("view", "fixture")):
        raise ValueError("Need matching view and route with a 60 FPS control")
    row = dict(reference=reference, travel_delta=b["travel"] - a["travel"], **b, **common_path(x, y))
    (home / f"motion/cadence-{reference}-{candidate}.json").write_text(
        json.dumps(row, indent=2, allow_nan=False)
    )
    return row


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", type=int)
    parser.add_argument("runs", nargs="+", type=int)
    args = parser.parse_args()
    for run_id in args.runs:
        print(json.dumps(compare(Path(os.environ["VIBQA_HOME"]), args.reference, run_id)))
