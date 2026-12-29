"""Things a quest waits for her to have, from the scripts of the quests and of the things (AI-495).

"I need to search Falcar's quarters for any sign of his recommendation letter." onward_try_047 opened seven
chests, cupboards and desks there, went off to pick flowers, came back by the map and began again. The quest
goes on when she has the black soul gem from one chest of drawers, and that belongs to the guild's officers:
the crosshair said theft, and she left it alone each time. Nobody told her that this was the one.

Some things are asked for only in a conversation: Garrus wants the Suspicious Letter in the conditions of his
line, and no script has a word about it (AI-823)."""

from __future__ import annotations

import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import alignment, quest_spots
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play.quests.memory import quest_memory

GOODS = {b"MISC", b"BOOK", b"WEAP", b"ARMO", b"CLOT", b"KEYM", b"ALCH", b"INGR", b"SLGM", b"APPA", b"LIGH"}
PEOPLE = {b"NPC_", b"CREA"}
HOLDERS = {b"CONT"} | PEOPLE
KNOWN = 3  # places of one thing she can get to. With more of them it lies about everywhere
MOST = 12  # placed ones of a thing worth looking at. The rooms with everything in them, for tests, count too
GET_STAGE, ITEM_COUNT = 58, 47  # conditions of a line of dialogue
_OR, _OF_HER, _GLOBAL = 1, 2, 4  # flags of a condition: or the next, of the player, named value
_NOW_AND_THEN = 0x26  # flags of a line that is not always said: random, once, the last of the random ones
QUEST_ITEM = 0x400  # the flag of a thing that the game keeps for a quest
CALM = 5  # aggression of those who start no fight. For most people it is this
COUNTERS = (53, 79)  # and those on a variable that a script or a quest keeps
OFF = 0x800  # the flag of a placed thing that is not there at first
UNSEEN = "It is somebody else's. This quest is worth the theft to you, but only while nobody sees it."
_IS = ("==", "!=", ">", ">=", "<", "<=")
_HAS = re.compile(r"player\s*\.\s*getitemcount\s+\"?(\w+)\"?\s*(==|>=|>)\s*(\d+)")
_SETS = re.compile(r"setstage\s+\"?(\w+)\"?[\s,]+(\d+)")
_PUTS = re.compile(r"(\w+)\"?\s*\.\s*additem\s+\"?(\w+)")


class Place(NamedTuple):
    ref: str
    holder: str  # the name of the chest or the person that has it, or "" for a thing that lies there
    pos: tuple[float, float, float]
    cell: int
    person: bool = False
    later: bool = False  # switched off until its quest puts it there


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
            stack[-1] = "else"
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
    for part in " && ".join(stack).split("&&"):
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
    return (thing, max(1, count), asks) if thing or own else None


class Needs(NamedTuple):
    things: tuple[Thing, ...]
    ways: tuple[Way, ...] = ()


def load(master: Path) -> dict[int, Needs]:
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> dict[int, Needs]:
    buf = memoryview(master.read_bytes())
    scripts: dict[int, str] = {}
    quests: dict[str, tuple[int, int]] = {}
    goods: dict[str, tuple[int, str, int]] = {}
    puts: dict[str, set[str]] = {}  # chests a quest puts something into, by their name in the scripts
    has: dict[int, tuple[str, set[int], bool]] = {}
    calm: set[int] = set()  # scripts of people who start no fight
    for tag, form, record in E.group_records({b"SCPT", b"QUST"} | GOODS | HOLDERS, buf, 0, len(buf)):
        rows = list(E._subrecords(record))
        row = dict(rows)
        name, script = E._zstr(row.get(b"EDID", b"")).lower(), row.get(b"SCRI", b"")
        script = struct.unpack("<I", script)[0] if len(script) == 4 else 0
        if tag == b"SCPT":
            scripts[form] = E._zstr(row.get(b"SCTX", b""))
        elif tag == b"QUST":
            if row.get(b"FULL"):
                quests[name] = form, script
            for kind, data in rows:
                for chest, thing in _PUTS.findall("\n".join(quest_spots._lines(E._zstr(data)))
                                                  ) if kind == b"SCTX" else ():
                    puts.setdefault(chest, set()).add(thing)
        elif tag in GOODS:
            goods[name] = form, E._zstr(row.get(b"FULL", b"")).strip(), script
        else:
            if tag == b"NPC_" and script and row.get(b"AIDT", b"\xff")[0] <= CALM:
                calm.add(script)
            has[form] = E._zstr(row.get(b"FULL", b"")).strip(), {
                struct.unpack_from("<I", data)[0] for kind, data in rows
                if kind == b"CNTO" and len(data) == 8}, tag in PEOPLE
    wanted: dict[int, list[Any]] = {}
    for name, (form, script) in quests.items():
        for _, thing, count, stage, asks in read(scripts.get(script, ""), name):
            if thing in goods:
                wanted.setdefault(form, []).append((*goods[thing][:2], count, stage, asks))
    for form, name, script in goods.values():
        for quest, _, count, stage, asks in read(scripts.get(script, "")) if script else ():
            if quest in quests:
                wanted.setdefault(quests[quest][0], []).append((form, name, count, stage, asks))
    said = _said(buf)
    kept, named = _kept(buf), {form: name for form, name, _ in goods.values()}
    for line in said:
        form = quests.get(line.quest, (0, 0))[0]
        asks = tuple((op, n) for quest, op, n in line.at if quest == form)
        for thing, count in line.things if form and asks else ():
            if thing in kept and thing in named:
                wanted.setdefault(form, []).append((thing, named[thing], count, line.stage, asks))
    forms = {row[0] for rows in wanted.values() for row in rows}
    open_ways: dict[int, set[Way]] = {}
    own = {script: P.fmt_id(form) for form, _, script in goods.values() if script}
    for ident, script in scripts.items():
        deadly = ways(_deaths(script)) if ident in calm else ()
        for way in ways(script):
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
    places = _places(buf, forms, {base: (name, mine, person) for base, (name, items, person) in has.items()
                                  if (mine := items & forms)},
                     {chest: mine for chest, things in puts.items()
                      if (mine := {goods[thing][0] for thing in things if thing in goods} & forms)},
                     {base: name for base, (name, _, person) in has.items() if not person})
    return {quest: Needs(tuple(Thing(P.fmt_id(form), name, count, stage, asks, tuple(places.get(form, ())))
                               for form, name, count, stage, asks in dict.fromkeys(rows) if name),
                         tuple(sorted(open_ways.get(quest, ()))))
            for quest, rows in wanted.items()}


