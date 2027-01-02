"""Rocks and other solid things: their shapes from the game's files, the floors they make, and the ways over
them (AI-648)."""

import math
import random
import struct
from pathlib import Path
from types import SimpleNamespace
from types import SimpleNamespace as NS

import numpy as np
import pytest

from tests.walk_world import Rocks, network
from vibqa.play import footing, lava, nif, skills, solid, zones
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

CHEST = "00000001"


def _text(s):
    return struct.pack("<I", len(s)) + s.encode()


def _mesh(size, *, layer=1, mass=0.0, last=b""):
    """A file with one box, in the form the game's own have."""
    kinds = ["NiNode", "bhkCollisionObject", "bhkRigidBody", "bhkBoxShape", *(["NiStrange"] if last else [])]
    head = b"Gamebryo File Format, Version 20.0.0.5\n" + struct.pack("<IBII", 0x14000005, 1, 11, len(kinds))
    head += struct.pack("<I", 11) + b"\x01\x00" * 3 + struct.pack("<H", len(kinds))
    head += b"".join(map(_text, kinds)) + struct.pack(f"<{len(kinds)}HI", *range(len(kinds)), 0)
    turn = (1.0, 0, 0, 0, 1, 0, 0, 0, 1)
    node = _text("Rock") + struct.pack("<IiH3f9ffIiII", 0, -1, 0, 0, 0, 10.0, *turn, 1.0, 0, 1, 0, 0)
    body = struct.pack("<iB", 3, layer) + bytes(47) + struct.pack("<8f", 0, 0, 0, 0, 0, 0, 0, 1) + bytes(96)
    body += struct.pack("<f", mass) + bytes(44) + struct.pack("<II", 0, 0)
    box = struct.pack("<If8x3f4x", 0, 0.1, *(v / 7.0 for v in size))
    return head + node + struct.pack("<iHi", 0, 1, 2) + body + box + (last or struct.pack("<Ii", 1, 0))


def test_the_solid_shape_of_a_mesh_is_read_with_its_place():
    mesh = nif.solid(_mesh((70, 35, 14)))
    assert mesh.whole and len(mesh.faces) == 12
    assert mesh.corners.min(0) == pytest.approx([-70, -35, -4]) and mesh.corners.max(0) == pytest.approx(
        [70, 35, 24])


@pytest.mark.parametrize("more, whole", [({"layer": 15}, True), ({"mass": 5.0}, True),
                                         ({"last": b"x"}, False)])
def test_what_stops_nobody_or_can_be_pushed_is_no_ground(more, whole):
    mesh = nif.solid(_mesh((70, 35, 14), **more))
    assert mesh.whole == whole and bool(len(mesh.faces)) != whole


def test_a_file_that_is_not_read_to_its_end_is_not_trusted():
    with pytest.raises(ValueError):
        nif.solid(_mesh((70, 35, 14)) + b"....")


def test_a_placed_object_is_turned_clockwise():
    assert solid._turn(0, 0, math.pi / 2) @ [1, 0, 0] == pytest.approx([0, -1, 0], abs=1e-9)


# --- Surfaces ---


def _quad(a, b, c, d):
    return [[a, b, c], [a, c, d]]


def _box(x0, y0, x1, y1, low, high):
    p = [(x, y, z) for z in (low, high) for x, y in ((x0, y0), (x1, y0), (x1, y1), (x0, y1))]
    return [t for q in ((0, 1, 2, 3), (4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7))
            for t in _quad(*(p[i] for i in q))]


def _ground(*faces, wide=900.0):
    flat = _quad((-wide, -wide, 0), (wide, -wide, 0), (wide, wide, 0), (-wide, wide, 0))
    return solid.Surfaces(np.array([*flat, *(t for f in faces for t in f)], float), 0.0, 0.0, 800.0)


def _block(high):
    """A block of stone from one side of the land to the other."""
    return _ground(_box(-900, 200, 900, 400, -10, high))


HERE, THERE = [8.0, 8.0, 0.0], [8.0, 700.0, 0.0]


def _way(ground, start=HERE, to=THERE):
    found = ground.way(start, [(to, 0.0)])
    return None if found is None else found[1]


def test_over_even_ground_the_way_is_one_straight_line():
    assert all(abs(p[0] - 8) < 1 for p in _way(_ground())) and len(_way(_ground())) <= 2


def test_a_block_as_high_as_a_jump_is_gone_over_and_a_higher_one_is_not():
    heights = [round(p[2]) for p in _way(_block(88.0))]
    assert 88 in heights and heights[-1] == 0
    assert _way(_block(150.0)) is None


@pytest.mark.parametrize("aslant", [0.0, 0.25, 0.4, 0.7, 1.0, 1.7])
def test_no_leap_goes_through_a_wall_that_runs_aslant(aslant):
    """Brienne stood in a yard in Bliss with the side of a stair behind a wall. On the map the wall is a row
    of columns that touch at their corners, and the way led through between two of them (AI-1298)."""
    def line(y):
        return 200.0 + aslant * y
    stair = _quad((line(-900), -900, 100), (line(900), 900, 100), (line(900) + 900, 900, 100),
                  (line(-900) + 900, -900, 100))
    wall = [f for y in range(-900, 900, 200) for f in _quad(
        (line(y), y, 90), (line(y + 200), y + 200, 90), (line(y + 200), y + 200, 400), (line(y), y, 400))]
    for y in (-60.0, 8.0, 50.0):
        start, top = [line(y) - 120.0, y, 0.0], [line(y) + 90.0, y, 100.0]
        assert _way(_ground(stair), start, top)
        assert _way(_ground(stair, wall), start, top) is None


@pytest.mark.parametrize("rise, walked", [(250.0, True), (420.0, False)])
def test_a_slope_is_walked_up_to_47_degrees(rise, walked):
    slope = _quad((-900, 100, 0), (900, 100, 0), (900, 400, rise), (-900, 400, rise))
    top = _quad((-900, 400, rise), (900, 400, rise), (900, 900, rise), (-900, 900, rise))
    assert (_way(_ground(slope, top), to=[8.0, 700.0, rise]) is not None) == walked


