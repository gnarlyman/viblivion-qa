"""Things that a quest wants struck by spells, and whether she has the spells for it.

The pillar of Vahtacen opens to four, one after the other, and the rock on Cloud Top to one of shock. Which
they are stands in the script of the thing. Brienne had read all four tablets, had fire and frost with her,
and left the other two in a chest beside the pillar: nothing told her what they were for, and there was no
way to cast at a thing."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any, NamedTuple

from vibqa.play import protocol as P
from vibqa.play import quest_spots

NAMELESS = "thing that waits for spells"
EFFECTS = {"FIDG": "Fire Damage", "FRDG": "Frost Damage", "SHDG": "Shock Damage", "DGSP": "Damage Magicka",
           "FOSP": "Fortify Magicka", "RESP": "Restore Magicka", "DGHE": "Damage Health",
           "REHE": "Restore Health", "STRP": "Soul Trap"}
_HIT = re.compile(r"begin\s+onmagiceffecthit\s+(\w{4})\b")
_SETS = re.compile(r"set\s+(\w+)\s+to\s+(\d+)\s*$")
_STAGE = re.compile(r"setstage\s+\"?(\w+)\"?[\s,]+(\d+)")
_AT = re.compile(r"(\w+)\s*==\s*(\d+)")
_NOT = re.compile(r"\w+\s*!=\s*-?\d+")
_NEAR = re.compile(r"player\s*\.\s*getdistance\s+\w+\s*<=?\s*\d+")
_HAS = re.compile(r"player\s*\.\s*getitemcount\s+\"?(\w+)\"?\s*(==|>=|>)\s*(\d+)")


class Waits(NamedTuple):
    quest: str
    stage: int  # the stage that it sets
    asks: tuple[tuple[str, int], ...]  # conditions on the stage before that, as (operator, stage)
    blows: tuple[str, ...]  # the effects that have to strike it, in this order
    needs: tuple[tuple[str, int], ...]  # what has to be in her pack then


class Scroll(NamedTuple):
    """One that lies in a chest in the same place as the thing."""
    form: str
    chest: str
    holder: str
    pos: tuple[float, float, float]
    cell: int


class Spell(NamedTuple):
    form: str
    name: str
    scroll: bool
    touch: bool


def _blocks(script: str) -> Iterator[tuple[str, str]]:
    """(effect, lines) of each part that runs when a spell with that effect strikes it."""
    code, block = "", []
    for line in quest_spots._lines(script):
        if line.startswith("begin"):
            code, block = (match[1].upper() if (match := _HIT.match(line)) else ""), []
        elif re.match(r"end\b", line):
            if code in EFFECTS:
                yield code, "\n".join(block)
            code = ""
        else:
            block.append(line)


def _step(stack: list[str], own: str) -> tuple[int, dict[str, set]] | None:
    """(what its own count has to be, the other conditions) of a line that counts on. None when it needs
    something that she cannot bring about by casting."""
    at, more = 0, {"asks": set(), "needs": set()}
    for part in " && ".join(stack).split("&&"):
        part = part.strip().strip("()").strip()
        if (match := _AT.fullmatch(part)) and match[1] == own:
            at = int(match[2])
        elif match := quest_spots._STAGE.fullmatch(part):
            more["asks"].add((match[1], match[2], int(match[3])))
        elif (match := quest_spots._DONE.fullmatch(part)) and int(match[3]):
            more["asks"].add((match[1], ">=", int(match[2])))
        elif match := _HAS.fullmatch(part):
            more["needs"].add((match[1], int(match[3]) + (match[2] == ">")))
        elif part and not _NOT.fullmatch(part) and not _NEAR.fullmatch(part):
            return None
    return at, more


def read(script: str) -> Waits | None:
    """What this thing waits for, or None when no quest goes on with it."""
    sets = {(match[1], int(match[2])) for line in quest_spots._lines(script) if (match := _STAGE.match(line))}
    if len(sets) != 1:
        return None
    (quest, stage), order, asks, needs = next(iter(sets)), {}, set(), set()
    for code, block in _blocks(script):
        for stack, line in quest_spots._under(block):
            if not (match := _SETS.match(line)) or not (step := _step(stack, match[1])):
                continue
            at, more = step
            if int(match[2]) <= at or at in order or any(name != quest for name, _, _ in more["asks"]):
                continue
            order[at] = code
            asks |= {(op, n) for _, op, n in more["asks"]}
            needs |= more["needs"]
    if not order:
        return None
    return Waits(quest, stage, tuple(sorted(asks)), tuple(order[at] for at in sorted(order)),
                 tuple(sorted(needs)))


def said(blows: tuple[str, ...]) -> str:
    return ", then ".join(EFFECTS[code] for code in blows)


# --- What she has for it ---

def _does(session: Any, form: str) -> dict[str, Any] | None:
    """The one effect of this spell or scroll, if it can strike a thing and harms nothing beside it."""
    known = getattr(getattr(session, "magic", None), "describe", lambda _: {})(form) or {}
    effects = known.get("effects") or ()
    if known.get("kind") not in ("spell", "scroll") or len(effects) != 1 or (
            effects[0].get("area") and effects[0].get("hostile") is not False):
        return None
    return {**effects[0], "name": known["name"], "scroll": known["kind"] == "scroll"} if (
        effects[0].get("range") in ("touch", "target")) else None


def _masters(session: Any, form: str, code: str) -> bool:
    """Whether her rank in its school is enough for this spell."""
    training = getattr(session, "training", None)
    least = (getattr(training, "spell_min_skill", None) or {}).get(form, 0)
    school = (getattr(training, "schools", None) or {}).get(code)
    rank = ((getattr(session, "saved_stats", None) or {}).get("skills") or {}).get(school)
    return not least or isinstance(rank, (int, float)) and rank >= least


def spells(session: Any, code: str, *, ashore: bool = False) -> list[tuple[float, Spell]]:
    """(strength, what) she can strike with this effect: her own spells before scrolls, the weakest first.
    Whoever swims cannot cast at a distance (`Actor::CheckCast`). `ashore`: what she could if she stood."""
    swims = not ashore and (
        (getattr(session, "cur", None) or {}).get("body") or {}).get("swimming") == 1
    book = (getattr(session, "cur", None) or {}).get("possessions") or {}
    found = []
    for row in (*(book.get("spells") or ()), *(book.get("items") or ())):
        form = P.fmt_id(P.parse_hex_id(row.get("id")))
        does = _does(session, form) if form and row.get("count", 1) else None
        if not does or does.get("code") != code or swims and does["range"] == "target":
            continue
        if does["scroll"] or _masters(session, form, code):
            found.append((does["scroll"], does.get("magnitude") or 0,
                          Spell(form, does["name"], does["scroll"], does["range"] == "touch")))
    return [(strength, it) for _, strength, it in sorted(found, key=lambda row: row[:2])]


def spell(session: Any, code: str) -> Spell | None:
    return next((it for _, it in spells(session, code)), None)


def lacking(session: Any, blows: tuple[str, ...]) -> tuple[str, ...]:
    return tuple(code for code in dict.fromkeys(blows) if spell(session, code) is None)


def beside(session: Any, blows: tuple[str, ...], cell: int, scrolls: tuple[Scroll, ...]
           ) -> list[tuple[str, Scroll]]:
    """(name, where) of the scrolls in chests of that place with an effect that she lacks."""
    codes = lacking(session, blows)
    return [(does["name"], row) for row in (scrolls if codes else ()) if row.cell == cell
            and (does := _does(session, row.form)) and does["scroll"] and does.get("code") in codes]
