"""From where a thing in a room can be seen, and so be used.

The crosshair reaches as far as the game lets her touch, and it ends at the first wall. The button of a hidden
door lies on one face of a pier. She looked for it from two other faces, 20 and 40 units too far round, and
gave up the only way out. The walls are known, so the places to look from are too.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

import numpy as np

from vibqa.play import protocol as P
from vibqa.play import solid
from vibqa.play.nav import cleared
from vibqa.play.nav.motor import dist_xy

MARKS = 40  # of a thing's faces, as many middles are looked at
MOVED = 60.0  # this far from where it was placed, its shape there tells nothing
LOOSE = (4.0, 10.0, 18.0)  # over the place of a small thing: what one sees of it
SLACK = 0.97  # of the way to it. The rest may be its own body
STEP = 40.0  # between two places on a path
SPARE = 15.0  # less than her reach: a path runs up to 30 over the floor of a ramp
KNEE, CHEST = 40.0, 90.0  # what stands in the way of a step


class Sight:
    """Whether the crosshair gets to a thing from a place on the floor."""

    def __init__(self, faces: np.ndarray, marks: np.ndarray, eye: float, reach: float) -> None:
        self.marks, self.eye, self.reach = marks.astype(np.float64), eye, reach
        corners = faces.astype(np.float64)
        self.corner = corners[:, 0]
        self.one, self.two = corners[:, 1] - self.corner, corners[:, 2] - self.corner

    def __call__(self, spot: Sequence[float], spare: float = 0.0) -> bool:
        eye = np.array([spot[0], spot[1], spot[2] + self.eye], np.float64)
        marks = self.marks[np.linalg.norm(self.marks - eye, axis=1) <= self.reach - spare]
        return len(marks) > 0 and self._any(eye, marks)

    def open(self, here: Sequence[float], there: Sequence[float]) -> bool:
        """Whether nothing is between two places near to each other."""
        return all(self._any(np.array([here[0], here[1], here[2] + up]),
                             np.array([[there[0], there[1], there[2] + up]])) for up in (KNEE, CHEST))

    def _any(self, eye: np.ndarray, marks: np.ndarray) -> bool:
        away = eye - self.corner
        side = np.cross(away, self.one)
        depth = np.einsum("ij,ij->i", self.two, side)
        return any(self._free(mark - eye, away, side, depth) for mark in marks)

    def _free(self, ray: np.ndarray, away: np.ndarray, side: np.ndarray, depth: np.ndarray) -> bool:
        across = np.cross(ray, self.two)
        flat = np.einsum("ij,ij->i", self.one, across)
        with np.errstate(divide="ignore", invalid="ignore"):
            u, v, t = np.einsum("ij,ij->i", away, across) / flat, side @ ray / flat, depth / flat
            met = (u >= 0) & (v >= 0) & (u + v <= 1) & (t > 1e-4) & (t < SLACK)
        return not (met & (np.abs(flat) > 1e-9)).any()


def of(session: Any, obs: dict[str, Any], ent: dict[str, Any], eye: float, reach: float) -> Sight | None:
    """None outdoors, and when the walls of this room are not known."""
    if not P.is_interior(obs) or not ent.get("ref") or (placed := cleared.standing(session)) is None:
        return None
    at = [float(v) for v in ent["pos"][:3]]
    shape = cleared.body(session, P.parse_hex_id(ent["ref"]))
    if shape is not None and np.linalg.norm(shape.reshape(-1, 3) - at, axis=1).min() > MOVED:
        shape = None
    if shape is None:
        marks = np.array([[at[0], at[1], at[2] + up] for up in LOOSE])
    else:
        marks = shape.mean(1)
        marks = marks[np.linspace(0, len(marks) - 1, min(len(marks), MARKS)).astype(int)]
    faces = solid.around(placed, None, P.parse_hex_id(obs["cell_id"]), at[0], at[1], 2 * reach,
                         at[2] - 2 * reach, at[2] + 2 * reach)
    return Sight(faces, marks, eye, reach) if len(faces) else None


def spots(grid: Any, goal: Sequence[float], sees: Sight, reach: float) -> list[list[float]]:
    """The places on the paths round a thing from which it is seen, those on the way from one point to the
    next too."""
    found: dict[tuple[int, int], list[float]] = {}
    for i in {i for _, i in grid.near(*goal[:2], reach)}:
        a = grid.pts[i]
        for j in (i, *grid.adj[i]):
            b = grid.pts[j]
            n = max(1, math.ceil(dist_xy(a, b) / STEP))
            for k in range(n):
                spot = [a[x] + (b[x] - a[x]) * k / n for x in range(3)]
                if dist_xy(spot, goal) <= reach:
                    found.setdefault((round(spot[0] / STEP), round(spot[1] / STEP)), spot)
    return [spot for spot in found.values() if sees(spot, SPARE)]
