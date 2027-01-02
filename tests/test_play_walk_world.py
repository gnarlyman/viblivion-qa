"""Whole trips in a little world (AI-368). Each ended wrongly once a trip had become one long walk."""

import math

import pytest

from tests.walk_world import World, at, door, network
from vibqa.play import protocol as P
from vibqa.play import skills, vision
from vibqa.play.nav import near
from vibqa.play.nav.walker import Walker

CHEST = "00000001"
BOTH = pytest.mark.parametrize("walker", ["go_to", "travel"])


def _row(ref, spot, ft=23, **more):
    return dict(ref=ref, ft=ft, pos=at(*spot), **more)


def _go(world, walker, spot):
    return skills.travel(world, at(*spot)) if walker == "travel" else skills.go_to(world, CHEST)


def _line(a, b, n):
    return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]


def _dead_end(length, doors=()):
    """A corridor with a locked door at its end. The goal lies behind it, and the way there leads back out and
    round by another corridor 1,500 aside."""
    goal, far, n = (0, length + 600), (1500, length + 600), (length + 600) // 300
    grid = network(_line((0, 0), goal, n), _line((0, 0), (1500, 0), 5), _line((1500, 0), far, n),
                   _line(far, goal, 5))
    walls = [((-60, 150), (-60, length + 450)), ((60, 150), (60, length + 450))]
    locked = door("000000D5", (-60, length), (60, length), locked=True)
    return World(walls=walls, grid=grid, refs=[_row(CHEST, goal)], doors=[locked, *doors]), goal


@BOTH
@pytest.mark.parametrize("length", [2100, 4800])
def test_she_walks_back_out_of_a_dead_end_in_the_same_trip(walker, length):
    # The way back is ground she has seen. After 8 seconds of it the trip ended, and the next ran in again.
    world, goal = _dead_end(length)
    out = _go(world, walker, goal)
    assert out["outcome"] == "arrived", out


@BOTH
def test_a_door_that_fell_shut_behind_her_is_opened_again(walker):
    world, goal = _dead_end(1500, doors=[door("000000E6", (-60, 450), (60, 450), falls_shut=150)])
    out = _go(world, walker, goal)
    assert out["outcome"] == "arrived" and world.doors["000000E6"]["uses"] == 2, out


@BOTH
@pytest.mark.parametrize("height,opens", [(300.0, True), (0.0, False)])
def test_only_an_enemy_that_counts_keeps_a_door_shut(walker, height, opens):
    foe = dict(ref="FF00186E", base="0x0003E9CB", ft=36, pos=at(0, 800, height), dead=0, hostile=1, hp=50.0,
               los=0, can_reach=1, after="0x00000014")
    world = World(walls=[((-60, 0), (-60, 1800)), ((60, 0), (60, 1800))], refs=[_row(CHEST, (0, 2100)), foe],
                  grid=network(_line((0, 0), (0, 2100), 7)), doors=[door("000000E6", (-60, 600), (60, 600))])
    out = _go(world, walker, (0, 2100))
    assert (out["outcome"] == "arrived") == opens and bool(world.doors["000000E6"].get("uses")) == opens, out


@BOTH
def test_a_plant_that_comes_into_sight_on_the_way_is_gone_round(walker):
    # Traps are looked for 2,200 units about. This one stands 4,500 on, with a way round it 450 aside.
    flower = next(n for n, t in P.FORM_TYPES.items() if t == "FLOR")
    plant = _row("00000009", (0, 4500), flower, base="0x000000A1")
    grid = network(_line((0, 0), (0, 7500), 25),
                   [(0, 3900), (450, 4200), (450, 4500), (450, 4800), (0, 5100)])
    world = World(grid=grid, refs=[plant, _row(CHEST, (0, 7500))], traps={"00000009": dict(
        name="Harrada Root", type="FLOR", base="000000A1", effect="impact", proximity_check=250)})
    near = []
    world.each = lambda w: near.append(math.dist(w.pos, plant["pos"]))
    assert _go(world, walker, (0, 7500))["outcome"] == "arrived" and min(near) > 300