@pytest.mark.parametrize("deep", [22, 27, 37])
def test_stairs_are_walked_wherever_their_steps_lie(deep):
    """The front of a step may stand in the same column of the map as the tread before it."""
    steps = [_box(-900, deep * k, 900, 900, -10, 20 * (k + 1)) for k in range(10)]
    ground = _ground(*steps)
    assert ground.clear([8, -60, 0], [8, deep * 10 + 40, 200])


def test_there_is_no_way_under_a_low_roof():
    roof = _box(-900, 200, 900, 400, 80, 700)
    assert _way(_ground(roof)) is None and _way(_ground(_box(-900, 200, 900, 400, 130, 700))) is not None


def test_a_wall_with_a_gap_is_passed_through_the_gap():
    by = _way(_ground(_box(-900, 200, 296, 232, -10, 300), _box(424, 200, 900, 232, -10, 300)))
    assert any(296 < p[0] < 424 and abs(p[1] - 216) < 120 for p in by)


# --- Walking them ---


def _walk(ground, grid, goal, pos=HERE):
    from vibqa.play import protocol as P

    row = {"ref": CHEST, "ft": next(n for n, t in P.FORM_TYPES.items() if t == "CONT"), "pos": list(goal)}
    world = Rocks(ground, pos, grid=grid, refs=[row], interior=False)
    world._solid = "read"
    return world


@pytest.fixture
def known(monkeypatch):
    def use(ground):
        monkeypatch.setattr(footing, "_surfaces", lambda s, o, reach, keep=True: ground)
        return ground
    return use


def _path(*spots):
    grid = network(spots)
    grid.pts[:] = [tuple(p) for p in spots]
    return grid


@pytest.mark.parametrize("walker", ["go_to", "travel"])
def test_a_block_across_the_path_ends_no_walk(known, walker):
    grid = _path((8, 8, 0), (8, 160, 0), (8, 500, 0), (8, 700, 0))
    world = _walk(known(_block(88.0)), grid, THERE)
    out = skills.go_to(world, CHEST) if walker == "go_to" else skills.travel(world, list(THERE))
    assert out["outcome"] == "arrived", (out, world.pos)


@pytest.mark.parametrize("walker", ["go_to", "travel"])
@pytest.mark.parametrize("swims", [False, True])
def test_after_a_missed_jump_she_takes_the_way_on_foot(known, monkeypatch, walker, swims):
    """The door of Infested Mine is on a shelf over a pool. She jumped at its face until the walk was over."""
    tries = []

    def onto(session, to, *beyond):
        tries.append(to)
        return {"outcome": "missed", "steps": 1, "frames": 40}

    monkeypatch.setattr(footing.climb, "onto", onto)
    slope = _quad((300, 200, 88), (800, 200, 0), (800, 850, 0), (300, 850, 88))
    top = [8.0, 700.0, 88.0]
    paths = _path((8, 8, 0), (8, 100, 0))
    world = _walk(known(_ground(_box(-900, 200, 300, 850, -10, 88), slope)), paths, top)
    wet = ("in_water", "swimming")
    world.each = lambda w: w.body.update(dict.fromkeys(wet, int(swims and w.pos[2] < 20)))
    out = skills.go_to(world, CHEST) if walker == "go_to" else skills.travel(world, top)
    assert out["outcome"] == "arrived" and len(tries) == (0 if swims else 1), (out, world.pos)


def _pool(bank, deep=-300, level=0.0):
    """Water in the south, from y = 200 on a ledge `bank` over the feet of a swimmer. In the west the
    shore is flat."""
    afloat = level - lava.AFLOAT
    bed = _quad((-900, -900, deep), (900, -900, deep), (900, 200, deep), (-900, 200, deep))
    high = _box(-300, 200, 900, 900, deep, afloat + bank)
    shore = _box(-900, 200, -300, 900, deep, afloat + 20)
    ramp = _quad((-900, 500, afloat + 20), (-300, 500, afloat + 20), (-300, 800, afloat + bank),
                 (-900, 800, afloat + bank))
    n = len(solid.middles([0.0, 0.0], 800.0)[0])
    water = np.full((n, n), afloat)
    water[:, solid.middles([0.0, 0.0], 800.0)[1] > 850.0] = -math.inf  # another cell, and dry
    return solid.Surfaces(np.array([*bed, *high, *shore, *ramp], float), 0.0, 0.0, 800.0, swim=water), afloat


@pytest.mark.parametrize("deep", [-300, -95])  # over her depth, or touching the bottom: she swims in both
def test_out_of_the_water_only_over_a_shore(deep):
    """Below the door of Infested Mine she pushed at a rock 150 over the pool. The map took the bed for ground
    to stand on and to jump from."""
    ground, afloat = _pool(80, deep)
    start, ledge = [8.0, 0.0, max(afloat, deep)], [8.0, 400.0, afloat + 80]
    assert ground.heights(8.0, 0.0) == [pytest.approx(start[2])]
    by = ground.way(start, [(ledge, 0.0)])[1]
    assert min(p[0] for p in by) < -300 and ground.clear(start, ledge) is False
    assert ground.way(start, [(ledge, 0.0)], avoid=[], leaps=False)


def test_under_a_rock_she_ducks_no_deeper_than_a_step():
    def tunnel(roof):
        afloat = -lava.AFLOAT
        bed = _quad((-900, -900, -300), (900, -900, -300), (900, 900, -300), (-900, 900, -300))
        rock = _box(-900, 100, 900, 300, afloat + roof, afloat + 400)
        return solid.Surfaces(np.array([*bed, *rock], float), 0.0, 0.0, 800.0, swim=afloat)

    start, beyond = [8.0, 0.0, -lava.AFLOAT], [([8.0, 500.0, -lava.AFLOAT], 0.0)]
    assert tunnel(solid.BODY - 20).way(start, beyond) and tunnel(solid.BODY - 60).way(start, beyond) is None


