import json
from dataclasses import FrozenInstanceError

import pytest

from vibqa.play.brain import PlannerRequest, PlanStep, build_vision_prompt, parse_visual_diagnosis
from vibqa.play.state import WorldSnapshot


def diagnosis(**changes):
    return json.dumps(
        dict(
            obstacle="Swimming below a cliff",
            tactic="shore_side",
            avoid_spot=[-138498, 49653, 14899],
            steps=[
                dict(action="walk", owner="nav", target="mine"),
                dict(action="enter", owner="nav", target="mine"),
            ],
        )
        | changes
    )


def test_diagnosis_carries_the_physical_change_to_the_plan():
    result = parse_visual_diagnosis(diagnosis())
    first, second = result.steps
    assert result.tactic == first.approach == "shore_side"
    assert first.avoid == second.avoid == ((-138498, 49653, 14899),)
    assert second.approach is None and first.target == "mine"
    with pytest.raises(FrozenInstanceError):
        result.tactic = "flank_left"
    with pytest.raises(ValueError):
        parse_visual_diagnosis(diagnosis(), previous_approach="shore_side")


@pytest.mark.parametrize(
    "tactic", ["shore_side", "drop_from_above", "flank_left", "flank_right", "alternate_entry"]
)
def test_unknown_spot_never_invents_coordinates(tactic):
    result = parse_visual_diagnosis(diagnosis(tactic=tactic, avoid_spot=None))
    assert result.steps[0].approach == tactic and not result.steps[0].avoid


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "[]",
        "{}",
        "null",
        "answer: " + diagnosis(),
        diagnosis() + " trailing",
        diagnosis().replace('"tactic":', '"tactic": "flank_left", "tactic":'),
        diagnosis(extra="bad"),
        diagnosis(obstacle=" "),
        diagnosis(tactic="jump"),
        diagnosis(avoid_spot=[1, 2]),
        diagnosis(avoid_spot="abc"),
        diagnosis(avoid_spot=[1, 2, True]),
        diagnosis(avoid_spot=[1, 2, float("nan")]),
        diagnosis(avoid_spot=[1, 2, float("inf")]),
        diagnosis(steps=[]),
        diagnosis(steps=[{}]),
        diagnosis(steps=["walk"]),
        diagnosis(steps=[dict(action="walk", owner="nav", script="bad")]),
        diagnosis(steps=[dict(action="walk", owner="nav", target=12)]),
        diagnosis(steps=[dict(action="walk", owner="nav", approach="flank_left")]),
        diagnosis(steps=[dict(action="walk", owner="nav")] * 9),
    ],
)
def test_reject_malformed_or_ambiguous_diagnosis(raw):
    with pytest.raises(ValueError):
        parse_visual_diagnosis(raw)


def test_prompt_keeps_frames_out_of_text():
    world = WorldSnapshot.from_obs(dict(pos=[2, 3, 4], cell_id="AB"))
    request = PlannerRequest(
        1, world, "Enter the mine", (b"old-image-data", b"recent-image-data"), "walk failed twice"
    )
    prompt = build_vision_prompt(request)
    assert all(
        s in prompt
        for s in ("Enter the mine", "walk failed twice", "shore_side", "avoid_spot", "2.0,3.0,4.0")
    )
    assert "image-data" not in prompt and "image-data" not in repr(request)
    assert PlannerRequest(1, world).frames == ()
    with pytest.raises(ValueError):
        PlannerRequest(1, world, frames=(b"",))


def test_plan_step_freezes_points_and_checks_approach():
    points = [[1, 2, 3]]
    step = PlanStep("walk", "nav", avoid=points)
    points[0][0] = 20
    assert step.avoid == ((1, 2, 3),)
    with pytest.raises(ValueError):
        PlanStep("walk", "nav", approach="try again")
    with pytest.raises(ValueError):
        PlanStep("walk", "nav", avoid=((0, 1, True),))
