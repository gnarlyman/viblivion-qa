"""Spots a quest waits for her to come to, from the scripts of the quests (AI-391).

"Legacy Lost" goes on when the player is within 1,000 units of Weatherleah. Shara killed the three ogres
there, stopped at 1,031, and spent eighteen decisions on a journal that only said to go there. The survey
offered the map marker and the house, and neither is the point the script measures from.

A quest also points at one place in eight that has no name: a mark on the ground where somebody will stand. In
"Ulterior Motives" that is the meeting at 2 AM north of the Cursed Mine. rt_shara_52 waited for it at the door
of the mine, 7,500 units off, and then looked for a necromancer all over the land (AI-705).
"""

from __future__ import annotations

import math
import re
import struct
from collections.abc import Callable, Iterable, Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play import quest_guide, quest_targets, switches
from vibqa.play.quests import spoken
from vibqa.play.quests.memory import quest_memory
from vibqa.play.ui import memory as ui_memory

CLOSE = 6000.0  # units from which on she is told of a spot
KIND = "SPOT"  # of a row in a survey
ZONE = "trigzone01.nif"  # a box that nobody sees. Its script runs when she walks into it
THIN, LONG = 97.0 / 309.2, 207.5 / 309.2  # half its sides, as shares of the radius the model gives. A zone
# stands on any of them.
BODY = 100.0  # units above the floor that somebody reaches up into a zone with
NAMED = {b"CONT", b"ACTI", b"DOOR"}  # kinds of things with a name that a quest can point at
AIM = 300.0  # units round a place a quest points at
NAMELESS = {b"STAT", b"ACTI", b"CONT", b"LIGH", b"LVLC", b"SOUN"}  # kinds of things that may have no name
NODE = 600.0  # units from a zone to a path point that tells how high the floor is
LEVEL = 125.0  # units in height that are still the same floor
CALLS = 5  # visits to a place a quest points at, without any news, after which it is left alone
REST = 24.0  # game hours until she looks there again, and twice as many after each further look in vain
LONGEST = 168.0
BROKEN_LONGEST = 720.0  # 30 game days backoff for planner-confirmed broken quests
VISIT = 0.25  # game hours: who steps back into the place sooner is on the same visit
INSIDE, STEP = 0.6, 40.0  # how far into a spot she walks, as a share of its radius, and as well as she can
_IF = re.compile(r"(if|elseif)\b\s*(.*)")
_NEAR = re.compile(r"player\s*\.\s*getdistance\s+\"?(\w+)\"?\s*(?:<=?)\s*(\d+)")
_SET = re.compile(r"setstage\s+\"?(\w+)\"?[\s,]+(\d+)")
_STAGE = re.compile(r"getstage\s+\"?(\w+)\"?\s*(==|>=|<=|<|>|!=)\s*(\d+)")
_DONE = re.compile(r"getstagedone\s+\"?(\w+)\"?[\s,]+(\d+)\s*==\s*([01])")
_ONCE = re.compile(r"(\w+)\s*==\s*([01])")
_FLAG = re.compile(r"set\s+(\w+)\s+to\s+(-?\d+)\s*$")
_GONE = re.compile(r"player\s*\.\s*getitemcount\s+\"?(\w+)\"?\s*==\s*0")
_WALKS_WITH = re.compile(r"(\w+)\s*\.\s*getiscurrentpackage\s+\"?(\w+)\"?\s*==\s*1")
_WITH_HER = re.compile(r"(?!player\b)(\w+)\s*\.\s*getdistance\s+\"?(\w+)\"?\s*(?:<=?)\s*(\d+)")
AT_HER_SIDE = 1000.0  # units within which whoever has to be there too is with her
_OWN = re.compile(r"(\w+)\s*==\s*\d+")
_IS = ("==", "!=", ">", ">=", "<", "<=")
GET_STAGE = 58  # the function of a condition
CARRIED = {b"WEAP", b"ARMO", b"CLOT", b"MISC", b"BOOK", b"INGR", b"ALCH", b"KEYM", b"SLGM", b"APPA", b"SGST",
           b"LIGH", b"AMMO"}  # kinds of things that fit in the pack
_TREAD = re.compile(r"^begin\s+ontrigger(\s+player(ref)?)?$", re.M)
_PACE = "fquestdelaytime"  # how often a script looks, and nothing that happens


def holds(asks: tuple[tuple[str, int], ...], ahead: float, stage: int | None) -> bool:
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
    scene: bool = False  # it sets none, and only something begins: `stage` is then its place in the order
    zone: bool = False  # she has to stand in it, and `radius` is half its shorter side
    aim: bool = False  # the quest only points at it. Being there sets nothing, and `stage` is of no use
    leave: str = ""  # a thing that has to be out of her pack there
    who: str = ""  # somebody who has to be there with her
    speaks: bool = False  # and who has something to say there, and nowhere else
    named: str = ""  # what it points at has this name: a chest, a shrine, a lever or a door

    def waits(self, stage: int | None) -> bool:
        """Whether the quest stands where only her coming moves it."""
        return holds(self.asks, self.stage, stage)


