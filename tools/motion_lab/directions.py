"""Eight-way movement on the west-facing, level Talos Bridge."""

import argparse
import csv
import json
import os
import re
from itertools import pairwise
from pathlib import Path

import numpy as np

# Values are scan codes ordered like the game trace's W/A/S/D bits.
CODES = (17, 30, 31, 32)
OPPOSITES = (1, 4, 3, 12, 2, 8, 6, 9)
CIRCLE = (1, 3, 2, 6, 4, 12, 8, 9)
# Duration at 60 FPS. Shorten running legs to stay within the bridge deck.
ROUTES = {
    "eight": (OPPOSITES, 120),
    "eight_run": (OPPOSITES, 80),
    "eight_sneak": (OPPOSITES, 120),
    "circle": (CIRCLE, 120),
}


def edges(action, length):
    route, _ = ROUTES[action]
    return [(round(i * length / len(route)), mask) for i, mask in enumerate((*route, 0))]


def commands(action, length, fps):
    route, duration = ROUTES[action]
    if abs(length - fps * duration / 60) >= 1 or length < len(route):
        raise ValueError("Unexpected eight-way timeline")
    events = []
    prev = 0
    for frame, mask in edges(action, length):
        for bit, key in enumerate(CODES):
            if (prev ^ mask) & (1 << bit):
                edge = "down" if mask & (1 << bit) else "up"
                events.append((frame, f"key_{edge} 0x{key:02X}"))
        prev = mask
    if action == "eight_run":
        events.extend([(0, "key_down 0x2A"), (length, "key_up 0x2A")])
    if action == "eight_sneak":
        events.extend([(0, "key_down 0x1D"), (max(1, round(fps / 12)), "key_up 0x1D")])
    return sorted(events, key=lambda e: (e[0], "key_down" in e[1]))


NAMES = {1: "W", 2: "A", 4: "S", 8: "D", 3: "WA", 6: "SA", 9: "WD", 12: "SD"}


def validate_clock(interval, stamps, rates):
    # Trace deltas are in seconds with six decimal places. Screenshot
    # timestamps are recorded to the nearest millisecond.
    cycle = 1.0 / np.asarray(rates)
    n = len(interval)
    if not n or len(stamps) != n + 1 or not np.isfinite(interval).all() or not np.isfinite(stamps).all():
        raise ValueError("Incomplete variable clock")
    if not any(np.max(abs(interval - np.resize(np.roll(cycle, i), n))) < 1e-6 for i in range(len(cycle))):
        raise ValueError("Unexpected game clock")
    if np.max(abs(np.diff(stamps) - interval)) > 0.0011:
        raise ValueError("Game and image clocks disagree")


def expected_masks(action, length, fps):
    """Reconstruct the held keys independently of the injected scan-code stream."""
    mask = np.zeros(length, dtype=int)
    timeline = edges(action, length)
    for (i, keys), (j, _) in pairwise(timeline):
        mask[i:j] = keys
    if action == "eight_run":
        mask |= 32
    if action == "eight_sneak":
        mask[: max(1, round(fps / 12))] |= 64
    return mask


def path_metrics(positions, action):
    """Find the first step pointing closer to the new direction than any of the other seven."""
    if not np.isfinite(positions).all():
        raise ValueError("Invalid position")
    movement = np.diff(positions[:, :2], axis=0)
    timeline = edges(action, len(movement))
    legs = []
    for (i, mask), (j, _) in pairwise(timeline):
        v = movement[i:j]
        heading = np.array([bool(mask & 4) - bool(mask & 1), bool(mask & 8) - bool(mask & 2)])
        heading = heading / np.linalg.norm(heading)
        along = v @ heading
        length = np.linalg.norm(v, axis=1)
        # Zero-length steps must not count as correctly facing a direction.
        aligned = (length > 0.001) & (along > np.cos(np.pi / 8) * length)
        hit = np.flatnonzero(aligned)
        onset = int(hit[0]) if len(hit) else None
        legs.append(
            dict(
                direction=NAMES[mask],
                offset=i,
                frames=j - i,
                delay=onset,
                forward=float(along.sum()),
                first=float(along[0]),
                holds=(i + np.flatnonzero(length <= 0.001)).tolist(),
                lost_direction=(i + np.flatnonzero(~aligned & (np.arange(len(v)) > onset))).tolist()
                if onset is not None
                else [],
            )
        )
    return dict(
        legs=legs,
        path=float(np.linalg.norm(movement, axis=1).sum()),
        residual=float(np.linalg.norm(movement.sum(axis=0))),
    )


