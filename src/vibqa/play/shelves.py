"""Where a thing is to be had: who sells it and how likely, who carries it, and what is not hers to take, from
the master file (AI-469).

shara_after_058 looked for Glow Dust. The survey knew four that lie about, one of them in the living quarters
of the Bruma Mages Guild. She went there twice, did not know whether she may take it, and nothing told her
that Ogier Georick always sells it: he carries it himself, it is not in his chest."""

from __future__ import annotations

import math
import struct
from collections.abc import Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any

from vibqa.play import commerce, contents, errands, loot
from vibqa.play import esm_names as E

WORTH_IT, SURE = 0.1, 0.995  # the least chance to speak of, and as good as certain
SHOPS = 3  # rows of a survey for merchants
OTHERS = 2  # and for things of other people
CARRIERS = 4  # kinds of creatures to name
HOLDERS = 2  # people who have it. More of them, and it is nothing special
CHESTS = 3  # rows of a survey for the containers it was put in
PLACES = 8  # and of those containers to name in all
TOP_LEVEL = 30
SPAN = "iLevItemLevelDifferenceMax"  # how far below her level such a list still counts
# What merchants carry themselves they sell when they trade in it (the bit in AIDT), but not what they wear.
TRADES = {b"BOOK": 3, b"INGR": 4, b"APPA": 8, b"MISC": 10, b"SLGM": 12, b"ALCH": 13}
PEOPLE = ("NPC_", "SPAWN")
THEFT = "someone else's: taking it is theft"
EACH, ALL_LEVELS = 0x02, 0x01  # flags of a leveled list: roll for each one, count every level up to hers


class Shelves:
    def __init__(self, names: dict[str, list[int]], chests: dict[str, list[tuple[int, int]]],
                 lists: dict[int, tuple[int, int, list[tuple[int, int, int]]]],
                 carried: dict[str, frozenset[str]] | None = None, span: int = 0,
                 people: dict[str, frozenset[str]] | None = None) -> None:
        self.names, self.chests, self.lists, self.span = names, chests, lists, span
        self.carried = carried or {}  # creature name to the item IDs it can have
        self.people = people or {}  # and the same for people
        self._known: dict[tuple[frozenset[int], int], dict[str, float]] = {}

    def item(self, words: str) -> str | None:
        """The spelling this index has for it, or None when it is nothing one can carry."""
        term = " ".join(words.casefold().replace("\u2019", "'").split())
        return next((t for t in (term, term[:-1] if term.endswith("s") else term) if t in self.names), None)

    def _roll(self, ref: int, want: frozenset[int], level: int, path: tuple[int, ...] = ()) -> float:
        """The chance that one roll of this list, or this thing itself, is one of those wanted."""
        if ref in want:
            return 1.0
        if ref not in self.lists or ref in path:
            return 0.0
        nothing, flags, entries = self.lists[ref]
        # As TESLeveledList::CalculateCurrentForm does it. Counting every level still leaves out what is too
        # far below hers, and a list that ends below her level is rolled at its last one.
        now = min(level, max((e[0] for e in entries), default=0)) if flags & ALL_LEVELS else level
        least = now - self.span if flags & ALL_LEVELS and self.span else (0 if flags & ALL_LEVELS else now)
        open_now: list[tuple[int, int, int]] = []
        for entry in sorted((e for e in entries if e[0] <= now), key=lambda e: e[0]):
            if open_now and open_now[0][0] < min(least, entry[0]):
                open_now = []
            open_now.append(entry)
        if not open_now:
            return 0.0
        each = sum(self.chance(item, count, want, level, (*path, ref)) for _, item, count in open_now)
        return (1 - nothing / 100) * each / len(open_now)

    def chance(self, ref: int, count: int, want: frozenset[int], level: int,
               path: tuple[int, ...] = ()) -> float:
        once = self._roll(ref, want, level, path)
        rolls = max(1, count) if self.lists.get(ref, (0, 0, ()))[1] & EACH else 1
        return 1 - (1 - once) ** rolls

    def sellers(self, name: str, level: int) -> dict[str, float]:
        """Reference of each merchant who may have it to the chance that they do."""
        return self.having(frozenset(self.names.get(name) or ()), level)

    def having(self, want: frozenset[int], level: int) -> dict[str, float]:
        """The same for any of these item IDs: a filled soul gem has the name of an empty one."""
        if (known := self._known.get((want, level))) is not None:
            return known
        out = self._known[want, level] = {}
        for who, goods in self.chests.items() if want else ():
            missing = 1.0
            for ref, count in goods:
                missing *= 1 - self.chance(ref, count, want, level)
            if 1 - missing >= WORTH_IT:
                out[who] = round(1 - missing, 2)
        return out

    def from_level(self, name: str, level: int) -> int | None:
        """The first level above hers at which somebody sells it."""
        return next((n for n in range(level + 1, TOP_LEVEL + 1) if self.sellers(name, n)), None)

    def carriers(self, name: str) -> list[str]:
        return self._who_has(name, self.carried)

    def holders(self, name: str) -> list[str]:
        """The one or two people who have it on them. Nobody when it is a common thing."""
        who = self._who_has(name, self.people)
        return who if len(who) <= HOLDERS else []

    def _who_has(self, name: str, those: dict[str, frozenset[str]]) -> list[str]:
        want = {f"{i:08X}" for i in self.names.get(name) or ()}
        return sorted(who for who, has in those.items() if not want.isdisjoint(has))


