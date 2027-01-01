"""No step over an edge that she cannot get back up (AI-703), and holes that nothing leads out of (AI-704)."""

import inspect
import math
import time
from types import SimpleNamespace

import numpy as np
import pytest

from tests.test_play_solid import _box, _quad
from vibqa.play import chores, edges, floorroute, skills, solid, strand
from vibqa.play import protocol as P
from vibqa.play.nav import cleared

CELL = "0x0004D600"
FAR_DOWN = _quad((-900, -900, -800), (900, -900, -800), (900, 900, -800), (-900, 900, -800))
WALKWAY = _box(-104, -900, 104, 900, -20, 0)  # north and south, 800 above the ground


def _floors(*faces, wide=800.0):
    return solid.Surfaces(np.array([t for f in faces for t in f], float), 0.0, 0.0, wide)


def _drop(*more, heading=90.0, reach=100.0, grid=None):
    return edges.drop(_floors(FAR_DOWN, WALKWAY, *more), [8.0, 8.0, 0.0], heading, reach, grid)


def test_an_edge_in_reach_is_seen_with_what_lies_below():
    assert _drop() == pytest.approx(800.0)
    assert _drop(heading=0.0) == 0.0  # along the walkway
    assert _drop(reach=40.0) == 0.0  # not in reach


@pytest.mark.parametrize("more, why", [
    (_box(80, -900, 104, 900, 0, 72), "a rail"),
    (_box(136, -900, 400, 900, -20, 0), "a crack"),
    (_box(104, -900, 400, 900, -90, -70), "a step down that she jumps back up"),
])
def test_what_is_no_edge(more, why):
    assert _drop(more) == 0.0, why


def test_an_edge_with_nothing_on_the_map_right_below_it():
    """rt_life_44 went after a mage over a cliff that leans over. The lava's shore began 144 units out."""
    shore = _quad((200, -900, -600), (900, -900, -600), (900, 900, -600), (200, 900, -600))
    assert edges.drop(_floors(WALKWAY, shore), [8.0, 8.0, 0.0], 90.0, 100.0) == pytest.approx(600.0)
    assert edges.drop(_floors(WALKWAY), [8.0, 8.0, 0.0], 90.0, 100.0) == 0.0  # nothing is known there
    beyond = _box(200, -900, 900, 900, -20, 0)
    assert edges.drop(_floors(WALKWAY, beyond), [8.0, 8.0, 0.0], 90.0, 100.0) == 0.0  # a hole in the map


def test_there_is_ground_where_a_path_runs():
    pts = [(8.0, 8.0, 0.0), (400.0, 8.0, 0.0)]
    grid = SimpleNamespace(pts=pts, adj=[[1], [0]], near=lambda x, y, r: [(0.0, 0), (0.0, 1)])
    assert _drop(grid=grid) == 0.0


def _session(monkeypatch, *more, fall=-800):
    down = _quad((-900, -900, fall), (900, -900, fall), (900, 900, fall), (-900, 900, fall))
    s = SimpleNamespace(new_game=True, seq=4, nav=None, _solid="read", rows=[], world=SimpleNamespace(
        worldspace=lambda cell: None, lava=lambda cell: None))
    s._append = lambda name, row: s.rows.append((name, row))
    monkeypatch.setattr(solid, "surfaces", lambda *a, **k: _floors(down, WALKWAY, *more))
    monkeypatch.setattr(edges, "WAIT", 30.0)  # a busy computer is no failure
    s.cur = {"mode": 1, "cell_id": CELL, "cflags": 1, "pos": [60.0, 8.0, 0.0], "rot": [0.0, 0.0, 0.0],
             "body": {}}
    return s


def _press(*keys, frames=6, turn=0):
    lines = [f"0 mouse_move {turn} 0"] if turn else []
    return P.TurnFile(4, frames, False, lines + [f"0 key_down 0x{P.KEY_DIK[k]:02X}" for k in keys])


