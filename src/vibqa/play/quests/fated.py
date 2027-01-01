"""Those whom one hit with a certain thing kills, because their own script says so.

Adamus Phillida dies of the arrow Rose of Sithis, while he wears no armor. Veyrala had it on the bow, he swam
before her without his armor, and she was told that he was too strong for her.
"""

from __future__ import annotations

import re
import struct
from collections.abc import Iterator
from functools import lru_cache
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play import quest_spots

_HIT = re.compile(r"begin\s+onhitwith\s+\"?(\w+)")
_KILL = re.compile(r"(?:\w+\s*\.\s*)?kill\s*$")
_BARE = re.compile(r"(?:\w+\s*\.\s*)?getarmorrating\s*==\s*0")
_QUEST = re.compile(r"(?:setstage|getstage)\s+\"?(\w+)|\b(\w+)\s*\.\s*\w+")
UNDRESSED = 0x100000  # flag of a daily package: whoever follows it takes the armor off
SHORTEST = 1  # hours that a package without a duration is taken to last


class Fate(NamedTuple):
    who: str
    form: str
    name: str  # of the thing
    arrow: bool
    bare: bool  # only while they wear no armor
    hours: tuple[tuple[int, int], ...]  # (from, how long) they go without it on a day
    quest: int


def read(script: str) -> tuple[str, bool] | None:
    """(the thing, whether only without armor) that kills the owner of this script with one hit."""
    thing, block = "", []
    for line in quest_spots._lines(script):
        if line.startswith("begin"):
            thing, block = (match[1] if (match := _HIT.match(line)) else ""), []
        elif re.match(r"end\b", line):
            for stack, said in quest_spots._under("\n".join(block)) if thing else ():
                if _KILL.fullmatch(said):
                    return thing, any(_BARE.search(part) for part in stack)
            thing = ""
        else:
            block.append(line)
    return None


def _named(script: str) -> Iterator[str]:
    for line in quest_spots._lines(script):
        for match in _QUEST.finditer(line):
            yield match[1] or match[2]


def _joined(hours: list[tuple[int, int]]) -> tuple[tuple[int, int], ...]:
    """These spells of the day, with those that follow on each other as one."""
    bare = {(start + n) % 24 for start, lasts in hours for n in range(max(SHORTEST, lasts))}
    if len(bare) == 24:
        return ((0, 24),)
    return tuple((h, next(n for n in range(1, 25) if (h + n) % 24 not in bare))
                 for h in sorted(bare) if (h - 1) % 24 not in bare)


_KINDS = {b"SCPT", b"NPC_", b"CREA", b"WEAP", b"AMMO", b"QUST", b"PACK"}


@lru_cache(maxsize=2)
def load(paths: E.Files, signature: str) -> dict[str, Fate]:
    """By the base of the one it kills."""
    scripts, people, things, quests, bare = {}, {}, {}, {}, {}
    for tag, form, record in E.records(paths, _KINDS):
        rows = list(E._subrecords(record))
        row = dict(rows)
        name = E._zstr(row.get(b"EDID", b"")).lower()
        if tag == b"SCPT":
            if found := read(text := E._zstr(row.get(b"SCTX", b""))):
                scripts[form] = *found, text
        elif tag == b"QUST":
            quests[name] = form
        elif tag == b"PACK":
            flags, when = row.get(b"PKDT", b""), row.get(b"PSDT", b"")
            if len(flags) >= 4 and len(when) == 8 and struct.unpack_from("<I", flags)[0] & UNDRESSED:
                _, _, _, start, lasts = struct.unpack("<bbBbi", when)
                if 0 <= start < 24:
                    bare[form] = start, min(24, lasts)
        elif tag in (b"WEAP", b"AMMO"):
            things[name] = P.fmt_id(form), E._zstr(row.get(b"FULL", b"")).strip(), tag == b"AMMO"
        elif len(row.get(b"SCRI", b"")) == 4:
            people[form] = (E._zstr(row.get(b"FULL", b"")).strip(), struct.unpack("<I", row[b"SCRI"])[0],
                            [struct.unpack("<I", data)[0] for key, data in rows if key == b"PKID"])
    out = {}
    for base, (who, script, packages) in people.items():
        thing, only_bare, text = scripts.get(script, ("", False, ""))
        quest = next((quests[name] for name in _named(text) if name in quests), None)
        if thing in things and quest:
            out[P.fmt_id(base)] = Fate(who, *things[thing], only_bare, _joined(
                [bare[form] for form in packages if form in bare]) if only_bare else (), quest)
    return out


def dressed(fate: Fate, hour: Any) -> bool:
    """Whether the armor is known to be on at this hour."""
    return bool(fate.bare and fate.hours and isinstance(hour, (int, float))) and not any(
        (hour - start) % 24 < lasts for start, lasts in fate.hours)


def told(fate: Fate) -> str:
    """The rule in words."""
    when = " and ".join(f"from {start:02d}:00 to {(start + lasts) % 24:02d}:00"
                        for start, lasts in fate.hours)
    return f"One hit with {fate.name} kills {fate.who}" + (
        ", but only while they wear no armor" + (f": {when}" if when else "") if fate.bare else "") + "."
