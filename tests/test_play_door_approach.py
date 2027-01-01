"""Door walks use a reachable floor and still require a live crosshair pick."""

import math
from types import SimpleNamespace

import pytest
from walk_world import World, at, network

from vibqa.play import navgrid, skills
from vibqa.play import protocol as P

REF = "0002C43A"
# L5_terra_38 t493 and the Market District master geometry. The player is
# already at the stair approach, well below the door and beyond the arrival marker.
START = (31144.1426, 67719.4219, 3642.4172)
LANDING = (31212.988, 67822.305, 3645.885)
FOOT = (31074.1504, 67634.75, 3669.0)
TOP = (30966.5977, 67460.1406, 3813.0)
DOOR = (30950.46, 67415.42, 4032.64)


def _walk(*, grid=True, pick=True, hazard=False, exhausted=False, start=START, landing=LANDING, door=DOOR):
    graph = navgrid.NavGrid(pts=[LANDING, START, FOOT, TOP], adj=[[1], [0, 2], [1, 3], [2]])
    session = SimpleNamespace(
        new_game=True, seq=0, nav=graph if grid else None,
        names_index=SimpleNamespace(door_approach={REF: landing}),
        cur=dict(pos=list(start), rot=[0.0, math.radians(212.6)], mode=1, cflags=0,
                 cell_id="0001BD21", hp=100, nearby=[dict(ref=REF, ft=24, pos=list(door))]),
    )
    trace = []

    def step(tf, kind):
        obs = session.cur
        counts = sum(int(line.split()[2]) for line in tf.lines if "mouse_move" in line)
        yaw = obs["rot"][1] + counts / P.COUNTS_PER_RAD
        x, y, z = obs["pos"]
        if any(line.endswith("key_down 0x11") for line in tf.lines):
            x += math.sin(yaw) * 55
            y += math.cos(yaw) * 55
            # An idealized walk up the recorded staircase, with the graph's top still below the pivot.
            ratio = min(1, max(0, (START[1] - y) / (START[1] - TOP[1])))
            z = START[2] + ratio * (TOP[2] - START[2])
        aimed = kind in {"aim", "sweep", "confirm"} and (not grid or abs(z - TOP[2]) < 30)
        target = dict(ref=REF, form_type=24) if aimed and pick else None
        session.seq += 1
        session.cur = {
            **obs, "pos": [x, y, z], "rot": [0.0, yaw], "target": target,
            "frames_run": skills.MAX_FRAMES if exhausted else tf.frames, "hp": 60 if hazard else 100,
        }
        trace.append((kind, x, y))
        return session.cur

    session.step = step
    # One walk, not a whole trip (trip.py): that one goes on after the timer.
    return (skills._go_to if exhausted else skills.go_to)(session, REF), trace


@pytest.mark.parametrize("case_ft", [23, 28])
def test_item_behind_a_container_points_to_the_container(case_ft):
    book, case = "000A551D", "000A5500"
    session = SimpleNamespace(
        new_game=True, seq=0, nav=None, stuck_targets={},
        cur=dict(pos=[0.0, 0.0, 0.0], rot=[0.0, 0.0], mode=1, cflags=0, cell_id="0002C16E", hp=100,
                 nearby=[dict(ref=book, ft=21, pos=[0.0, 60.0, 150.0])]),
    )

    def step(tf, kind):
        session.seq += 1
        session.cur = {**session.cur, "target": dict(ref=case, form_type=case_ft), "frames_run": tf.frames}
        return session.cur

    session.step = step
    result = skills.go_to(session, book)
    assert result["outcome"] == "arrived_no_target"
    assert ("inside_container" in result) == (case_ft == 23)
    if case_ft == 23:
        assert result["inside_container"]["ref"] == case


@pytest.mark.parametrize("pick", [True, False])
def test_separated_landing_routes_to_door_side_anchor_then_checks_exact_pick(pick):
    result, trace = _walk(pick=pick)
    assert result["outcome"] == ("arrived" if pick else "arrived_no_target")
    assert result["replans"] == 1 and result["unstuck"] == 0
    movement = [y for kind, _, y in trace if kind == "walk"]
    assert movement == sorted(movement, reverse=True)
    assert movement[-1] <= TOP[1] + 60


