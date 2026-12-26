"""Holes in a floor that lead to the room below (AI-644)."""

import math

import pytest

from vibqa.play import floorroute, holes, navgrid

STAIR = "Dungeons\\Caves\\CSRmWallTopExit09{}.NIF"


@pytest.mark.parametrize(("way", "middle"), [("a", (0, -128)), ("b", (-128, 0)), ("c", (0, 128)),
                                             ("d", (128, 0))])
def test_the_hole_lies_behind_the_wall_whichever_way_the_piece_looks(way, middle):
    assert holes.shape(STAIR.format(way))[:2] == middle
    assert holes.shape(f"Oblivion/Caves/OBRmWallTopExit09Lava{way.upper()}.nif")[:2] == middle


def test_other_pieces_have_none():
    for name in ("csrmwall09a.nif", "csrmwalltopexit09a_far.nif", "crmfloor01.nif", ""):
        assert holes.shape("dungeons\\caves\\" + name) is None
    assert holes.shape("dungeons\\caves\\CRmFloorCeilingHole01.NIF")


def test_a_piece_can_be_turned_and_larger():
    at = (1000.0, 2000.0, 500.0, 0.0, 0.0, math.radians(90))
    hole = holes.placed((0.0, -128.0, 284.0, -28.0), at, 2.0)
    assert [round(v) for v in hole.top] == [744, 2000, 1068]  # clockwise: what looked south looks west
    assert [round(v) for v in hole.bottom] == [744, 2000, 444]


def _two_floors(joined: bool = False, low: float = -28.0) -> navgrid.NavGrid:
    pts = [(-600.0, 0.0, 284.0), (-120.0, 90.0, 284.0), (200.0, 150.0, low), (700.0, 0.0, low)]
    adj = [[1], [0], [3], [2]]
    if joined:
        adj[0].append(3)
        adj[3].append(0)
    cell = navgrid.NavGrid(pts=pts, adj=adj, z_tol=navgrid.START_Z_TOL)
    hole = holes.placed((0.0, 0.0, 284.0, -28.0), (0.0,) * 6)
    return navgrid._add_holes(navgrid.NavGrid(interiors={1: cell}), {1: (hole,), 2: (hole,)}).for_cell(1)


def test_the_way_leads_through_the_middle_of_the_hole_and_only_down():
    grid = _two_floors()
    above, below = [-600.0, 0.0, 284.0], [700.0, 0.0, -28.0]
    way = [tuple(p) for p in grid.off_ledge(above, below, [])]
    assert way[way.index((-120.0, 90.0, 284.0)) + 1] == (0.0, 0.0, -28.0)
    assert grid.off_ledge(below, above, []) == []
    parts = floorroute._parts(grid)
    assert parts[4] == parts[2] != parts[1]
    assert grid.drops_here([-60.0, 40.0, 284.0], [0.0, 0.0, -20.0])


def test_no_link_where_a_way_leads_down_already_or_there_is_no_floor_below():
    assert not _two_floors(joined=True).drops
    grid = _two_floors(low=-300.0)
    assert not grid.drops and len(grid.pts) == 4
