"""One pre-action assessment. No routing, session, inventory policy or action dispatch."""

from __future__ import annotations

import math
from collections.abc import Collection
from dataclasses import dataclass
from typing import Literal

from vibqa.play.state import ItemCatalog, WorldSnapshot

from .pace import CharacterPace

Verdict = Literal["fight", "fight_at_choke", "help", "heal_first", "leave", "no_way_out"]
Reason = Literal["heals_itself", "immune", "out_of_reach"]


@dataclass(frozen=True, slots=True)
class Opponent:
    ref: str
    hp: float | None
    archetype: str = "unknown"
    form: str | None = None
    distance: float = 0
    dz: float = 0
    incoming_dps: float | None = None
    healing_dps: float | None = None
    reachable: bool | None = None
    immune: bool = False
    ranged: bool = False


@dataclass(frozen=True, slots=True)
class AllyView:
    ref: str
    attacked_by: tuple[str, ...] = ()
    seconds_left: float = math.inf
    essential: bool = False
    dps: float = 0
    target: str | None = None


@dataclass(frozen=True, slots=True)
class FightWorld:
    """Typed combat projection. The requested target goes first, followed by other live threats."""

    turn: int
    hp: float
    max_hp: float
    foes: tuple[Opponent, ...]
    allies: tuple[AllyView, ...] = ()
    level: int | None = None
    mp: float = 0
    weapon_out: bool = False
    can_heal: bool = False
    on_pathgrid: bool = True
    choke_available: bool = False
    weapon: Literal["unknown", "ready", "broken", "depleted"] = "unknown"

    def personal_dps(self, pace: CharacterPace) -> float:
        # Don't extrapolate damage from an intact, charged weapon to a failed one.
        # A depleted enchantment still leaves a physical attack. Only immunity
        # or failed reachability excludes personal damage altogether.
        impaired = self.weapon in ("broken", "depleted")
        source = CharacterPace() if impaired else pace
        return source.dps(level=self.level, max_hp=self.max_hp,
                          weapon_out=self.weapon_out and not impaired, mp=self.mp)


