"""How gates, doors and drops have answered her in this session."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class DoorMemory:
    """References are the shim's strings."""

    # Spot of the gate, the side she met it from, hour
    refused: dict[str, tuple[list[float], list[float], float]] = field(default_factory=dict)
    lines: dict[str, list[float]] = field(default_factory=dict)  # from where a gate was opened
    barred: dict[str, str] = field(default_factory=dict)  # locked door to the goal behind it
    seen_open: set[str] = field(default_factory=set)  # she looked at it, and the game named no lock
    lock_words: dict[str, str] = field(default_factory=dict)  # what the game last called the lock of a door
    # Doors that a walk did not get to, while another one leads there too, with the door she had come in by
    gave_out: dict[str, Any] = field(default_factory=dict)
    blocked_open: dict[str, int] = field(default_factory=dict)  # stops at a gate that stood open
    sent_round: dict[str, int] = field(default_factory=dict)
    followed: dict[str, Any] = field(default_factory=dict)  # who came through how many doors in a row


def door_memory(session: Any) -> DoorMemory:
    memory = getattr(session, "door_memory", None)
    if not isinstance(memory, DoorMemory):
        memory = session.door_memory = DoorMemory()
    return memory


def fall_place(session: Any, cell: Any) -> Any:
    """Where a fall is remembered: outdoors in the whole land. A walk there seldom begins in the same cell
    twice, and Veyra fell down one hillside two times."""
    land = getattr(getattr(session, "world", None), "worldspace", None)
    return (land(cell) if land and cell else None) or cell
