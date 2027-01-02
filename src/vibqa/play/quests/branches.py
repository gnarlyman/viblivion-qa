"""Which answers she has given to somebody's questions, and whether that leaves anything to find out.

A topic can end in a question of theirs, and that in another one. Roland's tale of his night was such a chain,
with one answer to each question. Mograsha went through it five times, and his word about the vampire, next to
it in the list, was what the quest waited for. Eridor asked Urzara the same two questions sixty times.

The book is kept with the save: for each person and topic, the questions that came of it with the answers she
tried. Once none is left untried the topic has been heard, like any other.
"""

from __future__ import annotations

from collections.abc import Iterable, MutableMapping
from typing import Any

GREETING = "GREETING"  # as in `dialogue_gates`: what they say first
KEEPS = 200  # topics of one life, the latest
TIRED = 3  # talks that went through all of it and brought nothing
REST = 24.0  # game hours until such a talk is worth another try


def _key(ref: str, topic: str) -> str:
    return f"{ref}|{topic.casefold()}"


class Branches:
    def __init__(self, book: MutableMapping[str, Any]) -> None:
        self.book = book
        book.pop("branches", None)  # of 1 January 2027: most questions stood under the greeting there

    @property
    def _topics(self) -> dict[str, dict[str, Any]]:
        return self.book.setdefault("talks", {})

    def turn(self, ref: str | None, given: str | None, question: Iterable[str], topic: str | None = None, *,
             hours: float = 0.0, state: int = 0) -> None:
        """After every decision of a talk: `given` is what she just said, `question` her answers to what they
        ask now, or nothing when they do not. `topic` is what this question came of, when that is new.
        `state` stands for where her quests are."""
        at, asked = self.book.get("branch_at"), "\n".join(sorted(a.casefold() for a in question))
        if at and topic and asked == at["asked"] and (at["key"] == _key(ref or "", topic) or (
                topic == GREETING and at["key"].startswith(f"{ref}|"))):
            return  # the same question, looked at once more
        row = self._topics.get(at["key"]) if at else None
        if row and given and given.casefold() in at["asked"].split("\n"):
            tried = row["asked"].setdefault(at["asked"], [])
            if given.casefold() not in tried:
                tried.append(given.casefold())
        on = row and asked and not topic and (ref is None or at["key"].startswith(f"{ref}|"))
        if row and not on and self._through(row):
            row.update(vain=row["vain"] + 1 if row["state"] == state else 1, hours=hours, state=state)
        if not asked or not (on or ref):
            self.book["branch_at"] = None
            return
        key = at["key"] if on else _key(ref, topic or given or "")
        row = self._topics.pop(key, None) or {"asked": {}, "vain": 0, "hours": hours, "state": state}
        row["asked"].setdefault(asked, [])
        self._topics[key] = row  # the latest is the last
        while len(self._topics) > KEEPS:
            del self._topics[next(iter(self._topics))]
        self.book["branch_at"] = {"key": key, "asked": asked}

    @staticmethod
    def _through(row: dict[str, Any]) -> bool:
        return all(set(face.split("\n")) <= set(tried) for face, tried in row["asked"].items())

    def note(self, ref: str | None, topic: str, answer: int) -> None:
        """Which of their answers to this topic she has now had."""
        had = self.book.setdefault("answers_had", {})
        had.pop(key := _key(ref or "", topic), None)
        had[key] = answer
        while len(had) > KEEPS:
            del had[next(iter(had))]

    def had(self, ref: str | None, topic: str) -> int | None:
        return self.book.get("answers_had", {}).get(_key(ref or "", topic))

    def topics_had(self, ref: str) -> set[str]:
        return {key[len(ref) + 1:] for key in self.book.get("answers_had", {}) if key.startswith(f"{ref}|")}

    def heard(self, ref: str | None, topic: str) -> bool:
        """Whether she has given every answer to all that this topic leads to."""
        row = self._topics.get(_key(ref or "", topic))
        return bool(row) and self._through(row)

    def tried(self, ref: str | None, question: Iterable[str]) -> set[str]:
        """Those of these answers, casefolded, that she gave before to this question."""
        face = "\n".join(sorted(a.casefold() for a in question))
        return {a for key, row in self._topics.items() if key.startswith(f"{ref}|")
                for a in row["asked"].get(face, ())}

    def tired(self, ref: str | None, topic: str, hours: float, state: int) -> int:
        """How often it all came to nothing, when one more time so soon is no use."""
        row = self._topics.get(_key(ref or "", topic))
        return row["vain"] if row and self._through(row) and row["vain"] >= TIRED and (
            row["state"] == state and 0 <= hours - row["hours"] < REST) else 0