@pytest.mark.parametrize("level, z, feet", [
    (-50.0, -151.0, -236.0),  # Veyrala hung at the arch, was sent up, and never got out of the pool
    (-50.0, -240.0, None),  # she fits under it
    (100.0, -151.0, -18.0)])  # the water is so high that she swims over it
def test_a_swimmer_goes_under_a_thin_arch_when_she_cannot_get_over_it(monkeypatch, level, z, feet):
    bed = _quad((-900, -900, -350), (900, -900, -350), (900, 900, -350), (-900, 900, -350))
    water = solid.Surfaces(np.array([*bed, *_box(-900, 100, 900, 300, -84, -58)], float), 0.0, 0.0, 800.0)
    monkeypatch.setattr(footing, "_surfaces", lambda *_, **__: water)
    session = SimpleNamespace(world=SimpleNamespace(water=lambda cell: level))
    obs = {"pos": [8.0, 80.0, z], "cell_id": "0x1", "cflags": 1}
    depth = footing.opening(session, obs, [8.0, 320.0, -110.0])
    assert depth == (feet and pytest.approx(feet, abs=1.0))


@pytest.mark.parametrize("z, inside, level, dives", [
    (-114.0, False, 0.0, False), (-150.0, False, 0.0, True), (-114.0, True, 0.0, True),
    (-114.0, False, None, True)])
def test_a_head_under_water_for_a_moment_is_no_dive(z, inside, level, dives):
    """Elara was on the way out of the pool, dipped 10 units under a rock, and the way was given up."""
    session = SimpleNamespace(world=SimpleNamespace(water=lambda cell: level))
    obs = {"pos": [0.0, 0.0, z], "cell_id": "0x1", "cflags": int(inside), "body": {
        "in_water": 1, "swimming": 1, "underwater": 1}}
    assert footing._dives(session, obs) is dives
    assert not footing._dives(session, {**obs, "body": {"in_water": 1, "swimming": 1, "underwater": 0}})


@pytest.mark.parametrize("z, reached", [
    (150.0, True), (300.0, True), (420.0, False), (-90.0, True), (-200.0, False)])
def test_a_thing_is_in_reach_from_a_floor_or_not_at_all(known, z, reached):
    known(_ground())
    assert footing.in_reach(None, 1, [8.0, 8.0, z]) is reached
    known(None)
    assert footing.in_reach(None, 1, [8.0, 8.0, z])  # nothing is known of the place


def test_every_square_of_the_land_has_a_water_of_its_own():
    levels = {(0, 0): 500.0, (-1, 0): None}
    world = SimpleNamespace(water_at=lambda space, square: levels.get(square, 0.0), water=lambda cell: 70.0)
    rows = footing._afloat(world, 0x3C, 1, [0.0, 0.0, 0.0], 32.0)
    west, east = [-102.0, -102.0, -math.inf, -math.inf], [-102.0, -102.0, 398.0, 398.0]
    assert rows.tolist() == [west, west, east, east]
    assert footing._afloat(world, None, 1, [0.0, 0.0, 0.0], 32.0) == -32.0
    assert footing._afloat(object(), None, 1, [0.0, 0.0, 0.0], 32.0) is None


def test_she_looks_at_a_stretch_of_the_path_before_she_walks_it(known):
    """rt_life_36 turned to the next point 120 units before it was at the corner, and the rail of the stairs
    stood between the two."""
    ground = known(_ground(_box(100, 100, 132, 700, -10, 60)))
    world = _walk(ground, _path((0, 0, 0), (600, 400, 0)), (600, 400, 0), (0, 300, 0))
    way = footing.ahead(world, world.cur, [[600, 400, 0]])
    assert way and all(ground.clear(a, b) for a, b in zip(way, [*way[1:], [600, 400, 0]], strict=True))
    assert footing.exact(world, way) and not footing.exact(world, [[600, 400, 0]])
    assert not footing.ahead(world, world.cur, way)  # looked at
    assert not footing.ahead(world, world.cur, [[0, 600, 0]])  # nothing stands there
    out = skills.travel(world, [600, 400, 0])
    assert out["outcome"] == "arrived" and out["replans"] == 1, (out, world.pos)


def test_a_stretch_without_a_short_way_round_is_left_to_the_walk(known):
    ground = known(_ground(_box(-900, 300, 900, 332, -10, 300)))
    world = _walk(ground, _path((0, 0, 0), (0, 600, 0)), (0, 600, 0), (0, 100, 0))
    for _ in range(footing.AGAIN + 2):
        world.__dict__.pop("_stretch", None)
        assert footing.ahead(world, world.cur, [[0, 600, 0]]) == []


class Rubble(Rocks):
    """With something loose on the ground that no map shows, as high as `high`."""

    def __init__(self, *args, lies=(-900, 300, 900, 340), high=60.0, **more):
        self.lies, self.high = lies, high
        super().__init__(*args, **more)

    def move(self, dx, dy):
        before = self.pos[:2]
        super().move(dx, dy)
        x0, y0, x1, y1 = self.lies
        if self.pos[2] < self.high and x0 < self.pos[0] < x1 and y0 < self.pos[1] < y1:
            self.pos[:2] = before


@pytest.mark.parametrize("high, comes", [(60.0, True), (300.0, False)])
def test_over_rubble_that_no_map_shows_she_jumps(known, high, comes):
    """rt_life_51 pushed against the boulders of a cave-in with the way out before its eyes (AI-752)."""
    grid = _path((8, 8, 0), (8, 700, 0))
    world = Rubble(known(_ground()), (8, 270, 0), high=high, grid=grid, refs=[], interior=False)
    world._solid, seen = "read", []
    world._append = lambda name, row: seen.append(row)
    out = footing.past(world, grid, [THERE], THERE)
    jumps = [row["jumped"] for row in seen if "jumped" in row]
    assert (out["outcome"] == "past") == comes and (world.pos[1] > 600) == comes, (out, world.pos)
    assert jumps[0] == comes and len(jumps) <= 2


