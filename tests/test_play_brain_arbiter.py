from dataclasses import FrozenInstanceError, replace

import pytest

from vibqa.play.brain import Arbiter, BrainState, PlanStep, Tier
from vibqa.play.combat import FightAssessment
from vibqa.play.results import ActionCause, ActionResult, ActionStatus, Retry, StateDelta, Until
from vibqa.play.state import WorldSnapshot
from vibqa.play.ui import MenuTransactions

WALK = PlanStep("walk", "nav", "AB")
TALK = PlanStep("talk", "quests", "CD")
WORLD = {"mode": 1, "top_menu": 0}
DIALOGUE = {"mode": 2, "top_menu": 1009, "topics": [{"label": "Gates", "new": True}]}
STATE = BrainState(active=WALK, plan=(TALK,))


def choose(state=STATE, obs=WORLD, **options):
    return Arbiter.next(state, WorldSnapshot.from_obs(obs), obs=obs, **options)


def assessment(verdict):
    return FightAssessment((), (), 0, 1, "route" if verdict == "leave" else None, verdict, 0.4)


@pytest.mark.parametrize(
    ("signals", "action"),
    [
        ({"lava": True}, "escape_lava"),
        ({"in_trap": True}, "leave_trap"),
        ({"body": {"in_lava": True}}, "escape_lava"),
        ({"body": {"underwater": 1, "breath": 3, "breath_max": 20}}, "surface"),
        ({"drowning": True}, "surface"),
        ({"body": {"char_state": 2, "fall_time": 1.8}}, "brace"),
    ],
)
def test_safety_preempts_fight_and_menu_without_losing_commitment(signals, action):
    decision = choose(obs=DIALOGUE | signals, fight=assessment("fight"))
    assert (decision.tier, decision.action) == (Tier.SAFETY, action)
    assert decision.state == STATE and choose(decision.state).state.active == WALK


def test_nobody_braces_for_a_fall_that_does_not_happen():
    stuck = {"body": {"char_state": 2, "fall_time": 24.9}, "hangs": True}
    assert choose(obs=DIALOGUE | stuck, fight=assessment("fight")).tier == Tier.FIGHT


@pytest.mark.parametrize("verdict", ["fight", "fight_at_choke", "help", "heal_first", "leave", "no_way_out"])
def test_fight_verdict_preempts_dialogue(verdict):
    decision = choose(obs=DIALOGUE, fight=assessment(verdict))
    assert (decision.tier, decision.owner, decision.action) == (Tier.FIGHT, "FightModel", verdict)
    assert decision.state == STATE


def test_no_stale_hazard_on_dry_land():
    obs = dict(WORLD, body=dict(underwater=0, breath=0, char_state=0, fall_time=5))
    assert choose(obs=obs).tier == Tier.ACTIVE_STEP


def test_dialogue_remembers_topics_and_releases_on_close():
    first = choose(obs=DIALOGUE)
    assert (first.tier, first.owner, first.action) == (Tier.MENU_OR_DIALOGUE, "DialogueOwner", "ask")
    assert first.step.topic == "Gates"
    closed = choose(first.state, DIALOGUE)
    assert closed.action == "close"
    resumed = choose(closed.state)
    assert resumed.state.dialogue is None and resumed.state.active == WALK
    assert choose(resumed.state, DIALOGUE).action == "ask"


def test_transaction_preempts_step_and_never_double_sends():
    tx = MenuTransactions("drop", "00000ABC")
    opening = choose(replace(STATE, transaction=tx))
    assert opening.action == "open_inventory" and opening.tier == Tier.MENU_OR_DIALOGUE
    obs = dict(mode=2, top_menu=1002, menu_tiles=[dict(i=5, li=0, tg=1, form_id=tx.form_id)])
    sent = choose(opening.state, obs)
    assert sent.owner == "MenuTransactions" and sent.action == "drop" and sent.step.tile == 5
    assert choose(sent.state, obs).action == "observe"
    settled = choose(sent.state, transaction_result=ActionResult(ActionStatus.DONE, goal_met=True))
    assert settled.tier == Tier.ACTIVE_STEP and settled.state == STATE


