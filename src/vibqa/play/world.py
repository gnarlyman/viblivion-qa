"""Static places, placements and directed load-door routes from the supplied Oblivion.esm.

Coordinates describe the master file. Actor records are historical spawn placements, and the
index has no information about current actors, loot, locks or quest-dependent accessibility.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import math
import re
import struct
import zlib
from collections import defaultdict, deque
from collections.abc import Iterator
from heapq import nsmallest
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play.protocol import fmt_id, parse_hex_id

_VERSION = 1
_CELL_SIZE = 4096
_UNAVAILABLE = 0x20 | 0x800  # deleted or initially disabled
_FORM_TYPES = E.NAMED_TYPES | {b"LVLC"}
_PLACED_TYPES = {b"REFR", b"ACHR", b"ACRE"}
_ACTOR_TYPES = {"NPC_", "CREA", "LVLC"}
_STRUCTURES = {b"CELL", b"WRLD"}
_TOP_GROUPS = _FORM_TYPES | _STRUCTURES
_ITEM_TYPES = {"ALCH", "AMMO", "APPA", "ARMO", "BOOK", "CLOT", "INGR", "KEYM", "MISC", "SGST", "SLGM", "WEAP"}
_TYPE_QUERIES = {
    "actor": _ACTOR_TYPES,
    "container": {"CONT"},
    "creature": {"CREA", "LVLC"},
    "door": {"DOOR"},
    "item": _ITEM_TYPES,
    "npc": {"NPC_"},
    "person": {"NPC_"},
    "place": {"CELL", "PLACE"},
    "spawn": _ACTOR_TYPES,
}
Point = tuple[float, float, float]
# Walkable spaces distinguish interior cell IDs from exterior worldspace IDs.
Space = tuple[bool, int]


class _Cell(NamedTuple):
    name: str
    world: int | None
    grid: tuple[int, int] | None


class _Placement(NamedTuple):
    cell: int
    kind: str
    base: int
    name: str
    pos: Point
    teleport: tuple[float, float, float, float] | None
    link: int | None


class _Record(NamedTuple):
    ref: int
    cell: int
    kind: str
    name: str
    pos: Point | None
    link: int | None = None
    approach: tuple[float, float, float, float] | None = None


def _words(text: str) -> str:
    return " ".join(re.findall(r"[^\W_]+", text.casefold()))


class World:
    """An index of master-file placements. Static search results are never live action targets."""

    def __init__(self, cells: dict[int, _Cell], worlds: dict[int, str], records: list[_Record]) -> None:
        self._cells = cells
        self._worlds = worlds
        self._by_ref = {r.ref: r for r in records if r.kind == "DOOR"}
        self._by_name: dict[str, list[_Record]] = defaultdict(list)
        self._by_type: dict[str, dict[int, list[_Record]]] = defaultdict(lambda: defaultdict(list))
        self._edges: dict[Space, list[tuple[Space, _Record]]] = defaultdict(list)
        for record in records:
            self._by_name[_words(self._name(record))].append(record)
            self._by_type[record.kind][record.cell].append(record)
            dest = self._by_ref.get(record.link) if record.link is not None else None
            if dest is not None and self._space(record.cell) != self._space(dest.cell):
                self._edges[self._space(record.cell)].append((self._space(dest.cell), record))

    def _space(self, cell: int) -> Space:
        world = self._cells[cell].world
        return (False, cell) if world is None else (True, world)

    def same_space(self, cell_id: str, other: str) -> bool:
        """Whether both cells share a continuous coordinate space in the index."""
        left, right = parse_hex_id(cell_id), parse_hex_id(other)
        if left is None or right is None or left not in self._cells or right not in self._cells:
            return False
        return self._space(left) == self._space(right)

    def worldspace(self, cell_id: str) -> str | None:
        """The exterior worldspace ID, or None for interiors and unknown cells."""
        cell = parse_hex_id(cell_id)
        return fmt_id(self._cells[cell].world) if cell is not None and cell in self._cells else None

    def exits(self, cell_id: str, pos: list[float], previous: str | None, limit: int) -> list[dict]:
        """Linked departures from this interior or worldspace, keeping return doors available."""
        cell = parse_hex_id(cell_id)
        if cell not in self._cells:
            return []
        edges = self._edges.get(self._space(cell), ())
        ranked = nsmallest(
            limit, edges,
            key=lambda pair: (
                bool(previous and self.door_destination(fmt_id(pair[1].ref)) == previous),
                self._distance(pos, pair[1]),
                pair[1].ref,
            ),
        )
        return [self._describe(door) for _, door in ranked]

    def door_destination(self, ref: str) -> str | None:
        door = self._by_ref.get(parse_hex_id(ref))
        if door and not door.link:
            return ""  # a known in-place gate, distinct from a missing record
        other = self._by_ref.get(door.link) if door else None
        return fmt_id(other.cell) if other else None

    def place(self, cell_id: str) -> str:
        cell = parse_hex_id(cell_id)
        return self._cell_name(cell) if cell is not None and cell in self._cells else ""

    def _cell_name(self, cell: int) -> str:
        info = self._cells[cell]
        return info.name or self._worlds.get(info.world or 0, "")

    def _name(self, record: _Record) -> str:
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
            hit["cell_name"] = cell.name
        if cell.world is not None:
            hit["worldspace"] = fmt_id(cell.world)
        dest = self._by_ref.get(record.link) if record.link is not None else None
        if dest is not None:
            hit["destination"] = fmt_id(dest.cell)
            hit["destination_ref"] = fmt_id(dest.ref)
            if dest.link == record.ref and record.approach is not None:
                hit["approach"] = list(record.approach)
            if name := self._cell_name(dest.cell):
                hit["destination_name"] = name
        return hit

    @staticmethod
    def _distance(position: list[float], record: _Record) -> float:
        if len(position) < 2 or record.pos is None:
            return math.inf
        axes = min(len(position), 3)
        return math.dist(position[:axes], record.pos[:axes])

    def _routes(
        self, cell: int, position: list[float], destinations: set[Space]
    ) -> dict[Space, tuple[int, _Record]]:
        if not destinations:
            return {}
        origin = self._space(cell)
        edges = sorted(
            self._edges.get(origin, ()), key=lambda edge: (self._distance(position, edge[1]), edge[1].ref)
        )
        todo = deque([(dest, 1, door) for dest, door in edges])
        routes: dict[Space, tuple[int, _Record]] = {}
        visited = {origin}
        while todo:
            space, steps, door = todo.popleft()
            if space in visited:
                continue
            visited.add(space)
            if space in destinations:
                routes[space] = (steps, door)
                if len(routes) == len(destinations):
                    break
            todo.extend((dest, steps + 1, door) for dest, _ in self._edges.get(space, ()))
        return routes

    def first_door(
        self, cell_id: str, destination_cell_id: str, position: list[float]
    ) -> dict[str, Any] | None:
        """The closest first door on a shortest directed route, where a cell transition is needed."""
        source, destination = parse_hex_id(cell_id), parse_hex_id(destination_cell_id)
        if source not in self._cells or destination not in self._cells:
            return None
        assert source is not None and destination is not None
        if self._space(source) == self._space(destination):
            return None
        target_space = self._space(destination)
        route = self._routes(source, position, {target_space}).get(target_space)
        return self._describe(route[1]) if route else None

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

    def search(self, query: str, cell_id: str, position: list[float], limit: int = 6) -> list[dict[str, Any]]:
        """Search by name or type, prioritizing local placements and then reachable remote cells."""
        term = _words(query)
        if not term or limit <= 0:
            return []
        source = parse_hex_id(cell_id)
        origin = self._space(source) if source is not None and source in self._cells else None
        type_query = term if term in _TYPE_QUERIES else term.removesuffix("s")
        # Both raw four-character record types (NPC_, WEAP, …) and readable categories are accepted.
        categories = _TYPE_QUERIES.get(type_query, {term.upper(), f"{term.upper()}_"})
        groups = [self._by_type[kind] for kind in categories if kind in self._by_type]
        if groups:
            matches = self._typed_matches(groups, source, origin, limit)
        elif type_query not in _TYPE_QUERIES:
            matches = [
                record for name, records in self._by_name.items() if term in name for record in records
            ]
        else:
            return []
        if not matches:
            return []
        spaces = {cell: self._space(cell) for cell in {record.cell for record in matches}}
        routes = {}
        if origin is not None and source is not None:
            local = [record for record in matches if spaces[record.cell] == origin]
            if len(local) >= limit:
                matches = local
            else:
                routes = self._routes(source, position, set(spaces.values()) - {origin})
        route_distances = {space: self._distance(position, door) for space, (_, door) in routes.items()}

        def rank(record: _Record) -> tuple[int, float, float, str, int]:
            space = spaces[record.cell]
            if space == origin:
                return (
                    int(record.cell != source),
                    0,
                    self._distance(position, record),
                    record.name,
                    record.ref,
                )
            if route := routes.get(space):
                return (2, route[0], route_distances[space], record.name, record.ref)
            return (3, math.inf, math.inf, record.name, record.ref)

        out = []
        for record in nsmallest(limit, matches, key=rank):
            hit = self._describe(record)
            if route := routes.get(spaces[record.cell]):
                hit["getting_there"] = self._describe(route[1])
            out.append(hit)
        return out


def _records(
    buf: memoryview, off: int, end: int, world: int | None = None, cell: int | None = None
) -> Iterator:
    """Walk TES4 record groups while retaining the world and cell context of placed records."""
    while off + E._REC.size <= end:
        if buf[off : off + 4] == b"GRUP":
            _, size, label, group = E._GRP.unpack_from(buf, off)
            start, stop = off + E._GRP.size, off + size
            if not start <= stop <= end:
                raise ValueError("Invalid ESM group size")
            lab = struct.unpack("<I", label)[0]
            if group == 0 and label in _TOP_GROUPS:
                yield from _records(buf, start, stop)
            elif group == 1:
                yield from _records(buf, start, stop, world=lab)
            elif group in E._CELL_CHILD_GROUPS:
                yield from _records(buf, start, stop, world, lab)
            elif group in (2, 3, 4, 5):
                yield from _records(buf, start, stop, world)
            off = stop
            continue
        kind, size, flags, ref = E._REC.unpack_from(buf, off)
        body = off + E._REC.size
        off = body + size
        if off > end:
            raise ValueError("Invalid ESM record size")
        if kind in _TOP_GROUPS or (kind in _PLACED_TYPES and cell is not None):
            yield kind, flags, ref, world, cell, body, size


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


def _index(esm_path: Path) -> tuple[dict[int, _Cell], dict[int, str], list[_Record]]:
    buf = memoryview(esm_path.read_bytes())
    kind, header_size, _, _ = E._REC.unpack_from(buf)
    if kind != b"TES4":
        raise ValueError("Expected a TES4 master file")
    forms: dict[int, tuple[str, str]] = {}
    cells: dict[int, _Cell] = {}
    worlds: dict[int, str] = {}
    placements: dict[int, _Placement] = {}
    for kind, flags, ref, world, cell, body, size in _records(buf, E._REC.size + header_size, len(buf)):
        if flags & _UNAVAILABLE or ref == 0x14:  # player reference
            continue
        subs = dict(E._subrecords(E._record_data(buf, body, size, flags)))
        if kind in _PLACED_TYPES:
            assert cell is not None
            if placed := _placement(kind, cell, subs):
                placements[ref] = placed
            continue
        name = E._zstr(subs.get(b"FULL", b""))
        if kind == b"CELL":
            grid = subs.get(b"XCLC", b"")
            cells[ref] = _Cell(name, world, struct.unpack_from("<ii", grid) if len(grid) >= 8 else None)
        elif kind == b"WRLD":
            worlds[ref] = name
        else:
            forms[ref] = (kind.decode("ascii"), name)

    grids = {(info.world, *info.grid): cell for cell, info in cells.items() if info.grid is not None}
    records = []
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
        kind_name, name = forms.get(placed.base, ("", ""))
        name = placed.name or name
        if placed.kind == "PLACE":
            kind_name = "PLACE"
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
            name = name or "Door"
            door_positions.setdefault(cell, placed.pos)
        elif kind_name == "CONT":
            name = name or "Container"
        if not name or not kind_name:
            continue
        link = placed.link if kind_name == "DOOR" else None
        other = placements.get(link) if link is not None else None
        approach = other.teleport if other and other.link == ref else None
        records.append(_Record(ref, cell, kind_name, name, placed.pos, link, approach))

    for cell, info in cells.items():
        if info.name:
            # An interior has no global origin. Report an actual doorway when one is recorded.
            records.append(_Record(cell, cell, "CELL", info.name, door_positions.get(cell)))
    return cells, worlds, records


def load(esm_path: Path, cache_dir: Path) -> World:
    """Load or build the versioned static index for the supplied master file."""
    p = Path(esm_path).resolve()
    st = p.stat()
    source = hashlib.sha256(str(p).encode("utf-8")).hexdigest()[:12]
    cache = Path(cache_dir) / f"esm_world_{source}_{st.st_size}_{st.st_mtime_ns}_v{_VERSION}.json.gz"
    if cache.is_file():
        try:
            with gzip.open(cache, "rt", encoding="utf-8") as stream:
                cells, worlds, records = json.load(stream)
            return World(
                {int(ref): _Cell(*row) for ref, row in cells.items()},
                {int(ref): name for ref, name in worlds.items()},
                [_Record(*row) for row in records],
            )
        except (ValueError, TypeError, KeyError, AttributeError, OSError, EOFError, zlib.error):
            pass  # Regenerate an unreadable cache from the master file.
    cells, worlds, records = _index(p)
    cache.parent.mkdir(parents=True, exist_ok=True)
    # Competing sessions can build the same index. Publish a complete cache atomically.
    with NamedTemporaryFile(dir=cache.parent, delete=False) as stream:
        tmp = Path(stream.name)
    try:
        with gzip.open(tmp, "wt", encoding="utf-8", compresslevel=3) as stream:
            json.dump([cells, worlds, records], stream, separators=(",", ":"))
        try:
            tmp.replace(cache)
        except PermissionError:
            if not cache.is_file():
                raise  # Windows may hold an existing cache open in another reader.
    finally:
        tmp.unlink(missing_ok=True)
    return World(cells, worlds, records)
