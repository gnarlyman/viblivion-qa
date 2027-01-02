"""Things a quest waits for her to have, from the scripts of the quests and of the things (AI-495).

"I need to search Falcar's quarters for any sign of his recommendation letter." onward_try_047 opened seven
chests, cupboards and desks there, went off to pick flowers, came back by the map and began again. The quest
goes on when she has the black soul gem from one chest of drawers, and that belongs to the guild's officers:
the crosshair said theft, and she left it alone each time. Nobody told her that this was the one.

Some things are asked for only in a conversation: Garrus wants the Suspicious Letter in the conditions of his
line, and no script has a word about it (AI-823).

And some are only marked. "Recover the Totem Head from the goblins in Timberscar Cave": the thing is called
Goblin Totem Staff. batch1_neutral_217 went in twice, looked for a Totem Head and left (AI-1176).

And some are to be used somewhere. The cooking pot in Border Watch asks whoever carries the Olroy Cheese
whether to put it in, and until then nobody hears of it."""

from __future__ import annotations

import json
import math
import re
import struct
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, NamedTuple

from vibqa.play import alignment, commerce, quest_spots, sunken, whereabouts
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.combat.memory import combat_memory
from vibqa.play.quests.memory import quest_memory
from vibqa.play.state.memory import world_memory

GOODS = {b"MISC", b"BOOK", b"WEAP", b"ARMO", b"CLOT", b"KEYM", b"ALCH", b"INGR", b"SLGM", b"APPA", b"LIGH"}
PEOPLE = {b"NPC_", b"CREA"}
HOLDERS = {b"CONT"} | PEOPLE
KNOWN = 3  # places of one thing she can get to. With more of them it lies about everywhere
MOST = 12  # placed ones of a thing worth looking at. The rooms with everything in them, for tests, count too
LOOKS = 500  # answers kept: some twenty quests, on the last floors she was on
GET_STAGE, ITEM_COUNT = 58, 47  # conditions of a line of dialogue
_OR, _OF_HER, _GLOBAL = 1, 2, 4  # flags of a condition: or the next, of the player, named value
_NOW_AND_THEN = 0x26  # flags of a line that is not always said: random, once, the last of the random ones
QUEST_ITEM = 0x400  # the flag of a thing that the game keeps for a quest
CALM = 5  # aggression of those who start no fight. For most people it is this
COUNTERS = (53, 79)  # and those on a variable that a script or a quest keeps
OFF = 0x800  # the flag of a placed thing that is not there at first
UNSEEN = "It is somebody else's. This quest is worth the theft to you, but only while nobody sees it."
_IS = ("==", "!=", ">", ">=", "<", "<=")
_ELSE = "else of "  # before a condition that does not hold, for the lines after its `else`
_HAS = re.compile(r"player\s*\.\s*getitemcount\s+\"?(\w+)\"?\s*(==|>=|>)\s*(\d+)")
_SETS = re.compile(r"setstage\s+\"?(\w+)\"?[\s,]+(\d+)")
_COUNTS = re.compile(r"set\s+(?:(\w+)\.)?(\w+)\s+to\s+\(?\s*(?:\w+\.)?\2\s*\+\s*1\s*\)?")
_REACHES = re.compile(r"(?:(\w+)\.)?(\w+)\s*(?:>=|==)\s*(\d+)")
_GIVES = re.compile(r"(\w+)\"?\s*\.\s*setownership[\s,]+\"?(\w+)")
_PUTS = re.compile(r"(\w+)\"?\s*\.\s*additem\s+\"?(\w+)")


class Place(NamedTuple):
    ref: str
    holder: str  # the name of the chest or the person that has it, or "" for a thing that lies there
    pos: tuple[float, float, float]
    cell: int
    person: bool = False
    later: bool = False  # switched off until its quest puts it there
    put: tuple[int, ...] = ()  # (quest, its stage) from which on a script puts the thing in here


class Way(NamedTuple):
    """Anything that takes a quest on: a line of dialogue, a death, a door, or a thing."""
    stage: int
    asks: tuple[tuple[str, int], ...]
    form: str = ""  # the thing it needs
    hidden: bool = False  # it waits for more, which only a script keeps count of
    behind: tuple[tuple[tuple[str, int], ...], ...] = ()  # when another line of its topic is said instead
    murder: bool = False  # somebody who starts no fight has to die for it

    def waits(self, stage: int | None) -> bool:
        return quest_spots.holds(self.asks, self.stage, stage) and not any(
            quest_spots.holds(asks, self.stage, stage) for asks in self.behind)


class Line(NamedTuple):
    """A line of dialogue that takes a quest on."""
    quest: str
    stage: int
    asks: tuple[tuple[str, int], ...]
    hidden: bool
    behind: tuple[tuple[tuple[str, int], ...], ...]
    at: tuple[tuple[int, str, int], ...]  # the same as `asks`, with the quest each one is about
    things: tuple[tuple[int, int], ...]  # (thing, how many) that she must have to hear it


class Thing(NamedTuple):
    form: str
    name: str
    count: int
    stage: int  # the stage that having it sets
    asks: tuple[tuple[str, int], ...]
    places: tuple[Place, ...]
    collection: bool = False  # each part is required, even after another has been found
    carriers: tuple[str, ...] = ()  # kinds of people and creatures that have it on them
    seller: str = ""  # the merchant whose chest it is in
    used: bool = False  # on something whose script says from which stage on

    def waits(self, stage: int | None) -> bool:
        return quest_spots.holds(self.asks, self.stage, stage)


def ways(script: str) -> set[tuple[str, int, tuple[tuple[str, int], ...], str]]:
    """(quest, stage it sets, conditions on the stage before that, thing it needs) for all this script does,
    whatever else has to be so: somebody dead, a talk, a door opened."""
    found, stack = set(), []
    for line in quest_spots._lines(script):
        if match := quest_spots._IF.match(line):
            if match[1] == "if":
                stack.append(match[2])
            elif stack:
                stack[-1] = match[2]
        elif line.startswith("else") and stack:
            stack[-1] = "else"
        elif line.startswith(("endif", "begin")):
            stack = stack[:-1] if line.startswith("endif") else []
        elif sets := _SETS.search(line):
            text = " && ".join(stack)
            asks = tuple((op, int(n)) for name, op, n in quest_spots._STAGE.findall(text) if name == sets[1])
            thing = _HAS.search(text)
            found.add((sets[1], int(sets[2]), asks, thing[1] if thing else ""))
    return found


