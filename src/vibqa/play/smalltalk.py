"""What people say to each other in passing. The game keeps it apart from what a quest has them say:
greetings, rumors, and the topics of non-quest dialogue, which carry NQD in their names (AI-581)."""

from __future__ import annotations

import re
import struct
from collections.abc import Iterable, Iterator
from functools import lru_cache
from pathlib import Path

from vibqa.play import esm_names as E

SHORT = 2  # words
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
def _load(master: Path, size: int, mtime_ns: int) -> frozenset[str]:
    buf = memoryview(master.read_bytes())
    said: dict[bool, set[str]] = {True: set(), False: set()}
    for line, idle in _lines(buf, 20 + E._REC.unpack_from(buf, 0)[1], len(buf), 0, {}):
        said[idle].add(line)
    return frozenset(said[True] - said[False])


def load(master: Path) -> frozenset[str]:
    """The lines that nobody says for a quest or to the player."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


def meant(lines: Iterable[str], small: frozenset[str] | None) -> set[str]:
    """What is left of these lines without small talk, coughs and a word or two ("Great!"). Everything, when
    the game's lines are not known."""
    return set(lines) if small is None else {
        x for x in lines if len(x.split()) > SHORT and not _NOISE.match(x) and _plain(x) not in small}
