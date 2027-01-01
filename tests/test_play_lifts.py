"""AI-586: the lifts in the towers of Oblivion planes, and the bridges between those towers."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import floorroute, levers, lifts, navgrid, results, skills, trip
from vibqa.play import protocol as P
from vibqa.play import world as W

LOW, HIGH = (0.0, 0.0, 10.0), (0.0, 0.0, 1000.0)
FOOT, TOP = [[400.0, 0.0, 0.0], [0.0, 400.0, 0.0]], [[400.0, 0.0, 1000.0], [0.0, 400.0, 1000.0]]
BELOW, ABOVE = levers.Switch("00000A01", "Ascension Call", (500.0, 60.0, 90.0)), levers.Switch(
    "00000A02", "Ascension Call", (500.0, 60.0, 1090.0))
LIFT = levers.Lift("00000F00", "Corpse Masher", 1, LOW, HIGH, (BELOW, ABOVE))


REST = -442.7  # what the model file says of the middle of the plate
SHAFT = 150.0


class _Tower:
    """The lift as the scripts of the game work it: a switch or a zone turns it over, nothing does while it
    moves, and a zone with her in it does it again every six seconds."""

    new_game, opt = True, SimpleNamespace(senses=3)

    def __init__(self, pos, up=False, seen=True):
        self.levers = levers.Levers({}, {}, {}, {1: (LIFT,)}, poses={0xF00: (REST, 1.0)})
        self._stash, self.world, self.asked, self.seq, self.seen = {"hours": 5.0}, None, [], 0, seen
        self.up, self.plate, self.timer, self.busy = up, HIGH[2] - LOW[2] if up else 0.0, 0, False
        self.zones, self.uses = {False: 0, True: 0}, 0
        self.cur = {"mode": 1, "cflags": 1, "cell_id": "0x00000001", "pos": list(pos), "world_frame": 0,
                    "hp": 100.0, "possessions": {"max_hp": 100.0}}
        self.cur["nearby"] = self._rows()
        lifts.observe(self)

    def _rows(self):
        return [{"ref": "0x00000F00", "ft": 18, "pos": list(LOW),
                 "mid": [0.0, 0.0, LOW[2] + REST + self.plate]}] if self.seen else []

    def use(self):
        if not self.busy:
            self.busy, self.up, self.timer, self.uses = True, not self.up, P.SHIM_FPS, self.uses + 1

    def _frame(self, pos):
        on = math.dist(pos[:2], LOW[:2]) < SHAFT
        for above, floor in ((False, LOW[2]), (True, HIGH[2])):
            self.zones[above] -= 1
            if on and abs(pos[2] - floor) < 80 and self.zones[above] <= 0:
                self.use()
                self.zones[above] = 6 * P.SHIM_FPS
        aboard = on and abs(pos[2] - (LOW[2] + self.plate + lifts.ABOVE)) < 60
        if self.busy and self.timer > 0:
            self.timer -= 1
        elif self.busy:
            goal, stride = HIGH[2] - LOW[2] if self.up else 0.0, (HIGH[2] - LOW[2]) / (12 * P.SHIM_FPS)
            self.plate += max(-stride, min(stride, goal - self.plate))
            self.busy = abs(self.plate - goal) > 0.01
        if on:
            pos[2] = LOW[2] + self.plate + lifts.ABOVE if aboard else LOW[2] - 23

    def step(self, tf, kind):
        pos = list(self.cur["pos"])
        if "0x39" in tf.text() and skills._target_ref(self.cur) in (BELOW.ref, ABOVE.ref):
            self.use()
        for _ in range(tf.frames):
            self._frame(pos)
        self.cur = {**self.cur, "pos": pos, "world_frame": self.cur["world_frame"] + tf.frames,
                    "frames_run": tf.frames, "nearby": self._rows()}
        lifts.observe(self)  # as every step of a session does
        return self.cur

    def walk_to(self, pos, frames=120):
        """She is there after that time, and the lift does what it does meanwhile."""
        self.cur = {**self.cur, "pos": list(pos)}
        self.step(P.TurnFile(self.seq, frames, False), "walk")


ON_LOW, ON_HIGH = [5.0, 0.0, LOW[2] + lifts.ABOVE], [5.0, 0.0, HIGH[2] + lifts.ABOVE]
UPWARD, DOWNWARD = [list(LOW), list(HIGH), TOP[0]], [list(HIGH), list(LOW), FOOT[0]]


@pytest.fixture
def walks(monkeypatch):
    """To go to a switch puts her before it."""
    def go(session, ref, **_):
        session.asked.append(ref)
        switch = next(s for s in LIFT.calls if s.ref == ref)
        session.cur = {**session.cur, "target": {"ref": f"0x{ref}"}}
        session.walk_to([*switch.pos[:2], switch.pos[2] - 90])
        return {"outcome": "arrived", "steps": 5, "frames": 120}

    monkeypatch.setattr(skills, "_go_to", go)


def _far(z):
    return [400.0, 0.0, z]


def test_she_stands_on_it_until_it_is_up_and_until_it_is_down():
    tower = _Tower(ON_LOW)
    out = lifts.ride(tower, UPWARD)
    assert (out["outcome"], out["points"]) == (lifts.CARRIED, 2) and tower.cur["pos"][2] > 990
    assert lifts.stands(tower, LIFT) is True and lifts.is_up(tower, LIFT)
    out = lifts.ride(tower, [list(LOW), FOOT[0]])  # and down again: the first point was passed already
    assert (out["outcome"], out["points"]) == (lifts.CARRIED, 1) and tower.cur["pos"][2] < 60
    assert lifts.stands(tower, LIFT) is False and not lifts.is_up(tower, LIFT)


def test_a_way_past_the_lift_is_walked():
    tower = _Tower(ON_LOW)
    assert lifts.ride(tower, [list(LOW), FOOT[1]]) is None and lifts.ride(tower, []) is None
    tower.cur["pos"] = _far(0.0)
    assert lifts.ride(tower, UPWARD) is None  # she has to get there first
    tower.levers, tower.cur["pos"] = None, ON_LOW
    assert lifts.ride(tower, UPWARD) is None


@pytest.mark.parametrize("pos, way, switch", [(_far(1000.0), DOWNWARD, ABOVE), (_far(0.0), UPWARD, BELOW),
                                              ([5.0, 0.0, LOW[2] - 23], UPWARD, BELOW)])
def test_she_neither_steps_into_the_shaft_nor_stands_below_the_plate(pos, way, switch):
    """In vanilla_new_knight_031 she stood in the pit while it was above, waited, and fell down it later."""
    tower = _Tower(pos, up=way is UPWARD)
    out = lifts.ride(tower, way)
    assert (out["outcome"], out["lift"], out["frames"]) == (lifts.AWAY, LIFT.ref, 0)
    assert switch.ref in out["hint"] and {BELOW, ABOVE} - {switch} and not tower.uses


def test_a_plate_on_its_way_to_her_is_waited_for_beside_the_shaft(walks):
    tower = _Tower(_far(0.0), up=True)
    tower.use()
    tower.walk_to(_far(0.0), 5 * P.SHIM_FPS)
    assert lifts.stands(tower, LIFT) is None and lifts.ride(tower, UPWARD)["outcome"] == lifts.AWAY
    assert lifts.call(tower, LIFT.ref)["outcome"] == lifts.CALLED and tower.uses == 1  # not sent away again
    assert lifts.stands(tower, LIFT) is False


@pytest.mark.parametrize("up", [True, False])
def test_the_switch_brings_the_lift_and_never_sends_it_away(walks, up):
    tower = _Tower(_far(0.0), up=up)
    assert lifts.at_hand(tower, BELOW.ref) is (not up) and lifts.at_hand(tower, LIFT.ref)
    assert not lifts.at_hand(tower, "00000ABC") and not lifts.at_hand(tower, None)
    out = lifts.call(tower, LIFT.ref)
    assert out["outcome"] == lifts.CALLED and tower.uses == int(up) and lifts.stands(tower, LIFT) is False


def test_what_she_knows_stands_in_when_nobody_sees_the_plate(walks):
    tower = _Tower(_far(1000.0), seen=False)
    assert lifts.height(tower, LIFT) is None and lifts.in_transit(tower) is None
    assert lifts.call(tower, LIFT.ref)["outcome"] == lifts.CALLED and lifts.is_up(tower, LIFT)
    tower._stash["hours"] += levers.HOURS
    assert not lifts.is_up(tower, LIFT)  # after three days it lies below again


def test_who_is_carried_is_told_so_and_waits_until_it_stands():
    """A plan that comes while she is halfway up must not hold the lift for broken (AI-1099)."""
    tower = _Tower(ON_LOW)
    assert lifts.in_transit(tower) is None and lifts.settle(tower) is None
    tower.walk_to(ON_LOW, 4 * P.SHIM_FPS)
    at = lifts.in_transit(tower)
    assert at == {"lift": LIFT.ref, "dir": "up", "z": tower.cur["pos"][2]} and at["z"] > 100
    assert lifts.in_transit(tower, {**tower.cur, "pos": _far(0.0)}) is None  # beside it
    out = lifts.ride(tower, [TOP[1]])  # a way that knows of no lift: it was laid on the ground
    assert (out["outcome"], out["points"]) == (lifts.CARRIED, 0) and lifts.stands(tower, LIFT) is True


def test_who_stays_on_it_is_taken_back_and_gets_there_all_the_same():
    tower = _Tower(ON_HIGH, up=True)
    tower.walk_to(ON_HIGH, 6 * P.SHIM_FPS)  # it has left with her, and she wants to go up
    assert lifts.in_transit(tower)["dir"] == "down"
    assert lifts.ride(tower, UPWARD)["outcome"] == lifts.CARRIED and tower.cur["pos"][2] > 990


def test_a_lift_that_does_not_leave_is_no_reason_to_give_the_way_up(monkeypatch):
    tower = _Tower(ON_LOW)
    monkeypatch.setattr(tower, "use", lambda: None)
    out = lifts.ride(tower, UPWARD)
    assert out["outcome"] == lifts.WAITS and out["frames"] <= lifts.LEAVES + lifts.STEP and out["hint"]
    read = results.ActionResult.from_legacy("go_to", out)
    assert read.status is results.ActionStatus.INTERRUPTED


def test_who_walks_to_the_plate_itself_calls_it_first():
    tower = _Tower(_far(0.0), up=True)
    assert lifts.ride(tower, [FOOT[1]], list(LOW))["outcome"] == lifts.AWAY
    assert lifts.ride(tower, [FOOT[1]], FOOT[1]) is None and lifts.ride(tower, [FOOT[1]]) is None
    assert lifts.ride(_Tower(_far(0.0)), [FOOT[1]], list(LOW)) is None


def test_the_walk_calls_the_lift_and_goes_on(walks):
    tower = _Tower(_far(1000.0))

    def walk():
        tower.asked.append("walk")
        if (found := lifts.ride(tower, DOWNWARD)) is not None:
            return found
        return {"outcome": "arrived", "steps": 5, "frames": 60}

    out = trip.run(tower, walk, lambda: list(LOW))
    assert tower.asked[:3] == ["walk", ABOVE.ref, "walk"] and lifts.stands(tower, LIFT) is True
    assert "called the lift" in out["went_on_after"]


def test_both_rings_are_joined_by_way_of_the_plate():
    pts = [tuple(p) for p in (*FOOT, *TOP)]
    room = navgrid.NavGrid(pts=pts, adj=[[1], [0], [3], [2]], z_tol=navgrid.START_Z_TOL)
    whole = navgrid.NavGrid(pts=[], adj=[], interiors={1: room})
    assert floorroute.part_at(room, FOOT[0]) != floorroute.part_at(room, TOP[0])
    grid = navgrid._add_lifts(whole, {1: (LIFT,), 2: (LIFT,)}).for_cell(1)
    assert floorroute.part_at(grid, FOOT[0]) == floorroute.part_at(grid, TOP[0])
    way = grid.route(FOOT[0], TOP[1])
    assert [tuple(p) for p in way].count(LOW) == [tuple(p) for p in way].count(HIGH) == 1
    assert LOW not in [tuple(p) for p in grid.route(FOOT[0], FOOT[1])]  # not across the plate


@pytest.mark.parametrize("ring, start, door", [(FOOT, FOOT[0], [300.0, 0.0, 1010.0]),
                                               (TOP, TOP[0], [300.0, 0.0, 20.0])])
def test_a_lift_with_paths_on_one_level_only_leads_to_the_other(ring, start, door):
    """AI-668: the way out of Blood Well is a door beside the plate, and no path is drawn up there."""
    room = navgrid.NavGrid(pts=[tuple(p) for p in ring], adj=[[1], [0]], z_tol=navgrid.START_Z_TOL)
    whole = navgrid.NavGrid(pts=[], adj=[], interiors={1: room})
    grid = navgrid._add_lifts(whole, {1: (LIFT,)}).for_cell(1)
    assert floorroute.part_at(grid, start) == floorroute.part_at(grid, door)
    way = grid.route(start, door)
    ends = [LOW, HIGH] if ring is FOOT else [HIGH, LOW]
    assert [tuple(p) for p in way if tuple(p) in (LOW, HIGH)] == ends and list(way[-1]) == door


def test_two_trigger_zones_above_each_other_are_a_lift():
    zone = "scn Zone\nref me\nbegin ontrigger\nset me to getparentref\nme.activate\nend\n"
    call = "scn Call\nref me\nbegin onactivate\nset me to getparentref\nme.activate\nend\n"
    lift = "scn Lift\nbegin onactivate\nplaygroup forward 1\nend\n"
    scripts = {0xF00: lift, 1: zone, 2: zone, 3: call, 0xF01: lift, 5: zone}
    names = {0xF00: "Corpse Masher", 3: "Ascension Call", 0xF01: "Plate"}
    placed = {0xF00: (0, LOW, 0), 1: (0, (0.0, 0.0, 60.0), 0xF00), 2: (0, (0.0, 0.0, 1050.0), 0xF00),
              3: (0, ABOVE.pos, 0xF00), 0xF01: (0, LOW, 0), 5: (0, LOW, 0xF01)}
    found = levers._lifts(placed, dict.fromkeys(placed, 1), lambda r: names.get(r, ""),
                          lambda r: scripts.get(r, ""))
    assert found == {1: (levers.Lift("00000F00", "Corpse Masher", 1, LOW, (0.0, 0.0, 1000.0), (
        levers.Switch("00000003", "Ascension Call", ABOVE.pos),)),)}  # one zone alone is a trap


# --- Bridges ---

PLANE, LAND = 0x99, 0x10
ONE, TWO, THREE = 0x21, 0x22, 0x23


def _plane(*doors):
    """Towers on a flat land. Each door is (tower, position of its outside)."""
    cells = {LAND: W._Cell("", PLANE, (0, 0)), 0x01: W._Cell("", 0x3C, (0, 0)),
             0x02: W._Cell("House", None, None),
             **{t: W._Cell(f"Tower {t:X}", None, None) for t in (ONE, TWO, THREE)}}
    records = [W._Record(0xA0, 0x01, "DOOR", "Oblivion Gate", (0.0, 0.0, 0.0), leads=(PLANE,)),
               W._Record(0x91, 0x01, "DOOR", "Door", (9.0, 9.0, 0.0), 0x92),
               W._Record(0x92, 0x02, "DOOR", "Door", (0.0, 0.0, 0.0), 0x91)]
    for n, (tower, pos) in enumerate(doors):
        records += [W._Record(0x100 + n, LAND, "DOOR", "Door", pos, 0x200 + n),
                    W._Record(0x200 + n, tower, "DOOR", "Door", (0.0, 0.0, 0.0), 0x100 + n)]
    pts = [(500.0 * i, 0.0, 0.0) for i in range(9)]
    grid = navgrid.NavGrid(pts=pts, adj=[[j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)])
    nav = SimpleNamespace(for_cell=lambda cell: None, for_world={PLANE: grid}.get)
    return nav, W.World(cells, {0x3C: "Tamriel", PLANE: "Wastes of Oblivion"}, records), grid


def test_a_bridge_joins_two_tower_doors_high_above_the_land():
    a, b = (500.0, 100.0, 2500.0), (3000.0, 100.0, 2500.0)
    nav, world, grid = _plane((ONE, a), (TWO, b), (THREE, (3500.0, 0.0, 0.0)))
    world.atlas.walk_on(nav)
    here, there, below = (world.atlas.place(LAND, p) for p in (a, b, (500.0, 0.0, 0.0)))
    assert here == there != below and None not in (*here, *below)
    points = len(grid.pts)
    assert points > 9 + 2500 / floorroute.PLANK
    world.atlas.place(LAND, list(a))
    assert len(grid.pts) == points  # once


def test_a_path_that_runs_above_a_bridge_does_not_hide_it():
    """Before Leyawiin a path leads over the bridges of two towers, 430 higher. Without points on them their
    doors stood on no floor, and Brienne was told to walk there over the lava."""
    a, b = (500.0, 100.0, 2500.0), (3000.0, 100.0, 2500.0)
    nav, world, grid = _plane((ONE, a), (TWO, b))
    grid.pts += [(500.0 * i, 0.0, 3200.0) for i in range(9)]
    grid.adj += [[9 + j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)]
    grid._index()
    world.atlas.walk_on(nav)
    here, there, above, below = (world.atlas.place(LAND, p) for p in (
        a, b, (500.0, 0.0, 3200.0), (500.0, 0.0, 0.0)))
    assert here == there and len({here, above, below}) == 3 and None not in (*here, *above, *below)


def test_an_isle_that_no_path_comes_near_belongs_to_the_nearest_one():
    """From a cave in the lava every place of the plane was "on foot", also what lies behind shut gates."""
    nav, world, grid = _plane((ONE, (4000.0, 9000.0, 0.0)), (TWO, (3000.0, 0.0, 0.0)))
    grid.pts += [(500.0 * i, -5000.0, 0.0) for i in range(3)]
    grid.adj += [[10], [9, 11], [10]]
    world.atlas.walk_on(nav)
    isle, near, far = (world.atlas.place(LAND, p) for p in (
        (4000.0, 9000.0, 0.0), (4000.0, 0.0, 0.0), (500.0, -5000.0, 0.0)))
    assert isle == near != far and None not in isle
    assert world.atlas.place(LAND, (4000.0, 100.0, 1000.0))[1] is None  # up there, over a path


@pytest.mark.parametrize("other", [
    (TWO, (3000.0, 100.0, 2300.0)),  # not level
    (TWO, (4000.0, 100.0, 2500.0)),  # too far for one
    (ONE, (3000.0, 100.0, 2500.0)),  # another door of the same tower
    (TWO, (3000.0, 0.0, 0.0)),  # on the ground
])
def test_no_bridge_is_made_up(other):
    nav, world, grid = _plane((ONE, (500.0, 100.0, 2500.0)), other)
    world.atlas.walk_on(nav)
    world.atlas.place(LAND, [0.0, 0.0, 0.0])
    assert len(grid.pts) == 9
