"""Where the paths of a place run past a gate or a wall: the points before and behind it."""

from __future__ import annotations

import itertools
import math
import struct
from typing import Any

ASTRIDE = 40.0  # units from a link of the path grid to a gate that stands across it
FLOOR = 170.0  # and in height: a lever hangs on the wall
APART, OFF_LINE = 600.0, 100.0  # the same where nothing else joins its two sides; and from its middle
WALL_XY, WALL_DZ = 330.0, 100.0  # from a secret wall to the points before and behind it, and between these

def nearest(a: Any, b: Any, p: Any) -> tuple[float, float]:
    """Where on the straight way from `a` to `b` it is nearest to `p`, from 0 to 1, and how near."""
    delta = [v - u for u, v in zip(a, b, strict=True)]
    length2 = sum(d * d for d in delta)
    along = sum((w - u) * d for w, u, d in zip(p, a, delta, strict=True))
    t = max(0.0, min(1.0, along / length2)) if length2 else 0.0
    return t, math.dist(p, [u + d * t for u, d in zip(a, delta, strict=True)])


def astride(pos: tuple[float, float, float], points: bytes, links: bytes) -> tuple[Any, ...]:
    """Both ends of the link of the path that this gate stands across, when the path grid names none.

    The gate out of the third chamber of Xedilian has none, though its two sisters do. The path runs through
    it all the same."""
    return on_a_link(pos, *paths(points, links))


def paths(points: bytes, links: bytes) -> tuple[list[Any], list[list[int]]]:
    pts = [struct.unpack_from("<3f", points, at) for at in range(0, len(points) - 15, 16)]
    ways: list[list[int]] = []
    at = 0
    for i in range(len(pts)):
        n = min(points[16 * i + 12], (len(links) - at) // 2)
        ways.append([j for j in struct.unpack_from(f"<{n}H", links, at) if j < len(pts)])
        at += 2 * n
    return pts, ways


def only_way(pos: tuple[float, float, float], points: bytes, links: bytes) -> tuple[Any, ...]:
    """The points before and behind a wall that a switch opens, when nothing else joins these two parts of the
    paths. () when there are no paths behind it."""
    from vibqa.play import floorroute

    pts, ways = paths(points, links)
    part = floorroute._parts_of([sorted({*row, *(j for j, back in enumerate(ways) if i in back)})
                                 for i, row in enumerate(ways)])
    near = [i for i, p in enumerate(pts)
            if math.dist(p[:2], pos[:2]) <= APART and abs(p[2] - pos[2]) <= FLOOR]
    best = None
    for i, j in itertools.combinations(near, 2):
        a, b = pts[i], pts[j]
        if part[i] == part[j] or abs(a[2] - b[2]) > WALL_DZ:
            continue
        share, off = nearest((*a[:2], 0.0), (*b[:2], 0.0), (*pos[:2], 0.0))
        far = math.dist(a[:2], pos[:2]) + math.dist(pos[:2], b[:2])
        if 0.1 < share < 0.9 and off <= OFF_LINE and (best is None or far < best[0]):
            best = far, a, b
    return best[1:] if best else ()


def on_a_link(pos: Any, pts: list[Any], ways: list[list[int]]) -> tuple[Any, ...]:
    best = None
    for i, near in enumerate(ways):
        for j in near:
            a, b = pts[i], pts[j]
            dx, dy = b[0] - a[0], b[1] - a[1]
            if not (length := dx * dx + dy * dy):
                continue
            t = max(0.0, min(1.0, ((pos[0] - a[0]) * dx + (pos[1] - a[1]) * dy) / length))
            off = math.hypot(pos[0] - a[0] - t * dx, pos[1] - a[1] - t * dy)
            if off <= ASTRIDE and abs(a[2] + t * (b[2] - a[2]) - pos[2]) <= FLOOR and (
                    best is None or off < best[0]):
                best = off, i, j
    return tuple(pts[k] for k in best[1:]) if best else ()


def parted(pos: tuple[float, float, float], points: bytes) -> tuple[Any, ...]:
    """The nearest two points of the path with this wall between them."""
    pts = [p for at in range(0, len(points) - 15, 16) if math.dist((p := struct.unpack_from(
        "<3f", points, at))[:2], pos[:2]) <= WALL_XY and abs(p[2] - pos[2]) <= FLOOR]
    best = None
    for n, a in enumerate(pts):
        for b in pts[n + 1:]:
            dx, dy, far = b[0] - a[0], b[1] - a[1], math.dist(a, b)
            if abs(a[2] - b[2]) > WALL_DZ or not (length := dx * dx + dy * dy) or best and far >= best[0]:
                continue
            t = ((pos[0] - a[0]) * dx + (pos[1] - a[1]) * dy) / length
            off = math.hypot(pos[0] - a[0] - t * dx, pos[1] - a[1] - t * dy)
            if 0.1 < t < 0.9 and off <= ASTRIDE:
                best = far, a, b
    return best[1:] if best else ()
