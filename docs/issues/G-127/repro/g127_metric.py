"""G-127 verdict over the @repro screenshots of g127_fire_<fps>.txt (Repro_b_0..15.png, one frame step apart).

Flame box: rows 315-371, columns 285-359 of the 640x480 frame (the open fire between the first-person hands).
A pair of successive shots is "unchanged" if no pixel in the box differs by 10 or more levels (any channel).
On the #115/#16 fixed 60 Hz tick at 240 FPS the flame repeats on non-tick frames (max diff 0-1); when it moves the
max diff is 27 or more.
Verdict: PASS if no pair is unchanged, else FAIL.

usage: g127_metric.py <run_dir> [<run_dir> ...]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

BOX = (slice(315, 372), slice(285, 360))
SAME = 10


def main(dirs):
    worst = 0
    for d in map(Path, dirs):
        fs = sorted(d.glob("Repro_b_*.png"), key=lambda p: int(p.stem.split("_")[-1]))
        if len(fs) != 16:
            print(f"{d.name}: INCOMPLETE ({len(fs)} shots)")
            worst = 2
            continue
        ims = [np.asarray(Image.open(p).convert("RGB"), dtype=np.int16)[BOX] for p in fs]
        diffs = [int(np.abs(a - b).max()) for a, b in zip(ims, ims[1:])]
        same = sum(v < SAME for v in diffs)
        verdict = "PASS" if same == 0 else "FAIL"
        worst = max(worst, 0 if verdict == "PASS" else 1)
        print(f"{d.name}: unchanged pairs {same}/15 -> {verdict}  (max diff per pair {diffs})")
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
