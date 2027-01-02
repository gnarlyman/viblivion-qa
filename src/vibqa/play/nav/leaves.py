"""Which way the leaf of a swing door stands, and so what lies before it and what behind it.

Its model says it: some run along their own x, others along their own y. By the ball around a door alone,
whatever stands beside it on her side is behind it. The knapsack with the password to the Steward's door in
Sundercliff Watch leans on the wall next to that door, and Mograsha was told that the door is in the way.
"""

from __future__ import annotations

import math
import struct
import zlib
from functools import lru_cache
from pathlib import Path
from typing import Any

import numpy as np

from vibqa.play import esm_names as E
from vibqa.play import nif

FLAT = 0.6  # of its width: a leaf is no thicker. Cupboards, trapdoors and arches have no side like that

Leaf = tuple[float, float, float]  # the way that it faces, on its own axes, and how far out it stands


def load(master: Path, plugins: E.Plugins = None) -> dict[str, Leaf]:
    """{base of a door: its leaf}. Empty without readable archives beside the master."""
    try:
        return _load(*E.active(Path(master), plugins))
    except (OSError, ValueError, IndexError, struct.error, zlib.error):
        return {}


@lru_cache(maxsize=2)
def _load(paths: E.Files, _: str) -> dict[str, Leaf]:
    known: dict[str, Leaf | None] = {}
    out = {}
    for _, base, data in E.records(paths, {b"DOOR"}):
        model = E._zstr(dict(E._subrecords(data)).get(b"MODL", b"")).casefold()
        if model and model not in known:
            known[model] = _leaf([mesh.corners for rest in (False, True)
                                  if (mesh := nif.of(paths[0].parent, model, rest)) is not None])
        if leaf := known.get(model):
            out[f"{base:08X}"] = leaf
    return out


def _leaf(corners: list[np.ndarray]) -> Leaf | None:
    points = np.vstack([np.zeros((0, 3)), *corners])
    if not len(points):
        return None
    low, high = points.min(axis=0), points.max(axis=0)
    wide, middle = high - low, (high + low) / 2
    thin = 0 if wide[0] < wide[1] else 1
    if wide[thin] >= FLAT * wide[1 - thin]:
        return None
    return float(thin == 0), float(thin == 1), float(middle[thin])


def same_side(leaves: dict[str, Leaf] | None, row: dict[str, Any], rot: float | None, *spots: Any) -> bool:
    """Whether this door, as the game shows it, has all of these spots on one side. False when unknown."""
    base, at = str(row.get("base") or "")[-8:].upper(), row.get("pos")
    if rot is None or not at or not (leaf := (leaves or {}).get(base)):
        return False
    x, y, out = leaf
    nx = x * math.cos(rot) + y * math.sin(rot)
    ny = y * math.cos(rot) - x * math.sin(rot)
    sides = [(s[0] - at[0]) * nx + (s[1] - at[1]) * ny - out for s in spots]
    return min(sides) > 0.0 or max(sides) < 0.0
