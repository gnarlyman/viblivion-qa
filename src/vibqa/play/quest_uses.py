"""Things that a quest wants her to use: a clue to examine, a lever, an altar (AI-793).

Three clues in Castle Chorrol tell who stole the portrait, and each counts only once she has examined it.
canvas_1 walked up to the Unusual Painting once and to the Paint Stained Carpet three times, "arrived", and
went on to the next place. What a thing does when it is used, and at which stage of which quest, stands in its
script.

A quest can want a spell cast as well. Sheogorath gave Veyra the power to summon Haskill: "Go ahead. Summon
him. He loves it." Veyra talked to both of them for two sessions, and had no way to do it. And a spell can be
for somebody else: Elara was given Lay Hands to lift the curse from Kellen.

And a quest can want something that she carries used on a thing. batch1_neutral_165 had the doll of
Desideratus Annius. The brazier in the bailey asks "Do you want to put the doll in the fire?", and it looked
for a furnace in another ruin, for a fire, and for ghosts to give the doll to.

And a chest can wait for a thing to be put into it. Eight of them stand in Fort Bulwark, and each gives back
what belongs in another.

And a thing can wait to be struck by spells (quests/struck.py)."""

from __future__ import annotations

import itertools
import math
import re
import struct
from collections.abc import Iterator
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play import quest_log, quest_spots, quest_things
from vibqa.play.quests import fated, struck
from vibqa.play.quests.memory import quest_memory

USED = {b"ACTI", b"CONT"}
CARRIED = quest_things.GOODS
ON_HER = 0  # the range of a spell that she casts on herself
SETTLES = 2 * P.SHIM_FPS  # frames until a spell has begun to work
ABOVE_THEM, TURNS, FACING = -20.0, 5, 4.0  # degrees up, so as to pass over people; turns at most; degrees off
TRIES = 3  # casts at somebody, who may step aside
SAID = 4  # of them that `how` names
POWERS = ("power", "lesser_power")  # the first of them works once a day
STRUCK_BACK = 5.0  # health lost at the thing that says a spell was the wrong one
BEGUN = ("==", ">=", ">")  # one of these says from which stage on. "Before stage 40" alone is always so
_HER = re.compile(r"isactionref\s+player(ref)?(\s*==\s*1)?|getactionref\s*==\s*player(ref)?")
_NOT_YET = re.compile(r"\w+\s*==\s*0|\w+\s*!=\s*1")  # a variable that starts at 0: not used before
_GIVES = re.compile(r"player\.addspell\s+\"?(\w+)", re.IGNORECASE)  # in what an answer sets off
_ON = re.compile(r"\bsetstage\s+(\w+)\s+(\d+)", re.IGNORECASE)
_SELF = re.compile(r"set\s+(\w+)\s+to\s+getself\s*$")
_IS_BUTTON = re.compile(r"(\w+)\s*==\s*(\d+)")
_IS_ONE = re.compile(r"(\w+)\s*==\s*(\w+)")
_MARK = re.compile(r"set\s+(\w+)\s+to\s+[1-9]\d*\s*$")
_CARRIES = re.compile(r"player\s*\.\s*getitemcount\s+\"?(\w+)\"?\s*(==|>=|>)\s*(\d+)")
_IN_IT = re.compile(r"(?<![.\w])getitemcount\s+\"?(\w+)\"?\s*(==|>=|>)\s*(\d+)")
_FILLS = re.compile(r"(?<![.\w])additem\s")  # with nobody before it: itself
_ELSEWHERE = re.compile(r"set\s+\w+\.\w+\s+to\b")
# The quest counts it, as one of several.
_COUNTED = re.compile(r"set\s+((\w+)\.\w+)\s+to\s+(?:[1-9]\d*\s*$|\(?\s*\1\s*\+)")
_PRESSED = re.compile(r"set\s+(\w+)\s+to\s+getbuttonpressed\b")
_DID, _DID_NOT = "done", "not done"  # conditions on the stages behind her, and not on where the quest stands


class Use(NamedTuple):
    ref: str
    kind: str
    name: str
    cell: int
    pos: tuple[float, float, float]
    stage: float  # the stage that using it sets. Endless when it only counts as one clue of several
    asks: tuple[tuple[str, int], ...]  # conditions on the stage, as (operator, stage)
    needs: tuple[tuple[str, int, str], ...] = ()  # (form, how many, name) of what she must carry for it
    answer: str = ""  # what to choose when it asks
    blows: tuple[str, ...] = ()  # the effects of the spells that have to strike it, in this order


class Gift(NamedTuple):
    """A spell that the quest or somebody's words give her, and that works by a script: the quest wants
    something with it."""
    form: str
    name: str
    stage: int  # the stage that comes with it, or that it waits for
    to: str = ""  # the one it is for. Empty when she casts it on herself
    area: int | None = None  # feet, when it works on somebody else and no script says on whom


class Taker(NamedTuple):
    """A chest that something goes on with once a certain thing lies in it."""
    ref: str
    base: str
    cell: str
    name: str
    things: tuple[tuple[str, str], ...]  # (form, name)


class Uses(NamedTuple):
    by_quest: dict[int, tuple[Use, ...]]
    react: frozenset[str]  # base IDs of the things with a name that do something when they are used
    reacting: frozenset[str] = frozenset()  # and the placed ones, for those that a plugin gives another base
    gifts: dict[int, tuple[Gift, ...]] = {}  # noqa: RUF012 - nobody writes to it
    takers: tuple[Taker, ...] = ()
    refills: frozenset[str] = frozenset()  # placed containers whose script puts things into them
    scrolls: tuple[struck.Scroll, ...] = ()  # in chests beside what waits for spells
    fates: dict[str, fated.Fate] = {}  # noqa: RUF012 - by base: who dies of one hit with a certain thing


def load(master: Path, plugins: E.Plugins = None) -> Uses:
    return _load(*E.active(master, plugins))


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


