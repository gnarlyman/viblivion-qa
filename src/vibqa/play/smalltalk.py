"""What people say to each other in passing. The game keeps it apart from what a quest has them say:
greetings, rumors, and the topics of non-quest dialogue, which carry NQD in their names (AI-581)."""

from __future__ import annotations

import re
from collections import deque
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E

SHORT = 2  # words
KEPT = 24  # lines
LONGEST = 240  # letters of one
AGAIN_MS = 60_000  # one subtitle stays through several steps
_CONVERSATION = 1  # DIAL DATA: said without the player
_IDLE = re.compile(r"^(?:hello|goodbye|infogeneral|question|idlechatter)$|nqd|responses?\d*$", re.IGNORECASE)
_NOISE = re.compile(r"^(?:\[[^\]]*\]|[\W_]|a+h+|h+m+)*$", re.IGNORECASE)  # [COUGH], "Ahhh....", "Hmm."


def _plain(line: str) -> str:
    return " ".join(line.casefold().split())


@lru_cache(maxsize=2)
def _load(paths: E.Files, signature: str) -> tuple[frozenset[str], frozenset[str]]:
    said: dict[bool, set[str]] = {True: set(), False: set()}
    idle: dict[int, bool] = {}
    for kind, _, topic, record in E.talk(paths):
        fields = list(E._subrecords(record))
        if kind == b"DIAL":
            subs = dict(fields)
            idle[topic] = subs.get(b"DATA", b"")[:1] == bytes((_CONVERSATION,)) and bool(
                _IDLE.search(E._zstr(subs.get(b"EDID", b""))))
            continue
        said[idle.get(topic, False)].update(_plain(E._zstr(raw)) for tag, raw in fields if tag == b"NAM1")
    return frozenset(said[True] - said[False]), frozenset(said[False])


def load(master: Path, plugins: E.Plugins = None) -> frozenset[str]:
    """The lines that nobody says for a quest or to the player."""
    return _load(*E.active(master, plugins))[0]


def load_told(master: Path, plugins: E.Plugins = None) -> frozenset[str]:
    """All the others: what is said to the player or for a quest."""
    return _load(*E.active(master, plugins))[1]


def meant(lines: Iterable[str], small: frozenset[str] | None) -> set[str]:
    """What is left of these lines without small talk, coughs and a word or two ("Great!"). Everything, when
    the game's lines are not known."""
    return set(lines) if small is None else {
        x for x in lines if len(x.split()) > SHORT and not _NOISE.match(x) and _plain(x) not in small}


class Overheard:
    """What people say aloud around her while she plays. The game shows it as subtitles for a few seconds, and
    a model saw only what stood there when it was asked. "Wait here with the Emperor. Guard him with your
    life." came during a step that needed no model, and nobody read it (AI-760). A notice such as "Your Blade
    skill increased" is no speech: `told` holds the lines that the game gives to people."""

    def __init__(self, told: frozenset[str] | None = None, small: frozenset[str] | None = None) -> None:
        self.told, self.small = told, small
        self.lines: deque[tuple[int, str]] = deque(maxlen=KEPT)

    def speech(self, lines: Iterable[Any]) -> list[str]:
        """Those of these lines that somebody speaks, without small talk."""
        return [line for line in lines if isinstance(line, str) and self.told is not None
                and _plain(line) in self.told and meant((line,), self.small)]

    def hear(self, now_ms: int, lines: Iterable[Any]) -> None:
        for line in self.speech(lines):
            text = line.strip()[:LONGEST]
            if not any(text == said and now_ms - at < AGAIN_MS for at, said in self.lines):
                self.lines.append((now_ms, text))

    def since(self, ms: int, known: Iterable[str] = (), most: int = KEPT) -> list[str]:
        """The last `most` lines from then on, oldest first, without those that are told already."""
        known = {str(x).strip()[:LONGEST] for x in known}
        return [line for at, line in self.lines if at >= ms and line not in known][-most:]
