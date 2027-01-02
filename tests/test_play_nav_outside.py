"""Which places of the open air one walks to, from the floors as they are."""

from __future__ import annotations

import math
from types import SimpleNamespace as NS

import pytest

from tests.test_play_solid import _box, _ground
from vibqa.play import floorroute, navgrid, skills, solid
from vibqa.play.nav import NoWay, outside


def _land(*pts, adj=None, height=0.0):
    grid = navgrid.NavGrid(list(pts), adj or [[] for _ in pts]) if pts else None
    return outside._Land(lambda x, y: height, grid)


def _balcony(high, *more):
    """A slab over even land, the door in its middle."""
    return _ground(_box(-100, -100, 100, 100, high - 10, high), *more), [0.0, 0.0, float(high)]


def test_a_door_on_the_land_is_on_no_island():
    assert outside.island(_ground(), [8.0, 8.0, 0.0], _land()) is None


@pytest.mark.parametrize("high, down", [(400, True), (700, False)])
def test_a_balcony_is_an_island_with_all_that_stands_on_it(high, down):
    ground, at = _balcony(high)
    tiles, off = outside.island(ground, at, _land())
    assert off is down
    island = outside.Island(1, frozenset({1}), tiles, off)
    assert island.holds(at) and island.holds([80.0, -80.0, high + 40.0])  # also in a jump
    assert not island.holds([0.0, 0.0, 0.0]) and not island.holds([400.0, 0.0, high])


def test_stairs_lead_to_a_balcony_and_so_does_a_jump():
    steps = [_box(100 + 40 * k, -60, 140 + 40 * k, 60, -10, 300 - 30 * (k + 1)) for k in range(9)]
    ground, at = _balcony(300, *steps)
    assert outside.island(ground, at, _land()) is None
    assert outside.island(*_balcony(90), _land()) is None  # low enough to jump onto
    assert outside.island(*_balcony(190), _land()) is not None


def test_a_path_at_the_door_counts_when_it_leads_to_the_land():
    """The front steps of Vilena Donton's house are on a path, and no floor of theirs meets the land."""
    ground, at = _balcony(400)
    pts = [(0.0, 0.0, 400.0), (900.0, 0.0, 0.0)]
    assert outside.island(ground, at, _land(*pts, adj=[[1], [0]])) is None
    assert outside.island(ground, at, _land(*pts)) is not None  # up here only


def test_a_floor_that_goes_on_beyond_the_map_is_no_island():
    assert outside.island(_ground(_box(-900, -900, 900, 900, 390, 400)), [0.0, 0.0, 400.0], _land()) is None


def test_doors_on_one_floor_are_on_one_island():
    tiles = outside._tiles([(x, 0.0, 400.0) for x in range(0, 640, 16)])
    left = {at: z for at, z in tiles.items() if at[0] < 6}
    right = {at: z for at, z in tiles.items() if at[0] > 3}
    above = {at: (900.0,) for at in tiles}
    islands = outside._merged([(1, 7, left, False), (2, 7, above, False), (3, 7, right, True),
                               (4, 8, left, False)])
    assert {(i.space, i.doors, i.down) for i in islands} == {
        (7, frozenset({1, 3}), True), (7, frozenset({2}), False), (8, frozenset({4}), False)}


@pytest.mark.parametrize("wall", [False, True])
def test_a_piece_of_the_paths_is_joined_to_the_rest_by_the_floors(wall):
    pts = [(0.0, -300.0, 0.0), (0.0, -200.0, 0.0), (0.0, 400.0, 0.0), (0.0, 700.0, 0.0)]
    grid = navgrid.NavGrid(pts, [[1], [0], [3], [2]])
    ground = _ground(*([_box(-900, 100, 900, 200, -10, 300)] if wall else ()))

    def rest(p, far):
        return sorted((math.dist(p, pts[j]), j) for j in (2, 3))

    rows = outside.join(lambda p, reach: ground, pts, [0, 1], rest)
    if wall:
        assert rows == []
        return
    (row,) = rows
    assert (row[0], row[1]) == ([0.0, -200.0, 0.0], [0.0, 400.0, 0.0])
    floorroute.lay(grid, [row])
    assert len(set(floorroute._whole(grid))) == 1


@pytest.mark.parametrize("high, ways", [(0, 1), (90, 2), (600, 0)])
def test_a_piece_that_no_near_map_joins_gets_the_way_of_the_widest(high, ways):
    """Nobody walks up to Boethia's Shrine without a jump, and the way round begins 3,000 units from it."""
    pts = [(0.0, -300.0, 0.0), (0.0, -200.0, 0.0), (0.0, 400.0, 0.0), (0.0, 700.0, 0.0)]
    grid = navgrid.NavGrid(list(pts), [[1], [0], [3], [2]])
    near = _ground(_box(-900, 100, 900, 200, -10, 300))
    wide = _ground(_box(-900, 100, 900, 200, -10, high) if high else _box(-900, 100, 0, 200, -10, 300))

    def rest(p, far):
        return sorted((math.dist(p, pts[j]), j) for j in (2, 3))

    rows = outside.join(lambda p, reach: wide if reach >= outside.WIDE else near, pts, [0, 1], rest)
    assert len(rows) == ways
    floorroute.lay(grid, rows)
    ahead = navgrid.NavGrid(grid.pts, [[*row, *([grid.drops[i]] if i in grid.drops else ())]
                                       for i, row in enumerate(grid.adj)])
    assert all((b in navgrid._reached(ahead, a)) is bool(ways) for a, b in ((0, 3), (3, 0)))
    if ways == 2:  # there and back, each with its jump
        assert rows[0][:2] == rows[1][1::-1] and all(any(hop for _, hop in row[3]) for row in rows)