def measure_trace(a, action, third, fps, length, contacts):
    active = np.flatnonzero(a["keys"].astype(int) & 15)
    if not len(active) or not active[0] or abs(length - fps * ROUTES[action][1] / 60) >= 1:
        raise ValueError("Invalid direction window")
    first = active[0]
    v = a[first - 1 : first + length + 1]
    expected = np.r_[0, expected_masks(action, length, fps), 0]
    if not np.array_equal(v["keys"], expected) or len(active) != length:
        raise ValueError("Input and gameplay keys disagree")
    if np.any(np.diff(v["frame"]) != 1) or np.any(v["mode"] != 6) or np.any(v["third"] != third):
        raise ValueError("Wrong clock, camera or pose sequence")
    v = v[:-1]
    if np.max(abs(np.sin(v["yaw"]) + 1)) > 1e-5 or np.any(v["dx"]) or np.any(v["dy"]):
        raise ValueError("Expected westward heading")
    if any(np.any(v[k]) for k in ("jump", "swim", "mount", "vanity")) or np.ptp(v["z"]) > 1:
        raise ValueError("Left level ground")
    if np.any(v["run"][1:] != (action == "eight_run")) or np.any(v["sneak"][1:] != (action == "eight_sneak")):
        raise ValueError("Movement state unconfirmed")
    frames = set(v["frame"][1:].astype(int))
    ground = set()
    walls = set()
    for row in contacts:
        t = int(row["frame"])
        if t in frames:
            (ground if float(row["normalZ"]) >= 0.99 else walls).add(t)
    if frames != ground or walls:
        raise ValueError(f"Floor missing on {len(frames - ground)} frames, side contacts on {len(walls)}")
    result = dict(start=int(v["frame"][1]), duration=float(v["dt"][1:].sum()))
    for key, prefix in (("actor", ""), ("camera", "c")):
        xy = np.column_stack([v[prefix + k] for k in ("x", "y")])
        result[key] = path_metrics(xy, action)
    if third:
        error = np.hypot(v["vx"] - v["x"], v["vy"] - v["y"])
        result["model_gap"] = float(error.max())
    return result


def retail_path(folder, action):
    from vibqa.compare.state_diff import parse_retail_state_log

    length = ROUTES[action][1]
    log = (folder / "input.log").read_text(errors="replace")
    events = [
        (int(t) - 2400, int(k), edge)
        for t, k, edge in re.findall(r"^IN frame=(\d+) kbd dik=(\d+) (up|down)", log, re.M)
        if 2400 <= int(t) <= 2400 + length
    ]
    expected = []
    for t, event in commands(action, length, 60):
        edge, code = event.split()
        expected.append((t, int(code, 16), edge[4:]))
    if sorted(events) != sorted(expected):
        raise ValueError("Retail input mismatch")
    frames = [s for s in parse_retail_state_log(folder / "state.log") if 2400 <= s.frame <= 2400 + length]
    if [s.frame for s in frames] != list(range(2400, 2401 + length)):
        raise ValueError("Missing Retail frame")
    pos = np.array([s.pos for s in frames])
    if np.ptp(pos[:, 2]) > 1:
        raise ValueError("Retail left level ground")
    return path_metrics(pos, action)


