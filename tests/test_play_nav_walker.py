"""One walker for every walk: what it does when she is held up, and in which order."""

import math
from types import SimpleNamespace

import pytest

from tests.walk_world import World, at, network
from vibqa.play import footing, skills
from vibqa.play.nav.walker import Bounce, Walker


class _NoGates:
    waited, events = (0, 0), []

    def steer(self, pos, aim, steps, gains):
        return aim

    def in_front(self, obs, aim):
        return False

    def attempt(self, obs, aim, steps, blocked=False):
        return None


def _walk(world, grid, goal, most=300):
    w = Walker(world, grid, _NoGates())
    assert w.plan(world.cur, goal)
    for _ in range(most):
        obs = world.cur
        if math.dist(obs["pos"][:2], goal[:2]) < 60:
            return w, "arrived"
        if w.goal is None:
            assert w.plan(obs, goal)
        w.advance(obs)
        if end := w.go_on(obs, w.aim(obs, goal), goal):
            return w, end.detail["outcome"]
    return w, "timeout"


def test_it_keeps_to_the_path_round_a_wall():
    grid = network([(0, 0), (400, 0), (400, 800), (0, 800)])
    world = World(walls=[((-600, 300), (300, 300))], grid=grid)
    w, end = _walk(world, grid, at(0, 800))
    assert end == "arrived" and w.replans == 1 and w.rung == 0 and w.long == 1600


def test_a_barred_link_is_left_for_another_one_before_any_blind_step():
    grid = network([(0, 0), (0, 300), (0, 600), (0, 900)], [(0, 300), (250, 300), (250, 600), (0, 600)])
    world = World(walls=[((-200, 340), (200, 340))], grid=grid)
    kinds, step = [], world.step
    world.step = lambda turn, kind: kinds.append(kind) or step(turn, kind)
    w, end = _walk(world, grid, at(0, 900))
    assert end == "arrived" and w.replans == 2 and set(kinds) == {"walk"}


def test_where_nothing_helps_it_tries_each_remedy_once_and_says_so():
    world = World(walls=[((-3000, 300), (3000, 300))])
    w, end = _walk(world, None, at(0, 900))
    assert end == "stuck" and w.rung == 3 and w.frames < 1200


def test_the_remedies_are_back_once_she_is_well_past_the_place():
    rocks = [((-50, 900 + 1200 * i), (150, 900 + 1200 * i)) for i in range(6)]
    world = World(walls=rocks, interior=False)
    assert _walk(world, None, at(0, 8000))[1] == "arrived"


@pytest.mark.parametrize("opening, dives", [(-300.0, True), (-20.0, False), (None, False)])
def test_a_swimmer_who_is_held_up_goes_to_the_height_of_the_opening(monkeypatch, opening, dives):
    world = World()
    obs = {**world.cur, "body": {"swimming": 1, "in_water": 1, "underwater": 0}, "pos": [90.0, 40.0, -15.0]}
    monkeypatch.setattr(footing, "opening", lambda *_: opening)
    w = Walker(world, None, _NoGates())
    assert w.dives(obs, at(0, 900, -300)) is dives and w.depth == (opening if dives else None)
    assert not w.dives({**obs, "pos": [90.0, 40.0, opening or 0.0]}, at(0, 900, -300))  # she is there
    if dives:
        assert w.pitch(obs, at(0, 200, 0), 0.0) > 0  # the view goes down


def test_a_lock_far_back_is_no_reason():
    w = Walker(World(), None, _NoGates())
    w.locks = {"000000D5": at(0, 0), "000000D6": at(0, 5000)}
    assert w.lock_met(World().cur) == "000000D5"
    assert w.lock_met({"pos": at(0, 2500)}) is None


def test_every_walk_uses_it():
    assert issubclass(skills._ToThing, Walker) and Bounce().seen(1, at(0, 0), 10.0) == 0


def test_straight_staircase_corridor_overshoot_passes_but_corner_turn_waits():
    from vibqa.play.nav.motor import waypoint_passed

    path = [[-3697.5, 8784.6, 750.0], [-3524.3, 8767.6, 620.0]]
    pos = [-3631.9, 8791.6, 810.3]
    assert waypoint_passed(pos, path, interior=True, left_from=[-3871.6, 8766.5, 864.0])
    assert not waypoint_passed(pos, path, interior=True, left_from=[-3697.5, 8600.0, 750.0])
    detour = [[0.0, 0.0, 0.0], [200.0, 0.0, 0.0]]
    assert waypoint_passed(
        [65.0, 5.0, 0.0], detour, interior=True, detouring=True, left_from=[-200.0, 0.0, 0.0]
    )
    assert not waypoint_passed(
        [65.0, 5.0, 0.0], detour, interior=True, rejoined=True, left_from=[-200.0, 0.0, 0.0]
    )


@pytest.mark.parametrize("interior, rises", [(0, True), (1, False)])
def test_a_river_is_crossed_at_the_surface_and_not_on_its_bed(interior, rises):
    """The path leads along the bed, 420 below. vanilla_new_evil walked there until it drowned, twice."""
    w = Walker.__new__(Walker)
    w.session = SimpleNamespace(world=SimpleNamespace(water=lambda cell: 0.0))
    w.depth, w.points = None, [[150.0, 0.0, -420.0]]
    obs = {"pos": [0.0, 0.0, -200.0], "rot": [0.0, 0.0, 0.0], "cell_id": "00005E0F", "cflags": interior,
           "body": {"swimming": 1, "underwater": 1, "submerged": 1}}
    turn = w.pitch(obs, w.points[0], 0.0)
    assert (turn < 0) is rises
