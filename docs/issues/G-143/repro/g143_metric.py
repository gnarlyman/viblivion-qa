"""G-143 verdict over the @repro screenshots of g143_bolt_<fps>.txt.

Bolt pixels in Repro_sNN_<t>ms.png: luma at least 60 above Repro_base.png, blue >= 180 and blue - red >= 30, inside
rows 150-319 of the 640x480 frame. The bolt is "on screen" while a shot has >= 200 such pixels; the bolt time is the
last shot of the first continuous run of such shots (the hit glow on the target from about 1050 ms is ignored).
Verdict: PASS if that last shot is at or after 700 ms (60 FPS: 850 ms; the bug at 240 FPS:
550 ms), else FAIL.

usage: g143_metric.py <run_dir> [<run_dir> ...]
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

MIN_PX = 200
PASS_MS = 700
ROI = (slice(150, 320), slice(0, 640))


def load(p):
    return np.asarray(Image.open(p).convert("RGB")).astype(np.int32)


def luma(img):
    return img @ np.array([299, 587, 114]) // 1000


def main(dirs):
    worst = 0
    for d in map(Path, dirs):
        base = load(d / "Repro_base.png")
        bl = luma(base)
        row = []
        for p in sorted(d.glob("Repro_s*_*ms.png")):
            img = load(p)
            m = (luma(img) - bl >= 60) & (img[..., 2] >= 180) & (img[..., 2] - img[..., 0] >= 30)
            row.append((int(p.stem.split("_")[2][:-2]), int(m[ROI].sum())))
        if len(row) < 20:
            print(f"{d.name}: INCOMPLETE ({len(row)} shots)")
            worst = 2
            continue
        # End of the first continuous run of bolt shots (the spell's hit glow on the target shows up again
        # from about 1050 ms; it is not the bolt).
        last, seen = 0, False
        for t, n in row:
            if n >= MIN_PX:
                last, seen = t, True
            elif seen:
                break
        verdict = "PASS" if last >= PASS_MS else "FAIL"
        worst = max(worst, 0 if verdict == "PASS" else 1)
        print(f"{d.name}: bolt last on screen {last} ms -> {verdict}  ({' '.join(f'{t}:{n}' for t, n in row)})")
    return worst


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