def _asks(stack: list[str], carried: list[tuple[str, int]] | None = None
          ) -> tuple[str, tuple[tuple[str, int], ...]] | None:
    """(quest, conditions on its stage) of a line that needs nothing else. None when it needs somebody's help
    or a choice between several: that is for her to weigh. What she has to carry goes to `carried`, and
    without that it is a None too."""
    quest, asks = "", ()
    for part in " && ".join(stack).split("&&"):
        part = part.strip().strip("()").strip()
        if carried is not None and (match := _CARRIES.fullmatch(part)) and (
                count := int(match[3]) + (match[2] == ">")):
            carried.append((match[1], count))
            continue
        if match := quest_spots._STAGE.fullmatch(part):
            ask = match[2], int(match[3])
        elif match := quest_spots._DONE.fullmatch(part):
            ask = (("<", ">=") if carried is None else (_DID_NOT, _DID))[int(match[3])], int(match[2])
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


def takes(script: str) -> set[str]:
    """The things that this container counts in itself to move a quest, or something else, on. One that it
    only gives back moves nothing but a variable of its own."""
    return {match[1] for stack, line in quest_spots._under(script)
            if quest_spots._SET.search(line) or _ELSEWHERE.match(line)
            for part in " && ".join(stack).split("&&")
            if (match := _IN_IT.fullmatch(part.strip().strip("()").strip()))
            and int(match[3]) + (match[2] == ">") > 0}


def stages(asks: tuple[tuple[str, int], ...]) -> tuple[tuple[str, int], ...]:
    """The same conditions, of where the quest stands alone."""
    return tuple(({_DID: ">=", _DID_NOT: "<"}.get(op, op), n) for op, n in asks)


Offer = tuple[str, float, tuple[tuple[str, int], ...], tuple[tuple[str, int], ...], str]


def offers(script: str) -> list[Offer]:
    """(quest, stage it sets, conditions on the stage, what she must carry as (thing, how many), what to
    answer) of a thing that takes a quest on when she uses it with something in her pack. The stage is endless
    when the quest only counts it: vanilla_new_knight_067 stood before the first of two pedestals with both
    bezoars, and walked up and down the tower for another way in."""
    found: list[Offer] = []
    counted: list[Offer] = []
    asked = []  # (conditions, the thing carried, answers) of each question it asks then
    waits = set()  # variables of its own that say it has asked: messageOn of the cooking pot in Border Watch
    for stack, line in _on_use(script):
        carried: list[tuple[str, int]] = []
        if count := _COUNTED.match(line):
            fresh = re.compile(rf"[(\s]*{re.escape(count[1])}\s*==\s*0[)\s]*")  # not counted yet
            held = _asks([part for part in " && ".join(stack).split("&&") if not fresh.fullmatch(part)],
                         carried)
            if held and carried and held[0] in ("", count[2]):
                counted.append((count[2], math.inf, held[1], tuple(carried), ""))
            continue
        held = _asks(stack, carried)
        if held is None or not carried:
            continue
        if (sets := quest_spots._SET.search(line)) and held[0] in ("", sets[1]):
            found.append((sets[1], int(sets[2]), held[1], tuple(carried), ""))
        elif line.startswith("messagebox") and len(says := re.findall(r'"([^"]*)"', line)) > 2:
            asked.append((held, tuple(carried), says[1:]))
        elif mark := _MARK.match(line):
            waits.add(mark[1])
    buttons = set(_PRESSED.findall("\n".join(quest_spots._lines(script)))) if asked else set()
    for stack, line in quest_spots._under(script) if buttons else ():
        if not (sets := quest_spots._SET.search(line)):
            continue
        parts = [part.strip().strip("()").strip() for part in " && ".join(stack).split("&&")]
        chosen = {int(m[2]) for part in parts if (m := _IS_BUTTON.fullmatch(part)) and m[1] in buttons}
        held = _asks([part for part in parts if part.split(" ", 1)[0] not in buttons | {"", *waits}], [])
        if len(chosen) != 1 or held is None or held[0] not in ("", sets[1]):
            continue
        for (quest, asks), carried, answers in asked:
            if quest in ("", sets[1]) and (n := next(iter(chosen))) < len(answers):
                found.append((sets[1], int(sets[2]), (*asks, *held[1]), carried, answers[n]))
    moved = {quest for quest, *_ in found}  # where a stage tells it, that says more
    return list(dict.fromkeys([*found, *(row for row in counted if row[0] not in moved)]))


