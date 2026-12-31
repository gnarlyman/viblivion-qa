"""Deterministic Reflex Controller & Falsifiable Commitment Evaluator (Phase 1.5).

Runs at every freeze boundary in `situation-v1` (zero LLM latency, zero tokens):
- Verifies whether the previous `Commitment`'s falsifiable expectations held.
- Evaluates deterministic `abort_if` interrupt predicates (new flanker, HP reserve breach,
  target dead/lost, blocked motion, newly masked option style, discontinuity).
- Continues an active commitment for up to `max_slices` bounded steps when all assumptions hold,
  and immediately wakes the Tactician LLM with the exact abort reason when reality diverges.
"""

from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field
from typing import Any

from vibqa.play import protocol as P
from vibqa.play.results import ActionCause, ActionResult, ActionStatus, Retry
from vibqa.play.situation_v1.belief import Commitment, SituationState
from vibqa.play.situation_v1.options import OptionForecast

DEFAULT_MAX_REFLEX_SLICES = 4
ATTACK_SLICE_URGENT_FRAMES = 180  # 3.0s when wounded/multi-hostile (enough for 2-3 exchanges + power attack)
ATTACK_SLICE_NORMAL_FRAMES = 240  # 4.0s in standard 1v1 combat (vs Classic's 600f / 10s)
HP_RESERVE_RATIO = 0.35
HP_SPIKE_MIN = 15.0
HP_SPIKE_RATIO = 0.20
MIN_MOVE_PROGRESS_UNITS = 25.0

@dataclass(slots=True)
class ReflexVerdict:
    """Result of evaluating an active Commitment at the current freeze boundary."""

    continue_reflex: bool
    reason: str
    expect_met: bool | None = None
    action: dict[str, Any] | None = None
    why: str = ""
    details: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def attack_slice_frames(state: SituationState) -> int:
    """Choose adaptive combat slice length in 60 Hz simulation frames."""
    if (
        state.player.hp_ratio < 0.55
        or len(state.live_hostiles()) >= 2
        or state.attackers_in_reach_2s >= 2
        or state.ledge_risk_behind >= 0.4
    ):
        return ATTACK_SLICE_URGENT_FRAMES
    return ATTACK_SLICE_NORMAL_FRAMES


def arm_commitment(
    state: SituationState,
    action: dict[str, Any],
    *,
    matched_option: OptionForecast | None = None,
    note: str = "",
) -> Commitment | None:
    """Build a falsifiable Commitment for a multi-step combat or movement action."""
    act_type = str(action.get("type") or "")
    if act_type not in ("attack", "evade", "go_to", "travel"):
        return None

    horizon_s = matched_option.horizon_s if matched_option is not None else 2.5
    horizon_frames = max(
        ATTACK_SLICE_NORMAL_FRAMES * 2,
        min(600, int(round(horizon_s * P.SHIM_FPS * 2))),
    )
    abort_if = list(matched_option.abort_if) if matched_option is not None else []
    expect: dict[str, Any] = {"min_hp": round(max(1.0, state.player.max_hp * HP_RESERVE_RATIO), 1)}

    if act_type == "attack":
        ref = str(action.get("ref") or "")
        target = state.tracks.get(ref)
        expect["target_ref"] = ref
        if target is not None and target.hp is not None:
            expect["target_hp_before"] = round(target.hp, 1)
        expect["style"] = str(action.get("style") or "guarded")
        for pred in ("hp_below_reserve", "hp_drop_spike", "new_flanker", "target_dead_or_lost"):
            if pred not in abort_if:
                abort_if.append(pred)
    else:
        expect["start_pos"] = [round(v, 1) for v in state.player.pos]
        for pred in ("hp_below_reserve", "hp_drop_spike", "motion_blocked", "new_flanker"):
            if pred not in abort_if:
                abort_if.append(pred)

    return Commitment(
        goal=note[:70] if note else (matched_option.summary[:70] if matched_option else act_type),
        option_id=matched_option.option_id if matched_option is not None else act_type,
        option_args=dict(action),
        started_frame=state.sim_frame,
        deadline_frame=state.sim_frame + horizon_frames,
        expect=expect,
        abort_if=abort_if,
        fallback_option="drink_instant_heal" if state.player.instant_heal_potions > 0 else "withdraw",
        slices_executed=0,
        max_slices=DEFAULT_MAX_REFLEX_SLICES,
    )


