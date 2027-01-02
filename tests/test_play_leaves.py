"""What stands beside a shut door on her side is not behind it (AI-1262)."""

import math
from types import SimpleNamespace

import numpy as np
import pytest

from vibqa.play import skills
from vibqa.play.nav import leaves

DOOR = "04001568"
WIDE = (0.0, 1.0, -0.3)  # the double door of Sundercliff Watch: 267 along its x, 48 thick
HERS, KNAPSACK, STEWARD = [4335.0, -1874.0, 7515.0], [4466.2, -1959.5, 7584.4], [5058.9, -1864.1, 7566.2]


def _before_it(**more):
    door = {"ref": f"0x{DOOR}", "base": "0x0400158A", "ft": 24, "open_state": 3, "locked": 0,
            "pos": [4509.4, -1856.0, 7552.0], "mid": [4508.6, -1856.2, 7633.6], "rad": 183.1}
    return SimpleNamespace(**{
        "names_index": SimpleNamespace(load_doors=set(), door_rot={DOOR: -math.pi / 2}),
        "door_leaves": {"0400158A": WIDE},
        "cur": {"mode": 1, "pos": HERS, "rot": [0.0, 1.55], "nearby": [door],
             "target": {"ref": f"0x{DOOR}", "form_type": 24}}, **more})


def test_the_knapsack_beside_the_door_is_on_her_side():
    """Mograsha was refused it four times, and gave it up (vanilla_new_knight_065, steps 156-182)."""
    s = _before_it()
    assert skills.shut_door_between(s, s.cur, KNAPSACK) is None
    assert skills.shut_door_between(s, s.cur, STEWARD) == DOOR


@pytest.mark.parametrize("unknown", [
    {"door_leaves": {}}, {"door_leaves": None},
    {"names_index": SimpleNamespace(load_doors=set(), door_rot={})}])
def test_without_its_leaf_the_ball_around_the_door_has_to_do(unknown):
    s = _before_it(**unknown)
    assert skills.shut_door_between(s, s.cur, KNAPSACK) == DOOR


def _box(x, y, z=180.0, at=(0.0, 0.0)):
    return np.array([[at[0] + i * x / 2, at[1] + j * y / 2, k * z]
                     for i in (-1, 1) for j in (-1, 1) for k in (0, 1)])


@pytest.mark.parametrize("corners, leaf", [
    ([_box(267, 48)], (0.0, 1.0, 0.0)), ([_box(25, 146, at=(10, 53))], (1.0, 0.0, 10.0)),
    ([_box(99, 86)], None),  # a trapdoor
    ([np.zeros((0, 3))], None), ([], None)])
def test_the_model_says_which_way_it_faces(corners, leaf):
    assert leaves._leaf(corners) == leaf


@pytest.mark.parametrize("rot, before, behind", [
    (0.0, (-80, 30), (80, 30)), (math.pi / 2, (30, 80), (30, -80)), (math.pi, (80, 0), (-80, 0))])
def test_the_leaf_turns_with_the_door_clockwise(rot, before, behind):
    row = {"base": "0x00000D00", "pos": [0.0, 0.0, 0.0]}
    faces = {"00000D00": (1.0, 0.0, 0.0)}
    assert leaves.same_side(faces, row, rot, before, [2 * v for v in before])
    assert not leaves.same_side(faces, row, rot, before, behind)
