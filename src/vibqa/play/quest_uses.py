"""Things that a quest wants her to use: a clue to examine, a lever, an altar (AI-793).

Three clues in Castle Chorrol tell who stole the portrait, and each counts only once she has examined it.
canvas_1 walked up to the Unusual Painting once and to the Paint Stained Carpet three times, "arrived", and
went on to the next place. What a thing does when it is used, and at which stage of which quest, stands in its
script."""

from __future__ import annotations

import math
import re
import struct
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play import quest_spots
from vibqa.play.quests.memory import quest_memory

USED = {b"ACTI", b"CONT"}
SAID = 4  # of them that `how` names
BEGUN = ("==", ">=", ">")  # one of these says from which stage on. "Before stage 40" alone is always so
_HER = re.compile(r"isactionref\s+player(ref)?(\s*==\s*1)?|getactionref\s*==\s*player(ref)?")
_NOT_YET = re.compile(r"\w+\s*==\s*0|\w+\s*!=\s*1")  # a variable that starts at 0: not used before
_MARK = re.compile(r"set\s+(\w+)\s+to\s+[1-9]\d*\s*$")


class Use(NamedTuple):
    ref: str
    kind: str
    name: str
    cell: int
    pos: tuple[float, float, float]
    stage: float  # the stage that using it sets. Endless when it only counts as one clue of several
    asks: tuple[tuple[str, int], ...]  # conditions on the stage, as (operator, stage)


class Uses(NamedTuple):
    by_quest: dict[int, tuple[Use, ...]]
    react: frozenset[str]  # base IDs of the things with a name that do something when they are used
    reacting: frozenset[str] = frozenset()  # and the placed ones, for those that a plugin gives another base


def load(master: Path) -> Uses:
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


def _on_use(script: str) -> Iterator[tuple[list[str], str]]:
    """The lines that run when somebody uses it, each with the conditions it stands under."""
    block: list[str] = []
    using = False
    for line in quest_spots._lines(script):
        if line.startswith("begin"):
            using, block = bool(re.match(r"begin\s+onactivate\b", line)), []
        elif re.match(r"end\b", line):
            if using:
                yield from quest_spots._under("\n".join(block))
            using = False
        elif using:
            block.append(line)


def _asks(stack: list[str]) -> tuple[str, tuple[tuple[str, int], ...]] | None:
    """(quest, conditions on its stage) of a line that needs nothing else. None when it needs a thing in her
    pack, somebody's help or a choice between several: that is for her to weigh."""
    quest, asks = "", ()
    for part in " && ".join(stack).split("&&"):
        part = part.strip().strip("()").strip()
        if match := quest_spots._STAGE.fullmatch(part):
            ask = match[2], int(match[3])
        elif match := quest_spots._DONE.fullmatch(part):
            ask = ("<", ">=")[int(match[3])], int(match[2])
        elif not part or _HER.fullmatch(part) or _NOT_YET.fullmatch(part):
            continue
        else:
            return None
        if quest not in ("", match[1]):
            return None
        quest, asks = match[1], (*asks, ask)
    return quest, asks


def read(script: str) -> list[tuple[str, float, tuple[tuple[str, int], ...], str]]:
    """(quest, stage it sets, conditions on the stage, own variable that it sets instead) of this thing."""
    found: list[tuple[str, float, tuple[tuple[str, int], ...], str]] = []
    for stack, line in _on_use(script):
        if not (held := _asks(stack)) or not any(op in BEGUN for op, _ in held[1]):
            continue
        quest, asks = held
        if (sets := quest_spots._SET.search(line)) and sets[1] == quest:
            found.append((quest, int(sets[2]), asks, ""))
        elif mark := _MARK.match(line):
            found.append((quest, math.inf, asks, mark[1]))
    return list(dict.fromkeys(found))


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> Uses:
    buf = memoryview(master.read_bytes())
    scripts: dict[int, str] = {}
    quests: dict[str, tuple[int, int]] = {}
    things: dict[int, tuple[str, str, int]] = {}
    for tag, form, record in E.group_records({b"SCPT", b"QUST"} | USED, buf, 0, len(buf)):
        row = dict(E._subrecords(record))
        script = struct.unpack("<I", row[b"SCRI"])[0] if len(row.get(b"SCRI", b"")) == 4 else 0
        if tag == b"SCPT":
            scripts[form] = E._zstr(row.get(b"SCTX", b""))
        elif not row.get(b"FULL"):
            continue
        elif tag == b"QUST":
            quests[E._zstr(row.get(b"EDID", b"")).lower()] = form, script
        elif script:
            things[form] = tag.decode(), E._zstr(row[b"FULL"]).strip(), script
    wanted = {form: rows for form, (_, _, script) in things.items()
              if (rows := [r for r in read(scripts.get(script, "")) if r[0] in quests])}
    looks = {name: "\n".join(quest_spots._lines(scripts.get(script, ""))) for name, (_, script) in
             quests.items()}
    out: dict[int, tuple[Use, ...]] = {}
    react = {form for form, (kind, _, script) in things.items() if kind == "ACTI" and any(
        line not in ("activate", "return") for _, line in _on_use(scripts.get(script, "")))}
    reacting = set()
    for base, ref, name, cell, pos in _placed(buf, react | set(wanted)):
        kind, label, _ = things[base]
        if base in react:
            reacting.add(P.fmt_id(ref))
        for quest, stage, asks, mark in wanted.get(base, ()):
            # A variable of the thing's own counts when the script of the quest looks at it.
            if mark and not (name and re.search(rf"\b{name}\.{mark}\b", looks[quest])):
                continue
            form = quests[quest][0]
            out[form] = (*out.get(form, ()), Use(P.fmt_id(ref), kind, label, cell, pos, stage, asks))
    return Uses(out, frozenset(map(P.fmt_id, react)), frozenset(reacting))


