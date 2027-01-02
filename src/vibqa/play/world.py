"""Static places, placements and directed load-door routes from the master and active plugins.

Coordinates describe the master file. Actor records are historical spawn placements, and the
index has no information about current actors, loot, locks or quest-dependent accessibility.
`search` can ask the last save where the people are by now (`whereabouts.py`).
"""

from __future__ import annotations

import gzip
import json
import math
import re
import struct
import zlib
from collections import Counter, defaultdict
from collections.abc import Callable, Collection, Container, Iterable, Iterator, Sequence
from contextlib import suppress
from functools import cached_property, lru_cache
from heapq import heapify, heappop, heappush, nsmallest
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import TYPE_CHECKING, Any, NamedTuple

import numpy as np

from vibqa.compare.ess_diff import SKILL_NAMES
from vibqa.play import advancement, commerce, hazards, magic, pits, plates, zones
from vibqa.play import esm_names as E
from vibqa.play.nav import NoWay, Way
from vibqa.play.protocol import ITEM_TYPES, fmt_id, parse_hex_id

if TYPE_CHECKING:
    from vibqa.play.nav.outside import Island
    from vibqa.play.nav.plan import Atlas, Reach

_VERSION = 52
_CELL_SIZE = 4096
_SCENERY_RADIUS = 640  # Allow for pivots at different heights within one structure.
_OPEN_WORLDSPACE = 0x3C
AT_GATE = 1000.0  # units: so near is she to a gate when she goes in
_SWEPT = 3000.0  # units: a gathering ground nearer than this to one that was swept is the same
_REGION_MAX_DOORS = 3
_DELETED, _DISABLED = 0x20, 0x800
_FORM_TYPES = E.NAMED_TYPES | {b"LVLC"}
_PLACED_TYPES = {b"REFR", b"ACHR", b"ACRE"}
_ACTOR_TYPES = {"NPC_", "CREA", "LVLC"}
_THINGS = {"WEAP", "ARMO", "CLOT", "MISC", "BOOK", "KEYM", "ALCH", "INGR", "SGST", "SLGM"}  # to pick up
_ABSENT = "ABSENT"  # a person or a creature that is switched off when the game begins
_STRUCTURES = {b"CELL", b"WRLD"}
_REFILLS = 0x02  # a container of which the game puts everything back after three days
_TOP_GROUPS = _FORM_TYPES | _STRUCTURES | {b"SCPT", b"QUST", b"PACK", b"STAT", b"WATR"}
_TYPE_QUERIES = {
    "actor": _ACTOR_TYPES,
    "container": {"CONT"},
    "creature": {"CREA", "LVLC"},
    "door": {"DOOR"},
    "item": ITEM_TYPES,
    "npc": {"NPC_"},
    "person": {"NPC_"},
    "place": {"CELL", "PLACE"},
    "spawn": _ACTOR_TYPES,
}
Point = tuple[float, float, float]
# Walkable spaces distinguish interior cell IDs from exterior worldspace IDs.
Space = tuple[bool, int] | tuple[bool, int, int]  # the last number: an island in that land


_NO_SEAT = re.compile(r"\b(?:beds?|bedrolls?|slab|altar|FURN)\b", re.IGNORECASE)


class _Cell(NamedTuple):
    name: str
    world: int | None
    grid: tuple[int, int] | None
    water: float | None = None  # the height of its surface
    burns: bool = False  # it is lava


class _Placement(NamedTuple):
    cell: int
    kind: str
    base: int
    name: str
    pos: Point
    teleport: tuple[float, float, float, float] | None
    link: int | None


_BEFORE = 250.0  # units from a door: near enough to use it
_AT_DRAWN = 400.0  # units: she stands so near to a door she goes through or comes out of
_SPARE = 6  # more results are measured than asked for: the straight line may have misled
_IN_THE_AIR, _UNDER_IT = 500.0, 800.0  # units above the land and the paths, and units round about


class _Record(NamedTuple):
    ref: int
    cell: int
    kind: str
    name: str
    pos: Point | None
    link: int | None = None
    approach: tuple[float, float, float, float] | None = None
    mapped_lock: bool = False
    loose_base: str | None = None
    later: bool = False  # a quest's thing that is switched off until the quest gets there
    leads: Sequence[int] = ()  # of a door that leads to one of these cells or lands: the game draws one
    opens_to: int | None = None  # of a door that is `later`: the one behind it
    stand: tuple[float, ...] | None = None  # where to use it, when nobody comes out there
    lock_beyond: bool = False  # of a door whose lock is on the one behind it: the game looks there too


# The arms of road signs (`CitySigns*` activators) carry the bare name of a city, and one is spelt "SkinGrad".
# Only cities have them: with any name on the map counted, the Shrine of Sanguine was a road sign too.
CITY_SIGNS = frozenset({
    "anvil", "bravil", "bruma", "cheydinhal", "chorrol", "imperial city", "kvatch", "leyawiin", "skingrad",
})


def is_road_sign(name: str) -> bool:
    """An activator named exactly after a city: a road sign pointing there."""
    return " ".join(str(name or "").casefold().split()) in CITY_SIGNS


_WHERE = re.compile(r"\b(?:in|inside|at|near|from|beside|behind)\b")
_OWNER = re.compile(r"[^\W\d_]+['’]s\b")


def _left(legs: dict[Space, list[tuple[float, Point]]], land: Space, xy: Point) -> float:
    """What is left to walk from a spot in this land."""
    return min((cost + math.dist(xy[:2], end[:2]) for cost, end in legs.get(land, ())), default=math.inf)