@BOTH
def test_rocks_in_open_country_do_not_use_up_her_remedies(walker):
    rocks = [((-50, 900 + 1200 * i), (150, 900 + 1200 * i)) for i in range(8)]
    world = World(walls=rocks, refs=[_row(CHEST, (0, 10700))], interior=False)
    assert _go(world, walker, (0, 10700))["outcome"] == "arrived"


@BOTH
def test_too_much_to_carry_is_not_a_blocked_way(walker):
    """life_01_035 picked herbs until it could not move, and was refused the walk as blocked (AI-451)."""
    world = World(walls=[((-3000, 900), (3000, 900))], refs=[_row(CHEST, (0, 1200))],
                  grid=network(_line((0, 0), (0, 1200), 4)))
    world.load = {"carry_weight": 260.05, "carry_capacity": 260.0}
    out = _go(world, walker, (0, 1200))
    assert out["outcome"] == "over_encumbered" and "over-encumbered by" in out["hint"], out
    assert not world.stuck_targets and not getattr(world, "failed_walk", None)


@BOTH
def test_a_locked_door_far_back_is_not_why_she_is_stuck(walker):
    # A street turns before a locked house and ends 6,000 units on at a fence. There she tries each remedy,
    # the jump too. Her own steps to the side used to give them back, and she went to and fro for two minutes.
    grid = network(_line((0, 0), (0, 600), 2), _line((0, 600), (6600, 600), 22))
    world = World(walls=[((6100, -3000), (6100, 4000))], grid=grid, interior=False,
                  refs=[_row(CHEST, (6600, 600))],
                  doors=[door("000000D5", (-60, 632), (60, 632), locked=True)])
    out = _go(world, walker, (6600, 600))
    assert out["outcome"] == "stuck" and "blocked_by" not in out and out["frames"] < 2400


@pytest.mark.parametrize("way,ends", [
    (_line((0, 0), (600, 0), 4) + _line((600, 0), (600, 900), 6) + _line((600, 900), (0, 900), 4), "arrived"),
    (_line((0, 0), (0, 900), 6), "locked_door")])
def test_a_locked_door_before_her_ends_a_walk_only_if_the_way_leads_through_it(way, ends):
    # life_01_012 stood before a guest's room in the Grey Mare. The innkeeper was right behind the door as the
    # crow flies, a floor below. Two walks to him ended without a step.
    world = World(walls=[((-400, 120), (-60, 120)), ((60, 120), (400, 120))], refs=[_row(CHEST, (0, 900))],
                  grid=network(way), doors=[door("000000D5", (-60, 120), (60, 120), locked=True)])
    out = skills.go_to(world, CHEST)
    assert out["outcome"] == ends, out


def test_someone_who_strolled_a_little_and_stands_still_is_no_runner():
    # In the next room, 1,500 round by the side. He takes a few steps in his first seconds.
    man = _row("00000042", (0, 900), 35, dead=0, hostile=0)
    way = _line((0, 0), (1500, 0), 5) + [(1500, 450)] + _line((1500, 900), (0, 900), 5)
    world = World(grid=network(way), refs=[man], walls=[
        ((-300, 450), (1400, 450)), ((-300, -200), (1700, -200)), ((1700, -200), (1700, 1200)),
        ((-300, 1200), (1700, 1200)), ((-300, -200), (-300, 1200))])

    def stroll(w):
        man["pos"] = at(-min(200.0, (w.frame - 1000) * 1.6), 900)

    world.each = stroll
    assert skills.go_to(world, "00000042")["outcome"] == "arrived"


GATE = "000000E6"


def _gate(**more):
    """A Kvatch gate across a corridor: its reference lies 213 to the side of the way through and 248 up."""
    gate = door(GATE, (-60, 600), (60, 600), pos=at(-213, 600, 248), **more)
    world = World(walls=[((-60, 0), (-60, 1200)), ((60, 0), (60, 1200))], refs=[_row(CHEST, (0, 1100))],
                  grid=network(_line((0, 0), (0, 1100), 6)), doors=[gate])
    return world, world.doors[GATE]


