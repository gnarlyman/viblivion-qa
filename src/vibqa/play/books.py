"""Books worth a look on the way (AI-403).

The user: "it often doesn't take misc items, like books and such. Could be worth a read. Books can give
skill levels, and quests." Of the 887 books in the game 110 raise a skill the first time they are opened, and
36 have a script that moves a quest, adds a topic or marks a place on the map. The rest are only for reading.

Opening one where it lies is no crime, whoever owns it. Taking it is.
"""

from __future__ import annotations

import mmap
import re
import struct
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import esm_names as E
from vibqa.play import leveling
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

_BLOCK = re.compile(r"^\s*begin\s+(onadd|onactivate|onequip|gamemode)\b(.*?)^\s*end\b", re.I | re.M | re.S)
_TAKEN = {"onadd", "gamemode"}  # Agnar's Journal marks three places as soon as she carries it
_DOES = re.compile(r"^[^;\n]*\b(setstage|startquest|addtopic|showmap)\b", re.I | re.M)


@dataclass(frozen=True)
class Book:
    form: str
    name: str
    skill: str | None  # rises by one the first time it is opened
    quest: bool  # its script moves a quest, adds a topic or marks a place
    on_taking: bool  # and does so when it is taken, so a look is not enough
    value: int
    weight: float


def load(master: Path) -> dict[str, Book]:
    """The books that do something: form ID to what."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[str, Book]:
    from vibqa.play.advancement import SKILL_NAMES

    rows, scripts = [], {}
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:
            for kind, fid, data in E.group_records({b"BOOK", b"SCPT"}, buf, 0, len(buf)):
                subs = dict(E._subrecords(data))
                if kind == b"SCPT":
                    text = bytes(subs.get(b"SCTX", b"")).decode("latin-1")
                    blocks = {m[1].casefold() for m in _BLOCK.finditer(text) if _DOES.search(m[2])}
                    if blocks:
                        scripts[fid] = blocks
                    continue
                raw, link = bytes(subs.get(b"DATA", b"")), subs.get(b"SCRI", b"")
                if len(raw) == 10:
                    _, teaches, value, weight = struct.unpack("<BBIf", raw)
                    rows.append((fid, E._zstr(subs.get(b"FULL", b"")), teaches, value, weight,
                                 struct.unpack("<I", link)[0] if len(link) == 4 else 0))
    out = {}
    for fid, name, teaches, value, weight, script in rows:
        skill = SKILL_NAMES[teaches] if teaches < len(SKILL_NAMES) else None
        blocks = scripts.get(script, ())
        if name and (skill or blocks):
            key = f"{fid:08X}"
            out[key] = Book(key, name, skill, bool(blocks), bool(_TAKEN & set(blocks)), value, weight)
    return out


def read(session: Any) -> set[str]:
    """What this character has opened already. Saved with the storage state."""
    state = getattr(session, "_stash", None)
    known = getattr(getattr(session, "progress", None), "opened_books", None) or ()
    kept = state.get("read") or () if isinstance(state, dict) else ()
    return {*known, *kept, *world_memory(session).books_read}


def note(session: Any, base: str | None) -> None:
    if not base:
        return
    world_memory(session).books_read.add(base)
    state = getattr(session, "_stash", None)
    if isinstance(state, dict) and base not in (done := state.setdefault("read", [])):
        done.append(base)


def fits(session: Any, book: Book) -> bool:
    """Whether to open it now. A major skill is one of the ten gains that end the level, so with none to spare
    the book waits."""
    if not book.skill:
        return True
    saved = leveling.current(session)
    if (saved.get("skills") or {}).get(book.skill, 0) >= leveling.CAP:
        return False
    level = leveling.plan(saved)
    majors = (saved.get("custom_class") or {}).get("major_skills") or ()
    return book.skill not in majors or not (level.get("open") or level).get("hold")


def worth(session: Any, base: str | None) -> Book | None:
    """The book, when opening it now does something she has not had yet."""
    book = (getattr(session, "books", None) or {}).get(base)
    return book if book and base not in read(session) and fits(session, book) else None


def for_quest(session: Any, base: str | None) -> bool:
    """A quest is after this very book, and taking it sets nothing off."""
    book = (getattr(session, "books", None) or {}).get(base)
    return base in (getattr(session, "quest_items", None) or ()) and not (book and book.on_taking)


def called(session: Any, name: str) -> Book | None:
    """The same from the name in a list. Copies of one book share it, and each copy counts once."""
    done = read(session)
    known, name = getattr(session, "books", None) or {}, name.casefold()
    return next((b for b in known.values() if b.name.casefold() == name and b.form not in done), None)


def unread(session: Any) -> list[Book]:
    """Those in her pack that do something when opened now."""
    held = ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ()
    ids = dict.fromkeys(P.fmt_id(P.parse_hex_id(i.get("id"))) for i in held if i.get("count"))
    return [b for fid in ids if (b := worth(session, fid))]


def says(book: Book) -> str:
    return f"it raises {book.skill} once" if book.skill else "it can move a quest or mark a place on the map"