def test_clearing_a_landing_without_graph_does_not_turn_back_to_it():
    result, trace = _walk(grid=False)
    assert result["outcome"] == "arrived"
    walks = [START[1], *(y for kind, _, y in trace if kind == "walk")]
    movement = [y for previous, y in zip(walks, walks[1:], strict=False) if abs(y - previous) > 1]
    assert movement[0] > START[1]  # The first forward pulse clears the landing radius.
    assert movement[-1] < START[1] - skills.WAYPOINT_ARRIVE
    assert movement[1:] == sorted(movement[1:], reverse=True)


def test_near_landing_still_uses_the_direct_walk_and_real_pick():
    start = (31045.0, 67555.0, 3720.0)
    door = (30950.46, 67415.42, 3815.0)
    landing = (30970.0, 67448.0, 3813.0)
    result, _ = _walk(start=start, door=door, landing=landing)
    assert result["outcome"] == "arrived" and result["replans"] == 0


def test_door_path_does_not_override_travel_hazards():
    result, trace = _walk(hazard=True)
    assert result["outcome"] == "hp_drop" and len(trace) == 1


def test_door_path_does_not_extend_the_walk_timeout():
    result, trace = _walk(exhausted=True)
    assert result["outcome"] == "timeout" and len(trace) == 1


def test_tent_door_with_its_point_above_the_centre_pole_is_found_by_looking_around():
    # v15ay: Savlian Matius's tent exit sat 126 above the player at 30 units; every look hit the pole.
    door, pole = "0002A5D8", "0002A5CD"
    session = SimpleNamespace(
        new_game=True, seq=0, nav=None, stuck_targets={door: 3, pole: 1},
        stuck_where={door: [[0.0, 30.0, 126.0]] * 3},
        cur=dict(pos=[0.0, 0.0, 0.0], rot=[0.0, 0.0], mode=1, cflags=1, cell_id="0002A5C0", hp=100,
                 nearby=[dict(ref=door, ft=24, pos=[0.0, 30.0, 126.0])]),
    )
    kinds = []

    def step(tf, kind):
        kinds.append(kind)
        session.seq += 1
        found = kinds.count("ring") >= 4
        target = dict(ref=door, form_type=24) if found else dict(ref=pole, form_type=28)
        session.cur = {**session.cur, "target": target, "frames_run": tf.frames}
        return session.cur

    session.step = step
    result = skills.go_to(session, door)
    assert result["outcome"] == "arrived" and kinds.count("ring") == 4
    # batch1_good_210 had just traded with Sergius Verus, and was told that he could not be reached
    assert session.stuck_targets == {pole: 1} and session.stuck_where == {}


@pytest.mark.parametrize("facing", [True, False])
def test_a_door_round_a_bend_is_come_at_from_straight_before_it(facing):
    # AI-490, the lower door to the Catacombs of Sancre Tor: no path leads there, and the rock beside its
    # tunnel stopped shara_after_060 every time. Whoever comes in through it looks into the tunnel.
    ref = "000341FD"
    s = World(walls=[((-55, -60), (400, -60))], refs=[dict(ref=ref, ft=24, pos=at(164, -335))],
              grid=network([(0, 900, 300), (0, 1200, 300)]))
    s.names_index.load_doors = {ref}
    s.names_index.door_approach = {ref: [*at(100, -274), *([math.radians(-45)] if facing else [])]}
    result = skills.go_to(s, ref)
    assert result["outcome"] == "arrived" and (result["unstuck"] == 0) is facing, result


@pytest.mark.parametrize(("down", "told"), [((2036.7, 1785.9, 7207.7, 0.1), None),
                                            ((67400.0, 68100.0, 1060.0, 0.5), [67400.0, 68100.0, 1060.0])])
def test_a_landing_far_from_its_door_is_not_in_front_of_it(down, told):
    # The portal out of the Realm of Peryite: its partner sets one down by the numbers of some room, 93,000
    # away. batch1_knight_224 swam out into the lava towards it, over and over.
    door = SimpleNamespace(pos=(67326.7, 67976.7, 1062.8), stand=None)
    session = SimpleNamespace(names_index=SimpleNamespace(door_approach={"000E7A92": list(down)}),
                              world=SimpleNamespace(_by_ref={0xE7A92: door}))
    assert skills.door_approach(session, "000E7A92") == told
