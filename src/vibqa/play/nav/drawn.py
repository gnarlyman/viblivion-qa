"""Paths where people walk and the data of the game has none.

The path grid of a place is made for those who live in it. That of the undercroft of Leyawiin's chapel leaves
out the vision that hangs far below in the same cell: two platforms, and between them the bridge of light that
carries whoever wears the Boots of the Crusader. Nothing led to the Mace, so she walked into the wall of the
first platform until the session ended.

Each is a line of points on the floor, measured on the collision models (`solid`). One that a quest opens is
drawn as open: before that she comes to its end, as anybody would.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import floorroute

Point = tuple[float, float, float]
LINES: dict[int, tuple[tuple[Point, ...], ...]] = {
    0x0003502F: ((  # Chapel Undercroft: through the arch of the first platform, over the bridge, to the Mace
        (-1021, -48, -6539), (-860, -26, -6539), (-700, -4, -6535), (-560, 14, -6538), (-400, 22, -6538),
        (-200, 22, -6519), (0, 22, -6500), (200, 22, -6479), (400, 22, -6459), (600, 22, -6439),
        (800, 22, -6419), (1000, 22, -6400), (1150, 22, -6389), (1300, 14, -6389)),),
}


def add(nav: Any) -> None:
    """Put them into the path grids, once."""
    for cell, lines in LINES.items():
        grid = nav.for_cell(cell)
        if grid is None or lines[0][0] in grid.pts:
            continue
        for line in lines:
            points = [floorroute._point(grid, p) for p in line]
            for i, j in zip(points, points[1:], strict=False):
                grid.adj[i].append(j)
                grid.adj[j].append(i)
        grid._index()
