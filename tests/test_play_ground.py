"""AI-390: the height of the land, and a way over it where the path network has none."""

import math
import struct
from types import SimpleNamespace

import numpy as np
import pytest

from vibqa.play import ground as G
from vibqa.play import navgrid
from vibqa.play.nav import near

N = G.SIDE


def _land(height, cells=((0, 0), (1, 0), (0, 1), (1, 1))):
    """`height(x, y)` in units of the game, for cells of Tamriel."""
    rows = [[[round(height((cx * (N - 1) + i) * G.STEP, (cy * (N - 1) + j) * G.STEP) / G.HEIGHT)
              for i in range(N)] for j in range(N)] for cx, cy in cells]
    return G.Ground(np.array([(G.WORLD, *c) for c in cells]), np.array(rows, np.int16))


def _cliff(x, y):
    """A terrace 1,000 high to the west of x = 2,000, with a ramp down in the north."""
    ramp = 1000.0 * min(1.0, max(0.0, (5000 - x) / 3000))
    return 1000.0 if x < 2000 else max(0.0, min(ramp, 0.8 * (y - 4000)))


FLAT = _land(lambda x, y: 0.0)
TOP, FOOT = [1500.0, 1000.0, 1000.0], [2600.0, 1000.0, 0.0]


def test_the_heights_of_a_record():
    steps = np.zeros((N, N), np.int8)
    steps[0, 0], steps[1, 0], steps[0, 1], steps[1, 2] = 5, 3, 2, -4
    raw = struct.pack("<f", 100.0) + steps.tobytes() + b"\0\0\0"
    land = G._heights(b"VHGT" + struct.pack("<H", len(raw)) + raw)
    assert [int(v) for v in land[0, :3]] == [105, 107, 107]  # each from its neighbor to the west
    assert [int(v) for v in land[1, :3]] == [108, 108, 104]  # and the first of a row from the row before
    assert G._heights(b"DATA\x00\x00") is None


def test_the_height_between_two_corners():
    slope = _land(lambda x, y: x / 2)
    assert slope.height(G.WORLD, 1000.0, 300.0) == pytest.approx(500.0, abs=4)
    assert slope.slope(G.WORLD, 10, 10, False) == slope.slope(G.WORLD, 10, 10, True) == pytest.approx(0.5)
    assert slope.height(G.WORLD, 20000.0, 300.0) is None and slope.height(1, 1000.0, 300.0) is None


def test_a_cliff_is_walked_round():
    land = _land(_cliff)
    assert not land.clear(G.WORLD, TOP, FOOT) and land.clear(G.WORLD, TOP, [500.0, 3000.0, 1000.0])
    first, way = land.way(G.WORLD, [(TOP, 0.0)], FOOT)
    assert first == 0 and way[-1] == FOOT and max(p[1] for p in way) > 4000
    for a, b in zip([TOP, *way], way, strict=False):
        assert land.clear(G.WORLD, a, b)


