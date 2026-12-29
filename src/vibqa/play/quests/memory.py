"""Session-local conversation and quest caches, separate from journal evidence."""

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class QuestMemory:
    put_off: set[tuple[str | None, str]] = field(default_factory=set)
    ask_anew: set[str] = field(default_factory=set)
    asked_moves: dict[str, int] = field(default_factory=dict)
    they_want: dict[str, list[tuple[tuple[int, int], ...]]] = field(default_factory=dict)
    asked_at: dict[tuple[str | None, str], float] = field(default_factory=dict)
    charmed: dict[str, float] = field(default_factory=dict)
    settled: tuple[tuple, dict[str, str]] | None = None
    had_for: dict[tuple[str, int], set[str]] = field(default_factory=dict)
    spots_seen: dict[str, int] = field(default_factory=dict)
    things_used: dict[str, int] = field(default_factory=dict)


def quest_memory(session: Any) -> QuestMemory:
    memory = getattr(session, "quest_memory", None)
    if not isinstance(memory, QuestMemory):
        memory = QuestMemory()
        session.quest_memory = memory
    # Onward and liking still share these collections by their old names.
    for name in ("put_off", "ask_anew", "asked_moves", "they_want", "asked_at", "charmed"):
        alias = "_" + name
        existing = getattr(session, alias, None)
        if existing is getattr(memory, name):
            continue
        if isinstance(existing, type(getattr(memory, name))):
            setattr(memory, name, existing)
        else:
            try:
                setattr(session, alias, getattr(memory, name))
            except AttributeError:  # Slotted clients only expose quest_memory.
                pass
    return memory
