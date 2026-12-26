"""Rocks and other solid things: their shapes from the game's files, the floors they make, and the ways over
them (AI-648)."""

import math
import struct

import numpy as np
import pytest

from tests.walk_world import Rocks, network
from vibqa.play import footing, nif, skills, solid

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


@pytest.mark.parametrize("rise, walked", [(250.0, True), (420.0, False)])
def test_a_slope_is_walked_up_to_47_degrees(rise, walked):
    slope = _quad((-900, 100, 0), (900, 100, 0), (900, 400, rise), (-900, 400, rise))
    top = _quad((-900, 400, rise), (900, 400, rise), (900, 900, rise), (-900, 900, rise))
    assert (_way(_ground(slope, top), to=[8.0, 700.0, rise]) is not None) == walked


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
        monkeypatch.setattr(footing, "_surfaces", lambda s, o, reach: ground)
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


def test_without_a_way_the_other_remedies_have_their_turn(known):
    world = _walk(known(_block(300.0)), _path((8, 8, 0), (8, 700, 0)), THERE)
    assert footing.past(world, world.nav, [THERE], THERE) is None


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
    world._footings = [(world.cur["cell_id"], HERE)] * footing.SERIES
    assert footing.past(world, world.nav, [THERE], THERE) is None


def test_the_path_is_joined_where_she_can_walk_to_it(known):
    """The nearest point of the path is behind a wall that no jump goes over."""
    ground = known(_ground(_box(-300, 300, 900, 332, -10, 300)))
    grid = _path((8, 500, 0), (8, 800, 0), (-600, 100, 0), (-600, 700, 0), (8, 1000, 0))
    grid.adj[:] = [[1], [0, 4], [3], [2, 4], [1, 3]]
    world = _walk(ground, grid, (8, 800, 0), (8, 100, 0))
    assert footing.astray(world, grid, world.cur, [[8, 500, 0], [8, 800, 0]], [8, 800, 0])
    assert not footing.astray(world, grid, world.cur, [[8, 500, 0], [8, 800, 0]], [8, 800, 0])  # once a place
    world._strayed = []
    seen = []
    world._append = lambda name, row: seen.append((name, row))
    out = skills.travel(world, [8, 800, 0])
    assert out["outcome"] == "arrived", (out, world.pos)
    assert seen and seen[0][0] == "footings.jsonl" and seen[0][1]["by"] and "held" not in seen[0][1]


def test_open_ground_to_the_path_is_simply_walked(known):
    grid = _path((8, 500, 0), (8, 800, 0))
    world = _walk(known(_ground()), grid, (8, 800, 0), (8, 100, 0))
    assert not footing.astray(world, grid, world.cur, [[8, 500, 0], [8, 800, 0]], [8, 800, 0])


def test_held_up_on_a_way_she_takes_another(known, monkeypatch):
    ground = known(_block(88.0))
    world = _walk(ground, _path((8, 8, 0), (8, 160, 0), (8, 500, 0), (8, 700, 0)), THERE)
    onto, asked = footing.climb.onto, []

    def hop(session, top):
        asked.append(top)
        return {"outcome": "no_hold", "steps": 1, "frames": 50} if len(asked) == 1 else onto(session, top)

    monkeypatch.setattr(footing.climb, "onto", hop)
    out = footing.past(world, world.nav, [THERE], THERE)
    assert out["outcome"] == "past" and len(asked) == 2
    assert math.dist(asked[0][:2], asked[1][:2]) >= 32.0  # not at the same spot


def test_from_a_slope_she_slides_on_the_way_starts_at_the_floor_beside_it():
    ground = _ground(np.array([[[100, 0, 0], [100, 200, 0], [200, 200, 170]],
                               [[100, 0, 0], [200, 200, 170], [200, 0, 170]]], np.float32))
    assert not [h for h in ground.heights(150, 100) if h > 40]
    assert ground.way([150, 100, 85], [([8, 100, 0], 0.0)])
