"""Off a walkway, and up onto it again (AI-619, AI-620)."""

import math
from types import SimpleNamespace as NS

import numpy as np
import pytest

from vibqa.play import career, chores, climb, floorroute, footing, skills, strand
from vibqa.play import protocol as P
from vibqa.play.nav import rooms


class Grid:
    """A straight walkway at 666, as in the Realm of Oblivion that rt_shara_20 fell out of."""

    pts = [[0.0, 0.0, 666.0], [2000.0, 0.0, 666.0]]
    adj = [[1], [0]]

    def near(self, x, y, reach):
        far = [(math.dist(p[:2], (x, y)), i) for i, p in enumerate(self.pts)]
        return sorted(row for row in far if row[0] <= reach + 2000)


def _obs(x, y, z, **more):
    return {"pos": [x, y, z], "rot": [0.0, 0.0], "mode": 1, "cell_id": "0x00039D67", "cflags": 0, "hp": 100.0,
            "frames_run": 10, "nearby": [], "body": {}, **more}


@pytest.mark.parametrize("pos,above", [
    ((500, 200, 588), 78),  # a jump of 78
    ((500, 200, 640), None),  # she walks up that
    ((500, 200, 400), None),  # too high
    ((500, 900, 588), None),  # nowhere near
])
def test_a_walkway_above_her_is_in_reach_of_a_jump(pos, above):
    top = climb.ledge(Grid(), list(pos))
    assert (top and round(top[2] - pos[2])) == above
    if top:
        assert top[:2] == [500.0, 0.0]


def _session(monkeypatch, lands):
    s = NS(seq=1, cur=_obs(500.0, 200.0, 588.0), jumps=[])
    monkeypatch.setattr(skills, "nav_for", lambda *a: Grid())

    def step(turn, kind):
        if f"0x{P.KEY_DIK['jump']:02X}" not in turn.text():
            return s.cur  # she waits until she is down
        s.jumps.append(turn)
        s.cur = _obs(500.0, 60.0, 666.0) if len(s.jumps) == lands else _obs(500.0, 210.0, 580.0)
        return s.cur

    s.step = step
    return s


def test_she_jumps_until_she_stands_on_it_and_does_not_try_for_ever(monkeypatch):
    s = _session(monkeypatch, lands=2)
    assert climb.up(s)["outcome"] == "climbed" and len(s.jumps) == 2
    text = s.jumps[0].text()
    assert f"key_down 0x{P.KEY_DIK['jump']:02X}" in text and f"key_down 0x{P.KEY_DIK['forward']:02X}" in text
    assert climb.up(s) is None  # nothing above her there

    s = _session(monkeypatch, lands=99)
    assert climb.up(s)["outcome"] == "no_hold" and len(s.jumps) == len(climb.TRIES)
    assert climb.up(s)["outcome"] == "no_hold"
    assert climb.up(s) is None and len(s.jumps) == 2 * len(climb.TRIES)


def test_no_jump_beside_an_enemy(monkeypatch):
    s = _session(monkeypatch, lands=1)
    monkeypatch.setattr(skills, "_hostiles", lambda *a: {"FF000001"})
    assert climb.up(s) is None and not s.jumps


def _walks(monkeypatch, z, n, frames=2000):
    monkeypatch.setattr(skills, "nav_for", lambda *a: Grid())
    k = strand.Stranded()
    k.see(NS(), {"turn": 7, "actor": "model", "after": _obs(500.0, 0.0, 666.0)})
    for i in range(n):
        k.see(NS(), {"turn": 8 + i, "actor": "model", "result": {"stop_reason": "stuck"},
                     "after": _obs(500.0 + 80 * (i % 2), 200.0, z, frames_run=frames)})
    return k


def test_walk_after_walk_without_a_path_beside_her_is_a_hole(monkeypatch):
    assert _walks(monkeypatch, 588.0, 8).told() == {"since": 7, "walks": 8}
    assert not _walks(monkeypatch, 588.0, 7).lost
    assert not _walks(monkeypatch, 588.0, 8, frames=600).lost  # not for long yet

    k = _walks(monkeypatch, 588.0, 8)
    k.see(NS(), {"turn": 30, "actor": "harness", "after": _obs(700.0, 50.0, 666.0)})
    assert not k.lost and k.since == 30


