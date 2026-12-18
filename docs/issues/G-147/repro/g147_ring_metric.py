"""Is the wayshrine altar's rim visible in front of the player in a s_g147_altar_interior shot?

The rim is a light ring on the darker floor at about x 255-385, y 330-356 (640x480 shot, third person).
Metric: share of pixels in that box brighter than the floor around it (luma > floor median + 40).
With the rim: about 0.16-0.17; empty floor: about 0.001 (R#12092, V#12095, V#12101). Threshold 0.08.
Usage: g147_ring_metric.py <png> [<png> ...]
"""
import sys

from PIL import Image


def score(path):
    im = Image.open(path).convert("L").resize((640, 480))
    px = im.load()
    floor = sorted(px[x, y] for x in range(200, 440, 4) for y in range(360, 400, 4))
    base = floor[len(floor) // 2]
    box = [(x, y) for x in range(255, 386) for y in range(330, 357)]
    # leave out the player's body (x 280-370 is covered by the legs above y 330 only partly)
    bright = sum(1 for x, y in box if px[x, y] > base + 40)
    return bright / len(box), base


for p in sys.argv[1:]:
    s, b = score(p)
    print(f"{s:.3f}  floor={b}  {'RIM' if s > 0.08 else 'empty'}  {p}")
