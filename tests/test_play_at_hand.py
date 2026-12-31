"""AI-847: things that lie together are taken one after the other, without looking up in between."""

import math
from types import SimpleNamespace

import pytest

from vibqa.play import protocol as P
from vibqa.play import skills


def thing(ref, x, y, z=0.0, ft=25):
    return {"ref": ref, "base": ref, "ft": ft, "pos": [x, y, z]}


def obs(*nearby, yaw=0.0, pitch=0.0, **more):
    return {"mode": 1, "pos": [0.0, 0.0, 0.0], "rot": [math.radians(pitch), math.radians(yaw)],
            "nearby": list(nearby), "frames_run": 5, **more}


def refs(rows):
    return [r["ref"] for r in rows]


def test_what_is_in_reach_goes_by_the_turn_and_the_rest_by_distance():
    now = obs(thing("00000B01", -60, 10), thing("00000B02", 10, 65), thing("00000B03", 30, 60),
              thing("00000B04", 0, 400), thing("00000B05", 0, 300), yaw=10.0)
    rows = P.nearby_raw(now)
    order = refs(skills.next_at_hand(now, rows))
    assert order[:2] == ["00000B02", "00000B03"] and order[2:] == ["00000B01", "00000B05", "00000B04"]


def test_a_thing_too_high_to_reach_does_not_come_first():
    now = obs(thing("00000B01", 0, 20, z=400), thing("00000B02", 80, 0))
    assert refs(skills.next_at_hand(now, P.nearby_raw(now)))[0] == "00000B02"


@pytest.mark.parametrize("ft, dist, on_it", [
    (25, 160, True), (31, 160, True), (35, 160, False), (25, 900, False)])
def test_the_last_steps_to_what_lies_still_are_walked_with_the_view_on_it(ft, dist, on_it):
    now = obs(thing("00000B01", 0, dist, ft=ft))
    row = P.nearby_raw(now)[0]
    pitch = skills._view_on(now, row, 0.0, -1.0)
    assert (pitch > 20) if on_it else pitch == -1.0


def test_the_first_look_does_not_stop_at_what_lies_on_the_way():
    turns = []
    s = SimpleNamespace(seq=1, new_game=True, cur=obs(thing("00000B01", 60, 60)),
                        names_index=None, world=None)

    def step(turn, kind):
        turns.append((kind, turn.stop_on_target))
        s.cur = {**s.cur, "target": {"ref": "0x00000B01", "form_type": 25}}
        return s.cur

    s.step = step
    out = skills._aim(s, "00000B01", s.cur, 0, 0, lambda outcome, **extra: {"outcome": outcome, **extra})
    assert out["outcome"] == "arrived" and turns == [("aim", False)]


def test_a_look_that_ran_past_a_thin_thing_comes_back_to_it():
    """The game says a frame late what is under the crosshair. Urzara stood before the last handle of Fort
    Bulwark four times, and her view had always gone on to the stone behind it."""
    pose, sent, HANDLE, STONE = [0.0], [], "0x00000B01", "0x00000C01"
    s = SimpleNamespace(seq=1, new_game=True, cur=obs(thing("00000B01", 60, 60)))
    look = P.TurnFile(1, 3, True, ["0 mouse_move -44 52", "1 mouse_move -43 52"])

    def step(turn, kind):
        sent.append(turn.lines)
        pose[0] += sum(int(line.split()[2]) for line in turn.lines)
        s.cur = {**s.cur, "stop_reason": "completed", "frames_run": turn.frames,
                 "target": {"ref": HANDLE if pose[0] == -44 else STONE}}
        return s.cur

    s.step = step
    pose[0] = -87.0  # where the look has ended, a frame after it crossed the handle
    crossed = {**s.cur, "stop_reason": "target_changed", "frames_run": 3, "target": {"ref": HANDLE}}
    now, steps, frames = skills._hold_on(s, "00000B01", crossed, look)
    assert skills._target_ref(now) == "00000B01" and (steps, frames) == (2, 8)
    assert sent == [[], ["0 mouse_move 43 -52"]]
    pose[0], sent[:] = -44.0, []
    assert skills._hold_on(s, "00000B01", crossed, look)[1] == 1 and sent == [[]]  # it holds: nothing to undo
    done = {**crossed, "stop_reason": "completed"}
    assert skills._hold_on(s, "00000B01", done, look) == (done, 0, 0)
