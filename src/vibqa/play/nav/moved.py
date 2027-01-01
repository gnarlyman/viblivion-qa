"""What moves a wall by calling it by its name, as the scripts of the game have it.

Most gates are told to work by what is linked to them. Some are only made to move: a plate in the floor says
`Wall.playgroup forward`, at once or a while later. The script of the wall hears nothing of it, so its own
variable says "shut" for good, and the one of the plate has to be asked.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import NamedTuple

USED, TROD, ENTERED = "used", "trod", "entered"  # somebody activates it, comes near it, walks into it
TIMESCALE = 30.0  # of the game: hours of its clock for an hour that is played
Lines = Iterable[tuple[str, tuple[str, ...]]]  # each command with the conditions around it

_MOVES = re.compile(r"(\w+)\s*\.\s*playgroup\s+(forward|backward)\b.*")
_NEAR = re.compile(r"getdistance player\s*<\s*(\d+(?:\.\d+)?)")
_SINCE = re.compile(r"getcurrenttime\s*-\s*\w+\s*>=?\s*(\d*\.?\d+)")


class Mover(NamedTuple):
    how: str
    radius: float = 0.0  # so near one has to come
    delay_ms: int = 0
    told_by: str | None = None  # the variable that is 1 once it has done so


def back(*blocks: Lines) -> set[str]:
    """The names that this script also moves back."""
    found = (_MOVES.fullmatch(cmd) for lines in blocks for cmd, _ in lines)
    return {m[1] for m in found if m and m[2] == "backward"}


def movers(used: Lines, always: Lines, entered: Lines) -> dict[str, Mover]:
    """By name, what this script moves forward and what for. `used`, `always`, `entered`: its lines for when
    somebody activates it, for every frame, and for when the player walks into it."""
    rows = [(cmd, _terms(guards), how) for lines, how in ((used, USED), (entered, ENTERED), (always, TROD))
            for cmd, guards in lines]
    notes: dict[str, tuple[str, float]] = {}  # what sets this variable to 1
    for cmd, terms, how in rows:
        if (m := re.fullmatch(r"set (\w+) to 1", cmd)) and (cause := _cause(how, terms, {})):
            notes.setdefault(m[1], cause)
    cleared = {m[1] for cmd, _, how in rows if how == TROD and (m := re.fullmatch(r"set (\w+) to 0", cmd))}
    out: dict[str, Mover] = {}
    for cmd, terms, how in rows:
        m = _MOVES.fullmatch(cmd)
        if not m or m[2] != "forward" or not (cause := _cause(how, terms, notes)):
            continue
        late = next((float(since[1]) for term in terms if (since := _SINCE.fullmatch(term))), 0.0)
        kept = sorted(var for var, other in notes.items() if other == cause and var not in cleared)
        out.setdefault(m[1], Mover(*cause, round(late * 3600 / TIMESCALE * 1000),
                                   kept[0] if len(kept) == 1 else None))
    return out


def _terms(guards: Iterable[str]) -> list[str]:
    return [" ".join(term.strip("() ").split()) for guard in guards for term in guard.split("&&")]


def _cause(how: str, terms: list[str], notes: dict[str, tuple[str, float]]) -> tuple[str, float] | None:
    """What the player has to do for a line with these conditions. Of any other condition nobody knows."""
    if any("||" in term for term in terms):
        return None
    if near := next((m for term in terms if (m := _NEAR.fullmatch(term))), None):
        return TROD, float(near[1])
    for term in terms:
        if (m := re.fullmatch(r"(\w+)\s*==\s*1", term)) and m[1] in notes:
            return notes[m[1]]
    return None if how == TROD else (how, 0.0)
