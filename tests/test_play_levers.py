"""AI-382: which lever opens the gate across the way, and enemies who have not noticed the player."""

import math
import struct
from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest
from test_play_world import _cell, _group, _placed, _rec, _sub

from vibqa.play import (
    floorroute,
    foes,
    levers,
    navgrid,
    navguide,
    nif,
    plates,
    quest_log,
    skills,
    tracker,
    trip,
    zones,
)
from vibqa.play import protocol as P
from vibqa.play import world as W
from vibqa.play.nav import ask, moved, near, pathside

# A hall of nine points along x, 200 apart. The gate closes the fifth.
POINTS = [(200.0 * i, 0.0, 0.0) for i in range(9)]
GATE = "00000F00"
NEAR, FAR = levers.Switch("00000A01", "Pull Lever", (420.0, 60.0, 90.0)), levers.Switch(
    "00000A02", "Push Block", (1400.0, 60.0, 90.0))
GOAL = [1600.0, 0.0, 0.0]


def _gate(*switches):
    return levers.Gate(GATE, "Iron Gate", 1, (POINTS[4],), switches)


class _Hall:
    """She walks until the gate stops her. A lever works it when it is under the crosshair."""

    new_game, seq, opt = True, 0, SimpleNamespace(senses=3)

    def __init__(self, *switches, x=0.0, ring=False):
        gate = _gate(*switches)
        adj = [[j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)]
        if ring:  # a way round
            adj[0].append(8)
            adj[8].append(0)
        grid = navgrid.NavGrid(pts=list(POINTS), adj=adj, z_tol=navgrid.START_Z_TOL)
        self.nav = SimpleNamespace(for_cell=lambda cell: grid)
        self.levers = levers.Levers({1: (gate,)}, {s.ref: (gate,) for s in switches})
        self._stash, self.world, self.open, self.walks = {"hours": 5.0}, None, False, []
        self.cur = {"mode": 1, "cflags": 1, "cell_id": "0x00000001", "pos": [x, 0.0, 0.0], "hp": 100.0,
                    "world_frame": 0, "possessions": {"max_hp": 100.0}, "nearby": []}

    def step(self, tf, kind):
        before, text = self.cur, tf.text()
        if "0x39" in text and skills._target_ref(before) in self.levers.works:
            self.open = not self.open
        self.cur = {**before, "frames_run": tf.frames, "world_frame": before["world_frame"] + tf.frames}
        levers.observe(self, before, text)
        return self.cur

    def walk(self, ref=None):
        """To a lever, or as far as one gets towards GOAL."""
        self.walks.append(ref)
        spot = next((s.pos for g in self.levers.cells[1] for s in g.switches if s.ref == ref), GOAL)
        at = [spot[0], 0.0, 0.0] if self.open or spot[0] < 800 else [740.0, 0.0, 0.0]
        self.cur = {**self.cur, "pos": at, "world_frame": self.cur["world_frame"] + 300,
                    "target": {"ref": f"0x{ref}"} if ref else None}
        return {"outcome": "arrived" if at[0] == spot[0] else "stuck", "steps": 30, "frames": 300}

    def go(self):
        return trip.run(self, self.walk, lambda: GOAL)


@pytest.fixture(autouse=True)
def _walks(monkeypatch):
    monkeypatch.setattr(skills, "_go_to", lambda session, ref, **_: session.walk(ref))


def test_she_pulls_the_lever_on_her_side_and_walks_on():
    hall = _Hall(FAR, NEAR)
    out = hall.go()
    assert out["outcome"] == "arrived" and hall.walks == [None, NEAR.ref, None]
    assert out["went_on_after"] == [f"Pull Lever {NEAR.ref} opened Iron Gate"]
    assert levers.is_open(hall, hall.levers.cells[1][0]) is True and hall.go()["outcome"] == "arrived"


@pytest.mark.parametrize("name, z, known", [
    ("Pull Rope", 400.0, True), ("Pull Rope", 700.0, False), ("Lever", 400.0, False), ("Lever", 95.0, True)])
def test_a_rope_that_hangs_from_the_ceiling_is_in_reach(name, z, known):
    """The one in the Gutted Mine counted as out of reach, 190 above the floor (AI-746)."""
    s = _Hall(rope := levers.Switch("00000C01", name, (400.0, 20.0, z)))
    assert levers.in_reach(s, s.levers.cells[1][0]) == ([rope] if known else [])
    # And a walk to it aims at the floor below. Elara went straight at one in Bloodmayne Cave, into the rock.
    aim = skills.interaction_approach(s, rope.ref, "ACTI", list(rope.pos))
    assert aim == (list(POINTS[2]) if name == "Pull Rope" and known else None)


def test_a_drawbridge_is_lowered_before_she_steps_on_it():
    # shara_after_044 and 045 fell off the edge before the one in Fangs of the Serpent. Its handle stood
    # beside their way. The first fall had put the bridge out of all later plans.
    hall = _Hall(NEAR)
    bridge = hall.levers.cells[1][0]._replace(name="Drawbridge", hole=True)
    hall.levers = levers.Levers({1: (bridge,)}, {NEAR.ref: (bridge,)})
    hall.fall_spots = {"0x00000001": [[740.0, 0.0, 0.0], [0.0, 0.0, 0.0]], "0x00000002": [[740.0, 0.0, 0.0]]}
    out = hall.go()
    assert out["outcome"] == "arrived" and hall.walks == [NEAR.ref, None]
    assert hall.cur["world_frame"] >= 600 + levers.LOWER * P.SHIM_FPS / 1000  # it takes its time
    assert hall.fall_spots == {"0x00000001": [[0.0, 0.0, 0.0]], "0x00000002": [[740.0, 0.0, 0.0]]}
    hall = _Hall()  # nothing is known that would lower it: she has to see for herself
    hall.levers = levers.Levers({1: (bridge._replace(switches=()),)}, {})
    hall.go()
    assert hall.walks == [None]


def test_an_enemy_behind_a_gate_is_told_from_one_round_the_corner():
    """rt_life_10 waited 55 seconds for a guard behind a gate to come round (AI-601)."""
    hall = _Hall(NEAR)
    assert levers.between(hall, [600.0, 0.0, 0.0]) == (False, {})
    assert levers.between(hall, GOAL) == (True, {})  # it may be open: nobody waits there, and she goes to see
    hall.cur["pos"] = [700.0, 0.0, 0.0]
    gated, shut = levers.between(hall, GOAL, still=True)
    assert gated and shut["blocked_by"] == GATE and f"{NEAR.ref} opens it" in shut["hint"]
    hall.cur["pos"] = [0.0, 0.0, 0.0]
    assert levers.between(hall, GOAL)[1]  # she knows it now, from any place
    levers._opened(hall, hall.levers.cells[1][0])
    assert levers.between(hall, GOAL) == (False, {})
    far = _Hall(FAR, x=700.0)
    assert "No lever" in levers.between(far, GOAL, still=True)[1]["hint"]


def test_a_lever_behind_the_gate_is_named_and_the_next_walk_does_not_try_again():
    # Fort Blueblood: the lever hung 200 units behind the bars.
    hall = _Hall(FAR)
    out = hall.go()
    assert (out["outcome"], out["blocked_by"]) == (levers.SHUT, GATE) and hall.walks == [None]
    assert f"Push Block {FAR.ref} opens it" in out["hint"] and "survey doors" in out["hint"]
    assert hall.go()["outcome"] == levers.SHUT and hall.walks == [None]
    hall._stash["hours"] += levers.HOURS
    hall.go()
    assert hall.walks == [None, None]  # after three days the place is as it was, whatever she did


def test_a_gate_is_not_blamed_for_everything():
    hall = _Hall(NEAR, ring=True)
    assert levers.across(hall, GOAL) is None  # there is a way round
    hall = _Hall(NEAR)
    assert levers.across(hall, [600.0, 0.0, 0.0]) is None and levers.across(hall, GOAL).ref == GATE
    assert levers.met(hall, {"outcome": "stuck"}, GOAL) is None  # stuck, but far from the gate
    hall.cur["pos"] = [700.0, 0.0, 0.0]
    assert levers.met(hall, {"outcome": "timeout"}, GOAL) is None
    assert levers.met(hall, {"outcome": "stuck"}, GOAL).ref == GATE


def test_after_the_first_bridge_she_asks_for_the_next_one():
    """batch1_good_200 lowered one in Fort Bulwark and ran off the edge before the other."""
    handle = levers.Switch("00000A03", "Turn Handle", (1000.0, 60.0, 90.0))
    hall = _Hall(NEAR)
    first = hall.levers.cells[1][0]._replace(hole=True)
    second = first._replace(ref="00000F01", points=(POINTS[6],), switches=(handle,))
    hall.levers = levers.Levers({1: (first, second)}, {NEAR.ref: (first,), handle.ref: (second,)})
    opened = hall.go()["went_on_after"]
    assert hall.walks == [NEAR.ref, handle.ref, None] and [row.split()[2] for row in opened] == [
        NEAR.ref, handle.ref]


def test_with_the_lever_in_reach_she_does_not_try_to_get_past_the_gate_first():
    # AI-622
    hall = _Hall(NEAR)
    hall.cur.update(pos=[700.0, 0.0, 0.0], target={"ref": f"0x{GATE}"})
    assert levers.stops(hall) is None  # nobody would pull it after this walk
    hall._trip = SimpleNamespace(worked=set(), blocked=[], where=lambda: GOAL)
    assert levers.stops(hall).ref == GATE
    hall._trip.worked.add(GATE)
    assert levers.stops(hall) is None  # pulled already: something else holds her up
    hall._trip.worked.clear()
    hall.cur["target"] = None
    assert levers.stops(hall) is None  # a crate, or somebody in the way
    beyond = _Hall(FAR)
    beyond._trip = SimpleNamespace(worked=set(), blocked=[], where=lambda: GOAL)
    beyond.cur.update(pos=[700.0, 0.0, 0.0], target={"ref": f"0x{GATE}"})
    assert levers.stops(beyond) is None  # the switch is on the other side: look for a way round


def test_a_walk_that_timed_out_counts_where_she_was_blocked():
    """rt_life_04 stepped aside from the gate for 35 seconds and ended 420 units from it (AI-584)."""
    hall = _Hall()
    hall.cur["pos"] = [400.0, 0.0, 0.0]
    hall._trip = SimpleNamespace(blocked=[[400.0, 0.0, 0.0]])
    assert levers.met(hall, {"outcome": "timeout"}, GOAL) is None
    hall._trip.blocked.append([700.0, 0.0, 0.0])
    assert levers.met(hall, {"outcome": "timeout"}, GOAL).ref == GATE
    assert levers.barred(hall, GOAL).ref == GATE


def _path(points, links):
    """A path grid as the master file has it."""
    return (b"".join(struct.pack("<3f4B", *p, len(to), 0, 0, 0) for p, to in zip(points, links, strict=True)),
            b"".join(struct.pack(f"<{len(to)}H", *to) for to in links))


def test_a_gate_across_the_path_closes_it_though_the_path_does_not_say_so():
    """The gate out of the third chamber of Xedilian stands between two points that nobody linked to it."""
    line = _path(POINTS[:4], [[1], [0, 2], [1, 3], [2]])
    assert pathside.astride((310.0, 10.0, 0.0), *line) == (POINTS[1], POINTS[2])
    assert pathside.astride((310.0, 90.0, 0.0), *line) == () == pathside.astride((310.0, 0.0, 400.0), *line)
    assert pathside.astride((0.0, 0.0, 0.0), b"", b"") == ()


@pytest.mark.parametrize(("n", "goal"), [(4, GOAL), (7, [1590.0, 0.0, 0.0])])
def test_the_link_is_cut_and_nothing_beside_it(n, goal):
    """Beyond that gate the path has one point. Without it there was no way that could have been barred."""
    hall = _Hall()
    gate = levers.Gate(GATE, "Metal Gate", 1, (POINTS[n], POINTS[n + 1]), (), marked=False)
    hall.levers = levers.Levers({1: (gate,)}, {})
    hall.cur["pos"] = [200.0 * n + 60, 0.0, 0.0]
    assert levers.met(hall, {"outcome": "stuck"}, goal).ref == GATE and levers.barred(hall, goal)
    assert levers.across(hall, list(POINTS[n])) is None is levers.across(hall, list(POINTS[n - 1]))
    levers.passed(hall, goal)
    assert not levers.barred(hall, goal)