def test_a_shut_door_on_the_way_over_the_floor_is_opened(known):
    """The floors led into the crawlspace of Baenlin's House, and no map of them shows that its door is shut.
    She pushed at it from three sides, and had it down as a wall."""
    world = Rubble(known(_ground()), (8, 270, 0), high=300.0, refs=[], interior=False)
    world._solid = "read"

    def opens(to):
        assert 270 < to[1] < 340
        world.lies = (0, 0, 0, 0)
        return True

    out = footing.past(world, None, [THERE], THERE, gates=NS(opens=opens, waited=[3, 70]))
    assert out["outcome"] == "past" and world.pos[1] > 600 and out["frames"] > 70
    assert not world_memory(world).held_up


class Slippery(Rocks):
    """With something on the near ramp that no map shows. It pushes her off its side."""

    def move(self, dx, dy):
        super().move(dx, dy)
        if abs(self.pos[0]) < 45 and 330 < self.pos[1] < 500 and self.pos[2] > 60:
            self.pos[:] = [110.0, self.pos[1] - 10.0, 0.0]


def test_pushed_off_a_leg_she_does_not_go_back_to_it(known):
    """batch1_good_009 went back to the same leg along a rock five times (AI-774)."""
    def ramp(x):
        return _quad((x - 20, 200, 0), (x + 20, 200, 0), (x + 20, 500, 250), (x - 20, 500, 250))

    top = _quad((-900, 500, 250), (900, 500, 250), (900, 900, 250), (-900, 900, 250))
    world, goal = Slippery(known(_ground(ramp(0), ramp(-250), top)), (8, 100, 0), refs=[], interior=False
                           ), [0.0, 700.0, 250.0]
    world._solid, seen = "read", []
    world._append = lambda name, row: seen.append(row)
    out = footing.past(world, None, [goal], goal)
    ways = [(row.get("by"), row.get("held"), row["pos"]) for row in seen]
    assert out["outcome"] == "past" and world.pos[1] > 600 and world.pos[2] == 250, ways


def test_what_held_her_up_a_while_ago_still_does(known):
    """Two calls at one place: the second does not start from nothing."""
    world, avoided = _walk(known(_block(300.0)), _path((8, 8, 0), (8, 700, 0)), THERE), []
    world.surfaces.way = lambda at, ends, fall=0.0, avoid=(), **_: avoided.append(list(avoid))
    cell = world.cur["cell_id"]
    world._held_up = [(world.seq, cell, [8, 90, 0]), (world.seq - 400, cell, [8, 60, 0]), (
        world.seq, "0x00000777", [8, 70, 0])]
    footing.past(world, world.nav, [THERE], THERE)
    assert avoided and all(spots == [[8, 90, 0]] for spots in avoided)


class Crowd(Rocks):
    """With people who do not budge when she leans on them."""

    people: tuple[str, ...] = ()

    def move(self, dx, dy):
        x, y, z = self.pos
        super().move(dx, dy)
        if any(r["ref"] in self.people and math.dist(self.pos[:2], r["pos"][:2]) < 56 for r in self.refs):
            self.pos[:] = [x, y, z]


@pytest.mark.parametrize("dead, held_up", [(0, False), (1, True)])
def test_she_goes_round_the_people_who_stand_there(known, dead, held_up):
    """Four Everscamps stood in the wide room of an inn. Every way over the floor led straight through two of
    them, 80 units apart, and the walk to the door was given up (vanilla_new_evil_108, AI-1219)."""
    row = next(n for n, t in P.FORM_TYPES.items() if t == "CREA")
    pair = [{"ref": ref, "base": "00000001", "ft": row, "pos": [x, 250.0, 0.0], "dead": dead, "hostile": 0}
            for ref, x in (("000000F1", -32.0), ("000000F2", 48.0))]
    world = Crowd(known(_ground()), (8, 190, 0), refs=pair, interior=False)
    world.people, seen = tuple(r["ref"] for r in pair), []
    world._append = lambda name, row: seen.append(row)
    out = footing.past(world, None, [THERE], THERE)
    assert out["outcome"] == "past" and world.pos[1] > 600, (out, world.pos)
    assert any("held" in row for row in seen) is held_up


def test_whom_she_walks_to_is_not_gone_round():
    npc = next(n for n, t in P.FORM_TYPES.items() if t == "NPC_")
    obs = {"pos": [0, 0, 0], "nearby": [{"ref": "0x000000F1", "ft": npc, "pos": [0, 90, 0]}]}
    assert len(footing.standing(obs)) == 9 and footing.standing(obs, "000000F1") == []


def test_a_way_round_a_spot_is_not_cut_short_over_it():
    ground = _ground()
    by = ground.way(HERE, [(THERE, 0.0)], avoid=[[8, 300, 0]])[1]
    legs = zip([HERE, *by], [*by, THERE], strict=True)
    assert all(abs(a[0] + (b[0] - a[0]) * k / 50 - 8) > 20 for a, b in legs for k in range(51)
               if abs(a[1] + (b[1] - a[1]) * k / 50 - 300) < 16)


@pytest.mark.parametrize("track, spots", [
    ([(8, 8, 0), (8, 60, 0), (48, 70, 0)], [72, 88, 104]),  # left the leg at 60 and went on beside it to 70
    ([(8, 8, 0), (8, 60, 0), (13, 70, 0)], []),  # still on it: the spot in front of her says it all
    ([(8, 8, 0), (38, 0, 0)], [24, 40]),  # pushed off at once
    ([(8, 8, 0), (8, 190, 0), (48, 200, 0)], [200]),  # at its end
    ([(8, 8, 0), (8, 60, 0), (8, 90, -200)], [72, 88, 104, 120])])  # fell off, and walked on down there
def test_the_spots_of_a_leg_she_was_pushed_off(track, spots):
    found = footing._slid_off(_ground(), [8, 8, 0], [8, 200, 0], [list(p) for p in track])
    assert [round(p[1]) for p in found] == spots and all(p[0] == 8 and p[2] == 0 for p in found)


