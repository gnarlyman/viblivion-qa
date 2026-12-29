"""Quests that go on with a word from anybody (AI-636).

rt_life_14 had read in the haunted manor that only a Benirus can open the secret room. She knew where Velwyn
was, went to them four times in eight minutes and heard "You got quite a deal on that house." The game wants
the trail first: somebody at The Count's Arms has to say that Velwyn has left, and somebody in the Elven
Gardens that they are at The King and Queen Tavern. Only then do they talk about the manor.

Some forty quests have such a step. The answer belongs to no one person but to everybody of a faction, in a
town or in a house, and its result script sets the stage. All of that is in the game data: who may say it,
where, about what, and at which stages of the quest.

A cell in a condition stands for all whose editor names begin like its own: "Anvil" is the whole town."""

from __future__ import annotations

import mmap
import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

_STAGE, _DONE, _RACE, _FACTION, _IS, _CELL = 58, 59, 69, 71, 72, 67  # functions of a condition
_LIKES, _GOLD, _DEAD, _SEX = 76, 48, 84, 70
_OPS = ("==", "!=", ">", ">=", "<", "<=")
_SETS = re.compile(r"\bsetstage\s+\"?(\w+)\"?[\s,]+(\d+)", re.I)
_NO_TOPIC = ("", "greeting", "hello", "goodbye", "attack")
_TOPIC_CHILDREN = 7
MOST = 4  # people that are named
ENOUGH = 3  # who were asked in vain at the same stage: then it is something else


class Word(NamedTuple):
    topic: str
    to: int  # the stage it sets
    stages: tuple[tuple[int, str, int], ...]  # (quest, comparison, stage): all have to hold
    people: tuple[tuple[str, str], ...]  # (reference, name) of those who may say it
    where: str
    likes: int  # the liking it takes
    gold: bool  # or they are paid for it


def _holds(op: str, a: float, b: float) -> bool:
    return {"==": a == b, "!=": a != b, ">": a > b, ">=": a >= b, "<": a < b, "<=": a <= b}[op]


def place(editor: str, name: str) -> str:
    """What to call the place of a condition. A cell made for it is called "Dummy cell"."""
    if name and not name.casefold().startswith("dummy"):
        return name
    words = re.sub(r"(?<=[a-z])(?=[A-Z])|(?<=^IC)(?=[A-Z])", " ", editor).split()
    return " ".join(["the Imperial City", *words[1:]] if words[:1] == ["IC"] else words)


