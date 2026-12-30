"""Single decision boundary. This module never executes input or waits on a planner."""

from __future__ import annotations

import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass, replace
from enum import StrEnum
from typing import Any, Literal, get_args

from vibqa.play.combat import FightAssessment
from vibqa.play.quests import LEAVES_GAME, DialogueCursor, DialogueOwner, DialogueStep
from vibqa.play.results import ActionCause, ActionResult, ActionStatus, Retry, Until
from vibqa.play.state import CharState, WorldSnapshot
from vibqa.play.ui import MenuStep, MenuTransactions, Search

Approach = Literal["shore_side", "drop_from_above", "flank_left", "flank_right", "alternate_entry"]
Point = tuple[float, float, float]
SpatialBucket = str | tuple[int, ...]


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
    approach: Approach | None = None
    avoid: tuple[Point, ...] = ()

    def __post_init__(self):
        if self.approach is not None and self.approach not in get_args(Approach):
            raise ValueError("Unknown physical approach")
        points = tuple(tuple(p) for p in self.avoid)
        if any(
            len(p) != 3 or any(type(v) not in (int, float) or not math.isfinite(v) for v in p) for p in points
        ):
            raise ValueError("Avoid points require three finite coordinates")
        object.__setattr__(self, "avoid", points)


@dataclass(frozen=True, slots=True)
class Failure:
    action: str
    target: str | None
    bucket: SpatialBucket | None
    strikes: int
    status: ActionStatus
    cause: ActionCause
    approach: Approach | None

    def summary(self) -> str:
        return (
            f"{self.strikes} unsuccessful attempts: {self.action} target={self.target!r}, "
            f"bucket={self.bucket!r}, approach={self.approach!r}, "
            f"last={self.status.value}/{self.cause.value}"
        )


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
    failures: tuple[Failure, ...] = ()

    def __post_init__(self):
        object.__setattr__(self, "plan", tuple(self.plan))
        object.__setattr__(self, "failures", tuple(self.failures)[-32:])


@dataclass(frozen=True, slots=True)
class ArbiterDecision:
    action: str
    tier: Tier
    owner: str
    reason: str
    state: BrainState
    step: DialogueStep | MenuStep | None = None
    request_plan: bool = False
    request_vision: bool = False
    failure: Failure | None = None

    @property
    def failure_summary(self) -> str:
        return self.failure.summary() if self.failure else ""


def _track(
    state: BrainState,
    step: PlanStep,
    result: ActionResult,
    bucket: SpatialBucket | None,
    progressed: bool | None,
) -> tuple[BrainState, Failure | None]:
    """Only receipts count. A blocked step may still produce incidental movement or HP ticks."""
    effect = result.effect
    hard_failure = result.status in (ActionStatus.FAILED, ActionStatus.IMPOSSIBLE)
    incomplete = result.goal_met is False and result.status != ActionStatus.INTERRUPTED
    if progressed is None:
        progressed = bool(effect.cell or effect.quest or effect.items or effect.gold or effect.menu)
        if not hard_failure:
            # Ignore small collision jitter. Callers with distance-to-goal evidence override this.
            progressed |= (effect.moved or 0) >= 8
            if step.owner != "nav":
                progressed |= effect.hp > 0 or effect.mp > 0
    if not (
        progressed or result.goal_met or hard_failure or incomplete or result.status == ActionStatus.DONE
    ):
        return state, None
    prior = 0
    others = []
    for entry in state.failures:
        if (entry.action, entry.target) == (step.action, step.target) and (
            result.goal_met or entry.bucket == bucket
        ):
            prior = entry.strikes
        else:
            others.append(entry)
    if progressed or result.goal_met:
        return replace(state, failures=tuple(others)), None
    hit = Failure(step.action, step.target, bucket, prior + 1, result.status, result.cause, step.approach)
    updated = replace(state, failures=(*others, hit))
    return updated, hit if hit.strikes >= 2 else None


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
    if obs.get("in_trap"):
        return "leave_trap", "a trap fires here"
    remaining, full = body.get("breath"), body.get("breath_max")
    if obs.get("drowning") or (
        body.get("underwater")
        and isinstance(remaining, (int, float))
        and remaining <= max(2, (full or 0) * 0.2)
    ):
        return "surface", "low air"
    physics = snapshot.physics
    falling = physics.char_state == CharState.IN_AIR and (physics.fall_time or 0) >= 1.0
    if obs.get("long_fall") or falling and not obs.get("hangs"):
        return "brace", "long fall"
    return None


def _menu(state, snapshot, obs, owner):
    top = obs.get("top_menu", 0)
    if menu_hijacked(obs):
        result = ActionResult(ActionStatus.INTERRUPTED, ActionCause.MENU, goal_met=False, retry=Retry.NOW)
        clean = replace(
            state, transaction=None, dialogue=None, search=Search(), awaiting_delta=False, delta_waits=0
        )
        return ArbiterDecision(
            "cancel",
            Tier.MENU_OR_DIALOGUE,
            "Arbiter",
            "menu hijack",
            clean,
            MenuStep("cancel", result=result),
        )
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


