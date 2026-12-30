"""A character's moral compass: one of the nine alignments, given at the start and kept for life (AI-553).

The user: "An AI character is initially assigned a moral category and they stick to it. So good will defeat
evil and vice versa. If stealing results in that outcome, it's allowed." Before that every character was told
never to steal, and the Cheydinhal Recommendation lay in Shara's log for good: it goes on only with a soul gem
that belongs to somebody else.

Which side a quest is on is in the game data: it raises the player's fame, or infamy, or either by its end.
"""

from __future__ import annotations

import random
import re
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import quest_spots

LAWS, MORALS = ("lawful", "neutral", "chaotic"), ("good", "neutral", "evil")
KEYS = tuple("true_neutral" if law == moral else f"{law}_{moral}" for moral in MORALS for law in LAWS)
# Every save from before 2026-12-25 was played under "never steal", by someone who helped whoever asked.
BEFORE = "lawful_good"
ANY = "random"

GOOD, EVIL, EITHER, THIEVES = "good", "evil", "either", "thieves"  # what a quest serves
_FAME = re.compile(r"\bmodpc(fame|infamy)\s+(\d+)")
_OLD_RULE = re.compile(r"\s*\b(?:Never steal|No theft)\.|, theft(?= or )|(?<=\bnot )steal, ", re.IGNORECASE)

_SHUT_IN = ("Where a quest has shut you in and every way on does harm, take the one in which nobody dies "
            "and go on. The same goes for a step of which the quest guide says that there is no other way: "
            "look for a kinder one first, then take it.")
# Elara would drive nobody mad, and looked for a way out of a sealed room for good.
_MORAL = {
    "good": "You are on the side of good. Help people, protect the weak, and bring evil down: necromancers, "
            "Daedra, the Mythic Dawn, bandits, murderers and whoever protects them. Never harm the innocent. "
            f"Refuse work that serves evil. {_SHUT_IN}",
    "neutral": "You take no side between good and evil. Take the work that suits you, whoever gives it, and "
               "see that neither side gets too strong. Never kill an innocent person. " + _SHUT_IN,
    "evil": "You are on the side of evil. Your own power and profit come first. Seek the work that others "
            "shrink from, that of the Dark Brotherhood too, and bring down the good who stand in your way. "
            "Do a good deed only for what it brings you.",
}
_LAW = {
    "lawful": "You keep your word and the rules of your guilds.",
    "neutral": "Rules are a means to you, not an end.",
    "chaotic": "You follow your own will, not the law.",
}


class Alignment(NamedTuple):
    law: str
    moral: str

    @property
    def key(self) -> str:
        return "true_neutral" if self.law == self.moral else f"{self.law}_{self.moral}"

    @property
    def name(self) -> str:
        return self.key.replace("_", " ").title()

    @property
    def for_gain(self) -> bool:
        """Steals for herself too, not only for a quest."""
        return self.law != "lawful" and self.moral == "evil"

    def refuses(self, side: str | None) -> str | None:
        """Why a quest of this side is not for her, or None."""
        if side == EVIL and self.moral != "evil":
            return "It serves evil, and you do not. Leave this quest in the log."
        if side == THIEVES and self.law == "lawful":
            return "It is work for the Thieves Guild, and you keep to the law. Leave this quest in the log."
        return None

    def prefers(self, side: str | None) -> int:
        """The place of a quest of this side among the others: the smaller, the sooner."""
        own = {"good": GOOD, "evil": EVIL}.get(self.moral)
        return 0 if own is None or side == own else 2 if side in (GOOD, EVIL) else 1

    def may_steal_for(self, side: str | None, other_way: bool) -> bool:
        """Whether a quest is worth a theft: to the good one that serves good, and to the lawful only when no
        other way is left."""
        return self.refuses(side) is None and (self.moral != "good" or side in (GOOD, EITHER)) and not (
            self.law == "lawful" and other_way)

    def theft(self) -> str:
        if self.for_gain:
            return "Steal what is of use to you."
        if self.law == "lawful":
            return "Stealing is your last resort, when a quest of your side cannot go on without it."
        return "Steal when it serves your side in a quest, never for mere gain."

    def creed(self) -> str:
        """For the one who plans and plays her."""
        return (f"Moral compass: {self.name}, for life. {_MORAL[self.moral]} {_LAW[self.law]} "
                f"{self.theft()} Steal only while nobody sees you.")


def parse(text: str) -> Alignment:
    """`Chaotic Good`, `chaotic_good`, `neutral` or `random`."""
    words = re.sub(r"[\s_-]+", " ", str(text)).strip().casefold()
    if words == ANY:
        return parse(random.choice(KEYS))  # noqa: S311 - who somebody is, not a secret
    if words in ("neutral", "true neutral", "neutral neutral"):
        return Alignment("neutral", "neutral")
    law, _, moral = words.partition(" ")
    if law not in LAWS or moral not in MORALS:
        raise ValueError(f"unknown alignment {text!r}: one of {', '.join(KEYS)} or {ANY}")
    return Alignment(law, moral)


def given(asked: str, saved: str, usual: str = BEFORE) -> Alignment:
    """Hers for this session: what her save says, else what was asked for, else the usual."""
    if not saved:
        return parse(asked or usual)
    hers = parse(saved)
    if asked and (asked.strip().casefold() == ANY or parse(asked) != hers):
        raise ValueError(f"this character is {hers.name} and stays so: an alignment is for life")
    return hers


def of(session: Any) -> Alignment:
    return getattr(session, "alignment", None) or parse(BEFORE)


def without_old_rule(text: str) -> str:
    """The words of a goal or a character from before, without the ban on theft that her compass replaces."""
    return _OLD_RULE.sub("", text)


# --- What a quest serves ---

def load(master: Path, plugins: E.Plugins = None) -> dict[int, str]:
    return _load(*E.active(master, plugins))


def side(editor_id: str, scripts: list[str]) -> str | None:
    """By its guild, else by the name it makes for the player. The Dark Brotherhood's first ten contracts are
    murders and change neither fame nor infamy. The Daedric princes give fame for whatever they ask, so what
    one asks for is hers to judge."""
    if editor_id.startswith("Dark"):
        return EVIL
    if editor_id.startswith("TG"):
        return THIEVES
    lines = (line for text in scripts for line in quest_spots._lines(text))
    kinds = {match[1] for line in lines for match in _FAME.finditer(line)}
    if editor_id.startswith("DA") or not kinds:
        return None
    return EITHER if len(kinds) == 2 else GOOD if "fame" in kinds else EVIL


@lru_cache(maxsize=2)
def _load(paths: E.Files, signature: str) -> dict[int, str]:
    out = {}
    for _, form, record in E.records(paths, {b"QUST"}):
        rows = list(E._subrecords(record))
        names = dict(rows)
        if names.get(b"FULL") and (serves := side(E._zstr(names.get(b"EDID", b"")), [
                E._zstr(data) for kind, data in rows if kind == b"SCTX"])):
            out[form] = serves
    return out


def quest_side(session: Any, title: str) -> str | None:
    """What the quest of this title serves, begun or not."""
    known, master = getattr(session, "quest_sides", None), getattr(session, "quest_catalog", None)
    if not isinstance(known, dict) or not isinstance(master, dict):
        return None
    name = " ".join(title.casefold().split())
    return next((known[form] for form, quest in master.items()
                 if form in known and quest.title.casefold() == name), None)


def refuses(session: Any, title: str) -> str | None:
    return of(session).refuses(quest_side(session, title))