def _deaths(script: str) -> str:
    """The part of a script that runs when the one who has it dies."""
    kept, dying = [], False
    for line in quest_spots._lines(script):
        if line.startswith("begin"):
            dying = line.split()[1:2] == ["ondeath"]
        if dying:
            kept.append(line)
    return "\n".join(kept)


def read(script: str, quest: str = "") -> list[tuple[str, str, int, int, tuple[tuple[str, int], ...]]]:
    """(quest, thing, how many, stage it sets, conditions on the stage before that). The thing is "" for the
    one that has this script. Of a quest's own script only what it says about itself."""
    found, stack, taking = [], [], False
    for line in quest_spots._lines(script):
        if match := quest_spots._IF.match(line):
            if match[1] == "if":
                stack.append(match[2])
            elif stack:
                stack[-1] = match[2]
        elif line.startswith("else") and stack:
            stack[-1] = f"{_ELSE}{stack[-1]}"
        elif line.startswith("endif"):
            stack = stack[:-1]
        elif line.startswith("begin"):
            stack, taking = [], bool(re.match(r"begin\s+onadd\s+player\b", line))
        elif (sets := _SETS.search(line)) and (quest == sets[1] or not quest and taking):
            row = _under(stack, sets[1], own=not quest)
            if row is not None:
                found.append((sets[1], *row[:2], int(sets[2]), row[2]))
    return list(dict.fromkeys(found))


def _under(stack: list[str], quest: str, own: bool) -> tuple[str, int, tuple[tuple[str, int], ...]] | None:
    """What she must have for the lines under these conditions, or None when they ask for more than that."""
    thing, count, asks = "", 1, ()
    for part in " && ".join(row for row in stack if not row.startswith(_ELSE)).split("&&"):
        part = part.strip().strip("()").strip()
        if not part or (match := quest_spots._ONCE.fullmatch(part)) and match[2] == "0":
            continue
        if match := _HAS.fullmatch(part):
            if thing or match[2] == "==" and match[3] == "0":
                return None
            thing, count = match[1], int(match[3]) + (match[2] == ">")
        elif (match := quest_spots._STAGE.fullmatch(part)) and match[1] == quest:
            asks += (match[2], int(match[3])),
        elif (match := quest_spots._DONE.fullmatch(part)) and match[1] == quest:
            asks += (("<", ">=")[int(match[3])], int(match[2])),
        else:
            return None
    # Who has two of them does not have exactly one: so the script of the Enchanted Bezoar gets to the second.
    for row in stack:
        if row.startswith(_ELSE) and ("||" in row or not any(
                (had := _HAS.fullmatch(part.strip().strip("()").strip())) and had[1] == thing
                and had[2] == "==" and int(had[3]) < count for part in row[len(_ELSE):].split("&&"))):
            return None
    return (thing, max(1, count), asks) if thing or own else None


def _put_by(script: str) -> Iterable[tuple[str, str, str, int]]:
    """(chest, thing, quest, its stage) for what this script puts into a chest once that quest is so far.
    Without a stage it only puts back what she had, or gives something to somebody."""
    for stack, line in quest_spots._under(script):
        if put := _PUTS.search(line):
            at = [(name, int(n)) for name, op, n in quest_spots._STAGE.findall(" && ".join(stack))
                  if op in ("==", ">=")]
            if len(at) == 1:
                yield put[1], put[2], *at[0]


def _collections(goods: dict[str, tuple[int, str, int]], kept: set[int],
                 scripts: dict[int, str], quests: dict[str, tuple[int, int]]
                 ) -> Iterable[tuple[int, int, str, int, tuple[tuple[str, int], ...]]]:
    """An item's script sets a quest flag on pickup. The quest advances once all flags are set.
    Require positive tests for the item itself and resolve every condition on the stage change."""
    flags: dict[tuple[str, str], set[tuple[int, str]]] = {}
    for name, (fid, label, script) in goods.items():
        if fid not in kept or not script:
            continue
        for stack, line in quest_spots._under(scripts.get(script, "")):
            if not (match := re.fullmatch(r"set\s+(\w+)\.(\w+)\s+to\s+1", line)):
                continue
            if any((test := _HAS.fullmatch(c.strip("() "))) and test[1] == name
                   and (test[2], test[3]) in {(">=", "1"), (">", "0")} for c in stack):
                flags.setdefault((match[1], match[2]), set()).add((fid, label))

    for name in sorted({q for q, _ in flags} & quests.keys()):
        quest, script = quests[name]
        for stack, line in quest_spots._under(scripts.get(script, "")):
            if not (change := _SETS.fullmatch(line)) or change[1] != name:
                continue
            parts, asks = [], []
            for term in " && ".join(stack).split("&&"):
                term = term.strip("() ")
                if (at := quest_spots._STAGE.fullmatch(term)) and at[1] == name:
                    asks.append((at[2], int(at[3])))
                elif (flag := quest_spots._ONCE.fullmatch(term)) and flag[2] == "1" and (
                        len(matches := flags.get((name, flag[1]), set())) == 1):
                    parts.append(next(iter(matches)))
                else:
                    break
            else:
                if len(parts) > 1:
                    for fid, label in parts:
                        yield quest, fid, label, int(change[2]), tuple(asks)


def _counted(goods: dict[str, tuple[int, str, int]], scripts: dict[int, str],
             quests: dict[str, tuple[int, int]]
             ) -> list[tuple[int, int, str, int, int, tuple[tuple[str, int], ...]]]:
    """The same for a quest that only counts how many of them she has got, and waits for the last one, with
    how many of each. The thing raises the count as she gets it, or the quest does. Urzara bought eight of
    nine rooms for Battlehorn Castle, and nothing said that the bedroom was missing."""
    owner = {script: name for name, (_, script) in quests.items() if script}
    taken: dict[int, list[tuple[int, str]]] = {}
    for fid, label, script in goods.values():
        if script and "onadd" in scripts.get(script, "").lower():
            taken.setdefault(script, []).append((fid, label))
    counts: dict[tuple[str, str], list[tuple[int, str, int]]] = {}
    lines = [(owner.get(ident, ""), ident, " && ".join(stack), line) for ident, text in scripts.items()
             if ident in taken or ident in owner for stack, line in quest_spots._under(text)]
    nested = []  # Frostcrag Spire counts its two candles, and then the pair of them as one of five
    for quest, ident, under, line in lines:
        if match := _COUNTS.fullmatch(line):
            key, thing = (match[1] or quest, match[2]), _HAS.search(under)
            parts = taken.get(ident) or ([goods[thing[1]][:2]] if thing and thing[1] in goods else [])
            counts.setdefault(key, []).extend((*part, 1) for part in parts)
            nested += [(key, (of or quest, name), int(n)) for of, name, n in _REACHES.findall(under)
                       if not parts]
    for key, inner, least in nested:
        if len(parts := counts.get(inner, [])) == 1:
            counts[key].append((*parts[0][:2], least))
    found = set()
    for quest, _, under, line in lines:
        if (change := _SETS.fullmatch(line)) and change[1] in quests:
            asks = tuple((op, int(n)) for name, op, n in quest_spots._STAGE.findall(under)
                         if name == change[1])
            for of, variable, least in _REACHES.findall(under):
                parts = counts.get((of or quest, variable), [])
                if 1 < len(parts) <= int(least):  # of more than that it is not known which she can leave
                    found.update((quests[change[1]][0], *part, int(change[2]), asks) for part in parts)
    return sorted(found)


