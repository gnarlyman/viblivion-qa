"""Repeated jumps in one action (AI-251 v16m: about 290 single-jump turns for one Acrobatics rank)."""

import pytest

from vibqa.play import protocol as P
from vibqa.play.v3 import validate_reply_v3


def _reply(action):
    return {"action": action, "why": "Practice Acrobatics.", "note": "Jumping in a safe street."}


def test_jump_count_is_accepted_and_compiled_as_spaced_presses():
    out = validate_reply_v3(_reply({"type": "press", "key": "jump", "count": 10}), clean=True)
    assert out["action"] == {"type": "press", "key": "jump", "count": 10}
    tf = P.compile_action(out["action"], 7)
    downs = [ln for ln in tf.lines if "key_down" in ln]
    assert len(downs) == 10
    assert [int(ln.split()[0]) for ln in downs] == [i * P.JUMP_REPEAT_FRAMES for i in range(10)]
    assert tf.frames <= P.MAX_TURN_FRAMES


def test_single_jump_and_count_one_keep_the_plain_press():
    one = validate_reply_v3(_reply({"type": "press", "key": "jump", "count": 1}), clean=True)
    assert one["action"] == {"type": "press", "key": "jump"}
    assert P.compile_action(one["action"], 1).frames == P.PRESS_FRAMES


@pytest.mark.parametrize(
    "action",
    [
        {"type": "press", "key": "jump", "count": 11},
        {"type": "press", "key": "jump", "count": 0},
        {"type": "press", "key": "jump", "count": True},
        {"type": "press", "key": "sneak", "count": 3},
    ],
)
def test_bad_counts_are_rejected(action):
    with pytest.raises(P.ActionError):
        validate_reply_v3(_reply(action), clean=True)


def test_cast_count_spaces_casts_so_each_animation_finishes():
    out = validate_reply_v3(_reply({"type": "press", "key": "cast", "count": 4}), clean=True)
    tf = P.compile_action(out["action"], 3)
    downs = [int(ln.split()[0]) for ln in tf.lines if "key_down" in ln]
    assert downs == [i * P.REPEAT_FRAMES["cast"] for i in range(4)]
    assert tf.frames <= P.MAX_TURN_FRAMES
    with pytest.raises(P.ActionError):
        validate_reply_v3(_reply({"type": "press", "key": "cast", "count": 5}), clean=True)


def test_repeated_jumps_need_gameplay():
    with pytest.raises(P.ActionError):
        validate_reply_v3(
            _reply({"type": "press", "key": "jump", "count": 5}), clean=True, menu_kind="inventory"
        )