@pytest.mark.parametrize("opens_on_the_way", [False, True])
def test_an_open_door_is_reached_in_its_doorway_and_left_open(opens_on_the_way):
    # shara_kv_tr3 opened a gate, asked to go to it, and searched for it with the crosshair for 1,400 frames.
    world, gate = _gate()
    if opens_on_the_way:
        world.each = lambda w: gate.update(state=1) if w.pos[1] > at(0, 300)[1] else None
    else:
        gate["state"] = 1
        world.cur = world.obs(0)
    out = skills.go_to(world, GATE)
    assert out["outcome"] == "arrived" and out["frames"] < 200 and out["dist"] <= 120, out
    assert math.dist(world.pos[:2], at(0, 600)[:2]) <= 120 and gate["state"] == 1 and not gate.get("uses")
    assert "Activating it would shut it" in out["next"] and "activate it now" not in out["next"]


def test_a_door_once_opened_says_what_it_had_barred():
    world, gate = _gate(locked=True)
    assert skills.go_to(world, CHEST)["outcome"] == "locked_door"
    assert CHEST not in (skills.swing_note(world, GATE) or "")
    gate.update(state=1, locked=False)
    world.cur = world.obs(0)
    assert f"barred your way to {CHEST}" in skills.swing_note(world, GATE)
    assert skills.go_to(world, CHEST)["outcome"] == "arrived"
    assert CHEST not in skills.swing_note(world, GATE)


def test_the_driver_sees_where_an_open_door_lets_her_through():
    world, gate = _gate()
    world.area_history = []
    shut = dict(type="DOOR", ref=GATE, dist=640, dz=248, bearing_deg=-20.0)
    vision.orient(world, {"nearby": [shut]})
    gate["state"] = 1
    world.cur = world.obs(0)
    way = dict(type="DOOR", ref=GATE, dist=640, dz=248, bearing_deg=-20.0)
    vision.orient(world, {"nearby": [way]})
    assert (shut["dist"], shut["dz"]) == (640, 248) and (way["dist"], way["dz"]) == (600, 0)
    assert abs(way["bearing_deg"]) < 1 and "approach_dz" not in way


def test_the_open_leaf_under_the_crosshair_starts_no_search(monkeypatch):
    world, gate = _gate()
    del gate["pos"]  # a house door: its reference is the hinge, close enough to aim at
    gate["state"] = 1
    world.pos = at(0, 560)
    world.cur = world.obs(0)
    world.cur["target"] = dict(ref="0x" + GATE, form_type=24)  # for one moment, then gone
    monkeypatch.setattr(skills, "_aim", lambda *a, **k: {"outcome": "searched"})
    out = skills.go_to(world, GATE)
    assert out["outcome"] == "arrived", out


@BOTH
def test_a_wait_on_purpose_is_not_getting_nowhere(walker, monkeypatch):
    # shara_kv_tr5 and tr6 let a patrol pass for ten seconds. The trip called it a timeout after eight.
    world = World(refs=[_row(CHEST, (0, 1500))], grid=network(_line((0, 0), (0, 1500), 5)))
    waits = iter([None] * 10 + [(15, "wait_contact")] * 40)
    monkeypatch.setattr(skills.engagement, "enabled", lambda s: True)
    monkeypatch.setattr(skills, "_travel_pause", lambda s, obs: next(waits, None))
    out = _go(world, walker, (0, 1500))
    assert out["outcome"] == "arrived" and out["frames"] > 600 and next(waits, None) is None, out


@BOTH
def test_someone_who_speaks_up_on_the_last_frame_of_a_step_ends_the_walk(walker):
    # shara_after_003: the step was "completed" with the conversation open. She turned for two minutes.
    world = World(refs=[_row(CHEST, (0, 2100))], grid=network(_line((0, 0), (0, 2100), 7)))
    walk, asked = world.step, []

    def step(tf, kind):
        asked.append(kind)
        if len(asked) < 6:
            return walk(tf, kind)
        world.cur = {**world.cur, "mode": 2, "top_menu": 1009, "stop_reason": "completed", "frames_run": 10}
        return world.cur

    world.step = step
    out = _go(world, walker, (0, 2100))
    assert out["outcome"] == "menu_opened" and len(asked) == 6, out


