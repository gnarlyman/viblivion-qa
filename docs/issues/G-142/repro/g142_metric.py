"""G-142 verdict over the @repro screenshots of g142_hover_<fps>.txt (first person, looking down at the river).

ripple = mean |4-neighbour Laplacian| of luma over the water band (rows 0-199 of the 640x480 frame, above the hands),
averaged over Repro_hover_0..3.png. Rain rings add fine contrast; smooth water gives a low value.
Verdict: PASS if ripple >= 2.4 (60 FPS about 2.9-3.1; the bug at 144/240 FPS about 1.7-1.9), else FAIL.
Also accepts harness shots with --glob (e.g. --glob "HarnessShot_*.png") for scenario runs.

usage: g142_metric.py [--glob PATTERN] <run_dir> [<run_dir> ...]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

THRESHOLD = 2.4


def ripple(p):
    a = np.asarray(Image.open(p).convert("L"), dtype=np.float32)
    lap = np.abs(4 * a[1:-1, 1:-1] - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:])
    h = lap.shape[0]
    return float(lap[: int(h * 200 / 480)].mean())


def main(argv):
    pattern = "Repro_hover_*.png"
    if "--glob" in argv:
        i = argv.index("--glob")
        pattern = argv[i + 1]
        del argv[i:i + 2]
    worst = 0
    for d in map(Path, argv):
        vals = [(p.stem, ripple(p)) for p in sorted(d.glob(pattern))]
        if not vals:
            print(f"{d.name}: no images")
            worst = 2
            continue
        m = float(np.mean([v for _, v in vals]))
        verdict = "PASS" if m >= THRESHOLD else "FAIL"
        worst = max(worst, 0 if verdict == "PASS" else 1)
        print(f"{d.name}: ripple={m:.3f} -> {verdict}  ({' '.join(f'{k}={v:.2f}' for k, v in vals)})")
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