def test_the_side_of_a_gate_she_is_on_goes_by_the_gate_and_not_by_the_nearest_point():
    """The next point behind the iron gate in Miscarcand is nearer to where rt_life_24 stood than the one
    before it. So she had walked through, the gate counted as open, and its block was not pressed (AI-659)."""
    pts = [(0.0, 0.0, 0.0), (250.0, 0.0, 0.0), (500.0, 0.0, 0.0), (620.0, 100.0, 0.0), (620.0, -90.0, 0.0),
           (900.0, 0.0, 0.0)]
    adj = [[1], [0, 2], [1, 3, 4], [2, 4, 5], [2, 3, 5], [3, 4]]
    block = levers.Switch("00014F84", "Push Block", (20.0, 60.0, 90.0))
    gate = levers.Gate(GATE, "Iron Gate", 1, (pts[2],), (block,))
    hall = _Hall()
    grid = navgrid.NavGrid(pts=pts, adj=adj, z_tol=navgrid.START_Z_TOL)
    hall.nav = SimpleNamespace(for_cell=lambda cell: grid)
    hall.levers = levers.Levers({1: (gate,)}, {block.ref: (gate,)})
    beyond = [900.0, 0.0, 0.0]
    for x, y in ((460.0, 110.0), (480.0, 80.0), (440.0, 230.0)):  # beside it, along its wall
        hall.cur["pos"] = [x, y, 0.0]
        levers.passed(hall, [0.0, 0.0, 0.0])
        assert levers.is_open(hall, gate) is None
        assert levers.met(hall, {"outcome": "stuck"}, beyond) is gate and levers.in_reach(hall, gate)
        levers._known(hall).clear()
    hall.cur["pos"] = [530.0, 60.0, 0.0]
    levers.passed(hall, [0.0, 0.0, 0.0])
    assert levers.is_open(hall, gate) is True


def test_such_a_gate_may_stand_open_until_she_has_met_it_shut():
    hall, grid = _long_way_round(NEAR)
    gate = hall.levers.cells[1][0]._replace(marked=False, points=(POINTS[4], POINTS[5]))
    hall.levers = levers.Levers({1: (gate,)}, {NEAR.ref: (gate,)})
    assert levers.shorter(hall, GOAL) is None and levers.told(hall) == ""
    grid.risk = {}
    levers.shut_off(hall, GOAL)
    assert not grid.risk
    levers._note(hall, GATE, False)
    levers.shut_off(hall, GOAL)
    assert levers.CLOSED in grid.risk.values() and levers.told(hall)
    assert levers.shorter(hall, GOAL).ref == GATE


def test_an_open_gate_before_it_does_not_take_the_blame():
    hall = _Hall()
    first = levers.Gate("00000F01", "Metal Gate", 1, (POINTS[1], POINTS[2]), (), marked=False)
    hall.levers = levers.Levers({1: (first, hall.levers.cells[1][0])}, {})
    hall.cur["pos"] = [0.0, 0.0, 0.0]
    hall.walk = lambda ref=None: hall.cur.update(pos=[1000.0, 0.0, 0.0]) or {"outcome": "stuck"}
    hall.cur["pos"] = [740.0, 0.0, 0.0]
    assert levers.met(hall, {"outcome": "stuck"}, GOAL).ref == GATE


def _long_way_round(*switches, x=0.0):
    """The hall, and a way round of 6,000 units past the gate."""
    hall = _Hall(*switches, x=x)
    aside = [(0.0, 2200.0, 0.0), (1600.0, 2200.0, 0.0)]
    adj = [[j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)]
    adj[0].append(9)
    adj[8].append(10)
    grid = navgrid.NavGrid(pts=[*POINTS, *aside], adj=[*adj, [0, 10], [9, 8]], z_tol=navgrid.START_Z_TOL)
    hall.nav = SimpleNamespace(for_cell=lambda cell: grid)
    return hall, grid


def test_a_lever_at_hand_saves_a_long_way_round():
    """The rock wall in Bleak Flats Cave: 9,000 units to the door instead of 14,000 (AI-546)."""
    hall, _ = _long_way_round(NEAR)
    assert levers.across(hall, GOAL) is None and levers.shorter(hall, GOAL).ref == GATE
    out = hall.go()
    assert out["outcome"] == "arrived" and hall.walks == [NEAR.ref, None]
    assert levers.shorter(hall, GOAL) is None  # it is open now
    assert levers.shorter(_long_way_round(FAR)[0], GOAL) is None  # that one hangs beyond the gate
    assert levers.shorter(_Hall(NEAR, ring=True), GOAL) is None  # and here it would save nothing


def test_a_lever_that_cannot_be_reached_leaves_her_the_way_round(monkeypatch):
    hall, _ = _long_way_round(NEAR)
    monkeypatch.setattr(skills, "_go_to", lambda *a, **k: {"outcome": "stuck", "steps": 1, "frames": 9})
    out = hall.go()
    assert hall.walks == [None] and out["outcome"] != levers.SHUT


def test_routes_go_round_a_shut_gate_from_the_start():
    hall, grid = _long_way_round(FAR)

    def round_it():
        way = grid.route(hall.cur["pos"], GOAL, off_factor=near.OFF_GRID_LAND)
        return any(p[1] == 2200.0 for p in way)

    assert not round_it()
    levers.shut_off(hall, GOAL)
    assert round_it()
    levers._opened(hall, hall.levers.cells[1][0])
    levers.shut_off(hall, GOAL)
    assert grid.risk == {} and not round_it()
    grid.risk[3, 4] = 4000.0  # what barred the way for another reason stays
    levers.shut_off(hall, GOAL)
    assert grid.risk == {(3, 4): 4000.0}


def test_the_only_way_out_has_no_price():
    """The way out of the third chamber of Xedilian leads through one gate. With a price on it the route went
    straight through the wall beside it, and she got stuck there (AI-584)."""
    hall = _Hall()
    grid = hall.nav.for_cell("")
    grid.risk = {}
    levers.shut_off(hall, GOAL)
    assert grid.risk == {}
    levers.shut_off(hall, None)  # where she goes is not known
    assert set(grid.risk.values()) == {levers.CLOSED}
    levers.shut_off(hall, GOAL)
    assert grid.risk == {}


def test_a_gate_without_a_switch_is_looked_at_again_after_a_while():
    """It opened when the chamber was done, and she had noted it shut because she got stuck near it."""
    hall, gate = _shut(), _gate()
    hall._stash["hours"] += levers.AGAIN - 0.1
    assert levers.is_open(hall, gate) is False
    hall._stash["hours"] += 0.2
    assert levers.is_open(hall, gate) is None and levers.barred(hall, GOAL) is None
    levers._note(hall, GATE, False)  # shut again: twice as long
    hall._stash["hours"] += levers.AGAIN * 2 - 0.1
    assert levers.is_open(hall, gate) is False
    hall._stash["hours"] += 0.2
    assert levers.is_open(hall, gate) is None
    levered = _shut(FAR)  # this one waits for its lever
    levered._stash["hours"] += levers.AGAIN * 2
    assert levers.is_open(levered, _gate(FAR)) is False


def test_a_lever_that_does_not_help_is_pulled_once_on_a_trip():
    hall = _Hall(NEAR)
    hall.step = lambda tf, kind: hall.cur  # nothing happens
    out = hall.go()
    assert out["outcome"] == "stuck" and hall.walks == [None, NEAR.ref, None]


def test_an_enemy_on_the_way_to_the_lever_ends_the_trip(monkeypatch):
    hall = _Hall(NEAR)
    met = {"outcome": "hostile_near", "steps": 1, "frames": 9}
    monkeypatch.setattr(skills, "_go_to", lambda *a, **k: met)
    assert hall.go()["outcome"] == "hostile_near"


def test_what_is_in_sight_says_what_it_is_for():
    hall = _Hall(NEAR)
    assert levers.row_note(hall, NEAR.ref) == {"opens": "Iron Gate"}
    assert levers.row_note(hall, GATE) == {"opened_by": f"Pull Lever {NEAR.ref}"}
    assert f"Pull Lever {NEAR.ref} opens it" in levers.told(hall)
    hall.go()
    assert levers.row_note(hall, NEAR.ref) == {"opens": "Iron Gate", "used": True}
    assert levers.row_note(hall, GATE) == {"stands_open": True} and levers.told(hall) == ""
    assert levers.row_note(_Hall(), GATE) == {"no_switch": True}
    assert levers.told(_Hall(FAR)) == "" and levers.row_note(SimpleNamespace(), GATE) == {}


@pytest.mark.parametrize("ring", [False, True])
def test_a_lever_behind_its_own_gate_says_so_unless_there_is_a_way_round(monkeypatch, ring):
    monkeypatch.setattr(levers, "_bars", lambda session, gate: True)
    assert levers.row_note(_Hall(FAR, ring=ring), FAR.ref) == {
        "opens": "Iron Gate", **({} if ring else {"beyond": "Iron Gate"})}
    assert levers.row_note(_Hall(NEAR, FAR), NEAR.ref) == {"opens": "Iron Gate"}


def test_a_switch_whose_gate_stands_open_is_left_alone():
    """rt_life_01 went back through the gate to press its button again, and shut it (AI-571)."""
    hall = _Hall(NEAR)
    assert not levers.needless(hall, NEAR.ref)
    hall.go()
    assert levers.needless(hall, NEAR.ref) and not levers.needless(hall, "0000BEEF")
    assert not levers.needless(hall, None) and not levers.needless(SimpleNamespace(), NEAR.ref)


# --- behind a gate that is shut (AI-573) ---

def _shut(*switches, x=0.0):
    hall = _Hall(*switches, x=x)
    levers._note(hall, GATE, False)
    return hall


def test_a_gate_she_found_shut_bars_what_lies_behind_it():
    """rt_life_01 went back twelve times to a pad behind a gate that only the end of the quest opens."""
    assert levers.barred(_Hall(FAR), GOAL) is None  # she has not been there yet
    assert levers.barred(_shut(FAR), GOAL).ref == GATE == levers.barred(_shut(), GOAL).ref
    assert levers.barred(_shut(NEAR), GOAL) is None  # its lever is at hand
    assert levers.barred(_shut(), [400.0, 0.0, 0.0]) is None
    opened = _Hall()
    levers._note(opened, GATE, True)
    assert levers.barred(opened, GOAL) is None


def test_a_gate_before_it_that_nobody_noted_does_not_hide_the_shut_one():
    hall = _shut(x=0.0)
    before = levers.Gate("00000F01", "Metal Gate", 1, (POINTS[2],), ())
    hall.levers = levers.Levers({1: (before, *hall.levers.cells[1])}, {})
    assert levers.barred(hall, GOAL).ref == GATE
    levers._note(hall, before.ref, True)
    assert levers.barred(hall, GOAL).ref == GATE


def test_the_doors_behind_it_are_no_way_on_until_the_quest_moves(monkeypatch):
    hall = _shut()
    cells = {1: W._Cell("Ruin", None, None), 2: W._Cell("Halls", None, None)}
    hall.world = W.World(cells, {}, [
        W._Record(0xA1, 1, "DOOR", "Pad", (1600.0, 0.0, 0.0), link=0xB1),
        W._Record(0xA2, 1, "DOOR", "Pad", (200.0, 0.0, 0.0), link=0xB2),
        W._Record(0xB1, 2, "DOOR", "Pad", (0.0, 0.0, 0.0), link=0xA1),
        W._Record(0xB2, 2, "DOOR", "Pad", (9.0, 0.0, 0.0), link=0xA2)])
    assert levers.doors_off(hall) == {"000000A1"} and levers.doors_off(_Hall()) == set()
    # A gate without a switch may be opened by its quest. One with a lever stays shut.
    lever = _shut(FAR)
    monkeypatch.setattr(levers, "_quests", lambda session: 7)
    assert levers.is_open(hall, hall.levers.cells[1][0]) is None and levers.doors_off(hall) == set()
    assert levers.is_open(lever, lever.levers.cells[1][0]) is False


def test_nobody_aims_at_a_gate(monkeypatch):
    # rt_life_03 stood over an open one and looked down twenty times, walked through, turned and did it again.
    monkeypatch.setattr(P, "compile_action", lambda *a, **k: pytest.fail("she looked for it"))

    def aim(hall):
        return skills._aim(hall, GATE, hall.cur, 3, 200, lambda outcome, **more: {"outcome": outcome, **more})

    hall = _shut()
    levers._note(hall, GATE, True)
    out = aim(hall)
    assert (out["outcome"], out["steps"], out["frames"]) == ("arrived", 3, 200)
    assert "stands open" in out["next"]
    assert f"{NEAR.name} {NEAR.ref} opens it" in aim(_shut(NEAR))["next"]
    assert "no switch for it is known" in aim(_shut())["next"]
    assert levers.at_gate(hall, NEAR.ref) is None