@lru_cache(maxsize=2)
def _load(paths: E.Files, signature: str) -> Uses:
    scripts: dict[int, str] = {}
    quests: dict[str, tuple[int, int]] = {}
    things: dict[int, tuple[str, str, int]] = {}
    goods: dict[str, tuple[str, str]] = {}
    steps: dict[str, list[int]] = {}  # the stages of each quest
    plain: dict[int, tuple[str, int]] = {}  # (name, script) of things, with those that bear no name
    chests: dict[int, tuple[str, tuple[int, ...]]] = {}
    for tag, form, record in E.records(paths, {b"SCPT", b"QUST"} | USED | CARRIED):
        rows = list(E._subrecords(record))
        row = dict(rows)
        label = E._zstr(row.get(b"FULL", b"")).strip()
        if tag == b"QUST":
            steps[E._zstr(row.get(b"EDID", b"")).lower()] = sorted(
                struct.unpack("<H", data[:2])[0] for name, data in rows if name == b"INDX")
        elif tag == b"ACTI" and len(row.get(b"SCRI", b"")) == 4:
            plain[form] = label or struck.NAMELESS, struct.unpack("<I", row[b"SCRI"])[0]
        elif tag == b"CONT":
            chests[form] = label, tuple(struct.unpack_from("<I", data)[0] for name, data in rows
                                        if name == b"CNTO")
        script = struct.unpack("<I", row[b"SCRI"])[0] if len(row.get(b"SCRI", b"")) == 4 else 0
        if tag == b"SCPT":
            scripts[form] = E._zstr(row.get(b"SCTX", b""))
        elif not row.get(b"FULL"):
            continue
        elif tag == b"QUST":
            quests[E._zstr(row.get(b"EDID", b"")).lower()] = form, script
        elif tag in CARRIED:
            goods[E._zstr(row.get(b"EDID", b"")).lower()] = P.fmt_id(form), E._zstr(row[b"FULL"]).strip()
        elif script:
            things[form] = tag.decode(), E._zstr(row[b"FULL"]).strip(), script
    wanted = {form: rows for form, (_, _, script) in things.items()
              if (rows := [r for r in read(scripts.get(script, "")) if r[0] in quests])}
    offered = {form: rows for form, (_, _, script) in things.items()
               if (rows := [r for r in offers(scripts.get(script, ""))
                            if r[0] in quests and all(name in goods for name, _ in r[3])])}
    taking = {form: held for form, (kind, _, script) in things.items() if kind == "CONT" and (
        held := tuple(goods[name] for name in sorted(takes(scripts.get(script, ""))) if name in goods))}
    filled = {form for form, (kind, _, script) in things.items() if kind == "CONT" and any(
        _FILLS.match(line) for line in quest_spots._lines(scripts.get(script, "")))}
    waits = {form: (label, found) for form, (label, script) in plain.items()
             if (found := struck.read(scripts.get(script, ""))) and found.quest in quests
             and all(name in goods for name, _ in found.needs)}
    takers, refills = [], set()
    looks = {name: "\n".join(quest_spots._lines(scripts.get(script, ""))) for name, (_, script) in
             quests.items()}
    out: dict[int, tuple[Use, ...]] = {}
    react = {form for form, (kind, _, script) in things.items() if kind == "ACTI" and any(
        line not in ("activate", "return") for _, line in _on_use(scripts.get(script, "")))}
    reacting = set()
    used = react | filled | set(wanted) | set(offered) | set(taking)
    for base, ref, cell, record in E.standing(paths, used):
        row = dict(E._subrecords(record))
        if len(row.get(b"DATA", b"")) < 12:
            continue
        name, pos = E._zstr(row.get(b"EDID", b"")).lower(), struct.unpack_from("<3f", row[b"DATA"])
        kind, label, _ = things[base]
        if base in react:
            reacting.add(P.fmt_id(ref))
        if base in filled:
            refills.add(P.fmt_id(ref))
        if base in taking:
            takers.append(Taker(P.fmt_id(ref), P.fmt_id(base), P.fmt_id(cell or 0), label, taking[base]))
        for quest, stage, asks, mark in wanted.get(base, ()):
            # A variable of the thing's own counts when the script of the quest looks at it.
            if mark and not (name and re.search(rf"\b{name}\.{mark}\b", looks[quest])):
                continue
            form = quests[quest][0]
            out[form] = (*out.get(form, ()), Use(P.fmt_id(ref), kind, label, cell or 0, pos, stage, asks))
        for quest, stage, asks, carried, answer in offered.get(base, ()):
            form = quests[quest][0]
            out[form] = (*out.get(form, ()), Use(
                P.fmt_id(ref), kind, label, cell or 0, pos, stage, asks,
                tuple((goods[thing][0], count, goods[thing][1]) for thing, count in carried), answer))
    rooms, scrolls = set(), []
    for base, ref, cell, record in E.standing(paths, waits) if waits else ():
        label, found = waits[base]
        form, row = quests[found.quest][0], dict(E._subrecords(record))
        # Without a word on it in the script, it is what the last entry before that stage is about.
        asks = found.asks or ((">=", max((n for n in steps[found.quest] if n < found.stage), default=0)),)
        rooms.add(cell)
        out[form] = (*out.get(form, ()), Use(
            P.fmt_id(ref), "ACTI", label, cell or 0, struct.unpack_from("<3f", row[b"DATA"]), found.stage,
            asks, tuple((goods[name][0], count, goods[name][1]) for name, count in found.needs),
            blows=found.blows))
    for base, ref, cell, record in E.standing(paths, chests) if rooms else ():
        if cell in rooms:
            label, inside = chests[base]
            pos = struct.unpack_from("<3f", dict(E._subrecords(record))[b"DATA"])
            scrolls += [struck.Scroll(P.fmt_id(form), P.fmt_id(ref), label, pos, cell) for form in inside]
    return Uses(out, frozenset(map(P.fmt_id, react)), frozenset(reacting), _gifts(paths, quests, scripts),
                tuple(takers), frozenset(refills), tuple(scrolls), fated.load(paths, signature))


def _meant_for(script: str) -> str:
    """The one that this spell moves a quest on with, by the name in the scripts, or nothing."""
    own = {"getself"}
    for stack, line in quest_spots._under(script):
        if found := _SELF.match(line):
            own.add(found[1])
        elif _ON.search(line):
            for match in filter(None, (_IS_ONE.fullmatch(part.strip().strip("()").strip())
                                       for part in " && ".join(stack).split("&&"))):
                if len(who := {match[1], match[2]} - own) == 1 and own & {match[1], match[2]}:
                    return who.pop()
    return ""


def _waits_for(script: str) -> tuple[str, int] | None:
    """(quest, stage) of the one stage at which this spell does something."""
    for stack, _ in quest_spots._under(script):
        if (held := _asks(stack)) and len(held[1]) == 1 and held[1][0][0] == "==":
            return held[0], held[1][0][1]
    return None


def _people(paths: E.Files, names: set[str]) -> dict[str, str]:
    """Where these names of the scripts stand in the world, as references."""
    out = {}
    for _, flags, ref, _, _, read in E.placed(paths, {b"ACHR", b"ACRE"}) if names else ():
        name = E._zstr(dict(E._subrecords(read())).get(b"EDID", b"")).lower()
        if name in names and not flags & E.DELETED:
            out[name] = P.fmt_id(ref)
    return out


