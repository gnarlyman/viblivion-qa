"""Holes in a floor that lead to the room below (AI-644).

The way to Farwil Indarys, in the plane outside Cheydinhal, goes through two caves. In the first there are
three floors one above the other, and no way in the path data joins them: rt_life_17 looked for a way over the
rocks outside instead, and got wedged there. The caves are built from pieces, and one of these has a hole in
its upper floor, 130 units wide. One jumps down. The fall of 312 units hurts nobody.

`HOLES` has the pieces with such a hole, as their shapes have it. A chasm, a pit and a balcony are open to one
side: there the path data ends at the lip (see navgrid._add_drops)."""

from __future__ import annotations

import math
import re
from typing import NamedTuple

# By model: where the middle of the hole is, how high the floor round it, and how high the one below.
BEHIND = {"a": (0.0, -128.0), "b": (-128.0, 0.0), "c": (0.0, 128.0), "d": (128.0, 0.0)}  # the four ways round
_WALL = re.compile(r"(?:cs|ob)rmwalltopexit\d\d(?:lava)?([abcd])\.nif$")
_FLOOR = re.compile(r"crmfloorceilinghole\d\d\.nif$")


class Hole(NamedTuple):
    top: tuple[float, float, float]
    bottom: tuple[float, float, float]


def shape(model: str) -> tuple[float, float, float, float] | None:
    """The middle of the hole in this piece, the floor round it and the floor below."""
    name = model.casefold().replace("/", "\\").rpartition("\\")[2]
    if found := _WALL.match(name):
        return (*BEHIND[found[1]], 284.0, -28.0)
    return (0.0, 0.0, 495.0, -12.0) if _FLOOR.match(name) else None


def placed(piece: tuple[float, float, float, float], at: tuple[float, ...], scale: float = 1.0) -> Hole:
    """The hole of a piece that stands there. `at` is its place, and how it is turned."""
    x, y, top, low = (v * scale for v in piece)
    c, s = math.cos(at[5]), math.sin(at[5])  # clockwise
    u, v = at[0] + x * c + y * s, at[1] - x * s + y * c
    return Hole((u, v, at[2] + top), (u, v, at[2] + low))