def test_a_gate_she_walked_through_is_open():
    # The plan of rt_life_03 called the gate behind her shut, for nobody had noted that she came through it.
    hall = _Hall()
    hall.open = True
    assert hall.go()["outcome"] == "arrived"
    assert levers.is_open(hall, hall.levers.cells[1][0]) is True
    # A walk that ended before it, or a hall with a way round, says nothing of it.
    hall = _Hall()
    hall.walk = lambda ref=None: hall.cur.update(pos=[400.0, 0.0, 0.0]) or {"outcome": "timeout"}
    hall.go()
    assert levers.is_open(hall, hall.levers.cells[1][0]) is None
    hall = _Hall(ring=True)
    hall.open = True
    assert hall.go()["outcome"] == "arrived" and levers.is_open(hall, hall.levers.cells[1][0]) is None


def test_a_button_that_drops_the_floor_says_so():
    hall = _Hall(NEAR)
    hall.levers = hall.levers._replace(drops={"0004F25E": None})
    assert levers.row_note(hall, "0004F25E") == {"opens": levers.DROPS}


def _two_levels(drops=()):
    """Nine points in a row, and three more 600 below its end."""
    hall = _Hall()
    grid = hall.nav.for_cell(1)
    pts = [*POINTS, *((1600.0 + 200.0 * i, 0.0, -600.0) for i in range(3))]
    whole = navgrid.NavGrid(pts=pts, adj=[*grid.adj, [10], [9, 11], [10]], z_tol=navgrid.START_Z_TOL)
    hall.nav = SimpleNamespace(for_cell=lambda cell: whole)
    hall.world = W.World({1: W._Cell("Ruin", None, None)}, {}, [])
    hall.levers = levers.Levers({}, {}, {P.fmt_id(d.ref): d for d in drops})
    return hall


BUTTON = levers.Drop(0x4F25E, "Push Button", 1, (1500.0, 0.0, 80.0), (1600.0, 0.0, 0.0))


def test_a_floor_that_falls_is_the_way_to_the_level_below():
    low = [1800.0, 0.0, -600.0]
    hall = _two_levels([BUTTON])
    assert not ask.cut_off(hall, hall.cur, low)
    out = ask.by_doors(hall, hall.cur, {"ref": "00011EE3", "pos": low})
    assert out["via_ref"] == "0004F25E" and "level below" in out["via_leads_to"]
    assert ask.pending(hall, hall.cur)[0]["ref"] == "0004F25E"
    # And there is no way back up.
    hall.cur["pos"] = low
    assert ask.cut_off(hall, hall.cur, [0.0, 0.0, 0.0])


def test_what_no_way_leads_to_says_so():
    hall = _two_levels()
    assert ask.cut_off(hall, hall.cur, [1800.0, 0.0, -600.0])
    assert not ask.cut_off(hall, hall.cur, [800.0, 0.0, 0.0])  # the same level
    assert not ask.cut_off(hall, hall.cur, [800.0, 0.0, -3000.0])  # no path near it: nobody knows
    assert not ask.cut_off(hall, hall.cur, None)


def _person(base, x, **more):
    return dict(ref=f"0xFF{int(x):06X}", base=base, ft=35, pos=[x, 0.0, 0.0], dead=0, hostile=0, **more)


def test_a_bandit_who_has_not_noticed_her_is_an_enemy_all_the_same():
    # Telepe: "hostile: false" at 1,555 units, and nothing at all at 2,500, so she left again.
    hall = _Hall()
    hall.enemies, hall.name_of = frozenset({"000908AF"}), lambda ref, base: "Black Bow Bandit"
    hall.cur["nearby"] = [_person("0x000908AF", 2500.0), _person("0x00034E76", 300.0),
                          _person("0x000908AF", 2900.0), {**_person("0x000908AF", 200.0), "dead": 1}]
    hall.cur["rot"] = [0.0, 0.0]
    foes.mark(hall, hall.cur)
    assert [round(r["dist"]) for r in foes.alive(hall)] == [2500, 2900]
    rows = {r["dist"]: r.get("enemy") for r in P.nearby_of(hall.cur, hall.name_of)}
    assert rows == {200: None, 300: None, 2500: "has not noticed you", 2900: "has not noticed you"}
    hall.lairs = {1: Counter(Bandit=2)}
    hall.world = SimpleNamespace(_edges={})
    text = tracker._site(hall)
    assert "2 alive in this part. The nearest is a Black Bow Bandit, FF0009C4, 2500 units away" in text


def _bridge(hall):
    bridge = hall.levers.cells[1][0]._replace(name="Drawbridge", hole=True)
    hall.levers = levers.Levers({1: (bridge,)}, {NEAR.ref: (bridge,)})
    return bridge


def test_a_drawbridge_she_lowered_herself_has_time_to_come_down():
    # shara_after_046 used the handle, set out 3 seconds later and walked off the edge once more.
    hall = _Hall(NEAR)
    _bridge(hall)
    hall.walk(NEAR.ref)
    hall.step(P.compile_action({"type": "activate"}, 0), "play")
    used = hall.cur["world_frame"]
    hall.cur["world_frame"] += 60
    assert hall.go()["outcome"] == "arrived" and hall.walks == [NEAR.ref, None]
    assert hall.cur["world_frame"] - 300 - used == pytest.approx(levers.LOWER * P.SHIM_FPS / 1000, abs=60)
    before = hall.cur["world_frame"]
    hall.cur["pos"] = [0.0, 0.0, 0.0]
    hall.go()
    assert hall.cur["world_frame"] == before + 300  # it is down by now


def test_a_walk_to_the_handle_that_ended_early_is_not_called_out_of_reach(monkeypatch):
    hall = _Hall(NEAR)
    _bridge(hall)
    monkeypatch.setattr(skills, "_go_to", lambda *a, **k: {"outcome": "hazard_near", "steps": 1, "frames": 9})
    out = hall.go()
    assert out["outcome"] == levers.SHUT and out["hint"].endswith("go_to that ref and activate it.")
    assert "out of reach" not in out["hint"] and NEAR.ref in out["hint"]


def test_traps_on_the_way_to_a_lever_are_walked_past(monkeypatch):
    # Three dart traps along the hall to the handle ended three walks, and with them the trip.
    hall, asked = _Hall(NEAR), []
    _bridge(hall)

    def walk(session, ref, **_):
        asked.append(trip.past(session, session.cur, {"name": "Dart Trap"}))
        return session.walk(ref)

    monkeypatch.setattr(skills, "_go_to", walk)
    assert hall.go()["outcome"] == "arrived" and asked == [True]


# The passage behind the Shrine of Dagon in Lake Arrius Caverns, as rt_life_10 walked it (AI-603).
PASSAGE = [[1328.0, 3203.0, 278.0], [980.0, 3120.0, 280.0], [625.0, 3042.0, 285.0], [549.0, 2939.0, 291.0],
           [500.0, 2680.0, 270.0], [443.0, 2422.0, 247.0], [408.0, 2131.0, 108.0], [430.0, 1990.0, 40.0],
           [463.0, 1859.0, -27.0]]
HANDLE = levers.Switch("00007EA0", "Turn Handle", (590.0, 2920.0, 388.0))
WALL = levers.Gate("0009087A", "Rock Wall", 1, (), (HANDLE,), marked=False, at=(524.0, 1873.0, 0.0))
CAVERN = [500.0, 900.0, -36.0]


class _Passage(_Hall):
    """The path grid begins beyond the wall. She gets to what lies straight before her, and no further."""

    def __init__(self, trail=PASSAGE):
        super().__init__()
        grid = navgrid.NavGrid(pts=[(500.0, 1704.0, -36.0), (500.0, 900.0, -36.0)], adj=[[1], [0]],
                               z_tol=navgrid.START_Z_TOL)
        self.nav = SimpleNamespace(for_cell=lambda cell: grid)
        self.levers = levers.Levers({1: (WALL,)}, {HANDLE.ref: (WALL,)})
        self._trail = [("0x00000001", list(p)) for p in trail]
        self.cur["pos"] = list(trail[-1])

    def walk(self, ref=None):
        self.walks.append(ref)
        spot, pos = (HANDLE.pos, self.cur["pos"]) if ref else (CAVERN, self.cur["pos"])
        there = skills._dist_xy(pos, spot) <= 260 if ref else self.open and pos[1] < 2000
        if there and not ref:
            self.cur = {**self.cur, "pos": list(CAVERN)}
        self.cur = {**self.cur, "target": {"ref": f"0x{ref}"} if ref and there else None}
        return {"outcome": "arrived" if there else "stuck", "steps": 30, "frames": 300}


@pytest.fixture
def _trails(monkeypatch):
    def walk(session, grid, way, **_):
        for p in way:
            session.cur = {**session.cur, "pos": list(p)}
            navguide.note_trail(session, session.cur)
        return {"outcome": "arrived", "steps": len(way), "frames": 30 * len(way)}

    monkeypatch.setattr(navguide, "_walk_points", walk)


def test_a_wall_off_every_path_is_opened_by_the_handle_she_passed(_trails):
    cave = _Passage()
    out = trip.run(cave, cave.walk, lambda: CAVERN)
    assert out["outcome"] == "arrived" and cave.walks == [None, HANDLE.ref, None]
    assert out["went_on_after"] == [f"Turn Handle {HANDLE.ref} opened Rock Wall"]


def test_in_a_stretch_without_paths_her_own_trail_is_the_way(_trails):
    cave = _Passage()
    assert navguide.own_way(cave, HANDLE.pos) == PASSAGE[:2:-1]  # up to the point nearest to the handle
    assert navguide.own_way(cave, [1410.0, 3200.0, 281.0]) == PASSAGE[::-1]  # the door she came by
    assert navguide.own_way(cave, [500.0, 1700.0, 0.0]) == [] and navguide.own_way(cave, CAVERN) is None
    to_and_fro = _Passage([*PASSAGE[:6], *PASSAGE[3:5][::-1], *PASSAGE[4:]])
    way = navguide.own_way(to_and_fro, [1410.0, 3200.0, 281.0])
    assert way[-1] == PASSAGE[0] and len(way) < len(to_and_fro._trail)  # and not what she walked twice
    fell = _Passage([[463.0, 1900.0, 700.0], PASSAGE[-1]])
    assert navguide.own_way(fell, [463.0, 1900.0, 700.0]) is None  # no walking up a ledge
    cave.cur["pos"] = [500.0, 1500.0, -36.0]  # on the paths: they are the better map
    assert navguide.own_way(cave, HANDLE.pos) is None


def test_a_few_steps_off_the_paths_are_no_such_stretch():
    cave = _Passage([[500.0, 1990.0, 0.0], [500.0, 1900.0, 0.0], [500.0, 1800.0, 0.0]])
    assert navguide.own_way(cave, [500.0, 2230.0, 0.0]) == []


def test_a_wall_near_by_is_not_blamed_from_the_other_side():
    cave = _Passage([[500.0, 1704.0, -36.0]])
    cave.cur["pos"] = [520.0, 1760.0, -36.0]
    assert levers.met(cave, {"outcome": "stuck"}, [500.0, 1200.0, 0.0]) is None
    cave.cur["target"] = {"ref": f"0x{WALL.ref}"}  # she stands before it
    assert levers.met(cave, {"outcome": "stuck"}, HANDLE.pos) is WALL
    assert "other side" in levers.pull(cave, WALL)["hint"]


PILLAR = """scriptname wallswitch
begin onactivate
 if open == 0 && isanimplaying == 0
  cellarwallref.playgroup forward 1
 else
  cellarwallref.playgroup backward 1
 endif
end"""


def _wall(at=(1000.0, 0.0, 100.0), points=((0.0, 0.0, 0.0), (850.0, 0.0, 0.0), (1160.0, 0.0, 0.0)),
          called="cellarwallref", scripts=(PILLAR,), leaves=()):
    placed = {i + 1: (i + 1, (900.0, 60.0, 80.0), 0) for i in range(len(scripts))}
    rooms = dict.fromkeys(placed, 7)
    grids = {7: _path(points, [[1], [0], []])} if points else {}
    return levers._secret(placed, {99: (at, 7)}, rooms, {called: 99}, grids, lambda ref: "Movable Pillar",
                          lambda ref: scripts[ref - 1], set(leaves))


def test_a_wall_that_a_pillar_moves_by_its_name():
    gate, = _wall()
    assert gate.points == ((850.0, 0.0, 0.0), (1160.0, 0.0, 0.0)) and gate.hidden and gate.at is None
    assert [s.name for s in gate.switches] == ["Movable Pillar"] and gate.cell == 7
    assert len(_wall(scripts=(PILLAR, PILLAR))[0].switches) == 2
    assert not _wall(called="anotherref") and not _wall(scripts=("begin gamemode\ncellarwallref.playgroup"
                                                                 " forward 1\nend",))


