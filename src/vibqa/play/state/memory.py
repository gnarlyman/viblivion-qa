"""Per-session world observations. Storage-backed ledgers stay with the save when available."""

from __future__ import annotations

from collections import deque
from dataclasses import MISSING, dataclass, field, fields
from pathlib import Path
from typing import Any

Point = list[float]
Row = dict[str, Any]
Cell = str | None
STRIDES = 300
UNREAD = object()


@dataclass(slots=True)
class WorldMemory:
    # Footing, collision queries, and the bounded history used to estimate walking speed.
    aloft: tuple[int, int] | None = None
    solid: Any = UNREAD  # None is a cached miss.
    cleared: Any = None  # and what of it is gone (nav/cleared.py)
    solid_refs: Any = None  # which thing each row of it is
    ground_map: tuple[tuple, Point, Any] | None = None
    stretch: tuple[tuple, Point, bool] | None = None
    looks: dict[tuple, tuple[int, int]] = field(default_factory=dict)
    round: tuple[Cell, set[tuple[float, ...]]] | None = None
    strayed: list[tuple[Cell, Point]] = field(default_factory=list)
    footings: list[tuple] = field(default_factory=list)  # (step, cell, place, which way, who stood there)
    held_up: list[tuple[int, Cell, Point]] = field(default_factory=list)
    paced: tuple[int, Point] | None = None
    steps_up: dict[tuple[int, ...], int] = field(default_factory=dict)
    climbs: list[tuple[Cell, Point]] = field(default_factory=list)
    stuck_outdoors: dict[str, list[int | None]] = field(default_factory=dict)  # where the walks to it ended
    strides: deque[float] = field(default_factory=lambda: deque(maxlen=STRIDES))
    strode: tuple[int | None, Point | None, Cell] | None = None
    leapt: int | None = None
    hurried: bool = False  # every frame counts on this walk: turn at once, not smoothly
    edge_looks: list[Any] = field(default_factory=list)
    edge_backs: dict[tuple, bool] = field(default_factory=dict)
    lava_last: Point | None = None
    lava_map: tuple[tuple, Point, Any] | None = None
    dry: Point | None = None
    floated: Point | None = None
    lava_ahead: int | None = None
    trapped: dict[tuple, bool] = field(default_factory=dict)
    hazards_warned: dict[str | tuple, Point] = field(default_factory=dict)

    # Gates, locks and route evidence. Geometry objects belong to higher layers.
    picks_and_skill: tuple[Row, int, int, int] | None = None
    locked_doors: tuple[set[str], dict[str, Any]] | None = None
    key_carriers: tuple[Any, dict[str, list[str]]] | None = None
    land_gates: dict[int, tuple[Any, ...]] = field(default_factory=dict)
    gate_ends: dict[tuple[str, int], int] = field(default_factory=dict)
    came_in: Cell = None
    turned: dict[str, tuple[float, int | None]] = field(default_factory=dict)  # the angle, and since when
    gates_by_ref: tuple[Any, dict[str, Any]] | None = None
    reached: tuple[tuple, tuple[set, set]] | None = None
    left_locked: dict[str, tuple[float, float, str]] = field(default_factory=dict)
    door_hops: list[Row] = field(default_factory=list)
    rejoin_failed: dict[tuple[str, int], Point] = field(default_factory=dict)
    cover_shown: tuple[Cell, list[Row]] | None = None
    wayside_tried: set[str] = field(default_factory=set)
    gathered_plants: set[str] = field(default_factory=set)
    bare_plants: frozenset[int] = frozenset()  # picked by the last save. They grow back
    beds_taken: dict[str, float] = field(default_factory=dict)
    empty_haunts: dict[int, float] = field(default_factory=dict)  # places of wild creatures, and since when

    # Sightings and goals. A fresh save supersedes earlier sightings.
    last_save: tuple[Path, float] | None = None
    left: dict[str, Any] = field(default_factory=dict)
    met: dict[int, tuple[float, Any]] = field(default_factory=dict)
    seen_dead: list[int] = field(default_factory=list)  # people and beasts whose bodies she has seen
    sunken: list[int] = field(default_factory=list)  # bodies that nobody gets at any more
    missed: dict[int, tuple[float, tuple]] = field(default_factory=dict)
    goal_focus: Row = field(default_factory=lambda: {"id": None})
    quest_moves: int = 0
    behind_guide: dict[tuple, list[int]] = field(default_factory=dict)
    sought_tried: set[str] = field(default_factory=set)
    said: dict[str, Row] = field(default_factory=dict)
    held_doors: dict[Any, dict[str, str]] = field(default_factory=dict)  # by where the quests stand
    books_read: set[str] = field(default_factory=set)
    books_from_pack: set[str] = field(default_factory=set)
    told_out: int | None = None  # the room that somebody told her to leave (welcome.py)
    character: str | None = None
    kinds: dict[str, list[Row]] | None = None
    making: Any = None

    # Hostile observations and encounter timing.
    attackers: dict[str, Row] = field(default_factory=dict)
    attackers_prev: dict[str, Row] = field(default_factory=dict)
    attackers_hp: float | None = None
    summon_seen: dict[str, float] = field(default_factory=dict)
    truces: dict[str, int] = field(default_factory=dict)
    impact_pauses: dict[str, int] = field(default_factory=dict)
    approach_pauses: dict[tuple, int] = field(default_factory=dict)
    dry: tuple[float, float] | None = None  # health and magicka when a heal failed for want of it
    kept_off_map: dict[str, int] = field(default_factory=dict)  # enemies the map was refused for
    at_her_heels: dict[float, Row] = field(default_factory=dict)
    hemmed_in: int | None = None
    flare_pair: set[str] = field(default_factory=set)
    corridor_shot: bool = False
    flare_retry: bool = False
    flare_tried: str | None = None
    flare_miss: tuple[str, Point] | None = None

    # Fallbacks for clients without a persistent stash.
    gates: dict[str, Row] = field(default_factory=dict)
    plates: dict[str, float] = field(default_factory=dict)
    locked_chests: dict[str, list[Any]] = field(default_factory=dict)
    lifts: dict[str, Row] = field(default_factory=dict)
    goals: Row = field(default_factory=lambda: {"count": 0, "spent": {}, "rest": {}})
    slow_practice: list[str] = field(default_factory=list)
    hearsay_asked: dict[str, list[str]] = field(default_factory=dict)
    sought: dict[str, Row] = field(default_factory=dict)
    prices: dict[str, Row] = field(default_factory=dict)


