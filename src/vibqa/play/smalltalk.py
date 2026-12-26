"""What people say to each other in passing. The game keeps it apart from what a quest has them say:
greetings, rumors, and the topics of non-quest dialogue, which carry NQD in their names (AI-581)."""

from __future__ import annotations

import re
import struct
from collections import deque
from collections.abc import Iterable, Iterator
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


def _lines(buf: memoryview, start: int, end: int, topic: int, topics: dict[int, bool]) -> Iterator[
        tuple[str, bool]]:
    off = start
    while off + 20 <= end:
        if buf[off:off + 4] == b"GRUP":
            _, size, label, kind = E._GRP.unpack_from(buf, off)
            if kind != 0 or label == b"DIAL":
                yield from _lines(buf, off + 20, off + size,
                                  struct.unpack("<I", label)[0] if kind == 7 else topic, topics)
            off += size
            continue
        tag, size, flags, fid = E._REC.unpack_from(buf, off)
        body, off = off + 20, off + 20 + size
        if tag == b"DIAL":
            subs = dict(E._subrecords(E._record_data(buf, body, size, flags)))
            topics[fid] = bytes(subs.get(b"DATA", b""))[:1] == bytes((_CONVERSATION,)) and bool(
                _IDLE.search(E._zstr(subs.get(b"EDID", b""))))
        elif tag == b"INFO" and not flags & 0x20:
            for name, data in E._subrecords(E._record_data(buf, body, size, flags)):
                if name == b"NAM1":
                    yield _plain(E._zstr(data)), topics.get(topic, False)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> tuple[frozenset[str], frozenset[str]]:
    buf = memoryview(master.read_bytes())
    said: dict[bool, set[str]] = {True: set(), False: set()}
    for line, idle in _lines(buf, 20 + E._REC.unpack_from(buf, 0)[1], len(buf), 0, {}):
        said[idle].add(line)
    return frozenset(said[True] - said[False]), frozenset(said[False])


def load(master: Path) -> frozenset[str]:
    """The lines that nobody says for a quest or to the player."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)[0]


def load_told(master: Path) -> frozenset[str]:
    """All the others: what is said to the player or for a quest."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)[1]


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

    def hear(self, now_ms: int, lines: Iterable[Any]) -> None:
        for line in lines:
            if not isinstance(line, str) or self.told is None or _plain(line) not in self.told or not (
                    meant((line,), self.small)):
                continue
            text = line.strip()[:LONGEST]
            if not any(text == said and now_ms - at < AGAIN_MS for at, said in self.lines):
                self.lines.append((now_ms, text))

    def since(self, ms: int, known: Iterable[str] = (), most: int = KEPT) -> list[str]:
        """The last `most` lines from then on, oldest first, without those that are told already."""
        known = {str(x).strip()[:LONGEST] for x in known}
        return [line for at, line in self.lines if at >= ms and line not in known][-most:]