def test_nobody_jumps_at_rubble_before_an_edge(known):
    ground = solid.Surfaces(np.array(_quad((-900, -900, 0), (900, -900, 0), (900, 360, 0), (-900, 360, 0))
                                     + _quad((-900, 360, -400), (900, 360, -400), (900, 900, -400),
                                             (-900, 900, -400)), float), 0.0, 0.0, 800.0)
    world = Rubble(known(ground), (8, 270, 0), refs=[], interior=False)
    assert not footing._over_it(world, ground, [8, 294, 0], 0, {"steps": 0, "frames": 0}, world.cur)
    assert world.pos == [8, 270, 0]


def test_without_a_way_the_other_remedies_have_their_turn(known):
    world = _walk(known(_block(300.0)), _path((8, 8, 0), (8, 700, 0)), THERE)
    assert footing.past(world, world.nav, [THERE], THERE) is None


@pytest.mark.parametrize("level, cflags, looks", [
    (50.0, 0, [*footing.REACH, footing.ASHORE]), (-50.0, 0, [*footing.REACH]), (50.0, 1, [*footing.REACH])])
def test_in_the_water_she_looks_farther_for_a_shore(known, monkeypatch, level, cflags, looks):
    """batch1_knight_202 stood in the water of Anvil's harbour, and the shore was half a harbour away."""
    ground, seen = known(_block(300.0)), []
    world = _walk(ground, _path((8, 8, 0), (8, 700, 0)), THERE)
    world.world = SimpleNamespace(water=lambda cell: level)
    world.cur["cflags"] = cflags
    monkeypatch.setattr(footing, "_surfaces", lambda s, obs, reach, keep=True: seen.append(reach) or ground)
    monkeypatch.setattr(footing, "_on_foot", lambda *_: None)
    ground.way = lambda *_, **more: None
    assert footing.past(world, world.nav, [THERE], THERE) is None and seen == looks


def test_off_the_edge_she_looks_for_the_path_that_is_down_there(known):
    """rt_life_22 stood 700 below its path and ran at the rock under it."""
    up = _quad((-900, 400, 700), (900, 400, 700), (900, 900, 700), (-900, 900, 700))
    ground = known(_ground(up, _box(-900, 400, 900, 432, -10, 690)))
    grid = _path((8, 500, 700), (8, 800, 700), (300, 8, 0), (600, 8, 0))
    grid.adj[:] = [[1], [0], [3], [2]]
    world = _walk(ground, grid, (8, 800, 700))
    assert footing.lost(world.cur, [8, 500, 700]) and not footing.lost(world.cur, [600, 8, 0])
    out = footing.past(world, grid, [[8, 500, 700]], [8, 800, 700])
    assert out["outcome"] == "past" and math.dist(world.pos, (600, 8, 0)) < 350


def test_a_place_is_not_tried_for_ever(known):
    world = _walk(known(_block(88.0)), _path((8, 8, 0), (8, 700, 0)), THERE)
    cell, there, back = world.cur["cell_id"], [0, 1], [0, -1]
    world._footings = [(world.seq, cell, HERE, there, ())] * footing.SERIES
    assert footing.past(world, world.nav, [THERE], THERE) is None
    # Except that somebody stood there then who has gone on since, that she came the other way, as down a
    # slope she climbs now, or that it is long ago.
    for other in ((world.seq, cell, HERE, there, ((0, 3),)), (world.seq, cell, HERE, back, ()),
                  (world.seq - footing.WITHIN - 1, cell, HERE, there, ())):
        again = _walk(known(_block(88.0)), _path((8, 8, 0), (8, 700, 0)), THERE)
        again._footings = [other] * footing.SERIES
        assert footing.past(again, again.nav, [THERE], THERE)["outcome"] == "past", other


def test_the_path_is_joined_where_she_can_walk_to_it(known, monkeypatch):
    """The nearest point of the path is behind a wall that no jump goes over."""
    ground = known(_ground(_box(-300, 300, 900, 332, -10, 300)))
    grid = _path((8, 500, 0), (8, 800, 0), (-600, 100, 0), (-600, 700, 0), (8, 1000, 0))
    grid.adj[:] = [[1], [0, 4], [3], [2, 4], [1, 3]]
    world = _walk(ground, grid, (8, 800, 0), (8, 100, 0))
    assert footing.astray(world, grid, world.cur, [[8, 500, 0], [8, 800, 0]], [8, 800, 0])
    assert not footing.astray(world, grid, world.cur, [[8, 500, 0], [8, 800, 0]], [8, 800, 0])  # once a place
    world._strayed = []
    monkeypatch.setattr(footing, "ahead", lambda *a: [])
    seen = []
    world._append = lambda name, row: seen.append((name, row))
    out = skills.travel(world, [8, 800, 0])
    assert out["outcome"] == "arrived", (out, world.pos)
    assert seen and seen[0][0] == "footings.jsonl" and seen[0][1]["by"] and "held" not in seen[0][1]


@pytest.mark.parametrize("roof, comes", [(0, "arrived"), (1, "wrong_floor")])
def test_what_grows_below_the_end_of_the_path_is_gone_down_to(known, monkeypatch, roof, comes):
    """The path ends on a bridge, and the Nirnroot stands on the bank under it. Veyra and Elara ran there
    four times, and turned round above it each time."""
    plant = [8.0, 440.0, 0.0]
    world = _walk(known(_ground(_box(-200, -100, 200, 360, -10, 180))), _path((8, 8, 180), (8, 330, 180)),
                  plant, (8, 8, 180))
    world.cur["cflags"] = roof
    monkeypatch.setattr(footing, "ahead", lambda *a: [])
    out = skills.travel(world, plant)
    assert out["outcome"] == comes, (out, world.pos)
    assert (math.dist(world.pos, plant) < 120) == (not roof)


