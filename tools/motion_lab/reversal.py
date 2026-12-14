"""Measure the direction change of the view through a straight Talos Bridge reversal."""

import argparse
import json
import os
import sys
from pathlib import Path

import numpy as np


def crossing(steps, ends, threshold=0.04):
    """Require both sides of the road to move, with one frame of confirmation."""
    left, right = steps.T
    outward = (left < -threshold) & (right > threshold)
    inward = (left > threshold) & (right < -threshold)
    hits = np.flatnonzero(inward[:-1] & inward[1:])
    if not len(hits):
        raise ValueError("No sustained reversal")
    turn = hits[0]
    prior = np.flatnonzero(outward[:turn])
    if len(prior) < 2 or outward[turn:].any():
        raise ValueError("Ambiguous movement before or after reversal")
    return int(ends[prior[-1]]), int(ends[turn])


def motion(cv, images, anchor):
    """Follow common corners on both stone parapets through the complete burst."""
    center = images[anchor]
    mask = np.zeros_like(center)
    mask[232:365, 30:220] = 255
    mask[232:365, 420:610] = 255
    pts = cv.goodFeaturesToTrack(center, 400, 0.001, 4, mask=mask)
    if pts is None:
        raise ValueError("No stonework landmarks")
    ok = np.ones(len(pts), dtype=bool)
    x = []
    for pic in images:
        opts = dict(winSize=(17, 17), maxLevel=2)
        follow, forward, _ = cv.calcOpticalFlowPyrLK(center, pic, pts, None, **opts)
        back, reverse, _ = cv.calcOpticalFlowPyrLK(pic, center, follow, None, **opts)
        ok &= (forward & reverse).ravel().astype(bool) & (np.linalg.norm(back - pts, axis=2).ravel() < 0.4)
        x.append(follow[:, 0, 0])
    sides = [ok & (pts[:, 0, 0] < 320), ok & (pts[:, 0, 0] > 320)]
    counts = [int(sum(side)) for side in sides]
    if min(counts) < 20:
        raise ValueError("Insufficient common landmarks")
    dx = np.diff(x, axis=0)
    return np.column_stack([np.median(dx[:, side], axis=1) for side in sides]), counts


def measure(cv, folder, prefix, switch=2454):
    labels = np.arange(switch - 5, switch + 21)
    images = []
    for n in labels:
        file = folder / f"{prefix}_f{n:05}.png"
        image = cv.imread(str(file), cv.IMREAD_GRAYSCALE)
        if image is None or image.shape != (480, 640):
            raise ValueError(file)
        images.append(image)
    steps, counts = motion(cv, images, 5)
    last, first = crossing(steps, labels[1:])
    return dict(
        landmarks=counts,
        input_label=switch,
        last_outward=last,
        first_inward=first,
        sensitivity={str(t): crossing(steps, labels[1:], t) for t in (0.025, 0.04, 0.06)},
        samples=np.column_stack([labels[1:], steps]).round(4).tolist(),
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("retail", type=int)
    parser.add_argument("vib", type=int)
    args = parser.parse_args()
    home = Path(os.environ["VIBQA_HOME"])
    sys.path.insert(0, str(home / "vision"))
    import cv2 as cv

    cv.setNumThreads(1)
    name = "s_edge_control_auto_retail"
    retail = home / f"golden/{name}/run_{args.retail}"
    vib = home / f"artifacts/vib_run_{args.vib}"
    if json.loads((vib / "manifest.json").read_text())["scenario_name"] != name:
        raise ValueError("Expected the third-person auto-walk control")
    for run, folder, kind in [(args.retail, retail, "retail"), (args.vib, vib, "vib")]:
        result = measure(cv, folder, kind)
        (home / f"motion/reversal-{run}.json").write_text(json.dumps(result, indent=2))
        print(run, result["landmarks"], result["sensitivity"])