def _gifts(paths: E.Files, quests: dict[str, tuple[int, int]], scripts: dict[int, str]
           ) -> dict[int, tuple[Gift, ...]]:
    spells: dict[str, tuple[str, str, str, int | None]] = {}
    waits: dict[str, tuple[str, int]] = {}  # by its name in the scripts: who gives it may set no stage
    for _, form, record in E.records(paths, {b"SPEL"}):
        rows = list(E._subrecords(record))
        effects = [struct.unpack_from("<4s4I", data) for tag, data in rows
                   if tag == b"EFIT" and len(data) >= 20]
        row = dict(rows)
        if not row.get(b"FULL") or not any(e[0] == b"SEFF" for e in effects):
            continue
        spell = P.fmt_id(form), E._zstr(row[b"FULL"]).strip()
        edid = E._zstr(row.get(b"EDID", b"")).lower()
        does = [scripts.get(struct.unpack_from("<I", data)[0], "") for tag, data in rows
                if tag == b"SCIT" and len(data) >= 4]
        wait = next(filter(None, map(_waits_for, does)), None)
        if wait and all(e[4] == ON_HER for e in effects):
            spells[edid], waits[edid] = (*spell, "", None), wait
        elif all(e[0] == b"SEFF" and e[4] == ON_HER for e in effects):
            spells[edid] = *spell, "", None
        elif who := next(filter(None, map(_meant_for, does)), ""):
            spells[edid] = *spell, who, None
        elif all(e[4] != ON_HER for e in effects):
            spells[edid] = *spell, "", max(e[2] for e in effects)
    people = _people(paths, {who for _, _, who, _ in spells.values() if who})
    out: dict[int, tuple[Gift, ...]] = {}

    def given(script: str, stages: list[tuple[str, int]]) -> None:
        for name in map(str.lower, _GIVES.findall(script)):
            form, label, who, area = spells.get(name, ("", "", "", None))
            wanted = [waits[name]] if name in waits else stages
            for quest, stage in wanted if form and (not who or who in people) else ():
                if quest in quests:
                    form_of = quests[quest][0]
                    gift = Gift(form, label, stage, people.get(who, ""), area)
                    out[form_of] = tuple(dict.fromkeys((*out.get(form_of, ()), gift)))

    for tag, _, _, record in E.talk(paths):
        for name, data in E._subrecords(record) if tag == b"INFO" else ():
            if name == b"SCTX":
                script = "\n".join(quest_spots._lines(E._zstr(data)))
                given(script, [(quest.lower(), int(stage)) for quest, stage in _ON.findall(script)])
    for _, _, record in E.records(paths, {b"QUST"}):
        quest, stage = "", 0
        for name, data in E._subrecords(record):
            if name == b"EDID":
                quest = E._zstr(data).lower()
            elif name == b"INDX":
                stage = struct.unpack("<H", data[:2])[0]
            elif name == b"SCTX":
                given("\n".join(quest_spots._lines(E._zstr(data))), [(quest, stage)])
    # The statue of Sanguine gives her Stark Reality by its own script, in the breath that sets the stage.
    for script in scripts.values():
        if _GIVES.search(script):
            for _, rows in itertools.groupby(quest_spots._under(script), key=lambda row: tuple(row[0])):
                branch = "\n".join(line for _, line in rows)
                given(branch, [(quest.lower(), int(stage)) for quest, stage in _ON.findall(branch)])
    return out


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


def _shown(session: Any, form: int) -> bool:
    """Whether the game shows now where this quest stands. Then that counts, and not what she remembers."""
    obs = getattr(session, "cur", None) or {}
    return form in (getattr(getattr(session, "quest_updates", None), "quests", None) or ()) or (
        P.parse_hex_id(obs.get("active_quest")) == form and isinstance(obs.get("active_quest_stage"), int))


def _unmoved(session: Any, use: Use) -> bool:
    """Whether the game shows that the quest still waits for this one."""
    return any(use in _known(session).by_quest.get(form, ()) and _shown(session, form)
               and quest_spots.holds(use.asks, use.stage, stage)
               for form, _, stage in quest_spots.open_stages(session))


def to_strike(session: Any) -> list[tuple[str, Use]]:
    """(title, thing) of the quests in her log that go on once spells have struck it, with or without them."""
    known, been = _known(session), _been(session)
    return [(title, use) for form, title, stage in (quest_spots.open_stages(session) if known else ())
            for use in known.by_quest.get(form, ())
            if use.blows and quest_spots.holds(use.asks, use.stage, stage)
            and (_shown(session, form) or been.get(use.ref) != _mark(use))]


def _struck_with(session: Any, use: Use) -> bool:
    return not struck.lacking(session, use.blows) and all(
        _count(session, form) >= count for form, count, _ in use.needs)


def scrolls(session: Any, title: str) -> list[tuple[str, struck.Scroll]]:
    """(name, where) of the scrolls that she still lacks for what this quest wants struck."""
    return [hit for name, use in to_strike(session) if name.casefold() == title.casefold()
            for hit in struck.beside(session, use.blows, use.cell, _known(session).scrolls)]


def waiting(session: Any) -> list[tuple[str, Use]]:
    """(title, thing) of the quests in her log that go on when she uses it, as they stand now."""
    if not (known := _known(session)):
        return []
    been, done = _been(session), None
    out = [(title, use) for title, use in to_strike(session) if _struck_with(session, use)]
    for form, title, stage in quest_spots.open_stages(session):
        for use in known.by_quest.get(form, ()):
            if use.blows:
                continue
            if use.needs:
                done = quest_log.progress_now(session) if done is None else done
                if (use.stage != math.inf or been.get(use.ref) != _mark(use)) and _calls_for(
                        session, use, stage, done.get(form, (frozenset(),))[0]):
                    out.append((title, use))
            elif quest_spots.holds(use.asks, use.stage, stage) and been.get(use.ref) != _mark(use):
                out.append((title, use))
    return out