def test_a_place_of_the_map_without_a_door_has_its_piece_looked_at_too(monkeypatch):
    monkeypatch.setattr(outside.crossings, "TOWN", 2)
    grid = navgrid.NavGrid([(0.0, 0.0, 0.0), (100.0, 0.0, 0.0), (200.0, 0.0, 0.0), (5000.0, 0.0, 0.0),
                            (5100.0, 0.0, 0.0)], [[1], [0, 2], [1], [4], [3]])
    marks = [NS(ref=7, cell=9, pos=(5090.0, 0.0, 0.0, 0.0)), NS(ref=8, cell=9, pos=None)]
    world = NS(_map_points={"shrine": marks}, _cells={9: NS(world=60)}, plane=lambda cell: None)
    nav = NS(for_world=lambda space: grid)
    assert outside._pieces(nav, outside._marks(world)) == [(60, 9, [4, 3])]  # the nearest point first


def _yard(*more):
    """A door in a yard that is open to the south only, with a path behind its back wall and one before it."""
    walls = [_box(-300, 200, 300, 230, -10, 300), _box(-300, -300, -270, 230, -10, 300),
             _box(270, -300, 300, 230, -10, 300)]
    grid = navgrid.NavGrid([(0.0, 330.0, 0.0), (700.0, 330.0, 0.0), (700.0, -700.0, 0.0), (0.0, -700.0, 0.0)],
                           [[1], [0, 2], [1, 3], [2]])
    return _ground(*walls, *more), grid, (0.0, 100.0, 0.0)


def test_a_door_in_a_walled_yard_has_only_the_way_through_its_opening():
    ground, grid, front = _yard()
    there = grid.route([0.0, 330.0, 0.0], list(front), off_factor=6.0)
    assert min(p[1] for p in there) == 100.0  # as it was: through the wall
    near = sorted(grid.pts, key=lambda p: math.dist(p, front))
    (row,) = outside.only_way(ground, front, [list(p) for p in near], lambda k: True)
    assert (row[0], tuple(row[1])) == ([*front], (0.0, -700.0, 0.0))
    floorroute.only_ways(grid, [row])
    there = grid.route([0.0, 330.0, 0.0], list(front), off_factor=6.0)
    assert [0.0, -700.0, 0.0] in there and there[-1] == [*front]
    # Also from a spot by the door to one behind the wall, and for who is a step aside from it.
    back = grid.route([40.0, 80.0, 0.0], [0.0, 430.0, 0.0], off_factor=6.0)
    assert [0.0, -700.0, 0.0] in back and [0.0, 330.0, 0.0] in back
    # In the yard itself nobody goes round.
    assert all(p[1] > -300.0 for p in grid.route([0.0, -50.0, 0.0], list(front), off_factor=6.0))


def test_a_door_that_the_straight_leg_leads_to_keeps_it():
    ground, grid, _ = _yard()
    assert outside.only_way(ground, (0.0, -600.0, 0.0), [[0.0, -700.0, 0.0]], lambda k: True) == []


def test_a_door_that_no_way_leads_back_to_gets_none():
    """One can jump down from it. Nothing says how one gets up there, so the search stays as it was."""
    ground = _ground(_box(-60, -60, 60, 60, 190, 200))
    assert outside.only_way(ground, (0.0, 0.0, 200.0), [[0.0, 300.0, 0.0]], lambda k: True) == []


def test_the_answer_is_kept_and_read_again(tmp_path, monkeypatch):
    master = tmp_path / "land.esm"
    master.write_bytes(b"x")
    made = outside.Outside((outside.Island(7, frozenset({1, 3}), {(0, -1): (400.0, 520.5)}, True),),
                           {60: [[[0.0, 0.0, 0.0], [9.0, 0.0, 0.0], 9.0, [[[5.0, 0.0, 0.0], False]]]]},
                           {61: [[[1.0, 0.0, 0.0], [9.0, 0.0, 0.0], 8.0, []]]})
    monkeypatch.setattr(solid, "load", lambda *a: None)
    monkeypatch.setattr(outside, "_bake", lambda *a: made)
    assert outside.load(None, None, master, tmp_path) == made
    monkeypatch.setattr(outside, "_bake", lambda *a: pytest.fail("made twice"))
    assert outside.load(None, None, master, tmp_path) == made


@pytest.mark.parametrize("reason, instead", [("onto_island", "000120B1"), ("off_island", None)])
def test_no_step_is_taken_to_a_place_that_only_doors_lead_to(reason, instead):
    asked = []

    def no_walk(*args):
        asked.append(args)
        return NoWay(reason, 396, instead)

    s, obs = NS(world=NS(no_walk=no_walk)), {"cell_id": "0x1", "pos": [0.0, 0.0, 0.0]}
    row = skills.no_walk(s, obs, "000120B2")
    assert asked == [("000120B2", "0x1", [0.0, 0.0, 0.0], None)]
    assert row["approach_dz"] == 396 and "396 units above" in row["hint"]
    assert row.get("via_ref") == instead and (instead is None or row["hint"].endswith("Go in by 000120B1."))
    assert skills.no_walk(NS(world=None), obs, "000120B2") is None
