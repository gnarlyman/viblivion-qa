"""Measure input onset and stopping from paired Talos Bridge player positions."""

import argparse
import csv
import json
import os
import re
from pathlib import Path

import numpy as np

from vibqa.compare.state_diff import parse_retail_state_log


def motion(pos, held=72):
    """Rows begin at the last pose before input. Keep onset delay visible."""
    pos = np.asarray(pos, float)
    if pos.shape != (held + 31, 3) or not np.isfinite(pos).all() or np.ptp(pos[:, 2]) > 1:
        raise ValueError("Expected a complete level route")
    steps = np.linalg.norm(np.diff(pos[:, :2], axis=0), axis=1)
    moving = np.flatnonzero(steps >= 0.001)
    if not moving.size or moving[0] >= held or moving[-1] >= len(steps) - 2:
        raise ValueError("No start or stop")
    onset = int(moving[0])
    if np.any(np.diff(moving) != 1):
        raise ValueError("Motion held or resumed")
    # Raw release includes any full-speed step still in flight. Keep the
    # same number of moving samples on each side for the second comparison.
    tail = steps[held + onset :]
    return dict(
        onset=onset,
        release_distance=float(steps[held:].sum()),
        release_steps=int(moving[-1] + 1 - held),
        aligned_distance=float(tail.sum()),
        aligned_steps=int(moving[-1] + 1 - held - onset),
        path=float(steps.sum()),
        profile=steps[held - 2 :].tolist(),
    )


def retail(folder, route, pov):
    log = (folder / "input.log").read_text(errors="replace")
    keys = [
        (int(t), int(k), v)
        for t, k, v in re.findall(r"^IN frame=(\d+) kbd dik=(\d+) (up|down)", log, re.M)
        if 2270 <= int(t) <= 2502
    ]
    expected = [(2400, 17, "down"), (2472, 17, "up")]
    if pov:
        expected.extend([(2270, 19, "down"), (2274, 19, "up")])
    if route != "walk":
        expected.extend([(2400, 42, "down"), (2472, 42, "up")])
    if route == "lowered":
        expected.extend([(2290, 33, "down"), (2294, 33, "up")])
    turns = [
        tuple(map(int, m))
        for m in re.findall(r"^IN frame=(\d+) mouse dx=(-?\d+) dy=(-?\d+)", log, re.M)
        if 2270 <= int(m[0]) <= 2502
    ]
    target = [(2400 + i, 12 if i < 36 else -12, 0) for i in range(72)] if route == "turn" else []
    if sorted(keys) != sorted(expected) or turns != target:
        raise ValueError("Retail input mismatch")
    states = [s for s in parse_retail_state_log(folder / "state.log") if 2400 <= s.frame <= 2502]
    if [s.frame for s in states] != list(range(2400, 2503)) or any(s.cell_id != "00005ECE" for s in states):
        raise ValueError("Incomplete Retail route")
    return np.asarray([s.pos for s in states]), np.array([s.rot[1] for s in states])


def source_profile(rows, tail):
    """Align animation requests to presented positions, preserving substeps."""
    frames = tail["frame"][1:].astype(int)
    if not len(frames) or np.any(np.diff(tail["frame"]) != 1):
        raise ValueError("Incomplete release trace")
    samples = [r for r in rows if frames[0] <= int(r["frame"]) <= frames[-1]]
    ids = np.array([int(r["frame"]) for r in samples])
    if not np.array_equal(np.unique(ids), frames) or np.any(np.diff(ids) < 0):
        raise ValueError("Missing animation sample")
    dt = np.array([float(r["dt"]) for r in samples])
    dt_sum = np.bincount(ids - frames[0], weights=dt)
    if not np.allclose(dt_sum, tail["dt"][1:], rtol=0, atol=1e-6):
        raise ValueError("Animation and pose clock mismatch")
    requested = np.hypot(*[np.array([float(r[k]) for r in samples]) for k in ("x", "y")])
    per_frame = np.bincount(ids - frames[0], weights=requested)
    actual = np.hypot(np.diff(tail["x"]), np.diff(tail["y"]))
    transitions = []
    prev = None
    elapsed = 0
    for r, delta in zip(samples, dt, strict=True):
        key = (r["clip"], int(r["first"]), int(r["blend"]))
        if key != prev:
            transitions.append(dict(ms=float(elapsed * 1000), clip=key[0], first=key[1], blend=key[2]))
            prev = key
        elapsed += delta
    return dict(
        transitions=transitions,
        requested=float(requested.sum()),
        actual=float(actual.sum()),
        max_step_gap=float(max(abs(actual - per_frame))),
        substeps=int(len(ids)),
        requests=requested.tolist(),
    )


