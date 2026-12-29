"""Probabilistic Combat Exchange & Survival Dynamics for Situation Model v1.

Implements:
- Partial-pooling Bayesian enemy priors (base_id -> archetype -> creature family).
- Fast deterministic-seeded Monte Carlo rollouts for TTK, TTD_p10, TTD_p50, and event probabilities
  (`P(finish_before_reserve)`, `P(escape_before_hit)`).
- Smith's Rule (`dps_i / TTK_i`) multi-target focus ordering.
- Commit vs. disengage hysteresis gated by actual escape feasibility (`t_escape < TTD`).
"""

from __future__ import annotations

import math
import random
from dataclasses import dataclass, replace
from typing import Any

from vibqa.play import protocol as P
from vibqa.play.combat import AllyView, CharacterPace, FightAssessment, FightModel, FightWorld, Opponent
from vibqa.play.combat.model import approach_time, effective_work, weapon_readiness
from vibqa.play.situation_v1.belief import EntityTrack, SituationState, ThreatPosterior
from vibqa.play.state import WorldSnapshot

# Default archetype priors (can be overridden by knowledge/situation/v1/priors.json)
DEFAULT_ARCHETYPE_PRIORS: dict[str, dict[str, Any]] = {
    "fast_charger": {
        "dmg_shape": 4.0,
        "dmg_rate": 0.28,
        "attack_cadence_s": 1.35,
        "reach": 140.0,
        "move_speed": 290.0,
        "ranged": False,
    },
    "scamp_skirmisher": {
        "dmg_shape": 5.0,
        "dmg_rate": 0.16,
        "attack_cadence_s": 1.75,
        "reach": 150.0,
        "move_speed": 240.0,
        "ranged": True,
    },
    "dremora_melee": {
        "dmg_shape": 5.0,
        "dmg_rate": 0.14,
        "attack_cadence_s": 1.55,
        "reach": 165.0,
        "move_speed": 235.0,
        "ranged": False,
    },
    "ranged_caster": {
        "dmg_shape": 4.0,
        "dmg_rate": 0.18,
        "attack_cadence_s": 2.0,
        "reach": 900.0,
        "move_speed": 210.0,
        "ranged": True,
    },
    "humanoid_melee": {
        "dmg_shape": 4.0,
        "dmg_rate": 0.25,
        "attack_cadence_s": 1.6,
        "reach": 155.0,
        "move_speed": 225.0,
        "ranged": False,
    },
    "creature_melee": {
        "dmg_shape": 4.0,
        "dmg_rate": 0.27,
        "attack_cadence_s": 1.5,
        "reach": 140.0,
        "move_speed": 240.0,
        "ranged": False,
    },
    "generic_melee": {
        "dmg_shape": 4.0,
        "dmg_rate": 0.25,
        "attack_cadence_s": 1.6,
        "reach": 145.0,
        "move_speed": 220.0,
        "ranged": False,
    },
}

# Hysteresis thresholds on survival_margin = TTD_p10 / TTK_remaining
COMMIT_MARGIN_THRESHOLD = 1.5
DISENGAGE_MARGIN_THRESHOLD = 1.0


@dataclass(slots=True)
class ExchangeForecast:
    """Probabilistic combat outcome forecast for one option or engagement."""

    focus_order: list[str]
    ttk_p50_s: float
    ttd_p10_s: float
    ttd_p50_s: float
    survival_margin: float  # TTD_p10 / max(0.5, TTK_p50)
    p_win_before_reserve: float
    p_death_10s: float
    expected_hp_loss_3s: float
    recommendation: str  # commit | guarded_trade | funnel_or_kite | heal_now | disengage

    def to_dict(self) -> dict[str, Any]:
        return {
            "focus_order": self.focus_order,
            "ttk_p50_s": round(self.ttk_p50_s, 2),
            "ttd_p10_s": round(self.ttd_p10_s, 2),
            "ttd_p50_s": round(self.ttd_p50_s, 2),
            "survival_margin": round(self.survival_margin, 2),
            "p_win_before_reserve": round(self.p_win_before_reserve, 2),
            "p_death_10s": round(self.p_death_10s, 2),
            "expected_hp_loss_3s": round(self.expected_hp_loss_3s, 1),
            "recommendation": self.recommendation,
        }