def load(master: Path, plugins: E.Plugins = None) -> Shelves:
    return _load(*E.active(master, plugins))


@lru_cache(maxsize=2)
def _load(paths: E.Files, _: str) -> Shelves:
    names: dict[str, list[int]] = {}
    lists: dict[int, tuple[int, int, list[tuple[int, int, int]]]] = {}
    holds: dict[int, list[tuple[int, int]]] = {}
    beasts: dict[int, str] = {}
    folk: dict[int, str] = {}
    trade: dict[int, int] = {}  # the bit for each thing, and the bits of each person
    span = 0
    kinds = commerce.GOODS | {b"LVLI", b"CONT", b"CREA", b"NPC_", b"GMST"}
    for kind, fid, data in E.records(paths, kinds):
        pairs = list(E._subrecords(data))
        if kind == b"LVLI":
            lists[fid] = _list(pairs)
        elif kind in (b"CONT", b"NPC_"):
            holds[fid] = [struct.unpack_from("<Ii", raw) for tag, raw in pairs
                          if tag == b"CNTO" and len(raw) == 8]
            if kind == b"NPC_":
                folk[fid] = E._zstr(dict(pairs).get(b"FULL", b"")).strip()
                aidt = dict(pairs).get(b"AIDT", b"")
                trade[fid] = struct.unpack_from("<I", aidt, 4)[0] if len(aidt) == 12 else 0
        elif kind == b"GMST":
            if E._zstr(dict(pairs).get(b"EDID", b"")) == SPAN:
                span = struct.unpack_from("<i", dict(pairs)[b"DATA"])[0]
        elif name := E._zstr(dict(pairs).get(b"FULL", b"")).strip():
            if kind == b"CREA":
                beasts[fid] = name
            elif " " in name or kind not in (b"BOOK", b"KEYM"):  # as in commerce.goods_names
                names.setdefault(name.casefold(), []).append(fid)
            if kind in TRADES:
                trade[fid] = 1 << TRADES[kind]
    theirs = dict(_linked(paths, {b"ACHR"}, b"XMRC", None))
    base = dict(_linked(paths, {b"REFR", b"ACHR"}, b"NAME", {*theirs, *theirs.values()}))
    carried: dict[str, set[str]] = {}
    people: dict[str, set[str]] = {}
    for holder, items in contents.load(paths[0], paths[1:]).items():
        for named, those in ((beasts, carried), (folk, people)):
            if name := named.get(int(holder, 16)):
                those.setdefault(name, set()).update(items)
    own = {who: [row for row in holds.get(base.get(who, 0), ())
                 if trade.get(row[0], 0) & trade.get(base.get(who, 0), 0)] for who in theirs}
    return Shelves(names, {f"{who:08X}": holds[base[chest]] + own[who] for who, chest in theirs.items()
                           if holds.get(base.get(chest, 0))}, lists,
                   {name: frozenset(items) for name, items in carried.items()}, span,
                   {name: frozenset(items) for name, items in people.items()})


def _list(pairs: Iterable[tuple[bytes, bytes]]) -> tuple[int, int, list[tuple[int, int, int]]]:
    nothing = flags = 0
    entries = []
    for tag, raw in pairs:
        if tag == b"LVLD" and raw:
            nothing, flags = raw[0] & 0x7F, flags | (ALL_LEVELS if raw[0] & 0x80 else 0)
        elif tag == b"LVLF" and raw:
            flags |= raw[0]
        elif tag == b"LVLO" and len(raw) >= 10:
            level, ref, count = struct.unpack_from("<h2xIh", raw)
            entries.append((level, ref, count))
    return nothing, flags, entries


