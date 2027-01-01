"""Books worth a look on the way (AI-403).

The user: "it often doesn't take misc items, like books and such. Could be worth a read. Books can give
skill levels, and quests." Of the 887 books in the game 110 raise a skill the first time they are opened, and
36 have a script that moves a quest, adds a topic or marks a place on the map. The rest are only for reading.

Opening one where it lies is no crime, whoever owns it. Taking it is.
"""

from __future__ import annotations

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
# A quest can watch a number of its own instead: Dark09RetirementFIN moves on when its `orders` is 1.
_TELLS = re.compile(r"^[^;\n]*\bset\s+\w+\.\w+\s+to\b", re.I | re.M)


@dataclass(frozen=True)
class Book:
    form: str
    name: str
    skill: str | None  # rises by one the first time it is opened
    quest: bool  # its script moves a quest, adds a topic or marks a place
    on_taking: bool  # and does so when it is taken, so a look is not enough
    value: int
    weight: float
    from_pack: bool = False  # only when it is opened from the pack: on the ground its pages do nothing


def load(master: Path, plugins: E.Plugins = None) -> dict[str, Book]:
    """The books that do something: form ID to what."""
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, _: str) -> dict[str, Book]:
    from vibqa.play.advancement import SKILL_NAMES

    rows, scripts = [], {}
    for kind, fid, data in E.records(paths, {b"BOOK", b"SCPT"}):
        subs = dict(E._subrecords(data))
        if kind == b"SCPT":
            text = bytes(subs.get(b"SCTX", b"")).decode("latin-1")
            blocks = {m[1].casefold() for m in _BLOCK.finditer(text) if _DOES.search(m[2])
                      or m[1].casefold() not in _TAKEN and _TELLS.search(m[2])}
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
            out[key] = Book(key, name, skill, bool(blocks), bool(_TAKEN & set(blocks)), value, weight,
                            not skill and set(blocks) == {"onequip"})
    return out


def read(session: Any) -> set[str]:
    """What this character has opened already, where that does something. Saved with the storage state."""
    state = getattr(session, "_stash", None)
    known = getattr(getattr(session, "progress", None), "opened_books", None) or ()
    kept = state.get("read") or () if isinstance(state, dict) else ()
    held = state.get("read_from_pack") or () if isinstance(state, dict) else ()
    seen = {*known, *kept, *world_memory(session).books_read}
    return {b for b in seen if not _from_pack(session, b)} | {*held, *world_memory(session).books_from_pack}


def _from_pack(session: Any, base: str) -> bool:
    book = (getattr(session, "books", None) or {}).get(base)
    return bool(book and book.from_pack)


def note(session: Any, base: str | None, held: bool = False) -> None:
    """She has opened it: `held` from her pack, or else where it lay."""
    if not base:
        return
    memory, state = world_memory(session), getattr(session, "_stash", None)
    places = [(memory.books_read, "read"), *([(memory.books_from_pack, "read_from_pack")] if held else [])]
    for seen, key in places:
        seen.add(base)
        if isinstance(state, dict) and base not in (done := state.setdefault(key, [])):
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