@pytest.mark.parametrize(
    "state",
    [
        STATE,
        replace(STATE, transaction=MenuTransactions("use", "AB")),
        replace(STATE, transaction=MenuTransactions("drop", "AB"), awaiting_delta=True),
        choose(obs=DIALOGUE).state,
    ],
)
def test_hijack_cancels_regardless_of_menu_owner(state):
    decision = choose(state, dict(mode=2, top_menu=1038))
    assert decision.tier == Tier.MENU_OR_DIALOGUE and decision.action == "cancel"
    result = decision.step.result
    assert (result.status, result.cause, result.goal_met, result.retry) == (
        ActionStatus.INTERRUPTED,
        ActionCause.MENU,
        False,
        Retry.NOW,
    )
    assert decision.state.transaction is None and decision.state.dialogue is None
    assert decision.state.active == WALK


@pytest.mark.parametrize(
    "receipt",
    [
        ActionResult(ActionStatus.DONE, goal_met=None),
        ActionResult(ActionStatus.DONE, goal_met=False, detail={"outcome": "done"}),
        ActionResult(ActionStatus.INTERRUPTED, ActionCause.ENEMY, retry=Retry.NOW),
    ],
)
def test_unverified_or_interrupted_step_is_held(receipt):
    decision = choose(result=receipt, cooldown=lambda step: True)
    assert decision.tier == Tier.ACTIVE_STEP and replace(decision.state, failures=()) == STATE
    assert bool(decision.state.failures) == (receipt.status == ActionStatus.DONE)
    assert not decision.request_vision


@pytest.mark.parametrize(
    "receipt",
    [
        ActionResult(ActionStatus.DONE, goal_met=True),
        ActionResult(ActionStatus.FAILED, goal_met=False),
        ActionResult(ActionStatus.IMPOSSIBLE),
        ActionResult(ActionStatus.NOTHING_TO_DO),
        ActionResult(ActionStatus.INTERRUPTED, retry=Retry.NEVER),
    ],
)
def test_terminal_receipt_advances_once(receipt):
    decision = choose(result=receipt)
    assert decision.tier == Tier.NEXT_PLAN_STEP and decision.action == "talk"
    assert replace(decision.state, failures=()) == BrainState(active=TALK)
    assert bool(decision.state.failures) == (receipt.status in (ActionStatus.FAILED, ActionStatus.IMPOSSIBLE))
    assert not decision.request_vision
    assert choose(decision.state).tier == Tier.ACTIVE_STEP


def test_receipt_is_consumed_even_during_preemption():
    decision = choose(result=ActionResult(ActionStatus.DONE, goal_met=True), fight=assessment("help"))
    assert decision.tier == Tier.FIGHT and decision.state.active is None
    assert choose(decision.state).action == "talk"


def test_retry_when_skips_until_condition_and_obeys_cooldown():
    locked = ActionResult(ActionStatus.IMPOSSIBLE, ActionCause.LOCKED, retry=Retry.WHEN, until=Until.KEY)
    next_step = choose(result=locked)
    assert next_step.action == "talk"
    assert next_step.state.plan == (replace(WALK, until=Until.KEY),)
    wait = choose(next_step.state, result=ActionResult(ActionStatus.DONE, goal_met=True))
    assert wait.request_plan and wait.action == "observe" and wait.tier == Tier.PLANNER_FALLBACK
    key = frozenset({Until.KEY})
    still = choose(wait.state, ready=key, cooldown=lambda p: p.target == "AB")
    assert not still.request_plan and still.state.plan == wait.state.plan
    resume = choose(still.state, ready=key)
    assert resume.state.active == WALK and resume.state.plan == ()


def test_retry_now_passes_admission_and_blocked_order_is_stable():
    rest = PlanStep("rest", "care", until=Until.SAFE)
    state = BrainState(active=WALK, plan=(rest, TALK))
    retry = ActionResult(ActionStatus.FAILED, ActionCause.MENU, retry=Retry.NOW)
    assert choose(state, result=retry).state.active == WALK
    decision = choose(state, result=retry, cooldown=lambda p: p.action == "walk")
    assert decision.action == "talk" and decision.state.plan == (WALK, rest)


def test_immutable_state_and_single_async_request():
    plan = []
    state = BrainState(plan=plan)
    plan.append(TALK)
    first = choose(state)
    assert first.tier == Tier.PLANNER_FALLBACK and first.request_plan and first.action == "observe"
    assert not choose(first.state).request_plan
    with pytest.raises(FrozenInstanceError):
        state.active = TALK