def test_what_stands_on_no_path_is_a_wall_only_if_it_looks_like_a_door():
    beside = (1000.0, 200.0, 100.0)
    assert not _wall(at=beside) and not _wall(points=())
    gate, = _wall(at=beside, leaves=(99,))
    assert gate.points == () and gate.at == beside


def test_the_pillar_comes_first_and_no_wall_is_run_against():
    """rt_shara_35 ran against the one in Anvil Castle for half a minute."""
    hall = _Hall()
    wall = levers.Gate(GATE, "Hidden door", 1, (POINTS[4], POINTS[5]), (NEAR,), marked=False, hidden=True)
    hall.levers = levers.Levers({1: (wall,)}, {NEAR.ref: (wall,)})
    assert hall.go()["outcome"] == "arrived" and hall.walks == [NEAR.ref, None]


def test_the_way_through_such_a_wall_is_a_sure_one():
    pts = [(0.0, 0.0, 0.0), (850.0, 0.0, 0.0), (1160.0, 0.0, 0.0)]
    cell = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1]], z_tol=navgrid.START_Z_TOL,
                           gaps={(1, 2), (2, 1)}, risk={(1, 2): 400.0, (2, 1): 400.0})
    bare = navgrid.NavGrid(pts=pts, adj=[[1], [0], []], z_tol=navgrid.START_Z_TOL)
    gate, = _wall()
    nav = navgrid.NavGrid(interiors={7: cell, 8: bare})
    navgrid._add_secret_ways(nav, {7: (gate,), 8: (gate, _gate(NEAR)), 9: (gate,)})
    for grid in (cell, bare):
        assert 2 in grid.adj[1] and 1 in grid.adj[2] and not grid.gaps and not grid.risk


# --- Walls that their own script opens for somebody else ---

SCENE_WALL = """scn idsecretwall01script
short open
begin onactivate
    if isactionref player == 0 && open == 0
        playgroup forward 0
        set open to 1
    endif
end"""
SILL = ((0.0, 0.0, 50.0), (130.0, 0.0, 50.0), (367.0, 1.0, 0.0), (500.0, 0.0, 0.0), (300.0, 200.0, 0.0))
SILL_LINKS = ((1,), (0,), (3, 4), (2,), (2,))


def _scene(script=SCENE_WALL, name="", links=SILL_LINKS, extra=()):
    placed = {99: (1, (60.0, 0.0, 90.0), 0), **{ref: (ref, (0.0, 90.0, 60.0), 99) for ref, _ in extra}}
    scripts = {99: script, **dict(extra)}
    grids = {7: _path(SILL, [list(row) for row in links])}
    return levers._secret(placed, {}, dict.fromkeys(placed, 7), {}, grids,
                          lambda ref: name if ref == 99 else "Candle", scripts.get, set())


def test_a_wall_that_somebody_else_opens_is_shut_until_then():
    """No new character came out of the Sanctum: nothing on the map led through the wall."""
    gate, = _scene()
    assert gate.points == SILL[:2] and gate.hidden and gate.called and not gate.switches
    assert not _scene(name="Door") and not _scene(script=SCENE_WALL.replace("playgroup", "playsound"))
    # One that shuts again, or that says itself which points it closes, is no such wall.
    assert not _scene(SCENE_WALL + "\nplaygroup backward 1") and not _scene(
        SCENE_WALL + "\nenablelinkedpathpoints")
    pulled, = _scene(extra=[(5, "begin onactivate\nset p to getparentref\np.activate self 1\nend")])
    assert [s.name for s in pulled.switches] == ["Candle"] and not pulled.called


def test_the_path_goes_on_behind_such_a_wall():
    def after(pts=SILL, links=SILL_LINKS):
        grid = navgrid.NavGrid(pts=list(pts), adj=[list(row) for row in links], z_tol=navgrid.START_Z_TOL)
        navgrid._add_secret_ways(navgrid.NavGrid(interiors={7: grid}), {7: tuple(_scene())})
        return grid.adj

    assert after()[1] == [0, 2] and 1 in after()[2] and after()[0] == [1]
    assert after((*SILL[:2], (367.0, 1.0, -200.0), *SILL[3:]))[1] == [0]  # a floor below
    aside = (*SILL[:2], (200.0, 200.0, 0.0), (500.0, 400.0, 0.0), SILL[4])
    assert after(aside)[1] == [0]  # not straight on


@pytest.mark.parametrize(("saved", "stands"), [({}, False), ({0x99: True}, True), ({0x99: False}, False)])
def test_the_save_says_whether_somebody_opened_it(saved, stands):
    hall = _Hall()
    wall = levers.Gate(P.fmt_id(0x99), "Hidden door", 1, POINTS[4:6], (), marked=False, hidden=True,
                       called=True)
    hall.levers = levers.Levers({1: (wall,)}, {}, states={0x99: (0x500, 1, 1)})
    hall.saved_journal = quest_log.SavedJournal((), 0, gates=saved)
    levers.learn(hall)
    assert levers.is_open(hall, wall) is stands


def test_which_quests_open_a_door_is_read_from_the_scripts(tmp_path):
    def quest(ref, name, script):
        return _rec(b"QUST", ref, _sub(b"FULL", name) + _sub(b"SCTX", script))

    def door(ref, name, base=0x30):
        return _placed(ref, base, (0.0, 0.0, 0.0), extra=_sub(b"EDID", name))

    path = tmp_path / "Oblivion.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"SCPT", _rec(b"SCPT", 0x10, _sub(b"SCTX", b"begin onLoad\n unlock\nend")),
                 _rec(b"SCPT", 0x11, _sub(b"SCTX", b"RentDoor.Unlock")))
        + _group(0, b"DOOR", _rec(b"DOOR", 0x30, b""),
                 _rec(b"DOOR", 0x31, _sub(b"SCRI", struct.pack("<I", 0x10))))
        + _group(0, b"QUST", quest(0x40, b"Symbols of Office\0", b"FrontDoor.unlock\n; Cellar.unlock"),
                 quest(0x41, b"\0", b"Nameless . unlock"))
        + _group(0, b"CELL", _cell(1, "Halls", door(0xF01, b"FrontDoor\0"), door(0xF02, b"RentDoor\0"),
                                   door(0xF03, b"Nameless\0"), door(0xF04, b"Cellar\0"),
                                   door(0xF05, b"ByItself\0", base=0x31))))
    assert levers.load(path, []).opened_by == {
        "00000F01": ("Symbols of Office",), "00000F02": (), "00000F03": (), "00000F05": ()}


# --- Walls that open only from behind (AI-656) ---

WALL_SCRIPT = """scn ARSecretWall01SCRIPT
begin onActivate
    playgroup forward 0
    enableLinkedPathPoints
end
begin onReset
    disableLinkedPathPoints
end"""
PLATE_SCRIPT = """scn ARTrigPressurePlate01SCRIPT
begin onTrigger
    set myParent to getParentRef
    myParent.activate mySelf 1
end"""


def _ruin(path, plate_x=1200.0, *masters, button=None):
    """The hall with a wall between its fifth and sixth point that the path grid says nothing about, another
    wall of that kind which it knows, and a plate that opens the first one by way of the second. `button`:
    where one hangs that opens a third wall, away from the paths."""
    own = len(masters) << 24

    def text(ref, script):
        return _rec(b"SCPT", own + ref, _sub(b"SCTX", script.encode()))

    def thing(ref, script, name=b""):
        return _rec(b"ACTI", own + ref, _sub(b"MODL", b"wall.nif\0")
                    + _sub(b"SCRI", struct.pack("<I", own + script)) + (_sub(b"FULL", name) if name else b""))

    def parent(ref):
        return _sub(b"XESP", struct.pack("<II", own + ref, 0))

    links = [[j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)]
    grid = _rec(b"PGRD", own + 0x50, _sub(b"PGRP", b"".join(
        struct.pack("<3fB3x", *p, len(near)) for p, near in zip(POINTS, links, strict=True)))
        + _sub(b"PGRR", b"".join(struct.pack(f"<{len(near)}H", *near) for near in links))
        + _sub(b"PGRL", struct.pack("<II", own + 0xF02, 1)))
    hung = [_placed(own + 0xF04, own + 0x22, button, extra=parent(0xF01))] if button else []
    path.write_bytes(
        _rec(b"TES4", 0, b"".join(_sub(b"MAST", name.encode() + b"\0") for name in masters))
        + _group(0, b"SCPT", text(0x10, WALL_SCRIPT), text(0x11, PLATE_SCRIPT))
        + _group(0, b"ACTI", thing(0x20, 0x10), thing(0x21, 0x11), thing(0x22, 0x11, b"Push Button\0"))
        + _group(0, b"CELL", _cell(
            own + 1, "Ruin", *hung, _placed(own + 0xF00, own + 0x20, (900.0, 0.0, 0.0)),
            _placed(own + 0xF02, own + 0x20, (200.0, 0.0, 0.0)),
            _placed(own + 0xF01, own + 0x20, (1000.0, 500.0, 0.0), extra=parent(0xF00)),
            _placed(own + 0xF03, own + 0x21, (plate_x, 0.0, 0.0), extra=parent(0xF01)), grid)))
    return levers.load(path) if not masters else levers.load(path.parent / masters[0], [path])


NEXUS_GATE = """scn SE03RuinsGATEclosedSCRIPT
begin onActivate
    enableLinkedPathPoints
end"""
NEXUS = """scn SE03JudgmentNexusScript02
begin onActivate
    if ( Player.GetItemCount SE03FocusCrystal > 0 ) && ( Activated == 0 )
        set target to getParentRef
        Player.RemoveItem SE03FocusCrystal, 1
        target.activate mySelf 1
    endif
end"""
CRYSTAL = 0x30


def _nexus(tmp_path):
    """The hall with a gate that a Nexus on her side opens once a Focus Crystal is in it."""
    def thing(ref, script, name):
        return _rec(b"ACTI", ref, _sub(b"FULL", name) + _sub(b"MODL", b"a.nif\0")
                    + _sub(b"SCRI", struct.pack("<I", script)))

    grid = _rec(b"PGRD", 0x50, _sub(b"PGRP", b"".join(struct.pack("<3fB3x", *p, 0) for p in POINTS))
                + _sub(b"PGRL", struct.pack("<II", 0xF00, 4)))
    path = tmp_path / "Oblivion.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"SCPT", _rec(b"SCPT", 0x10, _sub(b"SCTX", NEXUS_GATE.encode())),
                 _rec(b"SCPT", 0x11, _sub(b"SCTX", NEXUS.encode())))
        + _group(0, b"ACTI", thing(0x20, 0x10, b"Metal Gate\0"), thing(0x21, 0x11, b"Judgment Nexus\0"))
        + _group(0, b"MISC", _rec(b"MISC", CRYSTAL, _sub(b"EDID", b"SE03FocusCrystal\0")
                                  + _sub(b"FULL", b"Focus Crystal\0")))
        + _group(0, b"CELL", _cell(
            1, "Xedilian", _placed(0xF00, 0x20, (800.0, 0.0, 0.0)),
            _placed(0xA01, 0x21, (420.0, 60.0, 90.0), extra=_sub(b"XESP", struct.pack("<II", 0xF00, 0))),
            grid)))
    hall = _Hall(NEAR)
    hall.levers = levers.load(path, [])
    return hall


def _carries(hall, *forms):
    hall.cur["possessions"] = {"max_hp": 100.0, "items_complete": True,
                               "items": [{"id": P.fmt_id(form), "count": 1} for form in forms]}


def test_a_switch_without_what_it_takes_opens_nothing(tmp_path):
    """Veyra used the Nexus before she had the crystal. From then on it counted as used and the gate as open,
    and with the crystal in hand she looked for another Nexus for half an hour."""
    hall = _nexus(tmp_path)
    gate = hall.levers.cells[1][0]
    assert [s.needs for s in gate.switches] == [(CRYSTAL, "Focus Crystal")]
    _carries(hall)
    note = {"opens": "Metal Gate", "needs": "Focus Crystal"}
    assert levers.row_note(hall, NEAR.ref) == {**note, "carried": False}
    out = hall.go()
    assert out["outcome"] == levers.SHUT and hall.walks == [None]
    assert "once a Focus Crystal is put into it" in out["hint"]
    hall.cur["target"] = {"ref": f"0x{NEAR.ref}"}
    levers.observe(hall, hall.cur, P.compile_action({"type": "activate"}, 0).text())
    assert not levers.is_open(hall, gate) and "used" not in levers.row_note(hall, NEAR.ref)
    _carries(hall, CRYSTAL)
    assert levers.row_note(hall, NEAR.ref) == {**note, "carried": True}
    assert hall.go()["outcome"] == "arrived" and hall.walks[-2:] == [NEAR.ref, None]
    assert levers.row_note(hall, NEAR.ref) == {"opens": "Metal Gate", "used": True}