@pytest.mark.parametrize("swims", [0, 1])
def test_chest_deep_on_the_bottom_of_a_pit_the_floor_is_asked_as_on_dry_land(known, swims):
    """Veyra pushed at the side of a stair in a flooded pit. The game says that one swims there, and nobody
    looked at the floor, which knew the way round to the foot of the stair."""
    wall = _ground(_box(-900, 200, 296, 232, -10, 300), _box(424, 200, 900, 232, -10, 300))
    world = _walk(known(wall), _path((8, 8, 0), (8, 160, 0), (8, 500, 0), (8, 700, 0)), THERE)
    world.interior = True
    world.body.update(in_water=swims, swimming=swims)
    world.cur = world.obs(0)
    out = skills.travel(world, list(THERE))
    assert out["outcome"] == "arrived", (out, world.pos)
    assert footing.stands(world, world.cur)
    assert not footing.stands(world, {**world.cur, "pos": [8, 8, 200]})  # she floats


def test_open_ground_to_the_path_is_simply_walked(known):
    grid = _path((8, 500, 0), (8, 800, 0))
    world = _walk(known(_ground()), grid, (8, 800, 0), (8, 100, 0))
    assert not footing.astray(world, grid, world.cur, [[8, 500, 0], [8, 800, 0]], [8, 800, 0])


def test_held_up_on_a_way_she_takes_another(known, monkeypatch):
    ground = known(_block(88.0))
    world = _walk(ground, _path((8, 8, 0), (8, 160, 0), (8, 500, 0), (8, 700, 0)), THERE)
    onto, asked = footing.climb.onto, []

    def hop(session, top, beyond=None):
        asked.append(top)
        return {"outcome": "no_hold", "steps": 1, "frames": 50} if len(asked) == 1 else onto(
            session, top, beyond)

    monkeypatch.setattr(footing.climb, "onto", hop)
    out = footing.past(world, world.nav, [THERE], THERE)
    assert out["outcome"] == "past" and len(asked) == 2
    assert math.dist(asked[0][:2], asked[1][:2]) >= 32.0  # not at the same spot


def test_from_a_slope_she_slides_on_the_way_starts_at_the_floor_beside_it():
    ground = _ground(np.array([[[100, 0, 0], [100, 200, 0], [200, 200, 170]],
                               [[100, 0, 0], [200, 200, 170], [200, 0, 170]]], np.float32))
    assert not [h for h in ground.heights(150, 100) if h > 40]
    assert ground.way([150, 100, 85], [([8, 100, 0], 0.0)])


def test_from_the_middle_of_a_wide_slope_she_goes_level_or_down_to_a_floor():
    """Off the floor 37 in 100 looks showed no way, on it 6: nothing was known of the steep ground itself. On
    the mountain of Boethia's Shrine `vanilla_new_good_076` was turned away 180 units beside the way."""
    slope = _quad([100, -900, 0], [100, 900, 0], [600, 900, 850], [600, -900, 850])
    top = _quad([600, -900, 850], [600, 900, 850], [900, 900, 850], [900, -900, 850])
    ground = _ground(slope, top)
    at = [300.0, 0.0, 340.0]
    assert not ground.way(at, [([8, 0, 0], 0.0)])
    _, way, _ = ground.way(at, [([8, 0, 0], 0.0)], slides=True)
    heights = [p[2] for p in (at, *way)]
    assert heights == sorted(heights, reverse=True) and way[-1][0] < 100
    assert not ground.way(at, [([800, 0, 850], 0.0)], slides=True)  # nobody gets up there
    # To a shelf beside her at her height, and elsewhere once she was held up on that way.
    shelf = _ground(slope, _quad([200, 150, 335], [200, 400, 335], [400, 400, 335], [400, 150, 335]))
    _, way, far = shelf.way(at, [([220, 300, 335], 0.0)], slides=True)
    assert abs(way[-1][2] - 335) < 5
    assert shelf.way(at, [([220, 300, 335], 0.0)], avoid=[way[0]], slides=True)[2] > far


def test_the_way_round_to_a_foe_behind_a_solid_thing(known):
    """rt_life_41 and Kathutet ran against the two sides of a bridge for 40 seconds (AI-696)."""
    ground = known(_ground(_box(-900, 300, 300, 332, -10, 60)))
    world = _walk(ground, _path((0, 0, 0), (0, 600, 0)), (0, 600, 0), (0, 100, 0))
    way = footing.around(world, world.cur, [0, 600, 0])
    assert way and max(p[0] for p in way) > 300 and all(
        ground.clear(a, b) for a, b in zip([[0, 100, 0], *way], [*way, [0, 600, 0]], strict=True))
    assert footing.around(world, world.cur, [200, 100, 0]) == []  # nothing stands there
    assert footing.over_floor(world, world.cur, [200, 100, 0]) == []
    assert footing.around(world, world.cur, [0, 600, 0], most=300.0) == []  # too far for a fight
    # Over a low wall she could jump. That is no way for a fight: only what she can walk both ways is.
    known(_ground(_box(-900, 300, 900, 332, -10, 60)))
    assert footing.around(world, world.cur, [0, 600, 0]) == []
    assert footing.over_floor(world, world.cur, [0, 600, 0]) is None


@pytest.mark.parametrize(("top", "limit"), [(None, -math.inf), (-265.0, -350.0)])
def test_the_floor_of_shallow_lava_is_on_the_map(monkeypatch, top, limit):
    """rt_shara_49 waded in the pit of the Anguish Keep, 69 units deep, and the map had no floor there."""
    asked = []
    monkeypatch.setattr(footing.lava, "level", lambda *_: top)
    monkeypatch.setattr(footing.solid, "surfaces", lambda *a, **_: asked.append(a[-1]))
    monkeypatch.setattr(footing.solid, "pits", lambda *_: [])
    s = SimpleNamespace(_solid="read", world=object())
    footing._surfaces(s, {"cell_id": "0x0004D600", "cflags": 1, "pos": [0.0, 0.0, -334.0]}, 1000.0)
    assert asked == [limit]


