"""The one answer to "which points to go by to that spot", and when there is none."""

from types import SimpleNamespace

import pytest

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
