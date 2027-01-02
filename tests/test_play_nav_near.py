"""The one answer to "which points to go by to that spot", and when there is none."""

from types import SimpleNamespace

import pytest

from vibqa.play import navgrid, skills
from vibqa.play.nav import near


def _at(pos, *, inside=True, body=None, cell="0x00000001"):
    return {"pos": list(pos), "cell_id": cell, "cflags": int(inside), "body": body or {}}


@pytest.mark.parametrize("inside", [True, False])
@pytest.mark.parametrize("grid", [None, SimpleNamespace(route=lambda here, goal, **_: [goal])])
def test_no_blind_walk_down_a_deep_drop(inside, grid):
    session = SimpleNamespace()
    assert near.path(session, grid, _at((0, 0, 900), inside=inside), [0, 700, 0]) is None
    assert near.path(session, grid, _at((0, 0, 200), inside=inside), [0, 700, 0]).points == []
    wet = _at((0, 0, 900), inside=inside, body={"swimming": 1, "in_water": 1})
    assert near.path(session, grid, wet, [0, 700, 0]).points == []  # she sinks, and does not fall


@pytest.mark.parametrize("first, last, safe", [
    ((0, 400, 900), (0, 3000, 0), True),
    ((0, 400, 100), (0, 3000, 0), False),  # 800 down before she is on the paths
    ((0, 400, 900), (0, 3000, 700), False),  # ...and 700 down at their end
    ((0, 1100, 100), (0, 3000, 0), True),  # a slope she can walk down
])
def test_outdoors_neither_the_first_stretch_nor_the_last_may_be_a_fall(first, last, safe):
    grid = SimpleNamespace(route=lambda here, goal, **_: [list(first), list(last), goal])
    way = near.path(SimpleNamespace(), grid, _at((0, 0, 900), inside=False), [0, 3200, 0])
    assert (way is not None) == safe


def test_who_swims_in_a_lake_swims_straight_on_and_who_wades_keeps_to_the_path():
    grid = SimpleNamespace(route=lambda here, goal, **_: [[0, 400, 0], goal])
    lake = _at((0, 0, 0), inside=False, body={"swimming": 1, "in_water": 1, "underwater": 0})
    ford = _at((0, 0, 0), inside=False, body={"swimming": 0, "in_water": 1, "underwater": 0})
    assert near.path(SimpleNamespace(), grid, lake, [0, 900, 0]).points == []
    assert near.path(SimpleNamespace(), grid, ford, [0, 900, 0]).points == [[0, 400, 0]]


@pytest.mark.parametrize("goal, by_path", [(1160.0, True), (1040.0, False), (700.0, False)])
def test_who_swims_and_wants_something_on_land_takes_the_paths(goal, by_path):
    """Elara swam at the rock below the door of Infested Mine, and the paths led round to it."""
    grid = SimpleNamespace(route=lambda here, goal, **_: [[0, 400, 1000], goal])
    session = SimpleNamespace(world=SimpleNamespace(water=lambda cell: 1000.0))
    lake = _at((0, 0, 898), inside=False, body={"swimming": 1, "in_water": 1, "underwater": 0})
    assert bool(near.path(session, grid, lake, [0, 900, goal]).points) == by_path


@pytest.mark.parametrize("state, found", [(3, "00053025"), (1, None)])
def test_a_shut_door_on_the_way_is_known_wherever_it_is_drawn(state, found):
    # Recorded before the armory of Vitharn. The potion of invisibility was drunk before its locked door.
    grid = SimpleNamespace(route=lambda here, goal, **_: [[-7705, -4646, 4], [-7832, -4640, 0], goal])
    door = {"ref": "0x00053025", "base": "0x00040130", "ft": 24, "pos": [-7680.0, -4640.0, 0.0],
            "mid": [-7623.2, -4649.0, 282.3], "rad": 403.0, "open_state": state, "locked": int(state == 3)}
    obs = {**_at([-7649.1, -4668.5, 0.9]), "nearby": [door]}
    session = SimpleNamespace(nav=SimpleNamespace(for_cell=lambda cell: grid), cur=obs,
                              names_index=SimpleNamespace(load_doors=set()))
    assert skills.shut_door_on_the_way(session, obs, [-7968.6, -4961.2, 47.2]) == found


@pytest.mark.parametrize("met_from, turned", [(1.0, True), (-1.0, False)])
def test_a_shut_gate_that_the_way_goes_out_and_back_through_is_gone_round(met_from, turned):
    # The numbers of the armory of Vitharn: from its door back to the bailey.
    gate, here, goal = [-7680.0, -4640.0, 0.0], (-7649, -4695, 2), [-6660, -5490, -2]
    grid = SimpleNamespace(route=lambda here, goal, **_: [[-7705, -4646, 4], [-7541, -4641, 4], goal],
                           detour=lambda here, goal, avoid, gates: [[-7541, -4641, 4]])
    shut = {"00053025": (gate, [met_from * (here[i] - gate[i]) for i in range(2)])}
    way = near.path(SimpleNamespace(), grid, _at(here), goal, shut=shut)
    assert (way.round == {"00053025"}) == turned and (way.points[0][0] == -7541) == turned