def test_she_goes_back_to_a_save_from_before_the_hole():
    nodes = [{"node_id": f"s_t{t}", "turn": t, "cell_id": "0x00039D67"} for t in (30, 20, 5)]
    result = {"stop_reason": "stalled", "session_id": "s", "from_node": "r_t1", "nodes": nodes,
              "stranded": {"since": 7, "walks": 8}}
    state = {**career.fresh("shara", "knight", 1), "part": career.LIFE, "node": "s_t30"}
    career.settle(state, result, {"cell": "00039D67"})
    assert state["node"] == "s_t5"


def test_a_charge_does_not_turn_back_for_a_point_already_passed(monkeypatch):
    turns = []
    foe = {"ref": "FF003515", "pos": [1500.0, 0.0, 666.0], "dist": 1000.0, "dead": False}
    s = NS(seq=1, cur=_obs(500.0, 20.0, 666.0, rot=[0.0, math.pi / 2], possessions={"max_hp": 100.0}))
    grid = NS(route=lambda start, goal, avoid=None, **kw: [[400.0, 0.0, 666.0], [1400.0, 0.0, 666.0], goal])
    monkeypatch.setattr(skills, "nav_for", lambda *a: grid)
    monkeypatch.setattr(skills, "_find", lambda obs, ref: foe)
    monkeypatch.setattr(skills, "walk_step", lambda seq, turn: turns.append(turn))

    def step(turn, kind):
        s.cur = {**s.cur, "mode": 2}
        return s.cur

    s.step = step
    chores.charge(s, "FF003515")
    assert len(turns) == 1 and abs(turns[0]) < 10.0


def test_a_door_far_from_the_only_path_of_its_floor_is_on_that_floor():
    # AI-621. The Chaos Stronghold: both doors of the ground floor are 450 units from its path, and the tower
    # has two more floors above. She was sent out of the tower again.
    ground, upper = [(0.0, 0.0, -250.0), (400.0, 400.0, -250.0)], (0.0, 0.0, 700.0)
    door = (860.0, 860.0, -248.0)
    tower = NS(pts=[*ground, upper], adj=[[1], [0], []])
    assert floorroute.part_at(tower, door) is None
    rows = [(i, i, z, n) for i in range(15) for n, z in enumerate((-250.0, 700.0))]
    floorroute.on_floors(tower, rooms.Floors(np.array(rows), {0: [0, 1], 1: [2]}))
    assert floorroute.part_at(tower, door) == floorroute.part_at(tower, ground[0]) == 0
    assert floorroute.part_at(tower, (*door[:2], 702.0)) == 2


# ---- a step in her path that is too high to walk up (rt_shara_28, the Test of Perception) ----

STEP_TOP = [6411.0, 2705.0, 15184.0]


def _paces(*ys, z=15112.0, to=STEP_TOP):
    s, seen = NS(), []
    for n, y in enumerate(ys):
        seen.append(climb.step_ahead(s, {"world_frame": 100 + 10 * n, "pos": [6414.0, y, z]}, to))
    return seen


def test_a_step_before_her_is_seen_when_she_is_at_its_foot():
    assert _paces(2869, 2820, 2790, 2782) == [False, False, True, True]
    assert not any(_paces(2820, 2790, 2782, to=[6411.0, 2705.0, 15140.0]))  # she walks up that
    assert not any(_paces(2820, 2790, 2782, to=[6411.0, 2705.0, 15300.0]))  # nobody jumps so high


def test_on_a_stair_she_gets_higher_with_each_pace():
    s, top = NS(), [6414.0, 2700.0, 15184.0]
    paces = [{"world_frame": 100 + n, "pos": [6414.0, 2800.0 - 2 * n, 15100.0 + 1.2 * n]}
             for n in range(0, 50, 10)]
    assert not any(climb.step_ahead(s, pace, top) for pace in paces)


@pytest.mark.parametrize("lands,jumps", [(1, 1), (2, 2), (9, 2)])
def test_she_jumps_up_the_step(monkeypatch, lands, jumps):
    s = NS(seq=1, cur=_obs(6414.0, 2782.0, 15112.0), jumps=0)

    def step(turn, kind):
        s.jumps += f"0x{P.KEY_DIK['jump']:02X}" in turn.text()
        s.cur = _obs(6411.0, 2705.0, 15184.0) if s.jumps == lands else _obs(6414.0, 2782.0, 15112.0)
        return s.cur

    s.step = step
    out = climb.onto(s, STEP_TOP)
    assert (out["outcome"], s.jumps) == ("climbed" if lands <= 2 else "no_hold", jumps)