def _calls_for(session: Any, use: Use, stage: int, done: frozenset[int]) -> bool:
    """Whether she carries what it is for, and it still takes the quest on. The parts of a quest can be done
    in any order, so a later stage behind her says nothing. While she has the thing, it is not done."""
    if use.stage in done or not all(_count(session, form) >= count for form, count, _ in use.needs):
        return False
    return all((n in done) == (op == _DID) if op in (_DID, _DID_NOT)
               else quest_spots.holds(((op, n),), math.inf, stage) for op, n in use.asks)


def _count(session: Any, form: str) -> int:
    book = (getattr(session, "cur", None) or {}).get("possessions") or {}
    return sum(row.get("count") or 0 for row in book.get("items") or ()
               if P.fmt_id(P.parse_hex_id(row.get("id"))) == form)


def takers_here(session: Any) -> list[Taker]:
    """The chests of this place that wait for a thing, served or not."""
    cell = P.fmt_id(P.parse_hex_id((getattr(session, "cur", None) or {}).get("cell_id")))
    known = _known(session)
    return [taker for taker in (known.takers if known else ()) if taker.cell == cell]


def to_put_in(session: Any) -> list[tuple[Taker, str, str]]:
    """(chest, form, name) of what she carries and a chest in this place waits for."""
    return [(taker, form, name) for taker in takers_here(session)
            for form, name in taker.things if _count(session, form)]


def awaited(session: Any, ref: str) -> set[str]:
    """Names of the things that chests in this place wait for, so that they are worth taking out of `ref`.
    One that lies in such a chest stays there."""
    here = takers_here(session)
    return {name for title, _ in to_strike(session) for name, row in scrolls(session, title)
            if row.chest == ref} | (set() if any(taker.ref == ref for taker in here) else {
                name for taker in here for _, name in taker.things})


def refills(session: Any, ref: str) -> bool:
    """Whether a script puts new things into this container, however lately it was searched."""
    return bool((known := _known(session)) and ref in known.refills)


def due(session: Any, ref: str | None) -> Use | None:
    """What a quest wants with this thing now, or None."""
    return next((use for _, use in waiting(session) if use.ref == ref), None)


def _knows(session: Any, form: str) -> bool:
    book = (getattr(session, "cur", None) or {}).get("possessions") or {}
    return any(P.fmt_id(P.parse_hex_id(row.get("id"))) == form for row in book.get("spells") or ())


def gifts(session: Any) -> list[tuple[str, Gift]]:
    """(title, spell) of the quests in her log that gave her one to cast."""
    known = _known(session)
    if not known or not known.gifts:
        return []
    done = quest_log.progress_now(session)
    return [(title, gift) for form, title, _ in quest_spots.open_stages(session)
            for gift in known.gifts.get(form, ())
            if gift.stage in done.get(form, ((), {}))[0] and _knows(session, gift.form)]


def _asked_for(session: Any, title: str) -> Gift | None:
    """The spell that this quest waits for. Its journal names it. A mere reward stands in no entry. The entry
    after a spell for others tells how that went."""
    title = " ".join(title.casefold().split())
    stands = {name: stage for _, name, stage in quest_spots.open_stages(session)}
    for name, gift in gifts(session):
        if gift.area is not None and stands[name] != gift.stage:
            continue
        if " ".join(name.casefold().split()) == title and (
                gift.name.casefold() in quest_log.current(session, moved_on=True).get(name, "").casefold()):
            return gift
    return None


def to_cast(session: Any, what: str) -> Gift | None:
    """The spell of this name that a quest wants cast."""
    what = " ".join(what.casefold().split())
    return next((gift for _, gift in gifts(session) if gift.name.casefold() == what), None)


def to_read(session: Any, what: str) -> tuple[str, str] | None:
    """(form, name) of the scroll in her pack with this name, if it works on herself. What a script does is
    not told by the game data: such a scroll is there for its quest. Veyra stood in Aleswell with the one that
    makes its people visible again, and `cast` knew only spells."""
    what = " ".join(what.casefold().split())
    describe = getattr(getattr(session, "magic", None), "describe", lambda _: {})
    for row in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ():
        form = P.fmt_id(P.parse_hex_id(row.get("id")))
        known = (describe(form) or {}) if form and (row.get("count") or 0) > 0 else {}
        if known.get("kind") == "scroll" and known["name"].casefold() == what and all(
                e.get("range") == "self" and not e.get("hostile") for e in known.get("effects") or ()):
            return form, known["name"]
    return None


def to_herself(session: Any, what: str) -> tuple[str, str] | None:
    """(form, name) of the spell or power of this name that she knows and casts on herself. Urzara knew two
    spells to breathe under water. One was refused as no gift of a quest, the other was taken for a scroll.
    And Pilgrim's Grace, which the lookup of spells had shown to Veyra, was refused as unknown."""
    what = " ".join(what.casefold().split())
    describe = getattr(getattr(session, "magic", None), "describe", lambda _: {})
    for row in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("spells") or ():
        form = P.fmt_id(P.parse_hex_id(row.get("id")))
        known = (describe(form) or {}) if form else {}
        if known.get("kind") in ("spell", *POWERS) and str(known.get("name")).casefold() == what and (
                known.get("effects")) and all(
                e.get("range") == "self" and e.get("hostile") is False for e in known["effects"]):
            return form, known["name"]
    return None


CASTS = 2  # what her body does while a spell leaves her hand


def _casts(obs: dict[str, Any]) -> bool:
    """Whether a spell leaves her hand now. The magicka of a cheap one is back before the next look."""
    return (obs.get("body") or {}).get("act") == CASTS