def _shaft(*deadly):
    """A walk 400 above the floor of a shaft that is open from x = 0 on."""
    low = _quad((-900, -900, -400), (900, -900, -400), (900, 900, -400), (-900, 900, -400))
    walk = _quad((-900, -900, 0), (0, -900, 0), (0, 900, 0), (-900, 900, 0))
    return solid.Surfaces(np.array([*low, *walk], float), 0.0, 0.0, 800.0, deadly=deadly)


def test_an_area_that_kills_is_not_walked_through_or_fallen_into():
    # AI-788: a column of fire stands in the middle of every tower of Oblivion. sw_r3_2_on0 jumped off the
    # walk to a floor beside it, ran on in the air, touched it and was dead.
    column = zones.Zone((400.0, 0.0, 0.0), (270.0, 270.0, 1000.0), 0.0, True)
    start, below = [-200.0, 0.0, 0.0], [48.0, 0.0, -400.0]
    assert _shaft().way(start, [(below, 0.0)])
    way = _shaft(column).way(start, [(below, 0.0)])
    assert way is not None  # farther along the walk she comes down clear of it
    last, land = next((a, b) for a, b in zip([start, *way[1]], way[1], strict=False) if b[2] < a[2] - 100.0)
    wide = math.dist(last[:2], land[:2])
    carried = [[last[k] + (land[k] - last[k]) / wide * far for k in (0, 1)] for far in range(0, 334, 8)]
    assert min(math.dist(p, (400.0, 0.0)) for p in carried) > 270.0
    # On the floor below she goes round it.
    floor = _shaft(column)
    round_it = floor.way([48.0, 0.0, -400.0], [([752.0, 0.0, -400.0], 0.0)])
    legs = [p for a, b in zip([[48.0, 0.0, -400.0], *round_it[1]], round_it[1], strict=False)
            for p in floor.along(a, b)]
    assert min(math.dist(p[:2], (400.0, 0.0)) for p in legs) > 270.0
    assert not floor.heights(400.0, 0.0)


def test_the_pit_of_a_tower_is_no_place_to_come_down_beside():
    """Its rail is 72 wide. Five of six who meant to land on it after 475 units were in the pit (AI-867)."""
    names = ["oblivion\\citadel\\" + solid.PIT_RING, "rocks\\stone.nif"]
    keys = [(7, solid.NO, solid.NO)] * 3 + [(8, solid.NO, solid.NO)] * 2
    poses = [[0, 0, -256, 0, 0, turn, 1] for turn in (0, 1.57)] + [[90, 0, 0, 0, 0, 0, 1]] * 2 + [
        [100, 50, 0, 0, 0, 0, 2]]
    placed = solid.Placed(names, np.array(keys), np.array([0, 0, 1, 1, 0]), np.array(poses, float), Path())
    pit, = solid.pits(placed, 7)  # eight pieces make one ring
    assert solid.pits(placed, 9) == [] and solid.pits(placed, 8)[0].half[0] == 2 * pit.half[0]
    for x, z, inside in ((0, -332, True), (398, -165, True), (424, -248, False), (0, 299, False)):
        assert (pit.over(x, 0, 30) and abs(z - pit.pos[2]) < pit.half[2]) is inside
    # A walk beside it, and its rail 475 below: she comes down there no more.
    walk, rail = _quad((-900, 470, 299), (900, 470, 299), (900, 900, 299), (-900, 900, 299)), _quad(
        (-900, 340, -176), (900, 340, -176), (900, 460, -176), (-900, 460, -176))
    start, goal = [0.0, 600.0, 299.0], ([0.0, 350.0, -176.0], 0.0)
    for deadly, comes in (((), True), ((pit,), False)):
        floors = solid.Surfaces(np.array([*walk, *rail], float), 0.0, 400.0, 600.0, deadly=deadly)
        assert bool(floors.way(start, [goal])) is comes


@pytest.mark.parametrize(("health", "comes"), [(400.0, True), (60.0, False)])
def test_where_no_other_way_leads_down_she_falls_a_little_deeper(known, health, comes):
    walk = _quad((-900, -900, 547), (900, -900, 547), (900, 200, 547), (-900, 200, 547))
    low = _quad((-900, -900, 0), (900, -900, 0), (900, 900, 0), (-900, 900, 0))
    ground = known(solid.Surfaces(np.array([*walk, *low], float), 0.0, 0.0, 900.0))
    world = _walk(ground, _path((8, 400, 0), (8, 700, 0)), THERE, pos=[8.0, 8.0, 547.0])
    world.cur["hp"] = health
    out = footing.past(world, world.nav, [[8, 400, 0]], [8, 700, 0])
    assert bool(out and world.pos[2] < 100.0) is comes


@pytest.mark.parametrize("face", [
    [[0.1, 0.1, 0], [0.5, 0.1, 0], [0.1, 0.5, 0]],  # between the middles of the columns
    [[900, 900, 0], [950, 900, 0], [900, 950, 0]],  # outside of the square
])
def test_a_face_that_no_column_meets_is_no_error(face):
    """It ended batch1_knight_040 on open land (AI-814)."""
    columns, heights, stand = solid._sampled(np.array([face], np.float32), 0.0, 0.0, 8)
    assert len(columns) == len(heights) == len(stand) == 0
    solid.Surfaces(np.array([face], np.float32), 0.0, 0.0, 64.0)


@pytest.mark.parametrize("wide, through", [(32, False), (64, True)])
def test_a_gap_as_narrow_as_she_is_comes_after_the_way_round(known, wide, through):
    """Half the walks through a passage one column wide ended in it. batch1_good_227 pushed up between two
    rocks in the Realm of Peryite until the session was given up, with a way round beside them."""
    ground = known(_ground(_box(-170, 180, 0, 220, -10, 300), _box(wide, 180, wide + 170, 220, -10, 300)))
    _, way, _ = ground.way([wide / 2, 20, 0], [([wide / 2, 380, 0], 0.0)])
    assert (max(abs(x) for x, _, _ in way) <= wide) is through