def _held(turn):
    return {k for k in ("forward", "back", "left", "right") if any(
        line.endswith(f"key_down 0x{P.KEY_DIK[k]:02X}") for line in turn.lines)}


def _facing(s):
    """Set her so that east lies behind her: she walks backwards off the walkway."""
    s.cur["rot"] = [0.0, 0.0, math.radians(270.0)]
    return P.yaw_deg_of(s.cur)


def test_in_a_fight_no_key_leads_over_the_edge(monkeypatch):
    """rt_shara_49 walked backwards and to the left for 25 steps, aiming its staff, and fell 1,000 units."""
    s = _session(monkeypatch)
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turn: 270.0)
    assert _held(edges.mind(s, s.cur, _press("back"), "staff_aim")) == set()
    assert _held(edges.mind(s, s.cur, _press("back", "left"), "staff_aim")) == {"left"}  # along it
    assert _held(edges.mind(s, s.cur, _press("forward"), "duel_chase")) == {"forward"}
    assert [name for name, _ in s.rows] == ["edges.jsonl"] * 2 and s.rows[1][1]["kind"] == "staff_aim"


def test_a_walk_may_go_down_what_does_not_hurt(monkeypatch):
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turn: 90.0)
    deep, low = _session(monkeypatch), None
    assert _held(edges.mind(deep, deep.cur, _press("forward", frames=11), "walk")) == set()
    low = _session(monkeypatch, fall=-400)
    assert _held(edges.mind(low, low.cur, _press("forward", frames=11), "walk")) == {"forward"}
    assert _held(edges.mind(low, low.cur, _press("forward", frames=11), "duel_chase")) == set()


@pytest.mark.parametrize("kind, keys, more", [
    ("footing", ("forward",), {}), ("climb", ("forward",), {}), ("duel_chase", ("forward", "jump"), {}),
    ("duel_chase", ("forward",), {"mode": 2}), ("duel_chase", ("forward",), {"body": {"swimming": 1}}),
    ("duel_chase", ("forward",), {"pos": [60.0, 8.0, 300.0]}),  # in the air
])
def test_steps_that_are_left_alone(monkeypatch, kind, keys, more):
    s = _session(monkeypatch)
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turn: 90.0)
    s.cur.update(more)
    assert "forward" in _held(edges.mind(s, s.cur, _press(*keys), kind))


def test_the_blind_hop_of_a_stuck_walk_does_not_lead_over_the_edge(monkeypatch):
    """AI-789. The guard had kept her from the edge, the walk took that for being stuck, hopped and went on
    in the air, where no floor was near her feet."""
    s = _session(monkeypatch)
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turn: 90.0)
    hop = skills.unstuck_step(4, 2)
    assert {"forward", "back"} <= _held(hop)
    assert _held(edges.mind(s, s.cur, hop, "unstuck3")) == {"back"}  # away from the edge she may
    assert edges.stopped(s)
    s.seq += 1
    air = {**s.cur, "pos": [60.0, 8.0, 80.0]}
    assert _held(edges.mind(s, air, _press("forward", frames=11), "walk")) == set()
    s.seq += edges.HOP_STEPS  # a jump that was meant is no business of the guard
    assert _held(edges.mind(s, air, _press("forward", frames=11), "walk")) == {"forward"}
    s.seq += edges.STOPPED
    assert not edges.stopped(s)


def test_a_hop_on_even_ground_or_over_a_low_ledge_stays_as_it_is(monkeypatch):
    s = _session(monkeypatch, fall=-400)
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turn: 90.0)
    hop = skills.unstuck_step(4, 2)
    assert _held(edges.mind(s, s.cur, hop, "unstuck3")) == _held(hop) and not edges.stopped(s)