def _kept(buf: memoryview) -> set[int]:
    """What the game keeps for a quest: she cannot sell it or drop it."""
    out, off = set(), 20 + E._REC.unpack_from(buf, 0)[1]
    while off + 20 <= len(buf):
        _, length, label, _ = E._GRP.unpack_from(buf, off)
        at, end = off + 20, off + length
        while label in GOODS and at + 20 <= end:
            _, size, flags, form = E._REC.unpack_from(buf, at)
            if flags & QUEST_ITEM:
                out.add(form)
            at += 20 + size
        off = end
    return out


def _said(buf: memoryview) -> set[Line]:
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
            tag, length, flags, _ = E._REC.unpack_from(buf, off)
            body, off = off + 20, off + 20 + length
            if tag != b"INFO" or flags & 0x20:
                continue
            rows = list(E._subrecords(E._record_data(buf, body, length, flags)))
            row = dict(rows)
            tests = [bytes(data) for kind, data in rows if kind == b"CTDA" and len(data) >= 16]
            at, others, things, either = [], set(), [], False
            for data in tests:
                op, value, (function,) = data[0] >> 5, struct.unpack_from("<f", data, 4)[0], (
                    struct.unpack_from("<H", data, 8))
                about, alone = struct.unpack_from("<I", data, 12)[0], not either and not data[0] & _OR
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

    walk(20 + E._REC.unpack_from(buf, 0)[1], len(buf))
    return found


def _places(buf: memoryview, forms: set[int], holders: dict[int, tuple[str, set[int], bool]],
            puts: dict[str, set[int]], chests: dict[int, str]) -> dict[int, list[Place]]:
    """Where these things lie, and the placed chests and people that have one. A quest can put its thing into
    a chest itself: Jeanne's Manual of Spellcraft is a book of its own, and the data has it only in a room for
    tests. rt_shara_09 took the map to another copy, at Cloud Ruler Temple (AI-569)."""
    out: dict[int, list[Place]] = {}
    shops: set[int] = set()  # what lies in a merchant's chest is for sale, and nobody gets at the chest

    def walk(off: int, end: int, cell: int) -> None:
        while off + 20 <= end:
            if buf[off:off + 4] == b"GRUP":
                _, length, label, kind = E._GRP.unpack_from(buf, off)
                walk(off + 20, off + length, struct.unpack("<I", label)[0] if kind in (6, 8, 9, 10) else cell)
                off += length
                continue
            tag, length, flags, fid = E._REC.unpack_from(buf, off)
            body, off = off + 20, off + 20 + length
            if tag not in (b"REFR", b"ACHR", b"ACRE") or flags & 0x20:
                continue
            row = dict(E._subrecords(E._record_data(buf, body, length, flags)))
            if len(row.get(b"XMRC", b"")) == 4:
                shops.add(struct.unpack("<I", row[b"XMRC"])[0])
            if len(row.get(b"NAME", b"")) != 4 or len(row.get(b"DATA", b"")) < 12:
                continue
            base = struct.unpack("<I", row[b"NAME"])[0]
            name, mine, person = holders.get(base) or (chests.get(base, ""), {base} & forms, False)
            if base in chests and b"EDID" in row:
                mine = mine | puts.get(E._zstr(row[b"EDID"]).lower(), set())
            for form in mine:
                out.setdefault(form, []).append(
                    Place(P.fmt_id(fid), name, struct.unpack_from("<3f", row[b"DATA"]), cell, person,
                          bool(flags & OFF)))

    walk(20 + E._REC.unpack_from(buf, 0)[1], len(buf), 0)
    return {form: [place for place in places if int(place.ref, 16) not in shops]
            for form, places in out.items()}