def test_in_the_air_she_goes_on_until_she_is_down():
    """rt_life_47: 50 above a bank, the key let go. She came down on its steep side and slid back, and that
    counted as climbed (AI-719)."""
    top, forward = [0.0, 752.0, 202.0], f"key_down 0x{P.KEY_DIK['forward']:02X}"
    s = NS(seq=1, cur=_obs(0.0, 692.0, 124.0), air=False)

    def step(turn, kind):
        x, y, z = s.cur["pos"]
        if f"0x{P.KEY_DIK['jump']:02X}" in turn.text():
            y, z, s.air = 700.0, 225.0, True
        elif s.air:
            y, z = y + 2.25 * turn.frames * (forward in turn.text()), z - turn.frames
            if y >= 740.0 and z <= 202.0:
                z, s.air = 202.0, False
            elif z <= 124.0 + 1.25 * (y - 692.0):
                y, z, s.air = 692.0, 124.0, False  # down the steep side
        s.cur = _obs(x, y, z)
        return s.cur

    s.step = step
    out = climb.onto(s, top)
    assert out["outcome"] == "climbed" and not s.air
    assert s.cur["pos"][1] >= 740.0 and s.cur["pos"][2] == 202.0 and out["steps"] < 9


def test_a_point_up_there_is_not_passed_from_below():
    """She was 75 from it and 72 below, turned for the next point, and slid along the edge into the pit."""
    path = [STEP_TOP, [6229.0, 2401.0, 15184.0]]
    assert not skills.waypoint_passed([6414.0, 2779.0, 15112.0], path, interior=True)
    assert skills.waypoint_passed([6414.0, 2720.0, 15184.0], path, interior=True)


def test_step_ahead_ignores_descending_stairs():
    s = NS(seq=1)
    to = [0.0, 0.0, 100.0]
    assert not climb.step_ahead(s, _obs(0.0, -100.0, 60.0, world_frame=10), to)
    # Descending 30 units over 10 frames is stairs, not flat ground against a ledge.
    assert not climb.step_ahead(s, _obs(0.0, -60.0, 30.0, world_frame=20), to)
    # Flat approach toward the raised step still triggers.
    assert not climb.step_ahead(s, _obs(0.0, -100.0, 30.0, world_frame=30), to)
    assert climb.step_ahead(s, _obs(0.0, -60.0, 30.0, world_frame=40), to)


def test_land_does_not_turn_back_once_past_top():
    sent = []
    s = NS(seq=1, cur=_obs(145.0, 0.0, 200.0, rot=[90.0, 0.0]))

    def step(turn, kind):
        sent.append(turn)
        return s.cur

    s.step = step
    out = {"steps": 0, "frames": 0}
    climb._land(s, [100.0, 0.0, 200.0], out, origin=[0.0, 0.0, 100.0])
    assert sent and all(not turn.lines for turn in sent)


# As recorded in the Lost Catacombs, turns 4678 to 4686 and 4767 to 4775: where she was after each look, and
# whether the game said that she stands. The broken wall is a few paces deep.
UP = (
    [(486, 1450, 360.4, 0), (480, 1447, 353.6, 0), (483, 1437, 363.1, 2), (472, 1432, 367.7, 2),
     (480, 1412, 365.2, 0), (478, 1436, 371.2, 0), (499, 1475, 355.2, 0), (503, 1481, 262.0, 2)],
    [(482, 1450, 363.3, 0), (476, 1445, 357.8, 0), (483, 1437, 363.5, 0), (474, 1433, 367.4, 2),
     (481, 1413, 363.3, 2), (480, 1441, 370.3, 0), (500, 1482, 348.7, 0), (484, 1455, 262.0, 2)])