@pytest.mark.parametrize("past", [False, True])
def test_the_map_is_looked_at_again_once_she_is_away_from_the_fight(past):
    # The game refuses it while an enemy is after her. shara_after_006 then walked the whole 88,000 units.
    from vibqa.play import trip

    foe = dict(ref="FF00186E", base="0x0003E9CB", ft=36, pos=at(0, 5000, 0.0), dead=0, hostile=0, hp=50.0,
               hostile_game=1, away="after_someone_else")
    # While that enemy is still at it the answer is no at any distance (AI-409), so she looks once it gave up.
    for gives_up, least in ((0, trip.AWAY), (7000, 7000)):
        world = World(refs=[foe] if gives_up else [], grid=network(_line((0, 0), (0, 9000), 30)))
        world._map_refused_at = list(world.cur["pos"]), trip.AWAY
        walk = world.step

        def step(tf, kind, world=world, walk=walk, gives_up=gives_up):
            if math.dist(world.cur["pos"][:2], at(0, 0)[:2]) >= gives_up:
                world.refs.clear()
            return walk(tf, kind)

        world.step = step
        out = trip.errand(world, lambda world=world: _go(world, "travel", (0, 9000)), past_enemies=past)
        gone = math.dist(world.cur["pos"][:2], at(0, 0)[:2])
        assert out["outcome"] == trip.MAP_AGAIN and least <= gone < least + 300, out
    world = World(grid=network(_line((0, 0), (0, 9000), 30)))
    assert _go(world, "travel", (0, 9000))["outcome"] == "arrived"


@BOTH
def test_a_waypoint_she_needs_is_reached_from_another_side(walker):
    # Arvena Thelas' house: the open door stands across the link from the east, and the stairs lie behind it.
    behind, stairs = (-326, 8), (-316, 144)
    grid = network([(-161, -83), (-218, -9), behind, stairs, (188, 156)], [(-161, -83), (-260, -172), behind])
    walls = [((-262, -38), (-262, 60)), ((-262, 60), (100, 60)), ((-380, -250), (-380, 220)),
             ((-380, 220), (300, 220)), ((-380, -250), (0, -250)), ((0, -250), (0, 60))]
    world = World(walls=walls, grid=grid, refs=[_row(CHEST, (188, 156))])
    world.pos = at(-83, -73)
    world.cur = world.obs(0)
    out = _go(world, walker, (188, 156))
    assert out["outcome"] == "arrived" and not out.get("unstuck"), out


def test_a_roof_over_the_door_is_not_the_way_to_it():
    # Fort Wariel: the roof is 37 from the door across the ground, and 287 above it. The ramp lies nearer.
    ground = [(0, 0, 0), (0, 300, 0), (0, 600, 0), (300, 900, 0), (600, 900, 0), (600, 700, 0)]
    grid = network(ground, [(0, 300, 0), (300, 300, 140), (600, 480, 290)])
    grid.z_tol = None  # outdoors
    way = grid.route(at(0, 0), at(600, 520), off_factor=near.OFF_GRID_LAND)
    assert {p[2] for p in way} == {0.0} and way[-2] == at(600, 700)


@pytest.mark.parametrize("blocked", [False, True])
def test_a_sack_behind_a_shelf_is_reached_by_walking_round_it(blocked):
    # life_01_015 looked again from the same spot. With the way blocked before, it did not even try.
    grid = network([(0, 0), (0, 200), (0, 400), (0, 600)], [(0, 400), (250, 400)],
                   [(0, 0), (250, 0), (250, 400), (250, 600), (250, 800), (0, 800)])
    shelf, someone = ((-70, 650), (70, 650)), ((-60, 300), (60, 300))
    w = World(walls=[shelf, *([someone] if blocked else [])], grid=grid,
              refs=[dict(ref="00000B01", ft=23, pos=at(0, 720))])
    assert skills.go_to(w, "00000B01")["outcome"] == "arrived"
    assert w.pos[1] > at(0, 720)[1]


def test_a_painting_behind_crates_is_looked_at_from_the_other_side():
    # onward_try_036: crates held her off before the spot she looks from, and that look was the last (AI-434).
    grid = network([(0, 0), (0, 240), (0, 480)], [(0, 240), (270, 240), (270, 870), (0, 870)])
    w = World(walls=[((-300, 540), (210, 540))], grid=grid,
              refs=[dict(ref="00000B01", ft=18, pos=at(0, 690))])
    assert skills.go_to(w, "00000B01")["outcome"] == "arrived"
    assert w.pos[1] > at(0, 540)[1]


