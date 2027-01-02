"""One walker for every walk: what it does when she is held up, and in which order."""

import math
from types import SimpleNamespace

import pytest

from tests.walk_world import SPEED, World, at, network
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


class _Hillside(World):
    """Level land, then a slope to the north. In the air she goes on only while a key is held."""

    def __init__(self, slope, grid):
        self.slope, self.down, self.longest = slope, 0.0, 0.0
        super().__init__(grid=grid, interior=False)
        self.body.update(support=2, fall_time=0.0)
        self.cur = self.obs(0)

    def move(self, dx, dy):
        super().move(dx * 7.6 / SPEED, dy * 7.6 / SPEED)  # units a frame: as fast as Veyra

    def fall(self):
        land = -self.slope * max(0.0, self.pos[1] - at(0, 300)[1])
        self.down += 690.0 / 60 ** 2  # as recorded
        self.pos[2] -= self.down
        aloft = self.pos[2] > land + 4.0
        if not aloft:
            self.pos[2], self.down = land, 0.0
        self.body.update(support=0 if aloft else 2,
                         fall_time=self.body["fall_time"] + 1 / 60 if aloft else 0.0)
        self.longest = max(self.longest, self.body["fall_time"])


@pytest.mark.parametrize("slope, lets_go", [(1.0, True), (0.3, False)])
def test_down_a_steep_path_she_lets_go_before_the_flight_gets_long(slope, lets_go):
    # batch1_neutral_189 ran down the trails of the Fringe, flew for 1.4 seconds and more, and was hurt.
    foot = (0, 3000, -slope * 2700)
    grid = network([(0, 0, 0), (0, 300, 0), foot])
    world = _Hillside(slope, grid)
    kinds, step = [], world.step
    world.step = lambda turn, kind: kinds.append(kind) or step(turn, kind)
    w, end = _walk(world, grid, at(*foot))
    assert end == "arrived" and w.rung == 0
    assert world.longest < 1.1 and ("let_go" in kinds) is lets_go


def _flight(way, *samples):
    """A walker with this way before it, after these samples of (position, seconds in the air)."""
    world = World(interior=False)
    w = Walker(world, None, SimpleNamespace())
    w.left_from, *w.points = [list(p) for p in way]
    for pos, fall_time in samples:
        obs = dict(pos=list(pos), body=dict(support=0 if fall_time else 2, fall_time=fall_time, in_water=0))
        w._feel(obs)
    return w, obs


TRAIL = [(29700, 67100, 3950), (29690, 68000, 3730), (29400, 68500, 3500)]


@pytest.mark.parametrize("way, samples, no_fall", [
    # lab_fall2: a jump on the way down, fast at the end.
    (TRAIL, [((29697, 67121, 3940), 0), ((29696, 67434, 4067), .61), ((29696, 67761, 3985), 1.29)], True),
    # Like lab_fall3: 346 below where it began, but the jump went up before that.
    (TRAIL, [((29697, 67121, 4076), 0), ((29696, 67434, 4240), .74), ((29690, 68000, 3730), 0)], False),
    # Let go in time, and down on the trail.
    (TRAIL, [((29697, 67121, 3940), 0), ((29696, 67700, 3850), .8), ((29696, 67800, 3778), 0)], True),
    # Down from one hop, and at once in the air again: each flight counts for itself.
    (TRAIL, [((29697, 67121, 4076), 0), ((29696, 67300, 4180), .5), ((29696, 67500, 3930), 0),
             ((29696, 67560, 3925), .1)], True),
    # batch1_neutral_189 t27935: 399 below, and still in the air. She can let go yet, but not at 538.
    (TRAIL, [((29697, 67121, 3940), 0), ((29696, 67700, 3541), 1.23)], True),
    (TRAIL, [((29697, 67121, 3940), 0), ((29696, 67700, 3402), 1.43)], False),
    # Off a ledge, 221 deep: unhurt, but the way goes on up there (AI-345).
    ([(0, 0, 500), (0, 900, 500)], [((0, 300, 500), 0), ((60, 400, 400), .5), ((60, 400, 279), 0)], False),
    # As deep as hurts, though the trail is down there too.
    (TRAIL, [((29697, 67121, 4400), 0), ((29690, 67900, 3900), 1.2), ((29690, 68000, 3730), 0)], False),
])
def test_what_counts_as_a_fall_is_how_far_she_came_down(way, samples, no_fall):
    w, obs = _flight(way, *samples)
    assert w.no_fall(obs) is no_fall


def test_where_nothing_helps_it_tries_each_remedy_once_and_says_so():
    world = World(walls=[((-3000, 300), (3000, 300))])
    w, end = _walk(world, None, at(0, 900))
    assert end == "stuck" and w.rung == 3 and w.frames < 1200


