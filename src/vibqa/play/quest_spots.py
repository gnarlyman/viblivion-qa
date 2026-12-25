"""Spots a quest waits for her to come to, from the scripts of the quests (AI-391).

"Legacy Lost" goes on when the player is within 1,000 units of Weatherleah. Shara killed the three ogres
there, stopped at 1,031, and spent eighteen decisions on a journal that only said to go there. The survey
offered the map marker and the house, and neither is the point the script measures from.
"""

from __future__ import annotations

import math
import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P

CLOSE = 6000.0  # units from which on she is told of a spot
KIND = "SPOT"  # of a row in a survey
_IF = re.compile(r"(if|elseif)\b\s*(.*)")
_NEAR = re.compile(r"player\s*\.\s*getdistance\s+\"?(\w+)\"?\s*(?:<=?)\s*(\d+)")
_SET = re.compile(r"setstage\s+\"?(\w+)\"?[\s,]+(\d+)")
_STAGE = re.compile(r"getstage\s+\"?(\w+)\"?\s*(==|>=|<=|<|>|!=)\s*(\d+)")
_DONE = re.compile(r"getstagedone\s+\"?(\w+)\"?[\s,]+(\d+)\s*==\s*([01])")
_ONCE = re.compile(r"(\w+)\s*==\s*([01])")
_FLAG = re.compile(r"set\s+(\w+)\s+to\s+(-?\d+)\s*$")


def holds(asks: tuple[tuple[str, int], ...], ahead: int, stage: int | None) -> bool:
    """Whether these conditions are met at this stage, and the stage they lead to is still ahead."""
    if stage is None or stage >= ahead:
        return False
    return all({"==": stage == n, ">=": stage >= n, "<=": stage <= n, "<": stage < n, ">": stage > n,
                "!=": stage != n}[op] for op, n in asks)


class Spot(NamedTuple):
    ref: str
    pos: tuple[float, float, float]
    cell: int
    radius: float
    stage: int  # the stage that being there sets
    asks: tuple[tuple[str, int], ...]  # conditions on the stage before that, as (operator, stage)

    def waits(self, stage: int | None) -> bool:
        """Whether the quest stands where only her coming moves it."""
        return holds(self.asks, self.stage, stage)


def load(master: Path) -> dict[int, tuple[Spot, ...]]:
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


def _lines(script: str) -> list[str]:
    return [re.sub(r";.*", "", line).strip().lower() for line in script.splitlines()]


def _held(stack: list[str], quest: str, flags: dict[str, Any]) -> tuple[Any, ...] | None:
    """(place, radius, conditions on the stage) of the lines under these conditions. None when something else
    has to be so too: somebody at her side, a thing she carries, an earlier talk."""
    near, asks = None, ()
    for part in " && ".join(stack).split("&&"):
        part = part.strip().strip("()").strip()
        if not part:
            continue
        if match := _NEAR.fullmatch(part):
            near = match[1], float(match[2])
        elif match := _STAGE.fullmatch(part):
            if match[1] == quest:
                asks += (match[2], int(match[3])),
            elif match[2] != ">=" or int(match[3]):
                return None
        elif (match := _DONE.fullmatch(part)) and match[1] == quest:
            asks += (("<", ">=")[int(match[3])], int(match[2])),
        elif not (match := _ONCE.fullmatch(part)):
            return None
        elif match[2] == "1":
            if match[1] not in flags:
                return None
            place, radius, before = flags[match[1]]
            near, asks = (place, radius), asks + before
    return (*near, asks) if near else None


def read(script: str, quest: str) -> list[tuple[str, float, int, tuple[tuple[str, int], ...]]]:
    """(place, radius, stage it sets, conditions on the stage) for every spot this script waits for."""
    found: list[tuple[str, float, int, tuple[tuple[str, int], ...]]] = []
    flags: dict[str, tuple[str, float, tuple[tuple[str, int], ...]]] = {}  # set by coming near
    lines = _lines(script)
    for final in (False, True):  # a flag can be read above the line that sets it
        stack: list[str] = []
        for line in lines:
            if match := _IF.match(line):
                if match[1] == "if":
                    stack.append(match[2])
                elif stack:
                    stack[-1] = match[2]
                continue
            if line.startswith("else") and stack:
                stack[-1] = "else"  # which says nothing she could go by
                continue
            if line.startswith("endif"):
                stack = stack[:-1]
                continue
            if line.startswith("begin"):
                stack = []
                continue
            if not (held := _held(stack, quest, flags)):
                continue
            place, radius, asks = held
            if final and (sets := _SET.search(line)) and sets[1] == quest:
                found.append((place, radius, int(sets[2]), asks))
            elif not final and (flag := _FLAG.match(line)) and flag[2] == "1":
                flags[flag[1]] = place, radius, asks
    return list(dict.fromkeys(found))  # one place can set two stages


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[int, tuple[Spot, ...]]:
    buf = memoryview(master.read_bytes())
    scripts: dict[int, str] = {}
    quests: dict[int, tuple[str, int]] = {}
    for tag, form, record in E.group_records({b"SCPT", b"QUST"}, buf, 0, len(buf)):
        row = dict(E._subrecords(record))
        if tag == b"SCPT":
            scripts[form] = E._zstr(row.get(b"SCTX", b""))
        elif row.get(b"FULL") and len(row.get(b"SCRI", b"")) == 4:
            quests[form] = E._zstr(row.get(b"EDID", b"")).lower(), struct.unpack("<I", row[b"SCRI"])[0]
    wanted: dict[int, list[Any]] = {}
    for form, (name, script) in quests.items():
        if rows := read(scripts.get(script, ""), name):
            wanted[form] = rows
    places = _places(buf, {row[0] for rows in wanted.values() for row in rows})
    out = {}
    for form, rows in wanted.items():
        spots = [Spot(P.fmt_id(places[place][0]), places[place][1], places[place][2], radius, stage, asks)
                 for place, radius, stage, asks in rows if place in places]
        if spots:
            out[form] = tuple(spots)
    return out