def _read_out(session: Any, form: str, name: str, *, scroll: bool = True) -> dict[str, Any]:
    """Cast a scroll or a spell of hers on herself, and take the one she had in hand again: healing and
    fighting count on it."""
    from vibqa.play import combat_magic, powers

    kind = None if scroll else (session.magic.describe(form) or {}).get("kind")
    if kind == "power" and not powers.ready(session, form):
        return {"outcome": "recharging", "steps": 0, "frames": 0,
                "hint": f"{name} works once a day, and she has used it. Ask again a day later."}

    def stock() -> float:
        return _count(session, form) if scroll else session.cur.get("mp") or 0.0

    had = stock()
    own = P.fmt_id(P.parse_hex_id((session.cur.get("possessions") or {}).get("selected_spell")))
    chosen, steps, frames = combat_magic.select(session, name, scroll=scroll, power=kind in POWERS)
    if not chosen or session.cur.get("mode") != 1:
        return {"outcome": "unconfirmed_spell", "steps": steps, "frames": frames}
    threw = False
    for turn in (P.compile_action({"type": "press", "key": "cast"}, session.seq), None):
        obs = session.step(turn or P.TurnFile(session.seq, SETTLES, False), "quest_cast")
        steps, frames = steps + 1, frames + int(obs.get("frames_run") or 0)
        threw = threw or kind == "spell" and _casts(obs)
        if obs.get("mode") != 1:
            break  # the journal says what came of it
    # A cheap heal of somebody unhurt leaves no effect.
    spent = threw or stock() < had or any(
        e.get("active") and P.fmt_id(P.parse_hex_id(e.get("spell_id"))) == form
        for e in (session.cur.get("possessions") or {}).get("effects") or () if isinstance(e, dict))
    if spent and kind == "power":
        powers.used(session, form)
    more, ran = _in_hand_again(session, own if own != form else None)
    steps, frames = steps + more, frames + ran
    return {"outcome": "cast" if spent or session.cur.get("mode") != 1 else "cast_unconfirmed",
            "steps": steps, "frames": frames, "spell": name}


def _in_hand_again(session: Any, own: str | None) -> tuple[int, int]:
    """Take the spell that she had in hand before. Healing and fighting count on it. (steps, frames)"""
    from vibqa.play import combat_magic

    before = (session.magic.describe(own) or {}).get("name") if own else None
    return combat_magic.select(session, before)[1:] if before and session.cur.get("mode") == 1 else (0, 0)


def _whom(session: Any, gift: Gift, ref: str | None) -> tuple[str | None, int | None]:
    """On whom to cast it: (the one she names, or whom its quest points at here), or (nobody, the number of
    the marker) when it points at a place and the spell reaches far round it."""
    from vibqa.play import v3

    obs = session.cur
    there = {row["ref"] for row in P.nearby_raw(obs) if row["type"] == "NPC_" and not row.get("dead")}
    if ref:
        return ref if ref in there else None, None
    asks = {form for form, rows in _known(session).gifts.items() if gift in rows}
    marks = [(i, m) for i, m in enumerate(v3.markers_raw(obs)) if not m["door"]] if (
        P.parse_hex_id(obs.get("active_quest")) in asks) else []
    who = next((m["target"] for _, m in marks if m["target"] in there), None)
    return who, next((i for i, _ in marks), None) if who is None and _wide(gift) else None


def _wide(gift: Gift) -> bool:
    """Whether it reaches farther than she stands from the one or the place that it is for."""
    from vibqa.play import ranged, skills

    return (gift.area or 0) * ranged.FOOT > skills.MARKER_ARRIVE


def _cast_at(session: Any, gift: Gift, ref: str | None) -> dict[str, Any]:
    """Cast what works on others at one of them, once. Who they are is for her to say."""
    who, marker = _whom(session, gift, ref)
    if who is None and marker is None:
        return {"outcome": "gone", "steps": 0, "frames": 0,
                "hint": f"{gift.name} works on somebody else. Cast it with the ref of somebody alive nearby."}
    own = P.fmt_id(P.parse_hex_id((session.cur.get("possessions") or {}).get("selected_spell")))
    out = _over_heads(session, gift, who, marker) if _wide(gift) else throw(
        session, who, struck.Spell(gift.form, gift.name, scroll=False, touch=False))
    more, ran = _in_hand_again(session, own if own != gift.form else None)
    return {**out, "steps": out["steps"] + more, "frames": out["frames"] + ran, "spell": gift.name}


def _over_heads(session: Any, gift: Gift, who: str | None, marker: int | None) -> dict[str, Any]:
    """Cast it at the wall behind them. It works on those whom a straight line joins with the spot it strikes.
    Cast at one guest of Sanguine's dinner it took two of the five: the table was before the others."""
    from vibqa.play import combat_magic, skills, v3

    chosen, steps, frames = combat_magic.select(session, gift.name)

    def end(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": steps, "frames": frames, **more}

    def step(turn: P.TurnFile) -> None:
        nonlocal steps, frames
        turn.seq = session.seq
        frames += int(session.step(turn, "quest_cast").get("frames_run") or 0)
        steps += 1

    if not chosen or session.cur.get("mode") != 1:
        return end("unconfirmed_spell")
    target = v3.markers_raw(session.cur)[marker]["pos"] if who is None else None
    walk = skills.go_to(session, who) if who else skills.go_to_marker(session, marker)
    steps, frames = steps + int(walk.get("steps") or 0), frames + int(walk.get("frames") or 0)
    if walk["outcome"] not in ("arrived", "already_here"):
        return end(walk["outcome"], **{k: walk[k] for k in ("hint",) if k in walk})
    if who:
        if (them := skills._find(session.cur, who)) is None:
            return end("gone")
        target = them["pos"]
    for _ in range(TURNS):
        obs = session.cur
        turn = P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, target)
        up = ABOVE_THEM - (P.pitch_deg_of(obs) or 0.0)
        if max(abs(turn), abs(up)) < FACING:
            break
        lines, took = skills._mouse_lines(*P.look_counts(turn, up))
        step(P.TurnFile(session.seq, took + 2, False, lines))
    had = session.cur.get("mp") or 0.0
    step(P.compile_action({"type": "press", "key": "cast"}, session.seq))
    threw = _casts(session.cur)
    step(P.TurnFile(session.seq, SETTLES, False))
    spent = threw or session.cur.get("mode") != 1 or (session.cur.get("mp") or 0.0) < had
    return end("cast" if spent else "cast_unconfirmed")