class PriorRegistry:
    """Partial-pooling registry mapping (base_id, archetype) -> ThreatPosterior."""

    def __init__(self, overrides: dict[str, dict[str, Any]] | None = None) -> None:
        self._archetypes = {k: dict(v) for k, v in DEFAULT_ARCHETYPE_PRIORS.items()}
        self._by_base: dict[str, dict[str, Any]] = {}
        if overrides:
            for k, v in overrides.items():
                if k.startswith("0x"):
                    self._by_base[k.upper().removeprefix("0X").zfill(8)] = dict(v)
                else:
                    self._archetypes[k] = {**self._archetypes.get(k, {}), **v}

    def lookup(self, base_id: str | None, archetype: str) -> ThreatPosterior:
        base_cfg = self._by_base.get(base_id.upper().removeprefix("0X").zfill(8)) if base_id else None
        arch_cfg = self._archetypes.get(archetype) or self._archetypes["generic_melee"]
        merged = {**arch_cfg, **(base_cfg or {})}
        return ThreatPosterior(
            archetype=archetype,
            hit_alpha=float(merged.get("hit_alpha", 4.0)),
            hit_beta=float(merged.get("hit_beta", 4.0)),
            block_alpha=float(merged.get("block_alpha", 2.0)),
            block_beta=float(merged.get("block_beta", 6.0)),
            dmg_shape=float(merged.get("dmg_shape", 4.0)),
            dmg_rate=float(merged.get("dmg_rate", 0.25)),
            attack_cadence_s=float(merged.get("attack_cadence_s", 1.6)),
            reach=float(merged.get("reach", 145.0)),
            move_speed=float(merged.get("move_speed", 220.0)),
            ranged=bool(merged.get("ranged", False)),
        )


DEFAULT_PLAYER_DPS = 14.0  # Preserve legacy rollouts for recorded replays.


def smith_focus_order(
    hostiles: list[EntityTrack], player_dps: float = DEFAULT_PLAYER_DPS
) -> list[EntityTrack]:
    """Order engaged hostiles by descending `dps_i / TTK_i` (Smith's Rule), adjusted by distance."""

    def score(t: EntityTrack) -> float:
        est_hp = t.hp if (t.hp is not None and t.hp > 0) else 60.0
        ttk = max(0.5, est_hp / max(2.0, player_dps * (1.0 - 0.4 * t.threat.block_prob)))
        # Penalize enemies that are far away or on another vertical floor
        reach_factor = 1.0 if t.dist <= t.threat.reach * 1.5 else max(0.25, 250.0 / max(250.0, t.dist))
        if abs(t.dz) > 180.0:
            reach_factor *= 0.2
        return (t.threat.expected_dps / ttk) * reach_factor

    return sorted(hostiles, key=score, reverse=True)


def _quantile(sorted_vals: list[float], q: float) -> float:
    if not sorted_vals:
        return 0.0
    idx = max(0, min(len(sorted_vals) - 1, int(round(q * (len(sorted_vals) - 1)))))
    return sorted_vals[idx]


def fight_world(
    state: SituationState, pace: CharacterPace, *, allies: tuple[AllyView, ...] = (),
    immune: set[str] | None = None, level: int | None = None, snapshot: WorldSnapshot | None = None,
    focus: str | None = None, observed_hp: dict[str, float] | None = None,
) -> FightWorld:
    """Freeze the current tracks before the next tracker update mutates them."""
    p = state.player
    world = FightWorld(
        state.revision, p.hp, p.max_hp, (), allies, level, p.mp, p.weapon_out,
        can_heal=bool(p.instant_heal_potions or p.has_heal_spell),
        on_pathgrid=p.on_pathgrid,
        choke_available=any(
            spot.kind in ("cover", "doorway") and spot.max_simultaneous_attackers == 1
            and spot.traversable.value and spot.ref_id not in state.unreachable_refs
            for spot in state.tactical_spots
        ),
        weapon=weapon_readiness(snapshot) if snapshot else "unknown",
    )
    ordered = smith_focus_order(state.live_hostiles(), world.personal_dps(pace))
    blocked = immune or set()
    ordered.sort(key=lambda t: (t.ref_id in blocked, t.ref_id != focus))
    return replace(world, foes=tuple(
        Opponent(t.ref_id, observed_hp.get(t.ref_id) if observed_hp is not None else t.hp,
                 t.threat.archetype, t.base_id, t.dist, t.dz,
                 incoming_dps=t.threat.expected_dps, ranged=t.threat.ranged,
                 reachable=t.intent.value != "unreachable" and t.ref_id not in state.unreachable_refs,
                 immune=t.ref_id in blocked)
        for t in ordered
    ))