class Records(E.IndexRecords):
    """Effective quest records, with the source slots for conditions and dialogue topics."""

    def __init__(self, files: tuple[Path, ...], groups: set[bytes]):
        super().__init__(files, groups)
        self.paths = files
        self.slots = [(0,)]
        self.owner: dict[int, int] = {}
        order = {p.name.casefold(): i for i, p in enumerate(files)}
        for i, buf in enumerate(self.files[1:], 1):
            start = E._REC.size + E._REC.unpack_from(buf, 0)[1]
            masters = [order[E._zstr(v).casefold()] for tag, v in E._subrecords(bytes(buf[E._REC.size:start]))
                       if tag == b"MAST"]
            slots = (*masters, i)
            self.slots.append(slots)
            # An override can refer to another plugin. Its high byte identifies the
            # original file, not the master list that its conditions were written against.
            for tag, _, fid, *_ in E.record_offsets(buf, start, len(buf), {b"QUST", b"DIAL", b"INFO"}):
                if tag in (b"QUST", b"INFO"):
                    self.owner[E._runtime_id(fid, slots)] = i

    def forms(self, groups: set[bytes]) -> Iterator[tuple[bytes, int, int, bytes]]:
        for tag, flags, fid, _, _, data in self.select(groups):
            if tag in groups and not flags & E.DELETED:
                yield tag, flags, fid, data

    def placed(self) -> Iterator[tuple[bytes, int, int, int, bytes]]:
        for tag, flags, fid, _, cell, data in self.select({b"CELL", b"WRLD", b"PGRD"}):
            if tag in (b"REFR", b"ACHR", b"ACRE", b"PGRD") and not flags & E.DELETED:
                yield tag, flags, fid, cell or 0, data


_GROUPS = NAMELESS | CARRIED | {b"SCPT", b"QUST", b"PACK", b"DOOR", b"CELL", b"WRLD", b"PGRD"}


Targets = dict[int, tuple[tuple[int, tuple[tuple[str, int], ...]], ...]]


class Locations(NamedTuple):
    spots: dict[int, tuple[Spot, ...]]
    aims: Targets
    gates: dict[int, int]


def locations(source: Records) -> Locations:
    targets = _aims(source)
    return Locations(_load(source, targets), targets, _gate_ends(source))


@lru_cache(maxsize=2)
def _locations(files: tuple[Path, ...], signature: str) -> Locations:
    return locations(Records(files, _GROUPS))


def load(master: Path, plugins: Iterable[str | Path] | None = None) -> dict[int, tuple[Spot, ...]]:
    files = E.load_order(master, plugins)
    return _locations(files, E.signature(files)).spots


def _lines(script: str) -> list[str]:
    return [re.sub(r";.*", "", line).strip().lower() for line in script.splitlines()]


def _held(stack: list[str], quest: str, flags: dict[str, Any], own: str = "") -> tuple[Any, ...] | None:
    """(place, radius, conditions on the stage) of the lines under these conditions. None when something else
    has to be so too: somebody at her side, a thing she carries, an earlier talk. `own`: a variable that may
    say anything, because these lines count on in it."""
    near, asks = None, ()
    for part in " && ".join(stack).split("&&"):
        part = part.strip().strip("()").strip()
        if not part or own and (match := _OWN.fullmatch(part)) and match[1] == own:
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


def _under(script: str) -> Iterator[tuple[list[str], str]]:
    """Each line that does something, and the conditions it stands under."""
    stack: list[str] = []
    for line in _lines(script):
        if match := _IF.match(line):
            if match[1] == "if":
                stack.append(match[2])
            elif stack:
                stack[-1] = match[2]
        elif line.startswith("else") and stack:
            stack[-1] = "else"  # which says nothing she could go by
        elif line.startswith("endif"):
            stack = stack[:-1]
        elif line.startswith("begin"):
            stack = []
        else:
            yield stack, line


def scenes(script: str, quest: str) -> list[tuple[str, float, int, tuple[tuple[str, int], ...]]]:
    """The same for spots where only a scene begins, at one stage of the quest, in the order of the script.

    Two rogue mages wait on the Gold Road for a merchant who has slept at Brina Cross. They set out when she
    comes to a mark on the road, and no stage says so. rt_shara_08 rode past them to Kvatch (AI-557)."""
    found: list[tuple[str, float, int, tuple[tuple[str, int], ...]]] = []
    for stack, line in _under(script):
        flag = _FLAG.match(line)
        if not flag or flag[1] == _PACE or not (held := _held(stack, quest, {}, flag[1])):
            continue
        place, radius, asks = held
        at = [n for op, n in asks if op == "=="]
        if at and all(place != p or at[0] != a[0][1] for p, _, _, a in found):
            before = sum(1 for *_, a in found if a[0][1] == at[0])
            found.append((place, radius, at[0] + 1 + before, (("==", at[0]),)))
    return found


def read(script: str, quest: str) -> list[tuple[str, float, int, tuple[tuple[str, int], ...]]]:
    """(place, radius, stage it sets, conditions on the stage) for every spot this script waits for."""
    found: list[tuple[str, float, int, tuple[tuple[str, int], ...]]] = []
    flags: dict[str, tuple[str, float, tuple[tuple[str, int], ...]]] = {}  # set by coming near
    for final in (False, True):  # a flag can be read above the line that sets it
        for stack, line in _under(script):
            if not (held := _held(stack, quest, flags)):
                continue
            place, radius, asks = held
            if final and (sets := _SET.search(line)) and sets[1] == quest:
                found.append((place, radius, int(sets[2]), asks))
            elif not final and (flag := _FLAG.match(line)) and flag[2] == "1":
                flags[flag[1]] = place, radius, asks
    return list(dict.fromkeys(found))  # one place can set two stages


def leaves(script: str, quest: str) -> list[tuple[str, float, int, tuple[tuple[str, int], ...], str]]:
    """The same for spots where a thing has to be out of her pack, with its name in the script.

    Four Everscamps follow whoever carries their staff, until it lies at the altar in Darkfathom Cave.
    batch1_knight stood there with it in the pack. That counted as having been there, so nothing led back,
    and the search for "Sheogorath" led to a door into another world, seven times (AI-796)."""
    found = []
    for stack, line in _under(script):
        parts = [part.strip().strip("()").strip() for part in " && ".join(stack).split("&&")]
        things = [match[1] for part in parts if (match := _GONE.fullmatch(part))]
        rest = [part for part in parts if not _GONE.fullmatch(part)]
        if len(things) == 1 and (sets := _SET.search(line)) and sets[1] == quest and (
                held := _held(rest, quest, {})):
            place, radius, asks = held
            found.append((place, radius, int(sets[2]), asks, things[0]))
    return found