def cast(session: Any, what: str, ref: str | None = None) -> dict[str, Any]:
    """The `cast` action: she casts the spell that a quest gave her for that, one that opens the lock before
    her, or one of her own or a scroll on herself. `ref`: on whom, if it works on others."""
    from vibqa.play import combat_magic, locks, skills

    if use := _at_thing(session, what):
        return _strike(session, use)
    if locks.called(session, what):
        return locks.cast(session, what)
    if (gift := to_cast(session, what)) is None:
        if spell := to_herself(session, what):
            return _read_out(session, *spell, scroll=False)
        if scroll := to_read(session, what):
            return _read_out(session, *scroll)
        wet = " Nobody casts at a distance while swimming." if skills.swimming(session.cur) else ""
        return {"outcome": "no_confirmed_spell", "steps": 0, "frames": 0,
                "hint": f"No open quest gave her a spell called {what}, and she has no spell or scroll "
                        "of that name for herself. She heals and fights by herself." + wet}
    if gift.area is not None:
        return _cast_at(session, gift, ref)
    if gift.to and skills._find(session.cur, gift.to) is None:
        return {"outcome": "gone", "steps": 0, "frames": 0,
                "hint": f"{gift.name} is for {_name(session, gift)}, who is not here. travel with that name "
                        "as query, and cast it there."}
    chosen, steps, frames = combat_magic.select(session, gift.name, power=True)
    if not chosen or session.cur.get("mode") != 1:
        return {"outcome": "unconfirmed_spell", "steps": steps, "frames": frames}
    if gift.to:
        return _lay_on(session, gift, steps, frames)
    for turn in (P.compile_action({"type": "press", "key": "cast"}, session.seq), None):
        obs = session.step(turn or P.TurnFile(session.seq, SETTLES, False), "quest_cast")
        steps, frames = steps + 1, frames + int(obs.get("frames_run") or 0)
        if obs.get("mode") != 1:
            break
    _been(session)[gift.form] = gift.stage
    return {"outcome": "cast", "steps": steps, "frames": frames, "spell": gift.name}


def _at_thing(session: Any, what: str) -> Use | None:
    """What waits to be struck, by its name or the title of its quest."""
    what = " ".join(what.casefold().split())
    return next((use for title, use in waiting(session)
                 if use.blows and what in (use.name.casefold(), title.casefold())), None)


def castable(session: Any, what: str) -> bool:
    from vibqa.play import locks

    return any(find(session, what) is not None for find in (
        to_cast, _at_thing, to_herself, to_read, locks.called))


