"""Who and what is kept out of the world by a switch.

A quest brings a whole group of people on, or takes them away, with one marker that they all hang on (the
enable parent of a reference). Their own records say nothing of it, and a save does not either until the
game has looked at them. Knights of the Nine lays a body called Marz in the chapel of Bravil and takes the
living Marz out of the world. After that Urzara looked for the trainer 20 times, at the place of a body that
was gone.

In 30 sessions this called somebody kept out 4,245 times, and none of them was ever seen there.

Doors hang on switches too. The Oblivion Gate of Cheydinhal comes with its quest, and until then a rock lies
in its place. Veyrala never began that quest, and walked round the rock for the gate in three sessions.
"""

from __future__ import annotations

import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E

_PEOPLE = {b"ACHR", b"ACRE"}
_OFF = 0x800  # a reference that is switched off when the game begins


class Switches(NamedTuple):
    above: dict[int, tuple[int, bool]] = {}  # what hangs on which marker, and whether the other way round
    asleep: frozenset[int] = frozenset()  # markers that are off from the start
    doors: frozenset[int] = frozenset()  # load doors that hang on one


NONE = Switches()


def load(master: Path, plugins: E.Plugins = None) -> Switches:
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, _: str) -> Switches:
    links, people, off, doors = {}, [], set(), set()
    for kind, flags, ref, _, _, read in E.placed(paths, {*_PEOPLE, b"REFR"}):
        if flags & E.DELETED:
            continue
        if kind in _PEOPLE:
            people.append(ref)
        elif flags & _OFF:
            off.add(ref)
        if b"XESP" not in (raw := read()):
            continue
        row = dict(E._subrecords(raw))
        if len(link := row.get(b"XESP", b"")) >= 5:
            links[ref] = struct.unpack_from("<I", link)[0], bool(link[4] & 1)
            if b"XTEL" in row:
                doors.add(ref)
    above: dict[int, tuple[int, bool]] = {}
    for ref in (*people, *doors):  # and what they hang on, and what that hangs on
        while ref in links and ref not in above:
            above[ref] = links[ref]
            ref = links[ref][0]
    return Switches(above, frozenset(off.intersection(marker for marker, _ in above.values())),
                    frozenset(doors))


def keeps_out(session: Any, ref: int) -> bool:
    """Whether the switch that this person or door hangs on is off, by the last save or as the game began."""
    known = getattr(session, "switches", None)
    if not isinstance(known, Switches):
        return False
    saved = getattr(session, "saved_journal", None)
    off, there = getattr(saved, "off", None) or (), getattr(saved, "there", None) or ()
    other_way, passed = False, set()
    while (link := known.above.get(ref)) and ref not in passed:
        passed.add(ref)
        ref, turned = link
        other_way ^= turned
        if ref in off or ref in there:
            return (ref in off) != other_way
    return bool(passed) and (ref in known.asleep) != other_way


def doors_out(session: Any) -> frozenset[int]:
    """The load doors that are not there now because of their switch. What the save says of one itself counts
    more."""
    known = getattr(session, "switches", None)
    if not isinstance(known, Switches):
        return frozenset()
    own = getattr(getattr(session, "saved_journal", None), "there", None) or frozenset()
    return frozenset(ref for ref in known.doors - own if keeps_out(session, ref))