BLOCK = """scn MS27LindaiInnerDoorScript
short done
begin onActivate
if done == 0
if IsActionRef player == 1
    if player.getitemcount MS27AyleidKey > 0
        MessageBox "The carved stone fits seamlessly into the hole in the door."
        player.removeitem ms27AyleidKey, 1
        playgroup forward 0
        set done to 1
    else
        MessageBox "The block has a irregular gap in it."
    endif
endif
endif
end"""


@pytest.mark.parametrize("script, at, moves", [
    (BLOCK, 700.0, True),
    (BLOCK, 5000.0, True),  # no path runs through it
    (BLOCK, 700.0, False),  # an altar that takes something, and stays where it is
    (BLOCK.replace("set done to 1", ""), 700.0, True)])
def test_a_block_on_the_path_that_opens_to_something_in_the_pack_is_a_gate(
        tmp_path, monkeypatch, script, at, moves):
    """Its script says nothing of the paths. The walks ran into it, with the carved stone and without."""
    monkeypatch.setattr(levers, "_gives_way", lambda data, model: moves)
    points, links = _path(POINTS, [[j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)])
    path = tmp_path / "Oblivion.esm"
    path.write_bytes(
        _rec(b"TES4", 0)
        + _group(0, b"SCPT", _rec(b"SCPT", 0x10, _sub(b"SCTX", script.encode()) + _sub(
            b"SLSD", struct.pack("<I", 1) + bytes(20)) + _sub(b"SCVR", b"done\0")))
        + _group(0, b"ACTI", _rec(b"ACTI", 0x20, _sub(b"FULL", b"Stone Door\0") + _sub(b"MODL", b"a.nif\0")
                                  + _sub(b"SCRI", struct.pack("<I", 0x10))))
        + _group(0, b"KEYM", _rec(b"KEYM", CRYSTAL, _sub(b"EDID", b"MS27AyleidKey\0")
                                  + _sub(b"FULL", b"Royal Tomb Key\0")))
        + _group(0, b"CELL", _cell(1, "Lindai", _placed(0xF00, 0x20, (at, 0.0, 96.0)),
                                   _rec(b"PGRD", 0x50, _sub(b"PGRP", points) + _sub(b"PGRR", links)))))
    known = levers.load(path, [])
    if script is not BLOCK or at > 1600.0 or not moves:
        assert not known.cells
        return
    gate, = known.cells[1]
    assert gate.first and gate.points == (POINTS[3], POINTS[4]) and known.states == {0xF00: (0x10, 1, 1)}
    assert [(s.ref, s.needs) for s in gate.switches] == [(GATE, (CRYSTAL, "Royal Tomb Key"))]


@pytest.mark.parametrize("x, point, reach", [(950.0, 3, [NEAR]), (1050.0, 6, [])])
def test_between_the_two_points_that_a_gate_closes_the_bars_tell_the_side(x, point, reach):
    hall = _Hall(NEAR, x=x)
    gate = hall.levers.cells[1][0]._replace(points=(POINTS[4], POINTS[5]), leaf=(1000.0, 0.0, 0.0))
    hall.levers = levers.Levers({1: (gate,)}, {NEAR.ref: (gate,)})
    levers._note(hall, GATE, False)
    assert levers._floor(hall).spot(hall.cur["pos"]) == point and levers.in_reach(hall, gate) == reach


def test_a_chamber_whose_points_all_belong_to_its_gate_is_a_floor_of_its_own():
    """Xedilian: the hall-side point is nearer to the next one behind the bars than to the one in the hall.
    The pad in there was on no floor, so a walk to it was promised, and Elara ran round a pit."""
    pts = [(2652.0, 6971.0, -670.0), (2646.0, 7095.0, -672.0), (2639.7, 7262.3, -652.0),
           (2641.2, 7429.7, -652.0), (2642.7, 7588.4, -626.0)]
    grid = navgrid.NavGrid(pts=pts, adj=[[1], [0, 2], [1, 3], [2, 4], [3]], z_tol=navgrid.START_Z_TOL)
    grid.gates = (_gate()._replace(points=(pts[4], pts[3], pts[2]), leaf=(2640.0, 7344.0, -672.0)),)
    pad = [2640.0, 7648.0, -680.0]
    assert floorroute.part_at(grid, pad) == floorroute.part_at(grid, pts[0])
    grid.told[GATE] = False
    hall, chamber = floorroute.part_at(grid, pts[0]), floorroute.part_at(grid, pad)
    assert chamber is not None and chamber != hall
    assert levers.split(grid).part == [hall, hall, hall, chamber, chamber]


def test_a_gate_she_is_stuck_before_is_shut_whatever_was_known_of_it():
    hall = _Hall(NEAR, x=740.0)
    gate, off_the_paths = hall.levers.cells[1][0], [1600.0, 900.0, 0.0]
    levers._opened(hall, gate)
    assert levers.met(hall, {"outcome": "stuck"}, off_the_paths) is None and levers.is_open(hall, gate)
    hall.cur["target"] = {"ref": f"0x{GATE}"}
    assert levers.met(hall, {"outcome": "timeout"}, off_the_paths) is None  # she was taken back from there
    assert levers.met(hall, {"outcome": "stuck"}, off_the_paths) is gate
    assert levers.is_open(hall, gate) is False


def test_the_ruin_of_an_add_on_has_its_walls_too(tmp_path):
    (tmp_path / "Oblivion.esm").write_bytes(_rec(b"TES4", 0))
    found = _ruin(tmp_path / "Ruin.esp", 1200.0, "Oblivion.esm")
    gates = {gate.ref: gate for gate in found.cells[0x01000001]}
    assert gates["01000F00"].hidden and gates["01000F00"].plates == ((1200.0, 0.0, 0.0),)
    assert gates["01000F02"].marked and gates["01000F02"].points == (POINTS[1],)
    assert not levers.load(tmp_path / "Oblivion.esm", []).cells


def _zone(x, y=0.0):
    """A sheet across the passage that hangs 180 above the floor by its middle and reaches down to it."""
    return zones.Zone((x, y, 284.0), (436.0, 43.0, 310.0), 1.57)


def test_a_zone_placed_high_above_the_floor_opens_its_gate():
    """Veyra heard in the Tournament of Ten Bloods that no switch for the gate to the next fight was known."""
    hall = _Hall()
    gate = _gate()._replace(first=True, plates=((400.0, 0.0, 181.0),), zones=(_zone(400.0),))
    hall.levers = levers.Levers({1: (gate,)}, {})
    assert levers.known_shut(hall, GOAL) is gate and levers.barred(hall, GOAL) is None
    assert "walks up to it" in levers.at_gate(hall, GATE)
    floor = levers._floor(hall)
    assert floor.tread(gate, gate.plates[0]) == (400.0, 0.0, 0.0)
    assert floor.tread(gate._replace(zones=()), gate.plates[0]) == gate.plates[0]  # nobody knows how far down
    hall.cur["pos"] = [1400.0, 0.0, 0.0]  # behind it
    assert levers.barred(hall, [0.0, 0.0, 0.0]) is gate
    assert levers.at_gate(hall, GATE) == (
        "A gate is not opened by hand: what opens it is out of reach from here. If the way is free, go on to "
        "what lies behind it.")
    assert levers.shut_by(hall, gate) == "by the Iron Gate, and what opens it is out of reach from here"


def test_one_stands_on_the_floor_before_a_gate_that_is_placed_far_below_it():
    """Veyra climbed after an open War Gate, which had sunk 480 into the lava."""
    hall = _Hall()
    gate = _gate()._replace(first=True, plates=((400.0, 0.0, 181.0),), zones=(_zone(400.0),),
                            leaf=(810.0, 0.0, -478.0))
    hall.levers = levers.Levers({1: (gate,)}, {})
    assert levers.before(hall, GATE) == [400.0, 0.0, 0.0]  # what opens it
    assert skills.interaction_approach(hall, GATE, "ACTI", gate.leaf) == [400.0, 0.0, 0.0]
    levers._opened(hall, gate)
    assert levers.before(hall, GATE) == list(POINTS[4])
    hall.levers = levers.Levers({1: (gate._replace(leaf=(810.0, 0.0, 0.0)),)}, {})
    assert levers.before(hall, GATE) is None is levers.before(hall, "00000A01")


def test_a_walk_to_a_gate_far_below_the_floor_ends_on_the_spot_that_opens_it(monkeypatch):
    """Urzara heard six times that the gate to the last fight lies in the lava for good."""
    hall = _Hall()
    gate = _gate()._replace(first=True, plates=((400.0, 0.0, 181.0),), zones=(_zone(400.0),),
                            leaf=(810.0, 0.0, -478.0))
    hall.levers = levers.Levers({1: (gate,)}, {})
    hall.cur["nearby"] = [{"ref": f"0x{GATE}", "type": "ACTI", "pos": list(gate.leaf)}]
    went = []

    def walk(session, at, within=None, **_):
        went.append(list(at))
        session.cur = {**session.cur, "pos": list(at)}
        return {"outcome": "arrived", "steps": 3, "frames": 30}

    monkeypatch.setattr(skills, "travel", walk)
    monkeypatch.setattr(skills, "_travel", walk)
    monkeypatch.setattr(skills.lava, "sunk", lambda *_: True)
    out = skills.go_to(hall, GATE)
    assert went[0] == [400.0, 0.0, 0.0] and out["outcome"] == "arrived" and "stands open" in out["hint"]
    assert levers.is_open(hall, gate)
    assert skills.go_to(hall, "00000A01")["outcome"] == "out_of_reach"  # a body that fell in


def test_who_stands_in_an_open_gateway_still_learns_of_the_next_gate():
    """Every point near Urzara was one of the gate that had just opened, 1,190 wide. The walk from there went
    round the whole ring and up to bars that open only from behind."""
    hall = _Hall()
    wide = levers.Gate("00000E00", "War Gate", 1, tuple(POINTS[:3]), ())
    shut = _gate(FAR)
    hall.levers = levers.Levers({1: (wide, shut)}, {FAR.ref: (shut,)})
    assert levers.known_shut(hall, GOAL) is None  # nobody knows on which side of it she is
    levers._opened(hall, wide)
    levers._opened(hall, shut, False)
    assert levers.known_shut(hall, GOAL) is shut is levers.barred(hall, GOAL) is levers.across(hall, GOAL)
    hall.cur["pos"] = list(GOAL)
    assert levers.across(hall, list(POINTS[0])) is shut  # and who goes there


def test_a_gate_that_did_not_move_for_her_is_not_called_open():
    """The last War Gate opens only when the last fighter is dead. Urzara stood on its spot, it counted as
    open, and then she ran into the bars."""
    hall = _Hall()
    gate = _gate()._replace(first=True, plates=((400.0, 0.0, 0.0),), leaf=(800.0, 0.0, 0.0))
    hall.levers = levers.Levers({1: (gate,)}, {}, swings={0xF00: (800.0, 0.0, 500.0)})
    row = {"ref": f"0x{GATE}", "ft": 18, "pos": list(gate.leaf), "mid": [800.0, 0.0, 500.0]}
    hall.cur.update(nearby=[row], pos=[400.0, 0.0, 0.0])
    out = levers.pull(hall, gate)
    assert out["outcome"] == levers.SHUT and "did not move" in out["hint"] and not levers.is_open(hall, gate)
    row["mid"] = [980.0, 0.0, 560.0]  # it swings up
    assert levers.pull(hall, gate)["outcome"] == levers.OVER and levers.is_open(hall, gate)
    row["mid"] = [800.0, 0.0, 501.0]
    hall.cur["world_frame"] = (hall.cur.get("world_frame") or 0) + 600
    levers.observe_live(hall, hall.cur)
    assert levers.is_open(hall, gate) is False


def test_the_leaf_of_a_gate_turns_with_it(monkeypatch):
    """The leaves of all gates that stand at an angle were mirrored. The bars that Urzara ran into were taken
    to be on the other side of her."""
    mesh = SimpleNamespace(corners=np.array([[-600.0, -200.0, 0.0], [600.0, -20.0, 900.0]]))
    monkeypatch.setattr(nif, "of", lambda *_, **__: mesh)
    a, b = levers._span(None, "", (1000.0, 0.0, 0.0, 0.0, 0.0, math.radians(30.0)), 1.0)
    # clockwise: what is to the east goes south, and what is to the south goes west
    assert a == pytest.approx((1000.0 - 519.6 - 55.0, 300.0 - 95.3, 0.0), abs=0.1)
    assert b == pytest.approx((1000.0 + 519.6 - 55.0, -300.0 - 95.3, 900.0), abs=0.1)