def _places(buf: memoryview, names: set[str]) -> dict[str, tuple[int, tuple[float, float, float], int]]:
    """Where the things with these names stand. People and beasts walk about, and are left out."""
    out: dict[str, tuple[int, tuple[float, float, float], int]] = {}

    def walk(off: int, end: int, cell: int) -> None:
        while off + 20 <= end:
            if buf[off:off + 4] == b"GRUP":
                _, length, label, kind = E._GRP.unpack_from(buf, off)
                walk(off + 20, off + length, struct.unpack("<I", label)[0] if kind in (6, 8, 9, 10) else cell)
                off += length
                continue
            tag, length, flags, fid = E._REC.unpack_from(buf, off)
            body, off = off + 20, off + 20 + length
            if tag != b"REFR":
                continue
            row = dict(E._subrecords(E._record_data(buf, body, length, flags)))
            name = E._zstr(row.get(b"EDID", b"")).lower()
            if name in names and len(row.get(b"DATA", b"")) >= 12:
                out[name] = fid, struct.unpack_from("<3f", row[b"DATA"]), cell

    walk(20 + E._REC.unpack_from(buf, 0)[1], len(buf), 0)
    return out


# --- What she still has to go to ---

def stage_of(session: Any, form: int) -> int | None:
    """Where a quest stands: on the screen for the active one, in the last save for the rest."""
    from vibqa.play import quest_log

    obs = getattr(session, "cur", None) or {}
    if P.parse_hex_id(obs.get("active_quest")) == form and isinstance(obs.get("active_quest_stage"), int):
        return obs["active_quest_stage"]
    return quest_log.stages(getattr(session, "saved_journal", None)).get(form)


def _been(session: Any) -> dict[str, int]:
    """Spots she has come to, with the stage that waited for it. Kept with the storage state."""
    state = getattr(session, "_stash", None)
    home = state if isinstance(state, dict) else session.__dict__
    return home.setdefault("quest_spots_seen", {})


def open_stages(session: Any) -> list[tuple[int, str, int]]:
    """(quest, its title, where it stands) for those that have begun and are not over."""
    master = getattr(session, "quest_catalog", None)
    done = {str(t).casefold() for t in getattr(session, "completed_quests", None) or ()}
    over = getattr(getattr(session, "saved_journal", None), "done", ())
    return [(form, quest.title, stage) for form, quest in (master if isinstance(master, dict) else {}).items()
            if form not in over and quest.title.casefold() not in done
            and (stage := stage_of(session, form)) is not None]


def waiting(session: Any) -> list[tuple[str, Spot]]:
    """(title, spot) of the quests in the log that go on when she comes to a spot: the next one of each."""
    known = getattr(session, "quest_spots", None)
    if not isinstance(known, dict):
        return []
    been, out = _been(session), []
    for form, title, stage in open_stages(session):
        ahead = [s for s in known.get(form, ()) if s.waits(stage) and been.get(s.ref) != s.stage]
        out += [(title, s) for s in ahead if s.stage == min(a.stage for a in ahead)]
    return out


def rows(session: Any, term: str = "") -> list[dict[str, Any]]:
    """The spots as rows of a survey, all of them or those of the quest with this title."""
    obs, world = getattr(session, "cur", None) or {}, getattr(session, "world", None)
    cell, pos = P.fmt_id(P.parse_hex_id(obs.get("cell_id"))), obs.get("pos")
    if not cell or not pos or not hasattr(world, "spots"):
        return []
    term = " ".join(term.casefold().split())
    found = [(title, spot) for title, spot in waiting(session)
             if not term or " ".join(title.casefold().split()) == term]
    return world.spots([(KIND, title, spot.ref, spot.cell, spot.pos) for title, spot in found], cell, pos)


def how(session: Any, title: str) -> str | None:
    """Where this quest goes on, or None."""
    if not (hits := rows(session, title)):
        return None
    where = session.world.location_label(hits[0]["cell"], hits[0]["pos"])
    return f"It goes on once you get to a spot ({where}). travel with query \"{title}\" goes to that spot."


def told(session: Any, obs: dict[str, Any]) -> str | None:
    """She is close to such a spot. Notes those she stands at: what waited for her there has seen her."""
    cell, pos = obs.get("cell_id"), obs.get("pos")
    if not cell or not pos:
        return None
    near = []
    ahead = {(title, spot.ref): spot for title, spot in waiting(session)}
    for hit in rows(session) if ahead else ():
        spot = ahead.get((hit["name"], hit["ref"]))
        if spot is None or hit.get("getting_there") or not session.world.same_space(cell, hit["cell"]):
            continue
        left = math.dist(spot.pos, pos[:3]) - spot.radius
        if left < 0:
            _been(session)[spot.ref] = spot.stage
        elif left < CLOSE:
            near.append((left, hit["name"]))
    if not near:
        return None
    left, title = min(near)
    return (f"{title} goes on at a spot close by, about {max(1, round(left / 21.3))} m further on. "
            f"travel with query \"{title}\" goes there.")