def advance_pace(
    pace: CharacterPace, before: FightWorld, state: SituationState,
    action: dict[str, Any], *, seconds: float, observed_hp: dict[str, float],
    last: dict[str, Any] | None = None,
) -> CharacterPace:
    """Attribute only verified exposure. Missing actors are not kills or healing."""
    if (seconds <= 0 or state.discontinuity or state.player.mode != "game"
            or before.turn <= pace.last_turn or before.turn >= state.revision or not before.foes):
        return pace
    ref = action.get("ref") if action.get("type") == "attack" else None
    i = next((i for i, foe in enumerate(before.foes) if foe.ref == ref), None)
    if i is None:
        if len(before.foes) != 1 or action.get("type") == "attack":
            return pace
        i = 0
    foe = before.foes[i]
    now = state.tracks.get(foe.ref)
    if now and foe.form and now.base_id and now.base_id != foe.form:
        return pace

    # Duel captures both endpoints before any post-combat wait. At the next
    # freeze a dead actor can report full HP again, and the player may have healed.
    last = last or {}
    result = last.get("result") or {}
    exchange = {}
    if result.get("outcome") == "invalid_sample":
        return pace
    if ref and last.get("action") == "attack" and last.get("ref") == ref:
        exchange = result.get("exchange") or {}
        frames = result.get("frames") or last.get("frames")
        if exchange and isinstance(frames, int) and frames > 0:
            seconds = frames / P.SHIM_FPS

    def pair(key: str) -> tuple[float, float] | None:
        values = exchange.get(key)
        if (isinstance(values, (list, tuple)) and len(values) == 2
                and all(isinstance(v, (float, int)) and math.isfinite(v) for v in values)):
            return values[0], values[1]
        return None

    enemy = pair("opponent_hp")
    if not enemy and (not now or not now.visible_now):
        return pace
    taken = None
    if len(before.foes) == 1 and all(t.ref_id == foe.ref for t in state.live_hostiles()):
        start, end = pair("player_hp") or (before.hp, state.player.hp)
        if start >= end and not any(foe.ref in a.attacked_by for a in before.allies):
            taken = start - end
    dealt = healed = None
    initial, hp = enemy or (foe.hp, observed_hp.get(foe.ref))
    if now and now.dead:
        hp = 0
    if hp is not None and initial and initial > 0:
        recovered = exchange.get("opponent_recovered_hp")
        healed = max(0, hp - initial)
        if isinstance(recovered, (float, int)) and math.isfinite(recovered):
            healed = max(healed, recovered)
        if (ref and not foe.immune and foe.reachable and before.weapon not in ("broken", "depleted")
                and not any(a.target in (None, ref) for a in before.allies) and hp < initial):
            dealt = effective_work(before, i) * min(1.0, (initial - hp) / initial)
    if taken is None and healed is None and dealt is None:
        return pace
    return pace.observe(turn=before.turn, seconds=seconds, archetype=foe.archetype,
                        form=foe.form or (now.base_id if now else None),
                        taken=taken, dealt=dealt, healed=healed,
                        combat_seconds=max(1.0, seconds - approach_time(foe)))