def _linked(paths: E.Files, kinds: set[bytes], tag: bytes, only: set[int] | None) -> Any:
    """(placed reference, the ID in this field) of those placed in the world."""
    for _, flags, ref, _, _, read in E.placed(paths, kinds):
        if not flags & E.DELETED and (only is None or ref in only):
            raw = dict(E._subrecords(read())).get(tag, b"")
            if len(raw) >= 4:
                yield ref, struct.unpack_from("<I", raw)[0]


def _asked_for(session: Any, query: str) -> tuple[Shelves, str, int] | None:
    shelves: Shelves | None = getattr(session, "shelves", None)
    level = (getattr(session, "saved_stats", None) or {}).get("level")
    name = shelves.item(query) if shelves else None
    return (shelves, name, level) if name and type(level) is int else None


def rows(session: Any, query: str, hits: list[dict[str, Any]], most: int) -> list[dict[str, Any]]:
    """The survey's hits for a thing: with those who may sell it, the nearest way first, and what belongs to
    somebody else last."""
    from vibqa.play import vision

    if not (about := _asked_for(session, query)):
        return hits
    shelves, name, level = about
    index, obs = session.world, session.cur
    cell, ranks = obs.get("cell_id"), session.saved_stats.get("faction_ranks") or {}
    lookup = getattr(index, "owner_match", None)
    marked = [{**hit, "note": THEFT} if lookup and hit.get("ref") and hit.get("type") in vision._ITEM_TYPES
              and lookup(hit["ref"], hit.get("cell") or cell, ranks) is False else hit for hit in hits]
    chance, shops = shelves.sellers(name, level), []
    if chance and hasattr(index, "provider_rows"):
        title = next((n for n in getattr(session, "goods_names", None) or () if n.casefold() == name), name)
        tried = {who for who, goods in errands.asked(session).items() if title in goods}
        details = {ref: {"_good": title, "sells": f"{title}, " + (
            "always in stock" if odds >= SURE else f"{100 * odds:.0f}% likely in stock")}
            for ref, odds in chance.items()}
        here = {p["ref"]: p for p in vision._live(session, "npc")}
        shops = [{**here[ref], **more} for ref, more in details.items()
                 if ref in here and not here[ref].get("dead") and not here[ref].get("hostile")]
        far = {ref: more for ref, more in details.items() if ref not in here}
        for row in index.provider_rows(far, cell, obs["pos"], SHOPS + len(tried)):
            ref = row.pop("_provider_ref")
            shops.append({**row, **vision._sells_again(session, ref)})
        shops = [row for row in shops if row["name"] not in tried][:SHOPS]
    free = [hit for hit in marked if hit.get("note") != THEFT]
    out = sorted(free[:most - len(shops)] + shops, key=lambda hit: (
        bool(hit.get("static")), hit.get("estimated_walk", math.inf)))
    return (out + [hit for hit in marked if hit.get("note") == THEFT][:OTHERS])[:most]


def _holding(session: Any, query: str, limit: int, theirs: bool = False) -> list[dict[str, Any]]:
    """The nearest containers that surely have it and that she has not emptied, or with `theirs` those that
    belong to somebody else. One that does not fill up again stays empty."""
    if not hasattr(index := getattr(session, "world", None), "holding"):
        return []
    done, lately = loot.searched(session), loot.emptied(session)
    ranks = (getattr(session, "saved_stats", None) or {}).get("faction_ranks") or {}
    return index.holding(
        query, session.cur.get("cell_id"), session.cur["pos"], limit,
        lambda ref, cell, refills: ref in (lately if refills else done)
        or (index.owner_match(ref, cell, ranks) is False) != theirs)