def load(master: Path) -> dict[int, tuple[Word, ...]]:
    """Quest to the answers that move it and that no one person has to give."""
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[int, tuple[Word, ...]]:
    topics: dict[int, str] = {}
    quests: dict[str, int] = {}
    answers: list[tuple[int, list[tuple[int, float, int, int]], str]] = []
    folk: dict[int, tuple[str, frozenset[int], int]] = {}
    cells: dict[int, tuple[str, str]] = {}
    homes: list[tuple[int, int, int]] = []
    with master.open("rb") as file, mmap.mmap(file.fileno(), 0, access=mmap.ACCESS_READ) as mapping:
        with memoryview(mapping) as buf:

            def walk(off: int, end: int, topic: int, cell: int) -> None:
                while off + E._REC.size <= end:
                    if buf[off:off + 4] == b"GRUP":
                        _, size, label, group = E._GRP.unpack_from(buf, off)
                        if group or label in (b"DIAL", b"NPC_", b"QUST", b"CELL", b"WRLD"):
                            form = struct.unpack("<I", label)[0]
                            walk(off + E._GRP.size, off + size, form if group == _TOPIC_CHILDREN else topic,
                                 form if group in E._CELL_CHILD_GROUPS else cell)
                        off += size
                        continue
                    kind, size, flags, form = E._REC.unpack_from(buf, off)
                    body, off = off + E._REC.size, off + E._REC.size + size
                    if flags & 0x20 or kind not in (b"DIAL", b"INFO", b"NPC_", b"QUST", b"CELL", b"ACHR"):
                        continue
                    fields = list(E._subrecords(E._record_data(buf, body, size, flags)))
                    first = {tag: bytes(raw) for tag, raw in reversed(fields)}
                    name, editor = (E._zstr(first.get(tag, b"")) for tag in (b"FULL", b"EDID"))
                    if kind == b"DIAL":
                        topics[form] = name
                    elif kind == b"QUST":
                        quests[editor.casefold()] = form
                    elif kind == b"CELL":
                        cells[form] = editor, name
                    elif kind == b"ACHR" and len(first.get(b"NAME", b"")) == 4 and not flags & 0x800:
                        homes.append((form, struct.unpack("<I", first[b"NAME"])[0], cell))
                    elif kind == b"NPC_":
                        race = int.from_bytes(first.get(b"RNAM", b""), "little")
                        folk[form] = name, frozenset(
                            struct.unpack_from("<I", raw)[0] for tag, raw in fields
                            if tag == b"SNAM" and len(raw) >= 4), race
                    elif kind == b"INFO":
                        script = " ".join(E._zstr(raw) for tag, raw in fields if tag == b"SCTX")
                        if _SETS.search(script):
                            answers.append((topic, [struct.unpack_from("<B3xfII", raw) for tag, raw in fields
                                                    if tag in (b"CTDA", b"CTDT") and len(raw) >= 16], script))

            walk(0, len(buf), 0, 0)
    out: dict[int, list[Word]] = {}
    for topic, asks, script in answers:
        if topics.get(topic, "").strip().casefold() in _NO_TOPIC or not (terms := _terms(asks)):
            continue
        prefixes = [cells[c][0].casefold() for c in terms["cells"] if cells.get(c, ("",))[0]]
        barred = [cells[c][0].casefold() for c in terms["not_cells"] if cells.get(c, ("",))[0]]

        def may(base: int, home: str, terms: dict = terms, prefixes: list = prefixes,
                barred: list = barred) -> bool:
            name, factions, race = folk.get(base, ("", frozenset(), 0))
            return bool(name) and terms["factions"] <= factions and not terms["not_factions"] & factions and (
                base not in terms["not_who"]) and race not in terms["not_races"] and (
                not terms["races"] or race in terms["races"]) and (
                not prefixes or any(home.startswith(p) for p in prefixes)) and not any(
                home.startswith(p) for p in barred)

        who = [(P.fmt_id(ref) or "", folk[base][0]) for ref, base, cell in homes
               if may(base, cells.get(cell, ("", ""))[0].casefold())]
        if not who:
            continue
        where = " or ".join(dict.fromkeys(place(*cells[c]) for c in terms["cells"] if c in cells))
        for name, stage in _SETS.findall(script):
            if quest := quests.get(name.casefold()):
                out.setdefault(quest, []).append(Word(
                    topics[topic].strip(), int(stage), tuple(terms["stages"]), tuple(who), where,
                    terms["likes"], terms["gold"]))
    return {quest: tuple(sorted(rows, key=lambda w: w.to)) for quest, rows in out.items()}


def _terms(asks: list[tuple[int, float, int, int]]) -> dict[str, Any] | None:
    """What an answer asks of who gives it, and of the quests. None when one person has to give it, or when
    it asks for something else."""
    out: dict[str, Any] = {"factions": set(), "not_factions": set(), "not_who": set(), "races": set(),
                           "not_races": set(), "cells": [], "not_cells": [], "stages": [], "likes": 0,
                           "gold": False}
    group: list[tuple[int, str, float, int]] = []
    for kind, value, asked, about in asks:
        op = _OPS[kind >> 5] if kind >> 5 < len(_OPS) else "=="
        group.append((asked, op, value, about))
        if kind & 1:
            continue  # "or" the next one
        either, group = group, []
        if len(either) > 1:
            kinds = {row[0] for row in either}
            if kinds == {_RACE}:
                out["races"] |= {row[3] for row in either}
            elif kinds == {_CELL}:
                out["cells"] += [row[3] for row in either]
            elif _LIKES in kinds:  # liked well enough, or paid
                out["gold"] = True
            else:
                return None
            continue
        asked, op, value, about = either[0]
        yes = _holds(op, 1, value) and not _holds(op, 0, value)
        if asked == _IS:
            if yes:
                return None
            out["not_who"].add(about)
        elif asked in (_FACTION, _RACE):
            out[("" if yes else "not_") + ("factions" if asked == _FACTION else "races")].add(about)
        elif asked == _CELL:
            out["cells" if yes else "not_cells"].append(about)
        elif asked == _STAGE:
            out["stages"].append((about, op, int(value)))
        elif asked == _LIKES:
            if op in (">", ">="):
                out["likes"] = int(value)
            else:
                return None  # it is said to whoever they do not like
        elif asked == _GOLD:
            out["gold"] = True
        elif asked not in (_DONE, _DEAD, _SEX):
            return None
    return out if out["factions"] or out["cells"] else None


