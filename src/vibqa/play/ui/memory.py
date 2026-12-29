"""What one play session remembers of its searches, shops, brews and doors."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class DoorMemory:
    """How gates and doors have answered her. References are the shim's strings."""

    # Spot of the gate, the side she met it from, hour
    refused: dict[str, tuple[list[float], list[float], float]] = field(default_factory=dict)
    lines: dict[str, list[float]] = field(default_factory=dict)  # from where a gate was opened
    barred: dict[str, str] = field(default_factory=dict)  # locked door to the goal behind it
    blocked_open: dict[str, int] = field(default_factory=dict)  # stops at a gate that stood open
    sent_round: dict[str, int] = field(default_factory=dict)
    followed: dict[str, Any] = field(default_factory=dict)  # who came through how many doors in a row


@dataclass(slots=True)
class UiMemory:
    # What the storage state keeps, for a session that has none.
    unsaved: dict[str, Any] = field(default_factory=dict)

    # Searching and gathering
    not_listed: dict[str, float] = field(default_factory=dict)  # gear the inventory hid, with the hour
    arm_tries: dict[str, float] = field(default_factory=dict)
    swept_grounds: list[list[float]] = field(default_factory=list)
    plant_stops: list[tuple[str | None, list[float], list[float]]] = field(default_factory=list)
    light_walk: bool = False  # the thing walked to is not worth a climb
    plants_tried: set[str] = field(default_factory=set)
    wayside_tried: set[str] = field(default_factory=set)

    # Shops and errands
    sold_out: dict[tuple[str, str], float] = field(default_factory=dict)
    gem_shop: tuple[tuple, str] | None = None
    recharges_failed: int = 0
    carried_names: tuple[int, dict[str, str], dict[tuple[str, bool], list]] | None = None
    quest_things: tuple[tuple, dict[str, int]] | None = None

    # Brewing
    unmixed: dict[tuple[str, ...], list[int]] = field(default_factory=dict)
    brew_on: bool = False
    pairs: dict[int, list] = field(default_factory=dict)
    useful_ingredients: dict[tuple[int, int, bool], set[str]] = field(default_factory=dict)

    # Her care, and who was about
    potions_full: bool = False
    heal_refused: tuple[float | None, float | None] | None = None  # health, and how far the enemy was
    kills_since_inspection: int = 0
    foes_seen: dict[str, int] = field(default_factory=dict)
    foes_since: int | None = None
    run_down: set[str] = field(default_factory=set)

    list_strides: dict[tuple[str, str, str], float] = field(default_factory=dict)
    no_prompt: dict[str, int] = field(default_factory=dict)
    doors: DoorMemory = field(default_factory=DoorMemory)


# Modules that do not use this memory yet read these on the session, or drop them there to forget them.
_SHARED = (
    ("plants_tried", "gathered_plants", set),
    ("wayside_tried", "_wayside_tried", set),
    ("run_down", "_run_down", set),
    ("no_prompt", "_no_prompt", dict),
)


def ui_memory(session: Any) -> UiMemory:
    memory = getattr(session, "ui_memory", None)
    if not isinstance(memory, UiMemory):
        memory = session.ui_memory = UiMemory()
    for name, shared, kind in _SHARED:
        kept = getattr(session, shared, None)
        if not isinstance(kept, kind):
            kept = kind()
            setattr(session, shared, kept)
        setattr(memory, name, kept)
    return memory


def ledger(session: Any) -> dict[str, Any]:
    """What outlives a session and a reload: it is kept with the storage state."""
    state = getattr(session, "_stash", None)
    return state if isinstance(state, dict) else ui_memory(session).unsaved