def put_away(session: Any, query: str, hits: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The survey's hits for a thing, with the containers and the people who surely have it. The Brush of
    Truepaint is on the dead thief. The survey knew only the one in a room without doors, and onward_try_041
    asked for it eight times (AI-470). batch1_knight_117 asked 18 times for a wine that lies in the chests of
    seven forts, and rode from fort to fort by guess.

    What is somebody else's, and who has it on them, is only named when she can get at it no other way."""
    from vibqa.play import vision

    at_hand = any(hit.get("sells") or hit.get("note") != THEFT and (
        hit.get("can_approach") or hit.get("getting_there")) for hit in hits)

    def rows(theirs: bool) -> list[dict[str, Any]]:
        return [{**hit, "has": row["has"], "how_many": row["how_many"], **({"note": THEFT} if theirs else {})}
                for row in _holding(session, query, CHESTS, theirs)
                for hit in vision._survey(session, row["ref"].casefold())[:1]
                if hit.get("can_approach") or hit.get("getting_there")]

    found = rows(False)
    if not found and not at_hand:
        found = rows(True)
        if about := _asked_for(session, query):
            shelves, name, _ = about
            goods = getattr(session, "goods_names", None) or ()
            title = next((n for n in goods if n.casefold() == name), name)
            found += [{**hit, "has": title} for who in shelves.holders(name)
                      for hit in vision._survey(session, who)
                      if hit["type"] in PEOPLE and hit["name"].casefold() == who.casefold()]
    if not found:
        return hits

    def order(hit: dict[str, Any]) -> tuple[bool, bool, float]:
        there = hit.get("can_approach") or hit.get("getting_there")
        return (bool(hit.get("static")), at_hand and hit.get("note") == THEFT,
                hit.get("estimated_walk", 0.0) if there else math.inf)

    return sorted([*found, *hits], key=order)[:vision._LIMIT]


def _had(session: Any, query: str) -> str | None:
    """That she has been through every container that surely had it, and has it no more. batch1_good_177 gave
    Din's Ashes to the museum. After that every survey said that nothing by that name is known, and three more
    expeditions went to the ruin they had come from."""
    index, done = getattr(session, "world", None), loot.searched(session)
    if not hasattr(index, "holding"):
        return None
    if _holding(session, query, 1) or _holding(session, query, 1, theirs=True):
        return None
    rows = index.holding(query, session.cur.get("cell_id"), session.cur["pos"], PLACES,
                         lambda ref, cell, refills: refills or ref not in done)
    if not rows or errands._held(session).get(rows[0]["has"]):
        return None
    places = ", ".join(f"{row['name']} ({row.get('cell_name') or row.get('region') or 'outdoors'})"
                       for row in rows)
    return (f"You have been through every container that surely had it: {places}. It is not in your pack: "
            "unless you left it there, you have given it away or sold it. Do not go and look for it again.")


def left_behind(session: Any, query: str) -> str | None:
    """What she put down herself and never took up again. vanilla_new_evil_063 dropped the orders that
    its quest waits for in a street, could not pick them up, and rode off to another town."""
    index, want = getattr(session, "world", None), " ".join(query.casefold().split())
    if not want or not hasattr(index, "place"):
        return None
    held = errands._held(session)
    for form, cell in loot.laid_down(session).items():
        name = session.name_of(None, form) or ""
        if name.casefold() == want and name not in held and (where := index.place(cell)):
            return (f"You put it down yourself in {where} and have not taken it up again. If a quest still "
                    "needs it, go back there, survey its name and take it with loot.")
    return None


def note(session: Any, query: str) -> str | None:
    """What the rows cannot say: where she left it, that nobody sells it, from when on they do, in how many
    places it lies in a container, and who carries it."""
    if left := left_behind(session, query):
        return left
    if places := list(dict.fromkeys(row.get("cell_name") or row.get("region") or "outdoors"
                                    for row in _holding(session, query, PLACES))):
        kept = f"Surely in a container, the nearest first: {', '.join(places)}."
    else:
        kept = _had(session, query)
    if not (about := _asked_for(session, query)):
        return kept
    shelves, name, level = about
    parts = [kept] if kept else []
    if not shelves.sellers(name, level):
        later = shelves.from_level(name, level)
        # A script can still put it on somebody's shelf, as those of Battlehorn Castle do.
        parts.append(f"Merchants have it from level {later} on." if later
                     else "No merchant is known to have it.")
    if who := shelves.holders(name):
        parts.append(f"Has it on them, by the game data: {' and '.join(who)}. From the living it is theft.")
    if who := shelves.carriers(name):
        parts.append("Carried by: " + ", ".join(who[:CARRIERS]) + ("." if len(who) <= CARRIERS else
                                                                   f" and {len(who) - CARRIERS} more."))
    magic = getattr(session, "magic", None)
    if any(kind == f"{i:08X}" for i in shelves.names[name]
           for kind, _ in (getattr(magic, "harvests", None) or {}).values()):
        parts.append("It grows: gather with its name as query finds the plants.")
    return " ".join(parts) or None
