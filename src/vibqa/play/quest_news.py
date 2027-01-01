"""What her journal does not know about a quest: who in it has died, and which foe in it she cannot beat yet.

batch1_knight went to the Gatekeeper on three evenings. The journal said "Jayred is still willing to come
fight the Gatekeeper with me", and each new plan went to fetch him. He lay dead beside the gate since the
first of them. The Gatekeeper healed faster than the sword hurt it, which was known as well, but was told only
in its sight. So she ran, and the next plan began with Jayred. In her pack were three bottles that end the
healing: nobody told her that either."""

from __future__ import annotations

import re
from typing import Any

from vibqa.play import (
    liking,
    poisons,
    prospects,
    quest_guide,
    quest_log,
    quest_targets,
    quest_things,
    sought,
    whereabouts,
)

_WORDS = re.compile(r"[^\W_]+")


def _dead(session: Any, text: str) -> list[str]:
    named = getattr(getattr(session, "world", None), "named_in", None)
    return [name for name in named(text) if whereabouts.all_dead(session, name)] if named else []


def _foes(session: Any, title: str, text: str, outheals: dict[str, tuple[str, float]],
          unbeaten: dict[str, str]) -> dict[str, str]:
    """Base to name of the kinds that this quest speaks of or points at and that there is news of. By the
    game's data alone only of who has what it waits for: the journal speaks of the Gatekeeper while she
    gathers the cure for its healing."""
    said = f" {' '.join(_WORDS.findall(text.casefold()))} "
    at = {name.casefold() for name, _ in quest_targets.people(session, title)}
    has = quest_things.holders(session, title)
    ahead = {base: name for base, (name, _) in outheals.items() if name in has}
    return {**ahead, **{
        base: name for base, name in {**unbeaten, **poisons.meant(session)}.items()
        if name and (name.casefold() in at or f" {' '.join(_WORDS.findall(name.casefold()))} " in said)}}


def barred(session: Any, title: str, text: str) -> list[str]:
    """The foes in the way of this quest that she cannot beat with what she has."""
    outheals, unbeaten = prospects.outheals(session), prospects.unbeaten(session)
    return sorted({name for base, name in _foes(session, title, text, outheals, unbeaten).items()
                   if base in outheals or base in unbeaten})


def stuck(session: Any, title: str) -> bool:
    """Whether such a foe stands in the way of the quest as it is now, or what it needs is lost."""
    text = quest_log.current(session).get(title) or ""
    return bool(quest_things.lost(session, title) or barred(session, title, text) or any(
        quest_guide.beyond(session, entry) for entry in quest_guide.entries()
        if entry["title"].casefold() == title.casefold()))


def how(session: Any, title: str, text: str) -> str:
    """For the planner, next to the words of the journal. Empty when there is nothing to add."""
    parts = [f"{name} is dead, whatever the journal says: nobody can ask them or fight beside them."
             for name in _dead(session, text)]
    parts.append(quest_things.lost(session, title) or "")
    outheals, unbeaten = prospects.outheals(session), prospects.unbeaten(session)
    foes = _foes(session, title, text, outheals, unbeaten)
    cures = {name: vial for base, name in foes.items()
             if (vial := poisons.stopper(session, session.cur, base))}
    for name, (_, bottle, count) in cures.items():
        parts.append(f"You carry {count} {bottle}. One of them on your weapon ends the healing of the "
                     f"{name} for good. In a fight with it that is done by itself: go and fight it.")
    fought = unbeaten.values()
    heals = {name: grows for name, grows in outheals.values()}
    for name in sorted({name for base, name in foes.items() if base in outheals or base in unbeaten}):
        why = (f"The {name} healed as fast as you hurt it with the weapon in your hand, and will do so again."
               if name in fought else
               f"{name} has what this quest waits for, heals {heals[name]:g} health a second and comes after "
               f"whoever it sees. You deal about {prospects.pace(session)[0]:.0f} and cannot kill it so.")
        parts.append(f"{why} Leave this quest until you have a much stronger weapon or a poison made for it.")
    return " ".join(filter(None, [*parts, sought.takers(session, title), liking.refused(session, title)]))