class Needs(NamedTuple):
    things: tuple[Thing, ...]
    ways: tuple[Way, ...] = ()


class QuestData(NamedTuple):
    needs: dict[int, Needs]
    items: frozenset[str]
    names: frozenset[str]
    locations: quest_spots.Locations


def _restore(raw: list[Any]) -> QuestData:
    """Restore immutable rows and integer keys from our JSON cache."""
    def tuples(value: Any) -> Any:
        return tuple(map(tuples, value)) if isinstance(value, list) else value

    needs, items, names, (spots, aims, gates) = raw
    out = {}
    for key, (things, options) in needs.items():
        rows = tuple(Thing(*row[:5], tuple(Place(*place) for place in row[5]), *row[6:])
                     for row in tuples(things))
        out[int(key)] = Needs(rows, tuple(Way(*way) for way in tuples(options)))
    locations = quest_spots.Locations(
        {int(k): tuple(quest_spots.Spot(*row) for row in tuples(v)) for k, v in spots.items()},
        {int(k): tuples(v) for k, v in aims.items()}, {int(k): v for k, v in gates.items()})
    return QuestData(out, frozenset(items), frozenset(names), locations)


def index(master: Path, plugins: Iterable[str | Path] | None = None,
          cache_dir: Path | None = None) -> QuestData:
    """The session's quest loot, requirements and locations for one active load order."""
    files = E.load_order(master, plugins)
    return _index(files, E.signature(files), cache_dir)


@lru_cache(maxsize=2)
def _index(files: tuple[Path, ...], signature: str, cache_dir: Path | None) -> QuestData:
    path = cache_dir / f"quest_data_{signature}_v10.json" if cache_dir else None
    if path and path.is_file():
        try:
            return _restore(json.loads(path.read_text(encoding="utf-8")))
        except (ValueError, TypeError, KeyError, IndexError, AttributeError, OSError):
            pass  # incomplete cache, read the game files again
    source = quest_spots.Records(files, quest_spots._GROUPS | HOLDERS | {b"DIAL", b"INFO", b"LVLC"})
    data = _load(source)
    if path:
        path.parent.mkdir(parents=True, exist_ok=True)
        # Publish a complete file outside the session, even if two careers start together.
        with TemporaryDirectory(dir=path.parent) as staging:
            tmp = Path(staging) / path.name
            tmp.write_text(json.dumps(data, default=sorted, separators=(",", ":")), encoding="utf-8")
            try:
                tmp.replace(path)
            except PermissionError:
                if not path.is_file():
                    raise
    return data


def load(master: Path, plugins: Iterable[str | Path] | None = None,
         cache_dir: Path | None = None) -> dict[int, Needs]:
    return index(master, plugins, cache_dir).needs