def test_a_block_above_the_eye_is_looked_at_from_where_no_pillar_hides_it():
    """A Push Block in Nornal is 113 above the floor, so the path point nearest to it was the spot to press it
    from. A pillar hid the block from there and from the way there, and that one look was the last."""
    grid = network([(114, 327), (115, 199), (107, 39), (105, -125), (110, -275)])
    w = World(walls=[((20, 5), (40, 90))], grid=grid, refs=[dict(ref="00053283", ft=18, pos=at(0, 0, 113.5))])
    w.pos = at(114, 327)
    w.cur = w.obs(0)
    assert skills.interaction_approach(w, "00053283", "ACTI", at(0, 0, 113.5)) == at(107, 39)
    assert skills.go_to(w, "00053283")["outcome"] == "arrived"
    assert w.pos[1] < at(0, 0)[1]


@pytest.mark.parametrize("low", [True, False])
def test_a_rim_before_a_thing_out_of_reach_is_stepped_over(low):
    """batch1_neutral_025 stood 207 from the Sigil Stone, before a low rim, and looked at it four times over
    (AI-786). What cannot be got over ends the walk all the same."""
    w = World(walls=[((-900, 515), (900, 515))], grid=network([(0, 0), (0, 240), (0, 470)]),
              refs=[dict(ref="00032D44", ft=18, pos=at(0, 690), rad=99.1)])
    w.jump = lambda: w.walls.clear() if low else None
    w.world._by_ref = {}
    out = skills.go_to(w, "00032D44")
    assert (out["outcome"] == "arrived") is low and out["frames"] < 3600, out
    assert (w.pos[1] > at(0, 515)[1]) is low


@pytest.mark.parametrize("far", [88, 0])
def test_a_door_in_the_floor_is_looked_at_from_right_beside_it(far):
    """The trap door of the Northwest Watch hides in the stones from 88 units, and under her feet."""
    hatch = dict(ref="000511D9", ft=24, pos=at(0, 88), mid=at(0, 88), rad=51.1, open_state=3)
    w = World(grid=network([(0, 0), (0, 88), (0, 250)]), refs=[hatch])
    w.pos, w.walks, whole = at(0, 88 - far), 2.0, w.target
    w.target = lambda: whole() if 45 <= math.dist(w.pos, hatch["mid"]) <= 70 else None
    w.cur = w.obs(0)
    out = skills.go_to(w, "000511D9")
    assert out["outcome"] == "arrived" and out["frames"] < 1200, out


def _raynils_room():
    """Olav's Tap and Tack, upstairs: Raynil's room, the hall, and the room beside his past the wall."""
    grid = network([(504, 355), (506, 234), (563, 137), (548, 40)], [(504, 355), (415, 357), (307, 357)],
                   [(307, 357), (303, 250), (284, 138)])
    wall, front = ((400, 20), (400, 300)), ((454, 184), (454, 256))
    ends = [((400, y), (454, y)) for y in (184, 256)]
    # The edge of the journal that shows at the south end of the drawers.
    journal = dict(ref="00038448", ft=21, pos=at(416, 180), rad=16)
    w = World(walls=[wall, front, *ends], grid=grid, refs=[journal])
    w.pos = at(479, 250)
    w.cur = w.obs(0)
    return w


def test_she_looks_behind_the_drawers_from_their_end():
    w = _raynils_room()
    out = skills.go_to(w, "00038448")
    assert out["outcome"] == "arrived", out
    assert w.pos[0] > at(454, 0)[0] and w.pos[1] < at(0, 184)[1]


def test_a_thing_with_one_edge_showing_is_combed_for():
    w = _raynils_room()
    w.pos = at(515, 153)
    whole = w.target

    def edge():
        hit = whole()
        off = P.bearing_deg(w.pos, math.degrees(w.yaw), w.refs[0]["pos"])
        return hit if hit and 3.0 < off < 5.5 else None

    w.target = edge
    w.cur = w.obs(0)
    out = skills._aim(w, "00038448", w.cur, 0, 0, lambda outcome, **kw: outcome, hidden=True)
    assert out == "arrived"


