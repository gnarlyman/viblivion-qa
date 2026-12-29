"""AI-685: the ways between the paths of a plane of Oblivion are those its ground has."""

from types import SimpleNamespace

import pytest
from test_play_nav_plan import doors

from tests.test_play_solid import _box, _ground
from vibqa.play import crossings, floorroute, navgrid
from vibqa.play import world as W

SPACE, FIELD, TOWER = 0x900, 0x901, 0x902
LEFT, RIGHT = _box(-700, -100, -200, 100, 440, 450), _box(200, -100, 700, 100, 440, 450)
WEST, EAST, FOOT = [-600.0, 0.0, 450.0], [600.0, 0.0, 450.0], [0.0, -600.0, 0.0]


def _path(*pts):
    return pts, [[j for j in (i - 1, i + 1) if 0 <= j < len(pts)] for i in range(len(pts))]


def _grid(*paths):
    pts, adj = [], []
    for spots, links in paths:
        first = len(pts)
        pts += [tuple(map(float, p)) for p in spots]
        adj += [[j + first for j in row] for row in links]
    return navgrid.NavGrid(pts, adj)


def _crossed(ground, grid):
    rows = crossings.search(lambda p: ground, grid.pts, floorroute.pieces(grid))
    floorroute.cross(grid, [[list(grid.pts[i]), list(grid.pts[j]), cost, way] for i, j, cost, way in rows])
    return grid


def _broken_bridge():
    """Two ends of a bridge, 400 apart and 450 above the land, which has a path of its own."""
    return _grid(_path((-600, 0, 450), (-300, 0, 450)), _path((300, 0, 450), (600, 0, 450)),
                 _path((0, -600, 0), (0, -300, 0)))


def _led(grid, start, goal):
    """What the doors in this land have to do with it: None when one part holds both, [] for a way on foot
    down a ledge, False when there is none."""
    nav = SimpleNamespace(for_cell=lambda c: None, for_world={SPACE: grid}.get)
    world = W.World({FIELD: W._Cell("", SPACE, (0, 0))}, {SPACE: "Wastes of Oblivion"}, [])
    world.in_pieces = frozenset({SPACE})
    way = doors(nav, world, FIELD, start, FIELD, goal)
    here, there = (world.atlas.place(FIELD, p) for p in (start, goal))
    if here == there:
        return None
    return False if way is None else way


def test_a_broken_bridge_leads_to_the_ground_and_not_across():
    # rt_life_33 was sent from the ground to the end of such a one, and over it to a tower.
    apart = _broken_bridge()
    assert len(set(floorroute._terraces(apart))) == 1 and _led(apart, FOOT, EAST) is None  # as it was
    grid = _crossed(_ground(LEFT, RIGHT), _broken_bridge())
    assert _led(grid, WEST, FOOT) == _led(grid, EAST, FOOT) == []
    assert _led(grid, WEST, EAST) is False and _led(grid, FOOT, WEST) is False
    way = grid.route(WEST, FOOT, off_factor=6.0)
    heights = [round(p[2]) for p in way]
    assert heights[0] == 450 and heights[-1] == 0 and heights == sorted(heights, reverse=True)
    edge = max((a for a, b in zip(way, way[1:], strict=False) if a[2] - b[2] > 100), key=lambda p: p[2])
    assert grid.drops_here(edge, [edge[0], edge[1], 0.0])  # and no accident


def test_a_gap_with_a_wall_in_it_is_walked_round_both_ways():
    ground = _ground(_box(-300, -20, 700, 20, -10, 300))
    grid = _crossed(ground, _grid(_path((300, -600, 0), (300, -200, 0)), _path((300, 200, 0), (300, 600, 0))))
    assert not grid.drops and len(set(floorroute._terraces(grid))) == 1
    for a, b in (((300, -600, 0), (300, 600, 0)), ((300, 600, 0), (300, -600, 0))):
        spots = [list(map(float, a)), *grid.route(list(a), list(b), off_factor=6.0)]
        assert max(p[0] for p in spots) > 700
        assert all(ground.clear(p, q) for p, q in zip(spots, spots[1:], strict=False))


