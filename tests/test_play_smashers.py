"""AI-909: the floor plates of Ayleid ruins that carry whoever stands on them into the spikes."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import levers, navgrid, navguide, onward, skills, smashers
from vibqa.play import protocol as P
from vibqa.play import zones as Z

ZONE = Z.Zone((0.0, 0.0, 100.0), (180.0, 180.0, 90.0), 0.0)
PLATE = levers.Smasher("0008369C", (0.0, 0.0, 0.0), ZONE)
REST, CYCLE = 130, 640  # frames on the floor, and from one ride to the next
PTS = [(-500.0, 0.0, 0.0), (0.0, 0.0, 0.0), (500.0, 0.0, 0.0), (-400.0, -400.0, 0.0), (400.0, -400.0, 0.0)]


class _Hall:
    """The plate goes up when somebody is over it, and takes 65 health at the top."""

    new_game, seq, opt = True, 0, SimpleNamespace(senses=3)
    pace = 6.4

    def __init__(self, pos, since=0):
        self.levers = levers.Levers({}, {}, smashers={1: (PLATE,)})
        self.nav = None
        self.grid = navgrid.NavGrid(pts=PTS, adj=[[1, 3], [0, 2], [1, 4], [0, 4], [3, 2]])
        self.now, self.up_since, self.hits = 0, since, 0
        self.cur = {"mode": 1, "cflags": 1, "cell_id": "0x00000001", "pos": [*pos[:2], self._z(pos)],
                    "yaw": 0.0, "nearby": [], "hp": 400.0, "possessions": {"max_hp": 400.0}}

    def _z(self, pos):
        if self.up_since is None or max(abs(pos[0]), abs(pos[1])) > 256:
            return 25.0
        gone = self.now - self.up_since
        return 25.0 + (660.0 * math.sin(math.pi * gone / (CYCLE - REST)) if 0 < gone < CYCLE - REST else 0.0)

    def step(self, turn, kind):
        self.now += turn.frames
        pos = list(self.cur["pos"])
        if kind == "walk" and pos[2] < 60:
            aim = self.aim
            far = math.dist(pos[:2], aim[:2])
            go = min(1.0, self.pace * turn.frames / far) if far else 0.0
            pos[:2] = [a + (b - a) * go for a, b in zip(pos[:2], aim[:2], strict=True)]
        over = max(abs(pos[0]), abs(pos[1])) < 194
        if over and (self.up_since is None or self.now - self.up_since >= CYCLE):
            self.up_since, self.hits = self.now, self.hits + 1
        self.cur = {**self.cur, "pos": [*pos[:2], self._z(pos)], "frames_run": turn.frames,
                    "hp": 400.0 - 65.0 * self.hits}
        return self.cur


@pytest.fixture
def walks(monkeypatch):
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: session.grid)

    def aimed(seq, bearing, pitch, **more):
        return P.TurnFile(seq, 10, False)

    monkeypatch.setattr(skills, "walk_step", aimed)
    real = navguide._walk_points

    def points(session, grid, wps, **more):
        session.aim = wps[-1]
        return real(session, grid, wps, **more)

    monkeypatch.setattr(navguide, "_walk_points", points)


def test_carried_up_she_waits_until_it_is_down():
    hall = _Hall([100.0, 0.0], since=-100)
    assert hall.cur["pos"][2] > 300
    out = smashers.ride(hall)
    assert out["frames"] > 300 and hall.cur["pos"][2] < smashers.UP and smashers.ride(hall) is None


def test_then_she_steps_off_before_it_goes_again(walks):
    hall = _Hall([100.0, 0.0], since=-100)
    out = smashers.aside(hall)
    assert out["outcome"] == "arrived" and out["off_plate"] and hall.hits == 0
    assert max(map(abs, hall.cur["pos"][:2])) > smashers.HALF and hall.cur["pos"][2] == 25.0
    assert smashers.aside(hall) is None and smashers.on(hall) is None


@pytest.mark.parametrize("change", [
    {"pos": [300.0, 0.0, 25.0]}, {"pos": [0.0, 0.0, 1500.0]}, {"cell_id": "0x00000002"}, {"mode": 2}])
def test_elsewhere_there_is_no_plate(change):
    hall = _Hall([0.0, 0.0])
    hall.cur.update(change)
    assert smashers.on(hall) is None and smashers.ride(hall) is None


def test_without_path_data_she_takes_the_nearest_edge():
    hall = _Hall([150.0, -40.0])
    hall.grid = None
    assert smashers._beside(hall, PLATE)[:2] == [336.0, -40.0]


def test_off_one_plate_is_not_onto_the_next(walks):
    hall = _Hall([-150.0, 0.0])
    row = tuple(PLATE._replace(pos=(x, 0.0, 0.0)) for x in (-512.0, 0.0, 512.0))
    hall.levers = levers.Levers({}, {}, smashers={1: row})
    assert smashers._beside(hall, PLATE) == [-400.0, -400.0, 0.0]  # not the nearer point on the one beside it
    hall.grid = None
    assert smashers._beside(hall, PLATE)[0] == -150.0  # sideways, not along the row


@pytest.mark.parametrize(("z", "on", "carried"), [
    (182.7, True, False), (150.0, True, True), (-346.8, True, True), (400.0, False, False)])
def test_a_floor_that_sinks_is_waited_for_too(z, on, carried):
    hall = _Hall([0.0, 0.0])
    plate = PLATE._replace(pos=(0.0, 0.0, 160.0), sinks=True)
    hall.levers = levers.Levers({}, {}, smashers={1: (plate,)})
    hall.cur["pos"][2] = z
    assert (smashers.on(hall) is not None) == on
    assert on and smashers._riding(plate, hall.cur["pos"]) == carried or not on
    steps = iter((-346.8, -100.0, 120.0, 182.7))
    hall.step = lambda turn, kind: hall.cur.update(pos=[0.0, 0.0, next(steps)], frames_run=30) or hall.cur
    out = smashers.ride(hall)
    assert (out is not None) == carried and (not carried or hall.cur["pos"][2] == 182.7)


def test_rejoin_path_leaves_the_plate_first(walks):
    hall = _Hall([100.0, 0.0], since=-100)
    assert navguide.rejoin_path(hall)["off_plate"]


def test_nothing_is_decided_on_the_plate():
    hall = _Hall([100.0, 0.0])
    seen = {"mode": "game", "last": {}}
    for _ in range(smashers.TRIES):
        assert onward._off_it(hall, seen) == {"action": {"type": "rejoin_path"}, "why": smashers.WHY}
    assert onward._off_it(hall, seen) is None  # it does not work: whoever plays decides
    hall.cur["pos"] = [600.0, 0.0, 25.0]
    assert onward._off_it(hall, seen) is None and hall._off_plate == 0


def test_a_way_round_the_plate_is_preferred():
    grid = _Hall([600.0, 0.0]).grid
    grid._index()
    assert [0.0, 0.0, 0.0] in [list(p) for p in grid.route([-500.0, 0.0, 0.0], [500.0, 0.0, 0.0])]
    grid.mark_zone(ZONE, navgrid.SMASHED)
    assert [0.0, 0.0, 0.0] not in [list(p) for p in grid.route([-500.0, 0.0, 0.0], [500.0, 0.0, 0.0])]


def test_only_a_plate_with_a_zone_over_it_goes_up():
    placed = {1: (10, (0.0, 0.0, 0.0), 0), 2: (11, (0.0, 0.0, 100.0), 1), 3: (10, (900.0, 0.0, 0.0), 0),
              4: (12, (5.0, 0.0, 0.0), 0)}
    for name, sinks in (("arfloorsmasher01", False), ("traps\\artrapspikepit01", True)):
        models = {10: rf"dungeons\ayleidruins\interior\{name}.nif", 12: "x.nif"}
        found = levers._smashers(placed, dict.fromkeys(placed, 7), models, {2: ZONE})
        assert found == {7: (levers.Smasher("00000001", (0.0, 0.0, 0.0), ZONE, sinks),)}