def _plank_wall():
    """Undertow Cavern: a wall runs across three links of the node she stands at, and the open way is past
    its end. `far` is behind it."""
    far = [(-200, 300), (0, 300), (200, 300)]
    lines = [[(0, 0), spot, (0, 900)] for spot in far]
    grid = network(*lines, far, [(0, 0), (500, 0), (500, 300), (200, 300)])
    return World(walls=[((-600, 120), (420, 120))], refs=[_row(CHEST, (0, 900))], grid=grid), grid


@BOTH
def test_a_wall_across_links_is_gone_round_and_remembered(walker):
    """onward_try_023 left the nodes behind a plank wall out of her plans one by one, and with them the way
    past its end. Twenty decisions later she was still there (AI-408)."""
    world, grid = _plank_wall()
    out = _go(world, walker, (0, 900))
    assert out["outcome"] == "arrived" and out.get("unstuck", 0) == 0, out
    spent = world.frame
    world.pos = at(0, 0)
    world.failed_walk, world.cur = None, world.obs(0)
    assert _go(world, walker, (0, 900))["outcome"] == "arrived"
    assert world.frame - spent < spent - 1000  # the second time she goes round at once


def test_a_link_costs_more_each_time_she_is_stopped_on_it():
    _, grid = _plank_wall()
    here, there = at(0, 0), at(0, 300)
    assert grid.block(here, there) and list(grid.risk.values()) == [600.0, 600.0]
    assert grid.block(at(30, 20), there) and set(grid.risk.values()) == {4000.0}  # from beside the node
    assert not grid.block(here, there) and not grid.block(here, at(500, 300))  # full price; no such link


@pytest.mark.parametrize("round_it", [True, False])
def test_over_land_any_way_round_comes_before_a_rock_she_was_stopped_on_twice(round_it):
    """Veyrala climbed to the same rock below Boethia's Shrine again and again. Each time she went down for
    the way round, and from the bottom the rock was the shorter way."""
    foot, rock, top, shrine = (0, 0), (0, 3000), (0, 3300), (0, 12000)
    way = [foot, (9000, 0), (9000, 3300), top] if round_it else [foot, (9000, 0)]
    grid = network([foot, rock, top, shrine], way)
    grid.z_tol = None
    path = lambda: [p[:2] for p in grid.route(at(*foot), at(*shrine), off_factor=6.0)]  # noqa: E731
    over = list(at(*rock)[:2])
    assert over in path()
    for price in (600.0, 40000.0 if round_it else 4000.0):
        assert grid.block(at(*rock), at(*top)) and set(grid.risk.values()) == {price}
    assert (over in path()) is not round_it
    grid.try_again()
    assert over in path() and not grid.risk


def test_somebody_in_the_way_does_not_bar_a_link():
    world, grid = _plank_wall()
    world.refs.append(_row("000000F1", (0, 60), 35, dead=0, hostile=0))
    world.cur = world.obs(0)
    w = Walker(world, grid, None)
    w.points, w.left_from = [at(0, 300)], at(0, 0)
    assert w._bar(world.cur, at(0, 900)) == "unknown"
    assert not grid.risk


@BOTH
@pytest.mark.parametrize("follows, ends", [(1, "arrived"), (None, "stuck")])
def test_who_follows_her_is_drawn_out_of_the_only_way(walker, follows, ends):
    """Four Everscamps filled a flooded passage of Nornal (vanilla_new_evil_108 to 113). They stand still
    while she is near, and pushing wedged them in. They come after her when she goes back."""
    world = World(walls=[((-30, 900), (-30, 1500)), ((30, 900), (30, 1500))],
                  refs=[_row("000000F1", (0, 1100), 35, dead=0, hostile=0, follows=follows),
                        _row(CHEST, (0, 2400))],
                  grid=network(_line((0, 0), (0, 2400), 16)))
    who, away, world._trail = world.refs[0], [0], []

    def body(w):
        """Nobody gets through them in the passage. They come to within 450 units of her once she has been
        farther off for a second and a half, and stand aside where there is room."""
        if not w._trail or math.dist(w._trail[-1][1], w.pos) >= 50:
            w._trail.append((str(w.cur["cell_id"]), list(w.pos)))
        gap = math.dist(who["pos"], w.pos)
        away[0] = away[0] + 1 if gap > 450 else 0
        if follows and away[0] > 90:
            who["pos"][1] += math.copysign(4.0, w.pos[1] - who["pos"][1])
            who["pos"][0] = at(0 if who["pos"][1] > at(0, 850)[1] else 200, 0)[0]
        elif abs(who["pos"][0] - w.pos[0]) < 60 and 0 < who["pos"][1] - w.pos[1] < 56:
            w.pos[1] = who["pos"][1] - 56

    world.each = body
    out = _go(world, walker, (0, 2400))
    assert out["outcome"] == ends, out


