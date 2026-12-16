"""The Weynon Priory leg requires the attack, escort, and exact arrival stages."""

from pathlib import Path

import pytest

from vibqa.play import judge

_FIND_HEIR = "q0001E725"
_WEYNON_PRIORY = "q0001E726"


def _obs(stages, *, martin=True, **overrides):
    return {
        "mode": 1,
        "hp": 80,
        "fade_lock": 0,
        "watch": {
            _FIND_HEIR: {"done": [50] if martin else []},
            _WEYNON_PRIORY: {"stage": max(stages, default=0), "done": stages},
        },
        **overrides,
    }


def _check(*observations, actor="model", forced_stop=False):
    goal = judge.load_goal("weynon_priory")
    turns = [
        {"turn": i, "actor": actor, "before": before, "after": after}
        for i, (before, after) in enumerate(zip(observations, observations[1:], strict=False), 1)
    ]
    return judge.judge_success(turns, goal, forced_stop=forced_stop)


def test_goal_uses_clean_lineage_and_fits_the_quest_watch_limit():
    goal = judge.load_goal("weynon_priory")
    assert judge.is_new_game_lineage(goal["id"])
    assert judge.judge_for(goal["id"], goal) is judge.judge_success
    assert all(len(quest.split(":")[1:]) <= 8 for quest in goal["private"]["watch"].split(","))
    assert (Path(judge.__file__).parent / "walkthroughs" / goal["walkthrough"]).is_file()


def test_attack_and_escort_are_separate_from_settled_arrival():
    start, attack, escort = _obs([]), _obs([10]), _obs([10, 30])
    arriving = _obs([10, 30, 50], fade_lock=1)
    safe = _obs([10, 30, 50])
    report = _check(start, attack, escort, arriving, safe)

    assert report["verdict"] == "passed"
    assert report["checks"]["gate_turns"] == {"priory_attacked": 1, "escort_agreed": 2, "temple_arrival": 4}
    assert report["checks"]["final"][_WEYNON_PRIORY]["done"] == [10, 30, 50]
    assert _check(start, attack, escort, arriving)["checks"]["gate"] == "escort_agreed"
    assert _check(escort, safe)["verdict"] == "passed"  # A real escort checkpoint can continue the journey.


@pytest.mark.parametrize(
    ("stages", "overrides"),
    [
        ([30, 50], {}),
        ([10, 50], {}),
        ([10, 30, 100], {}),
        ([10, 30, 50], {"martin": False}),
        ([10, 30, 50], {"hp": 0}),
        ([10, 30, 50], {"mode": 2}),
        ([10, 30, 50], {"fade_lock": 1}),
    ],
)
def test_incomplete_or_unsettled_quests_do_not_pass(stages, overrides):
    report = _check(_obs([]), _obs(stages, **overrides))
    assert report["verdict"] == "failed"
    assert report["checks"]["complete_turn"] is None


def test_arrival_is_not_credited_to_a_completed_seed_or_assisted_run():
    done = _obs([10, 30, 50])
    stale = _check(done, done)
    assert stale["verdict"] == "failed"
    assert "goal already complete at checkpoint" in stale["reasons"]
    assert _check(_obs([]), done, actor="human")["verdict"] == "failed"
    assert _check(_obs([]), done, forced_stop=True)["verdict"] == "failed"


def test_watch_fault_blocks_verification_even_if_arrival_follows():
    fault = _obs([])
    fault["watch"][_WEYNON_PRIORY] = "fault"
    report = _check(_obs([]), fault, _obs([10, 30, 50]))
    assert report["verdict"] == "failed"
    assert report["checks"]["watch_faults"] == 1
