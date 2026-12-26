"""Things a quest waits for her to have, from the scripts of the quests and of the things (AI-495).

"I need to search Falcar's quarters for any sign of his recommendation letter." onward_try_047 opened seven
chests, cupboards and desks there, went off to pick flowers, came back by the map and began again. The quest
goes on when she has the black soul gem from one chest of drawers, and that belongs to the guild's officers:
the crosshair said theft, and she left it alone each time. Nobody told her that this was the one."""

from __future__ import annotations

import re
import struct
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import alignment, quest_spots
from vibqa.play import esm_names as E
from vibqa.play import protocol as P

GOODS = {b"MISC", b"BOOK", b"WEAP", b"ARMO", b"CLOT", b"KEYM", b"ALCH", b"INGR", b"SLGM", b"APPA", b"LIGH"}
PEOPLE = {b"NPC_", b"CREA"}
HOLDERS = {b"CONT"} | PEOPLE
KNOWN = 3  # places of one thing she can get to. With more of them it lies about everywhere
MOST = 12  # placed ones of a thing worth looking at. The rooms with everything in them, for tests, count too
GET_STAGE = 58  # the condition of a line of dialogue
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

    def waits(self, stage: int | None) -> bool:
        return quest_spots.holds(self.asks, self.stage, stage)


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
    forms = {row[0] for rows in wanted.values() for row in rows}
    open_ways: dict[int, set[Way]] = {}
    own = {script: P.fmt_id(form) for form, _, script in goods.values() if script}
    for ident, script in scripts.items():
        for quest, stage, asks, thing in ways(script):
            if quest in quests:
                form = P.fmt_id(goods[thing][0]) if thing in goods else own.get(ident, "")
                open_ways.setdefault(quests[quest][0], set()).add(Way(stage, asks, form))
    for quest, stage, asks, hidden in _said(buf):
        if quest in quests:
            open_ways.setdefault(quests[quest][0], set()).add(Way(stage, asks, hidden=hidden))
    places = _places(buf, forms, {base: (name, mine, person) for base, (name, items, person) in has.items()
                                  if (mine := items & forms)},
                     {chest: mine for chest, things in puts.items()
                      if (mine := {goods[thing][0] for thing in things if thing in goods} & forms)},
                     {base: name for base, (name, _, person) in has.items() if not person})
    return {quest: Needs(tuple(Thing(P.fmt_id(form), name, count, stage, asks, tuple(places.get(form, ())))
                               for form, name, count, stage, asks in dict.fromkeys(rows) if name),
                         tuple(sorted(open_ways.get(quest, ()))))
            for quest, rows in wanted.items()}


def _said(buf: memoryview) -> set[tuple[str, int, tuple[tuple[str, int], ...], bool]]:
    """(quest, stage it sets, conditions on a stage, whether it waits for more) for the lines of dialogue that
    take a quest on. The condition can be about any quest: it counts for each, which finds more ways on, not
    fewer. J'skar speaks up without the manual only to someone who has cast Dispel on him (AI-569)."""
    found = set()

    def walk(off: int, end: int) -> None:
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
            sets = _SETS.findall("\n".join(quest_spots._lines(E._zstr(dict(rows).get(b"SCTX", b"")))))
            if not sets:
                continue
            asks = tuple(
                (_IS[data[0] >> 5], int(struct.unpack_from("<f", data, 4)[0])) for kind, data in rows
                if kind == b"CTDA" and len(data) >= 16 and data[0] >> 5 < len(_IS) and not data[0] & 1
                and struct.unpack_from("<H", data, 8)[0] == GET_STAGE)
            hidden = any(data[0] >> 5 == 0 and struct.unpack_from("<f", data, 4)[0] and (
                struct.unpack_from("<H", data, 8)[0] in COUNTERS)
                for kind, data in rows if kind == b"CTDA" and len(data) >= 16)
            found.update((quest, int(stage), asks if len({q for q, _ in sets}) == 1 else (), hidden)
                         for quest, stage in sets)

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
    if any(held.get(t.form, 0) >= t.count for t in ahead) or any(_sooner(stands, t) for t in ahead):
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
    return any(way.waits(stage) and way.form not in taken and not way.hidden for way in needs.ways)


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