def _stages_of(record: bytes) -> dict[int, tuple[tuple[str, int], ...]]:
    """The stages of each quest at which a record holds."""
    out: dict[int, tuple[tuple[str, int], ...]] = {}
    for tag, raw in E._subrecords(record):
        if tag in (b"CTDA", b"CTDT") and len(raw) >= 16:
            kind, limit, asks, quest = struct.unpack_from("<B3xfII", raw)
            if asks == GET_STAGE and not kind & 1 and kind >> 5 < len(_IS):
                out[quest] = (*out.get(quest, ()), (_IS[kind >> 5], int(limit)))
    return out


def company(script: str, quest: str, walks: dict[str, tuple[tuple[str, int], ...]]
            ) -> list[tuple[str, float, int, tuple[tuple[str, int], ...], bool, str]]:
    """The same for spots where somebody has to be with her, with a mark for a mere scene and their name.
    `walks`: the stages at which people follow which package of this quest.

    Modryn Oreyn says that Arpenia is deserted once she has come to its middle and he walks behind her. The
    spot at the entrance was the only one known. batch1_good_108 stood on that three times, turned back 180
    units short of the other one, and gave the search up (AI-907)."""
    found: list[tuple[str, float, int, tuple[tuple[str, int], ...], bool, str]] = []
    for stack, line in _under(script):
        parts = [part.strip().strip("()").strip() for part in " && ".join(stack).split("&&")]
        place = next((match[1] for part in parts if (match := _NEAR.fullmatch(part))), None)
        who, more, rest = set(), (), []
        for part in parts:
            if (match := _WALKS_WITH.fullmatch(part)) and match[2] in walks:
                who.add(match[1])
                more += walks[match[2]]
            elif (match := _WITH_HER.fullmatch(part)) and match[2] in (place, "player", "playerref"):
                who.add(match[1])
            else:
                rest.append(part)
        flag, sets = _FLAG.match(line), _SET.search(line)
        if len(who) != 1 or not (sets and sets[1] == quest or flag and flag[1] != _PACE) or not (
                held := _held(rest, quest, {}, flag[1] if flag else "")):
            continue
        place, radius, asks = held
        asks = tuple(dict.fromkeys(asks + more))
        at = next((n for op, n in asks if op == "=="), None)
        if sets:
            found.append((place, radius, int(sets[2]), asks, False, *who))
        elif at is not None:
            found.append((place, radius, at + 1, asks, True, *who))
    real = {(row[0], row[-1]) for row in found if not row[4]}
    return [row for row in dict.fromkeys(found) if not row[4] or (row[0], row[-1]) not in real]


def _load(source: Records, targets: Targets) -> dict[int, tuple[Spot, ...]]:
    scripts: dict[int, str] = {}
    quests: dict[int, tuple[str, int]] = {}
    boxes: dict[int, tuple[float, int]] = {}
    plain: set[int] = set()
    titled: dict[int, str] = {}
    walks: dict[int, dict[str, tuple[tuple[str, int], ...]]] = {}
    for tag, _, form, record in source.forms({b"SCPT", b"QUST", b"PACK"} | NAMELESS | NAMED):
        row = dict(E._subrecords(record))
        if tag == b"PACK":
            for quest, asks in _stages_of(record).items():
                walks.setdefault(quest, {})[E._zstr(row.get(b"EDID", b"")).lower()] = asks
            continue
        if tag in NAMELESS and not row.get(b"FULL"):
            plain.add(form)
        elif tag in NAMED and (name := E._zstr(row.get(b"FULL", b"")).strip()):
            titled[form] = name
        if tag == b"SCPT":
            scripts[form] = E._zstr(row.get(b"SCTX", b""))
        elif tag == b"ACTI":
            if not row.get(b"FULL") and len(row.get(b"SCRI", b"")) == len(row.get(b"MODB", b"")) == 4 and (
                    E._zstr(row.get(b"MODL", b"")).lower().endswith(ZONE)):
                boxes[form] = struct.unpack("<f", row[b"MODB"])[0], struct.unpack("<I", row[b"SCRI"])[0]
        elif tag == b"QUST" and row.get(b"FULL") and len(row.get(b"SCRI", b"")) == 4:
            quests[form] = E._zstr(row.get(b"EDID", b"")).lower(), struct.unpack("<I", row[b"SCRI"])[0]
    wanted: dict[int, list[Any]] = {}
    laid = {form: rows for form, (name, script) in quests.items()
            if (rows := leaves(scripts.get(script, ""), name))}
    named = {thing for rows in laid.values() for *_, thing in rows}
    things = {name: P.fmt_id(form)
              for _, _, form, record in (source.forms(CARRIED) if named else ())
              if (name := E._zstr(dict(E._subrecords(record)).get(b"EDID", b"")).lower()) in named}
    for form, (name, script) in quests.items():
        text = scripts.get(script, "")
        rows = [(*r, False) for r in read(text, name)] + [(*r, True) for r in scenes(text, name)]
        rows += [(*r, False, False, False, things[thing])
                 for *r, thing in laid.get(form, ()) if thing in things]
        for place, radius, stage, asks, scene, who in company(text, name, walks.get(form, {})):
            # A scene comes after those that the script begins at the same stage.
            later = sum(1 for r in rows if scene and r[4] and r[3][0] == ("==", stage - 1))
            rows.append((place, radius, stage + later, asks, scene, False, False, "", who))
        if rows:
            wanted[form] = rows
    lines_of = spoken.spots(E.talk(source.paths), {form: name for form, (name, _) in quests.items()})
    for form, lines in lines_of.items():
        wanted.setdefault(form, []).extend(
            (place, radius, stage, asks, False, False, False, "", who, True)
            for place, radius, stage, asks, who in lines)
    boxes = {form: box for form, box in boxes.items()
             if _TREAD.search("\n".join(_lines(scripts.get(box[1], ""))))}
    # A zone counts for a quest while the quest points at it, at one stage.
    pointed = {ref: (form, asks) for form, rows in targets.items() for ref, asks in rows
               if any(op == "==" for op, _ in asks)}
    aims = [(form, ref, asks) for form, rows in targets.items()
            for ref, asks in rows if asks]  # without a condition it is one of several, and which is not known
    places, zones, spots_of, people = _places(
        source, {row[0] for rows in wanted.values() for row in rows}, set(pointed), boxes,
        {ref for _, ref, _ in aims}, plain | set(titled),
        {row[8] for rows in wanted.values() for row in rows if len(row) > 8})
    out = {}
    for form, rows in wanted.items():
        spots = [Spot(P.fmt_id(places[place][0]), places[place][1], places[place][2], radius, *rest)
                 for place, radius, *rest in (
                     (*r[:8], people.get(r[8], ""), *r[9:]) if len(r) > 8 else r for r in rows)
                 if place in places]
        spots = [s for s in spots if s.who or not s.speaks]
        if spots:
            out[form] = tuple(spots)
    for ref, (pos, cell, radius) in zones.items():
        form, asks = pointed[ref]
        stage = next(n for op, n in asks if op == "==") + 1
        out[form] = (*out.get(form, ()), Spot(P.fmt_id(ref), pos, cell, radius, stage, asks, zone=True))
    for form, ref, asks in aims:
        if ref in spots_of and P.fmt_id(ref) not in {s.ref for s in out.get(form, ()) if not s.aim}:
            *at, base = spots_of[ref]
            if base not in titled or any(op == "==" for op, _ in asks):
                out[form] = (*out.get(form, ()), Spot(
                    P.fmt_id(ref), *at, AIM, 0, asks, aim=True, named=titled.get(base, "")))
    return out