def _load(source: quest_spots.Records) -> QuestData:
    from vibqa.play import quest_uses, shelves, world

    # Loot sees only a label. Include a name only if every form sharing it is a quest pickup.
    labels: dict[int, tuple[str, int]] = {}
    kept: set[int] = set()
    scripts: dict[int, str] = {}
    quests: dict[str, tuple[int, int]] = {}
    goods: dict[str, tuple[int, str, int]] = {}
    puts: dict[str, set[str]] = {}  # chests a quest puts something into, by their name in the scripts
    given: dict[str, str] = {}  # a chest and the merchant a script gives it to, by their names there
    people: dict[str, str] = {}
    has: dict[int, tuple[str, set[int], bool]] = {}
    calm: set[int] = set()  # scripts of people who start no fight
    drawn: dict[int, list[int]] = {}  # lists that the game draws one creature from, by her level
    lists: dict[int, Any] = {}  # of things, by her level
    groups = {b"SCPT", b"QUST", b"LVLC", b"LVLI"} | GOODS | commerce.GOODS | HOLDERS
    for tag, flags, form, record in source.forms(groups):
        rows = list(E._subrecords(record))
        row = dict(rows)
        name, script = E._zstr(row.get(b"EDID", b"")).lower(), row.get(b"SCRI", b"")
        script = struct.unpack("<I", script)[0] if len(script) == 4 else 0
        if tag == b"SCPT":
            scripts[form] = E._zstr(row.get(b"SCTX", b""))
        elif tag == b"LVLC":
            drawn[form] = [E.level_form(raw) for kind, raw in rows if kind == b"LVLO" and len(raw) in (8, 12)]
        elif tag == b"LVLI":
            lists[form] = shelves._list(rows)
        elif tag == b"QUST":
            if row.get(b"FULL"):
                quests[name] = form, script
            for kind, data in rows:
                text = "\n".join(quest_spots._lines(E._zstr(data))) if kind == b"SCTX" else ""
                given.update(_GIVES.findall(text))
                for chest, thing in _PUTS.findall(text):
                    puts.setdefault(chest, set()).add(thing)
        elif tag in GOODS or tag in commerce.GOODS:
            label = E._zstr(row.get(b"FULL", b"")).strip()
            if flags & QUEST_ITEM:
                kept.add(form)
            if tag in commerce.GOODS:
                labels[form] = label.casefold(), script
            if tag in GOODS:
                goods[name] = form, label, script
        else:
            if tag == b"NPC_" and script and row.get(b"AIDT", b"\xff")[0] <= CALM:
                calm.add(script)
            if tag == b"NPC_":
                people[name] = E._zstr(row.get(b"FULL", b"")).strip()
            has[form] = E._zstr(row.get(b"FULL", b"")).strip(), {
                struct.unpack_from("<I", data)[0] for kind, data in rows
                if kind == b"CNTO" and len(data) == 8}, tag in PEOPLE
    called = {form: label for form, label, _ in goods.values()}
    for _, items, _ in has.values():
        # The Crown of Nenalata is six things, one for each range of levels, and Herminia's cask has the list
        # of them. batch1_neutral_232 heard of no place for it (AI-1274).
        for form in [form for form in items if world.always(form, lists, called)]:
            items.update(item for _, item, _ in lists.get(form, (0, 0, ()))[2])
    late: dict[str, set[tuple[int, int, int]]] = {}  # (thing, quest, stage) by the chest's name
    for script in scripts.values():
        given.update(_GIVES.findall("\n".join(quest_spots._lines(script))))
        for chest, thing, quest, stage in _put_by(script):
            if thing in goods and quest in quests:
                late.setdefault(chest, set()).add((goods[thing][0], quests[quest][0], stage))
    carry = {base: items for base, (_, items, person) in has.items() if person}
    for base, kinds in drawn.items():
        # The boss in Exhausted Mine is one of three goblins, and each of them has the Jade Amulet.
        if kinds and all(kind in carry for kind in kinds):
            has[base] = min((has[k][0] for k in kinds), key=len), set.intersection(
                *(carry[k] for k in kinds)), True
    wanted: dict[int, list[Any]] = {}
    for name, (form, script) in quests.items():
        for _, thing, count, stage, asks in read(scripts.get(script, ""), name):
            if thing in goods:
                wanted.setdefault(form, []).append((*goods[thing][:2], count, stage, asks))
    for form, name, script in goods.values():
        for quest, _, count, stage, asks in read(scripts.get(script, "")) if script else ():
            if quest in quests:
                wanted.setdefault(quests[quest][0], []).append((form, name, count, stage, asks))
    spent: dict[int, list[tuple[str, int, tuple[tuple[str, int], ...], str]]] = {}
    for ident, script in scripts.items():
        for quest, stage, asks, carried, _ in quest_uses.offers(script):
            asks = quest_uses.stages(asks)
            if quest in quests and stage < math.inf and any(op in quest_uses.BEGUN for op, _ in asks) and all(
                    thing in goods for thing, _ in carried):
                spent.setdefault(ident, []).append((quest, stage, asks, carried[0][0]))
                wanted.setdefault(quests[quest][0], []).extend(
                    (*goods[thing][:2], count, stage, asks) for thing, count in carried)
    used = {(quests[quest][0], goods[thing][0], stage) for rows in spent.values()
            for quest, stage, _, thing in rows}
    said = _said(source)
    named = {form: name for form, name, _ in goods.values()}
    for line in sorted(said):
        form = quests.get(line.quest, (0, 0))[0]
        asks = tuple((op, n) for quest, op, n in line.at if quest == form)
        for thing, count in line.things if form and asks else ():
            if thing in kept and thing in named:
                wanted.setdefault(form, []).append((thing, named[thing], count, line.stage, asks))
    collections = set()
    for quest, fid, label, count, stage, asks in (
            *((quest, fid, label, 1, *rest) for quest, fid, label, *rest in _collections(
                goods, kept, scripts, quests)), *_counted(goods, scripts, quests)):
        wanted.setdefault(quest, []).append((fid, label, count, stage, asks))
        collections.add((quest, fid, stage))
    locations = quest_spots.locations(source)
    marked = _marked(source, locations.aims, named)
    for quest, rows in marked.items():
        known = wanted.get(quest, [])  # what the scripts ask for at that stage says more than a mark
        rows[:] = [row for row in rows if not any(
            row[0] == form or quest_spots.holds(asks, stage, row[2] - 1)
            for form, _, _, stage, asks in known)]
        wanted.setdefault(quest, []).extend(
            (form, named[form], 1, stage, asks) for form, _, stage, asks in rows)
    only = {(quest, form): P.fmt_id(ref) for quest, rows in marked.items() for form, ref, *_ in rows}
    forms = {row[0] for rows in wanted.values() for row in rows}
    open_ways: dict[int, set[Way]] = {}
    own = {script: P.fmt_id(form) for form, _, script in goods.values() if script}
    for ident, script in scripts.items():
        deadly = ways(_deaths(script)) if ident in calm else ()
        uses = spent.get(ident, [])
        for way in {way for way in ways(script) if way[:2] not in {row[:2] for row in uses}} | set(uses):
            quest, stage, asks, thing = way
            if quest in quests:
                form = P.fmt_id(goods[thing][0]) if thing in goods else own.get(ident, "")
                open_ways.setdefault(quests[quest][0], set()).add(
                    Way(stage, asks, form, murder=way in deadly))
    for line in said:
        if line.quest in quests:
            form = next((P.fmt_id(thing) for thing, _ in line.things if thing in kept), "")
            open_ways.setdefault(quests[line.quest][0], set()).add(
                Way(line.stage, line.asks, form, line.hidden, line.behind))
    holders = {base: (name, mine, person) for base, (name, items, person) in has.items()
               if (mine := items & forms)}
    places, sellers = _places(
        source, forms, holders,
        {chest: mine for chest, things in puts.items()
         if (mine := {goods[thing][0] for thing in things if thing in goods} & forms)},
        {base: name for base, (name, _, person) in has.items() if not person}, late,
        {chest: people[who] for chest, who in given.items() if who in people},
        {base: name for base, (name, _, person) in has.items() if person})
    needs = {}
    for quest, rows in wanted.items():
        things = tuple(Thing(P.fmt_id(form), name, count, stage, asks, tuple(
                                 place for place in places.get(form, ())
                                 if place.ref == only.get((quest, form), place.ref)),
                             (quest, form, stage) in collections,
                             tuple(sorted(P.fmt_id(base) for base, items in carry.items() if form in items)),
                             sellers.get(form, ""), (quest, form, stage) in used)
                       for form, name, count, stage, asks in dict.fromkeys(rows) if name)
        needs[quest] = Needs(things, tuple(sorted(open_ways.get(quest, ()))))

    fixed = {fid for fid, text in scripts.items() if commerce._fixed(text)}
    moving = {fid for fid, text in scripts.items()
              if commerce._ON_TAKING.search(text) and commerce._SETS_STAGE.search(text)}
    protected = {fid for fid, (_, script) in labels.items() if fid in kept and script not in fixed}
    pickups = protected | {fid for fid, (_, script) in labels.items() if script in moving}
    ordinary = {label for fid, (label, _) in labels.items() if fid not in pickups}
    names = {labels[fid][0] for fid in pickups if labels[fid][0]} - ordinary
    return QuestData(needs, frozenset(map(P.fmt_id, protected)), frozenset(names), locations)


