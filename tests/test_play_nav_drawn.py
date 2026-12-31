"""Paths that the data of the game leaves out."""

from __future__ import annotations

from itertools import pairwise
from pathlib import Path

import pytest

from vibqa.play import floorroute, solid
from vibqa.play.nav import drawn
from vibqa.play.navgrid import NavGrid

MASTER = Path("C:/Program Files (x86)/Steam/steamapps/common/Oblivion/Data/Oblivion.esm")
CACHE = Path("E:/ViblivionQA/ai_sessions/_cache")
try:
    HAS_GAME = MASTER.is_file() and CACHE.is_dir()
except OSError:
    HAS_GAME = False


class _Nav:
    def __init__(self, cell, pts, adj):
        self.grid, self.cell = NavGrid(pts, adj), cell

    def for_cell(self, cell):
        return self.grid if cell == self.cell else None


def test_a_line_becomes_a_path_of_its_own_once():
    nav = _Nav(0x3502F, [(0.0, 0.0, -128.0), (100.0, 0.0, -128.0)], [[1], [0]])
    drawn.add(nav)
    drawn.add(nav)
    line = drawn.LINES[0x3502F][0]
    assert nav.grid.pts[2:] == list(line) and nav.grid.adj[:2] == [[1], [0]]
    part = floorroute._whole(nav.grid)
    assert len(set(part[2:])) == 1 and part[0] != part[2]
    assert nav.grid.near(1300, 14, 50.0)


@pytest.mark.skipif(not HAS_GAME, reason="needs the game")
def test_there_is_a_floor_under_every_step():
    for cell, lines in drawn.LINES.items():
        placed = solid.load(MASTER, CACHE)
        for line in lines:
            for a, b in pairwise(line):
                x, y = (a[0] + b[0]) / 2, (a[1] + b[1]) / 2
                ground = solid.Surfaces(solid.around(placed, None, cell, x, y, 250.0, a[2] - 300, b[2] + 300,
                                                     True), x, y, 250.0)
                for k in range(11):
                    p = [a[i] + (b[i] - a[i]) * k / 10 for i in range(3)]
                    # Two boards meet with a seam, and what bars the bridge at first covers its end.
                    assert any(abs(h - p[2]) < 12 for dx in (0, -24, -12, 12, 24)
                               for h in ground.heights(p[0] + dx, p[1])), p
