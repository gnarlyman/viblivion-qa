"""From where a thing in a room can be seen, and the walk to such a place."""

import math
from types import SimpleNamespace

import numpy as np
import pytest

from tests.test_play_solid import _box
from vibqa.play import levers, navgrid, skills, solid
from vibqa.play.nav import cleared, sight

BUTTON = 0x79055
ENT = {"ref": "0x00079055", "type": "ACTI", "pos": [-40.0, 0.0, 130.0]}
OBS = {"cell_id": "0x00078CAE", "cflags": 1, "mode": 1, "pos": [10.0, -130.0, 0.0], "eye": 115.0}
PIER = (-30, -70, 100, 70, 0, 400)


@pytest.fixture
def pier(monkeypatch):
    """The button is on the west face of a pier, and a path leads round it. She comes from the east."""
    grid = navgrid.NavGrid(
        pts=[(300, 0, 0), (60, -130, 0), (-250, -130, 0), (-250, 130, 0), (60, 130, 0)],
        adj=[[1, 4], [0, 2], [1, 3], [2, 4], [3, 0]], z_tol=100)
    walls, knob = np.array(_box(*PIER), float), np.array(_box(-42, -5, -31, 5, 125, 135), float)
    placed = object()
    monkeypatch.setattr(cleared, "standing", lambda session: session.walls)
    monkeypatch.setattr(cleared, "body", lambda session, ref: knob if ref == BUTTON else None)
    monkeypatch.setattr(solid, "around", lambda now, *a: walls)
    return SimpleNamespace(walls=placed, grid=grid)


def test_a_wall_hides_it_and_her_arm_is_only_so_long(pier):
    sees = sight.of(pier, OBS, ENT, 115.0, skills.PICK_DIST)
    assert sees([-120, 0, 0]) and sees([-60, -120, 0])
    assert not sees([120, 0, 0]) and not sees([10, -130, 0])  # behind the pier, and beside it
    assert not sees([-250, 0, 0])  # too far
    for spot in sight.spots(pier.grid, ENT["pos"], sees, skills.OTHER_SIDE):
        assert sees(spot) and spot[0] < -30


def test_the_way_round_ends_where_it_shows(pier):
    sees = sight.of(pier, OBS, ENT, 115.0, skills.PICK_DIST)
    way = skills._other_side(pier.grid, OBS["pos"], ENT, [], False, sees)
    assert sees(way[-1])
    old = skills._other_side(pier.grid, OBS["pos"], ENT, [])
    assert old and not sees(old[-1])  # a point of the path on another side, and nothing to see from it


def test_what_shows_from_here_is_looked_at_from_another_side(pier):
    at = [-60.0, -120.0, 0.0]
    sees = sight.of(pier, {**OBS, "pos": at}, ENT, 115.0, skills.PICK_DIST)
    old = skills._other_side(pier.grid, at, ENT, [])
    assert skills._other_side(pier.grid, at, ENT, [], False, sees) == old


def test_nothing_is_said_without_the_walls(pier):
    pier.walls = None
    assert sight.of(pier, OBS, ENT, 115.0, 150.0) is None
    pier.walls = object()
    assert sight.of(pier, {**OBS, "cflags": 0}, ENT, 115.0, 150.0) is None  # under the open sky


def test_a_small_thing_has_no_body_of_its_own(pier):
    sees = sight.of(pier, OBS, {**ENT, "ref": "0x00000B0B", "type": "MISC"}, 115.0, 150.0)
    assert sees([-120, 0, 0]) and not sees([120, 0, 0])


def test_the_way_to_a_place_between_two_points_does_not_lead_past_it(pier):
    sees = sight.of(pier, OBS, ENT, 115.0, skills.PICK_DIST)
    way = skills._soonest(pier.grid, [300.0, 0.0, 0.0], [[-100.0, -130.0, 0.0]], [], sees)
    assert way[-1] == [-100.0, -130.0, 0.0] and all(p[0] > -100 for p in way[:-1])
    assert math.dist(way[-2][:2], (60, -130)) < 1


def test_a_few_steps_are_no_way_by_the_paths(pier):
    """It stood 40 units from the place, and the paths led it round to a farther one."""
    sees = sight.of(pier, OBS, ENT, 115.0, skills.PICK_DIST)
    spot = [-60.0, -140.0, 0.0]
    assert skills._soonest(pier.grid, [0.0, -140.0, 0.0], [spot], [], sees) == [spot]
    assert sees.open([0, -140, 0], [-60, -140, 0]) and not sees.open([0, -140, 0], [0, 140, 0])


def test_the_gate_does_not_send_her_to_a_switch_that_she_gave_up():
    button = SimpleNamespace(name="Push Button", ref="00079055")
    gate = SimpleNamespace(
        name="Hidden door", over=False, once=False, plates=(), ordered=False, switches=(button,))
    assert "go_to that ref" in levers._shut(gate, button)
    text = levers._shut(gate, button, vain=True)
    assert "go_to" not in text and "every walk to it has failed" in text
