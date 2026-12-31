"""A thing that a mechanism waits for is held by the grab key and carried there."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import edges, zones
from vibqa.play import protocol as P
from vibqa.play.nav import carry
from vibqa.rt_play import minds, moves

TORCH, FIRST, SECOND = "00018D96", "00018D9E", "00018D9F"
BOX = zones.Zone((-3268.6, -5569.8, 669.7), (47.7, 47.7, 22.3), 0.0, False)

BRAZIER = """scn SE11brazierTriggerSCRIPT
begin onTrigger
    if getDisabled == 0
        if isActionRef SE11c2aTorchWidgetREF == 1
            disable
        endif
    endif
end
begin gameMode
    if isActionRef notInTheBox == 1
    endif
end
"""


def row(ref, kind="ACTI"):
    form = {"ACTI": 18, "MISC": 27}[kind]
    return {"ref": f"0x{ref}", "base": "0x00018D97", "ft": form, "pos": [0.0, 0.0, 0.0]}


def session(*near):
    boxes = {TORCH: {FIRST: BOX, SECOND: BOX}}
    return SimpleNamespace(carried=boxes, cur={
        "mode": 1, "pos": [0.0, 0.0, 0.0], "nearby": [row(TORCH, "MISC"), *map(row, near)]})


def test_a_script_names_the_thing_it_waits_for_in_its_box():
    assert carry.asked(BRAZIER) == {"se11c2atorchwidgetref"}
    assert carry.asked("begin onActivate\nif isActionRef player == 1\nendif\nend") == set()
    assert carry.asked("begin onTrigger\n; if isActionRef someREF == 1\nend") == set()


def test_a_box_that_was_touched_waits_no_more():
    assert set(carry.waiting(session(FIRST, SECOND), TORCH)) == {FIRST, SECOND}
    assert set(carry.waiting(session(SECOND), TORCH)) == {SECOND}  # its trigger has left the game
    assert carry.waiting(session(FIRST), "0001ABCD") == {}
    assert carry.waiting(SimpleNamespace(cur={"mode": 1, "pos": [0, 0, 0], "nearby": []}), TORCH) == {}


def test_the_key_stays_down_past_the_end_of_a_step_in_real_time():
    still = carry.Holding(7, 6, False, [], hold=False).text().splitlines()
    assert "carry 0x2C" in still and still[-2:] == ["0 key_down 0x2C", "end"]
    fwd = P.KEY_DIK["forward"]
    walk = carry.Holding(7, 6, False, [f"0 key_down 0x{fwd:02X}", f"5 key_up 0x{fwd:02X}"], hold=False)
    assert {f"carry 0x{fwd:02X}", "carry 0x2C"} <= set(walk.text().splitlines())
    assert "carry" not in carry.Holding(7, 6, False, []).text()  # the shim lets all of them go at a stop


def test_the_boxes_are_visited_on_the_shortest_way():
    spots = {"far": [0.0, 900.0, 0.0], "near": [0.0, 300.0, 0.0], "mid": [0.0, 600.0, 0.0]}
    assert carry.order(lambda a, b: [list(b)], [0.0, 0.0, 0.0], spots) == ["near", "mid", "far"]


def test_she_looks_down_as_far_as_the_box_lies_below_her_eyes():
    eye = [0.0, 0.0, 719.0]
    assert carry.pitch_to(eye, BOX, 144.0) == pytest.approx(math.degrees(math.asin((719 - 669.7) / 144)))


def test_a_turn_on_the_spot_is_one_step_that_the_thing_can_follow():
    run = carry._Run(SimpleNamespace(seq=3, cur={}, nav=SimpleNamespace(for_cell=lambda _: None)), TORCH, {})
    turn = run._spin(180.0, 0.0, back=False)
    pushed = [int(line.split()[2]) for line in turn.lines if "mouse_move" in line]
    assert sum(pushed) == P.look_counts(180.0, 0.0)[0]
    assert max(pushed) <= math.ceil(P.look_counts(carry.SPIN, 0.0)[0]) + 1
    assert len(pushed) < turn.frames


@pytest.mark.parametrize("rests", [False, True])
def test_a_thing_that_lies_against_something_is_turned_off_it(rests):
    # The second brazier in Chatterhall: the torch lay at a post, 50 units from its place, and she waited for
    # it to come nearer until the time was up.
    box = zones.Zone((-2717.0, -4421.6, 506.9), (47.7, 47.7, 22.3), 0.0, False)
    cur = {"mode": 1, "pos": [-2608.0, -4520.0, 446.0], "rot": [math.radians(25.0), math.radians(26.0), 0.0],
           "eye": 119.0, "frames_run": 15}
    held, post, turns = 141.0, [-2572.0, -4446.0, 531.0], []

    def place():
        eye, (down, yaw, _) = carry._eye(cur), cur["rot"]
        flat = held * math.cos(down)
        at = [eye[0] + flat * math.sin(yaw), eye[1] + flat * math.cos(yaw), eye[2] - held * math.sin(down)]
        if rests and abs(P.wrap180(math.degrees(yaw) - 26.0)) < 20.0:
            at = post
        cur["nearby"] = [{**row(TORCH, "MISC"), "pos": at}]
        if not math.dist(at[:2], box.pos[:2]) < 45.0:
            cur["nearby"].append(row(FIRST))

    def step(turn, kind):
        moved = [line.split() for line in turn.lines if "mouse_move" in line]
        for axis, i, one in ((1, 2, P.look_counts(90.0, 0.0)[0]), (0, 3, P.look_counts(0.0, 90.0)[1])):
            cur["rot"][axis] += math.radians(90.0 * sum(int(m[i]) for m in moved) / one)
        turns.append(sum(int(m[2]) for m in moved))
        place()
        return cur

    place()
    s = SimpleNamespace(seq=3, cur=cur, step=step, carried={TORCH: {FIRST: box}},
                        nav=SimpleNamespace(for_cell=lambda _: None))
    run = carry._Run(s, TORCH, {FIRST: box})
    run.held = held
    assert run._to(box, FIRST, [cur["pos"], list(box.pos)]) is None and len(turns) < 12


def test_carrying_is_a_walk_for_the_guard_at_the_edges():
    """Next to a step of 90 units the step back to arm's length was taken from her (lab_carry11)."""
    assert "carry" in edges.WALKS


def test_a_thing_that_places_wait_for_is_offered():
    view = {"nearby": [{"ref": TORCH, "type": "MISC", "name": "Ritual Torch", "dist": 200.0},
                       {"ref": "0001ABCD", "type": "MISC", "name": "Bowl", "dist": 90.0}]}
    carry.mark(session(FIRST, SECOND), view)
    assert view["nearby"][0]["carry_it"].startswith("2 places wait") and "carry_it" not in view["nearby"][1]
    offered, = moves._thing(view["nearby"][0], None)
    assert offered.action == {"type": "carry", "ref": TORCH}
    assert "carry" in minds.STEPS and '`carry {"ref"}`' in minds.PLANNER
