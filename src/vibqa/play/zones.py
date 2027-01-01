"""Trigger zones in their real size (AI-755).

A wall that opens by itself and a trap that falls by itself both wait for somebody in a box that nobody sees.
The placed thing gives its middle, its size and its turn, and its mesh gives the sides. A box can be a sheet
400 units wide and 40 thick across a passage: rt_life_51 walked through one 60.6 units from its middle, the
wall behind it opened, and the harness, which asked for 60 units, held it for shut."""

from __future__ import annotations

import math
from typing import NamedTuple

BODY, TALL = 14.0, 128.0  # what of her has to touch it: sideways from where she stands, and up
# Half the sides at scale 1, and how high the middle of the box lies above that of the placed thing.
BOXES = {
    "trigzone01.nif": ((207.6, 207.5, 97.0), 0.0),
    "trigzone02.nif": ((205.5, 20.5, 146.0), 49.0),
    "triggerareacylinder01.nif": ((100.0, 95.1, 32.0), 32.0),
    "triggerareafirecolumn.nif": ((279.3, 273.1, 1017.9), 0.0),
    "artrapspikepit01.nif": ((240.0, 240.0, 273.5), -246.5),
}
ROUND = {"triggerareacylinder01.nif", "triggerareafirecolumn.nif"}
# No area but the trap itself: a floor that sinks under whoever treads on it, and comes up again.
LIDS = {"artrapspikepit01.nif"}


class Zone(NamedTuple):
    pos: tuple[float, float, float]  # the middle of the box
    half: tuple[float, float, float]
    turn: float  # radians, clockwise
    round: bool = False

    def over(self, x: float, y: float, spare: float) -> bool:
        """Whether this spot of the map lies in it, or so near."""
        dx, dy, _ = self._at((x, y, 0.0))
        a, b = abs(dx) / (self.half[0] + spare), abs(dy) / (self.half[1] + spare)
        return a * a + b * b <= 1.0 if self.round else max(a, b) <= 1.0

    def _at(self, pos: tuple[float, ...] | list[float]) -> tuple[float, float, float]:
        dx, dy = pos[0] - self.pos[0], pos[1] - self.pos[1]
        c, s = math.cos(self.turn), math.sin(self.turn)
        return dx * c - dy * s, dx * s + dy * c, pos[2] - self.pos[2]

    def crossed(self, was: tuple[float, ...] | list[float], now: tuple[float, ...] | list[float],
                body: float = BODY) -> bool:
        """Whether she touches it on the straight way between these two points of the floor."""
        first, last = 0.0, 1.0
        lows = -self.half[0] - body, -self.half[1] - body, -self.half[2] - TALL
        highs = self.half[0] + body, self.half[1] + body, self.half[2]
        for a, b, low, high in zip(self._at(was), self._at(now), lows, highs, strict=True):
            if abs(b - a) < 1e-6:
                if not low <= a <= high:
                    return False
                continue
            ends = sorted(((low - a) / (b - a), (high - a) / (b - a)))
            first, last = max(first, ends[0]), min(last, ends[1])
            if first > last:
                return False
        return True

    def reaches(self, floor: float) -> bool:
        """Whether it touches somebody who stands on a floor at this height."""
        return -self.half[2] - TALL <= floor - self.pos[2] <= self.half[2]

    def within(self) -> float:
        """So near to its middle she surely touches it."""
        return min(self.half[:2]) + BODY


def read(row: list) -> Zone:
    """One out of the index of the world."""
    return Zone(tuple(row[0]), tuple(row[1]), *row[2:])


def known(model: str) -> bool:
    return _mesh(model) in BOXES


def lid(model: str) -> bool:
    return _mesh(model) in LIDS


def _mesh(model: str) -> str:
    return model.casefold().replace("/", "\\").rpartition("\\")[2]


def zone(model: str, pos: tuple[float, float, float], scale: float, turn: float) -> Zone | None:
    """The box of this placed thing, when it is one of the known ones."""
    if not known(model):
        return None
    half, up = BOXES[_mesh(model)]
    return Zone((pos[0], pos[1], pos[2] + up * scale), tuple(v * scale for v in half), turn,
                _mesh(model) in ROUND)