def _ring(monkeypatch, is_open):
    """A ring of eight points 1,000 across, and a wide gate between the first and the last."""
    pts = [(1000 * math.sin(a), 1000 * math.cos(a), 0.0) for a in map(math.radians, range(20, 360, 40))]
    n = len(pts)
    grid = navgrid.NavGrid(pts=pts, adj=[[(i - 1) % n, (i + 1) % n] for i in range(n)])
    gate = levers.Gate(GATE, "War Gate", 1, (), (), leaf=(0.0, 1000.0, 0.0), first=True,
                       span=((0.0, 500.0, -50.0), (0.0, 1500.0, 900.0)))
    hall = _Hall()
    hall.world = SimpleNamespace(worldspace=lambda cell: "00000077", _by_ref={})
    hall.levers = levers.Levers({}, {}, walls=(gate,))
    hall.cur.update(cflags=0, pos=[150.0, 980.0, 0.0])
    monkeypatch.setattr(levers, "here", lambda session: (gate,))
    monkeypatch.setattr(levers, "_in_the_open", lambda *_: (gate,))
    monkeypatch.setattr(skills, "nav_for", lambda *_: grid)
    levers._opened(hall, gate, is_open)
    return hall, grid


def test_a_shut_gate_is_gone_round_however_long_that_is(monkeypatch):
    """Urzara ran into the bars between her and the last fighter for five minutes. The open way round the
    ring was 200 times as long as the one through them."""
    foe = [-150.0, 980.0, 0.0]
    hall, grid = _ring(monkeypatch, False)
    gate, points = levers.way_round(hall, foe)
    assert gate.ref == GATE and points[0][0] > 0 > points[-1][0] and len(points) == 9
    assert near.path(hall, grid, hall.cur, foe) == near.Near(points, frozenset((GATE,)))
    assert levers.way_round(hall, [900.0, 300.0, 0.0]) is None  # on her side of it
    hall, grid = _ring(monkeypatch, True)
    assert levers.way_round(hall, foe) is None


@pytest.mark.parametrize("wide, height, way", [
    (600.0, 0.0, False), (100.0, 0.0, True), (600.0, 900.0, True)])
def test_no_path_leads_round_the_points_of_a_wide_gate_through_its_bars(wide, height, way):
    """Its leaf is as wide as the passage, and the path grid closes only the point in the middle. Veyra ran
    into the bars of the last gate of the ring for minutes, sent round that point."""
    hall = _Hall()
    grid = hall.nav.for_cell(1)
    grid.pts.extend([(700.0, 200.0, height), (900.0, 200.0, height)])
    for a, b in ((3, 9), (9, 10), (10, 5)):
        for i, j in ((a, b), (b, a)):
            while len(grid.adj) <= i:
                grid.adj.append([])
            grid.adj[i].append(j)
    grid = navgrid.NavGrid(pts=grid.pts, adj=grid.adj, z_tol=navgrid.START_Z_TOL)
    hall.nav = SimpleNamespace(for_cell=lambda cell: grid)
    gate = _gate()._replace(first=True, plates=((400.0, 0.0, 181.0),), zones=(_zone(400.0),),
                            span=((800.0, -wide, -10.0), (800.0, wide, 300.0)))
    hall.levers = levers.Levers({1: (gate,)}, {})
    assert (levers.known_shut(hall, GOAL) is None) == way
    levers._opened(hall, gate)
    assert levers.known_shut(hall, GOAL) is None


@pytest.mark.parametrize("span", [((790.0, -100.0, -10.0), (790.0, 100.0, 300.0)), None])
def test_every_link_that_meets_under_a_gate_is_closed(span):
    """AI-1192: three links of Fanacas meet under a gate for which the path data names no point."""
    hall = _Hall()
    grid = hall.nav.for_cell(1)
    pts, adj = [*grid.pts, (600.0, 60.0, 0.0)], [list(row) for row in grid.adj]
    adj[2].append(len(pts) - 1)
    adj[4].append(len(pts) - 1)
    adj.append([2, 4])
    grid = navgrid.NavGrid(pts=pts, adj=adj, z_tol=navgrid.START_Z_TOL)
    hall.nav = SimpleNamespace(for_cell=lambda cell: grid)
    gate = _gate()._replace(marked=False, points=(POINTS[3], POINTS[4]), first=True, span=span,
                            plates=((1400.0, 0.0, 0.0),), zones=(_zone(1400.0),))
    hall.levers = levers.Levers({1: (gate,)}, {})
    assert (levers.known_shut(hall, GOAL) is None) == (span is None)


def test_a_wall_the_path_data_forgot_and_the_plate_that_opens_it(tmp_path):
    gates = {gate.ref: gate for gate in _ruin(tmp_path / "ruin.esm").cells[1]}
    wall = gates[GATE]
    assert (wall.points, wall.hidden, wall.switches) == ((POINTS[4], POINTS[5]), True, ())
    assert wall.plates == ((1200.0, 0.0, 0.0),)
    assert gates["00000F02"].marked and not gates["00000F02"].hidden and "00000F01" not in gates


@pytest.mark.parametrize("height", [90.0, 185.0])
def test_a_wall_away_from_the_paths_counts_when_a_button_opens_it(tmp_path, height):
    """batch1_neutral_162 ran into one in Vitharn Keep five times. Its button hangs 177 above the floor."""
    hall = _Hall(x=800.0)
    hall.levers = _ruin(tmp_path / "ruin.esm", button=(600.0, 100.0, height))
    wall = next(gate for gate in hall.levers.cells[1] if gate.ref == "00000F01")
    assert wall.hidden and wall.at == (1000.0, 500.0, 0.0) and not wall.points
    levers._opened(hall, next(g for g in hall.levers.cells[1] if g.ref == GATE))
    assert [s.ref for s in levers.in_reach(hall, wall)] == ["00000F04"]
    hall.cur.update(pos=[960.0, 420.0, 0.0], target={"ref": "0x00000F01"})
    assert levers.met(hall, {"outcome": "stuck"}, [1100.0, 800.0, 0.0]) is wall


def test_the_wall_between_two_parts_that_nothing_joins_is_the_way(tmp_path):
    """The Dagger of Depletion was "on another level, and no way there is known": no path leads through the
    wall before it."""
    def paths(links):
        points = b"".join(struct.pack("<3fB3x", *p, len(n)) for p, n in zip(POINTS, links, strict=True))
        return points, b"".join(struct.pack(f"<{len(n)}H", *n) for n in links)

    chain = [[j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)]
    apart = [[j for j in row if {i, j} != {4, 5}] for i, row in enumerate(chain)]
    wall = (900.0, 60.0, 0.0)
    assert pathside.only_way(wall, *paths(apart)) == (POINTS[4], POINTS[5])
    assert pathside.only_way(wall, *paths(chain)) == ()  # there is another way: nobody knows what lies there
    assert pathside.only_way((900.0, 160.0, 0.0), *paths(apart)) == ()  # beside the line, not on it
    assert pathside.only_way((-300.0, 0.0, 0.0), *paths(apart)) == ()  # no paths behind it


def _door(ref, cell, x, link):
    return W._Record(ref, cell, "DOOR", "Stone Door", (x, 0.0, 0.0), link, (x, 0.0, 0.0, 0.0))


@pytest.mark.parametrize("plate, round_it, x, shut", [
    (1200.0, True, 0.0, True), (1200.0, False, 0.0, True),  # also when no other way is known (AI-661)
    (400.0, True, 0.0, False), (1200.0, True, 1400.0, False)])
def test_the_short_way_out_of_a_ruin_is_no_way_in(tmp_path, plate, round_it, x, shut):
    """rt_life_23 stood before that wall in Miscarcand and never took the door to Sel Vanua."""
    hall = _Hall(x=x)
    hall.levers = _ruin(tmp_path / "ruin.esm", plate)
    levers._opened(hall, next(g for g in hall.levers.cells[1] if g.ref == "00000F02"))
    doors = [_door(0xA1, 1, 1600.0, 0xB1), _door(0xB1, 2, 0.0, 0xA1)]
    if round_it:
        doors += [_door(0xA2, 1, 400.0, 0xB2), _door(0xB2, 2, 400.0, 0xA2)]
    rooms = {1: W._Cell("Miscarcand", None, None), 2: W._Cell("Morimath", None, None)}
    hall.world = W.World(rooms, {}, doors)
    hall.nav.for_world = lambda land: None
    assert levers.doors_off(hall) == ({"000000A1"} if shut else set())
    assert bool(levers.barred(hall, GOAL)) == shut
    if shut:
        way = ask.way(hall, hall.cur, 2, None)
        assert [rec.ref for rec, _ in getattr(way, "steps", ())] == ([0xA2] if round_it else [])
        levers._opened(hall, next(g for g in hall.levers.cells[1] if g.ref == GATE))
        assert not levers.doors_off(hall)


def _open_land(monkeypatch, x):
    """The hall without a roof: a land in two squares, the gate on the other one, and a door behind it."""
    adj = [[j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)]
    grid = navgrid.NavGrid(pts=list(POINTS), adj=adj)
    gate = levers.Gate(GATE, "Gate Lever", 2, (POINTS[4],), ())
    door = SimpleNamespace(ref=0xD0, cell=2, link=0xD1, pos=(1600.0, 0.0, 0.0), approach=None)
    inside = SimpleNamespace(ref=0xD1, cell=3, link=0xD0, pos=(0.0, 0.0, 0.0), approach=None)
    world = SimpleNamespace(
        _cells={1: SimpleNamespace(world=9), 2: SimpleNamespace(world=9), 3: SimpleNamespace(world=None)},
        _by_ref={0xD0: door, 0xD1: inside}, in_pieces=frozenset({9}))
    monkeypatch.setattr(skills, "nav_for", lambda s, obs: grid if obs["cell_id"] != "0x00000003" else None)
    return SimpleNamespace(
        world=world, nav=SimpleNamespace(), levers=levers.Levers({2: (gate,)}, {}), _stash={"hours": 5.0},
        cur={"mode": 1, "cell_id": "0x00000001", "pos": [x, 0.0, 0.0], "world_frame": 0, "nearby": []})


def test_a_gate_in_the_next_square_of_an_open_land_is_known_there_too(monkeypatch):
    """AI-872: batch1_knight_083 ran against the gate of Castle Kvatch for 20 minutes. Its lever and the trap
    door it was sent to are behind it."""
    s = _open_land(monkeypatch, 700.0)
    assert not levers.doors_off(s) and not levers.doors_behind(s)  # not met yet: it may stand open
    assert levers.met(s, {"outcome": "stuck"}, GOAL).ref == GATE
    assert levers.doors_behind(s) == {0xD0}  # at once: the first survey after it led to the trap door again
    assert levers.doors_off(s) == {"000000D0"}
    s.cur = {**s.cur, "cell_id": "0x00000003", "pos": [0.0, 0.0, 0.0]}  # in the chapel it is still shut
    assert levers.doors_behind(s) == {0xD0}
    levers._note(s, GATE, True)
    assert not levers.doors_behind(s)


def test_from_behind_the_gate_its_doors_count_again(monkeypatch):
    s = _open_land(monkeypatch, 700.0)
    levers.met(s, {"outcome": "stuck"}, GOAL)
    levers.doors_off(s)
    s.cur = {**s.cur, "pos": [1500.0, 0.0, 0.0]}  # she came through the passage
    assert not levers.doors_off(s) and not levers.doors_behind(s)


def test_a_scrap_of_the_path_at_a_gate_is_not_the_far_side(monkeypatch):
    """AI-872: the nearest point to batch1_knight_084 before the gate hung on the gate's point alone. They
    walked away from it, it counted as walked through, and the survey led back to it twice."""
    s = _open_land(monkeypatch, 700.0)
    grid = skills.nav_for(s, s.cur)
    x, y, z = POINTS[4]
    grid.pts.append((x - 110.0, y + 60.0, z))
    grid.adj[4].append(9)
    grid.adj.append([4])
    before = [x - 120.0, y + 50.0, z]
    s.cur = {**s.cur, "pos": before}
    assert levers._floor(s).spot(before) == 3
    levers._note(s, GATE, False)
    s.cur = {**s.cur, "pos": [100.0, 0.0, 0.0]}
    levers.passed(s, before)
    assert levers.doors_behind(s) == {0xD0}
    s.cur = {**s.cur, "pos": [1500.0, 0.0, 0.0]}  # and through it is through it
    levers.passed(s, before)
    assert not levers.doors_behind(s)


