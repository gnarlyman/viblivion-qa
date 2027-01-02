"""A character's moral compass: one of the nine alignments, given at the start and kept for life (AI-553).

The user: "An AI character is initially assigned a moral category and they stick to it. So good will defeat
evil and vice versa. If stealing results in that outcome, it's allowed." Before that every character was told
never to steal, and the Cheydinhal Recommendation lay in Shara's log for good: it goes on only with a soul gem
that belongs to somebody else.

Which side a quest is on is in the game data: it raises the player's fame, or infamy, or either by its end.
Where the game takes no side, as with the Daedric princes, `ASKED_FOR` says what is asked for.
"""

from __future__ import annotations

import random
import re
import struct
from collections import defaultdict
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import levers, quest_guide, quest_spots, welcome
from vibqa.play import protocol as P

LAWS, MORALS = ("lawful", "neutral", "chaotic"), ("good", "neutral", "evil")
KEYS = tuple("true_neutral" if law == moral else f"{law}_{moral}" for moral in MORALS for law in LAWS)
# Every save from before 2026-12-25 was played under "never steal", by someone who helped whoever asked.
BEFORE = "lawful_good"
ANY = "random"
LOCKED_IN = "every way out of here is locked, and nobody opens it for you"

# What a quest serves. MURDER: it goes on only when somebody dies who has done no wrong.
GOOD, EVIL, EITHER, THIEVES, MURDER = "good", "evil", "either", "thieves", "murder"
# Quests that change neither fame nor infamy, or fame for whatever is asked, by what is asked.
ASKED_FOR = {
    "DAAzura": GOOD,  # to release five who are vampires against their will
    "DAMalacath": GOOD,  # to free slaves
    "DAMeridia": GOOD,  # to clear a cave of necromancers
    "DABoethia": EITHER, "DAClavicusVile": EITHER, "DAHircine": EITHER, "DANocturnal": EITHER,
    "DAPeryite": EITHER, "DASanguine": EITHER, "DAVaermina": EITHER,
    "DAHermaeusMora": EVIL,  # the souls of ten people
    "DAMolagBal": EVIL,  # to turn a man of peace into a killer
    "DASheogorath": EVIL,  # to bring a plague on a village
    "DAMephala": MURDER, "DANamira": MURDER,
    "SE36": MURDER, "SE46": MURDER,
}
_WITNESS = 1500.0  # units
_SEEN = 3  # what the sneak eye of the game shows while somebody sees her. Less is no witness (AI-829)
_BROTHERHOOD = "0002F872"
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
        if side == MURDER and self.moral != "evil":
            return "It is murder, and you do no murder. Leave this quest in the log."
        if side == EVIL and (self.moral == "good" or self.moral == "neutral" and self.law == "lawful"):
            return "It serves evil, and you do not. Leave this quest in the log."
        if side == THIEVES and self.law == "lawful":
            return "It is work for the Thieves Guild, and you keep to the law. Leave this quest in the log."
        return None

    def prefers(self, side: str | None) -> int:
        """The place of a quest of this side among the others: the smaller, the sooner."""
        side, own = EVIL if side == MURDER else side, {"good": GOOD, "evil": EVIL}.get(self.moral)
        return 0 if own is None or side == own else 2 if side in (GOOD, EVIL) else 1

    def may_steal_for(self, side: str | None, other_way: bool) -> bool:
        """Whether a quest is worth a theft: any that she would take on. To the lawful only when no other way
        is left, and so to the good for a quest that serves nobody. What she has begun she can finish: one of
        no side let the good in, and then asked for a thing that they would not take."""
        careful = self.law == "lawful" or self.moral == "good" and side is None
        return self.refuses(side) is None and not (careful and other_way)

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


def _name_made(script: str) -> set[str]:
    return {match[1] for line in quest_spots._lines(script) for match in _FAME.finditer(line)}


def side(editor_id: str, scripts: list[str], clean_end: bool = False) -> str | None:
    """By its guild, by what it asks for, or by the name it makes for the player. The Dark Brotherhood's first
    ten contracts are murders and change neither fame nor infamy. `clean_end`: it can be brought to an end
    without a bad name, so the infamy is for whoever fails it."""
    if editor_id.startswith("Dark"):
        return MURDER
    if editor_id.startswith("TG"):
        return THIEVES
    if editor_id in ASKED_FOR or editor_id.startswith("DA"):
        return ASKED_FOR.get(editor_id)
    kinds = set().union(*map(_name_made, scripts))
    if not kinds:
        return None
    return GOOD if kinds == {"fame"} else EVIL if kinds == {"infamy"} and not clean_end else EITHER


def _answers(paths: E.Files) -> dict[int, list[str]]:
    """What the lines of dialogue do that make her a name, by the quest they belong to. Mazoga's is one."""
    out = defaultdict(list)
    for kind, _, _, record in E.talk(paths):
        if kind == b"INFO" and b"modpc" in record.lower():
            row = dict(E._subrecords(record))
            if len(row.get(b"QSTI", b"")) == 4:
                out[struct.unpack("<I", row[b"QSTI"])[0]].append(E._zstr(row.get(b"SCTX", b"")))
    return out


def _clean_end(rows: list[tuple[bytes, bytes]]) -> bool:
    """Whether a stage that completes the quest gives no infamy."""
    over, ends = False, []
    for kind, data in rows:
        if kind == b"QSDT":
            if over := bool(data[:1] and data[0] & 1):
                ends.append(set())
        elif kind == b"SCTX" and over:
            ends[-1] |= _name_made(E._zstr(data))
    return any("infamy" not in end for end in ends)


