"""Where somebody has to stand to say what takes a quest on, from the conditions of the lines of dialogue.

Savlian Matius says that the gates of Castle Kvatch are locked, and whom to ask for the key, only within 200
units of a mark before them. Mograsha came later than he did, walked past him to the gate, and by the time
she spoke to him a fight had drawn him away. Whatever she asked, "We've got to make it to the castle!" was all
he had to say."""

from __future__ import annotations

import re
import struct
from collections.abc import Iterable
from typing import NamedTuple

from vibqa.play import esm_names as E

_GET_DISTANCE, _GET_STAGE, _GET_IS_ID = 1, 58, 72
_PLAYER = 0x14
_IS = ("==", "!=", ">", ">=", "<", "<=")
_HERS = 0x2  # the condition is about the player, not about who speaks
_EITHER, _GLOBAL = 0x1, 0x4
_SETS = re.compile(r"\bsetstage\s+\"?(\w+)\"?[\s,]+(\d+)", re.I)


class Line(NamedTuple):
    speaker: int | None  # the form, None when more is asked than who it is
    quest: int
    place: int  # what they have to stand near
    radius: float
    asks: tuple[tuple[str, int], ...]  # conditions on the stage of the quest, as (operator, stage)
    leads: tuple[int, ...]  # topics she can go on with after it
    sets: tuple[tuple[str, int], ...]  # (quest, stage)


def _line(fields: list[tuple[bytes, bytes]]) -> Line:
    speaker, stages, places, plain = None, [], [], True
    for tag, raw in fields:
        if tag not in (b"CTDA", b"CTDT") or len(raw) < 16:
            continue
        flags, limit, function, about = struct.unpack_from("<B3xfII", raw)
        op = _IS[flags >> 5] if flags >> 5 < len(_IS) else ""
        if flags & (_EITHER | _GLOBAL):
            plain = False
        elif function == _GET_IS_ID and op == "==" and limit == 1 and speaker is None:
            speaker = about
        elif function == _GET_STAGE and op:
            stages.append((about, op, int(limit)))
        elif function == _GET_DISTANCE and op in ("<", "<=") and not flags & _HERS and (
                about not in (0, _PLAYER)):
            places.append((about, limit))
        else:
            plain = False
    one = plain and len(places) == 1 and len({quest for quest, *_ in stages}) == 1
    return Line(speaker, stages[0][0] if one else 0, *(places[0] if one else (0, 0.0)),
                tuple((op, n) for _, op, n in stages) if one else (),
                tuple(struct.unpack_from("<I", raw)[0] for tag, raw in fields
                      if tag in (b"TCLT", b"NAME") and len(raw) >= 4),
                tuple((name.lower(), int(n)) for tag, raw in fields if tag == b"SCTX"
                      for name, n in _SETS.findall(E._zstr(raw))))


def _ahead(line: Line, name: str, said: dict[int, list[Line]]) -> int | None:
    """The next stage of the quest that this line, or what the same person says after it, sets."""
    least = max(n + (op == ">") for op, n in line.asks)
    seen, todo, found = set(), list(line.leads), [n for quest, n in line.sets if quest == name]
    while todo:
        if (topic := todo.pop()) in seen:
            continue
        seen.add(topic)
        for after in said.get(topic, ()):
            if after.speaker == line.speaker:
                found += [n for quest, n in after.sets if quest == name]
                todo += after.leads
    return min((n for n in found if n > least), default=None)


def spots(talk: Iterable[tuple[bytes, int, int, bytes]], names: dict[int, str]
          ) -> dict[int, list[tuple[int, float, int, tuple[tuple[str, int], ...], int]]]:
    """{quest: [(place, radius, stage it leads to, conditions on the stage, who speaks), ...]}. Only where all
    that a line asks for is known: at another hour, or to a stranger, nobody may be there or say a word."""
    said: dict[int, list[Line]] = {}
    for kind, _, topic, record in talk:
        if kind == b"INFO":
            said.setdefault(topic, []).append(_line(list(E._subrecords(record))))
    out: dict[int, list[tuple[int, float, int, tuple[tuple[str, int], ...], int]]] = {}
    for rows in said.values():
        for line in rows:
            if line.place and line.speaker is not None and line.quest in names and (
                    stage := _ahead(line, names[line.quest], said)) is not None:
                row = line.place, line.radius, stage, line.asks, line.speaker
                if row not in out.setdefault(line.quest, []):
                    out[line.quest].append(row)
    return out