@pytest.mark.parametrize("looks,steps", [(UP[0], 3), (UP[1], 4)])
def test_she_stays_up_once_she_stands_there(looks, steps):
    """It went on for the very spot, 20 units past it each time, until she ran back over the edge."""
    left = iter(looks)
    s = NS(seq=1, cur=_obs(533.2, 1464.3, 265.6, body={"support": 2}))

    def step(turn, kind):
        x, y, z, support = next(left)
        s.cur = _obs(x, y, z, body={"support": support})
        return s.cur

    s.step = step
    out = climb.onto(s, [483.0, 1427.0, 369.0])
    assert (out["outcome"], out["steps"]) == ("climbed", steps) and s.cur["pos"][2] > 363.0


# ---- the sill of a wall opening in the Shrine of the Crusader (AI-943) ----

LIP, SILL, HALL = [-58.0, 412.0, 216.0], [182.0, 412.0, 243.0], 128.0


class Sill:
    """The hall before it. `behind`: the floors behind the lip."""

    def __init__(self, behind=(243.0,), shut=()):
        self.behind, self.shut = list(behind), shut

    def heights(self, x, y):
        return [HALL] if x < -70.0 else [216.0] if x < -57.0 else self.behind

    def clear(self, start, to):
        return not any(math.dist(to[:2], spot) < 5.0 for spot in self.shut)


def _hop_at(monkeypatch, ground, begin=(-93.0, 412.0)):
    """Where she jumps from, and for how long she presses on after it."""
    monkeypatch.setattr(footing, "_surfaces", lambda *a, **k: ground)
    monkeypatch.setattr(footing, "_reach", lambda s, to, *a: s.cur.update(pos=[*to]) or True)
    s, seen = NS(seq=1, cur=_obs(*begin, HALL)), []

    def step(turn, kind):
        keys = {line.split(" ", 1)[1]: int(line.split()[0]) for line in turn.lines}
        jump, forward = (P.KEY_DIK[k] for k in ("jump", "forward"))
        if f"key_down 0x{jump:02X}" in keys:
            seen.append((s.cur["pos"], keys[f"key_up 0x{forward:02X}"] - keys[f"key_down 0x{jump:02X}"]))
        return s.cur

    s.step = step
    assert climb.onto(s, LIP, SILL)["outcome"] == "no_hold"
    return seen


def test_what_needs_the_top_of_her_jump_is_met_at_the_top_of_it(monkeypatch):
    for start, held in _hop_at(monkeypatch, Sill()):
        assert start == [LIP[0] - climb.RUN_UP, 412.0, HALL]
        assert held >= climb._rise(SILL[2] - HALL) + climb.ONTO / climb.PACE
    turned = _hop_at(monkeypatch, Sill(shut=[(-158.0, 412.0)]))[0][0]
    assert turned[1] != 412.0 and math.dist(turned[:2], LIP[:2]) == pytest.approx(climb.RUN_UP)


@pytest.mark.parametrize("behind", [[128.0], [300.0], []])  # a rail, a wall, nothing known
def test_a_lip_with_nothing_to_step_onto_behind_it_is_the_height_itself(monkeypatch, behind):
    assert all(start[0] == -93.0 for start, _ in _hop_at(monkeypatch, Sill(behind)))


def test_who_hangs_beside_the_edge_is_not_up(monkeypatch):
    monkeypatch.setattr(footing, "_surfaces", lambda *a, **k: None)
    s = NS(seq=1, cur=_obs(-93.0, 412.0, HALL))

    def step(turn, kind):
        s.cur = _obs(-82.0, 412.0, 197.0)  # 19 under the lip and 24 off it, as in lab943_oc
        return s.cur

    s.step = step
    assert climb.onto(s, LIP, SILL)["outcome"] == "no_hold"


def test_who_falls_into_the_water_does_not_go_on_jumping(monkeypatch):
    """vanilla_new_good_031 slid off a rock into lava and jumped on in there, with the head under."""
    s, swims = _session(monkeypatch, lands=9), {"in_water": 1, "swimming": 1, "underwater": 0}
    on = s.step

    def step(turn, kind):
        s.cur = {**on(turn, kind), "body": swims}
        return s.cur

    s.step = step
    assert climb.up(s)["outcome"] == "no_hold" and len(s.jumps) == 1
    s.cur = _obs(500.0, 200.0, 588.0)
    assert climb.onto(s, [500.0, 0.0, 666.0])["outcome"] == "no_hold" and len(s.jumps) == 2