def _places(source: Records, names: set[str | int], refs: set[int],
            boxes: dict[int, tuple[float, int]], aims: set[int], plain: set[int],
            company: set[str | int]) -> tuple[
        dict[str | int, tuple[int, tuple[float, float, float], int]],
        dict[int, tuple[tuple[float, float, float], int, float]],
        dict[int, tuple[tuple[float, float, float], int, int]], dict[str | int, str]]:
    """Where the things with these names stand. People and beasts walk about, and are left out. And the zones
    among `refs`, as (place on the floor, cell, half the shorter side). And those of `aims` that are among the
    `plain` things, with what they are. And the references of the people called as in `company`. A number in
    `names` is the thing itself, and one in `company` what somebody is one of: two of them are nobody."""
    people: dict[str | int, str] = {}
    bare: dict[int, tuple[tuple[float, float, float], int, int]] = {}
    out: dict[str | int, tuple[int, tuple[float, float, float], int]] = {}
    zones: dict[int, tuple[tuple[float, float, float], int, float]] = {}
    paths: dict[int, bytes] = {}
    for tag, _, fid, cell, record in source.placed():
        if tag == b"PGRD":
            paths[cell] = record
        if tag in (b"ACHR", b"ACRE") and company:
            row = dict(E._subrecords(record))
            if (name := E._zstr(row.get(b"EDID", b"")).lower()) in company:
                people[name] = P.fmt_id(fid)
            if len(row.get(b"NAME", b"")) == 4 and (base := struct.unpack("<I", row[b"NAME"])[0]) in company:
                people[base] = "" if base in people else P.fmt_id(fid)
        if tag != b"REFR":
            continue
        row = dict(E._subrecords(record))
        name = E._zstr(row.get(b"EDID", b"")).lower()
        if fid in aims and len(row.get(b"NAME", b"")) == 4 and len(row.get(b"DATA", b"")) >= 12 and (
                (base := struct.unpack("<I", row[b"NAME"])[0]) in plain):
            bare[fid] = struct.unpack_from("<3f", row[b"DATA"]), cell, base
        for key in (name, fid):
            if key in names and len(row.get(b"DATA", b"")) >= 12:
                out[key] = fid, struct.unpack_from("<3f", row[b"DATA"]), cell
        if fid in refs and len(row.get(b"NAME", b"")) == 4 and len(row.get(b"DATA", b"")) >= 12 and (
                box := boxes.get(struct.unpack("<I", row[b"NAME"])[0])):
            size = struct.unpack("<f", row[b"XSCL"])[0] if len(row.get(b"XSCL", b"")) == 4 else 1.0
            zones[fid] = struct.unpack_from("<3f", row[b"DATA"]), cell, box[0] * size

    for ref, (pos, cell, size) in zones.items():
        raw = dict(E._subrecords(paths.get(cell, b""))).get(b"PGRP", b"")
        near = [(math.dist(p, pos), p[2]) for at in range(0, len(raw) - 15, 16)
                if (p := struct.unpack_from("<3f", raw, at)) and math.dist(p, pos) <= NODE
                and pos[2] - size * LONG - BODY <= p[2] <= pos[2]]
        zones[ref] = (*pos[:2], min(near)[1] if near else pos[2]), cell, size * THIN
    return out, zones, bare, people


