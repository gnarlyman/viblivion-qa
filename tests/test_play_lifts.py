"""AI-586: the lifts in the towers of Oblivion planes, and the bridges between those towers."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import floorroute, levers, lifts, navgrid, skills, trip
from vibqa.play import protocol as P
from vibqa.play import world as W

LOW, HIGH = (0.0, 0.0, 10.0), (0.0, 0.0, 1000.0)
FOOT, TOP = [[400.0, 0.0, 0.0], [0.0, 400.0, 0.0]], [[400.0, 0.0, 1000.0], [0.0, 400.0, 1000.0]]
BELOW, ABOVE = levers.Switch("00000A01", "Ascension Call", (500.0, 60.0, 90.0)), levers.Switch(
    "00000A02", "Ascension Call", (500.0, 60.0, 1090.0))
LIFT = levers.Lift("00000F00", "Corpse Masher", 1, LOW, HIGH, (BELOW, ABOVE))


class _Tower:
    """The lift leaves a second after she steps on it, or not at all when it is on the other level."""

    new_game, seq, opt = True, 0, SimpleNamespace(senses=3)

    def __init__(self, pos, up=False):
        self.levers = levers.Levers({}, {}, {}, {1: (LIFT,)})
        self._stash, self.lift_up, self.since, self.world, self.asked = {"hours": 5.0}, up, None, None, []
        self.cur = {"mode": 1, "cflags": 1, "cell_id": "0x00000001", "pos": list(pos), "world_frame": 0,
                    "nearby": [], "hp": 100.0, "possessions": {"max_hp": 100.0}}

    def step(self, tf, kind):
        now, pos = self.cur["world_frame"] + tf.frames, list(self.cur["pos"])
        if "0x39" in tf.text() and skills._target_ref(self.cur) in (BELOW.ref, ABOVE.ref):
            self.lift_up = pos[2] > 500
        if self.since is None and math.dist(pos[:2], LOW[:2]) < 60 and self.lift_up is (pos[2] > 500):
            self.since = now
        if self.since is not None and (gone := (now - self.since) / P.SHIM_FPS - 1) > 0:
            way = min(1.0, gone / 12) * (HIGH[2] - LOW[2])
            pos[2] = HIGH[2] - way if self.lift_up else LOW[2] + way
            if gone >= 12:
                self.lift_up, self.since = not self.lift_up, None
        self.cur = {**self.cur, "pos": pos, "world_frame": now, "frames_run": tf.frames}
        return self.cur


def test_she_stands_on_it_until_it_is_up():
    tower = _Tower([5.0, 0.0, 10.0])
    out = lifts.ride(tower, [list(LOW), list(HIGH), TOP[0]])
    assert (out["outcome"], out["points"]) == ("carried", 2) and tower.cur["pos"][2] == 1000.0
    assert lifts.is_up(tower, LIFT) and out["frames"] < lifts.RIDE
    out = lifts.ride(tower, [list(LOW), FOOT[0]])  # and down again: the first point was passed already
    assert (out["outcome"], out["points"]) == ("carried", 1) and tower.cur["pos"][2] == 10.0
    assert not lifts.is_up(tower, LIFT)


def test_a_way_past_the_lift_is_walked():
    tower = _Tower([5.0, 0.0, 10.0])
    assert lifts.ride(tower, [list(LOW), FOOT[1]]) is None and lifts.ride(tower, []) is None
    tower.cur["pos"] = [400.0, 0.0, 0.0]
    assert lifts.ride(tower, [list(LOW), list(HIGH)]) is None  # she has to get there first
    tower.levers = None
    tower.cur["pos"] = [5.0, 0.0, 10.0]
    assert lifts.ride(tower, [list(LOW), list(HIGH)]) is None


def test_she_does_not_step_into_the_shaft_when_it_is_away():
    tower = _Tower([400.0, 0.0, 1000.0])
    out = lifts.ride(tower, [list(HIGH), list(LOW), FOOT[0]])
    assert out["outcome"] == lifts.AWAY and out["lift"] == LIFT.ref and not out["frames"]
    assert ABOVE.ref in out["hint"] and BELOW.ref not in out["hint"]
    # Below there is only its plate missing: she finds out by waiting on the spot, and her step calls it.
    tower = _Tower([5.0, 0.0, 10.0], up=True)
    out = lifts.ride(tower, [list(LOW), list(HIGH)])
    assert out["outcome"] == lifts.AWAY and BELOW.ref in out["hint"] and not lifts.is_up(tower, LIFT)
    assert out["frames"] <= lifts.STARTS + lifts.STEP


def test_after_three_days_it_lies_below_again():
    tower = _Tower([5.0, 0.0, 10.0])
    lifts.ride(tower, [list(LOW), list(HIGH)])
    assert lifts.is_up(tower, LIFT)
    tower._stash["hours"] += levers.HOURS
    assert not lifts.is_up(tower, LIFT)


def test_the_walk_calls_the_lift_and_goes_on(monkeypatch):
    tower = _Tower([400.0, 0.0, 1000.0])

    def go(session, ref, **_):
        session.asked.append(ref)
        session.cur = {**session.cur, "target": {"ref": f"0x{ref}"}}
        return {"outcome": "arrived", "steps": 5, "frames": 60}

    def walk():
        tower.asked.append("walk")
        if (found := lifts.ride(tower, [list(HIGH), list(LOW)])) is not None:
            return found
        return {"outcome": "arrived", "steps": 5, "frames": 60}

    monkeypatch.setattr(skills, "_go_to", go)
    out = trip.run(tower, walk, lambda: list(LOW))
    assert tower.asked[:3] == ["walk", ABOVE.ref, "walk"] and tower.lift_up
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
    here, there, below = (floorroute.stand(nav, world, LAND, p) for p in (a, b, (500.0, 0.0, 0.0)))
    assert here == there != below and None not in (*here, *below)
    points = len(grid.pts)
    assert points > 9 + 2500 / floorroute.PLANK
    floorroute.stand(nav, world, LAND, list(a))
    assert len(grid.pts) == points  # once


@pytest.mark.parametrize("other", [
    (TWO, (3000.0, 100.0, 2300.0)),  # not level
    (TWO, (4000.0, 100.0, 2500.0)),  # too far for one
    (ONE, (3000.0, 100.0, 2500.0)),  # another door of the same tower
    (TWO, (3000.0, 0.0, 0.0)),  # on the ground
])
def test_no_bridge_is_made_up(other):
    nav, world, grid = _plane((ONE, (500.0, 100.0, 2500.0)), other)
    floorroute.stand(nav, world, LAND, [0.0, 0.0, 0.0])
    assert len(grid.pts) == 9


def test_a_place_with_one_path_is_all_on_it():
    """Both doors of the Corridors of Dark Salvation lie up to 941 units from the end of the path."""
    path = navgrid.NavGrid(pts=[(0.0, 0.0, 0.0), (200.0, 0.0, 0.0)], adj=[[1], [0]])
    two = navgrid.NavGrid(pts=[(0.0, 0.0, 0.0), (0.0, 3000.0, 0.0)], adj=[[], []])
    stand = [floorroute.stand(SimpleNamespace(for_cell=lambda c, g=g: g), None, 1, p)[1]
             for g, p in ((path, [1100.0, 0.0, 0.0]), (path, [1500.0, 0.0, 0.0]), (two, [900.0, 0.0, 0.0]),
                          (path, [1100.0, 0.0, 400.0]))]
    assert stand == [0, None, None, None]