def _marked(source: quest_spots.Records, aims: quest_spots.Targets, named: dict[int, str]
            ) -> dict[int, list[tuple[int, int, int, tuple[tuple[str, int], ...]]]]:
    """Things that the map marks for a quest at one stage: (thing, the one placed, a stage after it, when)."""
    marks = {ref: (quest, asks) for quest, rows in aims.items() for ref, asks in rows
             if any(op == "==" for op, _ in asks)}
    out: dict[int, list[Any]] = {}
    for tag, _, fid, _, record in source.placed():
        if tag != b"REFR" or fid not in marks:
            continue
        base = dict(E._subrecords(record)).get(b"NAME", b"")
        if len(base) == 4 and named.get(form := struct.unpack("<I", base)[0]):
            quest, asks = marks[fid]
            out.setdefault(quest, []).append((form, fid, next(n for op, n in asks if op == "==") + 1, asks))
    return out


def _said(source: quest_spots.Records) -> set[Line]:
    """The lines of dialogue that take a quest on. The condition can be about any quest: it counts for each,
    which finds more ways on, not fewer. J'skar speaks up without the manual only to someone who has cast
    Dispel on him (AI-569). Of one topic the first line that fits is said, and none behind it: Garrus has one
    for stage 80 and up that nobody hears at 90, where another asks for the letter (AI-823)."""
    found = set()

    def walk(off: int, end: int) -> None:
        before: list[tuple[Any, set[bytes], set[int], tuple[tuple[str, int], ...]]] = []
        while off + 20 <= end:
            if buf[off:off + 4] == b"GRUP":
                _, length, label, kind = E._GRP.unpack_from(buf, off)
                if kind != 0 or label == b"DIAL":
                    walk(off + 20, off + length)
                off += length
                continue
            tag, length, flags, local = E._REC.unpack_from(buf, off)
            body, off = off + 20, off + 20 + length
            if tag != b"INFO" or flags & 0x20:
                continue
            fid = E._runtime_id(local, slots) if index else local
            if source.owner.get(fid, 0) != index:
                continue
            rows = list(E._subrecords(E._record_data(buf, body, length, flags)))
            row = dict(rows)
            tests = [bytes(data) for kind, data in rows if kind == b"CTDA" and len(data) >= 16]
            at, others, things, either = [], set(), [], False
            for data in tests:
                op, value, (function,) = data[0] >> 5, struct.unpack_from("<f", data, 4)[0], (
                    struct.unpack_from("<H", data, 8))
                about, alone = struct.unpack_from("<I", data, 12)[0], not either and not data[0] & _OR
                if index and function in (GET_STAGE, ITEM_COUNT):
                    about = E._runtime_id(about, slots)
                either = bool(data[0] & _OR)
                if function == GET_STAGE and op < len(_IS) and not data[0] & _OR:
                    at.append((about, _IS[op], int(value)))
                else:
                    others.add(data)
                if (function == ITEM_COUNT and alone and data[0] & _OF_HER and not data[0] & _GLOBAL
                        and _IS[op:op + 1] and _IS[op] in ("==", ">=", ">")
                        and (count := int(value) + (_IS[op] == ">")) > 0):
                    things.append((about, count))
            asks, quest, about = tuple((op, n) for _, op, n in at), row.get(b"QSTI"), {q for q, _, _ in at}
            sets = _SETS.findall("\n".join(quest_spots._lines(E._zstr(row.get(b"SCTX", b"")))))
            hidden = any(data[0] >> 5 == 0 and struct.unpack_from("<f", data, 4)[0] and (
                struct.unpack_from("<H", data, 8)[0] in COUNTERS) for data in tests)
            one = len({name for name, _ in sets}) == 1
            behind = tuple(dict.fromkeys(
                when for whose, needs, of, when in before
                if whose == quest and of == about and needs <= others)) if one else ()
            found.update(Line(name, int(stage), asks if one else (), hidden, behind, tuple(at), tuple(things))
                         for name, stage in sets)
            if len(about) == 1 and not (row.get(b"DATA", b"")[2:3] or b"\0")[0] & _NOW_AND_THEN:
                before.append((quest, others, about, asks))

    for index, data in enumerate(source.files):
        buf, slots = memoryview(data), source.slots[index]
        walk(20 + E._REC.unpack_from(buf, 0)[1], len(buf))
    return found


def _places(source: quest_spots.Records, forms: set[int], holders: dict[int, tuple[str, set[int], bool]],
            puts: dict[str, set[int]], chests: dict[int, str],
            late: dict[str, set[tuple[int, int, int]]], given: dict[str, str],
            people: dict[int, str]) -> tuple[dict[int, list[Place]], dict[int, str]]:
    """Where these things lie, and the placed chests and people that have one, and who sells them. A
    quest can put its thing into a chest itself: Jeanne's Manual of Spellcraft is a book of its own, and
    the data has it only in a room for tests. rt_shara_09 took the map to another copy, at Cloud Ruler
    Temple (AI-569)."""
    out: dict[int, list[Place]] = {}
    shops: dict[int, str] = {}  # what lies in a merchant's chest is for sale, and nobody gets at the chest

    for tag, flags, fid, cell, record in source.placed():
        if tag == b"PGRD":
            continue
        row = dict(E._subrecords(record))
        if len(row.get(b"XMRC", b"")) == 4:
            who = struct.unpack("<I", row[b"NAME"])[0] if len(row.get(b"NAME", b"")) == 4 else 0
            shops[struct.unpack("<I", row[b"XMRC"])[0]] = people.get(who, "")
        if len(row.get(b"NAME", b"")) != 4 or len(row.get(b"DATA", b"")) < 12:
            continue
        base = struct.unpack("<I", row[b"NAME"])[0]
        name, mine, person = holders.get(base) or (chests.get(base, ""), {base} & forms, False)
        place = Place(P.fmt_id(fid), name, struct.unpack_from("<3f", row[b"DATA"]), cell, person,
                      bool(flags & OFF))
        if base in chests and b"EDID" in row:
            called = E._zstr(row[b"EDID"]).lower()
            if called in given:
                shops[fid] = given[called]
            mine = mine | puts.get(called, set())
            for form, *at in sorted(late.get(called, ())):
                if form in forms and form not in mine:
                    out.setdefault(form, []).append(place._replace(put=tuple(at)))
        for form in mine:
            out.setdefault(form, []).append(place)

    return ({form: [place for place in places if int(place.ref, 16) not in shops]
             for form, places in out.items()},
            {form: who for form, places in out.items() for place in places
             if (who := shops.get(int(place.ref, 16)))})


