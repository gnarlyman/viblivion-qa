"""Typed Belief, EntityTrack, TacticalSpot, Commitment, and SituationState models.

Every derived fact carries provenance (`source`, `confidence`, `seen_frame`, `ttl_frames`).
World-mutation beliefs are scoped to `save_lineage_id` so checkpoint reloads roll them back
cleanly while general semantic/procedural priors persist across runs.
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import asdict, dataclass, field
from typing import Any, Generic, Literal, TypeVar

T = TypeVar("T")

BeliefSource = Literal["engine", "vision", "inferred", "memory"]
IntentKind = Literal[
    "approach",
    "retreat",
    "hold_range",
    "windup",
    "in_reach",
    "recover",
    "block",
    "cast",
    "flee",
    "unreachable",
    "idle",
    "dead",
    "missing",
    "unknown",
]


@dataclass(slots=True)
class Belief(Generic[T]):
    """A typed value with provenance, confidence, and frame-based expiry."""

    value: T
    confidence: float = 1.0
    source: BeliefSource = "engine"
    seen_frame: int = 0
    ttl_frames: int = 600

    def age(self, now_frame: int) -> int:
        return max(0, now_frame - self.seen_frame)

    def decayed_confidence(self, now_frame: int) -> float:
        if self.ttl_frames <= 0:
            return 0.0
        a = self.age(now_frame)
        if a >= self.ttl_frames:
            return 0.0
        return round(max(0.0, self.confidence * (1.0 - a / self.ttl_frames)), 4)

    def is_fresh(self, now_frame: int) -> bool:
        return self.age(now_frame) < self.ttl_frames

    def to_dict(self, now_frame: int | None = None) -> dict[str, Any]:
        conf = self.confidence if now_frame is None else self.decayed_confidence(now_frame)
        return {
            "value": self.value,
            "confidence": round(conf, 4),
            "source": self.source,
            "seen_frame": self.seen_frame,
        }


@dataclass(slots=True)
class ThreatPosterior:
    """Bayesian per-actor combat capability posterior (partially pooled from archetype priors)."""

    archetype: str = "unknown"
    # Beta(hit_alpha, hit_beta) for landing an attack per swing window
    hit_alpha: float = 4.0
    hit_beta: float = 4.0
    # Beta(block_alpha, block_beta) for blocking player swings
    block_alpha: float = 2.0
    block_beta: float = 6.0
    # Gamma(dmg_shape, dmg_rate) for damage per landed hit (mean = shape / rate)
    dmg_shape: float = 4.0
    dmg_rate: float = 0.25  # prior mean 16 HP/hit
    attack_cadence_s: float = 1.6
    reach: float = 145.0
    move_speed: float = 220.0
    ranged: bool = False
    observations: int = 0

    @property
    def hit_prob(self) -> float:
        return self.hit_alpha / max(1e-6, self.hit_alpha + self.hit_beta)

    @property
    def block_prob(self) -> float:
        return self.block_alpha / max(1e-6, self.block_alpha + self.block_beta)

    @property
    def mean_hit_damage(self) -> float:
        return self.dmg_shape / max(1e-6, self.dmg_rate)

    @property
    def expected_dps(self) -> float:
        return (self.mean_hit_damage * self.hit_prob) / max(0.25, self.attack_cadence_s)

    def update_observed_hit(self, damage: float) -> None:
        if damage <= 0:
            return
        # Soft-clipped conjugate Gamma update to avoid single-sample blowup while reacting fast.
        self.dmg_shape += 1.5
        self.dmg_rate += 1.5 / max(1.0, min(damage, 250.0))
        self.hit_alpha += 1.0
        self.observations += 1

    def update_observed_miss(self) -> None:
        self.hit_beta += 1.0
        self.observations += 1

    def update_observed_block(self, blocked: bool) -> None:
        if blocked:
            self.block_alpha += 1.0
        else:
            self.block_beta += 1.0
        self.observations += 1

    def to_dict(self) -> dict[str, Any]:
        return {
            "archetype": self.archetype,
            "expected_dps": round(self.expected_dps, 2),
            "mean_hit_dmg": round(self.mean_hit_damage, 1),
            "hit_prob": round(self.hit_prob, 2),
            "block_prob": round(self.block_prob, 2),
            "reach": round(self.reach, 1),
            "ranged": self.ranged,
            "observations": self.observations,
        }


@dataclass(slots=True)
class TrackSample:
    """One timestamped observation of an entity in simulation frames."""

    sim_frame: int
    pos: tuple[float, float, float]
    dist: float
    hp: float | None
    hostile: bool
    dead: bool


@dataclass(slots=True)
class EntityTrack:
    """Persistent multi-frame track for an actor or key world entity."""

    ref_id: str
    entity_type: str  # NPC_, CREA, DOOR, CONT, ACTI, ...
    name: str
    base_id: str | None = None
    pos: Belief[tuple[float, float, float]] = field(
        default_factory=lambda: Belief((0.0, 0.0, 0.0), 0.0, "inferred", 0, 1)
    )
    vel: Belief[tuple[float, float, float]] = field(
        default_factory=lambda: Belief((0.0, 0.0, 0.0), 0.0, "inferred", 0, 180)
    )
    dist: float = 0.0
    bearing_deg: float = 0.0
    dz: float = 0.0
    radial_closing_speed: float = 0.0  # > 0 means approaching player (units/sec)
    time_to_contact_s: float | None = None
    hostile: bool = False
    dead: bool = False
    hp: float | None = None
    mp: float | None = None  # assist-tier (VIBQA_OBS_EXT=1): hostile magicka
    fatigue: float | None = None  # assist-tier (VIBQA_OBS_EXT=1): hostile fatigue
    weapon_drawn: bool | None = None  # assist-tier (VIBQA_OBS_EXT=1)
    door_state: str | None = None  # open | opening | closed | closing (from GetOpenState or swing_note)
    hp_delta_per_s: float = 0.0
    intent: Belief[IntentKind] = field(default_factory=lambda: Belief("unknown", 0.3, "inferred", 0, 180))
    threat: ThreatPosterior = field(default_factory=ThreatPosterior)
    last_known_pos: tuple[float, float, float] | None = None
    last_seen_cell: str = ""
    visible_now: bool = True
    history: deque[TrackSample] = field(default_factory=lambda: deque(maxlen=24))

    def compact(self, now_frame: int) -> dict[str, Any]:
        out: dict[str, Any] = {
            "ref": self.ref_id,
            "base_id": self.base_id,
            "type": self.entity_type,
            "name": self.name,
            "dist": round(self.dist, 1),
            "bearing_deg": round(self.bearing_deg, 1),
            "dz": round(self.dz, 1),
            "hostile": self.hostile,
            "dead": self.dead,
            "visible": self.visible_now,
            "intent": self.intent.value,
            "intent_conf": self.intent.decayed_confidence(now_frame),
        }
        if self.hp is not None:
            out["hp"] = round(self.hp, 1)
        if self.mp is not None:
            out["mp"] = round(self.mp, 1)
        if self.fatigue is not None:
            out["fatigue"] = round(self.fatigue, 1)
        if self.weapon_drawn is not None:
            out["weapon_drawn"] = self.weapon_drawn
        if self.door_state is not None:
            out["door_state"] = self.door_state
        if abs(self.radial_closing_speed) >= 5.0:
            out["closing_ups"] = round(self.radial_closing_speed, 1)
        if self.time_to_contact_s is not None:
            out["ttc_s"] = round(self.time_to_contact_s, 2)
        if self.hostile and not self.dead:
            out["threat"] = self.threat.to_dict()
        return out


@dataclass(slots=True)
class PlayerState:
    """Player physical, resource, and kinematic state."""

    pos: tuple[float, float, float] = (0.0, 0.0, 0.0)
    vel: tuple[float, float, float] = (0.0, 0.0, 0.0)
    yaw_deg: float = 0.0
    pitch_deg: float = 0.0
    hp: float = 100.0
    max_hp: float = 100.0
    mp: float = 50.0
    max_mp: float = 50.0
    fatigue: float = 100.0
    hp_delta_per_s: float = 0.0
    weapon_out: bool = False
    sneaking: bool = False
    swimming: bool = False
    underwater: bool = False
    breath_pct: int | None = None
    on_pathgrid: bool = True
    distance_to_path: float = 0.0
    instant_heal_potions: int = 0
    magicka_potions: int = 0
    has_heal_spell: bool = False
    has_touch_spell: bool = False
    mode: str = "game"  # game | menu
    menu_kind: str | None = None
    target_ref: str | None = None
    target_type: str | None = None
    target_name: str | None = None
    target_door_state: str | None = None

    @property
    def hp_ratio(self) -> float:
        return self.hp / max(1.0, self.max_hp)

    def to_dict(self) -> dict[str, Any]:
        return {
            "pos": [round(v, 1) for v in self.pos],
            "speed_ups": round((self.vel[0] ** 2 + self.vel[1] ** 2) ** 0.5, 1),
            "yaw_deg": round(self.yaw_deg, 1),
            "pitch_deg": round(self.pitch_deg, 1),
            "hp": round(self.hp, 1),
            "max_hp": round(self.max_hp, 1),
            "hp_pct": round(100.0 * self.hp_ratio, 1),
            "mp": round(self.mp, 1),
            "max_mp": round(self.max_mp, 1),
            "hp_dps_recent": round(self.hp_delta_per_s, 2),
            "weapon_out": self.weapon_out,
            "on_pathgrid": self.on_pathgrid,
            "instant_heal_potions": self.instant_heal_potions,
            "has_heal_spell": self.has_heal_spell,
            "mode": self.mode,
            "menu_kind": self.menu_kind,
            "target": self.target_ref,
            **({"target_door_state": self.target_door_state} if self.target_door_state is not None else {}),
        }


OUTSIDE, DEAD_END = "leads outside", "dead end: no other way out of there"
FOE_FIRST = "an enemy is nearer to it than you are"


@dataclass(slots=True)
class TacticalSpot:
    """A named, scored spatial affordance (doorway, cover, high ground, exit) with testable hypotheses."""

    spot_id: str  # e.g. "P1", "P2"
    kind: Literal["doorway", "cover", "exit", "high_ground", "open_floor"]
    label: str
    pos: tuple[float, float, float]
    ref_id: str | None = None
    cover_index: int | None = None
    dist: float = 0.0
    bearing_deg: float = 0.0
    dz: float = 0.0
    travel_s: float = 0.0
    max_simultaneous_attackers: int = 3
    traversable: Belief[bool] = field(default_factory=lambda: Belief(True, 0.75, "inferred", 0, 900))
    los_broken: Belief[bool] = field(default_factory=lambda: Belief(False, 0.5, "inferred", 0, 900))
    outside_heal_range: bool = False
    ledge_risk: float = 0.0  # 0..1
    score: float = 0.0
    leads: str = ""  # of a door inside: OUTSIDE or DEAD_END
    foe_first: bool = False  # an enemy is nearer to it than she is

    def compact(self, now_frame: int) -> dict[str, Any]:
        return {
            "id": self.spot_id,
            "kind": self.kind,
            "label": self.label,
            "dist": round(self.dist, 1),
            "bearing_deg": round(self.bearing_deg, 1),
            "dz": round(self.dz, 1),
            "travel_s": round(self.travel_s, 2),
            "funnel_cap": self.max_simultaneous_attackers,
            "traversable_conf": self.traversable.decayed_confidence(now_frame),
            "los_broken": self.los_broken.value,
            "los_conf": self.los_broken.decayed_confidence(now_frame),
            "outside_heal_range": self.outside_heal_range,
            "ledge_risk": round(self.ledge_risk, 2),
            "score": round(self.score, 2),
        }


@dataclass(slots=True)
class Commitment:
    """Structured working memory replacing Classic's 40-word free-text note."""

    goal: str
    option_id: str
    option_args: dict[str, Any]
    started_frame: int
    deadline_frame: int
    expect: dict[str, Any] = field(default_factory=dict)
    abort_if: list[str] = field(default_factory=list)
    fallback_option: str | None = None
    slices_executed: int = 0
    max_slices: int = 6

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class Unknown:
    """Explicit ambiguity the agent may choose an info-gathering option to resolve."""

    key: str
    question: str
    impact: Literal["high", "medium", "low"] = "medium"
    evidence_hint: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(slots=True)