def test_she_does_not_stand_still_while_a_new_place_is_looked_at(monkeypatch):
    s = _session(monkeypatch)
    monkeypatch.setattr(edges, "WAIT", 0.05)
    ready = _floors(FAR_DOWN, WALKWAY)

    def slow(*a, **k):
        time.sleep(0.3)
        return ready

    monkeypatch.setattr(solid, "surfaces", slow)
    began = time.perf_counter()
    assert edges._map(s, s.cur) is None and time.perf_counter() - began < 0.25
    s._edge_looks[-1].join()
    assert edges._map(s, s.cur) is ready
    near = {**s.cur, "pos": [60.0, 250.0, 0.0]}
    assert edges._map(s, near) is ready and len(s._edge_looks) == 2  # the next look has begun
    assert edges._map(s, {**s.cur, "pos": [60.0, 2500.0, 0.0]}) is None


# --- Ways over solid things ---


def _way(floors, start, to):
    found = floors.way(start, [(to, 0.0)])
    return found and found[1]


def test_no_jump_leads_through_a_rail():
    """The rail round the pit of the Anguish Keep stands 72 high on a ring 84 above its floor."""
    pit = _box(-900, -900, 900, 900, -10, 0)
    ring = _box(-900, 200, 900, 900, 0, 84)
    assert _way(_floors(pit, ring), [8, 8, 0], [8, 600, 84])
    assert _way(_floors(pit, ring, _box(-900, 200, 900, 232, 84, 156)), [8, 8, 0], [8, 600, 84]) is None


def test_nobody_lets_herself_down_onto_a_rail_beside_a_hole():
    """rt_shara_51 did, from 470 above, and was in the pit."""
    top, deep = _box(-900, -900, 900, 0, 460, 470), _quad(
        (-900, -900, -300), (900, -900, -300), (900, 900, -300), (-900, 900, -300))
    rail = _box(-900, 16, 900, 64, -300, 0)
    assert not [row for row in _floors(top, deep, rail)._drops(
        *_floors(top, deep, rail).column(8, -8), 470.0, 500.0) if row[2] == 0.0]
    wide = _floors(top, deep, _box(-900, 16, 900, 300, -300, 0))
    assert [row for row in wide._drops(*wide.column(8, -8), 470.0, 500.0) if row[2] == 0.0]


# --- Holes ---


def _hole(monkeypatch, high, doors=(), pts=()):
    floor = _box(-300, -300, 300, 300, -10, 0)
    walls = [_box(-332, -332, 332, -300, -10, high), _box(-332, 300, 332, 332, -10, high),
             _box(-332, -300, -300, 300, -10, high),
             _box(300, -300, 332, 300, -10, high)]
    land = _quad((-1500, -1500, 84), (1500, -1500, 84), (1500, -332, 84), (-1500, -332, 84))
    world = SimpleNamespace(water=lambda cell: None, _by_ref={})
    s = SimpleNamespace(new_game=True, _solid="read", world=world,
                        nav=SimpleNamespace(pts=list(pts), adj=[[] for _ in pts], near=lambda x, y, r: [
                            (0.0, i) for i in range(len(pts))]))
    monkeypatch.setattr(solid, "surfaces", lambda *a, **k: _floors(floor, *walls, land, wide=1200.0))
    monkeypatch.setattr(floorroute, "_doors_by_cell", lambda world: {
        P.parse_hex_id(CELL): [SimpleNamespace(pos=p) for p in doors]})
    s.cur = {"mode": 1, "cell_id": CELL, "cflags": 1, "pos": [8.0, 8.0, 0.0], "body": {}}
    return s


def test_a_pit_with_a_high_rim_is_closed(monkeypatch):
    s = _hole(monkeypatch, 156)
    assert strand.closed(s, s.cur)
    assert not strand.closed(s, {**s.cur, "cflags": 0})  # outdoors she gets up slopes the map calls walls
    low = _hole(monkeypatch, 84)
    assert not strand.closed(low, low.cur)
    with_door = _hole(monkeypatch, 156, doors=[(8.0, 330.0, 0.0)])
    assert not strand.closed(with_door, with_door.cur)
    with_path = _hole(monkeypatch, 156, pts=[(100.0, 100.0, 0.0)])
    assert not strand.closed(with_path, with_path.cur)