# --- What she still has to get ---

def _stands(session: Any, title: str) -> tuple[Needs, int] | None:
    known, name = getattr(session, "quest_things", None), " ".join(title.casefold().split())
    return next(((known[form], stage) for form, quest, stage in quest_spots.open_stages(session)
                 if quest.casefold() == name and form in known), None) if isinstance(known, dict) else None


def waiting(session: Any, title: str) -> list[Thing]:
    """The things that take this quest on from where it stands, without those she has."""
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
    if any(t.form in had for t in ahead) or any(_sooner(stands, t) for t in ahead):
        return []
    return ahead


def _sooner(stands: tuple[Needs, int], thing: Thing) -> bool:
    """Whether another step comes before the one with this thing. The Armor of Tiber Septim is stage 80 of
    "Blood of the Divines", behind a barrier that falls at 56, when the last of four cursed Blades is dead.
    shara_after_064 was sent to the armor with three of them dead, and walked out of Sancre Tor."""
    needs, stage = stands
    return any(way.stage < thing.stage and way.form != thing.form and way.asks and way.waits(stage)
               for way in needs.ways)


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
        rows = _look(session, title, thing.places) if len(thing.places) <= MOST else []
        here = P.fmt_id(P.parse_hex_id(session.cur["cell_id"]))
        near = {row["ref"] for row in rows
                if row.get("can_approach") or row.get("getting_there") or row.get("cell") == here}
        if 0 < len(near) <= KNOWN:
            out += [(thing, p) for p in thing.places if p.ref in near]
    return out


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
    if not known or any(_hers(session, place) for _, place in known) or _other_way(session, title) or (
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


def to_take(session: Any, ref: str) -> tuple[str, str] | None:
    """The same for somebody else's chest or shelf, if she would steal it."""
    kept = kept_in(session, ref)
    return kept if kept and steals(session, kept[1]) else None


def before_her(session: Any, ref: str) -> bool:
    """Whether this very thing, lying there, is what an open quest waits for, and she would take it. She is
    near it already, so nothing is asked of the map."""
    if not _ready(session):
        return False
    return any(place.ref == ref and not place.holder and (_hers(session, place) and not place.later
                                                          or steals(session, title))
               for _, title, _ in quest_spots.open_stages(session)
               for thing in waiting(session, title) for place in thing.places)


def mark(session: Any, view: dict[str, Any]) -> None:
    """Say of a quest's thing nearby that one action takes it. batch1_knight_038 stood before the letter that
    Garrus wants, opened it, was told to leave it there, and closed it again, twice (AI-823)."""
    for row in view.get("nearby") or ():
        if row.get("quest_item") and before_her(session, str(row.get("ref"))):
            row["take_it"] = "loot with its ref takes it, unseen if it is somebody else's"


def _shut(session: Any, row: dict[str, Any]) -> str | None:
    from vibqa.play import locks

    return locks.still_shut(session, row["ref"])


def locked_away(session: Any, title: str) -> str | None:
    """What it says when all she could take for this quest lies behind locks she has given up on."""
    if not getattr(session, "_left_locked", None):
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
    known = hers or ({place.ref: (thing, place) for thing, place in around}
                     if around and steals(session, title) else {})
    return [{**row, "take": known[row["ref"]][0].name, **({} if hers else {"theft": UNSEEN}),
             **({"from": holder} if (holder := known[row["ref"]][1].holder) else {}),
             **({"there": "only once its quest has got that far"} if known[row["ref"]][1].later else {})}
            for row in (_look(session, title, [p for _, p in known.values()]) if known else ())]


def named(session: Any, name: str) -> str:
    """The quest in her log that waits for a thing of this name, or "". She gets that one, not any copy."""
    return next((title for _, title, _ in quest_spots.open_stages(session)
                 if any(thing.name.casefold() == name for thing in waiting(session, title))), "")


def how(session: Any, title: str) -> str | None:
    """What this quest waits for, and where that is, or None."""
    if no := theft(session, title):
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
    if who := [(thing.name, place.holder) for thing, place in known if place.person and place.holder]:
        return f"It goes on once you have the {who[0][0]}. By the game data {who[0][1]} has it."
    if known and not known[0][1].person:
        return (f"One way on is {_what(session, *known[0])}, but taking it there is theft. Find another: ask "
                "the people it is about.")
    return None