def _words(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


def _mesh_label(model: bytes) -> str:
    """A readable description from the visible model, never a reference or quest editor ID."""
    filename = E._zstr(model).replace("\\", "/").rsplit("/", 1)[-1]
    if not filename.lower().endswith(".nif") or "marker" in filename.lower():
        return ""
    words = re.findall(r"[A-Z]+(?=[A-Z][a-z]|\b)|[A-Z]?[a-z]+", filename[:-4])
    return " ".join(word for word in words if len(word) > 1)[:80]


@lru_cache(maxsize=8)
def _cell_scenery(data: str) -> dict:
    return json.loads(data)


def _services(aidt: bytes) -> list[str]:
    """TES4 NPC_ AI data. Capabilities do not imply stock, hours or willingness."""
    if len(aidt) != 12:
        return []
    flags, skill, cap = struct.unpack_from("<IbB", aidt, 4)
    offers = []
    if flags & (1 << 14) and 0 <= skill < len(SKILL_NAMES) and 0 < cap <= 100:
        offers.append("Trainer " + SKILL_NAMES[skill])
    if flags & (1 << 13):
        offers.append("Potion merchant")
    if flags & (1 << 11):
        offers.append("Spell merchant")
    if flags & (1 << 17):
        offers.append("Repair service")
    for bit, category in ((0, "Weapon"), (1, "Armor"), (2, "Clothing"), (3, "Book"), (10, "General")):
        if flags & (1 << bit):
            offers.append(category + " merchant")
    return offers


def offers_service(offers: list[str], term: str) -> bool:
    return any(o.casefold() == term or (term == "trainer" and o.startswith("Trainer ")) for o in offers)


def _next_start(windows: list, hour: float) -> int | None:
    """The hour at which the next of these (start, hours) begins. None while one of them runs."""
    if any((hour - s) % 24 < d for s, d in windows):
        return None
    return min(windows, key=lambda w: (w[0] - hour) % 24)[0]


def service_info(provider: dict, term: str) -> dict:
    """A provider's spell list is a search lead. Only the live menu can confirm a sale."""
    offers = provider["offers"]
    if term.startswith("spell merchant ") and "Spell merchant" in offers:
        query = term.removeprefix("spell merchant ").strip()
        novice = query == "novice" or query.startswith("novice ")
        if novice:
            query = query[6:].strip()
        matches = [
            {k: v for k, v in spell.items() if k != "effects" and v != ""}
            for spell in provider.get("spells", [])
            if (not novice or spell.get("base_min_skill") == 0)
            and any(query in word.casefold() for word in (spell["name"], spell["school"], *spell["effects"]))
        ]
        if matches:
            matches.sort(key=lambda spell: (spell.get("base_min_skill", 101), spell["name"]))
            return {"possible_services": offers, "possible_spells": matches[:3]}
    if offers_service(offers, term):
        return {"possible_services": offers}
    return {}


def _seller_spells(data: bytes, catalog: magic.Catalog, skills: advancement.Training) -> list[dict]:
    spells = []
    for field, raw in E._subrecords(data):
        if field != b"SPLO" or len(raw) != 4:
            continue
        form = fmt_id(struct.unpack("<I", raw)[0])
        spell = catalog.describe(form)
        if spell.get("kind") != "spell" or not spell.get("name"):
            continue
        entry = {"name": spell["name"], "school": skills.skill(spell) or ""}
        entry["effects"] = [effect["effect"] for effect in spell.get("effects", [])]
        if form in skills.spell_min_skill:
            entry["base_min_skill"] = skills.spell_min_skill[form]
        if entry not in spells:
            spells.append(entry)
    return spells


class World:
    """An index of master-file placements. Static search results are never live action targets."""

    def __init__(
        self,
        cells: dict[int, _Cell],
        worlds: dict[int, str],
        records: list[_Record],
        risks: dict[str, dict] | None = None,
        providers: dict[str, dict] | None = None,
        books: dict[str, tuple[str, str]] | None = None,
        owners: dict[str, list[int] | None] | None = None,
        schedules: dict[str, list] | None = None,
        scenery: dict[str, str] | None = None,
        kept: dict[str, tuple[str, list[tuple[int, int, bool]]]] | None = None,
        unlocked: dict[str, list[list[int]]] | None = None,
        renamed: dict[int, str] | None = None,
    ) -> None:
        self._kept = kept or {}
        self._renamed = renamed or {}  # what a quest calls a cell later on
        self.hers: Callable[[str], bool] | None = None  # whether a house is hers by now, once she plays
        self.files = ""  # the signature of the game files it was made from
        self._scenery = scenery or {}
        self._owners = owners or {}
        self._schedules = schedules or {}
        self._unlocked = unlocked or {}  # person -> the hours in which they leave their doors unlocked
        self._people: dict[str, list[_Record]] = defaultdict(list)
        self._absent: dict[str, list[_Record]] = defaultdict(list)  # until a quest brings them on
        self.providers = providers or {}
        self._providers = [r for r in records if r.kind == "NPC_" and fmt_id(r.ref) in self.providers]
        self._skill_books: dict[str, list[tuple[_Record, str]]] = defaultdict(list)
        self._loose: dict[str, list[_Record]] = defaultdict(list)
        self.hazards = {ref: info for ref, info in (risks or {}).items() if "effect" in info}
        self.restoratives = {ref: info for ref, info in (risks or {}).items() if "restores" in info}
        self.plates: dict[str, list[plates.Plate]] = defaultdict(list)
        self.pits: dict[str, list[pits.Pit]] = defaultdict(list)
        self.deadly: dict[str, list[zones.Zone]] = defaultdict(list)  # touch it and die (AI-788)
        for info in (risks or {}).values():
            if "deadly" in info:
                self.deadly[info["cell"]].append(zones.read(info["deadly"]))
            if "pit" in info:
                self.pits[info["cell"]].append(pits.Pit(tuple(info["pos"]), tuple(info["pit"]), info["turn"]))
            if "plate" in info:
                self.plates[info["cell"]].append(
                    plates.Plate(tuple(info["pos"]), info["plate"], info["trap"]))
        self._cells = cells
        self._worlds = worlds
        self._by_ref = {r.ref: r for r in records if r.kind == "DOOR"}
        self._uncross()
        self._by_name: dict[str, list[_Record]] = defaultdict(list)
        self._by_type: dict[str, dict[int, list[_Record]]] = defaultdict(lambda: defaultdict(list))
        self._edges: dict[Space, list[tuple[Space, _Record]]] = defaultdict(list)
        self._regions: dict[Space, str] = {}
        self._ways_in: dict[int, frozenset[int]] = {}
        self._map_points: dict[str, list[_Record]] = defaultdict(list)
        self._landmarks: dict[int, list[_Record]] = defaultdict(list)
        self._incoming: dict[int, list[tuple[_Record, _Record]]] = defaultdict(list)
        for record in records:
            if record.kind == _ABSENT:
                self._absent[_words(record.name)].append(record)
                continue
            if record.loose_base:
                self._loose[record.loose_base].append(record)
            if record.kind == "NPC_":
                self._people[_words(record.name)].append(record)
            if record.kind == "BOOK" and books and (book := books.get(fmt_id(record.ref))):
                base, skill = book
                self._skill_books[skill].append((record, base))
            if record.kind in ("PLACE", "MAP_STOP"):
                self._map_points[_words(record.name)].append(record)
                if record.kind == "MAP_STOP":
                    continue  # Parent-controlled. Only resolve when named by the live map.
                if record.pos and record.name and (where := cells.get(record.cell)) and where.world:
                    self._landmarks[where.world].append(record)
            self._by_name[_words(self._name(record))].append(record)
            self._by_type[record.kind][record.cell].append(record)
            dest = self._by_ref.get(record.link) if record.link is not None else None
            if dest is not None and not dest.later and self._space(record.cell) != self._space(dest.cell):
                self._edges[self._space(record.cell)].append((self._space(dest.cell), record))
                if self._space(dest.cell)[0] and self._space(record.cell)[0]:
                    self._incoming[self._space(dest.cell)].append((record, dest))

        self._link_by_chance()
        self._link_by_quest()
        self._islands: dict[Space, Island] = {}
        self._on_island: dict[int, Space] = {}  # door by door
        self._aloft: dict[int, _Record] = {}  # far above the land and the paths. Whether one gets at them...
        self._stands: Callable[[int, Sequence[float]], bool] | None = None  # ...the floors tell
        self._hangs: dict[int, bool] = {}

    def part(self, islands: Iterable[Island]) -> None:
        """Make places of their own of the islands of the open air: only their doors lead to them.

        Nanette Don's house has a door to a balcony, and batch1_neutral_120 stood below it. The gate of the
        lighthouse of Anvil is on its roof. When none of the doors of an island can be got to by another way,
        there must be one to it that the data do not show, and it stays a part of the land."""
        every = frozenset().union(*(island.doors for island in islands))
        for n, island in enumerate(islands):
            land = (True, island.space)
            rooms = {self._space(self._by_ref[self._by_ref[ref].link].cell) for ref in island.doors}
            if any(self._leads(room, land, every) for room in rooms):
                self._islands[*land, n] = island
                self._on_island |= dict.fromkeys(island.doors, (*land, n))
        edges, incoming = self._edges, self._incoming
        self._edges, self._incoming = defaultdict(list), defaultdict(list)
        for ways in edges.values():
            for to, door in ways:
                there = self._place(self._by_ref[door.link]) if door.link in self._by_ref else to
                self._edges[self._place(door)].append((there, door))
        for ways in incoming.values():
            for door, landing in ways:
                self._incoming[self._place(landing)].append((door, landing))
        for made in ("_sides", "planes", "atlas"):
            with suppress(AttributeError):
                delattr(self, made)

    @cached_property
    def atlas(self) -> Atlas:
        """Whoever asks for a way to anywhere asks this one."""
        from vibqa.play.nav.plan import Atlas

        return Atlas(self)

    def _leads(self, room: Space, outside: Space, without: frozenset[int]) -> bool:
        """Whether one comes from this room to that land through rooms alone, and by none of those doors."""
        seen, todo = {room}, [room]
        while todo:
            for to, door in self._edges.get(todo.pop(), ()):
                if to in seen or door.ref in without or door.link in without:
                    continue
                if to == outside:
                    return True
                seen.add(to)
                if not to[0]:
                    todo.append(to)
        return False

    def hanging(self, grid: Any, land: Any, stands: Callable[[int, Sequence[float]], bool]) -> None:
        """Note the things of the open world that may hang in the air, far above the land and every path.
        `stands` tells of a cell and a spot whether there is a floor in reach of it. A chest on top of a ruin
        has one.

        The siege engine before Bruma has a Sigil Stone, 1,100 units up, long before it comes. In front of the
        open gate rt_life_12 was sent to it five times, and stood below it (AI-617)."""
        if grid is None or land is None:
            return
        self._stands, self._aloft, self._hangs = stands, {}, {}
        for kind, cells in self._by_type.items():
            for r in (r for cell, rows in cells.items() if self._space(cell) == (True, _OPEN_WORLDSPACE)
                      for r in rows) if kind not in ("DOOR", "PLACE", "CELL") else ():
                floor = land.height(_OPEN_WORLDSPACE, *r.pos[:2]) if r.pos and r.name else None
                if floor is not None and r.pos[2] - floor > _IN_THE_AIR and len(self._place(r)) == 2 and all(
                        abs(grid.pts[i][2] - r.pos[2]) > _IN_THE_AIR
                        for _, i in grid.near(*r.pos[:2], _UNDER_IT)):
                    self._aloft[r.ref] = r

    def no_walk(self, ref: Any, cell_id: Any, pos: Sequence[float] | None,
                at: Sequence[float] | None = None) -> NoWay | None:
        """Why no walk under the open sky leads from here to this door or thing: only doors lead up to an
        island, and off one that is too high to drop from. `at` is where the thing is now, if known."""
        ref, cell = parse_hex_id(ref) if ref else None, parse_hex_id(cell_id)
        if not self._islands or not pos or len(pos) < 3 or cell not in self._cells or not (
                here := self._at(cell, pos))[0]:
            return None
        known = self._by_ref.get(ref) or (None if at else self._placed.get(ref))
        if known and known.kind not in _ACTOR_TYPES and self._space(known.cell) == here[:2]:
            there, at = self._place(known), known.approach or known.pos
        elif at and not known:
            there = self._at(cell, at)
        else:
            return None
        if there == here or there not in self._islands and self._islands[here].down:
            return None
        way = self.atlas.reach(cell, pos).to((there, None), at)
        return NoWay("onto_island" if there in self._islands else "off_island", round(at[2] - pos[2]),
                     fmt_id(way.steps[0][0].ref) if way and way.steps and not way.unsure else None)

    def hangs(self, ref: Any) -> bool:
        """Whether that thing is out of reach in the air."""
        return self._in_the_air(parse_hex_id(ref) or 0)

    def _in_the_air(self, ref: int) -> bool:
        """Looked at when it is asked for first."""
        if (thing := self._aloft.get(ref)) is None or self._stands is None:
            return False
        if thing.ref not in self._hangs:
            self._hangs[thing.ref] = not self._stands(thing.cell, thing.pos)
        return self._hangs[thing.ref]

    def _place(self, record: _Record) -> Space:
        return self._at(record.cell, record.approach or record.pos)

    def _at(self, cell: int, pos: Sequence[float] | None) -> Space:
        """What hangs together on foot round this point."""
        space = self._space(cell)
        if not self._islands or not space[0] or pos is None or len(pos) < 3:
            return space
        square = (int(pos[0] // _CELL_SIZE), int(pos[1] // _CELL_SIZE))
        return next((at for at in self._near_islands.get((space[1], *square), ())
                     if self._islands[at].holds(pos)), space)

    @cached_property
    def _near_islands(self) -> dict[tuple[int, int, int], list[Space]]:
        """By worldspace and square of the land."""
        out: dict[tuple[int, int, int], list[Space]] = defaultdict(list)
        for at, island in self._islands.items():
            for square in island.squares(_CELL_SIZE):
                out[island.space, *square].append(at)
        return out

    def _link_by_chance(self) -> None:
        """The random planes of Oblivion hang together by doors that the game links when they are used
        (`TESObjectDOOR::FindRandomTeleportTarget`): with a door of a listed place whose own list names this
        one. The tower with the Sigil Stone is behind "The Tower Portal". rt_shara_09 searched for the stone
        and read "no route" (AI-568). Gates of Tamriel stay out: they are no way to anywhere she could ask
        for."""
        self.by_chance: list[_Record] = []
        self.came_by: int | None = None  # the plane of Oblivion she is in: its towers lead back to it
        self.gate_in: int | None = None  # the gate she went in by: she comes out there again
        self.fallen: dict[int, int] = {}  # where the lot has fallen: door by door, both ways
        self.evil: frozenset[int] = frozenset()  # guilds whose halls are shut to all but their own
        self.ranks: Callable[[], dict[str, int]] = dict  # her guilds
        self.lost: Callable[[int], bool] = frozenset().__contains__  # who is dead or gone by the last save
        doors = [r for r in self._by_ref.values() if r.leads and r.link is None]
        inside: dict[int, list[_Record]] = defaultdict(list)
        for door in doors:
            inside[self._space(door.cell)[1]].append(door)
        for door in doors:
            here = self._space(door.cell)
            if here == (True, _OPEN_WORLDSPACE):
                continue
            for place in door.leads:
                back = [other for other in inside.get(place, ()) if here[1] in other.leads]
                for other in back[:1] if place == _OPEN_WORLDSPACE else back:
                    self.by_chance.append(door._replace(link=other.ref))
                    self._edges[here].append((self._space(other.cell), self.by_chance[-1]))

    def _link_by_quest(self) -> None:
        """24 doors come only when their quest gets that far: the Great Gate before Bruma, the way into the
        Temple of the One, a painting. What lies behind one is worth asking for only then, so each counts as
        a way when there is no other. rt_life_29 stood before the open Great Gate, read "no route" to it, and
        Martin was slain while it looked for another (AI-680)."""
        self._later_ways: dict[Space, list[tuple[Space, _Record]]] = defaultdict(list)
        for door in [r for r in self._by_ref.values() if r.later and r.opens_to]:
            other = self._by_ref.get(door.opens_to)
            if other is None or (there := self._space(other.cell)) == (here := self._space(door.cell)):
                continue
            self._later_ways[here].append((there, door._replace(link=other.ref)))
            if other.link == door.ref:  # and out again
                self._later_ways[there].append((here, other))
        self.quest_doors = frozenset(door.ref for ways in self._later_ways.values() for _, door in ways
                                     if door.later)

    def drawn_by_lot(self, ref: str) -> bool:
        """Whether the game draws where this door leads."""
        door = self._by_ref.get(parse_hex_id(ref))
        return bool(door and door.leads and door.link is None)

    def may_lead(self, door: _Record) -> bool:
        """Whether that door can lead there. The game draws once and links the two for good, and it draws none
        that has its other end already. Urzara took each of five for unknown up to 20 times (AI-864)."""
        return not door.leads or (self.fallen.get(door.ref, door.link) == door.link
                                  and self.fallen.get(door.link, door.ref) == door.ref)

    def drawn(self, before: Any, pos: Sequence[float], after: Any, at: Sequence[float]
              ) -> tuple[int, int] | None:
        """The door drawn by lot that she has just gone through, and the one she came out of."""
        here, there = (self._space(parse_hex_id(cell)) for cell in (before, after))
        pairs = [(math.dist(pos[:3], door.pos) + math.dist(at[:3], other.pos), door.ref, other.ref)
                 for door in self.by_chance if self._space(door.cell) == here
                 and (other := self._by_ref[door.link]).pos and door.pos and self._space(other.cell) == there
                 and math.dist(pos[:3], door.pos) <= _AT_DRAWN and math.dist(at[:3], other.pos) <= _AT_DRAWN]
        return min(pairs)[1:] if pairs else None

    def gate_out(self, cell: int | None, goal: int | None, plane: int | None) -> _Record | None:
        """The gate that leads out of the plane of Oblivion she is in, for a goal that is not in it."""
        if goal not in self._cells or not self.behind_gate(fmt_id(cell)) or (
                self._sides.get(self._space(goal)) != self._sides[True, _OPEN_WORLDSPACE]):
            return None
        return self.gate_of(plane)

    def gate_of(self, plane: int | None) -> _Record | None:
        """The gate in this plane of Oblivion that leads back to Tamriel."""
        return next((door for door in self.by_chance if self.leads_home(door)
                     and self._space(door.cell) == (True, plane)), None)

    @staticmethod
    def leads_home(door: _Record) -> bool:
        return _OPEN_WORLDSPACE in door.leads

    def plane(self, cell: int | None) -> int | None:
        """The land of Oblivion this cell is a part of, if it is one."""
        land = self._cells[cell].world if cell in self._cells else None
        return land if land in self.planes else None

    @cached_property
    def planes(self) -> frozenset[int]:
        """The lands of Oblivion."""
        home = self._sides.get((True, _OPEN_WORLDSPACE))
        return frozenset(space[1] for space, side in self._sides.items() if space[0] and side != home
                         ) if home is not None else frozenset()

    def elsewhere(self, door: _Record, dest: Space) -> bool:
        """Whether that door leads to another plane than the one she came by."""
        return bool(self.came_by and door.leads and dest[0] and dest[1] not in (
            self.came_by, _OPEN_WORLDSPACE))

    def person(self, ref: int) -> tuple[str, str] | None:
        """(name, town) of somebody the master file has placed."""
        record = self._person_record(ref)
        return (self._name(record), self._region(record.cell)) if record and record.name else None

    def stood(self, ref: int) -> tuple[int, Point]:
        """(cell, position) that the files give somebody or something. Cell 0 when they place nothing so."""
        record = self._person_record(ref) or self._placed.get(ref)
        return (record.cell, record.pos) if record and record.pos else (0, (0.0, 0.0, 0.0))

    def _person_record(self, ref: int) -> _Record | None:
        return self._persons.get(ref)

    @cached_property
    def _persons(self) -> dict[int, _Record]:
        return {r.ref: r for rows in (*self._people.values(), *self._absent.values()) for r in rows}

    def placed_name(self, ref: str | int | None) -> str | None:
        """The master file's name for a placed reference. AI-338: Knights of the Nine gives each chapel's
        Altar of the Nine a base of its own, so the live altar in Chorrol (`00010491`, base `01000E6A`)
        had no name, and survey dropped the master file's entry for it as live. Haiku e479 walked out of
        the chapel and back again looking for it."""
        key = parse_hex_id(ref) if isinstance(ref, str) else ref
        if key is None:
            return None
        return (self._name(record) or None) if (record := self._placed.get(key)) else None

    @cached_property
    def _placed(self) -> dict[int, _Record]:
        return {r.ref: r for kinds in self._by_type.values() for rows in kinds.values() for r in rows}

    def _open_air(self, space: Space) -> bool:
        """Whether one can walk away from there under the open sky."""
        return space[0] and space not in self._islands

    def _space(self, cell: int) -> Space:
        world = self._cells[cell].world
        return (False, cell) if world is None else (True, world)

    @cached_property
    def _sides(self) -> dict[Space, int]:
        """Which spaces hang together without an Oblivion Gate: Tamriel with all its rooms, and each plane of
        Oblivion with its towers."""
        near: dict[Space, set[Space]] = defaultdict(set)
        for space, ways in self._edges.items():
            for dest, door in ways:
                if _words(door.name) != "oblivion gate":
                    near[space].add(dest)
                    near[dest].add(space)
        sides: dict[Space, int] = {}
        for start in near:
            todo = [] if start in sides else [start]
            while todo:
                if (space := todo.pop()) not in sides:
                    sides[space] = len(sides) if space == start else sides[start]
                    todo.extend(near[space])
        return sides

    @cached_property
    def _burning(self) -> frozenset[int]:
        lands = {(True, info.world) for info in self._cells.values() if info.burns and info.world is not None}
        return frozenset(self._sides[land] for land in lands if land in self._sides)

    def behind_gate(self, cell_id: Any) -> bool:
        """Whether this is in a plane of Oblivion with lava, or in one of its caves and towers: she came
        through an Oblivion Gate. Paradise, the dreams and the Shivering Isles are none."""
        cell, home = parse_hex_id(cell_id), self._sides.get((True, _OPEN_WORLDSPACE))
        side = self._sides.get(self._space(cell)) if cell in self._cells else None
        return side is not None and side != home and side in self._burning

    def into_oblivion(self, ref: Any) -> bool:
        """Whether this door in Tamriel or one of its rooms leads into Oblivion."""
        door, home = self._by_ref.get(parse_hex_id(ref)), self._sides.get((True, _OPEN_WORLDSPACE))
        if door is None or self._sides.get(self._space(door.cell)) != home:
            return False
        other = self._by_ref.get(door.link) if door.link is not None else None
        return bool(door.leads) if other is None else self.behind_gate(fmt_id(other.cell))

    def cell_at(self, cell: int, pos: Sequence[float]) -> int | None:
        """The cell of this place. Of people outdoors a save names only the land."""
        return cell if cell not in self._worlds else self._grid_cell(
            cell, tuple(math.floor(axis / _CELL_SIZE) for axis in pos[:2]))

    def same_space(self, cell_id: str, other: str) -> bool:
        """Whether both cells share a continuous coordinate space in the index."""
        left, right = parse_hex_id(cell_id), parse_hex_id(other)
        if left is None or right is None or left not in self._cells or right not in self._cells:
            return False
        return self._space(left) == self._space(right)

    def site(self, cell_id: Any) -> frozenset[Space]:
        """All that hangs together with this place without the open land: a cave with its lower halls, or a
        plane of Oblivion with its towers. Nothing for a place in the open."""
        space, lands = self.space_of(cell_id), self.planes if self.behind_gate(cell_id) else ()
        if space is None or space[0] and space[1] not in lands:
            return frozenset()
        near = defaultdict(set)
        for at, ways in self._edges.items():
            near[at[:2]] |= {to[:2] for to, _ in ways if not to[0] or to[1] in lands}
        found, todo = {space}, [space]
        while todo:
            new = near[todo.pop()] - found
            found |= new
            todo += new
        return frozenset(found)

    def space_of(self, cell_id: Any) -> Space | None:
        """The room or the land this cell is a part of."""
        cell = parse_hex_id(cell_id)
        return self._space(cell) if cell in self._cells else None

    def _uncross(self) -> None:
        """Whoever comes through a door is set down before its partner, so that is where to stand to use it.
        Not at nine doors in four places: there two of them have each other's spot (AI-672)."""
        linked = [r for r in self._by_ref.values() if r.approach and r.pos]
        for r in linked:
            if math.dist(r.approach[:2], r.pos[:2]) > E.CROSSED:
                near = [o.approach for o in linked if o.cell == r.cell and o is not r and math.dist(
                    o.approach[:2], r.pos[:2]) <= _BEFORE]
                self._by_ref[r.ref] = r._replace(
                    stand=min(near, key=lambda at: math.dist(at[:3], r.pos), default=r.pos))

    def lava(self, cell_id: Any) -> float | None:
        """The height of the water in this cell, when it burns."""
        cell = self._cells.get(parse_hex_id(cell_id))
        return self.water(cell_id) if cell is not None and cell.burns else None

    def worldspace(self, cell_id: str) -> str | None:
        """The exterior worldspace ID, or None for interiors and unknown cells."""
        cell = parse_hex_id(cell_id)
        return fmt_id(self._cells[cell].world) if cell is not None and cell in self._cells else None

    def area_kind(self, cell_id: str) -> str | None:
        """The open world and a walled city are both outdoors but separated by load doors."""
        cell = self._cells.get(parse_hex_id(cell_id))
        if not cell:
            return None
        if cell.world is None:
            return "interior"
        return "open world" if cell.world == _OPEN_WORLDSPACE else "separate exterior"

    def _region(self, cell: int) -> str:
        space = self._space(cell)
        if space not in self._regions:
            self._regions[space] = self._find_region(space)
        return self._regions[space]

    def _find_region(self, origin: Space) -> str:
        def name(world: int) -> str:
            return self._worlds.get(world, "").strip() if world != _OPEN_WORLDSPACE else ""

        exterior, ref = origin
        if exterior:
            return name(ref)
        visited = {origin}
        frontier = {origin}
        for _ in range(_REGION_MAX_DOORS):
            next_rooms = set()
            exits = set()
            for room in frontier:
                for dest, door in self._edges.get(room, ()):
                    if dest in visited or self._by_ref[door.link].link != door.ref:
                        continue
                    if dest[0]:
                        if name(dest[1]):
                            exits.add(dest[1])
                    else:
                        next_rooms.add(dest)
            if exits:
                return name(next(iter(exits))) if len(exits) == 1 else ""
            if not next_rooms:
                break
            visited.update(next_rooms)
            frontier = next_rooms
        return ""

    def walk_estimates(
        self, cell_id: str, pos: list[float], target: str, stops: list[str]
    ) -> tuple[float, dict[str, float]] | None:
        """Estimate remaining walks from here and from eligible map stops to a named one."""
        matches = self._map_points.get(_words(target), ())
        return self._walks(cell_id, pos, list(matches), stops) if len(matches) == 1 else None

    def walks_to(
        self, cell_id: str, pos: list[float], place: str, spot: list[float] | None, stops: list[str]
    ) -> tuple[float, dict[str, float]] | None:
        """The same to a spot in the cell `place`, or to the doors it is entered by when it is indoors."""
        cell = parse_hex_id(place)
        if cell not in self._cells:
            return None
        if self._cells[cell].world is not None:
            goals = [_Record(0, cell, "", "", tuple(spot[:3]))] if spot else []
        else:
            goals = self._doors_outside(cell)
        return self._walks(cell_id, pos, goals, stops)

    def _doors_outside(self, cell: int) -> list[_Record]:
        """The doors outdoors that lead to this room, through as few rooms as there are."""
        seen = frontier = {self._space(cell)}
        while frontier:
            ways = [(dest, door) for room in frontier for dest, door in self._edges.get(room, ())]
            if out := [self._by_ref[door.link] for dest, door in ways if dest[0]]:
                return out
            frontier = {dest for dest, _ in ways} - seen
            seen = seen | frontier
        return []

    def leads_into(self, ref: Any, cell_id: Any) -> bool:
        """Whether this door is on the way into that room, through as few rooms as there are: the front door
        of a house for its cellar too. A house over the sewers is no way to all that lies in them."""
        door, cell = self._by_ref.get(parse_hex_id(ref)), parse_hex_id(cell_id)
        if door is None or cell not in self._cells:
            return False
        if self._cells[cell].world is not None:
            other = self._by_ref.get(door.link) if door.link else None
            return other is not None and other.cell == cell
        if cell not in self._ways_in:
            self._ways_in[cell] = self._doors_into((False, cell))
        return door.ref in self._ways_in[cell]

    def _doors_into(self, room: Space) -> frozenset[int]:
        """Every door that brings one a room nearer to this one, up to those that stand outdoors."""
        doors, seen, frontier = set(), {room}, {room}
        while frontier:
            ways = [(dest, door) for near in frontier for dest, door in self._edges.get(near, ())
                    if dest not in seen]
            doors.update(door.link for _, door in ways if self._by_ref[door.link].link == door.ref)
            frontier = set() if any(dest[0] for dest, _ in ways) else {dest for dest, _ in ways}
            seen |= frontier
        return frozenset(doors)

    def _walks(
        self, cell_id: str, pos: list[float], goals: list[_Record], stops: list[str]
    ) -> tuple[float, dict[str, float]] | None:
        """Work backwards from the destination through directed exterior gates. Distances
        are straight lines within a worldspace. No coordinates cross a loading door. A land that no gate
        leads to is entered through a house, like the courtyard of Castle Kvatch. rt_shara_58 set out for it
        from the Imperial City on foot, because this walk was unknown (AI-736).
        """
        cell = parse_hex_id(cell_id)
        if cell not in self._cells or not pos or self._cells[cell].world is None:
            return None
        todo = [(0.0, g.ref, g) for g in goals if g.pos and self._cells[g.cell].world is not None]
        if not todo:
            return None
        settled = set()
        legs: dict[int, list[tuple[float, Point]]] = defaultdict(list)
        origin = self._at(cell, pos)
        while todo or (origin not in legs and (todo := self._through_houses(legs))):
            cost, ref, point = heappop(todo)
            if ref in settled or point.pos is None:
                continue
            settled.add(ref)
            space = self._place(point)
            legs[space].append((cost, point.pos))
            for door, landing in self._incoming[space]:
                if door.ref not in settled and landing.pos:
                    heappush(todo, (cost + math.dist(landing.pos[:2], point.pos[:2]), door.ref, door))

        here = _left(legs, origin, pos)
        estimates = {}
        for name in stops:
            points = self._map_points.get(_words(name), ())
            if len(points) == 1 and points[0].pos:
                d = _left(legs, self._place(points[0]), points[0].pos)
                if math.isfinite(d):
                    estimates[name] = d
        return here, estimates

    def _through_houses(self, legs: dict[Space, list[tuple[float, Point]]]
                        ) -> list[tuple[float, int, _Record]]:
        """The doors of the next lands from which houses lead to those in `legs`, each with the walk that is
        left behind the house. The way through the house itself is not counted."""
        rooms = [(_left(legs, land, door.pos), room) for land in legs
                 for room, door in self._edges.get(land, ()) if not room[0] and door.pos]
        heapify(rooms)
        found, seen = [], set()
        while rooms:
            cost, room = heappop(rooms)
            if room in seen:
                continue
            seen.add(room)
            for dest, door in self._edges.get(room, ()):
                if not dest[0]:
                    heappush(rooms, (cost, dest))
                elif dest not in legs and (out := self._by_ref[door.link]).pos:
                    found.append((cost, out.ref, out))
        heapify(found)
        return found

    def exits(self, cell_id: str, pos: list[float], previous: str | None, limit: int) -> list[dict]:
        """Linked departures from this interior or worldspace, keeping return doors available."""
        cell = parse_hex_id(cell_id)
        if cell not in self._cells:
            return []
        origin = self._at(cell, pos)
        edges = {door.ref: (space, door) for space, door in self._edges.get(origin, ())}.values()
        # From a city the nearest eight loading doors may all enter houses. Preserve
        # nearby exits to other exterior spaces, without promoting distant cities
        # across the wilderness. Keep room for local doors and intentional returns.
        departures = []
        if origin[0]:
            departures = nsmallest(
                min(2, limit),
                (door for space, door in edges if space[0] and self._distance(pos, door) <= 3 * _CELL_SIZE),
                key=lambda door: (self._distance(pos, door), door.ref),
            )
        ranked = nsmallest(
            limit,
            edges,
            key=lambda pair: (
                pair[1] not in departures,
                bool(previous and self.door_destination(fmt_id(pair[1].ref)) == previous),
                self._distance(pos, pair[1]),
                pair[1].ref,
            ),
        )
        return [self._describe(door) for _, door in ranked]

    def way_out(self, cell_id: str, pos: list[float], shut: set[str] | dict[str, Any] = frozenset()
                ) -> str | None:
        """The first door on the best way from a building or cave to the open air."""
        cell = parse_hex_id(cell_id)
        if cell not in self._cells or self._space(cell)[0]:
            return None
        way = self._out(cell, pos, shut, self._open_air)
        return fmt_id(way.steps[0][0].ref) if way else None

    def open_land(self, cell_id: str, pos: list[float], shut: set[str] | dict[str, Any] = frozenset()
                  ) -> tuple[str, str, Point] | None:
        """From a room or a walled city to the open world: the first door on the way, and the cell and the
        place where she comes out."""
        cell, land = parse_hex_id(cell_id), (True, _OPEN_WORLDSPACE)
        if cell not in self._cells or self._at(cell, pos) == land or not (
                way := self._out(cell, pos, shut, lambda space: space == land)):
            return None
        out = self._by_ref[way.out]
        return (fmt_id(way.steps[0][0].ref), fmt_id(out.cell), out.pos) if out.pos else None

    def _out(self, cell: int, pos: Sequence[float], shut: Iterable[Any],
             there: Callable[[Space], bool]) -> Way | None:
        """The best way to a space that is `there`, by doors that are there now."""
        off = frozenset(parse_hex_id(ref) for ref in shut)
        way = self.atlas.reach(cell, pos, self.atlas.can._replace(shut=off)).out(there)
        return way if way and way.unsure < 2 else None


    def beside(self, cell: Any, pos: Any, other: Any, reach: float) -> bool:
        """Whether this place outdoors is at most `reach` from another cell of the same land."""
        here, there = (self._cells.get(parse_hex_id(c)) for c in (cell, other))
        if not here or not there or not here.grid or not there.grid or here.world != there.world:
            return False
        off = (max(n * _CELL_SIZE - at, 0.0, at - (n + 1) * _CELL_SIZE)
               for n, at in zip(there.grid, pos[:2], strict=True))
        return math.hypot(*off) <= reach

    def door_destination(self, ref: str) -> str | None:
        door = self._by_ref.get(parse_hex_id(ref))
        if door and not door.link:
            return ""  # a known in-place gate, distinct from a missing record
        other = self._by_ref.get(door.link) if door else None
        return fmt_id(other.cell) if other else None

    def doors_between(self, before: str, after: str) -> list[str]:
        """The doors that lead from the one house or land straight into the other."""
        a, b = parse_hex_id(before), parse_hex_id(after)
        if a not in self._cells or b not in self._cells or self._space(a) == self._space(b):
            return []
        return [fmt_id(d.ref) for d in self._by_ref.values()
                if d.link and d.cell in self._cells and self._space(d.cell) == self._space(a)
                and (other := self._by_ref.get(d.link)) and self._space(other.cell) == self._space(b)]

    def entered_by(self, before: str, cell_id: str, pos: list[float]) -> str | None:
        """The door of this cell she has just come through from the cell before: the one she stands at."""
        doors = [d for d in self._by_ref.values() if d.cell == parse_hex_id(cell_id) and (
            other := self._by_ref.get(d.link)) and other.cell == parse_hex_id(before) and d.approach]
        near = min(doors, key=lambda d: math.dist(d.approach[:3], pos[:3]), default=None)
        return fmt_id(near.ref) if near else None

    def behind(self, ref: str) -> tuple[int, Point] | None:
        """The cell behind a load door, and the place of the door on that side."""
        door = self._by_ref.get(parse_hex_id(ref))
        other = self._by_ref.get(door.link) if door and door.link else None
        return (other.cell, other.pos) if other else None

    def dead_end(self, ref: str) -> bool:
        """Whether this door inside a building leads to rooms with no other way out than back through it."""
        door, at = self._by_ref.get(parse_hex_id(ref)), self.behind(ref)
        if not at or not at[1] or self._space(door.cell)[0] or self._space(at[0])[0]:
            return False
        return self._out(at[0], at[1], {fmt_id(door.link)}, self._open_air) is None

    def door_link(self, ref: str) -> str | None:
        """The reciprocal door of a same-cell door pair (the Runed Portal 000C529F <-> 000C6C2F in Blood
        Feast), or None."""
        door = self._by_ref.get(parse_hex_id(ref))
        other = self._by_ref.get(door.link) if door and door.link else None
        if not other or other.kind != "DOOR" or other.cell != door.cell or other.link != door.ref:
            return None
        return fmt_id(other.ref)

    def interior_link(self, cell_id: str, ref: str) -> tuple[str, Point, Point] | None:
        """Walkable sides of a reciprocal door pair inside one interior, in travel order."""
        door = self._by_ref.get(parse_hex_id(ref))
        if not door or door.kind != "DOOR" or door.cell != parse_hex_id(cell_id) or not door.link:
            return None
        other = self._by_ref.get(door.link)
        if (
            not other or other.kind != "DOOR" or other.cell != door.cell or other.link != door.ref
            or self._cells[door.cell].world is not None or not door.approach or not other.approach
        ):
            return None
        return door.name, tuple(door.approach[:3]), tuple(other.approach[:3])

    def place(self, cell_id: str) -> str:
        cell = parse_hex_id(cell_id)
        return self._cell_name(cell) if cell is not None and cell in self._cells else ""

    def water(self, cell_id: Any) -> float | None:
        """The height of the water in this cell. Outdoors it is 0 where the data names none."""
        cell = self._cells.get(parse_hex_id(cell_id) or 0)
        return None if cell is None else 0.0 if cell.water is None and cell.world is not None else cell.water

    def water_at(self, space: int, square: tuple[int, int]) -> float | None:
        """The height of the water in this square of the land."""
        cell = self._grid_cell(space, square)
        return None if cell is None else self.water(fmt_id(cell))

    def known_place(self, name: str) -> bool:
        """Exact atlas name, independent of discovery or travel permission."""
        key = _words(name)
        return bool(key and (
            key in self._map_points or any(r.kind == "CELL" for r in self._by_name.get(key, ()))
        ))

    def known_town(self, name: str) -> bool:
        """A place the map knows only by its parts: "Anvil" has "Anvil Main Gate" and "Castle Anvil"."""
        key = _words(name)
        return bool(key) and (self.known_place(name) or any(
            point.startswith(key + " ") or point.endswith(" " + key) for point in self._map_points
        ))

    def location_label(self, cell_id: str, pos: list[float] | None) -> str:
        """A viewer label. A nearby landmark does not establish entry, discovery or travel access."""
        cell = self._cells.get(parse_hex_id(cell_id))
        if not cell:
            return ""
        if cell.name or cell.world != _OPEN_WORLDSPACE:
            return self.place(cell_id)
        if pos and len(pos) >= 2 and all(type(v) in (float, int) and math.isfinite(v) for v in pos[:2]):
            distance, name = min(
                ((math.dist(pos[:2], r.pos[:2]), r.name) for r in self._landmarks[cell.world]),
                default=(float("inf"), ""),
            )
            if distance <= 8192:
                return "Near " + name
        return "Cyrodiil wilderness"

    def routine(self, ref: int, hour: float | None, stages: dict[int, int]) -> list[tuple[int, Point]]:
        """The places this person keeps to at this hour: a room with a door of it, or a spot in the open.
        First those that nothing else must be true for."""
        if type(hour) not in (int, float) or not 0 <= hour < 24:
            return []
        rooms = {}
        for start, duration, cell, _, conditions, *spot in sorted(
                self._schedules.get(fmt_id(ref), ()), key=lambda row: bool(row[3])):
            if (hour - start) % 24 < duration and not any(
                    type(stage := stages.get(form)) is int and not _matches(stage, op, limit)
                    for form, op, limit in conditions):
                at = spot[0] if spot else next(
                    (r.pos for r in self._by_type["DOOR"].get(cell, ()) if r.pos), None)
                if at:
                    rooms.setdefault(cell, tuple(at))
        return list(rooms.items())

    @cached_property
    def opened_daily(self) -> frozenset[int]:
        """The houses of people who leave their doors unlocked for some hours of the day."""
        return frozenset(cell for who in self._unlocked for _, _, cell, *_ in self._schedules.get(who, ())
                         if cell in self._cells and self._cells[cell].world is None)

    def schedule(
        self, name: str, hour: float | None, stages: dict[int, int] | None = None,
        script_only: frozenset[int] = frozenset(), most: int = 4,
    ) -> dict | None:
        """Daily package locations, ordered by time match then original package order."""
        key = _words(name)
        if len(key) < 3:
            return None
        matches = self._people.get(key) or [
            record for who, records in self._people.items() if set(key.split()) <= set(who.split())
            for record in records
        ]
        if len(matches) != 1:
            return None
        person = matches[0]
        options = []
        starts: list[tuple[bool, bool, int]] = []
        known_hour = type(hour) in (int, float) and 0 <= hour < 24
        for start, duration, cell, conditional, conditions, *spot in self._schedules.get(
                fmt_id(person.ref), ()):
            if cell not in self._cells:
                continue
            # The open land has no name. Left out, a shepherd "is at home at all hours" (AI-1191).
            place = self._cell_name(cell)
            if not place and spot and (label := self.location_label(fmt_id(cell), spot[0])):
                place = f"outdoors: {label}"
            if not place:
                continue
            if any(
                type(stage := (stages or {}).get(form)) is int and not _matches(stage, op, limit)
                for form, op, limit in conditions
            ):
                continue
            # Script locals alone give no evidence of reaching a later stage.
            # Prefer competing leads, but never eliminate one from this hint.
            uncertain = any(
                form in script_only and form not in (stages or {}) and not _matches(0, op, limit)
                for form, op, limit in conditions
            )
            window = f"{start:02d}:00-{(start + duration) % 24:02d}:00"
            window = window if duration < 24 else "all other hours"
            active = known_hour and (hour - start) % 24 < duration and (duration < 24 or not any(
                on and not hit["conditional"] for _, on, hit in options))
            hit = {"place": place, "hours": window, "conditional": conditional}
            # AI-298: "Fighters Guild" is in every town. Haiku v17bw waited in Skingrad's for Modryn
            # Oreyn, whose guild is Chorrol's. Name the town when the place does not.
            if (town := self._region(cell)) and town.casefold() not in place.casefold():
                hit["town"] = town
            if known_hour:
                hit["now"] = bool(active)
            if (uncertain, active, hit) not in options:
                options.append((uncertain, active, hit))
                if duration < 24:
                    starts.append((uncertain, conditional, start))
        if not options:
            return None
        options.sort(key=lambda item: (item[0], not item[1]))
        out = {
            "name": person.name, "possible_places": [v for _, _, v in options[:most]],
            "source": "Daily schedules only. Conditions, travel and other plans may override them. "
                      "Check the journal and survey for a live sighting.",
        }
        if open_ := self._unlocked.get(fmt_id(person.ref)):
            out["doors_unlocked"] = [f"{s:02d}:00-{(s + hours) % 24:02d}:00" for s, hours in open_]
        if known_hour:
            out["game_time"] = f"{int(hour):02d}:{int(hour % 1 * 60):02d}"
            later = sorted(
                (s for u, c, s in starts if not u and not c and (s - hour) % 24 > 0),
                key=lambda s: (s - hour) % 24,
            )
            if any(active for _, active, _ in options) and later:
                # AI-251 v17d: at 06:47 the Countess's 06:00-08:00 place was empty (still on her way
                # after a 6-hour wait). Haiku made 2-second waits until the stall detector ended the
                # run, with her 08:00 throne window an hour off.
                nxt = later[0]
                wait = math.ceil((nxt - hour) % 24)
                place = next((h["place"] for _, _, h in options if h["hours"].startswith(f"{nxt:02d}:")), "")
                out["if_not_seen_now"] = {
                    "next_window_starts": f"{nxt:02d}:00", "hours_to_wait": wait,
                    "hint": (
                        "This survey is where they should be now. Short waits of a few seconds do not "
                        "move a schedule: people may still be on their way or held by something else. "
                        f"Do something useful nearby, or use wait_hour with until {nxt % 24}, "
                        f"then look {'in ' + place if place else 'again'} after {nxt:02d}:00."
                    ),
                }
            if not any(active for _, active, _ in options):
                # AI-257: at night both models searched for Orgnolf and Chanel ten times each, room to
                # room, while no daily routine placed them anywhere; they were in private quarters.
                firm = [s for u, c, s in starts if not u and not c] or [s for u, _, s in starts if not u] or [
                    s for _, _, s in starts
                ]
                nxt = min(firm, key=lambda s: (s - hour) % 24)
                wait = math.ceil((nxt - hour) % 24) or 24
                out["not_scheduled_now"] = {
                    "next_window_starts": f"{nxt:02d}:00",
                    "hours_to_wait": wait,
                    "hint": (
                        f"No recorded routine places {person.name} anywhere at this hour: they may be "
                        "asleep, in a private and often locked room, or on a routine the map does not "
                        "record. If a survey here does not show them, stop searching room to room. Do "
                        f"other nearby tasks, or in a safe place use wait_hour with until {nxt % 24}, "
                        f"then look in the place whose hours start at {nxt:02d}:00."
                    ),
                }
        # A conditional package applies only while its unknown condition holds; otherwise the
        # person keeps the unconditional one. AI-251 v16o searched Orgnolf's conditional Great Hall
        # entry until it stalled, while his unconditional place was the Private Quarters.
        places = out["possible_places"]
        if places and places[0]["conditional"]:
            plain = [h for u, a, h in options if not h["conditional"] and not u and a] or [
                h for u, _, h in options if not h["conditional"] and not u
            ]
            if plain:
                out["if_not_found"] = {
                    **plain[0],
                    "hint": "The conditional places apply only while their conditions hold. If the person "
                            "is not there, look here next instead of searching the same place again.",
                }
        return out

    def region(self, cell_id: str) -> str:
        """Named exterior associated with this cell, including connected interiors."""
        cell = parse_hex_id(cell_id)
        return self._region(cell) if cell in self._cells else ""

    def lock_leads(self, cell: int) -> list[_Record]:
        """Unkeyed container placements with no explicit or inherited ownership record."""
        if fmt_id(cell) in self._owners:
            return []
        return [
            r for r in self._by_type.get("CONT", {}).get(cell, ())
            if r.mapped_lock and r.pos is not None and fmt_id(r.ref) not in self._owners
        ]

    def owner_match(self, ref: str, cell_id: str, ranks: dict[str, int]) -> bool | None:
        """Static reference overrides its cell. A match never establishes live permission."""
        ref_id = parse_hex_id(ref)
        if not ref_id or ref_id >= 0xFF000000:  # made while she plays: no file knows it
            return None
        entry = self._owners.get(fmt_id(ref_id), self._owners.get(fmt_id(parse_hex_id(cell_id))))
        if not entry:
            return None
        owner, required = entry
        rank = ranks.get(fmt_id(owner))
        return type(rank) is int and rank >= required

    def bed_rights(self, ref: str, cell_id: str, ranks: dict[str, int]) -> str:
        """Whose bed it is by the game's data: "rented" (a script hands it to the player), "member", "nobody"
        or "other". All 915 recorded looks at a bed agree: only "other" ever carried the crime mark."""
        if self._owners.get(fmt_id(parse_hex_id(ref)), ()) is None:
            return "rented"
        return {True: "member", False: "other", None: "nobody"}[self.owner_match(ref, cell_id, ranks)]

    def _cell_name(self, cell: int) -> str:
        info = self._cells[cell]
        name = info.name or self._worlds.get(info.world or 0, "")
        if not (later := self._renamed.get(cell)):
            return name
        # Elara had the key of the shack, read "until it is yours" beside its name, and went to buy it again.
        if self.hers is not None and self.hers(fmt_id(cell)):
            return later
        if name in later:  # both names while the lists are made, for who looks for either
            return later if self.hers is None else name
        return f"{later} ({name} until it is yours)"

    def _name(self, record: _Record) -> str:
        if record.leads:
            return record.name  # nobody knows where to
        dest = self._by_ref.get(record.link) if record.link is not None else None
        if dest is not None and (place := self._cell_name(dest.cell)):
            return f"{record.name} to {place}"
        return record.name

    def _describe(self, record: _Record) -> dict[str, Any]:
        cell = self._cells[record.cell]
        actor = record.kind in _ACTOR_TYPES
        hit: dict[str, Any] = {
            "ref": None if actor else fmt_id(record.ref),
            "type": "SPAWN" if actor else record.kind,
            "name": self._name(record),
            "cell": fmt_id(record.cell),
            "pos": list(record.pos) if record.pos is not None else None,
            "static": True,
        }
        if cell.name:
            hit["cell_name"] = self._cell_name(record.cell)
        if record.later:
            hit["there"] = "only once its quest has got that far"
        if cell.world is not None:
            hit["worldspace"] = fmt_id(cell.world)
        dest = self._by_ref.get(record.link) if record.link is not None and not record.leads else None
        if dest is not None:
            hit["destination"] = fmt_id(dest.cell)
            hit["destination_ref"] = fmt_id(dest.ref)
            if dest.link == record.ref and record.approach is not None:
                hit["approach"] = list(self._by_ref.get(record.ref, record).stand or record.approach)
            if name := self._cell_name(dest.cell):
                hit["destination_name"] = name
        return hit

    @staticmethod
    def _distance(position: Sequence[float], record: _Record) -> float:
        if len(position) < 2 or record.pos is None:
            return math.inf
        axes = min(len(position), 3)
        return math.dist(position[:axes], record.pos[:axes])

    @cached_property
    def gates(self) -> frozenset[int]:
        """Every Oblivion Gate, on both sides."""
        return frozenset(r.ref for rows in self._by_type.get("DOOR", {}).values() for r in rows
                         if "oblivion gate" in r.name.casefold())

    def gate_before(self, cell_id: str, pos: list[float]) -> int | None:
        """The Oblivion Gate in the open that she stands at."""
        if self._at(parse_hex_id(cell_id), pos) != (True, _OPEN_WORLDSPACE):
            return None
        gates = [r for rows in self._by_type.get("DOOR", {}).values() for r in rows
                 if "oblivion gate" in r.name.casefold() and r.pos and math.dist(r.pos, pos[:3]) <= AT_GATE]
        return min(gates, key=lambda r: math.dist(r.pos, pos[:3])).ref if gates else None

    def _typed_matches(
        self, groups: list[dict[int, list[_Record]]], source: int | None, origin: Space | None, limit: int
    ) -> list[_Record]:
        if source is not None and origin is not None:
            local = [record for group in groups for record in group.get(source, ())]
            if len(local) >= limit:
                return local
            if origin[0]:
                local.extend(
                    record
                    for group in groups
                    for cell, records in group.items()
                    if cell != source and self._space(cell) == origin
                    for record in records
                )
                if len(local) >= limit:
                    return local
        return [record for group in groups for records in group.values() for record in records]

    def sells_again(self, ref: str, hour: Any) -> int | None:
        """The hour at which their schedule next has them serve customers. None when that may be now, or when
        nothing is known. Neither conditions nor the weekday are, so what may be open counts as open."""
        if type(hour) not in (int, float) or not (provider := self.providers.get(ref)):
            return None
        if not (windows := provider.get("hours")):  # Varnado sells in the shop that Maro Rufus locks up
            place = next((r.cell for r in self._providers if fmt_id(r.ref) == ref), None)
            return place and self.shop_opens(fmt_id(place), hour)
        return _next_start(windows, hour)

    def serves_again(self, ref: str, hour: Any) -> int | None:
        """The same for somebody who has just shown that they serve nobody now. Then the plan of those who do
        not lock up is worth something too: shara_after_018 met Sabine Laul on her evening visit."""
        provider = self.providers.get(ref) or {}
        windows = provider.get("hours") or provider.get("maybe_hours")
        return _next_start(windows, hour) if windows and type(hour) in (int, float) else None

    def also_buy(self, kind: str) -> set[str]:
        """What nine in ten merchants of this kind buy as well. Every smith takes armor and weapons."""
        shops = [set(p["offers"]) for p in self.providers.values() if offers_service(p["offers"], kind)]
        return {o.casefold() for o in set().union(*shops) if "merchant" in o
                and sum(o in shop for shop in shops) >= 0.9 * len(shops)}

    def shop_opens(self, cell_id: str, hour: Any) -> int | None:
        """When somebody sells again in this shop. None when somebody may sell there now."""
        cell = parse_hex_id(cell_id)
        times = [self.sells_again(ref, hour) for r in self._providers
                 if r.cell == cell and self.providers[ref := fmt_id(r.ref)].get("hours")]
        return None if not times or None in times else min(times, key=lambda t: (t - hour) % 24)

    def _serves_her(self, record: _Record) -> bool:
        """Not in the hall of an evil guild that she does not belong to. M'raaj-Dar of the Dark Brotherhood
        was the one to buy hammers from, for every character (AI-729). Nor do the dead: batch1_good_157 went
        to Chorrol twice to sell to Rasheda, and waited 33 hours at the shop of a dead smith."""
        if self.lost(record.ref):
            return False
        owner, least = self._owners.get(fmt_id(record.cell)) or (None, 0)
        return owner not in self.evil or self.ranks().get(fmt_id(owner), -1) >= least

    def service_locations(self, service, cell_id, position, loaded, limit):
        """Search unobserved placements. Never resurrect a loaded actor as a static match."""
        source = parse_hex_id(cell_id)
        origin = self._at(source, position) if source in self._cells else None
        services = {
            r.ref: {**info, "_provider_ref": fmt_id(r.ref)}
            for r in self._providers if fmt_id(r.ref) not in loaded
            and (info := service_info(self.providers[fmt_id(r.ref)], service)) and self._serves_her(r)
        }
        matches = [r for r in self._providers if r.ref in services]
        return self._rank_matches(matches, source, origin, position, limit, details=services)

    def smiths(self, cell_id: str, position: list[float]) -> list[dict[str, Any]]:
        """Who mends gear, the shortest way first. Only those whom a name tells apart: every hall of the
        Fighters Guild has a "Fighters Guild Porter"."""
        names = Counter(r.name for r in self._providers)
        return [r for r in self.service_locations("repair service", cell_id, position, set(), 8)
                if names[r["name"]] == 1]

    def provider_rows(self, about: dict[str, dict], cell_id: str, position: list[float],
                      limit: int) -> list[dict[str, Any]]:
        """These merchants, by reference, with what `about` says of each, the shortest way first."""
        source = parse_hex_id(cell_id)
        origin = self._at(source, position) if source in self._cells else None
        details = {r.ref: {**about[ref], "_provider_ref": ref}
                   for r in self._providers if (ref := fmt_id(r.ref)) in about and self._serves_her(r)}
        return self._rank_matches([r for r in self._providers if r.ref in details], source, origin, position,
                                  limit, details=details)

    def seats(self, cell_id: str) -> list[dict[str, Any]]:
        """Chairs, stools and benches in the cell. Beds and altars are furniture to the game as well."""
        rows = self._by_type.get("FURN", {}).get(parse_hex_id(cell_id), ())
        return [self._describe(r) for r in rows if r.pos and not _NO_SEAT.search(r.name)]

    def loose_locations(
        self, bases: set[str], cell_id: str, position: list[float], excluded: set[str],
        ranks: dict[str, int], limit: int, *, trade_values: dict[str, int] | None = None,
    ) -> list[dict]:
        """Rank a few mapped supplies. In the current room defer to the live sample."""
        source = parse_hex_id(cell_id)
        if source not in self._cells or limit <= 0:
            return []
        matches = []
        details = {}
        for base in bases:
            for r in self._loose.get(base, ()):
                if r.cell == source or not r.pos or fmt_id(r.ref) in excluded:
                    continue
                owner = self.owner_match(fmt_id(r.ref), fmt_id(r.cell), ranks)
                if owner is False:
                    continue
                if trade_values is not None and (
                    owner is not True or r.kind != "MISC" or base not in trade_values
                ):
                    continue
                matches.append(r)
                details[r.ref] = {"mapped_supply": True}
                if trade_values is not None:
                    details[r.ref]["base_value"] = trade_values[base]
        ranked = self._rank_matches(
            matches, source, self._at(source, position), position, limit,
            details=details, reachable_only=True,
        )
        return [row for row in ranked if row.get("estimated_walk", math.inf) <= 12 * _CELL_SIZE]

    def skill_book_locations(
        self, skills: set[str], cell_id: str, position: list[float],
        loaded: Collection[str], opened: Collection[str], limit: int,
    ) -> list[dict[str, Any]]:
        """Find reachable loose skill-book placements. Availability and ownership are live checks."""
        source = parse_hex_id(cell_id)
        if source is None or source not in self._cells or limit <= 0:
            return []
        loaded_refs = {parse_hex_id(ref) for ref in loaded}
        opened_bases = {fmt_id(parse_hex_id(base)) for base in opened}
        matches = []
        details = {}
        for skill in skills:
            for record, base in self._skill_books.get(skill, ()):
                if record.ref not in loaded_refs and base not in opened_bases:
                    matches.append(record)
                    details[record.ref] = {"skill": skill, "book_base": base}
        return self._rank_matches(
            matches, source, self._at(source, position), position, limit, details=details,
            reachable_only=True,
        )

    def plants_of(self, refs: Iterable[int]) -> frozenset[int]:
        """Those of these references that are plants."""
        return frozenset(ref for ref in refs if (r := self._placed.get(ref)) and r.kind == "FLOR")

    def plant_grounds(
        self, wanted: dict[str, str], cell_id: str, position: list[float], limit: int = 3,
        max_dist: float = 60 * _CELL_SIZE, kinds: int = 2, skip: Sequence[Sequence[float]] = (),
        picked: set[str] | tuple = (), stops: Sequence[str] = (),
    ) -> list[dict[str, Any]]:
        """Rank exterior areas (3x3 cells) by how many unowned plants of the wanted kinds grow there.

        `wanted` maps a plant name to the ingredient it yields. An area must hold at least two
        ingredients, since a potion needs two that share the effect. Placements are static: a plant
        can be picked bare or respawn later, so this is where to look, not a promise of a yield.
        From a room or a walled city it counts from where she comes out. onward_try_012 asked in Chorrol
        and in a cave, and was told of no place at all. The map takes her to any of `stops`, so what counts
        is the walk from the nearest: from Chorrol the next Aloe Vera is 133,000 units off, and 18,000 from
        Anvil. Areas around a place in `skip` and plants in `picked` are left out.
        """
        source = parse_hex_id(cell_id)
        here = self._cells.get(source) if source is not None else None
        if here is not None and (out := self.open_land(cell_id, position)):
            here, position = self._cells[parse_hex_id(out[1])], out[2]
        if here is None or here.world is None or not wanted or limit <= 0:
            return []
        starts = [("", position), *(self._set_down(stops) if here.world == _OPEN_WORLDSPACE else ())]
        names = {name.casefold(): ingredient for name, ingredient in wanted.items()}
        cells: dict[tuple[int, int], Counter] = defaultdict(Counter)
        sample: dict[tuple[int, int], list[float]] = {}
        for cell, records in self._by_type.get("FLOR", {}).items():
            info = self._cells.get(cell)
            if info is None or info.world != here.world or info.grid is None:
                continue
            for record in records:
                ingredient = names.get(record.name.casefold())
                if not ingredient or not record.pos or self._owners.get(fmt_id(record.ref)) or (
                        fmt_id(record.ref) in picked):
                    continue
                grid = (int(info.grid[0]), int(info.grid[1]))
                cells[grid][ingredient] += 1
                sample.setdefault(grid, list(record.pos))
        areas = []
        for (gx, gy) in cells:
            total: Counter = Counter()
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    total.update(cells.get((gx + dx, gy + dy), Counter()))
            if len(total) < kinds:
                continue
            centre = [(gx + 0.5) * _CELL_SIZE, (gy + 0.5) * _CELL_SIZE]
            dist, start = min((math.dist(at[:2], centre), name) for name, at in starts)
            if dist > max_dist:
                continue
            pair = sum(sorted(total.values(), reverse=True)[:2])
            areas.append((-(pair / (1 + dist / (8 * _CELL_SIZE))), dist, (gx, gy), start, total))
        areas.sort()
        out: list[dict[str, Any]] = []
        for _, dist, grid, start, total in areas:
            centre = [(grid[0] + 0.5) * _CELL_SIZE, (grid[1] + 0.5) * _CELL_SIZE]
            if any(math.dist(centre, row["_centre"]) < 3 * _CELL_SIZE for row in out):
                continue
            spot = sample.get(grid, centre)
            if any(math.dist(spot[:2], there[:2]) < _SWEPT for there in skip):
                continue
            cell = self._grid_cell(here.world, grid)
            out.append({
                "_centre": centre,
                "near": self.location_label(fmt_id(cell), sample.get(grid)) if cell is not None else "",
                "plants": dict(total.most_common(4)),
                "cell": fmt_id(cell),
                "dist": round(dist),
                "pos": [round(v) for v in spot],
                **({"by_map_from": start} if start else {}),
            })
            if len(out) >= limit:
                break
        for row in out:
            row.pop("_centre")
        return out

    def _set_down(self, stops: Sequence[str]) -> list[tuple[str, Point]]:
        """Where the map sets her down, seen from the open world: outside the gate of a walled city."""
        out = []
        for name in stops:
            points = self._map_points.get(_words(name), ())
            if len(points) != 1 or not points[0].pos:
                continue
            cell, pos = points[0].cell, points[0].pos
            if self._cells[cell].world == _OPEN_WORLDSPACE:
                out.append((name, pos))
            elif gate := self.open_land(fmt_id(cell), list(pos)):
                out.append((name, gate[2]))
        return out

    @cached_property
    def _grid_index(self) -> dict[tuple[int, int, int], int]:
        return {(c.world, *map(int, c.grid)): ref for ref, c in self._cells.items() if c.grid is not None}

    def _grid_cell(self, world: int, grid: tuple[int, int]) -> int | None:
        return self._grid_index.get((world, *grid))

    def scenery(self, query: str, cell_id: str, position: list[float], limit: int) -> list[dict]:
        """Match a local landmark, including adjoining pieces of a multipart structure."""
        cell = fmt_id(parse_hex_id(cell_id))
        terms = [w for w in _words(query).split() if w not in ("a", "an", "the", "of")]
        if not terms or cell not in self._scenery or limit <= 0:
            return []
        wanted = set(terms)
        primary = terms[0]
        parts = []
        for name, points in _cell_scenery(self._scenery[cell]).items():
            if overlap := wanted.intersection(name.casefold().split()):
                parts.extend((name, p, overlap) for p in points)
        # Require the head noun at the destination. Only accept a modifier on
        # another model when that model is nearby in all three dimensions.
        matches = []
        for name, point, found in parts:
            if primary not in found:
                continue
            if found != wanted:
                other = min(
                    ((math.dist(point, p), label) for label, p, words in parts if found | words == wanted),
                    default=None,
                )
                if not other or other[0] > _SCENERY_RADIUS:
                    continue
                name = f"{name} near {other[1]}"
            matches.append((found != wanted, math.dist(position[:3], point), name, point))
        hits = []
        for _, _, name, point in sorted(matches):
            if any(h["name"] == name and math.dist(point, h["pos"]) < _SCENERY_RADIUS for h in hits):
                continue
            hits.append(dict(
                type="SCENERY", static=True, cell=cell, name=name, pos=list(point),
                check="Local scenery inferred from model names. Approach and verify nearby. No activation.",
            ))
            if len(hits) >= limit:
                break
        return hits

    @cached_property
    def chests(self) -> dict[int, _Record]:
        """Every container placed in the world, by its reference."""
        return {r.ref: r for rows in self._by_type.get("CONT", {}).values() for r in rows}

    def holding(self, name: str, cell_id: str, position: list[float], limit: int,
                skip: Callable[[str, str, bool], bool] = lambda ref, cell, refills: False
                ) -> list[dict[str, Any]]:
        """The nearest containers that surely have this thing in them, by its full name. `skip` is asked with
        the reference, its cell, and whether it fills up again."""
        term = _words(name)
        title, rows = self._kept.get(term) or self._kept.get(term.removesuffix("s")) or ("", ())
        details = {ref: {"has": title, "how_many": count} for ref, count, refills in rows
                   if (chest := self.chests.get(ref)) and not skip(fmt_id(ref), fmt_id(chest.cell), refills)}
        source = parse_hex_id(cell_id)
        if not details or source not in self._cells:
            return []
        return self._rank_matches([self.chests[ref] for ref in details], source, self._at(source, position),
                                  position, limit, details=details, reachable_only=True)

    def search(self, query: str, cell_id: str, position: list[float], limit: int = 6,
               where: Callable[[int], Any] | None = None, quests: Container[int] = (),
               near: str = "", over: Container[int] = ()) -> list[dict[str, Any]]:
        """Search by name or type, prioritizing local placements and then reachable remote cells. `where`
        tells the place of a person in the last save. `quests`: what her quests are about, which comes before
        its namesakes. `near`: the town it is said to be near. `over`: gates that are closed for good."""
        seen: dict[int, dict[str, Any]] = {}
        term = _words(query)
        if not term or limit <= 0:
            return []
        source = parse_hex_id(cell_id)
        origin = self._at(source, position) if source in self._cells else None
        type_query = term if term in _TYPE_QUERIES else term.removesuffix("s")
        # Both raw four-character record types (NPC_, WEAP, …) and readable categories are accepted.
        categories = _TYPE_QUERIES.get(type_query, {term.upper(), f"{term.upper()}_"})
        groups = [self._by_type[kind] for kind in categories if kind in self._by_type]
        if groups:
            matches = self._typed_matches(groups, source, origin, limit)
        elif re.fullmatch("[0-9a-f]{8}", term) and (one := self._person_record(int(term, 16))):
            matches = self._where_now([one], where, seen) if where else [one]  # (AI-839)
        elif re.fullmatch("[0-9a-f]{8}", term) and (thing := self._placed.get(int(term, 16))):
            # There are hundreds of "Drawers", and eight Turn Handles in one hall.
            matches = self._where_now([thing], where, seen) if where else [thing]
        elif type_query not in _TYPE_QUERIES:
            matches = [
                record for name, records in self._by_name.items() if term in name for record in records
            ]
            if where:
                late = [r for name, rows in self._absent.items() if term in name for r in rows]
                matches = self._where_now([*matches, *late], where, seen)
        else:
            return []
        matches = [r for r in matches  # the save does not lie about where somebody is
                   if r.ref in seen or r.cell == source or r.cell not in self._no_way_in]
        # A city's name stands on the signs of every road to it, all nearer than its gates.
        matches = [r for r in matches if r.kind != "ACTI" or not is_road_sign(r.name)] or matches
        matches = [r for r in matches if r.ref not in over] or matches
        # The person of that name before their house. life_01 asked for "Vilena Donton" and read eight doors
        # and rooms of her home, all nearer than her guild. It led to her locked bedroom in 12 decisions.
        first = {r.ref for r in matches if r.kind == "NPC_" and _words(r.name) == term}
        if not groups and not first:
            # "Bravil" is the town. The nearest thing with that name in it was the Bravil Wizard's Grotto, on
            # the bed of the bay, and batch1_knight_215 drowned there. The doors of houses in a town lead to
            # it as well, but only for who is inside.
            first = {r.ref for r in matches if r.ref in quests} or {
                r.ref for r in matches if r.kind == "DOOR" and r.link is not None and not r.leads
                and (self._cells[r.cell].world is not None or self._place(r) == origin)
                and (to := self._by_ref.get(r.link)) and _words(self._cell_name(to.cell)) == term}
            if near and (town := self._town_at(near)):
                around = [r for r in matches if r.pos and self._cells[r.cell].world == _OPEN_WORLDSPACE]
                if around:
                    first = {min(around, key=lambda r: (r.ref not in first, math.dist(r.pos[:2], town))).ref}
        return self._rank_matches(matches, source, origin, position, limit, first=first, seen=seen)

    def nearest_spots(self, spots: Iterable[tuple[int, int, Point, str]], cell_id: str,
                      position: Sequence[float], limit: int, wide: int) -> list[tuple[int, dict[str, Any]]]:
        """Of places that have no name in the index, each as (reference, cell, where, what is there), the
        nearest with the way there. Of those in her land only the `wide` nearest are measured."""
        source = parse_hex_id(cell_id)
        if source not in self._cells:
            return []
        rows = [_Record(ref, cell, "LVLC", name, at) for ref, cell, at, name in spots
                if cell in self._cells and cell not in self._no_way_in]
        land = self._space(source)
        here = nsmallest(wide, (r for r in rows if self._space(r.cell) == land),
                         key=lambda r: self._distance(position, r))
        if len(here) < limit:
            here += [r for r in rows if self._space(r.cell) != land]
        refs = {(fmt_id(r.cell), *r.pos): r.ref for r in here}
        found = self._rank_matches(here, source, self._at(source, position), position, limit)
        return [(refs[(hit["cell"], *hit["pos"])], hit) for hit in found]

    @cached_property
    def _no_way_in(self) -> frozenset[int]:
        """The rooms that no door leads into from another place. The makers of the game tried things out in
        them, and in others they keep people until a quest wants them. Urzara set out 22 times for an eye that
        lies in "The Waiting Room". In 12,067 saves nobody was ever in one of these 252."""
        open_to = set()
        for door in self._by_ref.values():
            open_to.update(door.leads)
            for ref in (door.link, door.opens_to):
                if (other := self._by_ref.get(ref)) and other.cell != door.cell:
                    open_to.add(other.cell)
        return frozenset(c for c, cell in self._cells.items() if cell.world is None and c not in open_to)

    def _town_at(self, name: str) -> tuple[float, float] | None:
        """The middle of its gates and castle on the map."""
        key = _words(name)
        at = [r.pos for point, rows in self._map_points.items() if key and (
            point == key or point.startswith(key + " ")) for r in rows if r.pos]
        return (sum(p[0] for p in at) / len(at), sum(p[1] for p in at) / len(at)) if at else None

    def nearest_town(self, cell_id: Any, pos: Any, among: Iterable[str]) -> str | None:
        """Out in the open country, the one of these towns that is the shortest way off."""
        cell = self._cells.get(parse_hex_id(cell_id) or 0)
        if cell is None or cell.world != _OPEN_WORLDSPACE or not pos:
            return None
        at = {town: spot for town in among if (spot := self._town_at(town))}
        return min(at, key=lambda town: math.dist(at[town], pos[:2]), default=None)

    def whole_name(self, query: str) -> str | None:
        """The one person who has these words in their name with others between. The journal says "Countess
        Carvain", and shara_after_046 found nobody: she is Countess Narina Carvain. For "Countess Valga"
        onward_try_036 was sent to a locked bedroom, with Countess Arriana Valga in the hall."""
        term = _words(query)
        said = set(term.split())
        if len(said) < 2:
            return None
        names = {name for name, rows in self._by_name.items() if any(r.kind == "NPC_" for r in rows)}
        if any(term in name for name in names):
            return None
        whole = {name for name in names if said < set(name.split())}
        return whole.pop() if len(whole) == 1 else None

    def in_town(self, query: str) -> tuple[str, str] | None:
        """(its name in the game, its cell) of a place that was asked for with its town. The game leaves the
        town out here and there: there is a Skingrad Mages Guild, and Cheydinhal has a Mages' Guild.
        rt_shara_06 asked for the "Cheydinhal Mages Guild" three times and was shown the well (AI-544). Of a
        hall without a name for the whole, the part behind the street door is meant."""
        def plain(name: str) -> str:
            return _words(re.sub("['\u2019]", "", name or ""))

        term = plain(query)
        town = next((t for name in set(self._worlds.values()) if (t := plain(name)) and term.startswith(
            f"{t} ")), None)
        if town is None:
            return None
        rest = term.removeprefix(f"{town} ")
        halls = [(plain(info.name), cell) for cell, info in self._cells.items() if info.world is None]
        whole = [cell for name, cell in halls if name in (term, rest) and plain(self._region(cell)) == town]
        parts = [] if whole else [
            cell for name, cell in halls if name.startswith(f"{rest} ") and plain(self._region(cell)) == town
            and any(dest[0] for dest, _ in self._edges.get(self._space(cell), ()))]
        cells = whole or parts
        return (self._cells[cells[0]].name, fmt_id(cells[0])) if len(cells) == 1 else None

    def spelled(self, query: str) -> str | None:
        """What the game calls it, when no name has the words as asked. Captain Steffan spoke of the
        "runestone", and shara_after_042 searched for it for 25 decisions: it is a Rune Stone. Captain Burd is
        plain Burd."""
        term = _words(query)
        letters = term.replace(" ", "").removesuffix("s")
        if len(letters) < 5 or any(term in name for name in self._by_name):
            return None
        same = re.compile(r"\b" + " ?".join(map(re.escape, letters)))
        if other := next((m[0] for name in self._by_name if (m := same.search(name)) and m[0] != term), None):
            return other
        # Not whose house it is in: "Bed in Henantier's House" led onward_try_050 to Henantier, and it looked
        # for the bed for 25 decisions (AI-500).
        said = set(_words(_WHERE.split(_OWNER.sub(" ", query.casefold()), maxsplit=1)[0]).split())
        return next((name for name, rows in self._by_name.items() if set(name.split()) < said
                     and any(r.kind == "NPC_" for r in rows)), None)

    def how_many(self, name: str) -> int:
        """People and beasts with this name. One and the same person can stand in two or three places."""
        return sum(r.kind in ("NPC_", "CREA") for r in self._by_name.get(_words(name), ()))

    def people_called(self, name: str) -> list[int]:
        """Who has exactly this name, those included whom a quest brings on."""
        key = _words(name)
        return [r.ref for rows in (self._by_name, self._absent) for r in rows.get(key, ())
                if r.kind in ("NPC_", _ABSENT)]

    @cached_property
    def _folk(self) -> tuple[dict[str, str], dict[str, str | None]]:
        """The names of all people, and by their first word the one whose name begins so."""
        names = {name: self._name(r) for rows in (self._by_name, self._absent) for name, found in rows.items()
                 for r in found if name and (r.kind == "NPC_" or r.kind == _ABSENT)}
        first: dict[str, str | None] = {}
        for name in names:
            word = name.partition(" ")[0]
            first[word] = None if word in first else names[name]
        return names, first

    def named_in(self, text: str) -> list[str]:
        """The people that a text speaks of, by the whole name or by a first name that only one has. The
        journal writes "Jayred" of Jayred Ice-Veins."""
        names, first = self._folk
        out: dict[str, None] = {}
        for run in re.findall(r"[A-Z][\w'\u2019-]*(?:\s+[A-Z][\w'\u2019-]*)*", text):
            words = re.sub(r"['\u2019]s?\b(?=\s|$)", "", run).split()
            i = 0
            while i < len(words):
                n = next((n for n in range(len(words) - i, 0, -1)
                          if _words(" ".join(words[i:i + n])) in names), 0)
                if n:
                    out[names[_words(" ".join(words[i:i + n]))]] = None
                elif whole := first.get(_words(words[i])):
                    out[whole] = None
                i += n or 1
        return list(out)

    def places_in(self, text: str) -> list[str]:
        """The places that a text speaks of by a whole name that only one has, in its order: of the map, of a
        room, or of a door like the Great Gate. "One open Oblivion Gate" could be any."""
        out: dict[str, None] = {}
        for run in re.findall(r"[A-Z][\w'\u2019-]*(?:\s+(?:(?:of|the)\s+)*[A-Z][\w'\u2019-]*)*", text):
            words = run.split()
            i = 0
            while i < len(words):
                n = next((n for n in range(len(words) - i, 0, -1)
                          if self._one_place(" ".join(words[i:i + n]))), 0)
                if n:
                    out[" ".join(words[i:i + n])] = None
                i += n or 1
        return list(out)

    def _one_place(self, name: str) -> bool:
        key = _words(name)
        if not key:
            return False
        if self._map_points.get(key):
            return True
        rows = [r for same in (key, f"the {key}") for r in self._by_name.get(same, ())]
        cells = sum(r.kind == "CELL" for r in rows)
        return cells == 1 or not cells and sum(r.kind == "DOOR" for r in rows) == 1

    def spots(self, places: Sequence[tuple[str, str, str, int, Point]], cell_id: str,
              position: list[float]) -> list[dict[str, Any]]:
        """Points given as (kind, name, ref, cell, position), in rows like those of `search`."""
        source, records = parse_hex_id(cell_id), []
        for kind, name, ref, cell, pos in places:
            info = self._cells.get(cell)
            world = cell if cell in self._worlds else info.world if info else None
            if world is not None:  # what is always loaded lies in one cell for the whole land
                cell = self._grid_cell(world, tuple(math.floor(v / _CELL_SIZE) for v in pos[:2])) or cell
            if cell in self._cells:
                records.append(_Record(parse_hex_id(ref) or 0, cell, kind, name, pos))
        origin = self._at(source, position) if source in self._cells else None
        return self._rank_matches(records, source, origin, position, len(records))

    def _where_now(self, matches: list[_Record], where: Callable[[int], Any],
                   seen: dict[int, dict[str, Any]]) -> list[_Record]:
        """The same matches, with all who live and all that can be picked up where the save has them, without
        those it has taken out."""
        out = []
        for record in matches:
            now = where(record.ref) if (
                record.kind in _ACTOR_TYPES or record.kind in _THINGS or record.kind == _ABSENT) else None
            if now is None or record.kind == _ABSENT and not now.brought_on:
                if record.kind != _ABSENT:
                    out.append(record)
                continue
            if now.gone:
                continue
            if not now.cell:  # the save says that they are there, and not that they have moved
                if now.dead:
                    seen[record.ref] = {"at_save": fmt_id(record.ref), "dead": True}
                out.append(record._replace(kind="NPC_") if record.kind == _ABSENT else record)
                continue
            cell = self.cell_at(now.cell, now.pos)
            if cell in self._cells:
                seen[record.ref] = {"at_save": fmt_id(record.ref), **({"dead": True} if now.dead else {}),
                                    **({"left_by": now.door} if now.door else {}),
                                    **({"held_by": fmt_id(now.holder)} if now.holder else {}),
                                    **({"news": now.news} if now.news else {})}
                kind = "NPC_" if record.kind == _ABSENT else record.kind
                out.append(record._replace(kind=kind, cell=cell, pos=now.pos))
            elif record.kind != _ABSENT:
                out.append(record)
        return out

    def _rank_matches(self, matches, source, origin, position, limit, *, details=None, reachable_only=False,
                      first=frozenset(), seen=None):
        if not matches:
            return []
        spaces = {record.ref: self._place(record) for record in matches}
        reach, nearest = None, {}
        if origin is not None and source is not None:
            local = [record for record in matches if spaces[record.ref] == origin]
            if len(local) >= limit and not details and not first:
                matches = local
            reach = self.atlas.reach(source, position)
            for space in {spaces[record.ref] for record in matches} - {origin}:
                if stand := next(reach.stands(space, [math.inf]), None):
                    nearest[space] = stand
        if reachable_only:
            matches = [record for record in matches if spaces[record.ref] in {origin, *nearest}]

        def beyond_gate(space: Space) -> bool:
            """rt_shara_08 looked for the Sigil Stone of the tower before her, and the stones of Tamriel
            came first, back through the gate (AI-561)."""
            return self._sides.get(space, space) != self._sides.get(origin, origin)

        def rank(record: _Record, cost: float, doors: int) -> tuple:
            space, named = spaces[record.ref], (record.name, record.ref)
            if self._in_the_air(record.ref):
                return (4, (), 0, *named)
            if space != origin and space not in nearest:
                return (3, (), math.inf, *named)
            # A short walk across a loading door can beat a long trip in the same space.
            if details:
                return (0, (), cost, doors, *named)
            if space == origin:
                return (int(record.cell != source), (), cost, *named)
            return (2, (beyond_gate(space), nearest[space].unsure), cost, *named)

        # Of things with one name, those beyond a gate are no help while there is one on this side. The Sigil
        # Stone of a siege engine near Bruma led rt_shara_12 out of Oblivion twice (AI-586). Nor are those
        # that only the lot could lead her to, and things without any way.
        behind = {space for space, stand in nearest.items() if beyond_gate(space) or stand.unsure}
        here = {self._name(r) for r in matches if not self._in_the_air(r.ref) and (
            (space := spaces[r.ref]) == origin or space in nearest and space not in behind)}

        there = here | {self._name(r) for r in matches if spaces[r.ref] in behind}

        def of_use(r: _Record) -> bool:
            space = spaces[r.ref]
            if r.ref in first or space == origin:
                return True
            if space in nearest:
                return space not in behind or self._name(r) not in here
            return self._name(r) not in there or r.kind in ("NPC_", "CREA", "SPAWN")

        if reach:
            matches = [r for r in matches if of_use(r)]

        def so_far(stand: Any) -> float:
            return stand.walk if details else max(stand.cost, stand.walk)

        spots: dict[Space, tuple[Any, Any]] = {}

        def likely(space: Space, record: _Record) -> list[Any]:
            """Of the places where she comes out, those that may be the nearest to it. To ask each of 400 for
            each of 1,500 plants took 0.8 s, while an enemy hit her."""
            stands = reach.arrived[space]
            if record.pos is None or len(stands) < 8 or len(stands[0].at) < 3:
                return stands
            if space not in spots or len(spots[space][1]) != len(stands):  # the search has gone on since
                spots[space] = (np.array([stand.at[:3] for stand in stands], dtype=float),
                                np.array([so_far(stand) for stand in stands], dtype=float))
            at, before = spots[space]
            far = before + np.sqrt(((at - np.asarray(record.pos[:3], dtype=float)) ** 2).sum(axis=1))
            return [stands[i] for i in np.flatnonzero(far <= far.min() + 1.0)]

        def as_the_bird_flies(record: _Record) -> tuple:
            """Without a look at the paths and the floors: there may be thousands."""
            space = spaces[record.ref]
            if space == origin or space not in nearest:
                return rank(record, self._distance(position, record), 0)
            # The map may take her near, but of two places she wants the one that is the shorter walk.
            cost, doors = min((so_far(stand) + self._distance(stand.at, record), stand.long)
                              for stand in likely(space, record))
            return rank(record, cost, doors)

        out = []
        for record in nsmallest(limit + _SPARE, matches, key=lambda r: (
                r.ref not in first, as_the_bird_flies(r))):
            hit = {**self._describe(record), **(seen or {}).get(record.ref, {})}
            space, distance = spaces[record.ref], self._distance(position, record)
            way = self._way_to(reach, record) if space == origin or space in nearest else None
            order = as_the_bird_flies(record)
            if way:
                if math.isfinite(distance):
                    far = way.walk if details else max(way.cost, way.walk) if space != origin else distance
                    order = rank(record, far, len(way.steps))
                hit.update(self.told(way, math.isfinite(distance)) if way.steps else {})
            if details:
                hit.update(details[record.ref])
                if region := self._region(record.cell):
                    hit["region"] = region
                if way and not way.steps and math.isfinite(distance):
                    hit.update(estimated_walk=round(way.walk), doors=0)
            if space in nearest and beyond_gate(space):
                hit["beyond_gate"] = True
            out.append(((record.ref not in first, order), hit))
        out.sort(key=lambda row: row[0])
        return [hit for _, hit in out[:limit]]

    def _way_to(self, reach: Reach, record: _Record) -> Way | None:
        """The way to this thing. Any spot of its place will do where its own is not known."""
        at = record.approach or record.pos
        if at is None or not all(map(math.isfinite, at[:3])):
            return reach.to((self._space(record.cell), None), None)
        return reach.to(self.atlas.place(record.cell, at), at)

    def told(self, way: Way, known: bool = True) -> dict[str, Any]:
        """The way in the words of a search result: the first door, and how far it is if the place is `known`.
        """
        steps = [rec for rec, _ in way.steps]
        doors = [rec for rec in steps if rec.link is not None]
        return {
            "getting_there": self.step(steps[0]), "doors": len(doors),
            "door_chain": [fmt_id(rec.ref) for rec in self.atlas.certain(way)],
            "_by_doors": [fmt_id(ref) for rec in doors for ref in (rec.ref, rec.link)],
            **({"estimated_walk": round(way.walk), "walk_after_gate": round(way.walk - way.first)}
               if known else {})}

    def step(self, rec: Any) -> dict[str, Any]:
        """A step of a way: a door, or the switch of a great gate or of a floor that falls."""
        if isinstance(rec, _Record):
            return self._describe(rec)
        name = self._cell_name(rec.cell) if rec.cell in self._cells else ""
        return {"ref": fmt_id(rec.ref), "type": "ACTI", "name": rec.name, "cell": fmt_id(rec.cell),
                "pos": list(rec.pos), "static": True, **({"cell_name": name} if name else {})}


def _records(
    buf: memoryview, off: int, end: int, world: int | None = None, cell: int | None = None
) -> Iterator:
    yield from E.record_offsets(buf, off, end, _TOP_GROUPS, world, cell)


def _placement(kind: bytes, cell: int, subs: dict[bytes, bytes]) -> _Placement | None:
    base, data, xtel = (subs.get(k, b"") for k in (b"NAME", b"DATA", b"XTEL"))
    if len(base) < 4 or len(data) < 12:
        return None
    pos = struct.unpack_from("<3f", data)
    if not all(map(math.isfinite, pos)):
        return None
    link = struct.unpack_from("<I", xtel)[0] if len(xtel) >= 4 else None
    teleport = struct.unpack_from("<3f8xf", xtel, 4) if len(xtel) >= 28 else None
    if teleport is not None and not all(map(math.isfinite, teleport)):
        teleport = None
    return _Placement(
        cell,
        "PLACE" if b"XMRK" in subs else kind.decode("ascii"),
        struct.unpack_from("<I", base)[0],
        E._zstr(subs.get(b"FULL", b"")),
        pos,
        teleport,
        link,
    )


def _lock_hint(data: bytes) -> bool:
    # TES4 REFR/XLOC. Older records omit four bytes before the flags. Exclude keys,
    # broken records and out-of-range levels. Only a live inspection establishes access.
    if len(data) not in (12, 16) or any(data[4:8]) or data[0] > 100:
        return False
    return data[0] > 0 or bool(data[-4] & 4)


def _ownership(subs: dict[bytes, bytes]) -> list[int] | None:
    raw, rank = subs.get(b"XOWN", b""), subs.get(b"XRNK", bytes(4))
    if len(raw) != 4 or len(rank) != 4 or b"XGLB" in subs:
        return None
    owner = int.from_bytes(raw, "little")
    required = int.from_bytes(rank, "little", signed=True)
    return [owner, required] if owner and 0 <= required <= 127 else None


_GIVES = re.compile(r"(?:(\w+)\s*\.\s*setownership|setcellownership\s+(\w+))[ \t]*(\w*)", re.IGNORECASE)


def _given(script: str) -> set[str]:
    """The editor names of what this script can make the player's own: no new owner named means the player.
    Rented beds, houses for sale, a few rewards. Jauffre unlocks his chest and gives it to her,
    and `loot` passed it by, as the house belongs to the priory (`life_01`)."""
    lines = "\n".join(line.split(";")[0] for line in script.splitlines())
    return {(ref or cell).casefold() for ref, cell, owner in _GIVES.findall(lines)
            if owner.casefold() in ("", "player", "playerref", "playerfaction")}


def _daily_package(subs: dict[bytes, bytes]) -> tuple | None:
    """A daily window with a specific place, never a guessed object-type target. A package for any hour is the
    whole day: what they do when nothing before it in their list applies. The Countess of Anvil is in her
    rooms then, and rt_life_14 looked for her in the empty hall and gave up (AI-632). One for certain days of
    the week is a place on some days: Agarmir goes to the market from Monday to Friday, and without that he
    seemed never to leave his house."""
    schedule, place = subs.get(b"PSDT", b""), subs.get(b"PLDT", b"")
    if len(schedule) != 8 or len(place) != 12:
        return None
    month, day, date, start, duration = struct.unpack("<bbBbi", schedule)
    kind, location, _ = struct.unpack("<iIi", place)
    conditional = b"CTDA" in subs or b"CTDT" in subs or day != -1
    if start == -1 and not conditional:
        start, duration = 0, 24
    if (
        (month, date) != (-1, 0) or not 0 <= start < 24 or not 0 < duration <= 24
        or kind not in (0, 1, 3) or (kind != 3 and not location)
    ):
        return None
    return start, duration, kind, location, conditional


class _Plan(NamedTuple):
    """When an AI package applies, and whether its owner serves customers meanwhile."""
    day: int
    start: int
    hours: int
    certain: bool
    sells: bool
    begins: bool | None  # by locking the doors of that place (True) or by unlocking them
    ends: bool | None

    def covers(self, day: int, hour: int) -> bool:
        ago = (hour - self.start) % 24 if self.start >= 0 else 0
        return (self.start < 0 or ago < self.hours) and (  # without a duration it is over once it is done
            self.day < 0 or (day - (ago > hour)) % 7 in _DAYS.get(self.day, (self.day,)))


_DAYS = {7: (1, 2, 3, 4, 5), 8: (0, 6), 9: (1, 3, 5), 10: (2, 4)}  # 0 is Sundas


def _plan(subs: dict[bytes, bytes]) -> _Plan | None:
    """Flags of PKDT: "offers services" (Actor::OffersServicesPackage), and the doors to lock or to unlock at
    its start, at its end and on arrival."""
    data, schedule = subs.get(b"PKDT", b""), subs.get(b"PSDT", b"")
    if not data or len(schedule) != 8:
        return None
    month, day, date, start, hours = struct.unpack("<bbBbi", schedule)
    certain = (month, date) == (-1, 0) and b"CTDA" not in subs and b"CTDT" not in subs
    flags = int.from_bytes(data[:2], "little")

    def doors(lock: int, unlock: int) -> bool | None:
        return True if flags & lock else False if flags & unlock else None

    return _Plan(day, start, hours, certain, bool(flags & 1), doors(0x28, 0x140), doors(0x10, 0x80))


def _selling_hours(plans: list[_Plan]) -> list[tuple[int, int]]:
    """Hours in which somebody may serve customers on some day, as (start, hours). The first package that
    applies is the one they follow, so a shop that is "always open" shuts while they sleep and eat.

    Reliable only for those who lock up when they stop selling: in 38 recorded talks outside these hours 37
    had nothing for sale. Others, most of them in guilds, still had something in 72 of 150."""
    if not any(plan.sells for plan in plans):
        return []

    def may(day: int, hour: int) -> bool:
        for plan in plans:
            if plan.covers(day, hour) and (plan.sells or plan.certain):
                return plan.sells
        return False

    return _spans([any(may(day, hour) for day in range(7)) for hour in range(24)])


def _spans(hours: list[bool]) -> list[tuple[int, int]]:
    """(start, length) of each run of such hours of the day."""
    if all(hours):
        return [(0, 24)]
    starts = [h for h in range(24) if hours[h] and not hours[h - 1]]
    return [(h, next(n for n in range(1, 25) if not hours[(h + n) % 24])) for h in starts]


def _for_a_quest(inside: Iterable[tuple[int, int]], lists: dict[int, tuple[int, int, list[tuple[
        int, int, int]]]], fetched: set[int]) -> list[tuple[int, int]]:
    """What of this only a quest can want, by itself or in a list of nothing else."""
    return [(thing, count) for thing, count in inside if thing in fetched or thing in lists and (
        given := lists[thing][2]) and all(item in fetched for _, item, _ in given)]


def always(thing: int, lists: dict[int, tuple[int, int, list[tuple[int, int, int]]]], goods: dict[int, str],
            path: tuple[int, ...] = ()) -> str | None:
    """The name of this thing, or the one that a leveled list gives whatever her level. The Ayleid Crown of
    Lindai is six things, one for each range of levels, and its chest has the list of them. Every search for
    it led vanilla_new_knight_057 to a room without doors."""
    if thing not in lists:
        return goods.get(thing)
    nothing, _, entries = lists[thing]
    if nothing or thing in path or not entries or min(level for level, _, _ in entries) > 1:
        return None
    names = {always(item, lists, goods, (*path, thing)) if count > 0 else None for _, item, count in entries}
    return names.pop() if len(names) == 1 else None


def _unlocked_hours(plans: list[_Plan]) -> list[tuple[int, int]]:
    """When somebody leaves their doors unlocked, if they lock them at all. In 420 sessions 1,467 of 1,731
    doors seen in such hours were open. Thorley locks his farmhouse for the night and for his hours with the
    sheep. Mograsha stood there at eight, nine, noon and five, and not in the evening (AI-1191)."""
    def followed(hour: int) -> _Plan | None:
        return next((p for p in plans if p.certain and p.day == -1 and p.covers(0, hour)), None)

    locked, shut, before = {}, None, None
    for hour in [*range(24)] * 2:  # the second day begins as the first has ended
        now = followed(hour)
        if now is not before:
            turns = (now.begins if now else None, before.ends if before else None, shut)
            shut = next((turn for turn in turns if turn is not None), None)
        before, locked[hour] = now, shut
    return _spans([not locked[h] for h in range(24)]) if any(locked.values()) else []


def _matches(stage: int, op: int, n: int) -> bool:
    return (stage == n, stage != n, stage > n, stage >= n, stage < n, stage <= n)[op]


def _required_stages(fields) -> list[tuple[int, int, int]]:
    """Read only a direct GetStage compared to a literal, with no disjunctions."""
    checks = []
    for tag, value in fields:
        if tag not in (b"CTDA", b"CTDT"):
            continue
        if len(value) != 24 or value[0] & 1:
            return []
        flags, limit, fn, form = struct.unpack_from("<B3xfII", value)
        if (
            fn == 58 and flags & 31 == 0 and flags >> 5 <= 5
            and 0 < form < 0xFF000000 and 0 <= limit <= 255 and limit.is_integer()
        ):
            checks.append((form, flags >> 5, int(limit)))
    return checks


def _index(
    paths: tuple[Path, ...],
) -> tuple[dict[int, _Cell], dict[int, str], list[_Record], dict, dict, dict, dict, dict, dict, dict]:
    esm_path = paths[0]
    source = E.IndexRecords(paths, _TOP_GROUPS | {b"FACT"})
    from vibqa.play import shelves  # it asks this module

    forms: dict[int, tuple[str, str]] = {}
    meshes = {}
    cells: dict[int, _Cell] = {}
    worlds: dict[int, str] = {}
    placements: dict[int, _Placement] = {}
    parents, scripted, scripts = {}, {}, {}
    sizes = {}  # scale and turn of the things with a script
    vague, boxes, boxed = set(), {}, {}  # cells without coordinates; models and places of what may kill
    services, providers = {}, {}
    packages, routines, plans = {}, {}, {}
    books = {}
    owners = {}
    editor_names, given = {}, set()
    locks, door_locks = set(), set()
    lock_states, scripted_doors, door_models = {}, set(), {}
    door_owners = {}
    guilds, aims = set(), set()
    goods, contents, refilled, lists, stock = {}, {}, set(), {}, set()
    for kind, flags, ref, _, _, raw in source.select({b"FACT", b"QUST"}):
        if flags & _DELETED:
            continue
        if kind == b"FACT" and b"MNAM" in dict(E._subrecords(raw)):
            guilds.add(ref)
        elif kind == b"QUST":
            aims.update(struct.unpack_from("<I", v)[0] for tag, v in E._subrecords(raw)
                        if tag == b"QSTA" and len(v) >= 4)
    fetched, later = set(), set()
    leads: dict[int, list[int]] = {}
    waters, fires = {}, set()  # the water of a cell or a world, and the kinds that burn
    catalog = magic.catalog(esm_path)
    restorative_spells, deadly_spells = catalog.restorative_spells, catalog.deadly_spells
    skills = advancement.training(esm_path)
    for kind, flags, ref, world, cell, raw in source.select(_TOP_GROUPS | {b"LVLI"}):
        if flags & _DELETED or ref == 0x14:  # deleted or player reference
            continue
        # The Gatekeeper too stands there eight times, once for each range of levels, and the quest switches
        # one on. life_01_050 was led to a skeleton of that name three times (AI-516).
        if flags & _DISABLED and kind not in _PLACED_TYPES:
            continue
        if kind == b"LVLI":
            lists[ref] = shelves._list(E._subrecords(raw))
            continue
        subs = dict(E._subrecords(raw))
        if len(chest := subs.get(b"XMRC", b"")) == 4:
            stock.add(struct.unpack("<I", chest)[0])
        if kind == b"CONT":
            contents[ref] = [struct.unpack("<Ii", data) for tag, data in E._subrecords(raw)
                             if tag == b"CNTO" and len(data) == 8]
            if subs.get(b"DATA", b"\0")[0] & _REFILLS:
                refilled.add(ref)
        if kind in (b"SCPT", b"QUST"):
            for tag, text in E._subrecords(raw):  # a quest has a script for each of its stages
                if tag == b"SCTX":
                    given |= _given(E._zstr(text))
        if kind in (b"CELL", b"REFR") and b"EDID" in subs:
            editor_names[E._zstr(subs[b"EDID"]).casefold()] = ref
        if kind == b"QUST":
            continue
        if kind == b"WATR":
            if subs.get(b"FNAM", b"\0")[0] & 1:
                fires.add(ref)
            continue
        if len(sort := subs.get(b"XCWT" if kind == b"CELL" else b"NAM2", b"")) == 4 and kind in _STRUCTURES:
            waters[ref] = struct.unpack("<I", sort)[0]
        # Default city stops are enabled by a parent after the tutorial. Keep their
        # coordinates separate from searchable placements. Only the UI grants travel.
        if flags & _DISABLED and kind == b"REFR" and not (b"XMRK" in subs and b"XESP" in subs):
            # Gelebourne's Journal comes to its room when Bradon's wife has spoken. Left out here, the search
            # knew only the copy in a test cell, "no route", and shara_after_056 gave it up twice (AI-458).
            # The gate outside Chorrol comes with "Allies for Bruma". The search knew the eight others around
            # there, and rt_shara_09 went into one of those (AI-567).
            # Rythe paints the way out of his picture. rt_shara_15 asked for the "Return Portal" ten times and
            # was told to look at the scenery. A door with a name of its own is one a script opens (AI-598).
            base = struct.unpack("<I", subs[b"NAME"])[0] if len(subs.get(b"NAME", b"")) == 4 else None
            # So is one that only swings open: the way into the crawlspace of Baenlin's House. One that leads
            # wherever the lot falls (a gate to Oblivion) stays out, as nobody knows yet what is behind it.
            door = b"EDID" in subs and forms.get(base, ("",))[0] == "DOOR" and (
                b"XTEL" in subs or base not in leads)
            # Herminia's cask comes with the quest for the crown in it. For "Ayleid Crown of Nenalata"
            # batch1_neutral_232 was shown a test room without doors, four times.
            if ref not in aims and base not in fetched and not door and not _for_a_quest(
                    contents.get(base, ()), lists, fetched):
                continue
            later.add(ref)
        if flags & commerce.QUEST_ITEM and kind in commerce.GOODS:
            fetched.add(ref)
        if kind == b"STAT":
            if label := _mesh_label(subs.get(b"MODL", b"")):
                meshes[ref] = label
            continue
        if kind == b"PACK":
            if package := _daily_package(subs):
                packages[ref] = (*package, _required_stages(E._subrecords(raw)))
            if plan := _plan(subs):
                plans[ref] = plan
            continue
        if kind == b"NPC_" and b"PKID" in subs:
            routines[ref] = [
                struct.unpack("<I", data)[0] for tag, data in E._subrecords(raw)
                if tag == b"PKID" and len(data) == 4
            ]
        if kind == b"SCPT":
            if risk := hazards.classify(E._zstr(subs.get(b"SCTX", b"")), restorative_spells, deadly_spells):
                scripts[ref] = risk
            continue
        if kind in (b"CELL", b"REFR") and (b"XOWN" in subs or b"XRNK" in subs or b"XGLB" in subs):
            owners[fmt_id(ref)] = _ownership(subs)
        if kind in _PLACED_TYPES:
            assert cell is not None
            if placed := _placement(kind, cell, subs):
                if flags & _DISABLED and ref not in later:
                    placed = placed._replace(kind="MAP_STOP" if kind == b"REFR" else _ABSENT)
                placements[ref] = placed
                if (placed.base in boxes or placed.base in scripted) and len(subs[b"DATA"]) >= 24:
                    grown = subs.get(b"XSCL", b"")
                    sizes[ref] = (struct.unpack("<f", grown)[0] if len(grown) == 4 else 1.0,
                                  struct.unpack_from("<f", subs[b"DATA"], 20)[0])
                    if placed.base in boxes:
                        boxed[ref] = (boxes[placed.base], *sizes[ref])
                if kind == b"REFR" and _lock_hint(subs.get(b"XLOC", b"")):
                    locks.add(ref)
                if placed.link is not None:
                    lock_states[ref] = E.lock_state(subs)
                    if subs.get(b"XLOC", b"\0")[0]:
                        door_locks.add(ref)
                    if len(owner := subs.get(b"XOWN", b"")) == 4:
                        door_owners[ref] = struct.unpack("<I", owner)[0]
                if len(parent := subs.get(b"XESP", b"")) >= 4:
                    parents[ref] = struct.unpack_from("<I", parent)[0]
            continue
        name = E._zstr(subs.get(b"FULL", b""))
        if kind in commerce.GOODS and (" " in name or name and kind not in (b"BOOK", b"KEYM")):
            goods[ref] = name  # as in commerce.goods_names
        if kind == b"NPC_" and (offers := _services(subs.get(b"AIDT", b""))):
            services[ref] = {"base": fmt_id(ref), "offers": offers}
            if "Spell merchant" in offers:
                services[ref]["spells"] = _seller_spells(raw, catalog, skills)
        if kind in (b"ACTI", b"FLOR") and len(script := subs.get(b"SCRI", b"")) == 4:
            label = name or E._zstr(subs.get(b"EDID", b"")) or "Scripted object"
            scripted[ref] = (label[:64], kind.decode("ascii"), struct.unpack("<I", script)[0])
            if pits.box(model := E._zstr(subs.get(b"MODL", b"")), 1.0) or zones.known(model):
                boxes[ref] = model
        if kind == b"CELL":
            grid = subs.get(b"XCLC", b"")
            level = subs.get(b"XCLW", b"")
            cell_data = subs.get(b"DATA", b"")
            has_water = (not cell_data) or bool(cell_data[0] & 0x02)
            water = struct.unpack("<f", level)[0] if len(level) == 4 and has_water else None
            if water is not None and (not math.isfinite(water) or abs(water) >= 5e5):
                water = None
            cells[ref] = _Cell(name, world, E.grid_of(grid, flags) if world is not None else None, water)
            if world is not None and not grid:
                vague.add(ref)
        elif kind == b"WRLD":
            if name.startswith("Test"):  # the courtyard of Castle Anvil kept its working title, "TestEndGame"
                own = E._zstr(subs.get(b"EDID", b"")).removesuffix("World")
                name = " ".join(re.findall("[A-Z][a-z]+", own))
            worlds[ref] = name
        else:
            forms[ref] = (kind.decode("ascii"), name)
            if kind == b"DOOR":
                door_models[ref] = E._zstr(subs.get(b"MODL", b""))
            if kind == b"DOOR" and b"SCRI" in subs:
                scripted_doors.add(ref)
            if kind == b"DOOR" and (places := [
                    struct.unpack("<I", data)[0] for tag, data in E._subrecords(raw)
                    if tag == b"TNAM" and len(data) == 4]):
                leads[ref] = places

    cells = {ref: info._replace(burns=waters.get(ref, waters.get(info.world)) in fires)
             for ref, info in cells.items()}
    # Only a look at the thing itself tells whose it is by now.
    owners.update({fmt_id(editor_names[name]): None for name in given if name in editor_names})
    grids = {(info.world, *info.grid): cell for cell, info in sorted(
        cells.items(), key=lambda row: row[0] not in vague) if info.grid is not None}
    sealed = E.sealed_doors(lock_states, {ref: placements[ref].link for ref in lock_states},
                            lambda ref: placements[ref].base, scripted_doors, source.files, None,
                            {ref for ref, owner in door_owners.items() if owner in guilds})
    from vibqa.play import nif

    for dref, dplaced in placements.items():
        if (
            dref not in sealed
            and forms.get(dplaced.base, ("", ""))[0] == "DOOR"
            and dplaced.link is None
            and dplaced.base not in scripted_doors
            and dplaced.base not in leads
            and (dmodl := door_models.get(dplaced.base))
            and not nif.has_moving_parts(esm_path.parent, dmodl)
        ):
            sealed.add(dref)
    records = []
    scenery = defaultdict(lambda: defaultdict(list))
    location_cells = {}
    door_positions: dict[int, Point] = {}
    for ref, placed in placements.items():
        cell = placed.cell
        info = cells.get(cell)
        if info is None:
            continue
        if info.world is not None:
            # Persistent exterior placements are grouped under a world-wide CELL without XCLC.
            xy = tuple(math.floor(axis / _CELL_SIZE) for axis in placed.pos[:2])
            exterior = grids.get((info.world, *xy))
            if exterior is None:
                continue
            cell = exterior
        if placed.kind == "REFR" and (label := meshes.get(placed.base)) and ref not in parents:
            scenery[fmt_id(cell)][label].append([round(v) for v in placed.pos])
        location_cells[ref] = cell
        kind_name, name = forms.get(placed.base, ("", ""))
        name = placed.name or name
        if placed.kind in ("PLACE", "MAP_STOP"):
            kind_name = placed.kind
        elif placed.kind == _ABSENT:
            if kind_name not in ("NPC_", "CREA") or not name:
                continue
            kind_name = _ABSENT
        elif placed.kind in ("ACHR", "ACRE"):
            if kind_name not in _ACTOR_TYPES:
                continue
            name = (
                name
                or {"NPC_": "NPC spawn", "CREA": "Creature spawn", "LVLC": "Leveled creature spawn"}[
                    kind_name
                ]
            )
        elif kind_name in _ACTOR_TYPES:
            continue
        if kind_name == "DOOR":
            if placed.base == E.PRISON_MARKER or ref in sealed:
                continue
            name = name or "Door"
            door_positions.setdefault(cell, placed.pos)
        elif kind_name == "CONT":
            name = name or "Container"
        if not name or not kind_name:
            continue
        link = placed.link if kind_name == "DOOR" and ref not in later else None
        other = placements.get(link) if link is not None else None
        approach = other.teleport if other and other.link == ref else None
        if kind_name == "NPC_" and placed.base in services:
            day = [plans[pid] for pid in routines.get(placed.base, ()) if pid in plans]
            hours, shuts = _selling_hours(day), any(plan.sells and plan.ends for plan in day)
            providers[fmt_id(ref)] = {**services[placed.base],
                                      **({"hours" if shuts else "maybe_hours": hours} if hours else {})}
        if kind_name == "BOOK" and (base := fmt_id(placed.base)) in skills.books and ref not in later:
            books[fmt_id(ref)] = (base, skills.books[base])
        # Two doors that lead to each other share one lock (`TESObjectREFR::GetLock`). Between the bailey of
        # Vitharn and its keep only the inner one has it, and batch1_good_188 went to the outer one all night.
        beyond = kind_name == "DOOR" and ref not in door_locks and link in door_locks and bool(
            other) and other.link == ref
        records.append(_Record(
            ref, cell, kind_name, name, placed.pos, link, approach,
            beyond or ref in (locks if kind_name == "CONT" else door_locks),
            fmt_id(placed.base) if kind_name in ("ALCH", "MISC") and ref not in parents.keys() | later
            else None, ref in later,
            leads.get(placed.base, ()) if kind_name == "DOOR" and link is None else (),
            placed.link if kind_name == "DOOR" and ref in later else None, lock_beyond=beyond,
        ))

    for cell, info in cells.items():
        if info.name:
            # An interior has no global origin. Report an actual doorway when one is recorded.
            records.append(_Record(cell, cell, "CELL", info.name, door_positions.get(cell)))
    risks = {**hazards.catalog(placements, parents, scripted, scripts, boxed, sizes),
             **plates.catalog(placements, parents, scripted, scripts),
             **pits.catalog(placements, boxed, scripted, scripts)}
    schedules: dict[str, list] = defaultdict(list)
    unlocked: dict[str, list[tuple[int, int]]] = {}
    for record in records:
        if record.kind != "NPC_":
            continue
        for pid in routines.get(placements[record.ref].base, ()):
            if pid not in packages:
                continue
            start, duration, kind, location, conditional, conditions = packages[pid]
            # PLDT 3 uses the actor's editor location. Persistent exterior
            # references use the grid at their coordinates, not their parent group.
            dest = location_cells.get(location) if kind == 0 else location if kind == 1 else record.cell
            if dest in cells:
                spot = placements[location].pos if kind == 0 else record.pos if kind == 3 else None
                schedules[fmt_id(record.ref)].append((
                    start, duration, dest, conditional, conditions,
                    *([spot] if spot and cells[dest].world is not None else ())))
        day = [plans[pid] for pid in routines.get(placements[record.ref].base, ()) if pid in plans]
        if hours := _unlocked_hours(day):
            unlocked[fmt_id(record.ref)] = hours
    # Keep hundreds of thousands of scenery pieces out of global name searches
    # and expand only the cells the driver actually asks about.
    packed = {key: json.dumps(group, separators=(",", ":")) for key, group in scenery.items()}
    kept: dict[str, tuple[str, list[tuple[int, int, bool]]]] = {}
    for record in records:
        if record.kind != "CONT" or record.ref in stock | parents.keys():
            continue
        held: dict[str, int] = defaultdict(int)
        inside = contents.get(base := placements[record.ref].base, ())
        for thing, count in _for_a_quest(inside, lists, fetched) if record.ref in later else inside:
            if count > 0 and (name := always(thing, lists, goods)):
                held[name] += count
        for name, count in held.items():
            kept.setdefault(_words(name), (name, []))[1].append((record.ref, count, base in refilled))
    return cells, worlds, records, risks, providers, books, owners, schedules, packed, kept, unlocked


_RENAMES = re.compile(r'setcellfullname[\s,]+"?(\w+)"?[\s,]+"([^"]+)"', re.IGNORECASE)


def _new_names(paths: E.Files) -> dict[int, str]:
    """Cell -> what a quest calls it from some stage on. Every house that is for sale gets a new name when it
    is bought. Elara looked 60 decisions for "My Imperial City House": the data knows a "Shack for Sale"."""
    names = {cell.casefold(): name for _, _, quest in E.records(paths, {b"QUST"})
             for tag, text in E._subrecords(quest) if tag == b"SCTX"
             for cell, name in _RENAMES.findall(E._zstr(text))}
    return {ref: name for _, _, ref, land, _, read in (E.placed(paths, {b"CELL"}) if names else ())
            if land is None and (name := names.get(
                E._zstr(dict(E._subrecords(read())).get(b"EDID", b"")).casefold()))}


def load(esm_path: Path, cache_dir: Path, plugins: Iterable[str | Path] | None = None) -> World:
    """Load or build the versioned placement index for the active load order."""
    paths = E.load_order(Path(esm_path).resolve(), plugins)
    files = E.signature(paths)
    cache = Path(cache_dir) / f"esm_world_{files}_v{_VERSION}.json.gz"
    world, renamed = None, _new_names(paths)
    if cache.is_file():
        try:
            with gzip.open(cache, "rt", encoding="utf-8") as stream:
                cells, worlds, records, *rest = json.load(stream)
            world = World({int(ref): _Cell(*row) for ref, row in cells.items()},
                          {int(ref): name for ref, name in worlds.items()},
                          [_Record(*row) for row in records], *rest, renamed=renamed)
        except (ValueError, TypeError, KeyError, AttributeError, OSError, EOFError, zlib.error):
            pass  # Regenerate an unreadable cache from the master file.
    if world is None:
        data = _index(paths)
        cache.parent.mkdir(parents=True, exist_ok=True)
        # Competing sessions can build the same index. Publish a complete cache atomically.
        with NamedTemporaryFile(dir=cache.parent, delete=False) as stream:
            tmp = Path(stream.name)
        try:
            with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=3) as stream:
                json.dump(data, stream, separators=(",", ":"))
            try:
                tmp.replace(cache)
            except PermissionError:
                if not cache.is_file():
                    raise  # Windows may hold an existing cache open in another reader.
        finally:
            tmp.unlink(missing_ok=True)
        world = World(*data, renamed=renamed)
    world.files = files
    return world
