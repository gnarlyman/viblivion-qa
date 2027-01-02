"""Whether her last visits to a place changed anything for the quest she went there for.

Each new plan knew nothing of the visits that the plans before it had led to. Urzara went into the same
cave eight times for one line of the journal, and Elara called on Sir Ralvas fifteen times. Six characters
spent 91 hours indoors, ten of them on the third or a later such visit. One in thirty of those had news.

Some quests lead to no one place. Veyra looked for a creature to bring to somebody, all over the land and for
1,500 decisions, and each plan began anew. So her decisions are counted too. Of 412 steps of quests that went
on, 96 in a hundred did so within 240 decisions, and quests that did not took more than half of all decisions.
Only what the quest itself is about ends its count. A find for another quest, a rank in another guild and each
load of a save did so once, and Urzara worked at one line of the journal for 1,600 decisions.

The book is kept with the save. It holds, for each quest and as long as its journal says the same, the
hours of the visits to each room that brought nothing. A room she has not been in is always worth a visit.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, MutableMapping, Sequence
from dataclasses import dataclass, field
from typing import Any

TWICE = 2  # visits without a result, after which she leaves a place alone
REST, LONGEST = 24.0, 720.0  # game hours: the first rest, and what it grows to when nothing comes of it again
KEEPS = 3.0  # hours of the day within which somebody is where they were
DAYLONG = 5  # visits after which it is not the hour that is wrong
ENOUGH, MORE = 160, 50  # decisions for a quest that does not move until she leaves it alone, and after a rest
SEARCH = 320  # decisions for it in all, up to which a room that is new to her begins the count anew


@dataclass(frozen=True, slots=True)
class Now:
    """What a decision shows of her whereabouts and her quest."""

    cell: str
    indoors: bool
    hour: float  # since the game began
    quest: str | None = None  # the one she is on
    journal: Mapping[str, str] = field(default_factory=dict)  # title to its latest entry
    news: bool = False  # a quest went on since the last decision
    moved: str | None = None  # the quest that went on last
    bound: bool = False  # there is nothing else that she could do here
    served: bool = False  # she just traded, or put something by
    wanted: Callable[[], Mapping[str, int]] = dict  # what she still has to get, by name
    held: Callable[[], Mapping[str, int]] = dict  # what she carries
    progress: Any = None  # of this quest, as far as it can be counted: ranks, and what is still to get
    untried: bool = False  # untried doors remain inside the current site
    opened: Sequence[str] = ()  # the gates in this place that stand open


def _plain(progress: Any) -> Any:
    """As it comes back from the save, where a tuple is a list."""
    return [_plain(part) for part in progress] if isinstance(progress, (list, tuple)) else progress


class Visits:
    def __init__(self, book: MutableMapping[str, Any], same_space: Callable[[str, str], bool]) -> None:
        self.book, self.same_space = book, same_space

    @property
    def _vain(self) -> dict[str, dict[str, Any]]:
        return self.book.setdefault("vain", {})

    def observe(self, now: Now) -> None:
        """Called with every decision. A visit begins as she goes in, and is judged as she comes out."""
        new_room = bool(now.indoors and now.cell not in self.book.get("rooms", ()))
        self._count(now, new_room=self._first_opened(now) or new_room)
        visit = self.book.get("visit")
        for title in [t for t, row in self._vain.items() if now.journal.get(t) != row["entry"]]:
            del self._vain[title]
        if visit is not None:
            visit["result"] = visit["result"] or now.news or now.served
        if not now.indoors:
            if visit is not None:
                del self.book["visit"]
                self._judge(visit, now)
            self.book["outside"] = now.cell
            return
        if visit is None:
            held = now.held()
            visit = self.book["visit"] = {
                "from": self.book.get("outside"), "cells": [], "quests": {}, "result": False,
                "wanted": {name: held.get(name, 0) for name in now.wanted()}}
        if now.cell not in visit["cells"]:
            visit["cells"].append(now.cell)
            rooms = self.book.setdefault("rooms", [])
            if now.cell not in rooms:
                rooms.append(now.cell)
                visit["result"] = True
        if now.quest in now.journal:
            visit["quests"].setdefault(now.quest, now.journal[now.quest])

    def _first_opened(self, now: Now) -> bool:
        """Whether a gate stands open that never did before: what lies behind it is as good as a new room.
        Mograsha opened the last block before a crown, and was sent away from it with the next decision.
        One that is opened again does not count, or levers that work in turns would go on forever."""
        known = self.book.get("opened")
        fresh = [ref for ref in now.opened if ref not in (known or ())]
        self.book["opened"] = [*(known or ()), *fresh]
        return bool(fresh) and known is not None

    def _count(self, now: Now, *, new_room: bool = False) -> None:
        spent = self.book.setdefault("spent", {})
        progress = _plain(now.progress)
        for title in [
            t for t, row in spent.items()
            if now.journal.get(t) != row["entry"]
            or (now.news and t.casefold() == (now.moved or "").casefold())
            or (t == now.quest and None not in (progress, row.get("progress"))
                and progress != _plain(row["progress"]))
        ]:
            del spent[title]
        if now.quest not in now.journal or now.bound or self.worn(now.quest, now.hour):
            return
        row = spent.setdefault(now.quest, {
            "entry": now.journal[now.quest], "steps": 0, "rests": 0, "at": 0.0})
        row["progress"], row["all"] = progress, row.get("all", row["steps"]) + 1
        if new_room and row["all"] <= SEARCH:
            row["steps"] = 0
        row["steps"] += 1
        if row["steps"] >= ENOUGH + MORE * row["rests"] and not now.untried:
            row.update(rests=row["rests"] + 1, at=round(now.hour, 2))

    def worn(self, quest: str, hour: float) -> tuple[int, float] | None:
        """The decisions that brought this quest no further, and the hours it is left alone yet. None while
        it is worth going on with."""
        row = self.book.get("spent", {}).get(quest)
        if not row or not row["rests"]:
            return None
        left = row["at"] + min(LONGEST, REST * 2 ** min(row["rests"] - 1, 10)) - hour
        return (row["steps"], left) if left > 0 else None

    def _judge(self, visit: dict[str, Any], now: Now) -> None:
        held = now.held() if visit["wanted"] else {}
        result = visit["result"] or any(held.get(name, 0) > n for name, n in visit["wanted"].items())
        # Who comes out on the other side has only gone through.
        came_back = visit["from"] is not None and self.same_space(visit["from"], now.cell)
        for title, entry in visit["quests"].items():
            if now.journal.get(title) != entry:
                continue
            cells = self._vain.setdefault(title, {"entry": entry, "cells": {}})["cells"]
            for cell in visit["cells"]:
                if result:
                    cells.pop(cell, None)
                elif came_back:
                    cells.setdefault(cell, []).append(round(now.hour, 2))

    def _hours(self, quest: str | None, cell: str) -> list[float]:
        return (self._vain.get(quest) or {}).get("cells", {}).get(cell, [])

    def left(self, quest: str | None, cell: str, hour: float, person: bool = False,
             most: int = TWICE) -> float | None:
        """Hours until that room is worth another visit for this quest. None when it is worth one now.
        `person`: she goes to somebody, and they keep hours of their own. `most`: see `resting`."""
        been = self._hours(quest, cell)
        if len(been) < most:
            return None
        left = been[-1] + min(LONGEST, REST * 2 ** min(max(len(been) - TWICE, 0), 10)) - hour
        if left <= 0 or person and len(been) < DAYLONG and all(
                KEEPS <= (hour - at) % 24.0 <= 24.0 - KEEPS for at in been):
            return None
        return left

    def resting(self, quest: str | None, hour: float, most: int = TWICE) -> dict[str, tuple[int, float]]:
        """The rooms that are left alone for this quest now: how often she was there, and for how long yet.
        `most`: visits without a result until then. One is enough where she has not been everywhere."""
        cells = (self._vain.get(quest) or {}).get("cells", {})
        return {cell: (len(been), left) for cell, been in cells.items()
                if (left := self.left(quest, cell, hour, most=most)) is not None}


def why(place: str, quest: str, times: int, left: float, untried: Sequence[str] = ()) -> str:
    """`untried`: the doors round about that she has not been through, the nearest first."""
    if untried:
        return (f'you came back to {place or "that place"} for "{quest}", and nothing came of it. You have '
                f"not been through these doors yet: {'; '.join(untried)}. Travel to one of them instead")
    return (f'you were in {place or "that place"} {times} times for "{quest}", and nothing came of it. Do '
            "another quest first, or find out what this one still lacks. Only a part of it that you have not "
            f"seen, or another {max(1, round(left))} hours, make it worth a visit")