def measure(home, run, ref):
    folder = home / f"artifacts/vib_run_{run}"
    m = json.loads((folder / "manifest.json").read_text())
    name = m["scenario_name"]
    match = re.fullmatch(r"s_edge_control_(pov_)?stop_(walk|run|turn|lowered)_retail", name)
    if not match or not m["headless_active"] or not m["clean_quit"] or m["shim_fps"] != 60:
        raise ValueError("Wrong stop capture")
    pov = bool(match[1])
    route = match[2]
    other = home / f"golden/{name}/run_{ref}"
    pos, yaw = retail(other, route, pov)
    a = np.genfromtxt(home / f"traces/vib_run_{run}.csv", delimiter=",", names=True)
    active = np.flatnonzero(a["keys"].astype(int) & 1)
    if len(active) != 72 or not active[0]:
        raise ValueError("Missing held W")
    v = a[active[0] - 1 : active[0] + 102]
    mask = 1 if route == "walk" else 33
    if (
        len(v) != 103
        or np.any(np.diff(v["frame"]) != 1)
        or np.any(v["third"] == pov)
        or np.any(v["mode"] != 6)
    ):
        raise ValueError("Wrong view or clock")
    if not np.array_equal(v["keys"], np.r_[0, np.full(72, mask), np.zeros(30)]) or np.any(
        v["run"][1:73] != (route != "walk")
    ):
        raise ValueError("Wrong movement or gait")
    if any(np.any(v[f]) for f in ("jump", "swim", "mount", "vanity", "sneak", "dy")):
        raise ValueError("Unexpected movement state")
    dx = np.zeros(len(v))
    if route == "turn":
        dx[1:37] = 12
        dx[37:73] = -12
    if not np.array_equal(v["dx"], dx) or max(abs(v["yaw"] - yaw)) > 0.0001:
        raise ValueError("Mismatched turns")
    xyz = np.column_stack([v[k] for k in ("x", "y", "z")])
    if np.linalg.norm(pos[0] - xyz[0]) > 0.01:
        raise ValueError("Mismatched placement")
    result = dict(
        run=run,
        ref=ref,
        route=route,
        pov=pov,
        release_frame=int(v["frame"][73]),
        endpoint_gap=float(np.linalg.norm(pos[-1] - xyz[-1])),
        retail=motion(pos),
        game=motion(xyz),
    )
    root = home / f"traces/vib_run_{run}_root.csv"
    if root.exists():
        with root.open() as stream:
            rows = [
                row
                for row in csv.DictReader(stream)
                if int(v["frame"][72]) <= int(row["frame"]) <= int(v["frame"][-1])
            ]
        if [int(r["frame"]) for r in rows] != list(v["frame"][72:]) or any(
            int(r["drawn"]) != (route != "lowered") for r in rows
        ):
            raise ValueError("Missing movement source or wrong stance")
        result["animation"] = source_profile(rows, v[72:])
        result["source"] = [
            (r["clip"], int(r["first"]), int(r["blend"]), float(np.hypot(float(r["x"]), float(r["y"]))))
            for r in rows
        ]
    (home / f"motion/stop-{run}.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


def screen_steps(cv, folder, prefix, start, end):
    """Track nearby stonework on each pair, even during a long camera catch-up."""
    if __package__:
        from .reversal import motion as track
    else:
        from reversal import motion as track
    prior = None
    pairs = []
    for label in range(start, end + 1):
        path = folder / f"{prefix}_f{label:05}.png"
        image = cv.imread(str(path), cv.IMREAD_GRAYSCALE)
        if image is None or image.shape != (480, 640):
            raise ValueError(f"Missing or invalid capture {path}")
        if prior is not None:
            dx, counts = track(cv, [prior, image], 0)
            left, right = map(float, dx[0])
            pairs.append(
                dict(
                    label=label,
                    left=left,
                    right=right,
                    expansion=right - left,
                    landmarks=counts,
                    duplicate=bool(np.array_equal(prior, image)),
                )
            )
        prior = image
    return pairs


def screen(home, run):
    import sys

    sys.path.insert(0, str(home / "vision"))
    import cv2 as cv

    cv.setNumThreads(1)
    folder = home / f"artifacts/vib_run_{run}"
    name = json.loads((folder / "manifest.json").read_text())["scenario_name"]
    if name.endswith(("pad_flat_6", "flat_turn_6")):
        data = json.loads((home / f"motion/{run}.json").read_text())
        start = data["summary"]["end_label"]
        end = data["frames"][-1]["label"]
        if end - start != round(data["summary"]["fps"] * 0.5):
            raise ValueError("Incomplete half-second release capture")
        result = dict(game=screen_steps(cv, folder, "vib", start, end))
    else:
        data = json.loads((home / f"motion/stop-{run}.json").read_text())
        retail_folder = home / f"golden/{name}/run_{data['ref']}"
        result = dict(
            game=screen_steps(cv, folder, "vib", 2472, 2494),
            retail=screen_steps(cv, retail_folder, "retail", 2472, 2494),
        )
    (home / f"motion/stop-screen-{run}.json").write_text(json.dumps(result, indent=2, allow_nan=False))
    return result


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=int)
    parser.add_argument("retail", type=int, nargs="?")
    parser.add_argument("--screen", action="store_true")
    args = parser.parse_args()
    home = Path(os.environ["VIBQA_HOME"])
    if args.retail is not None:
        print(json.dumps(measure(home, args.run, args.retail)))
    elif not args.screen:
        parser.error("Supply the paired Retail run or request --screen for a recorded run")
    if args.screen:
        print(json.dumps(screen(home, args.run)))