@lru_cache(maxsize=2)
def _load(paths: E.Files, signature: str) -> dict[int, str]:
    out, said = {}, _answers(paths)
    for _, form, record in E.records(paths, {b"QUST"}):
        rows = list(E._subrecords(record))
        names = dict(rows)
        if names.get(b"FULL") and (serves := side(E._zstr(names.get(b"EDID", b"")), [
                *(E._zstr(data) for kind, data in rows if kind == b"SCTX"), *said.get(form, ())],
                _clean_end(rows))):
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


# --- What the law forbids ---

def watcher(session: Any, but: str | None = None) -> str | None:
    """Somebody near who would see a crime: their name, or "somebody". While she crouches the game says it
    with its sneak eye. In a city street the Watch is never far, and seldom looks."""
    from vibqa.play.combat.memory import combat_memory

    body = session.cur.get("body") or {}
    if body.get("sneaking") == 1 and body.get("detected") in range(_SEEN):
        return None
    with_her = combat_memory(session).companions.known
    seen = next((r for r in P.nearby_raw(session.cur) if r["type"] == "NPC_" and not r["dead"]
                 and r["dist"] <= _WITNESS and r["ref"] != but and P.parse_hex_id(r["ref"]) not in with_her),
                None)
    return (session.name_of(seen["ref"], seen["base"]) or "somebody") if seen else None


def in_sight(session: Any, lock: str | None) -> str | None:
    """Why she may open this door or chest against the law even while somebody looks on, or None."""
    if welcome.lets_out(session, lock):
        return welcome.WHY
    return "your quest wants you caught at it" if (
        quest_guide.to_be_caught(session, lock) and watcher(session)) else None


def unwatched(session: Any, lock: str | None) -> bool:
    """Whether a quest wants her caught at this lock, and nobody looks on. Elara opened all five cells
    in the dungeon of Bruma for that, one on a walk past it, and no lock was left to be arrested for."""
    return quest_guide.to_be_caught(session, lock) and not watcher(session)


def no_other_way(session: Any, door: str | None) -> bool:
    """Whether she may open this door, and whatever it costs in picks: she has no better use for them."""
    return in_sight(session, door) is not None or levers.only_by_force(session, door)


def may_enter_or_pick(session: Any, door: str | None) -> str | None:
    """Why she may open this door against the law, or None. For gain, to get out of where she is locked in, or
    for a quest that is worth a theft to her and goes on behind it. Whether somebody looks on is another
    question: see `watcher`."""
    if door is None:
        return None
    if why := in_sight(session, door):
        return why
    if unwatched(session, door):
        return None
    if of(session).for_gain:
        return "you take what is of use to you"
    if levers.only_by_force(session, door):
        return LOCKED_IN
    return f'"{title}" goes on behind it' if (title := _behind(session, door)) else None


def _behind(session: Any, door: str) -> str | None:
    """The quest that goes on behind this door, in the first room or a further one, and is worth a crime to
    her. The house of Agarmir is only the way to its cellar. Malacath wants two cages of ogres opened: there
    the quest points at the door itself (AI-1197)."""
    from vibqa.play import quest_things, quest_uses

    title = quest_spots.aimed_at(session).get(P.parse_hex_id(door))
    if title and of(session).may_steal_for(quest_side(session, title), other_way=False):
        return title
    if title := quest_things.under(session, door):
        return title
    world = getattr(session, "world", None)
    if not hasattr(world, "leads_into"):
        return None
    for _, title, _ in quest_spots.open_stages(session):
        # Only while a quest asks for a thing is it known whether there is another way: one without the thing.
        # That of Agarmir asks for a shovel at its end, and kept the lawful out of his house till then.
        worth = quest_things.steals(session, title) if quest_things.waiting(session, title) else of(
            session).may_steal_for(quest_side(session, title), other_way=False)
        if worth and any(world.leads_into(door, row.get("cell")) for row in (
                *quest_spots.rows(session, title), *quest_spots.rows(session, title, quest_spots.aiming),
                *quest_uses.rows(session, title), *quest_things.rows(session, title))):
            return title
    return None


def may_attack_person(session: Any, target: str | None) -> str | None:
    """Why she may attack this one, who means her no harm, or None. Only the evil do. Either a quest of hers
    is about them as it stands, or the Dark Brotherhood has yet to hear of her, and nobody looks on."""
    if target is None or of(session).moral != "evil":
        return None
    row = next((r for r in P.nearby_raw(session.cur) if r["ref"] == target), None)
    if row is None or row["type"] != "NPC_" or row["dead"]:
        return None
    if title := quest_spots.aimed_at(session).get(P.parse_hex_id(target)):
        return f'"{title}" is about them'
    return None if _known_to_the_brotherhood(session) or watcher(session, target) else (
        "a murder that nobody sees brings the Dark Brotherhood to your bed")


def _known_to_the_brotherhood(session: Any) -> bool:
    from vibqa.play import quest_log

    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks") or {}
    contracts = {form for form, serves in (getattr(session, "quest_sides", None) or {}).items()
                 if serves == MURDER}
    return _BROTHERHOOD in ranks or not contracts.isdisjoint(quest_log.stages_now(session))