_PUBLIC = {"gathered_plants", "gates", "plates", "lifts", "goals", "slow_practice", "hearsay_asked"}


def _legacy_name(name: str) -> str:
    return name if name in _PUBLIC else "_" + name


class _LegacyMemory(WorldMemory):
    """Lightweight clients can seed, replace or clear old attributes between observations."""

    __slots__ = ("client",)

    def __init__(self, client: Any):
        self.client = client


def _alias(name, spec):
    def read(self):
        value = getattr(self.client, name, MISSING)
        if value is not MISSING:
            return value
        if spec.default_factory is MISSING:
            return spec.default
        value = spec.default_factory()
        setattr(self.client, name, value)
        return value

    return property(read, lambda self, value: setattr(self.client, name, value))


# The adapter has a single source of truth, even for a mock that deletes a cache.
for _field in fields(WorldMemory):
    setattr(_LegacyMemory, _field.name, _alias(_legacy_name(_field.name), _field))


def world_memory(session: Any) -> WorldMemory:
    memory = getattr(session, "world_memory", None)
    if isinstance(memory, WorldMemory) and (
        not isinstance(memory, _LegacyMemory) or memory.client is session
    ):
        return memory
    if hasattr(type(session), "world_memory"):
        # Slotted clients may expose only world_memory and a few preloaded values.
        memory = WorldMemory()
        for spec in fields(WorldMemory):
            name = _legacy_name(spec.name)
            if hasattr(session, name):
                setattr(memory, spec.name, getattr(session, name))
    else:
        memory = _LegacyMemory(session)
    session.world_memory = memory
    return memory