@pytest.mark.parametrize("dry", [False, True])
def test_the_moves_of_a_whole_cell_are_priced_as_one_by_one(dry):
    """One by one they took up to 28 seconds of a search, and the game ran on: vanilla_new_evil died in it."""
    land = _land(lambda x, y: 170.0 * math.sin(x / 210) * math.cos(y / 260) + x / 30 - 60,
                 ((0, 0), (1, 0), (0, 1)))
    seen = set()
    for i, j in ((i, j) for i in range(20, 44, 3) for j in range(0, 33)):
        here, row = land.corner(G.WORLD, i, j), None
        if here is not None:
            row = land._moves(G.WORLD, i // (N - 1), j // (N - 1), dry)[j % (N - 1), i % (N - 1)]
        for m, ((di, dj), run) in enumerate(G.MOVES):
            h, price = land.corner(G.WORLD, i + di, j + dj), math.inf
            if None not in (here, h) and G._passable(here, h, run) and not (dry and h < G.DEEP):
                steep = land._faced(G.WORLD, (i, j), G.OVER[di, dj], h > here)
                if steep is not None:
                    price = run * (G.SWIM if h < G.DEEP else 1.0 + steep * steep)
            if row is not None:
                assert row[m] == price
                seen.add(price < math.inf)
    assert seen == {True, False}


def test_the_same_question_is_answered_from_memory(monkeypatch):
    land = _land(_cliff)
    first = land.way(G.WORLD, [(TOP, 0.0)], FOOT)
    monkeypatch.setattr(land, "_way", None)
    again = land.way(G.WORLD, [(TOP, 0.0)], FOOT)
    assert again == first
    again[1].clear()  # whoever asked may change what it got
    assert land.way(G.WORLD, [(TOP, 0.0)], FOOT) == first


def test_two_ways_that_cost_the_same_are_no_trouble():
    """To a spot right on a corner of the land. This ended rt_shara_62 with an error (AI-754)."""
    goal = [20 * G.STEP, 12 * G.STEP, 0.0]
    n, by = FLAT.way(G.WORLD, [([4 * G.STEP, 4 * G.STEP, 0.0], 0.0)], goal)
    assert n == 0 and by[-1] == goal


def test_no_way_where_the_land_lets_nobody_through():
    pillar = _land(lambda x, y: 3000.0 if math.hypot(x - 3000, y - 3000) < 500 else 0.0)
    assert pillar.way(G.WORLD, [([1000.0, 1000.0, 0.0], 0.0)], [3000.0, 3000.0, 3000.0]) is None


def test_the_nearer_of_two_starts_and_round_the_place_where_it_got_stuck():
    starts = [([500.0, 500.0, 0.0], 0.0), ([3000.0, 500.0, 0.0], 100.0)]
    goal = [3500.0, 3000.0, 0.0]
    assert FLAT.way(G.WORLD, starts, goal)[0] == 1
    straight, stuck = [500.0, 500.0, 0.0], [2000.0, 500.0, 0.0]
    _, way = FLAT.way(G.WORLD, [(straight, 0.0)], [3500.0, 500.0, 0.0], [stuck])
    assert way[-1] == [3500.0, 500.0, 0.0]


def _session(land, *, inside=False):
    obs = {"pos": list(TOP), "cell_id": "0x00000099", "cflags": int(inside)}
    return SimpleNamespace(ground=land, world=SimpleNamespace(worldspace=lambda cell: "0000003C")), obs


def test_points_are_added_only_where_the_line_leads_over_a_cliff():
    session, obs = _session(_land(_cliff))
    added = near._over_land(session, None, obs, [], FOOT, [])[0]
    assert added and max(p[1] for p in added) > 4000 and added[-1] != FOOT
    # The network ends on the terrace, and the goal lies below it.
    node = [1600.0, 2500.0, 1000.0]
    way = near._over_land(session, None, obs, [node], FOOT, [])[0]
    assert way[0] == node and len(way) > 1
    level = [500.0, 3000.0, 1000.0]
    assert near._over_land(session, None, obs, [], level, [])[0] == []
    assert near._over_land(session, None, obs, [node], level, [])[0] == [node]


def test_she_leaves_the_network_before_its_dead_end():
    """rt_life_16: the network's last point is the nearest to the goal, on a ledge high above it. She ran
    there, turned, got stuck on the way back, and began with the ledge again."""
    session, obs = _session(_land(_cliff))
    obs["pos"] = [1500.0, 3000.0, 1000.0]
    ledge = [[1500.0, 2200.0, 1000.0], [1600.0, 1400.0, 1000.0], [1700.0, 1000.0, 1000.0]]
    way = near._over_land(session, None, obs, ledge, FOOT, [])[0]
    assert way and ledge[-1] not in way and all(p[1] >= 2900 for p in way[:2])  # north, to the ramp
    # From the ledge the way is the same one, so being stuck on it leads her nowhere else.
    obs["pos"] = list(ledge[-1])
    assert max(p[1] for p in near._over_land(session, None, obs, [], FOOT, [])[0]) > 4000
    # A network that leads to the ramp is walked to the end.
    obs["pos"] = [1500.0, 1000.0, 1000.0]
    north = [[1500.0, 2200.0, 1000.0], [1500.0, 3600.0, 1000.0], [1600.0, 5200.0, 960.0]]
    way = near._over_land(session, None, obs, north, FOOT, [])[0]
    assert way[:2] == north[:2]


def test_the_network_keeps_its_word_about_bridges_rooms_and_cities():
    session, obs = _session(_land(_cliff))
    obs["pos"] = [1500.0, 1000.0, 1400.0]  # on a wall
    assert near._over_land(session, None, obs, [], FOOT, [])[0] == []
    session, obs = _session(_land(_cliff), inside=True)
    assert near.path(session, None, {**obs, "pos": [1500.0, 1000.0, 10.0]}, FOOT).points == []
    session, obs = _session(_land(_cliff))
    session.world.worldspace = lambda cell: "0001C31A"
    assert near._over_land(session, None, obs, [], FOOT, [])[0] == []
    assert near._over_land(SimpleNamespace(), None, obs, [], FOOT, [])[0] == []


def _lake(x, y):
    """A shore in the west, and deep water with a bridge over it to the east."""
    return max(-1000.0, 200.0 - 0.5 * max(0.0, x - 1000.0))


def _bridge():
    path = [[500.0, 1000.0, 200.0], [500.0, 3000.0, 200.0], [900.0, 3500.0, 700.0], [1500.0, 3500.0, 1600.0],
            [3000.0, 3500.0, 1600.0], [5000.0, 3500.0, 1600.0], [7000.0, 3500.0, 1600.0]]
    links = [[j for j in (i - 1, i + 1) if 0 <= j < len(path)] for i in range(len(path))]
    return navgrid.NavGrid(path, links)


@pytest.mark.parametrize("start", [[500.0, 1000.0, 200.0], [5000.0, 3500.0, 1600.0]])
def test_to_a_door_in_a_lake_she_goes_by_the_shore_and_not_off_the_bridge_over_it(start):
    """The bridge comes nearest to the sunken door of Vanua. Veyra stood on it, 1600 above the water, and read
    "no connected path down" five times."""
    session, obs = _session(_land(_lake))
    obs["pos"], door = start, [5000.0, 2000.0, -900.0]
    points = near.path(session, _bridge(), obs, door).points
    walk = [start, *points, [*door[:2], G.AFLOAT]]
    land = session.ground
    for a, b in zip(walk, walk[1:], strict=False):  # where the ground is left behind, the height stays
        off = [p[2] - max(land.height(G.WORLD, *p[:2]), G.AFLOAT) > near.BLIND_DROP_MAX for p in (a, b)]
        assert not off[0] or b in _bridge().pts, (a, b)
    assert any(p[2] > 0 and abs(p[2] - land.height(G.WORLD, *p[:2])) < 10 for p in walk)  # from the shore


@pytest.mark.parametrize("floor", [True, False])
def test_from_paving_above_the_land_she_leaves_by_the_paths(monkeypatch, floor):
    """The paving before Castle Anvil lies 39 above the land, and the land knew no way that begins there."""
    land = _land(lambda x, y: _cliff(x, y) + 200.0)
    session, obs = _session(land)
    obs["pos"] = [1500.0, 1000.0, 1239.0]
    monkeypatch.setattr(near.footing, "floors", lambda session, obs, p: [1239.0] if floor else [])
    path = [[1500.0, 1000.0, 1239.0], [1500.0, 1300.0, 1200.0]]
    points = near.path(session, navgrid.NavGrid(path, [[1], [0]]), obs, [3500.0, 1000.0, 200.0]).points
    assert max(p[1] for p in points) > 4000  # by the ramp
    assert not floor or points[:2] == path
    near_by = [1500.0, 1400.0, 1200.0]  # the land lies open before her: straight there
    assert near._over_land(session, navgrid.NavGrid(path, [[1], [0]]), obs, [], near_by, [])[0] == []


def test_where_she_got_stuck_on_the_way_to_the_shore_no_second_walk_leads():
    session, obs = _session(_land(_lake))
    obs["pos"] = [5000.0, 3500.0, 1600.0]
    stuck = [[3000.0, 3500.0, 1600.0]]
    assert near._from_below(session, _bridge(), obs, G.WORLD, [5000.0, 2000.0, G.AFLOAT], [], False)
    assert not near._from_below(session, _bridge(), obs, G.WORLD, [5000.0, 2000.0, G.AFLOAT], stuck, False)


def test_the_cache_is_read_back(tmp_path):
    def rec(tag, form, *subs):
        body = b"".join(t + struct.pack("<H", len(d)) + d for t, d in subs)
        return tag + struct.pack("<IIII", len(body), 0, form, 0) + body

    def group(label, kind, *rows):
        body = b"".join(rows)
        return b"GRUP" + struct.pack("<I4sII", 20 + len(body), label, kind, 0) + body

    land = struct.pack("<f", 50.0) + bytes(N * N) + b"\0\0\0"
    cell = struct.pack("<I", 0x99)
    esm = tmp_path / "a.esm"
    esm.write_bytes(rec(b"TES4", 0) + group(b"WRLD", 0, rec(b"WRLD", G.WORLD), group(
        struct.pack("<I", G.WORLD), 1, group(b"\0\0\0\0", 4, group(
            b"\0\0\0\0", 5, rec(b"CELL", 0x99, (b"XCLC", struct.pack("<ii", -2, 3))),
            group(cell, 6, group(cell, 9, rec(b"LAND", 0x9A, (b"VHGT", land)))))))))
    for _ in range(2):
        loaded = G.load(esm, tmp_path / "cache")
        assert list(loaded.cells) == [(G.WORLD, -2, 3)]
        assert loaded.height(G.WORLD, -8000.0, 12500.0) == 400.0
    assert len(list((tmp_path / "cache").iterdir())) == 3


def test_a_land_within_another_has_the_ground_of_that_one():
    """In the Fringe and in every walled city she walks on the land of the world around it. The file has
    another one for the place itself, which the game never uses (AI-914)."""
    rows = np.zeros((2, N, N), np.int16)
    rows[1] = 25
    cells = np.array([(G.WORLD, 0, 0), (0x77, 0, 0)])
    assert G.Ground(cells, rows).height(0x77, 1000.0, 1000.0) == 200.0
    land = G.Ground(cells, rows, [(0x77, G.WORLD)])
    assert land.height(0x77, 1000.0, 1000.0) == land.height(G.WORLD, 1000.0, 1000.0) == 0.0
    assert land.slope(0x77, 3, 3, True) == 0.0 and land.height(0x77, 9000.0, 0.0) is None


def test_shivering_isles_routes_around_cliffs_and_cities_do_not():
    cells = ((0, 0), (1, 0), (0, 1), (1, 1))
    rows = [[[round(_cliff((cx * (N - 1) + i) * G.STEP, (cy * (N - 1) + j) * G.STEP) / G.HEIGHT)
              for i in range(N)] for j in range(N)] for cx, cy in cells]
    se_land = G.Ground(np.array([(G.SHIVERING_ISLES, *c) for c in cells]), np.array(rows, np.int16))
    obs = {"pos": list(TOP), "cell_id": "0x0000D2D1", "cflags": 0}
    session = SimpleNamespace(ground=se_land, world=SimpleNamespace(worldspace=lambda cell: "00009F18"))
    added = near._over_land(session, None, obs, [], FOOT, [])[0]
    assert added and max(p[1] for p in added) > 4000
    for city in ("0001C31A", "00011F7B"):
        session.world.worldspace = lambda cell, c=city: c
        assert near._over_land(session, None, obs, [], FOOT, [])[0] == []


def test_off_grid_rejoins_nearby_road_over_cliff_ramp():
    cells = ((0, 0), (1, 0), (0, 1), (1, 1))
    rows = [[[round(_cliff((cx * (N - 1) + i) * G.STEP, (cy * (N - 1) + j) * G.STEP) / G.HEIGHT)
              for i in range(N)] for j in range(N)] for cx, cy in cells]
    se_land = G.Ground(np.array([(G.SHIVERING_ISLES, *c) for c in cells]), np.array(rows, np.int16))
    road_pts = [(2600.0, 1000.0, 0.0), (4500.0, 1000.0, 0.0), (6900.0, 1000.0, 0.0)]
    grid = navgrid.NavGrid(road_pts, [[1], [0, 2], [1]])
    goal = [7000.0, 1000.0, 0.0]
    obs = {"pos": list(TOP), "cell_id": "0x0000D297", "cflags": 0}
    session = SimpleNamespace(ground=se_land, world=SimpleNamespace(worldspace=lambda cell: "00009F18"))
    assert grid.route(list(TOP), goal) == [goal]  # > START_RADIUS (900u) from road
    way, sure = near._over_land(session, grid, obs, [], goal, [])
    assert sure and max(p[1] for p in way) > 4000
    assert list(road_pts[0]) in way and list(road_pts[-1]) in way