@pytest.mark.parametrize(("event", "guard"), [("onload", "open"), ("gamemode", "init")])
def test_a_gate_closed_at_startup_and_activated_by_the_player(event, guard):
    script = f"""begin {event}
    if {guard} == 0
        disablelinkedpathpoints
    endif
    end
    begin onactivate
    if isactionref player == 1
        if player.getitemcount talisman > 0
            enablelinkedpathpoints
        endif
    endif
    end"""
    assert levers._shut_at_first(script)
    assert not levers._shut_at_first(script.replace("== 0", "== 1"))
    items = {"talisman": (123, "Talisman")}
    switch = levers._self_switch(55, "Carving", POINTS[1], script, items)
    assert switch.needs == items["talisman"]
    assert levers._self_switch(55, "Carving", POINTS[1], script, {}) is None
    remote = script.replace("if player.getitemcount talisman > 0", "message closed\nelseif busy == 0")
    assert levers._self_switch(55, "Carving", POINTS[1], remote, items) is None
    alternate = remote.replace("elseif busy", "else busy")
    assert levers._self_switch(55, "Carving", POINTS[1], alternate, items) is None


def test_scripted_plates_require_a_complete_counter_chain_in_the_same_cell():
    def plate(body):
        return f"begin gamemode\nif getdistance player < 32\n{body}\nendif\nend"

    called = {"door": 5, "last": 4}
    scripts = {
        1: plate("if last.stage == 1\nset last.stage to 2\nendif"),
        2: plate("set last.stage to 0"),
        3: plate("if last.stage == 0\nset last.stage to 1\nendif"),
        4: plate("set target to door\nif stage == 2\ntarget.activate self 1\nendif"),
        5: "",
    }
    cells = dict.fromkeys(scripts, 10)
    find = levers._distance_plates
    assert find({5}, cells, called, scripts.get) == {5: levers._Trigger((3, 1, 4), 32, (2,))}
    cells[3] = 11
    assert not find({5}, cells, called, scripts.get)
    scripts[4] = plate("set lever to door\nlever.activate self 1")
    assert find({5}, cells, called, scripts.get) == {5: levers._Trigger((4,), 32)}


def _moves(script):
    return moved.movers(*(list(levers._guarded(levers._block(script.lower(), event))) for event in (
        "onactivate", "gamemode", "ontrigger player")))


PLATE_NOW_AND_LATER = """begin gameMode
if activated == 0
    if getDistance player < 64
        set timeStamp to getCurrentTime
        SideWall.playgroup forward 1
        set activated to 1
    endif
endif
if ( activated == 1 && timeStamp > 0 )
    if ( getCurrentTime - timeStamp > 0.05 )
        PathWall.playgroup forward 1
        set timeStamp to 0
    endif
endif
end"""


@pytest.mark.parametrize("script, found", [
    # The plate of Vahtacen Lorsel. Brienne stood on it and looked for a switch for the wall behind it.
    (PLATE_NOW_AND_LATER, {"sidewall": moved.Mover(moved.TROD, 64.0, 0, "activated"),
                           "pathwall": moved.Mover(moved.TROD, 64.0, 6000, "activated")}),
    ("begin onActivate\nif open == 0\nplaygroup forward 1\nWall.playgroup forward 0\nset open to 1\n"
     "endif\nend",
     {"wall": moved.Mover(moved.USED, told_by="open")}),
    ("begin onActivate\nif opened == 0\nset opened to 1\nendif\nend\nbegin gameMode\nif opened == 1\n"
     "Steps.playgroup forward 1\nendif\nend", {"steps": moved.Mover(moved.USED, told_by="opened")}),
    ("begin onTrigger player\nif triggered == 0\nset triggered to 1\nWall.playgroup forward 1\nendif\nend",
     {"wall": moved.Mover(moved.ENTERED, told_by="triggered")}),
    ("begin onActivate\nWall.playgroup forward 1\nend", {"wall": moved.Mover(moved.USED)}),
    ("begin gameMode\nif getStage Quest == 20\nWall.playgroup forward 1\nendif\nend", {}),
    ("begin onActivate\nWall.playgroup backward 1\nend", {}),
])
def test_what_moves_a_wall_by_its_name(script, found):
    assert _moves(script) == found


def test_a_wall_that_others_move_back_as_well_is_left_alone():
    """The four levers of Nornal work its gates in turns."""
    forth, both = ("begin onactivate\nwall.playgroup forward 0\nend",
                   "begin onactivate\nif up == 0\nwall.playgroup forward 0\nelse\nwall.playgroup backward 0\n"
                   "endif\nend")
    placed, called = dict.fromkeys((10, 11, 12)), {"wall": 10}

    def by(rooms, **scripts):
        texts = {10: "", 11: scripts["a"], 12: scripts["b"]}
        return set(levers._by_motion({10}, placed, rooms, called, texts.get).get(10, ()))

    here = dict.fromkeys(placed, 1)
    assert by(here, a=forth, b="") == by(here, a=both, b="") == {11}
    assert by(here, a=both, b=both) == {11, 12}  # two levers that do the same
    assert not by(here, a=forth, b=both) and not by({**here, 11: 2}, a=forth, b="")


def test_the_save_asks_the_plate_whether_its_wall_has_moved():
    hall = _Hall(NEAR)
    wall, plate = P.parse_hex_id(GATE), 0xF77
    hall.levers = hall.levers._replace(told_by={wall: plate})
    gate = hall.levers.cells[1][0]
    for stands, now in (({plate: True}, True), ({plate: False}, False), ({plate: True}, True), ({}, False)):
        hall.saved_journal = SimpleNamespace(gates=stands)
        levers.learn(hall)
        assert levers.is_open(hall, gate) is now


def test_a_slow_wall_is_waited_for():
    hall = _Hall(NEAR)
    gate = hall.levers.cells[1][0]._replace(slow=6000)
    hall.cur["world_frame"] = 1000
    levers._opened(hall, gate)
    whole = (6000 + levers.SWING) * P.SHIM_FPS // 1000
    assert levers.coming_down(hall, gate) == whole
    hall.cur["world_frame"] += whole - 5
    assert levers.coming_down(hall, gate) == 5 and not levers.coming_down(hall, gate._replace(slow=0))


@pytest.mark.parametrize("script, room, works", [
    ("begin ontrigger player\nif ( triggered == 0 )\nstairs.activate myself 1\nendif\nend", 1, True),
    ("begin ontrigger player\nif getstage mq == 20\nstairs.activate myself 1\nendif\nend", 1, False),
    ("begin ontrigger player\nstairs.activate myself 1\nend", 2, False),
    ("begin ontrigger\nstairs.activate myself 1\nend", 1, False)])
def test_a_zone_may_call_its_gate_by_name(script, room, works):
    """The stairs before Umaril rise when somebody comes into the pit, and batch1_neutral_186 held them for
    shut for good: "no switch for it is known"."""
    stairs = "begin gamemode\nif init == 0\ndisablelinkedpathpoints\nset init to 1\nendif\nend"
    placed = {10: (0, POINTS[0], 0), 11: (0, POINTS[1], 0)}
    found = levers._plates({10}, placed, {10: 1, 11: room}, {"stairs": 10}, lambda ref: "",
                           lambda ref: stairs if ref == 10 else script)
    assert found == ({10: (11,)} if works else {})


def test_plate_progress_resets_and_walking_restarts_in_order(monkeypatch):
    hall = _Hall()
    gate = _gate(FAR)._replace(plates=tuple(POINTS[1:4]), ordered=True, radius=32, resets=((500, 0, 0),),
                              first=True)
    hall.levers = levers.Levers({1: (gate,)}, {})

    def tread(pos):
        before, hall.cur = hall.cur, {**hall.cur, "pos": list(pos)}
        levers._tread(hall, before)

    tread(POINTS[3])  # last first
    assert not levers.is_open(hall, gate)
    tread(POINTS[1])
    assert levers._plates_here(hall, gate) == [POINTS[2]]
    tread(gate.resets[0])
    assert levers._plates_here(hall, gate) == [POINTS[1]]
    walked = []

    def travel(session, pos, within):
        assert within < gate.radius
        walked.append(tuple(pos))
        tread(pos)
        return {"outcome": "arrived", "steps": 2, "frames": 10}

    monkeypatch.setattr(skills, "_travel", travel)
    assert levers.pull(hall, gate)["outcome"] == levers.OVER
    assert walked == list(gate.plates)
    assert levers.is_open(hall, gate)


@pytest.mark.parametrize("reset, straight", [((400, 80, 0), True), ((400, 40, 0), False)])
def test_from_plate_to_plate_she_goes_straight_where_no_reset_is_near(monkeypatch, reset, straight):
    """The path between two plates of Fort Bulwark leads over one that undoes the sequence."""
    hall = _Hall()
    gate = _gate(FAR)._replace(plates=tuple(POINTS[1:4]), ordered=True, radius=32, resets=(reset,),
                              first=True)
    hall.levers = levers.Levers({1: (gate,)}, {})
    went = []

    def tread(pos):
        before, hall.cur = hall.cur, {**hall.cur, "pos": list(pos)}
        levers._tread(hall, before)

    def path(session, pos, within):
        went.append("path")
        if levers._next_plate(hall, gate):
            tread(reset)
        tread(pos)
        return {"outcome": "arrived", "steps": 2, "frames": 10}

    def cross(session, way):
        went.append("straight")
        tread((*way[0], 0.0))
        return {"outcome": "crossed", "steps": 2, "frames": 10}

    monkeypatch.setattr(skills, "_travel", path)
    monkeypatch.setattr(plates, "cross", cross)
    out = levers.pull(hall, gate)["outcome"]
    assert went[0] == "path" and (out == levers.OVER) is straight
    assert went.count("straight") == (2 if straight else went.count("straight"))
    assert len(went) <= 2 * len(gate.plates)


def test_a_partial_sequence_never_opens_a_gate_or_counts_as_a_way(monkeypatch):
    hall = _Hall()
    gate = _gate()._replace(plates=(POINTS[2], POINTS[6]), ordered=True, radius=32, first=True)
    hall.levers = levers.Levers({1: (gate,)}, {})
    floor = levers._floor(hall)
    assert gate in floor.opened_from(0, {gate})[1]
    assert levers._plates_here(hall, gate) == []
    gate = gate._replace(plates=(POINTS[1], POINTS[2]))
    hall.levers = levers.Levers({1: (gate,)}, {})
    monkeypatch.setattr(levers, "_step_on", lambda *_: {"outcome": "arrived", "steps": 1, "frames": 5})
    assert levers.pull(hall, gate)["outcome"] == levers.SHUT
    assert not levers.is_open(hall, gate)


def test_self_activation_needs_the_item_before_aiming_and_opening():
    switch = levers.Switch(GATE, "Symbol", POINTS[3], needs=(123, "Talisman"))
    hall = _Hall(switch)
    gate = hall.levers.cells[1][0]
    _carries(hall)
    assert "Talisman" in levers.at_gate(hall, GATE)
    assert levers.pull(hall, gate)["outcome"] == levers.SHUT
    _carries(hall, 123)
    assert levers.at_gate(hall, GATE) is None
    assert levers.pull(hall, gate)["outcome"] == levers.OVER
    assert hall.open and levers.needless(hall, GATE)


@pytest.mark.parametrize("x", [0.0, 1600.0])
def test_a_door_that_opens_to_her_own_hand_can_be_used_from_both_sides(x):
    """The point nearest to the Stone Door of Malada lies behind it. Brienne had its key, and six surveys in a
    row said that what opens it is out of reach."""
    door = levers.Switch(GATE, "Stone Door", (850.0, 0.0, 60.0), needs=(123, "High Fane Key"))
    hall, gate = _Hall(door, x=x), _gate(door)._replace(first=True)
    hall.levers = levers.Levers({1: (gate,)}, {GATE: (gate,)})
    _carries(hall, 123)
    there = [GOAL[0] - x, 0.0, 0.0]
    assert levers.in_reach(hall, gate) == [door] and levers.barred(hall, there) is None
    _carries(hall)
    assert levers.in_reach(hall, gate) == [] and levers.barred(hall, there) == gate


TURNED = """begin onactivate
    if isactionref player == 1
        message "This gate is opened elsewhere."
    elseif busy == 0
        if open == 0
            playgroup forward 0
            set open to 1
            enablelinkedpathpoints
        else
            playgroup backward 0
            set open to 0
            disablelinkedpathpoints
        endif
        set busy to 1
    endif
end
begin gamemode
    if init == 0
        disablelinkedpathpoints
        set init to 1
    endif
end
"""