def _asked(session: Any) -> dict[str, list[str]]:
    """{quest and stage: who was asked then}, kept with the storage state."""
    state = getattr(session, "_stash", None)
    if isinstance(state, dict):
        return state.setdefault("hearsay_asked", {})
    return world_memory(session).hearsay_asked


def waiting(session: Any) -> list[tuple[str, Word, tuple[tuple[str, str], ...]]]:
    """(title, answer, who can still be asked for it) of the quests in her log: the next step of each."""
    from vibqa.play import quest_spots

    known = getattr(session, "hearsay", None)
    if not isinstance(known, dict):
        return []
    out, stands = [], {form: stage for form, _, stage in quest_spots.open_stages(session)}
    for form, title, stage in quest_spots.open_stages(session):
        asked = _asked(session).get(f"{form}:{stage}", ())
        ahead = [w for w in known.get(form, ()) if w.to > stage and all(
            _holds(op, stands.get(quest, 0), n) for quest, op, n in w.stages)]
        if len(asked) >= ENOUGH or not ahead:
            continue
        for word in [w for w in ahead if w.to == ahead[0].to]:
            if left := tuple(row for row in word.people if row[0] not in asked):
                out.append((title, word, left))
    return out


def note(session: Any, ref: str | None) -> None:
    """She has asked this person about everything. If that moved a quest, it stands elsewhere by now."""
    from vibqa.play import quest_spots

    who = P.fmt_id(P.parse_hex_id(ref))
    stands = {title: f"{form}:{stage}" for form, title, stage in quest_spots.open_stages(session)}
    for title, _, left in waiting(session):
        if any(row[0] == who for row in left) and who not in (
                rows := _asked(session).setdefault(stands[title], [])):
            rows.append(who)


def rows(session: Any, term: str) -> list[dict[str, Any]]:
    """Those who can move the quest with this title on, as rows of a survey, the nearest first."""
    from vibqa.play import whereabouts

    obs, world = getattr(session, "cur", None) or {}, getattr(session, "world", None)
    cell, pos = P.fmt_id(P.parse_hex_id(obs.get("cell_id"))), obs.get("pos")
    term = " ".join(term.casefold().split())
    if not term or not cell or not pos or not hasattr(world, "search"):
        return []
    found: dict[str, dict[str, Any]] = {}
    for title, _, left in waiting(session):
        if " ".join(title.casefold().split()) != term:
            continue
        for ref, name in left[:MOST * 3]:
            hits = world.search(name, cell, pos, limit=3, where=whereabouts.of(session))
            for hit in hits:
                if hit.get("ref") == ref and not hit.get("dead"):
                    found[ref] = hit
    return sorted(found.values(), key=lambda hit: hit.get("estimated_walk", 10 ** 9))[:MOST]


def how(session: Any, title: str) -> str | None:
    """Whom to ask, where and about what, or None."""
    for name, word, left in waiting(session):
        if name.casefold() != title.casefold():
            continue
        who = ", ".join(dict.fromkeys(n for _, n in left[:MOST]))
        cost = " They want gold for it, or to like you well." if word.gold else (
            f" They have to like you: {word.likes}." if word.likes > 50 else "")
        return (f"It goes on once somebody has told you about \"{word.topic}\""
                + (f" in {word.where}" if word.where else "") + f": {who} can.{cost} "
                "Until then nobody else has anything new to say about it. "
                f"travel with query \"{title}\" goes to one of them, then ask them.")
    return None
