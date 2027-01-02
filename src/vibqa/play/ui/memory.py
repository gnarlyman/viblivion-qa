"""What one play session remembers of its searches, shops, brews and gear."""

from dataclasses import dataclass, field
from typing import Any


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

    # Shops and errands
    sold_out: dict[tuple[str, str], float] = field(default_factory=dict)
    gem_shop: tuple[tuple, str] | None = None
    heal_shop: tuple[tuple, tuple[str, tuple[str, str, str]] | None] | None = None
    recharges_failed: int = 0
    carried_names: tuple[int, dict[str, str], dict[tuple[str, bool], list]] | None = None
    quest_things: tuple[tuple, dict[str, int]] | None = None

    # Brewing
    unmixed: dict[tuple[str, ...], list[int]] = field(default_factory=dict)
    brew_on: bool = False
    pairs: dict[int, list] = field(default_factory=dict)
    useful_ingredients: dict[tuple[int, int, bool], set[str]] = field(default_factory=dict)

    # Her gear
    dull_weapons: set[str] = field(default_factory=set)  # their enchantment has run out: the game said so
    restricted_gear: set[str] = field(default_factory=set)  # form IDs & lowercase names rejected by the game
    relics_unfit: bool = False  # infamy too high for Crusader's Relics until Wayshrine repentance
    poison_on: dict[str, Any] | None = None  # the weapon it is on, its name, and the health it costs
    put_down: list[dict[str, Any]] = field(default_factory=list)  # to come back for: form, name and cell
    sigil_failed: str | None = None

    # Her care, and who was about
    proved_unfeeling: set[str] = field(default_factory=set)  # kinds that a plain weapon did nothing to
    potions_full: bool = False
    heal_refused: tuple[float | None, float | None] | None = None  # health, and how far the enemy was
    kills_since_inspection: int = 0
    foes_seen: dict[str, int] = field(default_factory=dict)
    foes_since: int | None = None
    run_down: set[str] = field(default_factory=set)

    list_strides: dict[tuple[str, str, str], float] = field(default_factory=dict)
    no_prompt: dict[str, int] = field(default_factory=dict)


# Modules that do not use this memory yet read these on the session, or drop them there to forget them.
_SHARED = (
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
