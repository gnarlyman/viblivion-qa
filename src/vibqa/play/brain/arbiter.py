"""Single decision boundary. This module never executes input or waits on a planner."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any

from vibqa.play.combat import FightAssessment
from vibqa.play.quests import DialogueCursor, DialogueOwner, DialogueStep
from vibqa.play.results import ActionCause, ActionResult, ActionStatus, Retry, Until
from vibqa.play.state import CharState, WorldSnapshot
from vibqa.play.ui import MenuStep, MenuTransactions, Search


class Tier(StrEnum):
    SAFETY = "safety"
    FIGHT = "fight"
    MENU_OR_DIALOGUE = "menu_or_dialogue"
    ACTIVE_STEP = "active_step"
    NEXT_PLAN_STEP = "next_plan_step"
    PLANNER_FALLBACK = "planner_fallback"


@dataclass(frozen=True, slots=True)
class PlanStep:
    action: str
    owner: str
    target: str | None = None
    until: Until | None = None


@dataclass(frozen=True, slots=True)
class BrainState:
    plan: tuple[PlanStep, ...] = ()
    active: PlanStep | None = None
    transaction: MenuTransactions | None = None
    search: Search = Search()
    awaiting_delta: bool = False
    delta_waits: int = 0
    dialogue: DialogueCursor | None = None
    refresh_pending: bool = False

    def __post_init__(self):
        object.__setattr__(self, "plan", tuple(self.plan))


@dataclass(frozen=True, slots=True)
class ArbiterDecision:
    action: str
    tier: Tier
    owner: str
    reason: str
    state: BrainState
    step: DialogueStep | MenuStep | None = None
    request_plan: bool = False


def _settle_active(state: BrainState, result: ActionResult | None) -> BrainState:
    """Consume only the committed step's receipt, even if an emergency will take this turn."""
    active = state.active
    if active is None or result is None:
        return state
    if result.goal_met is True:
        return replace(state, active=None)
    if result.retry == Retry.WHEN:
        delayed = replace(active, until=result.until)
        return replace(state, active=None, plan=(*state.plan, delayed))
    if result.status == ActionStatus.DONE:
        # A finished input alone cannot prove the step's postcondition.
        return state
    if result.status == ActionStatus.INTERRUPTED and result.retry == Retry.NOW:
        return state
    # A terminal failure ends this commitment. An immediate retry still passes admission.
    plan = (active, *state.plan) if result.retry == Retry.NOW else state.plan
    return replace(state, active=None, plan=plan)


def _safety(snapshot, obs):
    body = obs.get("body") or {}
    if obs.get("lava") or obs.get("in_lava") or body.get("in_lava"):
        return "escape_lava", "lava contact"
    remaining, full = body.get("breath"), body.get("breath_max")
    if obs.get("drowning") or (
        body.get("underwater")
        and isinstance(remaining, (int, float))
        and remaining <= max(2, (full or 0) * 0.2)
    ):
        return "surface", "low air"
    physics = snapshot.physics
    if obs.get("long_fall") or (physics.char_state == CharState.IN_AIR and (physics.fall_time or 0) >= 1.0):
        return "brace", "long fall"
    return None


def _menu(state, snapshot, obs, owner):
    top = obs.get("top_menu", 0)
    in_menu = obs.get("mode") == 2 or bool(top) or obs.get("modal") or obs.get("load_confirm")
    tier = Tier.MENU_OR_DIALOGUE
    if tx := state.transaction:
        if "top_menu" not in obs and obs.get("mode") == 1:
            obs = dict(obs, top_menu=0)
        step = tx.plan(obs, state.search)
        if state.awaiting_delta and step.kind != "cancel":
            if state.delta_waits < tx.max_stalls:
                waiting = replace(state, delta_waits=state.delta_waits + 1)
                return ArbiterDecision(
                    "observe", tier, "MenuTransactions", "waiting for inventory delta", waiting
                )
            step = MenuStep(
                "stop", result=ActionResult(ActionStatus.FAILED, ActionCause.UNCONFIRMED, goal_met=False)
            )
        if step.result is not None:
            state = replace(state, transaction=None, search=Search(), awaiting_delta=False, delta_waits=0)
        else:
            state = replace(state, search=step.search, awaiting_delta=step.kind == tx.verb)
        return ArbiterDecision(step.kind, tier, "MenuTransactions", tx.verb, state, step)
    if not in_menu:
        return None
    if state.dialogue is not None or top == 1009:
        step = owner.plan(obs, snapshot, state.dialogue or DialogueCursor())
        state = replace(state, dialogue=None if step.result else step.cursor)
        return ArbiterDecision(step.kind, tier, "DialogueOwner", step.topic or step.kind, state, step)
    # With no matching owner, no highlighted option is safe to accept.
    result = ActionResult(ActionStatus.INTERRUPTED, ActionCause.MENU, goal_met=False, retry=Retry.NOW)
    return ArbiterDecision(
        "cancel", tier, "Arbiter", "unexpected menu", state, MenuStep("cancel", result=result)
    )


class Arbiter:
    @staticmethod
    def next(
        state: BrainState,
        snapshot: WorldSnapshot,
        *,
        obs: Mapping[str, Any],
        fight: FightAssessment | None = None,
        result: ActionResult | None = None,
        transaction_result: ActionResult | None = None,
        ready: frozenset[Until] = frozenset(),
        cooldown: Callable[[PlanStep], bool] | None = None,
        dialogue_owner: DialogueOwner = DialogueOwner(),
    ) -> ArbiterDecision:
        """Supply result once for the active plan step. Transaction receipts are separate.

        Provide a fight assessment only for an active encounter. A planner reply replaces
        state.plan and clears refresh_pending. This decision never blocks awaiting it.
        """
        state = _settle_active(state, result)
        if transaction_result is not None and state.transaction is not None:
            state = replace(state, transaction=None, search=Search(), awaiting_delta=False, delta_waits=0)
        if state.dialogue is not None and obs.get("mode") != 2 and obs.get("top_menu", 0) == 0:
            state = replace(state, dialogue=None)
        if safety := _safety(snapshot, obs):
            action, reason = safety
            return ArbiterDecision(action, Tier.SAFETY, "Arbiter", reason, state)
        if fight is not None:
            return ArbiterDecision(fight.verdict, Tier.FIGHT, "FightModel", fight.verdict, state)
        if menu := _menu(state, snapshot, obs, dialogue_owner):
            return menu
        if active := state.active:
            return ArbiterDecision(active.action, Tier.ACTIVE_STEP, active.owner, "committed", state)
        for i, step in enumerate(state.plan):
            if step.until is not None and step.until not in ready:
                continue
            if cooldown and cooldown(step):
                continue
            active = replace(step, until=None)
            state = replace(state, active=active, plan=state.plan[:i] + state.plan[i + 1 :])
            return ArbiterDecision(active.action, Tier.NEXT_PLAN_STEP, active.owner, "eligible", state)
        return ArbiterDecision(
            "observe",
            Tier.PLANNER_FALLBACK,
            "Arbiter",
            "no eligible step",
            replace(state, refresh_pending=True),
            request_plan=not state.refresh_pending,
        )
