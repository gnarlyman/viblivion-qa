"""Check optical acceleration using the same scenery landmarks on both sides of a frame."""

import argparse
import json
import os
import sys
from collections import deque
from pathlib import Path

import numpy as np


def acceleration(cv, previous, center, following, incoming=1.0, outgoing=1.0):
    h, w = center.shape
    mask = np.zeros_like(center)
    mask[int(0.1 * h) : int(0.45 * h), int(0.07 * w) : int(0.73 * w)] = 255
    pts = cv.goodFeaturesToTrack(center, 140, 0.005, 7, mask=mask)
    if pts is None or len(pts) < 12:
        return None
    valid = np.ones(len(pts), dtype=bool)
    displacements = []
    for target in (previous, following):
        opts = dict(winSize=(21, 21), maxLevel=3)
        xy, ok, _ = cv.calcOpticalFlowPyrLK(center, target, pts, None, **opts)
        back, rev, _ = cv.calcOpticalFlowPyrLK(target, center, xy, None, **opts)
        valid &= ((ok & rev).ravel() != 0) & (np.linalg.norm((back - pts)[:, 0, :], axis=1) < 0.65)
        displacements.append((xy - pts)[:, 0, :])
    if valid.sum() < 12:
        return None
    # Convert each displacement to pixels per nominal interval. Both start
    # at center and should cancel for steady motion even if the clock varies.
    second = (displacements[0] / incoming + displacements[1] / outgoing)[valid]
    return [float(v) for v in np.median(second, axis=0)] + [int(valid.sum())]


def intervals(frames, active):
    """Recover precise intervals from the clock cycle, verifying its phase.

    Screenshot times are rounded to milliseconds. Dividing by those rounded
    values would inject false speed changes even in constant-rate recordings.
    """
    fps = active["fps"]
    if len(frames) < 3 or fps <= 0:
        raise ValueError("Invalid capture clock")
    rates = active.get("rates") or [fps]
    delta = np.diff([row["time"] for row in frames])
    if not all(rate > 0 for rate in rates):
        raise ValueError("Invalid capture clock")
    cycle = 1.0 / np.asarray(rates, dtype=float)
    if not np.all(np.isfinite(cycle) & (cycle > 0)) or not np.all(delta > 0):
        raise ValueError("Invalid capture clock")
    matches = []
    for phase in range(len(cycle)):
        dt = np.resize(np.roll(cycle, phase), len(delta))
        if np.max(np.abs(delta - dt)) <= 0.0011:
            matches.append(dt)
    if not matches or any(not np.array_equal(other, matches[0]) for other in matches[1:]):
        raise ValueError("Missing or ambiguous capture clock phase")
    return matches[0] * fps


def measure(i):
    home = Path(os.environ["VIBQA_HOME"])
    vision = str(home / "vision")
    if vision not in sys.path:
        sys.path.insert(0, vision)
    import cv2 as cv

    cv.setNumThreads(1)
    raw = json.loads((home / f"motion/{i}.json").read_text())
    frames = raw["frames"]
    active = raw["summary"]
    dt = intervals(frames, active)
    window = frames[len(frames) // 3 - 1 : 2 * len(frames) // 3]
    if window[0]["label"] < active["start_label"] or window[-1]["label"] > active["end_label"]:
        raise ValueError("Window outside input")
    samples = []
    images = deque(maxlen=3)
    for j, row in enumerate(window, start=len(frames) // 3 - 1):
        path = home / f"artifacts/vib_run_{i}/vib_f{row['label']:05}.png"
        image = cv.imread(str(path), cv.IMREAD_GRAYSCALE)
        if image is None:
            raise ValueError(path)
        images.append(image)
        if len(images) == 3:
            result = acceleration(cv, *images, incoming=dt[j - 2], outgoing=dt[j - 1])
            if result is None:
                raise ValueError(f"Insufficient landmarks in V#{i} near {row['label']}")
            samples.append(result)
    a = np.asarray(samples)
    result = dict(
        run=i,
        nominal_fps=active["fps"],
        rates=active.get("rates", []),
        start=window[1]["label"],
        samples=samples,
        min_landmarks=int(a[:, 2].min()),
        mean_change_px=np.mean(abs(a[:, 0])),
        p95_change_px=np.percentile(abs(a[:, 0]), 95),
        alternating_change_px=abs(np.mean(a[:, 0] * (-1) ** np.arange(len(a)))),
    )
    (home / f"motion/landmarks-{i}.json").write_text(json.dumps(result, allow_nan=False))
    return {k: round(float(v), 6) if isinstance(v, float) else v for k, v in result.items() if k != "samples"}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("runs", nargs="+", type=int)
    for run in parser.parse_args().runs:
        print(measure(run), flush=True)