def test_somebody_on_this_side_of_a_gate_is_not_behind_it():
    # onward_try_035 stood 75 units from Baurus at a gate in the sewers. The gate was under the crosshair, and
    # the walk to him ended as "locked_door".
    gate, here = [512.0, 2976.0, 0.0], [642.0, 3025.0, 0.0]
    baurus, raven = [567.0, 3034.0, 0.0], [170.0, 3006.0, 0.0]
    assert not skills._through(None, here, baurus, gate, [])
    assert skills._through(None, here, raven, gate, [])


@pytest.mark.parametrize("far, ends", [(3000, "wrong_floor"), (500, "arrived")])
def test_to_somebody_on_another_terrace_the_door_chain_is_looked_up_first(monkeypatch, far, ends):
    """It was looked up for doors only. rt_life_16 to 21 walked at Farwil Indarys over the rocks (AI-645)."""
    npc = next(n for n, t in P.FORM_TYPES.items() if t == "NPC_")
    world = World(refs=[_row(CHEST, (0, far), npc)], interior=False,
                  grid=network(_line((0, 0), (0, far), 6)))
    monkeypatch.setattr(skills.ask, "apart", lambda s, o: True)
    monkeypatch.setattr(skills.ask, "by_doors", lambda s, o, t: {"via_ref": "0003AB06"})
    out = skills.go_to(world, CHEST)
    assert out["outcome"] == ends, out
    assert ends == "arrived" or out["via_ref"] == "0003AB06" and world.pos == at(0, 0)


@pytest.mark.parametrize("up", [680.0, 100.0])
def test_under_a_roof_a_door_high_above_is_not_walked_at(monkeypatch, up):
    """rt_shara_39 pushed at the wall below it for 11 seconds (AI-653)."""
    door = _row(CHEST, (0, 900))
    door["pos"][2] += up
    world = World(refs=[door], grid=network(_line((0, 0), (0, 900), 6)))
    monkeypatch.setattr(skills.ask, "by_doors", lambda s, o, t: {"via_ref": "0003AB06"})
    out = skills.go_to(world, CHEST)
    refused = out["outcome"] == "wrong_floor" and world.pos == at(0, 0)
    assert refused == (up > skills.floorroute.LAND_DZ), out


class RealTime(World):
    """The game runs on between two steps, and a key let go on the last frame stays down until then."""

    GAP = 9
    carry: tuple[str, ...] = ()

    def runs_on(self):
        if self.carry:
            super().step(P.TurnFile(self.seq, self.GAP, False, lines=list(self.carry)), "gap")
        self.carry = ()

    def step(self, tf, kind):
        self.runs_on()
        ups = [line.split()[2] for line in tf.lines if line.startswith(f"{tf.frames - 1} key_up")]
        self.carry = tuple(f"0 key_down {key}" for key in ups)
        return super().step(tf, kind)


@pytest.mark.parametrize("spot", [(0, 400), (227, 40), (-90, -310), (30, 20)])
def test_she_stands_where_she_was_sent(spot):
    """start_03_001 arrived under the window of the prison cell and ran 50 units past it, twice. The guards
    waited for her in a small box there."""
    world = RealTime()
    out = skills._travel(world, at(*spot), within=11.0)
    world.runs_on()
    assert out["outcome"] == "arrived" and math.dist(world.pos, at(*spot)) <= 14, (out, world.pos)
    assert out["frames"] < 400


def test_an_exact_spot_that_cannot_be_reached_is_given_up():
    out = skills._travel(RealTime(walls=[((-3000, 150), (3000, 150))]), at(0, 200), within=11.0)
    assert out["outcome"] == "stuck"