# --- What she still has to get ---

def _stands(session: Any, title: str) -> tuple[Needs, int] | None:
    known, name = getattr(session, "quest_things", None), " ".join(title.casefold().split())
    return next(((known[form], stage) for form, quest, stage in quest_spots.open_stages(session)
                 if quest.casefold() == name and form in known), None) if isinstance(known, dict) else None


def _scrolls(session: Any, title: str) -> list[Thing]:
    """Those that she lacks for what this quest wants struck by spells, in the chests beside it."""
    from vibqa.play import quest_uses

    return [Thing(row.form, name, 1, 0, (), (Place(row.chest, row.holder, row.pos, row.cell),))
            for name, row in quest_uses.scrolls(session, title)]


def waiting(session: Any, title: str) -> list[Thing]:
    """The things that take this quest on from where it stands, without those she has."""
    if scrolls := _scrolls(session, title):
        return scrolls
    if not (stands := _stands(session, title)):
        return []
    held: dict[str, int] = {}
    for item in ((getattr(session, "cur", None) or {}).get("possessions") or {}).get("items") or ():
        if form := P.fmt_id(P.parse_hex_id(item.get("id"))):
            held[form] = held.get(form, 0) + (item.get("count") or 0)
    ahead = [thing for thing in stands[0].things if thing.waits(stands[1])]
    ahead = [t for t in ahead if t.stage == min(a.stage for a in ahead)]
    # The stage is read from each save, so for some turns after she hands a thing over the quest seems to wait
    # for it still. batch1_neutral_054 was sent back to steal the letter that Garrus had just taken (AI-844).
    at = " ".join(title.casefold().split()), stands[1]
    had = quest_memory(session).had_for.setdefault(at, set())
    had.update(t.form for t in ahead if held.get(t.form, 0) >= t.count)
    ahead = [t for t in ahead if not t.collection or t.form not in had]
    if any(t.form in had for t in ahead) or any(_sooner(stands, t) or _left(stands, t) for t in ahead):
        return []
    return ahead


def _places_now(session: Any, thing: Thing) -> tuple[Place, ...]:
    """Where it lies by now. What a script has put into a chest since is there, and nowhere else: Teekeeus
    locks Fingers of the Mountain away in his room, and vanilla_new_evil_026 was sent for it to Cloud Top, to
    the burnt body it had come from. Of two such chests it is the one of the later stage: who got the book."""
    if not any(place.put for place in thing.places):
        return tuple(now for place in thing.places if (now := _since_moved(session, place)))
    stages = quest_spots._stages(session)
    put = [place for place in thing.places if place.put and stages.get(place.put[0], -1) >= place.put[1]]
    last = max((place.put[1] for place in put), default=None)
    return tuple(place for place in put if place.put[1] == last) or tuple(
        place for place in thing.places if not place.put)


def _since_moved(session: Any, place: Place) -> Place | None:
    """The same for a thing that lay there by itself, once somebody has moved it or picked it up: there, or
    with them. None when nobody has it any more: who rises again has lost it."""
    at = None if place.holder else whereabouts.thing(session, P.parse_hex_id(place.ref))
    if at is None:
        return place
    if at.gone:
        return None
    if not at.holder:
        return place._replace(pos=tuple(at.pos), cell=at.cell, later=False)
    who = P.fmt_id(at.holder)
    return Place(who, session.name_of(who, None) or "somebody", tuple(at.pos), at.cell,
                 person=not at.kept)


def _sooner(stands: tuple[Needs, int], thing: Thing) -> bool:
    """Whether another step comes before the one with this thing. The Armor of Tiber Septim is stage 80 of
    "Blood of the Divines", behind a barrier that falls at 56, when the last of four cursed Blades is dead.
    shara_after_064 was sent to the armor with three of them dead, and walked out of Sancre Tor."""
    needs, stage = stands
    return not thing.used and any(
        way.stage < thing.stage and way.form != thing.form and way.asks and way.waits(stage)
        for way in needs.ways)


def _left(stands: tuple[Needs, int], thing: Thing) -> bool:
    """Whether this very stage leads on to another one without the thing, which a whole range of stages takes.
    Then she has chosen the way without it. Umbra was told to keep her sword, the journal said to go back to
    the shrine without it, and the next step read "once you have the Umbra"."""
    needs, stage = stands
    return not thing.used and all(op != "==" for op, _ in thing.asks) and any(
        way.stage != thing.stage and ("==", stage) in way.asks and way.waits(stage)
        and not (way.form or way.hidden or way.murder) for way in needs.ways)


def _hers(session: Any, place: Place) -> bool:
    """Whether she may take it there. What a quest puts there for her can lie in anybody's room (the Imperial
    Dragon Armor in the Legion's armory), and for that the crosshair tells. So it does for a body."""
    if place.later:
        return True
    lookup = getattr(getattr(session, "world", None), "owner_match", None)
    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks") or {}
    return not lookup or lookup(place.ref, P.fmt_id(place.cell), ranks) is not False


def _known(session: Any, title: str) -> list[tuple[Thing, Place]]:
    """Where to get them, when that is only a few places she can get to."""
    out = []
    for thing in waiting(session, title):
        places = _places_now(session, thing)
        near = _in_reach(session, title, places) if len(places) <= MOST else ()
        if 0 < len(near) <= KNOWN:
            out += [(thing, p) for p in places if p.ref in near]
    return out


def _in_reach(session: Any, title: str, places: tuple[Place, ...]) -> frozenset[str]:
    """Those of them that she can get to. Every step and every chest asks for it, for every open quest: that
    took 12 of 100 seconds, while she stood still. It is looked up anew once she is on another floor, or a
    door has opened."""
    kept, cell = quest_memory(session).in_reach, P.parse_hex_id(session.cur["cell_id"])
    key = title, places, cell, session.world.atlas.stands_on(cell, session.cur["pos"])
    if key not in kept:
        here = P.fmt_id(cell)
        while len(kept) >= LOOKS:
            del kept[next(iter(kept))]
        kept[key] = frozenset(row["ref"] for row in _look(session, title, places) if (
            row.get("can_approach") or row.get("getting_there") or row.get("cell") == here))
    return kept[key]


