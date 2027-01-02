"""Transient combat observations, owned by one play session."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field
from typing import Any

Point = list[float]
Observation = dict[str, Any]
SWING_TRAIL = 60


@dataclass(slots=True)
class CompanionRegistry:
    """References are normalized integers, and timestamps are simulation frames."""

    known: dict[int, int | None] = field(default_factory=dict)
    lead: tuple[int | None, int | None] | None = None
    friends_hp: dict[int, float] = field(default_factory=dict)
    strikes_at: str | None = None
    foe_stood: bool = False
    turned: set[int] = field(default_factory=set)
    told: set[tuple[int, str]] = field(default_factory=set)
    rise: set[int] = field(default_factory=set)  # killed, they stand up again by themselves


@dataclass(slots=True)
class CombatMemory:
    companions: CompanionRegistry = field(default_factory=CompanionRegistry)
    fight_pace: list[float] = field(default_factory=list)
    lifeless: set[str] = field(default_factory=set)
    attackers: dict[str, str] = field(default_factory=dict)
    healing_ended: list[str] = field(default_factory=list)  # kinds whose healing a poison has taken away
    draws: dict[str, int] = field(default_factory=dict)
    hide_cycles: dict[str, int] = field(default_factory=dict)
    pulled: set[str] = field(default_factory=set)
    kite_nested: bool = False
    kite_carry: Observation | None = None
    kite_hop: Observation | None = None
    door_hold: Observation | None = None
    left_at: dict[str, str] = field(default_factory=dict)
    door_followers: set[str] = field(default_factory=set)
    left_when: dict[str, int] = field(default_factory=dict)  # by place: when she last left enemies there
    about_her: tuple[str, int, list[str]] | None = None  # the place, the frame and the enemies near her
    escapes: dict[str, int] = field(default_factory=dict)
    keyed_doors: set[str] = field(default_factory=set)
    trail: list[tuple[str, Point]] = field(default_factory=list)

    # Reachability evidence per actor. Door openings invalidate the no-way timer.
    stand_offs: dict[str, Observation] = field(default_factory=dict)
    above_her: dict[str, Observation] = field(default_factory=dict)
    behind_bars: dict[str, Observation] = field(default_factory=dict)
    over_edges: dict[str, Observation] = field(default_factory=dict)
    no_way_since: dict[str, Observation] = field(default_factory=dict)
    stands: dict[str, tuple[int, list[float]]] = field(default_factory=dict)  # since when, and where
    floor_ways: deque[tuple[Any, ...]] = field(default_factory=lambda: deque(maxlen=16))
    shut_doors: set[str] = field(default_factory=set)
    doorways: dict[str, Point] = field(default_factory=dict)
    was_beside: dict[str, int | None] = field(default_factory=dict)
    foe_paths: dict[str, list[tuple[int, Point]]] = field(default_factory=dict)

    burn: Observation | None = None
    unhurt: tuple[str, Point] | None = None  # the cell and the last place where a look cost no health
    hurting: list[Observation] = field(default_factory=list)
    knocked_away: Observation | None = None
    opened_bodies: set[str] = field(default_factory=set)
    air_tries: dict[str, int] = field(default_factory=dict)
    swings: dict[str, Observation] = field(default_factory=dict)
    swing_trail: deque[Point] = field(default_factory=lambda: deque(maxlen=SWING_TRAIL))
    swing_waits: dict[str, int] = field(default_factory=dict)

    def take_carry(self) -> Observation | None:
        carry, self.kite_carry = self.kite_carry, None
        return carry


def _optional(name):
    """Old callers distinguish an absent one-shot hint from a stored value."""

    def write(self, value):
        if value is not None:
            setattr(self.client, name, value)
        elif hasattr(self.client, name):
            delattr(self.client, name)

    return property(lambda self: getattr(self.client, name, None), write)


class _LegacyMemory(CombatMemory):
    """Compatibility with lightweight drivers that still seed individual attributes."""

    kite_carry = _optional("_kite_carry")
    door_hold = _optional("_door_hold")
    burn = _optional("_burn")

    def __init__(self, client):
        self.client = client
        super().__init__(
            kite_carry=getattr(client, "_kite_carry", None),
            door_hold=getattr(client, "_door_hold", None),
            burn=getattr(client, "_burn", None),
        )
        for attr, name in (
            ("attackers", "_duel_attackers"),
            ("pulled", "_duel_pulled"),
            ("hide_cycles", "_hide_cycles"),
            ("no_way_since", "_no_way_since"),
            ("doorways", "_doorways"),
            ("escapes", "_escapes"),
            ("opened_bodies", "_opened_bodies"),
            ("fight_pace", "fight_pace"),
            ("hurting", "_hurting"),
            ("keyed_doors", "keyed_doors"),
            ("trail", "_trail"),
            ("air_tries", "_air_tries"),
            ("door_followers", "_door_followers"),
        ):
            old = getattr(client, name, None)
            if old is not None:
                setattr(self, attr, old)
            elif attr != "door_followers":
                setattr(client, name, getattr(self, attr))
        self.companions.known = getattr(client, "_companions", None) or self.companions.known
        client._companions = self.companions.known

    def refresh(self):
        # Unlike PlaySession, legacy drivers can replace these between observations.
        client = self.client
        self.companions.known = client._companions
        self.companions.strikes_at = getattr(client, "_strikes_at", self.companions.strikes_at)
        self.air_tries = client._air_tries
        self.hurting = client._hurting
        self.trail = client._trail
        self.keyed_doors = getattr(client, "keyed_doors", self.keyed_doors)
        self.door_followers = getattr(client, "_door_followers", self.door_followers)
        return self


def combat_memory(session: Any) -> CombatMemory:
    memory = getattr(session, "combat_memory", None)
    if (
        not isinstance(memory, CombatMemory)
        or isinstance(memory, _LegacyMemory)
        and memory.client is not session
    ):
        memory = CombatMemory() if hasattr(type(session), "combat_memory") else _LegacyMemory(session)
        session.combat_memory = memory
    return memory.refresh() if isinstance(memory, _LegacyMemory) else memory