def throw(session: Any, ref: str, with_it: struck.Spell) -> dict[str, Any]:
    """Take this spell or scroll in hand, go up to that thing, look at it and cast, once."""
    from vibqa.play import chores, combat_magic, skills

    chosen, steps, frames = combat_magic.select(session, with_it.name, scroll=with_it.scroll)

    def end(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": steps, "frames": frames, **more}

    def left() -> float:
        return _count(session, with_it.form) if with_it.scroll else session.cur.get("mp") or 0.0

    if not chosen or session.cur.get("mode") != 1:
        return end("unconfirmed_spell")
    if skills._target_ref(session.cur) != ref:
        walk = skills.go_to(session, ref)
        steps, frames = steps + int(walk.get("steps") or 0), frames + int(walk.get("frames") or 0)
        if walk["outcome"] not in ("arrived", "at_door"):
            return end(walk["outcome"], **{k: walk[k] for k in ("hint",) if k in walk})
    if (it := skills._find(session.cur, ref)) is None:
        return end("gone")
    had, threw = left(), False
    turns = [P.compile_action({"type": "press", "key": "cast"}, session.seq),
             P.TurnFile(session.seq, SETTLES, False)]
    if skills._target_ref(session.cur) != ref:
        _, lines, turning = chores.face(session, session.cur, it)
        turns.insert(0, P.TurnFile(session.seq, turning + 2, False, lines))
    for turn in turns:
        turn.seq = session.seq
        frames += int(session.step(turn, "quest_cast").get("frames_run") or 0)
        steps += 1
        threw = threw or not with_it.scroll and _casts(session.cur)  # batch1_neutral_230 struck with a Flare
    # A page of the journal says what came of it.
    return end("cast" if threw or session.cur.get("mode") != 1 or left() < had else "cast_unconfirmed")


def _strike(session: Any, use: Use) -> dict[str, Any]:
    """Go up to it and cast at it what it waits for, one after the other. A wrong one sets it back, and it
    strikes back at her."""
    steps = frames = 0
    done: list[str] = []
    hp = session.cur.get("hp")
    book = session.cur.get("possessions") or {}
    before = P.fmt_id(P.parse_hex_id(book.get("selected_spell")))

    def end(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": steps, "frames": frames, "spells": done, **more}

    for n, code in enumerate(use.blows, 1):
        if (with_it := struck.spell(session, code)) is None:
            return end("no_confirmed_spell", hint=f"She has nothing left for {struck.EFFECTS[code]}.")
        out = throw(session, use.ref, with_it)
        steps, frames = steps + out["steps"], frames + out["frames"]
        if out["outcome"] != "cast":
            return end(out["outcome"], **{k: out[k] for k in ("hint",) if k in out})
        if session.cur.get("mode") != 1:
            if n < len(use.blows):
                return end("menu_opened")
            _been(session)[use.ref] = _mark(use)
            done.append(with_it.name)
            return end("cast")  # the journal says that it is done
        done.append(with_it.name)
        if isinstance(hp, (int, float)) and (session.cur.get("hp") or 0) < hp - STRUCK_BACK:
            return end("hp_drop", hint="It struck back: that was the wrong one, or it did not reach it. It "
                                       "waits for the first one again.")
    more, ran = _in_hand_again(session, before)
    steps, frames = steps + more, frames + ran
    if _unmoved(session, use):
        return end("cast_unconfirmed", hint="The quest has not moved on: one of them missed, or came out of "
                                            "turn. All of them have to strike it again, from the first one.")
    _been(session)[use.ref] = _mark(use)
    return end("cast")


def _lay_on(session: Any, gift: Gift, steps: int, frames: int) -> dict[str, Any]:
    """Go up to the one it is for, look at them and cast. The spell is taken from her once it has worked."""
    from vibqa.play import chores, skills

    def end(outcome: str, **more: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": steps, "frames": frames, "spell": gift.name, **more}

    for _ in range(TRIES):
        walk = skills.go_to(session, gift.to)
        steps, frames = steps + int(walk.get("steps") or 0), frames + int(walk.get("frames") or 0)
        if walk["outcome"] != "arrived":
            return end(walk["outcome"], **{k: walk[k] for k in ("hint",) if k in walk})
        if (them := skills._find(session.cur, gift.to)) is None:
            return end("gone")
        _, lines, turning = chores.face(session, session.cur, them)
        press = P.compile_action({"type": "press", "key": "cast"}, session.seq)
        for turn in (P.TurnFile(session.seq, turning + 2, False, lines), press, None):
            if turn is None:
                turn = P.TurnFile(session.seq, SETTLES, False)
            turn.seq = session.seq
            obs = session.step(turn, "quest_cast")
            steps, frames = steps + 1, frames + int(obs.get("frames_run") or 0)
            if obs.get("mode") != 1:
                break
        if session.cur.get("mode") != 1 or not _knows(session, gift.form):
            return end("cast")
    return end("cast_unconfirmed", hint=f"{gift.name} did not reach {_name(session, gift)}.")


def _name(session: Any, gift: Gift) -> str:
    names = getattr(session, "names_index", None)
    return (names.name_of(gift.to, None) if names else None) or "the one the journal names"


def reacts(session: Any, base: str | None, ref: str | None = None) -> bool:
    """Whether this thing does something when it is used, whatever that is. Knights of the Nine gives the
    altar in Chorrol a base of its own: batch1_neutral_041 came to it ill, and left it uncured (AI-813)."""
    known = _known(session)
    return bool(base and known) and (base in known.react or base[:2] != "00" and ref in known.reacting)


def used(session: Any, ref: str) -> None:
    if (use := due(session, ref)) and (not use.needs or use.stage == math.inf):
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
    return [{**row, "name": found[row["ref"]][0], "examine": found[row["ref"]][1].name,
             **({"with": _with(use)} if (use := found[row["ref"]][1]).needs else {})}
            for row in world.spots([(use.kind, title, use.ref, use.cell, use.pos)
                                    for title, use in found.values()], cell, pos)]


def _with(use: Use) -> str:
    what = " and ".join(f"{count} {name}" if count > 1 else name for _, count, name in use.needs)
    return what + (f' (answer "{use.answer.capitalize()}")' if use.answer else "")


def _blows(session: Any, title: str, use: Use) -> str | None:
    """What has to strike it, and what she still lacks for that. None when a chest beside it has that."""
    where = session.world.location_label(P.fmt_id(use.cell), list(use.pos))
    what = f"It goes on once the {use.name} ({where}) is struck by {struck.said(use.blows)}, in this order"
    if _struck_with(session, use):
        return (f"{what}. She has a spell or scroll for each: travel with query \"{title}\" goes there and "
                "casts them.")
    if scrolls(session, title):
        return None
    short = [struck.EFFECTS[code] for code in struck.lacking(session, use.blows)] + [
        f"{count} {name}" for form, count, name in use.needs if _count(session, form) < count]
    return (f"{what}. She still lacks: {', '.join(short)}. Buy or find a spell or scroll that does only "
            "that, on touch or on a target.")


def _one_hit(session: Any, title: str) -> str | None:
    """Who dies of one hit with a thing that she carries for this quest."""
    known = _known(session)
    form = next((f for f, name, _ in quest_spots.open_stages(session) if name == title), None) if (
        known and known.fates) else None
    fate = next((f for f in known.fates.values() if f.quest == form and _count(session, f.form)), None) if (
        form is not None) else None
    return fate and (f"{fated.told(fate)} She has it with her. Go to them then, without a word, and attack: "
                     "she takes it in hand by herself.")


def how(session: Any, title: str) -> str | None:
    """What this quest wants her to use or cast, or None."""
    if gift := _asked_for(session, title):
        if _been(session).get(gift.form) == gift.stage:
            # Veyra summoned Haskill, and left Sheogorath without a word to look for ore.
            entry = quest_log.current(session, moved_on=True).get(title, "")
            return (f"She has cast {gift.name}. Now ask the one who wanted to see it, before anything else: "
                    f"only they can say how it goes on. The journal on it: {entry}")
        if gift.to:
            return (f"She was given {gift.name} for {_name(session, gift)}, and it goes on once she has cast "
                    f"it on them: travel to them, and there the action cast with item \"{gift.name}\".")
        if gift.area is not None:
            return (f"She was given {gift.name} for it, and it goes on once she has cast that on whom the "
                    f"journal names: the action cast with item \"{gift.name}\" and the ref of one of them.")
        return (f"She was given {gift.name} for it, and it goes on once she has cast that: the action cast "
                f"with item \"{gift.name}\", where she was told to. Then hear what is said.")
    if use := next((use for name, use in to_strike(session) if name == title), None):
        return _blows(session, title, use)
    if said := _one_hit(session, title):
        return said
    if not (hits := rows(session, title)):
        return None
    what = "; ".join(f"{hit['examine']} ({session.world.location_label(hit['cell'], hit['pos'])})"
                     for hit in hits[:SAID])
    if first := next((hit["with"] for hit in hits if "with" in hit), None):
        return (f"She carries what it takes: it goes on once she has used {first} on one of these: {what}. "
                f"travel with query \"{title}\" goes to the nearest one and uses it.")
    return (f"It goes on once you have used or examined: {what}. travel with query \"{title}\" goes to the "
            f"nearest one and uses it{', then travel again for the next' if len(hits) > 1 else ''}.")