def evaluate_reflex(
    prev_state: SituationState | None,
    curr_state: SituationState,
    *,
    last_outcome: str | None = None,
    last_result: ActionResult | None = None,
    immune: set[str] | None = None,
    pull_contact: str | None = None,
    masked_kinds: set[str] | None = None,
    nearby_refs: set[str] | None = None,
    supplies: set[str] | None = None,
    leaves_behind: bool = False,
) -> ReflexVerdict:
    """Evaluate active Commitment at a freeze boundary. Pure & deterministic.

    `supplies` are containers and loose things. A door or a quest's goal is worth a run past an enemy. A chest
    is not: nobody opens it under blows (life_01_006 ran on twice, and the bandit had the first hit).
    `leaves_behind`: she is on her way out through a door, and somebody who goes with her is in a fight."""
    comm = curr_state.active_commitment
    if comm is None:
        return ReflexVerdict(continue_reflex=False, reason="no_commitment")

    masked = masked_kinds or set()
    action = dict(comm.option_args)
    act_type = str(action.get("type") or "")

    result = last_result
    if result is None and last_outcome:
        result = ActionResult.from_legacy(act_type, {"outcome": last_outcome})
    # The saved word distinguishes contact from a reversed exchange (both ENEMY).
    label = result.detail.get("outcome") if result else None
    contact = bool(result and result.status is ActionStatus.INTERRUPTED
                   and result.cause is ActionCause.ENEMY and label in (None, "hostile_near"))
    # Walking timeouts are failures in the legacy adapter. Verify movement below
    # before allowing another slice. A native failure keeps its retry contract.
    timed_slice = bool(result and result.cause is ActionCause.TIME and (
        (result.status is ActionStatus.INTERRUPTED and result.retry is Retry.NOW)
        or (label == "timeout" and act_type in ("go_to", "travel", "evade"))))

    # 1. Hard environmental / lifecycle boundaries
    if curr_state.discontinuity is not None:
        return ReflexVerdict(
            continue_reflex=False,
            reason=f"discontinuity:{curr_state.discontinuity}",
            expect_met=None,
        )
    if curr_state.player.mode != "game":
        return ReflexVerdict(continue_reflex=False, reason="menu_active", expect_met=None)
    # c27 t2901: a healthy sprint toward a door continued twice after the
    # planner found a lone pursuer, advancing another 380 toward the pack.
    if pull_contact and contact and act_type in ("go_to", "travel"):
        return ReflexVerdict(
            continue_reflex=False, reason="pull_contact", expect_met=False, details={"ref": pull_contact},
        )
    is_escape_travel = act_type == "travel" and (
        comm.option_id == "escape_via_travel" or curr_state.player.hp_ratio < 0.70
    )
    goto_ref = str(action.get("ref") or "") if act_type == "go_to" else ""
    goto_track = curr_state.tracks.get(goto_ref) if goto_ref else None
    is_objective_goto = act_type == "go_to" and bool(goto_ref) and goto_ref not in (supplies or ()) and not (
        goto_track is not None and goto_track.hostile and not goto_track.dead
    )
    moved_3d = (
        math.dist(prev_state.player.pos, curr_state.player.pos)
        if prev_state is not None
        else 0.0
    )
    hp_loss = (prev_state.player.hp - curr_state.player.hp) if prev_state is not None else 0.0
    safe_objective_sprint = (
        is_objective_goto
        and curr_state.player.hp_ratio >= 0.45
        and hp_loss < 25.0
        and moved_3d >= 80.0
    )

    if result is not None and (result.goal_met is True or not (
            timed_slice or (contact and (is_escape_travel or safe_objective_sprint)))):
        met = result.goal_met
        if met is None:
            met = result.status is ActionStatus.DONE or result.cause is ActionCause.ALREADY
        return ReflexVerdict(
            continue_reflex=False,
            reason=f"terminal_outcome:{label or result.status.value}",
            expect_met=met,
        )

    if leaves_behind:
        return ReflexVerdict(continue_reflex=False, reason="companion_fights", expect_met=False)
    if comm.slices_executed >= comm.max_slices:
        return ReflexVerdict(continue_reflex=False, reason="max_slices_reached", expect_met=True)
    if curr_state.sim_frame >= comm.deadline_frame:
        return ReflexVerdict(continue_reflex=False, reason="deadline_reached", expect_met=True)

    # 2. Health safety interrupts
    if "hp_below_reserve" in comm.abort_if and curr_state.player.hp_ratio < HP_RESERVE_RATIO:
        # Don't halt a working road escape if we didn't take damage on the last step
        if not (is_escape_travel and hp_loss <= 1.0):
            return ReflexVerdict(
                continue_reflex=False,
                reason="hp_below_reserve",
                expect_met=False,
                details={"hp_pct": round(100.0 * curr_state.player.hp_ratio, 1)},
            )
    if prev_state is not None and "hp_drop_spike" in comm.abort_if:
        spike_thresh = max(HP_SPIKE_MIN, curr_state.player.max_hp * HP_SPIKE_RATIO)
        if hp_loss >= spike_thresh:
            return ReflexVerdict(
                continue_reflex=False,
                reason="hp_drop_spike",
                expect_met=False,
                details={"hp_loss": round(hp_loss, 1)},
            )

    # 3. New flanker / escalating threat interrupt (skip for road escape or unobstructed objective sprint)
    if (
        prev_state is not None
        and "new_flanker" in comm.abort_if
        and not (is_escape_travel and hp_loss <= 1.0)
        and not (safe_objective_sprint and hp_loss < 10.0)
    ):
        prev_refs = {t.ref_id for t in prev_state.live_hostiles()}
        curr_refs = {t.ref_id for t in curr_state.live_hostiles()}
        added = curr_refs - prev_refs
        if added or curr_state.attackers_in_reach_2s > prev_state.attackers_in_reach_2s:
            return ReflexVerdict(
                continue_reflex=False,
                reason="new_flanker",
                expect_met=False,
                details={"new_hostiles": sorted(added)},
            )

    # 4. Option-specific verification & continuation
    if act_type == "attack":
        style = str(action.get("style") or "guarded")
        if style in masked:
            return ReflexVerdict(
                continue_reflex=False,
                reason=f"style_masked:{style}",
                expect_met=False,
            )
        ref = str(action.get("ref") or "")
        if immune and ref in immune:
            return ReflexVerdict(continue_reflex=False, reason="target_immune", expect_met=False)
        if nearby_refs is not None and ref not in nearby_refs:
            return ReflexVerdict(continue_reflex=False, reason="target_not_in_nearby", expect_met=False)
        target = curr_state.tracks.get(ref)
        if target is None or target.dead or not target.visible_now or not target.hostile:
            return ReflexVerdict(
                continue_reflex=False,
                reason="target_dead_or_lost",
                expect_met=bool(target and target.dead),
            )
        if target.intent.value == "unreachable":
            return ReflexVerdict(continue_reflex=False, reason="target_unreachable", expect_met=False)
        # Verify damage or closing progress if we have HP on both frames
        hp_before = comm.expect.get("target_hp_before")
        prev_target = prev_state.tracks.get(ref) if prev_state is not None else None
        closed_distance = (
            prev_target is not None and (prev_target.dist - target.dist) >= MIN_MOVE_PROGRESS_UNITS
        )
        drew_weapon = (
            prev_state is not None and not prev_state.player.weapon_out and curr_state.player.weapon_out
        )
        if (
            isinstance(hp_before, (int, float))
            and target.hp is not None
            and target.hp >= hp_before
            and not (closed_distance or drew_weapon)
        ):
            return ReflexVerdict(
                continue_reflex=False,
                reason="no_damage_progress",
                expect_met=False,
                details={"target_hp": target.hp, "hp_before": hp_before},
            )
        return ReflexVerdict(
            continue_reflex=True,
            reason="reflex_continue_attack",
            expect_met=True,
            action=action,
            why=f"Reflex continuing {style} on {target.name}; assumptions hold.",
        )

    if act_type in ("evade", "go_to", "travel"):
        if act_type in masked or (act_type == "go_to" and "withdraw" in masked):
            return ReflexVerdict(continue_reflex=False, reason=f"option_masked:{act_type}", expect_met=False)
        if act_type == "go_to":
            ref = str(action.get("ref") or "")
            if nearby_refs is not None and ref not in nearby_refs:
                return ReflexVerdict(continue_reflex=False, reason="ref_not_in_nearby", expect_met=False)
        if prev_state is not None and "motion_blocked" in comm.abort_if:
            moved = (
                moved_3d
                if act_type == "go_to"
                else math.dist(prev_state.player.pos[:2], curr_state.player.pos[:2])
            )
            if moved < MIN_MOVE_PROGRESS_UNITS:
                return ReflexVerdict(
                    continue_reflex=False,
                    reason="motion_blocked",
                    expect_met=False,
                    details={"moved_units": round(moved, 1)},
                )
        # Continue on timeout, or on hostile_near during escape travel / safe objective sprint
        if (
            timed_slice
            or (is_escape_travel and contact and hp_loss <= 1.0)
            or (safe_objective_sprint and contact)
        ):
            reason = (
                "reflex_continue_escape_travel"
                if (is_escape_travel and contact)
                else f"reflex_continue_{act_type}"
            )
            return ReflexVerdict(
                continue_reflex=True,
                reason=reason,
                expect_met=True,
                action=action,
                why=f"Reflex continuing {act_type}; making unobstructed progress.",
            )
        return ReflexVerdict(continue_reflex=False, reason="movement_step_complete", expect_met=True)

    return ReflexVerdict(continue_reflex=False, reason="non_reflex_action")
