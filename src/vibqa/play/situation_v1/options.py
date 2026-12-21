"""Composable, interruptible Tactical Options and Forecasts for Situation Model v1.

Each Option represents a grounded, legal action choice with:
- preconditions (checked deterministically before presenting to the LLM)
- forecast (predicted outcome distribution, risk, resource cost, duration)
- adaptive horizon (short slices during active combat contact; longer on safe routes)
- concrete translation into a validated `vibqa.play` action dict
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from vibqa.play.situation_v1.belief import SituationState, TacticalSpot
from vibqa.play.situation_v1.dynamics import ExchangeForecast, predict_exchange


@dataclass(slots=True)
class OptionForecast:
    """Predicted outcome of selecting an Option from the current SituationState."""

    option_id: str
    kind: str
    summary: str
    action: dict[str, Any]
    horizon_s: float
    expected_hp_delta: float
    p_death_10s: float
    progress_score: float  # 0..1
    info_gain_score: float  # 0..1
    survival_margin: float
    abort_if: list[str] = field(default_factory=list)
    masked_reason: str | None = None
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_card(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "id": self.option_id,
            "kind": self.kind,
            "summary": self.summary,
            "action": self.action,
            "horizon_s": round(self.horizon_s, 2),
            "expected_hp_delta": round(self.expected_hp_delta, 1),
            "p_death_10s": round(self.p_death_10s, 2),
            "survival_margin": round(self.survival_margin, 2),
            "abort_if": self.abort_if,
        }
        if self.metadata:
            out["meta"] = self.metadata
        return out


def generate_options(
    state: SituationState,
    model_obs: dict[str, Any],
    *,
    masked_kinds: set[str] | None = None,
    was_committed: bool = False,
) -> tuple[list[OptionForecast], ExchangeForecast]:
    """Generate a compact Pareto-relevant set of executable Options with Forecasts."""
    masked = masked_kinds or set()
    options: list[OptionForecast] = []
    exchange = predict_exchange(state, style="guarded", was_committed=was_committed)

    if state.player.mode == "menu":
        menu = model_obs.get("menu") or {}
        for opt in (menu.get("options") or [])[:8]:
            i = opt.get("i")
            label = str(opt.get("label") or f"option {i}")
            options.append(
                OptionForecast(
                    option_id=f"menu_{i}",
                    kind="menu_select",
                    summary=f"Select menu option {i}: {label}",
                    action={"type": "menu_select", "option": i},
                    horizon_s=0.5,
                    expected_hp_delta=0.0,
                    p_death_10s=0.0,
                    progress_score=0.6,
                    info_gain_score=0.2,
                    survival_margin=99.0,
                )
            )
        return options, exchange

    hostiles = state.live_hostiles()
    primary = (
        next((t for t in hostiles if t.ref_id == exchange.focus_order[0]), hostiles[0])
        if hostiles and exchange.focus_order
        else (hostiles[0] if hostiles else None)
    )

    # 1. Off-pathgrid recovery option when far off pathgrid
    if not state.player.on_pathgrid and state.player.distance_to_path > 45.0:
        options.append(
            OptionForecast(
                option_id="rejoin_path",
                kind="rejoin_path",
                summary=f"Rejoin nearest pathgrid node ({round(state.player.distance_to_path)}u off-grid)",
                action={"type": "rejoin_path"},
                horizon_s=2.0,
                expected_hp_delta=-exchange.expected_hp_loss_3s * 0.5 if hostiles else 0.0,
                p_death_10s=exchange.p_death_10s,
                progress_score=0.75,
                info_gain_score=0.1,
                survival_margin=exchange.survival_margin,
                abort_if=["hp_drop", "stuck"],
            )
        )

    # 2. Combat options when live hostiles are present
    if primary is not None:
        # Offer Shield buff (protect) before/during a tough fight if available and not active
        prot = model_obs.get("protection") or {}
        if prot and not prot.get("active") and primary.dist >= 160.0 and exchange.survival_margin < 2.2:
            options.append(
                OptionForecast(
                    option_id="cast_protect",
                    kind="protect",
                    summary=f"Cast {prot.get('name', 'Shield')} before engaging {primary.name}",
                    action={"type": "protect"},
                    horizon_s=1.2,
                    expected_hp_delta=0.0,
                    p_death_10s=exchange.p_death_10s * 0.65,
                    progress_score=0.8,
                    info_gain_score=0.0,
                    survival_margin=exchange.survival_margin * 1.35,
                )
            )

        # Tactical / backpedal / guarded engagement on Smith-rule primary target
        isolated_pursuer = len(hostiles) == 1 and state.discontinuity == "cell_change"
        best_style = "tactical" if ("tactical" not in masked and "backpedal" not in masked) else "guarded"
        styles_to_emit = [best_style]
        if best_style == "tactical" and "guarded" not in masked:
            styles_to_emit.append("guarded")
        for style in styles_to_emit:
            if style in masked:
                continue
            f_opt = predict_exchange(state, style=style, was_committed=was_committed)
            style_desc = (
                "Tactical (power-attack counter, block-kite, ranged-rush, touch spells)"
                if style == "tactical"
                else style.title()
            )
            iso_tag = (
                " [ISOLATED 1v1 PURSUER — finish now instead of cycling back into pack]"
                if isolated_pursuer
                else ""
            )
            prog = (
                0.95
                if isolated_pursuer and style == best_style
                else (0.85 if f_opt.recommendation in ("commit", "guarded_trade") else 0.4)
            )
            options.append(
                OptionForecast(
                    option_id=f"engage_{style}",
                    kind=style,
                    summary=f"{style_desc} on {primary.name} ({round(primary.dist)}u, Smith #1){iso_tag}",
                    action={"type": "attack", "ref": primary.ref_id, "style": style},
                    horizon_s=min(3.5, max(1.0, f_opt.ttk_p50_s)),
                    expected_hp_delta=-f_opt.expected_hp_loss_3s,
                    p_death_10s=f_opt.p_death_10s,
                    progress_score=prog,
                    info_gain_score=0.2,
                    survival_margin=f_opt.survival_margin,
                    abort_if=["hp_below_reserve", "exchange_reversed", "new_flanker"],
                    metadata={"target_ref": primary.ref_id, "p_win": round(f_opt.p_win_before_reserve, 2)},
                )
            )

        # Pull-and-isolate option when outnumbered (>= 2 hostiles): drag the leader away into a 1v1
        if len(hostiles) >= 2:
            leader = hostiles[0]
            door_spot = next((s for s in state.tactical_spots if s.kind == "door" and s.ref_id), None)
            if door_spot is not None and door_spot.dist <= 450.0:
                pull_action: dict[str, Any] = {"type": "go_to", "ref": door_spot.ref_id}
                pull_desc = (
                    f"Pull & isolate {leader.name} via {door_spot.label} ({round(door_spot.dist)}u) "
                    f"to break {len(hostiles)}v1 and kill pursuer 1v1"
                )
            else:
                pull_action = {"type": "retreat", "ref": leader.ref_id, "heal": state.player.hp_ratio < 0.75}
                pull_desc = (
                    f"Pull & isolate {leader.name} away from {len(hostiles)}v1 pack "
                    "to fight foes one at a time"
                )
            options.append(
                OptionForecast(
                    option_id="pull_and_isolate",
                    kind="withdraw",
                    summary=pull_desc,
                    action=pull_action,
                    horizon_s=2.5,
                    expected_hp_delta=-exchange.expected_hp_loss_3s * 0.45,
                    p_death_10s=exchange.p_death_10s * 0.5,
                    progress_score=0.84,
                    info_gain_score=0.15,
                    survival_margin=exchange.survival_margin * 1.45,
                    abort_if=["hp_below_reserve"],
                )
            )

        # Direct offensive pressure (faster TTK, higher incoming damage) when margin is very strong
        if "melee" not in masked and exchange.survival_margin >= 1.8:
            f_melee = predict_exchange(state, style="melee", was_committed=was_committed)
            options.append(
                OptionForecast(
                    option_id="pressure_melee",
                    kind="melee",
                    summary=f"Aggressive melee pressure on {primary.name} (fast finish)",
                    action={"type": "attack", "ref": primary.ref_id, "style": "melee"},
                    horizon_s=min(2.5, max(0.8, f_melee.ttk_p50_s)),
                    expected_hp_delta=-f_melee.expected_hp_loss_3s,
                    p_death_10s=f_melee.p_death_10s,
                    progress_score=0.9,
                    info_gain_score=0.1,
                    survival_margin=f_melee.survival_margin,
                    abort_if=["hp_below_reserve", "new_flanker"],
                    metadata={"target_ref": primary.ref_id},
                )
            )

        # Moving self-heal while backing away facing the foe (key tactic vs superior foes)
        if (
            state.player.hp_ratio < 0.65
            and state.player.has_heal_spell
            and state.player.mp >= 15.0
            and "withdraw" not in masked
        ):
            options.append(
                OptionForecast(
                    option_id="retreat_and_heal",
                    kind="heal",
                    summary=f"Backpedal facing {primary.name} while casting self-heal",
                    action={"type": "retreat", "ref": primary.ref_id, "heal": True},
                    horizon_s=2.0,
                    expected_hp_delta=min(state.player.max_hp - state.player.hp, 25.0),
                    p_death_10s=max(0.0, exchange.p_death_10s * 0.4),
                    progress_score=0.8,
                    info_gain_score=0.0,
                    survival_margin=exchange.survival_margin * 1.5,
                    abort_if=["motion_blocked", "hp_drop_spike"],
                    metadata={"target_ref": primary.ref_id},
                )
            )

        # Emergency instant potion (open inventory to drink) when wounded and carrying one
        if state.player.hp_ratio < 0.55 and state.player.instant_heal_potions > 0:
            options.append(
                OptionForecast(
                    option_id="drink_instant_heal",
                    kind="drink_instant_heal",
                    summary="Open inventory to drink instant Restore Health potion",
                    action={"type": "press", "key": "inventory"},
                    horizon_s=0.25,
                    expected_hp_delta=min(state.player.max_hp - state.player.hp, 40.0),
                    p_death_10s=max(0.0, exchange.p_death_10s * 0.25),
                    progress_score=0.7,
                    info_gain_score=0.0,
                    survival_margin=exchange.survival_margin * 1.8,
                )
            )

        # Tactical spot options: funnel / cover / withdraw
        spot_added = False
        for spot in state.tactical_spots[:3]:
            opt = _spot_option(state, spot, exchange, masked)
            if opt is not None:
                options.append(opt)
                spot_added = True

        # Mapped pathgrid escape route when wounded or disengaging (avoids door-shuttling / raw move)
        need_escape = state.player.hp_ratio < 0.65 or exchange.recommendation in (
            "disengage",
            "funnel_or_kite",
            "heal_now",
        )
        if need_escape and "withdraw" not in masked:
            survey_rows = model_obs.get("survey") or []
            if survey_rows and isinstance(survey_rows[0], dict) and "i" in survey_rows[0]:
                dest_label = str(survey_rows[0].get("name") or "mapped route")
                options.append(
                    OptionForecast(
                        option_id="escape_via_travel",
                        kind="withdraw",
                        summary=f"Break contact along surveyed pathgrid route to {dest_label}",
                        action={"type": "travel", "option": int(survey_rows[0]["i"])},
                        horizon_s=3.0,
                        expected_hp_delta=-exchange.expected_hp_loss_3s * 0.25,
                        p_death_10s=exchange.p_death_10s * 0.3,
                        progress_score=0.85,
                        info_gain_score=0.2,
                        survival_margin=exchange.survival_margin * 1.6,
                        abort_if=["motion_blocked", "hp_drop_spike"],
                    )
                )
            elif state.interior is False:
                options.append(
                    OptionForecast(
                        option_id="survey_road_escape",
                        kind="withdraw",
                        summary="Survey mapped pathgrid road toward town to break contact safely",
                        action={"type": "survey", "query": "path to Chorrol"},
                        horizon_s=0.1,
                        expected_hp_delta=0.0,
                        p_death_10s=0.0,
                        progress_score=0.8,
                        info_gain_score=0.9,
                        survival_margin=exchange.survival_margin * 1.5,
                    )
                )

        # Fallback retreat option when wounded or outmatched and no tactical spot is available
        if (
            not spot_added
            and "withdraw" not in masked
            and (state.player.hp_ratio < 0.60 or exchange.recommendation in ("disengage", "funnel_or_kite"))
        ):
            options.append(
                OptionForecast(
                    option_id="retreat_from_hostile",
                    kind="withdraw",
                    summary=f"Retreat from {primary.name} to create spacing",
                    action={"type": "retreat", "ref": primary.ref_id},
                    horizon_s=1.5,
                    expected_hp_delta=-exchange.expected_hp_loss_3s * 0.4,
                    p_death_10s=exchange.p_death_10s * 0.6,
                    progress_score=0.5,
                    info_gain_score=0.2,
                    survival_margin=exchange.survival_margin * 1.2,
                    abort_if=["motion_blocked", "hp_drop"],
                    metadata={"target_ref": primary.ref_id},
                )
            )

    # 3. Safe healing between fights
    if (
        not hostiles
        and state.player.hp_ratio < 0.80
        and (state.player.has_heal_spell or state.player.instant_heal_potions > 0)
    ):
        options.append(
            OptionForecast(
                option_id="safe_heal",
                kind="heal",
                summary=f"Heal safely ({round(state.player.hp)}/{round(state.player.max_hp)} HP)",
                action={"type": "heal"},
                horizon_s=2.0,
                expected_hp_delta=min(state.player.max_hp - state.player.hp, 35.0),
                p_death_10s=0.0,
                progress_score=0.8,
                info_gain_score=0.0,
                survival_margin=99.0,
                abort_if=["new_hostile"],
            )
        )

    # 4. Direct interaction with current crosshair target (door / NPC / container / loot)
    if state.player.target_ref:
        is_local_open_door = (
            state.player.target_type == "DOOR"
            and state.player.target_door_state in ("open", "opening")
            and "door to" not in (state.player.target_name or "").casefold()
        )
        if is_local_open_door:
            door_lbl = state.player.target_name or "Door"
            door_st = str(state.player.target_door_state or "open").upper()
            options.append(
                OptionForecast(
                    option_id="pass_through_open_door",
                    kind="move",
                    summary=f"{door_lbl} is ALREADY {door_st}: walk forward (do NOT activate)",
                    action={"type": "move", "dir": "forward", "ms": 1100, "stop_on_target": False},
                    horizon_s=1.1,
                    expected_hp_delta=0.0,
                    p_death_10s=exchange.p_death_10s if hostiles else 0.0,
                    progress_score=0.85,
                    info_gain_score=0.2,
                    survival_margin=exchange.survival_margin,
                )
            )
        else:
            door_tag = (
                f" ({state.player.target_door_state})"
                if state.player.target_type == "DOOR" and state.player.target_door_state
                else ""
            )
            target_lbl = state.player.target_name or state.player.target_type
            options.append(
                OptionForecast(
                    option_id="activate_target",
                    kind="activate",
                    summary=f"Activate {target_lbl}{door_tag} under crosshair",
                    action={"type": "activate"},
                    horizon_s=1.0,
                    expected_hp_delta=0.0,
                    p_death_10s=exchange.p_death_10s if hostiles else 0.0,
                    progress_score=0.75,
                    info_gain_score=0.3,
                    survival_margin=exchange.survival_margin,
                )
            )

    return options, exchange


def _spot_option(
    state: SituationState,
    spot: TacticalSpot,
    exchange: ExchangeForecast,
    masked: set[str],
) -> OptionForecast | None:
    if spot.kind == "cover" and spot.cover_index is not None and "evade" not in masked:
        can_escape = spot.travel_s < exchange.ttd_p10_s
        return OptionForecast(
            option_id=f"funnel_to_{spot.spot_id}",
            kind="evade",
            summary=f"Move to {spot.spot_id} ({spot.label}, funnel≤{spot.max_simultaneous_attackers})",
            action={"type": "evade", "option": spot.cover_index},
            horizon_s=max(0.5, spot.travel_s),
            expected_hp_delta=-exchange.expected_hp_loss_3s * min(1.0, spot.travel_s / 3.0) * 0.6,
            p_death_10s=exchange.p_death_10s * (0.45 if can_escape else 0.9),
            progress_score=0.75 if exchange.recommendation in ("funnel_or_kite", "disengage") else 0.35,
            info_gain_score=0.35,
            survival_margin=exchange.survival_margin * (1.4 if can_escape else 0.9),
            abort_if=["motion_blocked", "los_violated", "hp_drop"],
            metadata={
                "spot_id": spot.spot_id,
                "spot_key": f"cover:{spot.cover_index}",
                "can_escape": can_escape,
            },
        )
    if spot.kind in ("doorway", "exit") and spot.ref_id and "withdraw" not in masked:
        can_escape = spot.travel_s < exchange.ttd_p10_s
        return OptionForecast(
            option_id=f"withdraw_via_{spot.spot_id}",
            kind="withdraw",
            summary=f"Approach {spot.spot_id} ({spot.label}) to funnel or disengage",
            action={"type": "go_to", "ref": spot.ref_id},
            horizon_s=max(0.5, spot.travel_s),
            expected_hp_delta=-exchange.expected_hp_loss_3s * min(1.0, spot.travel_s / 3.0) * 0.7,
            p_death_10s=exchange.p_death_10s * (0.35 if can_escape else 0.95),
            progress_score=0.8 if exchange.recommendation == "disengage" else 0.4,
            info_gain_score=0.25,
            survival_margin=exchange.survival_margin * (1.5 if can_escape else 0.85),
            abort_if=["motion_blocked", "hp_drop"],
            metadata={"spot_id": spot.spot_id, "spot_key": f"door:{spot.ref_id}", "can_escape": can_escape},
        )
    return None
