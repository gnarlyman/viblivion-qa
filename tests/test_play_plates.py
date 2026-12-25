"""AI-491: a floor of pressure plates is crossed over the ones that are linked to nothing."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import hazards, plates, skills
from vibqa.play import protocol as P
from vibqa.play import world as W
from vibqa.play.plates import Plate

CELL = 0x704CE
# The first floor of the Test of Patience, from the north. She comes from the south.
FIRST = [".###", ".###", "..##", "#.##"]
SCRIPT = """begin gameMode
	if activated == 0
		if getDistance player < 60
			set target to getParentRef
			target.activate mySelf 1
		endif
	endif
end"""


def _floor(rows, west=0.0, south=0.0, pitch=108.0):
    return [Plate((west + x * pitch, south + y * pitch, 0.0), 60.0, what == "#")
            for y, row in enumerate(reversed(rows)) for x, what in enumerate(row) if what != " "]


def _near(way, rows):
    """How close this way comes to the middle of a plate with a trap."""
    spots = [[a[i] + (b[i] - a[i]) * k / 20 for i in (0, 1)]
             for a, b in zip(way, way[1:], strict=False) for k in range(21)]
    return min(math.dist(s, p.pos[:2]) for s in spots for p in rows if p.trap)


def test_the_way_over_the_floor_keeps_to_the_plates_without_a_trap():
    rows = _floor(FIRST)
    line = [[140.0, -300.0, 20.0], [140.0, 170.0, 20.0], [140.0, 600.0, 20.0]]  # the mapped path
    way = plates.crossing(line, rows)
    assert way == [(108.0, -108.0), (108.0, 0.0), (108.0, 108.0), (0.0, 108.0), (0.0, 216.0), (0.0, 324.0),
                   (0.0, 432.0)]
    assert _near(way, rows) > 100.0
    assert plates.crossing(line[::-1], rows) == way[::-1]  # and back again


def test_from_the_middle_of_it_she_goes_on_from_the_nearest_safe_plate():
    rows = _floor(FIRST)
    assert plates.crossing([[20.0, 230.0, 20.0], [140.0, 600.0, 20.0]], rows)[0] == (0.0, 216.0)


def test_a_gap_in_the_floor_is_no_way_in_or_out():
    rows = _floor(["#####", "#. .#", "#...#", "##.##"])  # the gap is a pillar, not the rim
    assert plates.crossing([[216.0, -300.0, 0.0], [216.0, 700.0, 0.0]], rows) is None


def test_no_floor_no_crossing():
    line = [[140.0, -300.0, 0.0], [140.0, 600.0, 0.0]]
    assert plates.crossing(line, _floor(["##", "##", "##"])) is None  # all of them trapped: another matter
    assert plates.crossing(line, _floor([".#"])) is None  # two plates are no floor
    assert plates.crossing([[900.0, -300.0, 0.0], [900.0, 600.0, 0.0]], _floor(FIRST)) is None  # beside it


def test_the_nearer_of_two_floors_comes_first():
    rows = _floor(FIRST) + _floor(FIRST, south=2000.0)
    line = [[140.0, -300.0, 20.0], [140.0, 1000.0, 20.0], [140.0, 2600.0, 20.0]]
    assert plates.crossing(line, rows)[0] == (108.0, -108.0)
    assert plates.crossing(line[1:], rows)[0] == (108.0, 1892.0)


def test_the_script_and_the_link_tell_a_trap_from_a_harmless_plate():
    assert hazards.classify(SCRIPT) == {"plate": 60.0}
    assert hazards.classify(SCRIPT.replace("60", "600")) == {}  # not underfoot
    placed = {n: W._Placement(CELL, "REFR", base, "", (float(n), 0.0, 0.0), None, None)
              for n, base in ((1, 10), (2, 10), (3, 11), (4, 12))}
    forms = {10: ("Plate", "ACTI", 100), 11: ("Darts", "ACTI", 101), 12: ("Gate", "ACTI", 102)}
    scripts = {100: {"plate": 60.0}, 101: {"effect": "impact"}}
    found = plates.catalog(placed, {1: 3, 2: 4}, forms, scripts)
    assert {k: v["trap"] for k, v in found.items()} == {"00000001": True, "00000002": False}
    world = W.World({}, {}, [], found)
    assert world.plates["000704CE"][0] == Plate((1.0, 0.0, 0.0), 60.0, True) and world.hazards == {}


class _Walker:
    """She turns and walks as told. A plate with a trap costs her 90 health."""

    new_game = True

    def __init__(self, at, rows, grid=None):
        self.rows, self.nav, self.seq, self.ran = rows, grid, 0, False
        self.world = SimpleNamespace(plates={f"{CELL:08X}": rows})
        self.cur = {"cell_id": f"0x{CELL:08X}", "pos": list(at), "rot": [0.0, 0.0], "mode": 1, "hp": 267.0,
                    "cflags": 1, "nearby": []}

    def step(self, turn, kind):
        yaw = self.cur["rot"][1] + sum(
            int(line.split()[2]) for line in turn.lines if "mouse_move" in line) / P.COUNTS_PER_RAD
        self.cur["rot"][1] = yaw
        keys = [line for line in turn.lines if "key_down" in line]
        self.ran = self.ran or len(keys) > 1
        for _ in range(turn.frames if keys else 0):
            x, y, z = self.cur["pos"]
            self.cur["pos"] = [x + 2.0 * math.sin(yaw), y + 2.0 * math.cos(yaw), z]
            if any(p.trap and math.dist(self.cur["pos"], p.pos) < p.reach for p in self.rows):
                self.cur["hp"] -= 90.0
        self.cur["frames_run"] = turn.frames
        return self.cur


def test_she_walks_it_without_a_scratch(monkeypatch):
    rows = _floor(FIRST)
    s = _Walker((150.0, -200.0, 20.0), rows)
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: SimpleNamespace(
        route=lambda a, b, avoid=(): [[140.0, 170.0, 20.0], b] if a[1] < 170.0 else [b]))
    led = plates.lead(s, [140.0, 600.0, 20.0])
    assert led["outcome"] == "clear" and s.cur["hp"] == 267.0 and not s.ran
    assert math.dist(s.cur["pos"][:2], (0.0, 432.0)) <= plates.TIGHT
    assert plates.lead(s, [0.0, 900.0, 20.0]) is None  # and nothing is left to cross


def test_a_plate_that_fires_all_the_same_ends_the_walk(monkeypatch):
    rows = _floor(FIRST)
    s = _Walker((108.0, -108.0, 20.0), rows)
    out = plates.cross(s, [(324.0, 0.0)])
    assert out["outcome"] == "hp_drop" and "go_to" in out["hint"]


def test_after_the_crossing_the_walk_goes_on_and_counts_it(monkeypatch):
    monkeypatch.setattr(plates, "lead", lambda session, goal: {"outcome": "clear", "steps": 7, "frames": 70})
    out = skills._over_plates(None, [0.0, 0.0, 0.0], lambda: {"outcome": "arrived", "steps": 3, "frames": 30})
    assert out == {"outcome": "arrived", "steps": 10, "frames": 100}
    monkeypatch.setattr(plates, "lead", lambda session, goal: {"outcome": "stuck", "steps": 7, "frames": 70})
    assert skills._over_plates(None, None, lambda: 1 / 0)["outcome"] == "stuck"


@pytest.mark.parametrize("deep,level,body,node,shut", [
    (278.0, None, {}, 0.0, True), (90.0, None, {}, 0.0, False),
    (278.0, -50.0, {}, 0.0, False),  # under water: she can dive to it
    (278.0, None, {"swimming": 1}, 0.0, False), (278.0, None, {}, -270.0, False)])  # a path leads down there
def test_a_door_under_the_floor_is_called_shut(monkeypatch, deep, level, body, node, shut):
    grid = SimpleNamespace(pts=[(0.0, 0.0, node)], near=lambda x, y, r: [(0.0, 0)])
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: grid)
    s = SimpleNamespace(world=SimpleNamespace(water=lambda cell: level), cur={
        "cell_id": f"0x{CELL:08X}", "pos": [0.0, 0.0, 0.0], "mode": 1, "cflags": 1, "body": body, "nearby": [
            {"ref": "0x7096A", "base": "0x1", "ft": 24, "pos": [40.0, 80.0, -deep]}]})
    assert bool(skills._sealed(s, "0007096A")) is shut