def predict_exchange(
    state: SituationState,
    *,
    style: str = "guarded",
    player_base_dps: float = DEFAULT_PLAYER_DPS,
    pace: CharacterPace | None = None,
    fight: FightAssessment | None = None,
    world: FightWorld | None = None,
    heal_reserve_ratio: float = 0.30,
    n_samples: int = 128,
    seed: int = 42,
    was_committed: bool = False,
) -> ExchangeForecast:
    """Fast deterministic-seeded Monte Carlo rollout for combat TTK / TTD and tactical recommendation."""
    hostiles = state.live_hostiles()
    if not hostiles:
        return ExchangeForecast(
            focus_order=[],
            ttk_p50_s=0.0,
            ttd_p10_s=99.0,
            ttd_p50_s=99.0,
            survival_margin=99.0,
            p_win_before_reserve=1.0,
            p_death_10s=0.0,
            expected_hp_loss_3s=0.0,
            recommendation="commit",
        )

    if pace is not None:
        world = world or fight_world(state, pace)
        fight = fight or FightModel.assess(world, pace=pace)
        player_base_dps = world.personal_dps(pace)
    views = {f.ref: f for f in fight.foes} if fight else {}
    ordered = smith_focus_order(hostiles, player_dps=player_base_dps)
    if views:
        order = {ref: i for i, ref in enumerate(views)}
        ordered.sort(key=lambda t: order.get(t.ref_id, len(order)))
    # Style modifiers on outgoing DPS & incoming damage mitigation
    if style == "melee":
        out_mult, in_mult = 1.15, 1.0
    elif style == "tactical":
        out_mult, in_mult = 0.92, 0.45
    elif style == "backpedal":
        out_mult, in_mult = 0.85, 0.55
    elif style == "kite_ranged":
        out_mult, in_mult = 0.75, 0.45
    else:  # guarded
        out_mult, in_mult = 0.90, 0.65

    # These ratios are constant across Monte Carlo draws. Pool by form once
    # per foe instead of scanning the pace history in every draw.
    pressure = {}
    for t in ordered:
        if view := views.get(t.ref_id):
            scale = view.aggro_share
            if pace is not None and t.threat.expected_dps > 0:
                rate, _ = pace.rates(t.threat.archetype, t.base_id, t.threat.expected_dps)
                scale *= rate / t.threat.expected_dps
            pressure[t.ref_id] = scale

    rng = random.Random(seed + state.revision)
    player_hp = max(1.0, state.player.hp)
    reserve_hp = state.player.max_hp * heal_reserve_ratio

    ttks: list[float] = []
    ttds: list[float] = []
    wins_before_reserve = 0
    deaths_10s = 0
    hp_losses_3s: list[float] = []

    for _ in range(n_samples):
        # Sample per-enemy damage rates and remaining HP
        enemies = []
        for t in ordered:
            hit_p = rng.betavariate(max(0.5, t.threat.hit_alpha), max(0.5, t.threat.hit_beta))
            # Sample burstiness around mean_dmg; widen lower-tail uncertainty for 0-observation priors
            eff_shape = max(1.0, t.threat.dmg_shape * (0.55 if t.threat.observations == 0 else 1.0))
            eff_rate = max(1e-4, t.threat.dmg_rate * (0.55 if t.threat.observations == 0 else 1.0))
            dmg = max(1.0, rng.gammavariate(eff_shape, 1.0 / eff_rate))
            dps_in = (dmg * hit_p / max(0.3, t.threat.attack_cadence_s)) * in_mult
            # Account for staggered arrival time if enemy is closing
            delay = (
                t.time_to_contact_s
                if t.time_to_contact_s is not None
                else (
                    0.0
                    if t.dist <= t.threat.reach
                    else max(0.5, (t.dist - t.threat.reach) / max(80.0, t.threat.move_speed))
                )
            )
            ehp = t.hp if (t.hp is not None and t.hp > 0) else 65.0
            eff_out = max(2.0, player_base_dps * out_mult * (1.0 - 0.45 * t.threat.block_prob))
            if view := views.get(t.ref_id):
                # The assessment includes approach, allies and self-healing. Preserve
                # style variation, without charging approach a second time.
                eff_out = ehp * out_mult / max(0.25, view.seconds_to_kill[1] - delay)
                dps_in *= pressure[t.ref_id]
            enemies.append([ehp, eff_out, dps_in, delay])

        # Simulate in 0.25s steps up to 30s
        dt = 0.25
        t_now = 0.0
        hp = player_hp
        hp_at_3s = player_hp
        dead_t: float | None = None
        clear_t: float | None = None
        for step in range(120):
            t_now = (step + 1) * dt
            # Focus first living enemy in Smith order
            alive = [e for e in enemies if e[0] > 0.0]
            if not alive:
                clear_t = t_now
                break
            target = alive[0]
            if target[3] <= t_now:
                target[0] -= target[1] * dt
            for e in alive:
                if e[0] > 0.0 and e[3] <= t_now:
                    hp -= e[2] * dt
            if step == 11:  # 3.0s
                hp_at_3s = max(0.0, hp)
            if hp <= 0.0 and dead_t is None:
                dead_t = t_now
                break

        ttks.append(clear_t if clear_t is not None else 30.0)
        ttds.append(dead_t if dead_t is not None else 30.0)
        hp_losses_3s.append(max(0.0, player_hp - hp_at_3s))
        if clear_t is not None and (dead_t is None or clear_t < dead_t) and hp >= reserve_hp:
            wins_before_reserve += 1
        if dead_t is not None and dead_t <= 10.0:
            deaths_10s += 1

    ttks.sort()
    ttds.sort()
    ttk_p50 = _quantile(ttks, 0.50)
    ttd_p10 = _quantile(ttds, 0.10)
    ttd_p50 = _quantile(ttds, 0.50)
    margin = ttd_p10 / max(0.5, ttk_p50)
    p_win = wins_before_reserve / n_samples
    p_death_10s = deaths_10s / n_samples
    exp_loss_3s = sum(hp_losses_3s) / n_samples

    # Hysteresis recommendation (calibrated for wounded / uncalibrated-prior caution)
    threshold = DISENGAGE_MARGIN_THRESHOLD if was_committed else COMMIT_MARGIN_THRESHOLD
    wounded_trade = state.player.hp_ratio < 0.55 and (p_win < 0.85 or exp_loss_3s > player_hp * 0.12)
    if state.player.hp_ratio <= max(heal_reserve_ratio, 0.45) and state.player.instant_heal_potions > 0:
        rec = "heal_now"
    elif margin < DISENGAGE_MARGIN_THRESHOLD:
        rec = "disengage"
    elif margin < threshold or (len(hostiles) >= 2 and state.attackers_in_reach_2s >= 2):
        rec = "funnel_or_kite"
    elif wounded_trade:
        rec = "guarded_trade" if margin >= 2.0 else "funnel_or_kite"
    elif margin >= COMMIT_MARGIN_THRESHOLD and p_death_10s < 0.05 and p_win >= 0.75:
        rec = "commit"
    else:
        rec = "guarded_trade"

    if fight:
        rec = {"leave": "disengage", "no_way_out": "disengage",
               "heal_first": "heal_now", "fight_at_choke": "funnel_or_kite"}.get(fight.verdict, rec)
        p_win = min(p_win, fight.p_win)

    return ExchangeForecast(
        focus_order=[t.ref_id for t in ordered],
        ttk_p50_s=ttk_p50,
        ttd_p10_s=ttd_p10,
        ttd_p50_s=ttd_p50,
        survival_margin=margin,
        p_win_before_reserve=p_win,
        p_death_10s=p_death_10s,
        expected_hp_loss_3s=exp_loss_3s,
        recommendation=rec,
    )


def update_priors_from_step(
    prev_state: SituationState,
    curr_state: SituationState,
    *,
    anomalous: bool = False,
) -> None:
    """Online within-encounter Bayesian update of enemy threat posteriors.

    Quarantines anomalous samples (flagged by the QA Anomaly Oracle) so port bugs never
    corrupt combat priors.
    """
    if anomalous or curr_state.discontinuity is not None or curr_state.dt_frames <= 0:
        return
    hp_loss = prev_state.player.hp - curr_state.player.hp
    if hp_loss <= 1.0:
        return
    # Attribute damage only to hostiles that could plausibly reach the player during the interval.
    attackers = [t for t in curr_state.live_hostiles() if t.dist <= t.threat.reach * 1.35 or t.threat.ranged]
    if not attackers:
        return
    per_attacker_dmg = hp_loss / len(attackers)
    for t in attackers:
        t.threat.update_observed_hit(per_attacker_dmg)
