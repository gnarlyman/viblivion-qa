"""G-84 verdict for Repro_g84_fire.png (the @repro script g84_fire.txt).

Mean brightness (0-255) of the picture below the repro title line (top 60 rows) and above the HUD
(rows from 420), outside a box around the screen centre-bottom (x 370-460, y 300-410) that a flame
or the player's lit hair can fill. Coordinates are for 640x480 and scaled for other sizes.

usage: g84_metric.py <png> [<png> ...]
Prints one line per picture:
  LIT          mean >= THRESHOLD: the point lights still light the darkened objects (main + test patch)
  BLACKED OUT  mean <  THRESHOLD: the point lights are black on darkened objects (fix + test patch, Retail's code)
On a normal build (no test patch) nothing is darkened and both main and the fix read LIT.
"""
import sys

from PIL import Image

THRESHOLD = 12.0

for path in sys.argv[1:]:
    im = Image.open(path).convert("L")
    w, h = im.size
    sx, sy = w / 640.0, h / 480.0
    box = (int(370 * sx), int(300 * sy), int(460 * sx), int(410 * sy))
    top, bottom = int(60 * sy), int(420 * sy)
    px = im.load()
    total = n = 0
    for y in range(top, bottom):
        for x in range(w):
            if box[0] <= x < box[2] and box[1] <= y < box[3]:
                continue
            total += px[x, y]
            n += 1
    mean = total / n
    print(f"{path}: mean {mean:.2f} -> {'LIT' if mean >= THRESHOLD else 'BLACKED OUT'}")