def _look(session: Any, title: str, places: Any) -> list[dict[str, Any]]:
    return session.world.spots([(quest_spots.KIND, title, p.ref, p.cell, p.pos) for p in places],
                               session.cur["cell_id"], session.cur["pos"])


def _other_way(session: Any, title: str) -> bool:
    """Whether the quest goes on without the things it waits for, too, as far as she can tell."""
    needs, stage = _stands(session, title)
    taken = {thing.form for thing in waiting(session, title)}
    return any(way.waits(stage) and way.form not in taken and not way.hidden and not way.murder
               for way in needs.ways)


def steals(session: Any, title: str) -> bool:
    """Whether this quest is worth a theft to someone of her alignment. The user: if good defeats evil by it,
    or evil good, it is allowed (AI-553)."""
    return alignment.of(session).may_steal_for(
        alignment.quest_side(session, title), _other_way(session, title))


def theft(session: Any, title: str) -> str | None:
    """What it says when the quest goes on with a theft and with nothing else, and she would not do that."""
    known = _known(session, title) if _ready(session) else []
    if not known or any(_hers(session, place) or key_given(session, place.ref) for _, place in known) or (
            _other_way(session, title)) or (
            steals(session, title)):
        return None
    return (f"It goes on only with {_what(session, *known[0])}, and that belongs to somebody else: taking it "
            "is theft. Leave this quest in the log.")


def kept_in(session: Any, ref: str) -> tuple[str, str] | None:
    """(the thing, its quest) that this chest or shelf holds for her."""
    if not _ready(session):
        return None
    return next(((thing.name, title) for _, title, _ in quest_spots.open_stages(session)
                 for thing, place in _known(session, title) if place.ref == ref and not place.person), None)


def key_given(session: Any, ref: str) -> bool:
    """Whether she carries the key to this chest. For what a quest waits for, that is leave to take it: Arnora
    handed Urzara the key to the chest by her bed, and Urzara left the amulet there five times as somebody
    else's. The game still calls it a theft, so nobody may look on."""
    from vibqa.play import locks

    return locks.has_key(session, ref)


def to_take(session: Any, ref: str) -> tuple[str, str] | None:
    """The same for somebody else's chest or shelf, if she would steal it or was given its key."""
    kept = kept_in(session, ref)
    return kept if kept and (steals(session, kept[1]) or key_given(session, ref)) else None


def before_her(session: Any, ref: str) -> bool:
    """Whether this very thing, lying there, is what an open quest waits for, and she would take it. She is
    near it already, so nothing is asked of the map."""
    if not _ready(session):
        return False
    return any(place.ref == ref and not place.holder and (_hers(session, place) and not place.later
                                                          or steals(session, title))
               for _, title, _ in quest_spots.open_stages(session)
               for thing in waiting(session, title) for place in _places_now(session, thing))


def _lids(session: Any) -> Iterable[tuple[str, str, str]]:
    """(lid, thing under it, its quest) for what open quests wait for near her. The lid of a display case is a
    door of its own, and the thing lies within its bounds: batch1_neutral_223 had the Skeleton Key and stood
    before the cheese in vain, as no quest pointed at the lid."""
    near = {P.fmt_id(P.parse_hex_id(row.get("ref"))): row for row in session.cur.get("nearby") or ()}
    lids = [(ref, row) for ref, row in near.items() if row.get("ft") == 24 and row.get("open_state") == 3
            and not row.get("link") and row.get("mid") and row.get("rad")]
    for _, title, _ in quest_spots.open_stages(session) if lids and _ready(session) else ():
        for thing in waiting(session, title):
            for place in _places_now(session, thing):
                if place.ref in near and not place.holder and not place.person:
                    yield from ((ref, place.ref, title) for ref, row in lids
                                if math.dist(near[place.ref]["pos"], row["mid"]) < row["rad"])


def under(session: Any, lid: str) -> str | None:
    """The quest that waits for what lies under this lid and is worth the theft."""
    return next((title for ref, _, title in _lids(session) if ref == lid and steals(session, title)), None)


def lid(session: Any, thing: str | None) -> str | None:
    """The shut lid over this thing of a quest."""
    return next((ref for ref, lies, _ in _lids(session) if lies == thing), None)


def behind(session: Any, door: str | None) -> str | None:
    """The quest that waits for a thing which this shut door keeps from her, in the place where she is."""
    from vibqa.play import levers

    cell = P.parse_hex_id(session.cur.get("cell_id"))
    for _, title, _ in quest_spots.open_stages(session) if door and _ready(session) else ():
        for thing in waiting(session, title):
            for place in _places_now(session, thing):
                if place.cell == cell and not place.person and (
                        gate := levers.known_shut(session, place.pos)) and gate.ref == door:
                    return title
    return None


def _on_the_dead(session: Any) -> list[tuple[str, str, dict[str, Any]]]:
    """(quest, thing, body) for the dead near her that have what an open quest waits for."""
    opened = combat_memory(session).opened_bodies
    dead = [r for r in P.nearby_raw(session.cur) if r["dead"] and r["type"] in ("NPC_", "CREA")
            and r["ref"] not in opened and not sunken.gone(session, r["ref"])]
    return [(title, thing.name, r) for _, title, _ in (quest_spots.open_stages(session) if dead else ())
            for thing in waiting(session, title) for r in dead if r["base"] in thing.carriers
            or any(place.person and place.ref == r["ref"] for place in _places_now(session, thing))]


def bodies(session: Any, name: str) -> list[dict[str, Any]]:
    """The dead near her that have what the quest of this title waits for, or the thing of this name, as rows
    of a survey. batch1_knight_192 killed the Goblin Netherboss, went on to where the quest had led, searched
    one of his shamans there, and left the mine without the amulet he had on him."""
    out, cell = [], P.parse_hex_id(session.cur.get("cell_id"))
    for title, thing, r in _on_the_dead(session) if _ready(session) else ():
        if name.casefold() in (title.casefold(), thing.casefold()):
            who = session.name_of(r["ref"], r["base"]) or "body"
            out += [{**{k: v for k, v in row.items() if k != "there"}, "take": thing, "from": who}
                    for row in _look(session, title, [Place(r["ref"], who, tuple(r["pos"]), cell)])]
    return out


