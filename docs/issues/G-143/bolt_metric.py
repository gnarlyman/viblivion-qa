"""Bolt pixel count per Repro_sNN_*.png: pixels much brighter than Repro_base.png (luma +60) and bluish (B>=180,
B-R>=30). Usage: bolt_metric.py <run_dir> [...]"""
import sys
from pathlib import Path
import numpy as np
from PIL import Image


def load(p):
    return np.asarray(Image.open(p).convert('RGB')).astype(np.int32)


ROI = (slice(150, 320), slice(0, 640))
if '--roi' in sys.argv:
    i = sys.argv.index('--roi'); y0, y1, x0, x1 = map(int, sys.argv[i + 1].split(',')); del sys.argv[i:i + 2]
    ROI = (slice(y0, y1), slice(x0, x1))
for d in map(Path, sys.argv[1:]):
    base = load(d / 'Repro_base.png')
    bl = base @ np.array([299, 587, 114]) // 1000
    row = []
    for p in sorted(d.glob('Repro_s*_*ms.png')):
        img = load(p)
        luma = img @ np.array([299, 587, 114]) // 1000
        m = (luma - bl >= 60) & (img[..., 2] >= 180) & (img[..., 2] - img[..., 0] >= 30)
        m = m[ROI]
        row.append((p.stem.split('_')[2], int(m.sum())))
    last = max((t for t, n in row if n >= 200), default='none')
    print(d.name, 'last>=200px:', last, ' '.join(f'{t}:{n}' for t, n in row))
