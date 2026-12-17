"""G-118 verdict over the @repro screenshots of g118_fire_<fps>.txt.

fire  = mean over fire_0..7 of the mean absolute RGB difference from Repro_base.png (whole frame).
burst = number of consecutive burst_k / burst_k+1 pairs that differ by more than 20 levels in >= 50 pixels
        (flame particles move every frame when they exist).
Verdict: PASS if fire >= 10 (60 FPS and the fix give about 23-26; the bug about 1.5), else FAIL.

usage: g118_metric.py <run_dir> [<run_dir> ...]   (a run dir holds Repro_base.png, Repro_fire_*.png, ...)
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

THRESHOLD = 10.0


def load(p):
    return np.asarray(Image.open(p).convert("RGB"), dtype=np.int16)


def main(dirs):
    worst = 0
    for d in map(Path, dirs):
        base = load(d / "Repro_base.png")
        fire = [float(np.abs(load(p) - base).mean()) for p in sorted(d.glob("Repro_fire_*.png"))]
        bursts = [load(p) for p in sorted(d.glob("Repro_burst_*.png"))]
        moved = sum(
            int((np.abs(a - b).max(axis=2) > 20).sum() >= 50) for a, b in zip(bursts, bursts[1:])
        )
        if len(fire) != 8:
            print(f"{d.name}: INCOMPLETE ({len(fire)} fire shots)")
            worst = max(worst, 2)
            continue
        m = float(np.mean(fire))
        verdict = "PASS" if m >= THRESHOLD else "FAIL"
        worst = max(worst, 0 if verdict == "PASS" else 1)
        print(f"{d.name}: fire={m:.2f} burst={moved}/{len(bursts) - 1} -> {verdict}"
              f"  (per shot {' '.join(f'{v:.1f}' for v in fire)})")
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