def wall_directions(steps, switch, threshold=0.04):
    """One step before the key change, then steps through the backward leg."""
    left, right = np.asarray(steps).T
    if not np.isfinite(steps).all() or len(left) < 3:
        raise ValueError("Incomplete wall motion")
    outward = (left < -threshold) & (right > threshold)
    inward = (left > threshold) & (right < -threshold)
    if not outward[0]:
        raise ValueError("Forward motion unconfirmed")
    hits = np.flatnonzero(inward[1:]) + 1
    first = int(hits[0]) if len(hits) else None
    return dict(
        first_inward=switch + first if first is not None else None,
        backtracks=(switch + np.flatnonzero(outward & (np.arange(len(left)) > first))).tolist()
        if first is not None
        else [],
        uncertain=(switch + np.flatnonzero(~(inward | outward))).tolist(),
    )


def walls(home, folder, prefix, switch, last):
    """Track both bridge walls between consecutive images so near features can leave the view."""
    import sys

    if __package__:
        from .reversal import motion
    else:
        from reversal import motion

    if str(home / "vision") not in sys.path:
        sys.path.insert(0, str(home / "vision"))
    import cv2 as cv

    cv.setNumThreads(1)
    steps, counts = [], []
    previous = None
    for t in range(switch - 1, last + 1):
        path = folder / f"{prefix}_f{t:05}.png"
        image = cv.imread(str(path), cv.IMREAD_GRAYSCALE)
        if image is None or image.shape != (480, 640):
            raise ValueError(path)
        if previous is not None:
            step, count = motion(cv, [previous, image], 0)
            steps.append(step[0])
            counts.append(count)
        previous = image
    return dict(
        switch=switch,
        min_points=np.min(counts, axis=0).tolist(),
        pixels=np.array(steps).round(4).tolist(),
        thresholds={str(t): wall_directions(steps, switch, t) for t in (0.025, 0.04, 0.06)},
    )


def measure(home, run, retail=None):
    d = home / f"artifacts/vib_run_{run}"
    m = json.loads((d / "manifest.json").read_text())
    fps = m["shim_fps"]
    name = m["scenario_name"]
    if not m["clean_quit"] or m["shots_expected"] != m["shots_captured"]:
        raise ValueError("Incomplete capture")
    if name.startswith("s_edge_control_"):
        if fps != 60 or retail is None:
            raise ValueError("Supply matching 60 FPS Retail run")
        suffix = name.removeprefix("s_edge_control_").removesuffix("_retail")
        action, third = suffix.removeprefix("pov_"), not suffix.startswith("pov_")
        if action == "burst":
            action = "eight_run"
        length = ROUTES[action][1]
    else:
        if retail is not None:
            raise ValueError("Motion cases do not share the Retail input timeline")
        case = m["harness_shots_encoding"]["motion"]
        action, third = case["fixture"], case["view"] == "tp"
        summary = json.loads((home / f"motion/{run}.json").read_text())["summary"]
        length = summary["end_label"] - summary["start_label"]
        if summary["samples"] != length or summary["missing_flow"]:
            raise ValueError("Incomplete recording")
    a = np.genfromtxt(home / f"traces/vib_run_{run}.csv", names=True, delimiter=",")
    with (home / f"traces/vib_run_{run}_contacts.csv").open() as f:
        result = measure_trace(a, action, third, fps, length, csv.DictReader(f))
    result.update(run=run, name=name, fps=fps)
    if retail is not None:
        result["retail_run"] = retail
        result["retail"] = retail_path(home / f"golden/{name}/run_{retail}", action)
    if name == "s_edge_control_burst_retail":
        result["walls"] = walls(home, d, "vib", 2410, 2420)
        result["retail_walls"] = walls(home, home / f"golden/{name}/run_{retail}", "retail", 2410, 2420)
    elif retail is None and third and action == "eight_run":
        start = summary["start_label"]
        timeline = edges(action, length)
        result["walls"] = walls(home, d, "vib", start + timeline[1][0], start + timeline[2][0])
    (home / f"motion/directions-{run}.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=int)
    parser.add_argument("--retail", type=int)
    args = parser.parse_args()
    for i in args.runs:
        report = measure(Path(os.environ["VIBQA_HOME"]), i, args.retail)
        for kind in ("actor", "camera", "retail"):
            if kind in report:
                path = report[kind]
                print(i, kind, round(path["path"], 2), [leg["delay"] for leg in path["legs"]])