# --- What she still has to go to ---

def _stages(session: Any) -> dict[int, int]:
    """Where each quest stands: on the screen for the active one, in the last save for the rest."""
    from vibqa.play import quest_log

    if getattr(getattr(session, "quest_updates", None), "quests", None) is not None:
        return quest_log.stages_now(session)
    obs, out = getattr(session, "cur", None) or {}, quest_log.stages(getattr(session, "saved_journal", None))
    active = P.parse_hex_id(obs.get("active_quest"))
    if active is not None and isinstance(obs.get("active_quest_stage"), int):
        out[active] = obs["active_quest_stage"]
    return out


def _been(session: Any) -> dict[str, int]:
    """Spots she has come to, with the stage that waited for it. Kept with the storage state."""
    state = getattr(session, "_stash", None)
    if isinstance(state, dict):
        return state.setdefault("quest_spots_seen", {})
    return quest_memory(session).spots_seen


def open_stages(session: Any) -> list[tuple[int, str, int]]:
    """(quest, its title, where it stands) for those that have begun and are not over."""
    from vibqa.play import quest_log

    master = getattr(session, "quest_catalog", None)
    done = {str(t).casefold() for t in getattr(session, "completed_quests", None) or ()}
    over, stages = quest_log.over(session), _stages(session)
    return [(form, quest.title, stages[form])
            for form, quest in (master if isinstance(master, dict) else {}).items()
            if form in stages and form not in over and quest.title.casefold() not in done]


def carries(session: Any, form: str) -> bool:
    obs = getattr(session, "cur", None) or {}
    return any(P.fmt_id(P.parse_hex_id(item.get("id"))) == form and item.get("count")
               for item in (obs.get("possessions") or {}).get("items") or ())


def waiting(session: Any) -> list[tuple[str, Spot]]:
    """(title, spot) of the quests in the log that go on when she comes to a spot: the next one of each. What
    lies behind a thing that waits for spells comes after it: the way there is shut."""
    from vibqa.play import quest_uses

    known = getattr(session, "quest_spots", None)
    if not isinstance(known, dict):
        return []
    been, out = _been(session), []
    shut = {title: use.stage for title, use in quest_uses.to_strike(session)}
    for form, title, stage in open_stages(session):
        ahead = [s for s in known.get(form, ()) if not s.aim and s.waits(stage)
                 and (title not in shut or not s.scene and s.stage <= shut[title])
                 and (carries(session, s.leave) if s.leave else been.get(s.ref) != s.stage)]
        ahead = [s for s in ahead if not s.scene] or ahead
        out += [(title, s) for s in ahead if s.stage == min(a.stage for a in ahead)]
    return out


def aiming(session: Any) -> list[tuple[str, Spot]]:
    """(title, place) of the quests in the log that point at a place without a name as they stand now."""
    known = getattr(session, "quest_spots", None)
    ahead = {title for title, _ in waiting(session)}
    return [(title, s) for form, title, stage in (open_stages(session) if isinstance(known, dict) else ())
            for s in (*known.get(form, ()), *(() if title in ahead else _still(session, form)),
                      *_guided(form, stage)) if s.aim and not s.named and holds(s.asks, math.inf, stage)
            and not quest_targets.not_now(session, form, P.parse_hex_id(s.ref))]


def marked(session: Any) -> list[tuple[str, Spot]]:
    """(title, thing) of the quests in the log that point at one chest, shrine, lever or door by its name.
    The journal tells of "an old sack hidden in the bushes beneath the Great Oak", and at 60 stages of the
    game nothing else says which thing that is (AI-1178)."""
    known = getattr(session, "quest_spots", None)
    return [(title, s) for form, title, stage in (open_stages(session) if isinstance(known, dict) else ())
            for s in known.get(form, ()) if s.named and holds(s.asks, math.inf, stage)
            and not quest_targets.not_now(session, form, P.parse_hex_id(s.ref))
            and not quest_targets.finished_with(session, form, P.parse_hex_id(s.ref))]


def marks(session: Any, title: str) -> list[dict[str, Any]]:
    """Those of this quest as rows of a survey, if it points at nobody: people are asked first."""
    wanted = " ".join(title.casefold().split())
    known = {s.ref: s for name, s in marked(session) if " ".join(name.casefold().split()) == wanted}
    if not known or quest_targets.people(session, title):
        return []
    doors = getattr(session.world, "door_destination", lambda ref: None)
    return [{**row, "name": (name := known[row["ref"]].named),
             **({"type": "DOOR"} if doors(row["ref"]) is not None else {"examine": name})}
            for row in rows(session, title, marked)]


def mark(session: Any, title: str) -> str | None:
    """Everything that this quest points at by its name, or None. They may be for her to choose from."""
    if not (hits := marks(session, title)):
        return None
    if why := _unanswered(session, title):
        return f"Nothing happens there now: {why}."
    what = "; ".join(
        f"{hit['name']} ({session.world.location_label(hit['cell'], hit['pos'])})" for hit in hits)
    return f"It points at this now: {what}. travel with query \"{title}\" goes there."


WATCH = 1500.0  # units round a quest's place within which the people it is about are watched