def test_two_failed_walks_in_a_closed_pit_end_the_session(monkeypatch):
    s = _hole(monkeypatch, 156, pts=[(5000.0, 0.0, 0.0)])
    k = strand.Stranded()
    k.see(s, {"turn": 7, "actor": "harness", "after": {**s.cur, "pos": [4990.0, 0.0, 0.0]}})
    for turn in (8, 9):
        assert not k.lost
        k.see(s, {"turn": turn, "actor": "model", "result": {"stop_reason": "stuck"}, "after": s.cur})
    assert k.lost and k.told() == {"since": 7, "walks": 2, "closed": True}


def test_footing_and_edges_share_what_is_placed():
    assert cleared.standing(SimpleNamespace(_solid="read")) == "read"


def test_there_is_no_floor_under_the_land():
    """rt_life_48 stood on a rock 100 above a bear. The rock's faces deep in the ground passed for a floor 250
    below her (AI-723)."""
    n = 2 * math.ceil(800 / solid.GRAIN)
    land = np.zeros((n, n)), np.zeros((n, n))
    rock = _box(-104, -900, 104, 900, -300, 100)
    foot = _box(104, -900, 180, 900, -300, -250)
    floors = solid.Surfaces(np.array(rock + foot, float), 0.0, 0.0, 800.0, land)
    assert floors.heights(140.0, 8.0) == [0.0] and floors.heights(8.0, 8.0) == [100.0]
    assert edges.drop(floors, [8.0, 8.0, 100.0], 90.0, 100.0) == pytest.approx(100.0)


@pytest.mark.parametrize("stairs, key, goes", [(True, "forward", True), (False, "forward", False),
                                               (True, "back", False)])
def test_in_a_fight_she_goes_down_where_a_way_leads_back_up(monkeypatch, stairs, key, goes):
    """rt_life_48 stood on its rock for 80 seconds, a step short of the bear, and both held their guard."""
    steps = [_box(104, 200 + 40 * k, 300, 240 + 40 * k, -200, -200 + 28 * k) for k in range(8)]
    s = _session(monkeypatch, *(steps if stairs else ()), fall=-200)
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turn: 90.0 if key == "forward" else 270.0)
    assert _held(edges.mind(s, s.cur, _press(key), "duel_close_in")) == ({key} if goes else set())


@pytest.mark.parametrize("wide, wall, goes", [(600, None, True), (200, None, False), (200, 216, True)])
def test_in_a_fight_she_does_not_fly_over_the_ledge_that_leads_back(monkeypatch, wide, wall, goes):
    """Mograsha ran after a mage. A ledge lay 100 units below, with a way back up, and she flew over it."""
    ledge = [_box(104, -300, wide, 400, -200, -100),
             *(_box(104, 200 + 40 * k, 180, 240 + 40 * k, -200, -72 + 28 * k) for k in range(3))]
    s = _session(monkeypatch, *ledge, *([_box(wall, -900, wall + 40, 900, -800, 100)] if wall else ()))
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turn: 90.0)
    assert _held(edges.mind(s, s.cur, _press("forward"), "charge")) == ({"forward"} if goes else set())


def test_who_is_held_at_an_edge_does_not_hop_over_it(monkeypatch):
    """The run at a shooter hopped wherever it got stuck, and nothing guards a jump."""
    s = SimpleNamespace(seq=0, kinds=[], cur={
        "mode": 1, "hp": 100.0, "pos": [0.0, 0.0, 0.0], "rot": [0.0, 0.0, 0.0], "cell_id": CELL})

    def step(turn, kind):
        s.seq += 1
        s._edge_stop = s.seq
        s.kinds.append(any(line.endswith(f"0x{edges.JUMP:02X}") for line in turn.lines))
        return {"frames_run": 10}

    s.step = step
    monkeypatch.setattr(skills, "_find", lambda obs, ref: {
        "dead": False, "dist": 900.0, "pos": [0.0, 900.0, 0.0], "ref": ref})
    monkeypatch.setattr(skills, "nav_for", lambda session, obs: None)
    out = chores.charge(s, "FF002E9D")
    assert out["outcome"] == "stuck" and out["hint"] == edges.HINT and not any(s.kinds)