def weapon_readiness(
    snapshot: WorldSnapshot,
    *,
    catalog: ItemCatalog | None = None,
    dull_weapons: Collection[str] = (),
) -> Literal["unknown", "ready", "broken", "depleted"]:
    for stack in snapshot.stacks or ():
        if stack.worn and stack.form_type == 33:
            if stack.health == 0:
                return "broken"
            if stack.form in dull_weapons:
                return "depleted"
            record = catalog.resolve(stack) if catalog is not None else None
            if (
                record is not None
                and record.enchanted
                and not record.ignores_resistance
                and record.enchant_cost > 0
            ):
                charge = float(record.max_charge) if stack.charge is None else max(0.0, float(stack.charge))
                if int(charge // record.enchant_cost) < 1:
                    return "depleted"
            if stack.charge == 0:
                return "depleted"
            return "ready" if snapshot.stacks_detailed else "unknown"
    return "unknown"


@dataclass(frozen=True, slots=True)
class FoeView:
    ref: str
    seconds_to_kill: tuple[float, float, float]
    killable: Literal["yes", "no", "unknown"]
    why_not: Reason | None
    killed_by: Literal["me", "ally", "both"] | None
    cost_health: float
    ally_dps: float
    aggro_share: float


@dataclass(frozen=True, slots=True)
class FightAssessment:
    foes: tuple[FoeView, ...]
    allies: tuple[AllyView, ...]
    total_cost: float
    seconds_left_me: float
    exit: object | None
    verdict: Verdict
    p_win: float


def _chance(world: FightWorld, target: FoeView) -> float:
    """Probability of finishing the selected attack. The exit decision also prices the other foes."""
    if target.killable == "no" or world.hp <= 0:
        return 0.0
    foe = world.foes[0]
    health = min(1, world.hp / max(1, world.max_hp))
    # Logistic fit on the older 698 sessions (5,403 attacks), L2 penalty 5.
    # No actor identities or outcome data are features. Health cost is assessed separately.
    logit = (
        1.479
        - 0.304 * math.log(target.seconds_to_kill[1] / 24)
        + 1.595 * (health - 1)
        + 2.639 * (min(1, world.mp / 200) - 0.5)
        - 0.375 * (len(world.foes) - 1)
        - 1.146 * max(0, abs(foe.dz) / 200 - 1)
        - 0.554 * (not world.on_pathgrid)
        - 0.054 * foe.ranged
        - 0.282 * math.log(max(1, foe.hp or 60) / 60)
        + 0.204 * math.log(max(1, world.max_hp) / 180)
    )
    return 1 / (1 + math.exp(-max(-30, min(30, logit))))


def effective_work(world: FightWorld, index: int = 0) -> float:
    """Health-equivalent work for the indexed foe, shared by prediction and pace updates."""
    foe = world.foes[index]
    hp = foe.hp if foe.hp is not None else world.max_hp / 3
    # Rounded effects from log-duration fits on the older calibration sessions.
    wounded = max(0, 1 - world.hp / max(1, world.max_hp))
    effort = (
        0.75 * wounded - 0.45 * (min(1, world.mp / 200) - 0.5) + 0.08 * min(5, len(world.foes) - index - 1)
    )
    return 60 * (max(1, hp) / 60) ** 0.82 * math.exp(effort)


def approach_time(foe: Opponent) -> float:
    """Seconds spent closing to attack range before effective damage begins."""
    return max(0, foe.distance - 150) / 240


def _duration(work, personal, healing, helpers, start):
    """Integrate allied damage up to each ally's survival horizon after reaching the foe."""
    elapsed = damage = 0.0
    remaining = sorted(
        (a.seconds_left - start, a.dps) for a in helpers if a.seconds_left > start and a.dps > 0
    )
    ally = sum(rate for _, rate in remaining)
    for until, rate in [*remaining, (math.inf, 0)]:
        net = personal + ally - healing
        if net <= 0:
            break
        interval = until - elapsed
        if work / net <= interval:
            elapsed += work / net
            damage += ally * work / net
            return elapsed, damage / elapsed
        damage += interval * ally
        work -= interval * net
        elapsed = until
        ally -= rate
    return math.inf, 0.0


class FightModel:
    @staticmethod
    def assess(
        world: FightWorld, *, pace: CharacterPace, exit_route: object | None = None,
        player_dps: float | None = None,
    ) -> FightAssessment:
        if pace.last_turn >= world.turn:
            raise ValueError("pace must contain only earlier turns")
        dps = world.personal_dps(pace) if player_dps is None else player_dps
        views = []
        elapsed = pressure = cost = 0.0
        for i, foe in enumerate(world.foes):
            prior = foe.incoming_dps if foe.incoming_dps is not None else world.max_hp / 50
            taken, healing = pace.rates(foe.archetype, foe.form, prior)
            if foe.healing_dps is not None:
                healing = foe.healing_dps
            helpers = [
                a
                for a in world.allies
                if a.seconds_left > elapsed and (a.target == foe.ref or (a.target is None and i == 0))
            ]
            defenders = [
                a.seconds_left for a in world.allies if foe.ref in a.attacked_by and a.seconds_left > 0
            ]
            shield = max(defenders, default=0)
            personal = 0 if foe.immune or foe.reachable is False else dps
            reason: Reason | None = None
            if foe.immune:
                reason = "immune"
            elif foe.reachable is False:
                reason = "out_of_reach"
            work = effective_work(world, i)
            approach = approach_time(foe) if personal else 0
            duration, ally = _duration(work, personal, healing, helpers, elapsed + approach)
            mid = approach + duration
            if not math.isfinite(mid):
                reason = reason or "heals_itself"
            else:
                reason = None
            spread = 1.8 if pace.dealt.count >= 3 else 2.3
            if math.isfinite(mid):
                elapsed += mid
                share = 0.0 if shield >= elapsed else (1 - shield / elapsed)
                damage = 0.0 if not share or not taken else taken * share * elapsed
                cost += damage
                pressure += taken * share
            elif foe.reachable is not False:
                elapsed = math.inf
                share = 1.0
                damage = math.inf if taken else 0.0
                cost = math.inf if taken else cost
                pressure += taken
            else:
                share = 0.0
                damage = 0.0
            views.append(
                FoeView(
                    foe.ref,
                    (mid / spread, mid, mid * spread),
                    "no" if reason else "unknown" if foe.hp is None else "yes",
                    reason,
                    None if reason else "me" if not ally else "both" if personal else "ally",
                    damage,
                    ally,
                    share,
                )
            )
        seconds = world.hp / pressure if pressure else math.inf
        p = _chance(world, views[0]) if views else 1.0
        verdict: Verdict = "fight"
        if views:
            if views[0].killable == "no" or world.hp <= 0:
                verdict = "leave" if exit_route is not None else "no_way_out"
            elif world.can_heal and world.hp < 0.45 * world.max_hp:
                verdict = "heal_first"
            elif len(views) > 1 and world.choke_available and cost > world.hp * 0.5:
                verdict = "fight_at_choke"
            elif cost >= world.hp or p < 0.2:
                verdict = "leave" if exit_route is not None else "no_way_out"
            elif any(a.attacked_by and not a.essential and a.seconds_left < elapsed for a in world.allies):
                verdict = "help"
        return FightAssessment(tuple(views), world.allies, cost, seconds, exit_route, verdict, p)
