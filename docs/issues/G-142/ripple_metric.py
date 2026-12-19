"""Ripple metric: mean |Laplacian| of luma over the water area of Repro_<kind>_*.png.
swim: third-person swimmer view (player and HUD masked). hover: first-person look-down (top band above the hands).
usage: ripple_metric.py <kind> <run_dir> [...]"""
import sys, pathlib
import numpy as np
from PIL import Image

def region(kind, shape):
    m = np.zeros(shape, dtype=bool)
    if kind == "swim":
        m[60:400, 0:638] = True
        m[200:310, 250:390] = False
    else:
        m[0:200, 0:638] = True
    return m

def metric(p, kind):
    a = np.asarray(Image.open(p).convert("L"), dtype=np.float32)
    lap = np.abs(4 * a[1:-1, 1:-1] - a[:-2, 1:-1] - a[2:, 1:-1] - a[1:-1, :-2] - a[1:-1, 2:])
    return float(lap[region(kind, lap.shape)].mean())

kind = sys.argv[1]
for d in sys.argv[2:]:
    d = pathlib.Path(d)
    vals = {p.stem.replace("Repro_", ""): metric(p, kind) for p in sorted(d.glob(f"Repro_{kind}_*.png"))}
    print(d.name, " ".join(f"{k}={v:.3f}" for k, v in vals.items()),
          f"mean={np.mean(list(vals.values())):.3f}" if vals else "")