def test_in_a_fight_she_does_not_run_beside_an_edge(monkeypatch):
    """fall_lab_3 ran along a platform's rim with a blow in the air, slid over it and fell 2,000 units."""
    s = _session(monkeypatch)
    floors = solid.surfaces()
    s.cur["pos"][0] = next(x for x in range(200, 0, -2) if floors.heights(x, 8.0)[-1:] == [0.0])
    for kind, turn, left in (("duel_swing_follow", 0.0, set()), ("walk", 0.0, {"forward"}),
                             ("duel_swing_follow", 270.0, {"forward"})):
        monkeypatch.setattr(edges.lava, "facing", lambda obs, step, turn=turn: turn)
        assert _held(edges.mind(s, s.cur, _press("forward"), kind)) == left, (kind, turn)


def test_the_look_goes_deep_enough(monkeypatch):
    s, seen = _session(monkeypatch), []
    make = solid.surfaces
    monkeypatch.setattr(solid, "surfaces", lambda *a, **k: seen.append(k) or make(*a, **k))
    edges.mind(s, s.cur, _press("forward"), "duel_chase")
    assert seen[0]["deep"] >= 8000


def test_what_can_move_has_a_floor_until_it_does(monkeypatch):
    """fall_lab_4 was kept a hundred times from a balcony that comes down only at the end of the tower."""
    asked = {}
    monkeypatch.setattr(solid.nif, "of",
                        lambda folder, model, rest=False: asked.setdefault("rest", rest) and None)
    monkeypatch.setattr(solid, "_filed", lambda key: {(7, solid.NO, solid.NO): (0, 1)})
    placed = solid.Placed(["balcony.nif"], np.zeros((1, 3)), np.zeros(1, int), np.zeros((1, 7)), None)
    solid.surfaces(placed, None, None, 7, [0.0, 0.0, 0.0], 100.0, rest=True)
    assert asked == {"rest": True}
    assert "rest=True" in inspect.getsource(edges._map)


@pytest.mark.parametrize("east, kind, keys, held", [
    (150.0, "duel_swing_follow", {"back"}, set()),  # farther down the rock
    (150.0, "duel_swing_follow", {"forward"}, {"forward"}),  # up to the walkway again
    (150.0, "walk", {"back"}, {"back"}),  # it follows a path
    (600.0, "duel_swing_follow", {"back"}, {"back"}),  # far from every floor: she is in the air
])
def test_from_the_side_of_a_rock_only_the_way_back_is_free(monkeypatch, east, kind, keys, held):
    """The shoulder of the rock in the Forbidden Grotto is too steep to be a floor on the map. Veyra stood on
    it, every key was free, and 200 units farther down she fell into the lava, twice (AI-894)."""
    s = _session(monkeypatch)
    s.cur["pos"] = [east, 8.0, -40.0]
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turn: 270.0)
    assert _held(edges.mind(s, s.cur, _press(*keys), kind)) == held