def mark(session: Any, view: dict[str, Any]) -> None:
    """Say of a quest's thing nearby that one action takes it. batch1_knight_038 stood before the letter that
    Garrus wants, opened it, was told to leave it there, and closed it again, twice (AI-823)."""
    has = {r["ref"]: f'the {thing}, which "{title}" waits for' for title, thing, r in (
        _on_the_dead(session) if any(row.get("dead") for row in view.get("nearby") or ()) else ())}
    for row in view.get("nearby") or ():
        if row.get("ref") in has:
            row["has"] = has[row["ref"]]
        if row.get("quest_item") and before_her(session, str(row.get("ref"))):
            row["take_it"] = "loot with its ref takes it, unseen if it is somebody else's"


def _shut(session: Any, row: dict[str, Any]) -> str | None:
    from vibqa.play import levers, locks

    wall = levers.lost(session, row["ref"])
    return f"It is shut off {wall}. Leave this quest in the log, and do another." if wall else (
        locks.still_shut(session, row["ref"]))


def _gone(session: Any, title: str) -> str | None:
    """What it says when the one thing that this quest waits for was picked up, and nobody has it any more."""
    gone = [t for t in waiting(session, title) if t.places and not _places_now(session, t)] if _ready(
        session) else []
    if not gone:
        return None
    return (f"It waits for the {gone[0].name}, and nobody has that one any more: it is gone for good. "
            + ("Take another way that its journal names." if _other_way(session, title) else
               "No other way on is known: leave this quest in the log, and do another."))


def lost(session: Any, title: str) -> str | None:
    """What it says when all that is known to have what this quest waits for are bodies nobody gets at."""
    if (why := _gone(session, title)) and not _other_way(session, title):
        return why
    known = _known(session, title) if _ready(session) else []
    if not known or not all(place.person and sunken.gone(session, place.ref) for _, place in known):
        return None
    thing, place = known[0]
    return (f"It waits for the {thing.name}, which {place.holder or 'somebody'} had: {sunken.WHY}. No other "
            "way on is known: leave this quest in the log, and do another.")


def locked_away(session: Any, title: str) -> str | None:
    """What it says when all she could take for this quest is lost, or behind locks she gave up on, or
    behind a wall that nothing opens again: Brienne went for the helm of Vahtacen in session after session."""
    from vibqa.play import levers

    if gone := lost(session, title):
        return gone
    if not world_memory(session).left_locked and not levers.lost_any(session):
        return None
    shut = [_shut(session, row) for row in rows(session, title)]
    return shut[0] if shut and all(shut) else None


def _what(session: Any, thing: Thing, place: Place) -> str:
    where = session.world.location_label(P.fmt_id(place.cell), list(place.pos))
    return f"the {thing.name}{f' in the {place.holder}' if place.holder else ''} ({where})"


def _ready(session: Any) -> bool:
    obs = getattr(session, "cur", None) or {}
    return bool(obs.get("cell_id") and obs.get("pos") and hasattr(getattr(session, "world", None), "spots"))


def rows(session: Any, title: str) -> list[dict[str, Any]]:
    """The places as rows of a survey, but none for a theft she would not do. People walk about: `how` has
    them."""
    around = [(thing, place) for thing, place in (_known(session, title) if _ready(session) else ())
              if not place.person]
    hers = {place.ref: (thing, place) for thing, place in around if _hers(session, place)}
    lent = {place.ref: (thing, place) for thing, place in around if key_given(session, place.ref)}
    # What stays shut does not hide the other thing that the quest waits for, though that one is a theft.
    left = {p.ref: (thing, p) for thing, p in around if not _shut(session, {"ref": p.ref})} or {
        p.ref: (thing, p) for thing, p in around}
    known = {ref: row for ref, row in left.items() if ref in hers or ref in lent} or (
        left if left and steals(session, title) else hers)
    if not known:
        return []
    before = {r["ref"] for r in P.nearby_raw(session.cur)}  # what she sees has come
    out = [{**{k: v for k, v in row.items() if k != "there"},
             "take": known[row["ref"]][0].name, **({} if row["ref"] in hers else {"theft": UNSEEN}),
             **({"from": holder} if (holder := known[row["ref"]][1].holder) else {}),
             **({"there": "only once its quest has got that far"} if row["ref"] not in before and (
                 row.get("there") or known[row["ref"]][1].later) else {})}
            for row in _look(session, title, [p for _, p in known.values()])]
    return sorted(out, key=lambda row: "there" in row)  # to what is there now, however far


def holders(session: Any, title: str) -> set[str]:
    """Those who alone have a thing that this quest waits for."""
    each = [_places_now(session, thing) for thing in waiting(session, title)]
    return {place.holder for places in each if all(p.person and p.holder for p in places) for place in places}


def named(session: Any, name: str) -> str:
    """The quest in her log that waits for a thing of this name, or "". She gets that one, not any copy."""
    return next((title for _, title, _ in quest_spots.open_stages(session)
                 if any(thing.name.casefold() == name for thing in waiting(session, title))), "")


def how(session: Any, title: str) -> str | None:
    """What this quest waits for, and where that is, or None."""
    if no := theft(session, title) or lost(session, title) or _gone(session, title):
        return no
    if hits := rows(session, title):
        hits.sort(key=lambda row: bool(_shut(session, row)))
        where = session.world.location_label(hits[0]["cell"], hits[0]["pos"])
        source = f" from the {hits[0]['from']}" if hits[0].get("from") else ""
        return (f"It goes on once you have the {hits[0]['take']}{source} ({where}). "
                + (_shut(session, hits[0]) or
                   f"travel with query \"{title}\" goes there and takes it."
                   f"{' ' if 'theft' in hits[0] else ''}{hits[0].get('theft', '')}"))
    known = _known(session, title) if _ready(session) else []
    if not known and (lacks := [t for t in waiting(session, title) if t.collection and t.seller]):
        names = ", ".join(t.name + (f" ({t.count})" if t.count > 1 else "") for t in lacks)
        return (f"It ends once you have got all it counts. Not in your pack: {names}. {lacks[0].seller} "
                "sells that: `buy` it by this name. What is no more for sale there you have had before.")
    if who := [(thing, place) for thing, place in known if place.person and place.holder]:
        thing, place = who[0]
        if all(place.ref != first.ref for first in thing.places):  # picked up since the game began
            where = session.world.location_label(P.fmt_id(place.cell), list(place.pos))
            return (f"It goes on once you have the {thing.name}. By the last save {place.holder} "
                    f"({place.ref}) has it ({where}): survey that reference, "
                    "and search the body once it is dead.")
        return f"It goes on once you have the {thing.name}. By the game data {place.holder} has it."
    if known and not known[0][1].person:
        return (f"One way on is {_what(session, *known[0])}, but taking it there is theft. Find another: ask "
                "the people it is about.")
    return None