def test_two_places_where_nothing_helps_do_not_give_each_other_new_tries():
    """Veyra ran from one end of a flooded pit to the other for ten minutes: each time she got stuck the new
    path began at the other end, and on the way there she had all her tries again."""
    class ToTheOtherEnd:
        def route(self, start, goal, avoid=(), **_):
            side = -900 if start[0] > at(0, 0)[0] else 900
            return [list(start), at(side, 0), at(side, 600), list(goal)]

    world = World(walls=[((-3000, 300), (3000, 300))])
    w, end = _walk(world, ToTheOtherEnd(), at(0, 900), most=1500)
    assert end == "stuck" and len(w._tried) <= 6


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


@pytest.mark.parametrize("aside, depth", [(100.0, -240.0), (30.0, None)])
def test_past_the_arch_she_comes_up_to_the_point_of_the_path(aside, depth):
    world = World()
    w = Walker(world, None, _NoGates())
    w.points, w.depth = [at(0, 0, -110), at(0, 900, 0)], -240.0
    w.advance({**world.cur, "body": {"swimming": 1, "underwater": 1}, "pos": at(aside, 0, -240)})
    assert w.depth == depth and len(w.points) == 2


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


class _FullInn(World):
    """Each step goes on until the next one is there. As recorded in the West Weald Inn: 82 units from a
    stand, 160 on the run, and 77 more while she turns round."""

    runs = False

    def step(self, turn, kind):
        yaw, spot = self.yaw, list(self.pos)
        goes = [line for line in turn.lines if "key_down" in line]
        frames = super().step(turn, kind)["frames_run"]
        if len(goes) == 1:
            self.runs = False  # a careful step, without the Run key
            return self.cur
        whole, yaw = (160.0 if self.runs else 82.0, self.yaw) if goes else (77.0 if self.runs else 0.0, yaw)
        rest = whole - math.dist(spot[:2], self.pos[:2])
        for _ in range(10):
            self.move(math.sin(yaw) * rest / 10, math.cos(yaw) * rest / 10)
        self.runs, self.cur = bool(goes), self.obs(frames)
        return self.cur


INN = [(-383, -210), (-519, -189), (-553, -107), (-564, -4), (-551, 133), (-547, 248),
       (-628, 334), (-739, 434)]


@pytest.mark.parametrize("bend", [1, -1])
def test_a_corner_she_runs_over_within_one_step_is_behind_her(bend):
    """batch1_knight_228 ran to and fro over the second point for 18 steps, until the time was up."""
    grid = network([((x + 387) * bend, y + 208) for x, y in INN])
    world = _FullInn(grid=grid)
    w, end = _walk(world, grid, at((-739 + 387) * bend, 434 + 208), most=18)
    assert end == "arrived" and w.replans == 1 and w.rung == 0


def test_only_her_own_step_tells_what_she_ran_over():
    grid = network([(0, 0), (136, 21), (170, 103), (181, 206)])
    world = World(grid=grid)
    w = Walker(world, grid, _NoGates())
    assert w.plan(world.cur, at(181, 206))
    w.points = [at(136, 21), at(170, 103), at(181, 206)]
    before, after = at(81, 12), at(240, 35)
    for stride, left in (([before, after], 2), ([before, at(200, 29)], 3), ([], 3)):
        w.points, w._stride = [at(136, 21), at(170, 103), at(181, 206)], stride
        w.advance({**world.cur, "pos": after})
        assert len(w.points) == left and not w._stride
    w.exact, w.points, w._stride = True, [at(136, 21), at(170, 103), at(181, 206)], [before, after]
    w.advance({**world.cur, "pos": after})
    assert len(w.points) == 3  # round something in the way: she has to meet it


def test_advance_runs_footing_ahead_when_points_are_empty(monkeypatch):
    seen = []

    def fake_ahead(session, obs, wps):
        seen.append(list(wps))
        return [[100.0, 50.0, 0.0]] if wps else []

    monkeypatch.setattr(footing, "ahead", fake_ahead)
    world = World(interior=False)
    origin = at(0, 0)
    obs = {**world.cur, "pos": list(origin)}

    w = Walker(world, None, _NoGates())
    w.goal = [origin[0] + 1000.0, origin[1], origin[2]]
    w.advance(obs)
    assert seen[-1] == [w.goal] and w.points == [[100.0, 50.0, 0.0]]

    w.points = []
    w.goal = [origin[0] + 400.0, origin[1], origin[2]]
    w.advance(obs)
    assert seen[-1] == [[pytest.approx(origin[0] + 310.0), origin[1], origin[2]]]
    assert w.points == [[100.0, 50.0, 0.0]]

    w.points = []
    w.goal = [origin[0] + 200.0, origin[1], origin[2]]
    w.advance(obs)
    assert seen[-1] == [] and w.points == []
