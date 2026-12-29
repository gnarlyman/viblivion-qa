"""Movement consumers distinguish route evidence from interruptions."""

from vibqa.play import navguide
from vibqa.play.combat.movement import WalkResult
from vibqa.play.results import ActionCause as Cause
from vibqa.play.results import ActionResult
from vibqa.play.results import ActionStatus as Status


def test_route_failure_without_a_legacy_label_and_verified_progress():
    for met in (False, True):
        outcome = WalkResult.read(ActionResult(Status.FAILED, Cause.NO_ROUTE, goal_met=met))
        assert outcome.wedged is not met
        assert outcome.stranded is not met
        assert outcome.failed_approach is not met
        assert outcome.try_next_seat is not met


def test_hazards_end_trips_and_menus_also_interrupt_navigation():
    menu = ActionResult(Status.INTERRUPTED, Cause.MENU)
    assert WalkResult.read(menu).ends_trip
    assert menu in navguide.CUT
    assert "menu_opened" in navguide.CUT
    hazard = ActionResult(Status.INTERRUPTED, Cause.HAZARD)
    assert WalkResult.read(hazard).ends_trip
    assert hazard not in navguide.CUT


def test_timeout_can_count_as_following_but_does_not_reach_a_plant():
    result = WalkResult.read(ActionResult(Status.FAILED, Cause.TIME))
    assert result.followed and result.failed_approach and result.stranded
    assert not result.wedged and not result.try_next_seat


def test_specific_walk_evidence_survives_conversion():
    blocked = WalkResult.read({"outcome": "motion_blocked"})
    repeated = WalkResult.read(ActionResult.from_legacy("go_to", {"outcome": "same_blocked_route"}))
    assert blocked.receipt.cause == repeated.receipt.cause == Cause.NO_ROUTE
    assert blocked.wedged and not blocked.failed_approach
    assert not repeated.wedged and repeated.failed_approach