def test_a_shut_gate_is_gone_round_only_from_the_side_it_was_met_on():
    asked, round_it = [], [[300.0, 300.0, 0.0]]
    grid = SimpleNamespace(route=lambda here, goal, **_: [goal],
                           detour=lambda here, goal, avoid, gates: asked.append(gates) or round_it)
    shut = {"0000AAAA": ([90.0, 340.0, 0.0], (0.0, -1.0))}
    way = near.path(SimpleNamespace(), grid, _at((90, 40, 0)), [90, 900, 0], shut=shut)
    assert way.round == {"0000AAAA"} and way.points == round_it and asked == [[[90.0, 340.0, 0.0]]]
    back = near.path(SimpleNamespace(), grid, _at((90, 900, 0)), [90, 40, 0], shut=shut)
    at_it = near.path(SimpleNamespace(), grid, _at((90, 40, 0)), [90, 350, 0], shut=shut)
    assert not back.round and not at_it.round and len(asked) == 1


@pytest.mark.parametrize("above, floors, on_it", [
    (10.0, [], True), (92.0, [1092.0], False), (92.0, [], True),  # nothing is known: as if it were
    (92.0, [1001.0, 1300.0], True),  # the data says it a little high
    (200.0, [1000.0], False)])
def test_a_spot_on_a_shelf_of_rock_is_not_on_the_land(monkeypatch, above, floors, on_it):
    """At Infested Mine the way over the land ended inside the rock below the door."""
    monkeypatch.setattr(near.footing, "floors", lambda *_: floors)
    assert near._on_land(None, {}, [0.0, 0.0, 1000.0 + above], 1000.0) is on_it
    assert not near._on_land(None, {}, [0.0, 0.0, 1000.0], None)


def test_who_floats_on_the_sea_is_on_the_way_over_the_land():
    assert near._on_land(None, {}, [0.0, 0.0, -100.0], -900.0)
    assert not near._on_land(None, {}, [0.0, 0.0, 40.0], -900.0)  # on a pier


DOOR, GATE, CHEST = [0, 0, 700], [3680, 0, -288], [4064, 0, -259]


@pytest.mark.parametrize("here, goal, points", [
    (DOOR, CHEST, [[0, 0, 700], [1000, 0, 0], [3072, 0, -110]]),  # down to the pool, and from there she swims
    (GATE, DOOR, [[3072, 0, -110], [1000, 0, 0], [0, 0, 700]]),  # out again the same way
    (GATE, CHEST, []),  # no path point is on the way
    (DOOR, [1000, 0, 0], [[0, 0, 700], [1000, 0, 0]]),
])
def test_where_the_paths_end_in_a_pool_she_swims_on(here, goal, points):
    """Nornal: the chest lies a thousand units beyond the last path point. "No connected path down"."""
    pts = [(0, 0, 700), (1000, 0, 0), (3072, 0, -110)]
    grid = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1]], z_tol=100.0)
    pool = SimpleNamespace(world=SimpleNamespace(water=lambda cell: -50.0))
    way = near.path(pool, grid, _at(here), goal)
    assert way and [[round(v) for v in p] for p in way.points] == points
    dry = SimpleNamespace(world=SimpleNamespace(water=lambda cell: None))
    assert goal is not CHEST or here is not DOOR or near.path(dry, grid, _at(here), goal) is None


def test_upland_pond_does_not_discard_route_to_lowland_goal():
    """Mograsha swam in a mountain pond (water=3000) heading to Xedilian (water=0, z=680)."""
    route_pts = [[0, 400, 2900], [0, 5000, 680]]
    grid = SimpleNamespace(route=lambda here, goal, **_: route_pts)
    session = SimpleNamespace(
        world=SimpleNamespace(
            water=lambda cell: 3000.0,
            worldspace=lambda cell: "00009F18",
            water_at=lambda space, sq: 0.0,
        )
    )
    pond = _at((0, 0, 2897.5), inside=False, body={"swimming": 1, "in_water": 1, "underwater": 0})
    goal = [0.0, 5000.0, 680.0]
    assert near.in_a_lake(session, pond, goal) is False
    assert near.path(session, grid, pond, goal).points == [[0, 400, 2900]]


def test_swimming_across_dry_land_ridge_is_not_in_a_lake():
    import numpy as np

    from vibqa.play import ground as G

    n = G.SIDE
    rows = [
        [[round((200.0 if 300.0 <= j * G.STEP <= 600.0 else -200.0) / G.HEIGHT) for _ in range(n)]
         for j in range(n)]
    ]
    land = G.Ground(np.array([(G.WORLD, 0, 0)]), np.array(rows, np.int16))
    session = SimpleNamespace(
        ground=land,
        world=SimpleNamespace(
            water=lambda cell: 0.0,
            worldspace=lambda cell: "0000003C",
            water_at=lambda space, sq: 0.0,
        ),
    )
    obs = _at((200.0, 100.0, -100.0), inside=False, body={"swimming": 1, "in_water": 1, "underwater": 0})
    assert near.in_a_lake(session, obs, [200.0, 900.0, -100.0]) is False
    assert near.in_a_lake(session, obs, [600.0, 100.0, -100.0]) is True