def watched(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    """Whom to keep in sight from here: the nearest person that a quest speaks of whose place this is. The
    script of "A Rat Problem" asks whether the player sees Quill-Weave, and nobody sees behind them."""
    cell, pos = obs.get("cell_id"), obs.get("pos")
    stages = {title: (form, stage) for form, title, stage in open_stages(session)}
    if not cell or not pos:
        return None
    here = [stages[title] for title, s in aiming(session)
            if _off(s, pos) < WATCH and session.world.same_space(cell, P.fmt_id(s.cell))]
    return next((row for row in P.nearby_raw(obs) if row["type"] == "NPC_" and not row["dead"] and any(
        quest_guide.speaks_of(*at, session.name_of(row["ref"], row["base"])) for at in here)), None)


def _call(session: Any, obs: dict[str, Any]) -> None:
    """Count her visits to the places that quests point at, for each stage anew. "The Lady of Paranoia" broke
    in the game: its scene did not begin. batch1_neutral came back for it 16 times in 54 game hours, because
    each new plan knew nothing of the last one's visit. The one other quest in 160 recordings that took more
    than two visits moved on at the fourth."""
    from vibqa.play import quest_log

    book, hours = ui_memory.ledger(session).setdefault("quest_calls", {}), _hours(session)
    places = aiming(session) + marked(session)
    if not places and not book:
        return
    now = {title: stage for _, title, stage in open_stages(session)}
    entries = quest_log.current(session)
    for title in [t for t, call in book.items() if now.get(t) != call["stage"]]:
        del book[title]
    for title in dict.fromkeys(title for title, _ in places):
        entry = entries.get(title)
        here = any(_off(s, obs["pos"]) < max(s.radius, AIM) and session.world.same_space(
            obs["cell_id"], P.fmt_id(s.cell))
                   for name, s in places if name == title)
        call = book.get(title)
        if here and call is None:
            call = book[title] = {"stage": now[title], "times": 0, "at": -VISIT, "here": False,
                                  "entry": entry}
        elif call is not None and entry is not None:
            if call.get("entry") not in (None, entry):
                call.update(times=0, at=-VISIT, entry=entry, broken=False)
            elif call.get("entry") is None:
                call["entry"] = entry
        if here and not call["here"] and hours - call["at"] >= VISIT:
            call.update(times=call["times"] + 1, at=hours, entry=entry)
        if call:
            call["here"] = here


def reset_calls(session: Any, title: str) -> None:
    """Reset silent-spot visit counters for one quest after dialogue or scene progression."""
    book = ui_memory.ledger(session).get("quest_calls") or {}
    if call := book.get(title):
        call.update(times=0, at=-VISIT, broken=False)


def watch_scene(session: Any, title: str) -> str | None:
    """Active walkthrough watch/listen scene directive for `title`, if any."""
    for form, name, stage in open_stages(session):
        if name.casefold() == title.casefold():
            return quest_guide.watch_scene(form, stage, session=session)
    return None


def again(session: Any, title: str) -> None:
    """She walked to where it points although she stood there already. That is one more visit: Veyra did not
    leave the room of that scene any more, and set out for it time and again (batch1_neutral_159)."""
    call = (ui_memory.ledger(session).get("quest_calls") or {}).get(title)
    if call and call["here"] and (now := _hours(session)) - call["at"] >= VISIT:
        call.update(times=call["times"] + 1, at=now)


def broken(session: Any, title: str) -> None:
    """She stands where this quest points, and the planner says that the game is at fault. Veyra had said so
    of a scene, wanted to go on to another quest, and was held back three times (batch1_neutral_161)."""
    call = (ui_memory.ledger(session).get("quest_calls") or {}).get(title)
    if call and call["here"] and not _unanswered(session, title):
        call.update(times=max(CALLS, call["times"] + 1), at=_hours(session), broken=True)


def _hours(session: Any) -> float:
    state = getattr(session, "_stash", None)
    return float(state.get("hours") or 0.0) if isinstance(state, dict) else 0.0


def silent(session: Any, title: str) -> str | None:
    """Why this quest is left alone for now: she was where it points time and again, or has worked at it for
    long, and it did not move."""
    from vibqa.play import revisits

    return _unanswered(session, title) or revisits.worn(session, title)


def _unanswered(session: Any, title: str) -> str | None:
    """Why there is no use in going to where it points."""
    call = (ui_memory.ledger(session).get("quest_calls") or {}).get(title)
    if not call or call["times"] < CALLS:
        return None
    if not call.get("broken") and call["times"] < 2 * CALLS and watch_scene(session, title):
        return None
    cap = BROKEN_LONGEST if call.get("broken") else LONGEST
    rest = min(cap, REST * 2 ** min(call["times"] - CALLS, 10))
    if (since := _hours(session) - call["at"]) >= rest:
        return None
    return (f"you have been where it points and nothing came of it, time and again. Leave it alone, "
            f"do another quest, and look there again in {max(1, round(rest - since))} hours")


def _still(session: Any, form: int) -> Iterator[Spot]:
    """Spots that a script waited for at an earlier stage, and that the map still points at. Whoever fails
    Kynareth's trial goes back to the grove for it, and the stage of the quest stays at "failed" (AI-963)."""
    marks = (getattr(session, "quest_aims", None) or {}).get(form, ())
    for s in session.quest_spots.get(form, ()):
        for ref, asks in marks if not s.aim else ():
            if asks and P.fmt_id(ref) == s.ref:
                yield s._replace(asks=asks, aim=True)


def _guided(form: int, stage: int) -> Iterator[Spot]:
    """Where the guide has her stand now, for what no script and no map marks: a place to overhear a talk."""
    for ref, cell, pos in quest_guide.spots(form, stage):
        yield Spot(ref, pos, cell, AIM, 0, (), aim=True)


def aims(master: Path, plugins: Iterable[str | Path] | None = None) -> Targets:
    """What each quest is about, as (reference, conditions on its stage)."""
    files = E.load_order(master, plugins)
    return _locations(files, E.signature(files)).aims


def _aims(source: Records) -> Targets:
    out: Targets = {}
    for _, _, form, quest in source.forms({b"QUST"}):
        found: list[tuple[int, list[tuple[str, int]]]] = []
        for tag, raw in E._subrecords(quest):
            if tag == b"QSTA" and len(raw) >= 4:
                found.append((struct.unpack_from("<I", raw)[0], []))
            elif tag == b"CTDA" and found and len(raw) >= 16:
                kind, limit, asks, whose = struct.unpack_from("<B3xfII", raw)
                # Its variables are not read, and "or" is left out: then it counts as something she is after.
                if asks == GET_STAGE and whose == form and not kind & 1 and kind >> 5 < len(_IS):
                    found[-1][1].append((_IS[kind >> 5], int(limit)))
        if found:
            out[form] = tuple((ref, tuple(asks)) for ref, asks in found)
    return out


def aimed_at(session: Any) -> dict[int, str]:
    """What the quests in her log are about as they stand now: reference to title. "Close the gate outside
    Chorrol" is one gate, and eight others of the same name lie around that town (AI-567)."""
    known, out = getattr(session, "quest_aims", None), {}
    for form, title, stage in open_stages(session) if isinstance(known, dict) else ():
        for ref, asks in known.get(form, ()):
            if holds(asks, math.inf, stage) and not quest_targets.finished_with(
                    session, form, ref) and not quest_targets.not_now(session, form, ref):
                out.setdefault(ref, title)
    return out


def gate_ends(master: Path, plugins: Iterable[str | Path] | None = None) -> dict[int, int]:
    """Script of an Oblivion Gate to its variable that says the gate is closed for good."""
    files = E.load_order(master, plugins)
    return _locations(files, E.signature(files)).gates


def _gate_ends(source: Records) -> dict[int, int]:
    scripts, out = set(), {}
    for tag, _, form, record in source.forms({b"DOOR", b"SCPT"}):
        rows = list(E._subrecords(record))
        if tag == b"DOOR":
            row = dict(rows)
            if len(row.get(b"SCRI", b"")) == 4 and "Oblivion Gate" in E._zstr(row.get(b"FULL", b"")):
                scripts.add(struct.unpack("<I", row[b"SCRI"])[0])
            continue
        var = None
        for name, raw in rows:
            if name == b"SLSD" and len(raw) >= 4:
                var = struct.unpack_from("<I", raw)[0]
            elif name == b"SCVR" and E._zstr(raw).casefold() in ("closed", "destroyed"):
                out[form] = var
    return {form: var for form, var in out.items() if form in scripts and var is not None}


def closed_gates(session: Any) -> frozenset[int]:
    """Oblivion Gates that lead nowhere any more, by their scripts and by the mark of the game."""
    saved = getattr(session, "saved_journal", None)
    marked = getattr(saved, "destroyed", None) or frozenset()
    return (getattr(saved, "closed", None) or frozenset()) | (
        marked & (getattr(getattr(session, "world", None), "gates", None) or frozenset()))


TO_COME = "it is not there now: only a quest brings it, or clears what lies in its place"


def doors_to_come(session: Any) -> frozenset[int]:
    """Doors that only a quest brings and that are not there now, by the last save and by what is around her.
    Urzara walked 1.6 km to the Great Gate of Bruma, long before it opens, and stood in the snow."""
    there = getattr(getattr(session, "saved_journal", None), "there", None)
    if there is None:
        return frozenset()
    doors = (getattr(getattr(session, "world", None), "quest_doors", None) or frozenset()) | (
        switches.doors_out(session))
    around = {P.parse_hex_id(row["ref"]) for row in P.nearby_raw(getattr(session, "cur", None) or {})}
    return doors - there - around


def rows(session: Any, term: str = "",
         among: Callable[[Any], list[tuple[str, Spot]]] = waiting) -> list[dict[str, Any]]:
    """The spots as rows of a survey, all of them or those of the quest with this title."""
    obs, world = getattr(session, "cur", None) or {}, getattr(session, "world", None)
    cell, pos = P.fmt_id(P.parse_hex_id(obs.get("cell_id"))), obs.get("pos")
    if not cell or not pos or not hasattr(world, "spots"):
        return []
    term = " ".join(term.casefold().split())
    found = [(title, spot) for title, spot in among(session)
             if not term or " ".join(title.casefold().split()) == term]
    return world.spots([(KIND, title, spot.ref, spot.cell, spot.pos) for title, spot in found], cell, pos)


def in_here(session: Any) -> list[dict[str, Any]]:
    """Where her quests go on inside the building that she is in, as rows of a survey."""
    cell = P.fmt_id(P.parse_hex_id(session.cur.get("cell_id")))
    if not P.is_interior(session.cur) or not cell:
        return []
    return [row for row in (*rows(session), *rows(session, "", aiming))
            if session.world.same_space(cell, row["cell"]) and not silent(session, row["name"])]


def how(session: Any, title: str) -> str | None:
    """Where this quest goes on, or None."""
    if not (hits := rows(session, title)):
        return None
    where = session.world.location_label(hits[0]["cell"], hits[0]["pos"])
    if spot := next((s for name, s in waiting(session) if name == title and s.ref == hits[0]["ref"]
                     and s.speaks), None):
        return (f"{_whose(session, spot)} says what comes next only while standing at a spot ({where}). "
                f"travel with query \"{title}\" goes to that spot. Speak to them there.")
    if who := next((s.who for name, s in waiting(session) if name == title and s.ref == hits[0]["ref"]), ""):
        return (f"It goes on once you and {session.name_of(who, None) or 'your companion'} get to a spot "
                f"({where}). travel with query \"{title}\" goes to that spot.")
    thing = next((_called(session, spot) for name, spot in waiting(session)
                  if name == title and spot.ref == hits[0]["ref"] and spot.leave), None)
    if thing:
        return (f"It goes on once you leave {thing} at a spot ({where}). travel with query \"{title}\" "
                f"goes to that spot. There use drop with item \"{thing}\".")
    return f"It goes on once you get to a spot ({where}). travel with query \"{title}\" goes to that spot."


def _whose(session: Any, spot: Spot) -> str:
    return session.name_of(spot.who, None) or "Somebody"


def _speaker(session: Any, obs: dict[str, Any], title: str, spot: Spot) -> str | None:
    """What to do about somebody who speaks only at this spot, when she sees them or stands there herself.

    Whoever fights an enemy out of their reach never comes back to it by themselves. Savlian went for the
    archers on the wall, who rise again. In a lab he stood there again, and spoke, once she had been in
    another land and come back. A stay in the chapel had changed nothing."""
    row = next((r for r in obs.get("nearby") or () if P.fmt_id(P.parse_hex_id(r.get("ref"))) == spot.who
                and r.get("pos") and not r.get("dead")), None)
    name = _whose(session, spot)
    if row is None:
        return (f"{title}: {name} says what comes next only right here. Wait for them, or fetch them."
                if _off(spot, obs["pos"]) < spot.radius else None)
    if math.dist(spot.pos, row["pos"][:3]) < spot.radius:
        return f"{title}: {name} is where they say what comes next. Go to them and ask them now."
    away = f"{title}: {name} says what comes next only at a spot, and is not there now."
    if row.get("after") and row.get("can_reach") == 0:
        return (f"{away} They fight somebody whom they cannot reach, and that has no end. Go to another land "
                "for a moment, through a gate or by fast travel, and come back: a house is not far enough. "
                f"Then travel with query \"{title}\", straight to the spot.")
    return f"{away} Let them go there first. travel with query \"{title}\" goes to it."


def _called(session: Any, spot: Spot) -> str:
    return session.name_of(None, spot.leave) or spot.leave


def to_leave(session: Any, obs: dict[str, Any]) -> tuple[str, str] | None:
    """(title, thing) when she stands at a spot where a quest waits for this thing to leave her pack."""
    cell, pos = obs.get("cell_id"), obs.get("pos")
    if not cell or not pos:
        return None
    return next(((title, _called(session, spot)) for title, spot in waiting(session) if spot.leave
                 and session.world.same_space(cell, P.fmt_id(spot.cell))
                 and _off(spot, pos) < spot.radius), None)


def aim(session: Any, title: str) -> str | None:
    """The place without a name that this quest points at now, or None."""
    if not (hits := rows(session, title, aiming)):
        return None
    if why := _unanswered(session, title):
        return f"Nothing happens there now: {why}."
    where = session.world.location_label(hits[0]["cell"], hits[0]["pos"])
    scene = watch_scene(session, title)
    stay = (" Stay in this room and listen for the scripted scene before leaving." if scene else "")
    return f"It points at a spot now ({where}). travel with query \"{title}\" goes to that spot.{stay}"


def _off(spot: Spot, pos: Any) -> float:
    """How far she is from its middle. In a zone it does not matter how high the floor is, on the same one."""
    level = spot.zone and abs(spot.pos[2] - pos[2]) <= LEVEL
    return math.dist(spot.pos[:2], pos[:2]) if level else math.dist(spot.pos, pos[:3])


def within(session: Any, ref: str | None) -> float | None:
    """How near to its middle a walk to this spot has to come. A walk ends 110 units short of its goal, and
    the zone in the third chamber of Xedilian is 72 deep (AI-584)."""
    return next((max(STEP, INSIDE * spot.radius) for _, spot in waiting(session) if spot.ref == ref), None)


def told(session: Any, obs: dict[str, Any]) -> str | None:
    """She is close to such a spot. Notes those she stands at: what waited for her there has seen her."""
    cell, pos = obs.get("cell_id"), obs.get("pos")
    if not cell or not pos:
        return None
    _call(session, obs)
    near = []
    ahead = {(title, spot.ref): spot for title, spot in waiting(session)}
    for (title, _), spot in ahead.items():
        if spot.speaks and session.world.same_space(cell, P.fmt_id(spot.cell)) and (
                says := _speaker(session, obs, title, spot)):
            return says
    # Ways are dear: those to every quest of the land took most of a second before each decision.
    close = {title for (title, _), spot in ahead.items() if _off(spot, pos) - spot.radius < CLOSE
             and session.world.same_space(cell, P.fmt_id(spot.cell))}
    for hit in rows(session, among=lambda _: [x for x in waiting(session) if x[0] in close]) if close else ():
        spot = ahead.get((hit["name"], hit["ref"]))
        if spot is None or hit.get("getting_there") or not session.world.same_space(cell, hit["cell"]):
            continue
        left = _off(spot, pos) - spot.radius
        if left < 0 and spot.speaks:
            continue  # only the talk takes it on
        if left < 0:
            if spot.leave:
                thing = _called(session, spot)
                return f"{hit['name']} goes on when you leave {thing} right here: drop with item \"{thing}\"."
            if spot.who and not any(r["ref"] == spot.who and r["dist"] <= AT_HER_SIDE
                                    for r in P.nearby_raw(obs)):
                name = session.name_of(spot.who, None) or "your companion"
                return (f"{hit['name']} goes on right here once {name} is with you. Wait for them, or "
                        "fetch them.")
            _been(session)[spot.ref] = spot.stage
        elif left < CLOSE:
            near.append((left, hit["name"]))
    if not near:
        return None
    left, title = min(near)
    return (f"{title} goes on at a spot close by, about {max(1, round(left / 21.3))} m further on. "
            f"travel with query \"{title}\" goes there.")