def _placed(buf: memoryview, bases: set[int]) -> Iterator[
        tuple[int, int, str, int, tuple[float, float, float]]]:
    """(base, reference, its name in scripts, cell, position) of each of these things in the world."""
    def walk(off: int, end: int, cell: int) -> Iterator[Any]:
        while off + 20 <= end:
            if buf[off:off + 4] == b"GRUP":
                _, length, label, kind = E._GRP.unpack_from(buf, off)
                yield from walk(off + 20, off + length,
                                struct.unpack("<I", label)[0] if kind in (6, 8, 9, 10) else cell)
                off += length
                continue
            tag, length, flags, fid = E._REC.unpack_from(buf, off)
            body, off = off + 20, off + 20 + length
            if tag != b"REFR":
                continue
            row = dict(E._subrecords(E._record_data(buf, body, length, flags)))
            if len(row.get(b"NAME", b"")) == 4 and len(row.get(b"DATA", b"")) >= 12 and (
                    base := struct.unpack("<I", row[b"NAME"])[0]) in bases:
                yield (base, fid, E._zstr(row.get(b"EDID", b"")).lower(), cell,
                       struct.unpack_from("<3f", row[b"DATA"]))

    yield from walk(20 + E._REC.unpack_from(buf, 0)[1], len(buf), 0)


# --- What she still has to use ---

def _known(session: Any) -> Uses | None:
    known = getattr(session, "quest_uses", None)
    return known if isinstance(known, Uses) else None


def _been(session: Any) -> dict[str, Any]:
    """What she has used, with the stage it was to set. Kept with the storage state."""
    state = getattr(session, "_stash", None)
    if isinstance(state, dict):
        return state.setdefault("quest_things_used", {})
    return quest_memory(session).things_used


def _mark(use: Use) -> int:
    return -1 if use.stage == math.inf else int(use.stage)


def waiting(session: Any) -> list[tuple[str, Use]]:
    """(title, thing) of the quests in her log that go on when she uses it, as they stand now."""
    if not (known := _known(session)):
        return []
    been = _been(session)
    return [(title, use) for form, title, stage in quest_spots.open_stages(session)
            for use in known.by_quest.get(form, ())
            if quest_spots.holds(use.asks, use.stage, stage) and been.get(use.ref) != _mark(use)]


def due(session: Any, ref: str | None) -> Use | None:
    """What a quest wants with this thing now, or None."""
    return next((use for _, use in waiting(session) if use.ref == ref), None)


def reacts(session: Any, base: str | None, ref: str | None = None) -> bool:
    """Whether this thing does something when it is used, whatever that is. Knights of the Nine gives the
    altar in Chorrol a base of its own: batch1_neutral_041 came to it ill, and left it uncured (AI-813)."""
    known = _known(session)
    return bool(base and known) and (base in known.react or base[:2] != "00" and ref in known.reacting)


def used(session: Any, ref: str) -> None:
    if use := due(session, ref):
        _been(session)[ref] = _mark(use)


def rows(session: Any, term: str = "") -> list[dict[str, Any]]:
    """The things as rows of a survey, all of them or those of the quest with this title. They bear its
    title, like the other places where a quest goes on."""
    obs, world = getattr(session, "cur", None) or {}, getattr(session, "world", None)
    cell, pos = P.fmt_id(P.parse_hex_id(obs.get("cell_id"))), obs.get("pos")
    if not cell or not pos or not hasattr(world, "spots"):
        return []
    term = " ".join(term.casefold().split())
    found = {use.ref: (title, use) for title, use in waiting(session)
             if not term or " ".join(title.casefold().split()) == term}
    if not found:
        return []
    return [{**row, "name": found[row["ref"]][0], "examine": found[row["ref"]][1].name}
            for row in world.spots([(use.kind, title, use.ref, use.cell, use.pos)
                                    for title, use in found.values()], cell, pos)]


def how(session: Any, title: str) -> str | None:
    """What this quest wants her to use, or None."""
    if not (hits := rows(session, title)):
        return None
    what = "; ".join(f"{hit['examine']} ({session.world.location_label(hit['cell'], hit['pos'])})"
                     for hit in hits[:SAID])
    return (f"It goes on once you have used or examined: {what}. travel with query \"{title}\" goes to the "
            f"nearest one and uses it{', then travel again for the next' if len(hits) > 1 else ''}.")