def test_where_nothing_leads_across_nothing_is_joined():
    grid = _crossed(_ground(_box(-900, -20, 900, 20, -10, 300)),
                    _grid(_path((0, -600, 0), (0, -200, 0)), _path((0, 200, 0), (0, 600, 0))))
    assert len(set(floorroute._terraces(grid))) == 2 and not grid.drops


@pytest.mark.parametrize("barred, one", [(False, True), (True, False)])
def test_no_way_leads_through_a_great_gate(barred, one):
    ground, grid = _ground(), _grid(_path((0, -600, 0), (0, -200, 0)), _path((0, 200, 0), (0, 600, 0)))
    rows = crossings.search(lambda p: ground, grid.pts, floorroute.pieces(grid),
                            lambda a, b: barred and a[1] * b[1] < 0)
    assert bool(rows) == one


def test_they_are_looked_for_once(tmp_path, monkeypatch):
    master = tmp_path / "Oblivion.esm"
    master.write_bytes(b"x")
    grid, calls = _broken_bridge(), []

    class Pool:
        def __init__(self, n):
            calls.append(n)

        __enter__, __exit__ = lambda self: self, lambda self, *a: None

        def map(self, fn, jobs):
            return [[[[0.0, 0.0, 1.0], [5.0, 0.0, 1.0], 9.5, [[[2.0, 0.0, 1.0], False]]]] for _ in jobs]

    monkeypatch.setattr(crossings, "ProcessPoolExecutor", Pool)
    nav = SimpleNamespace(for_world={SPACE: grid}.get, for_cell=lambda c: None)
    world = SimpleNamespace(plane=lambda c: SPACE if c == FIELD else None,
                            _cells={FIELD: SimpleNamespace(world=SPACE), TOWER: SimpleNamespace(world=None)})
    first, again = (crossings.load(nav, world, master, tmp_path) for _ in range(2))
    assert first == again == {SPACE: [[[0.0, 0.0, 1.0], [5.0, 0.0, 1.0], 9.5, [[[2.0, 0.0, 1.0], False]]]]}
    assert len(calls) == 1


def test_a_town_is_looked_at_too_and_only_what_is_new(tmp_path, monkeypatch):
    """AI-694: the two halves of the Arcane University meet only at its inner gates."""
    master = tmp_path / "Oblivion.esm"
    master.write_bytes(b"x")
    town, open_land, asked = 7, 9, []

    class Pool:
        def __init__(self, n):
            pass

        __enter__, __exit__ = lambda self: self, lambda self, *a: None

        def map(self, fn, jobs):
            asked.append([space for *_, space in jobs])
            return [[] for _ in jobs]

    monkeypatch.setattr(crossings, "ProcessPoolExecutor", Pool)
    monkeypatch.setattr(crossings, "TOWN", len(_broken_bridge().pts))
    big = _broken_bridge()
    big.pts, big.adj = [*big.pts, (0.0, 0.0, 9e5)], [*big.adj, []]
    grids = {SPACE: _broken_bridge(), town: _broken_bridge(), open_land: big}
    nav = SimpleNamespace(for_world=grids.get, for_cell=lambda c: None)
    cells = {FIELD: SimpleNamespace(world=SPACE)}
    world = SimpleNamespace(plane=lambda c: SPACE if c == FIELD else None, _cells=cells)
    assert set(crossings.load(nav, world, master, tmp_path)) == {SPACE}
    cells |= {91: SimpleNamespace(world=town), 92: SimpleNamespace(world=open_land)}
    for _ in range(2):
        assert set(crossings.load(nav, world, master, tmp_path)) == {SPACE, town}
    assert asked == [[SPACE], [town]]
