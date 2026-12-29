"""Winning somebody over for what they tell only to a friend (AI-791).

What costs nothing comes first, the free rounds of persuasion. A Charm comes next. Gold closes what is left: a
little of it for an answer she asked for, a good part of her purse for one that a quest of hers needs.
batch1_knight had 1,137 gold, and a quest stood still for hours over a man who wanted to be liked.
"""

from __future__ import annotations

from typing import Any

from vibqa.play import care, dialogue_gates, loot, quest_log
from vibqa.play.quests.memory import quest_memory

QUEST_SHARE = 0.5  # of her gold, for an answer that a quest needs
SPELL_SHARE = 0.2  # of her gold, for a Charm to have
AGAIN = 2.0  # hours until the same person is worth another Charm


def share(session: Any, menu: dict[str, Any], topic: str) -> float:
    """How much of her gold an answer of the person on this screen is worth."""
    if not (gates := getattr(session, "dialogue_gates", None)):
        return dialogue_gates.SMALL_CHANGE
    who = dialogue_gates._speaker(menu, gates) or ""
    still = set(quest_log.stages_now(session)) - quest_log.over(session)
    needed = any(r.needs is not None and r.quest in still for r in gates._said(who, topic))
    return QUEST_SHARE if needed else dialogue_gates.SMALL_CHANGE


def charm(session: Any, ref: str | None) -> dict[str, Any] | None:
    """The Charm she could cast on them now. It fails now and then, so it gets one try in a while."""
    at = quest_memory(session).charmed.get(ref)
    if not ref or at is not None and loot._hours(session) - at < AGAIN:
        return None
    spell = care._known_charm((session.cur or {}).get("possessions") or {}, getattr(session, "magic", None),
                              getattr(session, "saved_stats", None))
    return None if not spell or spell.get("recharging_at_last_save") else spell


def cast(session: Any, ref: str) -> dict[str, Any]:
    """Charm them, and forget what they thought of her: the next look at it tells."""
    out = care.charm(session, ref)
    seen = getattr(session, "dispositions_seen", None)
    if out["outcome"] == "unavailable":
        return out
    if seen:
        seen.pop(str(session.name_of(ref, None)).casefold(), None)
    quest_memory(session).ask_anew.add(ref)  # what they held back, whatever the score
    return out


def cast_or_say_why(session: Any, ref: str) -> dict[str, Any]:
    """The Charm as a step of its own. Five of nine of batch1_knight_042 came back as "unavailable" and no
    more, and it took that for a wrong reference (AI-808)."""
    out = cast(session, ref)
    if out["outcome"] == "unavailable":
        known = care._known_charm((session.cur or {}).get("possessions") or {}, session.magic,
                                  getattr(session, "saved_stats", None))
        out["hint"] = ("They have to stand right before you, calm, with no enemy near. The person is not the "
                       "problem: go up to them first." if known else "You know no Charm that you can cast.")
    return out


def castable(session: Any, ref: str) -> list[str]:
    """The Charms that this person teaches and she has the skill for, the strongest first."""
    world, magic = getattr(session, "world", None), getattr(session, "magic", None)
    rows = ((getattr(world, "providers", None) or {}).get(ref) or {}).get("spells") or ()
    skill = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get("Illusion") or 0
    out = []
    for row in rows if magic else ():
        if row.get("effects") != ["Charm"] or row.get("base_min_skill", 101) > skill:
            continue
        effects = magic.spell(row["name"])
        if len(effects) == 1 and care._charms(effects[0]):
            out.append((effects[0]["magnitude"], row["name"]))
    return [name for _, name in sorted(out, key=lambda r: (-r[0], r[1]))]


def to_learn(session: Any, ref: str | None) -> list[str]:
    """A Charm to buy from this person, for somebody who has none. Some answers wait for it all over the
    game, and the weakest takes no skill at all."""
    book = (session.cur or {}).get("possessions") or {}
    if not ref or book.get("spells_complete") is not True or care._known_charm(book, session.magic):
        return []
    return castable(session, ref)[:1]


def teachers(session: Any) -> str:
    """Who sells a Charm that she can cast, for the plan."""
    found = {}
    for ref in getattr(getattr(session, "world", None), "providers", None) or ():
        for spell in castable(session, ref):
            found.setdefault(spell, set()).add(str(session.name_of(ref, None)))
    return "; ".join(f"{spell} from {' or '.join(sorted(who))}" for spell, who in found.items())