def test_missing_delta_expires_without_another_input():
    tx = MenuTransactions("drop", "AB", max_stalls=2)
    state = replace(STATE, transaction=tx, awaiting_delta=True)
    obs = dict(mode=2, top_menu=1002, menu_tiles=[dict(i=1, li=0, tg=1, form_id="AB")])
    for _ in range(tx.max_stalls):
        decision = choose(state, obs)
        assert decision.action == "observe"
        state = decision.state
    stop = choose(state, obs)
    assert stop.action == "stop" and stop.step.result.cause == ActionCause.UNCONFIRMED
    assert stop.state == STATE


def test_active_transaction_can_open_from_sparse_world_observation():
    state = replace(STATE, transaction=MenuTransactions("equip", "AB"))
    assert choose(state, {"mode": 1}).action == "open_inventory"
    assert choose(state, {"mode": 2}).action == "cancel"


@pytest.mark.parametrize("status", [ActionStatus.FAILED, ActionStatus.IMPOSSIBLE, ActionStatus.DONE])
def test_second_unsuccessful_attempt_requests_vision_once(status):
    receipt = ActionResult(
        status, ActionCause.NO_ROUTE, StateDelta(moved=1.9), goal_met=False, retry=Retry.NOW
    )
    first = choose(result=receipt)
    assert not first.request_vision and first.state.active == WALK
    assert first.state.failures[0].strikes == 1
    assert not choose(first.state).request_vision
    second = choose(first.state, result=receipt)
    assert second.request_vision and second.request_plan and second.state.refresh_pending
    assert "no_route" in second.failure_summary and "AB" in second.failure_summary
    assert second.state.active is None and second.state.plan == (TALK,)
    assert second.action == "observe" and second.state.failures[0].strikes == 2
    assert not choose(second.state).request_vision


def test_buckets_targets_actions_and_progress_are_independent():
    stuck = ActionResult(ActionStatus.DONE, goal_met=False)
    state = STATE
    for step, bucket in [(WALK, (1, 2)), (WALK, (1, 3)), (replace(WALK, target="X"), (1, 2)), (TALK, (1, 2))]:
        decision = choose(replace(state, active=step), result=stuck, spatial_bucket=bucket)
        assert not decision.request_vision
        state = decision.state
    assert len(state.failures) == 4
    moved = replace(stuck, effect=StateDelta(moved=70))
    progress = choose(replace(state, active=WALK), result=moved, spatial_bucket=(1, 2))
    assert not progress.request_vision and len(progress.state.failures) == 3
    retry = choose(progress.state, result=stuck, spatial_bucket=(1, 2))
    assert not retry.request_vision
    done = choose(retry.state, result=replace(stuck, goal_met=True), spatial_bucket=(1, 2))
    assert len(done.state.failures) == 2 and all(e.target != "AB" for e in done.state.failures)


def test_goal_distance_evidence_overrides_motion_and_resets_even_after_failure():
    failed = ActionResult(ActionStatus.FAILED, retry=Retry.NOW)
    first = choose(result=failed)
    reset = choose(first.state, result=failed, progressed=True)
    assert not reset.state.failures
    moving = ActionResult(ActionStatus.DONE, effect=StateDelta(moved=120), goal_met=False)
    loop = choose(first.state, result=moving, progressed=False)
    assert loop.request_vision


@pytest.mark.parametrize("obs, tier", [(dict(lava=True), Tier.SAFETY), (DIALOGUE, Tier.MENU_OR_DIALOGUE)])
def test_escalation_survives_preemption_and_pending_text_request(obs, tier):
    stuck = ActionResult(ActionStatus.DONE, goal_met=False)
    first = choose(result=stuck)
    decision = choose(replace(first.state, refresh_pending=True), obs, result=stuck)
    assert decision.tier == tier and decision.request_plan and decision.request_vision


def test_transaction_receipts_do_not_charge_an_unrelated_active_step():
    tx = MenuTransactions("equip", "AB")
    failed = ActionResult(ActionStatus.FAILED, ActionCause.UNCONFIRMED)
    first = choose(replace(STATE, transaction=tx), transaction_result=failed)
    second = choose(replace(first.state, transaction=tx), transaction_result=failed)
    assert second.request_vision and second.state.active == WALK
    assert second.state.failures[0].action == "equip"


def test_failure_history_is_bounded_and_no_receipt_does_not_count():
    state = STATE
    for i in range(80):
        state = choose(
            state, result=ActionResult(ActionStatus.DONE, goal_met=False), spatial_bucket=(i,)
        ).state
    assert len(state.failures) == 32 and state.failures[0].bucket == (48,)
    assert choose(state).state == state