class BlockedObstacle:
    """Local spatial memory of a wall/rock/pillar encountered during movement."""

    pos: tuple[float, float, float]
    blocked_yaw_deg: float
    cell_id: str
    sim_frame: int
    ttl_frames: int = 1800

    def expired(self, now_frame: int) -> bool:
        return (now_frame - self.sim_frame) > self.ttl_frames

    def compact(self, player_pos: tuple[float, float, float]) -> dict[str, Any]:
        d = math.dist(player_pos[:2], self.pos[:2])
        return {
            "dist": round(d, 1),
            "blocked_yaw_deg": round(self.blocked_yaw_deg, 1),
            "pos": [round(v, 1) for v in self.pos],
        }


@dataclass(slots=True)
class SituationState:
    """Complete AV-style snapshot of the current world belief at a freeze boundary."""

    revision: int = 0
    sim_frame: int = 0
    dt_frames: int = 0
    cell_id: str = ""
    place: str = ""
    interior: bool | None = None
    save_lineage_id: str = "root"
    discontinuity: str | None = None  # cell_change | reload | menu_exit | first_obs
    player: PlayerState = field(default_factory=PlayerState)
    tracks: dict[str, EntityTrack] = field(default_factory=dict)
    tactical_spots: list[TacticalSpot] = field(default_factory=list)
    active_commitment: Commitment | None = None
    unknowns: list[Unknown] = field(default_factory=list)
    surround_spread_deg: float = 0.0
    attackers_in_reach_now: int = 0
    attackers_in_reach_2s: int = 0
    ledge_risk_behind: float = 0.0
    unreachable_refs: dict[str, str] = field(default_factory=dict)
    blocked_obstacles: list[BlockedObstacle] = field(default_factory=list)

    def live_hostiles(self) -> list[EntityTrack]:
        return sorted(
            (t for t in self.tracks.values() if t.hostile and not t.dead and t.visible_now),
            key=lambda t: t.dist,
        )

    def missing_hostiles(self) -> list[EntityTrack]:
        return [t for t in self.tracks.values() if t.hostile and not t.dead and not t.visible_now]

    def to_summary_dict(self) -> dict[str, Any]:
        return {
            "revision": self.revision,
            "sim_frame": self.sim_frame,
            "dt_frames": self.dt_frames,
            "cell_id": self.cell_id,
            "place": self.place,
            "interior": self.interior,
            "discontinuity": self.discontinuity,
            "player": self.player.to_dict(),
            "combat_geometry": {
                "live_hostiles": len(self.live_hostiles()),
                "missing_hostiles": len(self.missing_hostiles()),
                "in_reach_now": self.attackers_in_reach_now,
                "in_reach_2s": self.attackers_in_reach_2s,
                "surround_spread_deg": round(self.surround_spread_deg, 1),
                "ledge_risk_behind": round(self.ledge_risk_behind, 2),
            },
            "hostiles": [t.compact(self.sim_frame) for t in self.live_hostiles()[:6]],
            "missing": [t.compact(self.sim_frame) for t in self.missing_hostiles()[:3]],
            "tactical_spots": [s.compact(self.sim_frame) for s in self.tactical_spots[:4]],
            "commitment": self.active_commitment.to_dict() if self.active_commitment else None,
            "unknowns": [u.to_dict() for u in self.unknowns[:4]],
            **({"unreachable_refs": dict(self.unreachable_refs)} if self.unreachable_refs else {}),
            **(
                {
                    "blocked_obstacles": [
                        o.compact(self.player.pos)
                        for o in self.blocked_obstacles[-6:]
                        if not o.expired(self.sim_frame)
                    ]
                }
                if self.blocked_obstacles
                else {}
            ),
        }