def menu_hijacked(obs: Mapping[str, Any]) -> bool:
    top = obs.get("top_menu")
    if (
        top in (1038, "LoadMenu", "load_menu", "load_confirm")
        or obs.get("menu_class") not in (None, 0, top)
        or any(obs.get(k) for k in ("modal", "LoadMenu", "load_confirm", "load_menu"))
    ):
        return True
    menu = obs.get("menu") or {}
    if (
        menu.get("kind") in ("LoadMenu", "load_menu", "load_confirm", "modal", "menu_1038")
        or any(menu.get(k) for k in ("modal", "load_confirm", "load_menu", "LoadMenu"))
        or any(LEAVES_GAME.search(str(t)) for t in menu.get("text") or ())
    ):
        return True
    return any(
        tile.get("n") in ("confirm", "load_confirm", "LoadMenu")
        or LEAVES_GAME.search(str(tile.get("s", "")))
        for tile in obs.get("menu_tiles") or ()
        if tile.get("v", True)
    )


class Arbiter:
    @staticmethod
    def preempt(
        state: BrainState, snapshot: WorldSnapshot, *, obs: Mapping[str, Any], owned_menu: bool = False
    ) -> ArbiterDecision | None:
        """Run before legacy continuations and reflexes. A modal can cover an owned menu."""
        if menu_hijacked(obs):
            return _menu(state, snapshot, obs, DialogueOwner())
        if obs.get("mode") == 2 or obs.get("top_menu"):
            if owned_menu:
                return None
            return _menu(state, snapshot, obs, DialogueOwner())
        if safety := _safety(snapshot, obs):
            return ArbiterDecision(safety[0], Tier.SAFETY, "Arbiter", safety[1], state)
        return None

    @staticmethod
    def next(
        state: BrainState,
        snapshot: WorldSnapshot,
        *,
        obs: Mapping[str, Any],
        fight: FightAssessment | None = None,
        result: ActionResult | None = None,
        transaction_result: ActionResult | None = None,
        spatial_bucket: SpatialBucket | None = None,
        progressed: bool | None = None,
        ready: frozenset[Until] = frozenset(),
        cooldown: Callable[[PlanStep], bool] | None = None,
        dialogue_owner: DialogueOwner = DialogueOwner(),
    ) -> ArbiterDecision:
        """Supply result once for the active plan step. Transaction receipts are separate.

        Pass progressed for objective-specific evidence such as a shrinking route distance.
        A spatial bucket scopes strikes to one area. Omit it for non-spatial tasks.
        Provide a fight assessment only for an active encounter. A planner reply replaces
        state.plan and clears refresh_pending. This decision never blocks awaiting it.
        """
        bucket = spatial_bucket if spatial_bucket is not None else obs.get("spatial_bucket")
        if isinstance(bucket, list):
            bucket = tuple(bucket)
        hit = None
        if result is not None and state.active is not None:
            state, hit = _track(state, state.active, result, bucket, progressed)
        state = _settle_active(state, result)
        if transaction_result is not None and state.transaction is not None:
            tx = state.transaction
            item = PlanStep(tx.verb, "MenuTransactions", tx.form_id)
            state, tx_hit = _track(state, item, transaction_result, bucket, None)
            hit = tx_hit or hit
            state = replace(state, transaction=None, search=Search(), awaiting_delta=False, delta_waits=0)
        if hit:
            # Do not issue the same input while awaiting a different physical approach.
            def blocked(step):
                return (step.action, step.target, step.approach) == (hit.action, hit.target, hit.approach)

            state = replace(
                state,
                refresh_pending=True,
                active=None if state.active and blocked(state.active) else state.active,
                plan=tuple(step for step in state.plan if not blocked(step)),
            )
        decision = _choose(state, snapshot, obs, fight, ready, cooldown, dialogue_owner, hit)
        if hit:
            return replace(decision, request_plan=True, request_vision=True, failure=hit)
        return decision


def _choose(state, snapshot, obs, fight, ready, cooldown, dialogue_owner, hit):
    if state.dialogue is not None and obs.get("mode") != 2 and obs.get("top_menu", 0) == 0:
        state = replace(state, dialogue=None)
    if safety := _safety(snapshot, obs):
        action, reason = safety
        return ArbiterDecision(action, Tier.SAFETY, "Arbiter", reason, state)
    if fight is not None:
        return ArbiterDecision(fight.verdict, Tier.FIGHT, "FightModel", fight.verdict, state)
    if menu := _menu(state, snapshot, obs, dialogue_owner):
        return menu
    if hit:
        return ArbiterDecision("observe", Tier.PLANNER_FALLBACK, "Arbiter", "visual diagnosis", state)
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