@pytest.mark.parametrize("seed", range(6))
def test_the_steps_worked_out_at_once_are_those_of_the_rules_one_by_one(seed):
    """batch1_knight_070 stood still for 4 seconds among enemies, for a search spot by spot (AI-862)."""
    dice, faces = random.Random(seed), [*_box(-300, -300, 300, 300, -20, 0)]
    for _ in range(14):  # stairs, ledges, rails, low roofs
        x, y, z = dice.randrange(-300, 200), dice.randrange(-300, 200), dice.choice((0, 0, 24, 60, 100, 180))
        faces += _box(x, y, x + dice.randrange(16, 200), y + dice.randrange(16, 200), z,
                      z + dice.choice((8, 24, 30, 60, 110, 160)))
    faces += _quad((-300, 100, 0), (-100, 100, 0), (-100, 300, 171.3), (-300, 300, 171.3))
    n = 2 * math.ceil(256.0 / solid.GRAIN)
    hill = np.fromfunction(lambda i, j: 0.7 * solid.GRAIN * i - 180.37, (n, n))  # never right at a limit
    ground = solid.Surfaces(
        np.array(faces, np.float32), 0.0, 0.0, 256.0, land=(hill, np.full((n, n), 0.7)),
        deadly=[zones.Zone((100.0, 0.0, 0.0), (40.0, 40.0, 90.0), 0.0, True)])
    net, tight, hard = ground._net, 0, 0

    def pinched(i, j, z):
        return any(ground._blocked(i + a, j + b, z) and ground._blocked(i - a, j - b, z)
                   for a, b in ((1, 0), (0, 1)))

    assert net.spots == sorted((*divmod(c, n), h) for c, hs in ground.floors.items() for h in hs)
    for k, (i, j, z) in enumerate(net.spots):
        want = []
        for a, b in solid._ROUND:
            if not (0 <= i + a < n and 0 <= j + b < n):
                continue
            far = solid.GRAIN * (1.4142 if a and b else 1.0)
            for h in ground.floors.get((i + a) * n + j + b, ()):
                if not -solid.STEP - 4.0 <= h - z <= solid.STEP:
                    continue
                price = math.hypot(far, h - z)
                if h - z > solid.SLOW * far and ((i + a) * n + j + b, h) in ground._hill:
                    price += solid._TOIL * (h - z - solid.SLOW * far)
                    hard += 1
                if not ground.free(i + a, j + b, h):
                    tight += 1
                    if a and b or ground._blocked(i + a, j + b, h):
                        continue
                    price += 40.0
                if pinched(i + a, j + b, h) and not pinched(i, j, z):
                    price += solid._HELD_PRICE
                want.append(((i + a, j + b, h), price))
        got = [(net.spots[to], price) for to, price in net.walks(k)]
        assert [to for to, _ in got] == [to for to, _ in want]
        assert [price for _, price in got] == pytest.approx([price for _, price in want])
        assert not net.even[k] or not ground._leaps(i, j, z) and not ground._drops(i, j, z, solid.FALL)
    assert tight and hard and 0 < sum(net.even) < len(net.even)


# --- In the middle of a jump (AI-914) ---


def _aloft(world, high, floor=0.0):
    world.ground = NS(height=lambda space, x, y: floor)
    world.world = NS(worldspace=lambda cell: "0000003C")
    return {**world.cur, "cflags": 0, "world_frame": 500, "pos": [8.0, 8.0, high]}


def test_a_jump_does_not_take_her_off_her_path(known):
    """She was 180 above the land and her path 180 below her: that is no way lost."""
    world = _walk(known(_ground()), _path((8, 8, 0), (8, 100, 0), (8, 700, 0)), THERE)
    up, to = _aloft(world, 190.0), [8, 100, 0]
    assert footing.lost(up, to) and not footing.off(world, up, to)
    assert footing.feet(world, up) == [8.0, 8.0, 0.0]
    # Whoever is up there for longer stands on something.
    assert not footing.off(world, {**up, "world_frame": 540}, to) and not footing.off(
        world, {**up, "world_frame": 580}, to) and footing.off(world, {**up, "world_frame": 620}, to)
    down = {**up, "pos": [8.0, 8.0, 5.0], "world_frame": 700}
    assert not footing.off(world, down, to) and footing.feet(world, down) == down["pos"]
    assert not footing.off(world, {**up, "world_frame": 760}, to)  # the next jump
    assert not footing.off(world, {**up, "world_frame": 900}, to)  # and one after nobody had asked
    assert footing.off(world, {**up, "world_frame": 901}, [8, 100, 800])  # far above, from the ground too


def test_once_she_is_down_and_on_her_path_she_simply_goes_on(known, monkeypatch):
    world = _walk(known(_ground()), _path((8, 8, 0), (8, 100, 0), (8, 700, 0)), THERE)
    world.pos[2] = 190.0
    falls, step = [120.0, 0.0], world.step

    def fall(turn, kind):
        obs = step(turn, kind)
        if falls:
            world.pos[2] = obs["pos"][2] = falls.pop(0)
        return obs

    monkeypatch.setattr(world, "step", fall)
    world.cur = {**world.cur, "pos": [8.0, 8.0, 190.0]}
    out = footing.past(world, world.nav, [[8, 100, 0]], THERE, blocked=False)
    assert out["outcome"] == "landed" and out["over"] and out["steps"] == 2 and not falls
    assert "_footings" not in world.__dict__ or not world._footings  # no look was used up here


def test_surfaces_ignores_extreme_swim_sentinel():
    import numpy as np

    floor = np.array([[[-200.0, -200.0, 0.0], [200.0, -200.0, 0.0], [200.0, 200.0, 0.0]],
                      [[-200.0, -200.0, 0.0], [200.0, 200.0, 0.0], [-200.0, 200.0, 0.0]]], np.float32)
    surf = solid.Surfaces(floor, 0.0, 0.0, 64.0, swim=-2147483750.0)
    assert surf.heights(0.0, 0.0) == [0.0]
    assert np.all(np.isneginf(surf._afloat))
    assert all(z > -1e5 for z in surf._net.z)