@pytest.mark.parametrize("east, high, kind, keys, held", [
    (60.0, 0.0, "duel_casting", {"back"}, set()),  # from the walkway onto the side of the mountain
    (500.0, -800.0, "duel_casting", {"back"}, set()),  # on it, and farther down
    (500.0, -800.0, "duel_casting", {"forward"}, {"forward"}),  # up again
    (500.0, -800.0, "walk", {"back"}, {"back"}),  # it follows a path
    (500.0, -600.0, "duel_casting", {"back"}, {"back"}),  # in the air over it
])
def test_the_side_of_a_mountain_is_an_edge(monkeypatch, east, high, kind, keys, held):
    """Veyra ran after a foe down a side too steep to be a floor, with none within reach of the look: nothing
    was known, every key was free, and it ended 1,300 units farther down (batch1_neutral_205, AI-1115)."""
    side = _quad((100, -900, 0), (900, -900, -1600), (900, 900, -1600), (100, 900, 0))
    s = _session(monkeypatch)
    monkeypatch.setattr(solid, "surfaces", lambda *a, **k: _floors(WALKWAY, side))
    s.cur["pos"] = [east, 8.0, high]
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turn: 270.0)
    assert _held(edges.mind(s, s.cur, _press(*keys), kind)) == held


@pytest.mark.parametrize("top, held", [(None, {"forward"}), (-300.0, set()), (-900.0, {"forward"})])
def test_no_fall_into_lava_is_a_short_one(monkeypatch, top, held):
    s = _session(monkeypatch, fall=-400)
    s.world.lava = lambda cell: top
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turn: 90.0)
    assert _held(edges.mind(s, s.cur, _press("forward", frames=11), "walk")) == held


@pytest.mark.parametrize("east, looks, turn, gone", [
    (60.0, 90.0, 0, {"forward"}), (60.0, 0.0, 0, {"right"}), (60.0, 270.0, 0, {"back"}),
    (60.0, 0.0, 90, {"forward"}),  # once she has turned
    (-20.0, 90.0, 0, set()),  # in the middle
])
def test_a_fight_knows_which_ways_lead_over_the_edge(monkeypatch, east, looks, turn, gone):
    """The duel guessed them from the paths: of 342 real edges it saw 42, and nearly all of its own were level
    ground (AI-1115)."""
    s = _session(monkeypatch)
    s.cur["pos"] = [east, 8.0, 0.0]
    monkeypatch.setattr(edges.lava, "facing", lambda obs, turned: looks + (turn if turned.lines else 0.0))
    assert edges.shut(s, s.cur, _press(turn=turn)) == gone
    for key in ("forward", "right", "back", "left"):  # and the step itself is judged alike
        held = _held(edges.mind(s, s.cur, _press(key, turn=turn), "duel_chase"))
        assert held == ({key} - gone), key


def test_where_nothing_is_known_no_way_is_shut(monkeypatch):
    s = _session(monkeypatch)
    s.cur["body"] = {"swimming": 1}
    assert edges.shut(s, s.cur, _press()) == frozenset()


def test_who_pressed_to_most_sides_for_a_minute_and_stays_on_the_spot_is_wedged():
    """Brienne was pushed into a pocket of rubble and pressed every key there for eight minutes. Of 17 others
    who had not moved for a while 12 got away by themselves, the last one after 43 seconds (AI-1185)."""
    keys = [("0x11",), ("0x11", "0x20"), ("0x20",), ("0x1F", "0x20"), ("0x1F",)]

    def steps(held, n, ways, pos=(0.0, 0.0, 0.0), **more):
        for i in range(n):
            held._press({
                "turn": 100 + i, "before": {"yaw": 0.0},
                "compiled": "turn 1\nframes 60\ncarry " + " ".join(keys[i % ways]),
                "after": {"pos": list(pos), "cell_id": "0x1", "mode": 1, "frames_run": 60, **more}},
                "0x1", list(pos))

    k = strand.Stranded()
    steps(k, 62, 4)
    assert not k.lost  # a wall before her is none
    k = strand.Stranded()
    steps(k, 50, 5)
    assert not k.lost
    steps(k, 12, 5)
    assert k.lost and k.told() == {"since": 100, "walks": 0, "wedged": True}
    steps(k, 1, 5, pos=(40.0, 0.0, 0.0))
    assert not k.lost and k.told() is None