def test_the_script_of_a_gate_names_the_variable_that_keeps_how_it_stands():
    assert levers._state(TURNED) == ("open", 1)
    assert levers._state(TURNED.replace("set open to 1", "set closed to 0").replace(
        "set open to 0", "set closed to 1")) == ("closed", 0)
    assert levers._state(TURNED.replace("set open to 0", "")) is None  # nothing shuts it again
    assert levers._state("") is None


def test_the_save_says_how_the_gates_stand():
    def rec(ref, *values, script=1, kind=49):
        rows = b"".join(struct.pack("<Id", var, value) for var, value in values)
        return SimpleNamespace(form_id=ref, form_type=kind, data=bytes(9) + b"\x12" + struct.pack(
            "<IH", script, len(values)) + rows + b"\0" + bytes(4))

    save = SimpleNamespace(form_ids=(0x14, 0x500), change_records=[
        rec(0x1, (6, 1.0), (2, 1.0)), rec(0x2, (2, 1.0)), rec(0x3, (2, 1.0)), rec(0x4, (6, 1.0)),
        rec(0x5, (6, 1.0), script=0), rec(0x6, (6, 1.0), kind=50)])
    states = {ref: (0x500, 6, 0 if ref == 0x3 else 1) for ref in (0x1, 0x2, 0x3, 0x5, 0x6, 0x7)}
    # A variable that is zero is not written, and a gate nobody has worked is not there at all.
    assert quest_log._gates(save, states) == {0x1: True, 0x2: False, 0x3: True}
    assert quest_log._gates(save, {}) == {}


def test_a_gate_that_stood_open_all_the_time_is_not_shut_again():
    """Veyra came back to Xedilian, pressed the button of an open gate, and ran at the bars for 250 steps."""
    hall = _Hall(NEAR)
    gate, = hall.levers.cells[1]
    hall._stash = {"hours": 200.0, "gates": {gate.ref: {"open": False, "at": 1.0, "frame": 1, "quests": 0}}}
    hall.saved_journal = quest_log.SavedJournal((), 0, gates={P.parse_hex_id(gate.ref): True, 0x999: True})
    levers.learn(hall)
    assert levers.is_open(hall, gate) is True and set(levers._known(hall)) == {gate.ref}
    levers._note(hall, gate.ref, False)  # she saw it shut since
    assert levers.is_open(hall, gate) is False
    hall._stash["hours"] = 900.0
    hall.saved_journal = quest_log.SavedJournal((), 0, gates={P.parse_hex_id(gate.ref): False})
    levers.learn(hall)
    assert levers.is_open(hall, gate) is False  # the save is new, however long ago she was here


def test_the_save_says_which_bridges_are_extended():
    """Urzara had used both levers of a plane, and an old note kept both bridges to its keep drawn back. They
    went up and down the side towers in eight sessions and never got to the Sigil Stone."""
    left, right = (levers.Switch(ref, "Geared Batten", (0.0, 0.0, 0.0)) for ref in ("00000B01", "00000B02"))
    deck = levers.Gate("00000F10", "drawn back bridge", 1, ((0.0, 0.0, 0.0),), (left, right),
                       hole=True, locks=2)
    span = deck._replace(ref="00000F11", locks=1, until=2)
    great = deck._replace(ref="00000F12", name="War Gate", hole=False, locks=0)
    states = {0xB01: (0x500, 4, 1), 0xB02: (0x500, 4, 1)}

    def after(notes, saved, states=states):
        known = {ref: {"open": was, "at": 1.0, "frame": 1, "quests": 0} for ref, was in notes.items()}
        session = SimpleNamespace(
            levers=levers.Levers({1: (deck, span, great)}, {}, walls=(deck, span, great), states=states),
            saved_journal=quest_log.SavedJournal((), 0, gates=saved), cur={"frame": 5}, fall_spots={},
            _stash={"hours": 200.0, "gates": known})
        levers.learn(session)
        return {ref: row["open"] for ref, row in levers._known(session).items()}, levers.stand_open(session)

    old = {left.ref: True, right.ref: True, deck.ref: False, span.ref: True}
    both = {left.ref: True, right.ref: True, deck.ref: True, span.ref: False, great.ref: True}
    assert after(old, {0xB01: True, 0xB02: True}) == (both, {left.ref, right.ref, deck.ref, great.ref})
    assert after({}, {0xB01: True}) == (
        {left.ref: True, deck.ref: False, span.ref: True, great.ref: True}, {left.ref, span.ref, great.ref})
    # The game sets a plane back when its gate is closed: then neither lever is in the save.
    assert after(both, {0x999: True}) == ({deck.ref: False, span.ref: False, great.ref: False}, set())
    assert after({}, {0x999: True}) == ({}, set())
    assert after(old, {0xB01: True}, {0xB01: (0x500, 4, 1)})[0] == old  # one lever that the save cannot tell


def test_the_variable_of_a_lever_that_others_ask_for():
    zone = "if right.bridgeextend == 1 && left.bridgeextend == 1\ntarget.activate myself 1"
    assert levers._asked(["left"], zone) == "bridgeextend"
    assert levers._asked(["eft"], zone) is None and levers._asked([], zone) is None
    assert levers._asked(["left"], zone + "\nif left.busy == 1") is None  # which of the two is not known


def test_scc_condensation_matches_bruteforce_on_directed_multigate_graph():
    pts = [(float(i * 100), 0.0, 0.0) for i in range(12)]
    # 0<->1<->2(g1)<->3<->4(g2)<->5<->6, plus one-way drop 1->5 and directed bypass 4->7->8(g3)->10<->11
    adj = [
        [1], [0, 2], [1, 3], [2, 4], [3, 5, 7], [4, 6], [5],
        [8], [7, 10], [], [8, 11], [10],
    ]
    grid = navgrid.NavGrid(pts=pts, adj=adj, z_tol=navgrid.START_Z_TOL)
    grid.drops = {1: 5}
    s1 = levers.Switch("00000B01", "Lever 1", pts[1])
    s2 = levers.Switch("00000B02", "Lever 2", pts[3])
    s3 = levers.Switch("00000B03", "Lever 3", pts[7])
    g1 = levers.Gate("00000F01", "G1", 1, (pts[2],), (s1,))
    g2 = levers.Gate("00000F02", "G2", 1, (pts[4],), (s2,))
    g3 = levers.Gate("00000F03", "G3", 1, (pts[8],), (s3,))
    floor = levers._Floor(grid, (g1, g2, g3))
    for falls in (False, True):
        for start in range(12):
            for mask in range(8):
                shut = {g for bit, g in enumerate((g1, g2, g3)) if mask & (1 << bit)}
                brute = set(
                    floor.reached(start, lambda i, bars=shut: floor.of.get(i) not in bars, falls=falls)
                )
                cond = floor._condensation(falls)
                fast_s = cond.reach_super(start, floor._gate_supers(cond, shut))
                fast = set(levers._NodeSet(cond, fast_s))
                assert fast == brute, (falls, start, mask, fast ^ brute)
    # Check opened_from matches brute-force iterative reached expansion.
    for falls in (False, True):
        for start in (0, 3, 6, 7, 10):
            shut = {g1, g2, g3}
            fast_free, fast_left = floor.opened_from(start, set(shut), falls=falls)
            brute_shut = set(shut)
            while True:
                free = floor.reached(
                    start, lambda i, bars=frozenset(brute_shut): floor.of.get(i) not in bars, falls
                )
                more = {g for g in brute_shut if floor.workable(g, free)}
                if not more:
                    break
                brute_shut -= more
            assert set(fast_free) == set(free)
            assert fast_left == brute_shut


def test_player_activates_handles_if_elseif_remote_gate_script():
    remote = """scn NDARGateNORESETSCRIPT
begin onActivate
    if isActionRef player == 1
        if open == 0
            message " This gate is opened remotely."
        endif
    elseif isActionRef mySelf == 0 && busy == 0
        playgroup forward 0
        set open to 1
        enableLinkedPathPoints
    endif
end"""
    switch = """scn ARSwitch01SCRIPT
begin onActivate
    if busy == 0
        set target to getParentRef
        target.activate mySelf 1
    endif
end"""
    assert not levers._player_activates(remote.lower())
    assert levers._player_activates(switch.lower())


def test_observe_live_vertical_pose_and_offgrid_alcove_doors_off():
    gate = levers.Gate("000405A2", "Metal Gate", 1, (POINTS[4],), (), first=True, marked=False)
    alcove = levers.Gate("000405A1", "Metal Gate", 1, (), (), at=(500.0, 0.0, 0.0), first=True, marked=False)
    adj = [[j for j in (i - 1, i + 1) if 0 <= j < 9] for i in range(9)]
    grid = navgrid.NavGrid(pts=list(POINTS), adj=adj, z_tol=navgrid.START_Z_TOL)
    d_alcove = W._Record(0xA1, 1, "DOOR", "Door", (700.0, 0.0, 0.0), 0xB1, (650.0, 0.0, 0.0, 0.0))
    d_open = W._Record(0xA2, 1, "DOOR", "Door", (100.0, 400.0, 0.0), 0xB2, (100.0, 350.0, 0.0, 0.0))
    d_out1 = W._Record(0xB1, 2, "DOOR", "Door", (0.0, 0.0, 0.0), 0xA1, (0.0, 0.0, 0.0, 0.0))
    d_out2 = W._Record(0xB2, 2, "DOOR", "Door", (100.0, 0.0, 0.0), 0xA2, (100.0, 0.0, 0.0, 0.0))
    world = W.World({1: W._Cell("Xed", None, None), 2: W._Cell("Hall", None, None)}, {},
                    [d_alcove, d_open, d_out1, d_out2])
    s = SimpleNamespace(
        world=world, nav=SimpleNamespace(for_cell=lambda c: grid if c == 1 else None, told={}),
        levers=levers.Levers({1: (gate, alcove)}, {}, poses={0x405A2: (261.1, 1.0)}, inert=frozenset({0x55})),
        _stash={"hours": 5.0},
        cur={"mode": 1, "cell_id": "0x00000001", "cflags": 1, "pos": [0.0, 0.0, 0.0], "world_frame": 10,
             "nearby": [{"ref": "0x000405A2", "ft": 18, "pos": [800.0, 0.0, 0.0],
                         "mid": [800.0, 0.0, 219.2]}]},
    )
    levers.observe_live(s, s.cur)
    assert levers.is_open(s, gate) is True
    assert levers.row_note(s, "000405A2") == {"stands_open": True}
    assert levers.row_note(s, "000405A1") == {"no_switch": True}
    assert levers.row_note(s, "00099999", base=0x55) == {"inert": True}
    assert levers.doors_off(s) == {"000000A1"}
    # Once the vertical gate drops back to rest pose, observe_live marks it shut again.
    s.cur["nearby"][0]["mid"] = [800.0, 0.0, 261.1]
    levers.observe_live(s, s.cur)
    assert levers.is_open(s, gate) is False
    assert levers.row_note(s, "000405A2") == {"no_switch": True}
    # The block in Lindai stands for half a second after she has opened it. It is not shut for that.
    levers._opened(s, gate)
    levers.observe_live(s, s.cur)
    assert levers.is_open(s, gate) is True
    s.cur["world_frame"] += levers.SWING * P.SHIM_FPS // 1000
    levers.observe_live(s, s.cur)
    assert levers.is_open(s, gate) is False


def test_a_stair_that_opens_once_tells_how_it_stands():
    """Its script never shuts it again. It only asks for that each time the place loads (AI-1035)."""
    script = """scn priorydoor
short open
begin onload
if open == 0
disablelinkedpathpoints
endif
end
begin onactivate
if open == 0
if isactionref player == 1
set open to 1
playgroup forward 1
enablelinkedpathpoints
endif
endif
end"""
    assert levers._state(script) == ("open", 1)
    assert levers._state(script.replace("if open == 0\ndisable", "if busy == 0\ndisable")) is None


@pytest.mark.parametrize(("ask", "opens"), [
    ("isactionref player == 1 && opened == 0", True),
    ("isactionref player == 1 && getstagedone daboethia 30 == 1", False),  # only once the quest is so far
    ("isactionref player == 1 && player.getitemcount key == 1", False),
    ("isactionref player == 0 && opened == 0", False)])
def test_what_opens_to_the_hand_asks_for_nothing_first(ask, opens):
    script = f"begin onactivate\nif busy == 0\nif {ask}\nplaygroup forward 0\nendif\nendif\nend"
    assert levers._opens_to_hand(script) is opens
