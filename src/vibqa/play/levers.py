"""Gates that a lever, a block or a button opens, from the master file (AI-382).

An iron gate has no lock, and tells whoever tries it only that it is "opened remotely". In Fort Blueblood
life_01_009 ran against one, tried the gate, its lever behind the bars, a step aside and a way back to the
path, and then found the way round: eight decisions.

The game knows it all. A switch activates its parent, the script of a gate says that it opens a path
(`enableLinkedPathPoints`), and the path grid names the points that are closed until then (`PGRL`)."""

from __future__ import annotations

import heapq
import math
import re
import struct
import zlib
from collections.abc import Callable, Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import holes
from vibqa.play import protocol as P

NEAR = 250.0  # a walk that ends this close to the shut gate on its way was ended by it
BRIDGE = 450.0  # falls this close to a drawbridge were falls off its edge
SPOT = 260.0  # from a point of the path grid to something beside it
FLOOR = 170.0  # and in height: a lever hangs on the wall
HOURS = 72.0  # a place is as it was after three days
AGAIN = 3.0  # hours until a gate without a switch is worth another look, twice as many each time it is shut
SWING = 2500  # ms for a gate to open
LOWER = 10000  # ms for a drawbridge: its handle takes 2 seconds, it takes 4.5, and she must not be early
CHAIN = 6
DROPS = "floor she stands on, and she falls to the level below: the way on when no other is left"
FEET = 300.0  # so near to its switch a floor that falls takes along who uses it
CLOSED = 20000.0  # price of a link through a shut gate: any way round comes first
SAVES = 1500.0, 0.2  # units a pulled lever has to save her, and the share of the way round
OVER = "opened"
SHUT = "shut_gate"
RISES = 300.0  # units a lift goes up at least
TILTED = 0.5  # radians: a gate that leans so far is rubble
ASTRIDE = 40.0  # units from a link of the path grid to a gate that stands across it
BLOCKS = 150.0  # units to a gate off every path that a walk ran against
WALL_XY, WALL_DZ = 330.0, 100.0  # from a secret wall to the points before and behind it, and between these


class Switch(NamedTuple):
    ref: str
    name: str
    pos: tuple[float, float, float]
    cell: int = 0  # when it may be somewhere else than its gate


class Gate(NamedTuple):
    ref: str
    name: str
    cell: int
    points: tuple[tuple[float, float, float], ...]  # of the path grid, closed while it is shut
    switches: tuple[Switch, ...]
    hole: bool = False  # it has to be lowered, and until then there is a drop where it will lie
    # The path grid names its points. Else they are the two ends of the link it stands across, and it may
    # stand open until she has met it shut.
    marked: bool = True
    # How it is turned, for a gate in an open land: `cell` is that land then. Nothing shuts it again.
    facing: float | None = None
    # Where it stands, for a gate that no link of the path grid runs through: only a walk that ends at it
    # tells what lies behind.
    at: tuple[float, float, float] | None = None
    hidden: bool = False  # a wall that a switch moves by its name: shut until somebody uses that (AI-646)
    plates: tuple[tuple[float, float, float], ...] = ()  # what opens it when somebody steps there


class Drop(NamedTuple):
    """A switch that lets the floor at its feet fall, with whoever used it."""

    ref: int
    name: str
    cell: int
    pos: tuple[float, float, float]
    floor: tuple[float, float, float]
    approach: None = None  # like a door of the world index, which one comes out of nowhere known
    link: None = None


class Lift(NamedTuple):
    """A plate that carries whoever steps on it between two levels (see lifts.py)."""

    ref: str
    name: str
    cell: int
    low: tuple[float, float, float]
    high: tuple[float, float, float]
    calls: tuple[Switch, ...]


class Levers(NamedTuple):
    cells: dict[int, tuple[Gate, ...]]
    works: dict[str, tuple[Gate, ...]]  # by switch
    drops: dict[str, Drop] = {}  # noqa: RUF012 - nobody writes to it
    lifts: dict[int, tuple[Lift, ...]] = {}  # noqa: RUF012 - by place
    walls: tuple[Gate, ...] = ()  # the gates of open lands, which are in `cells` too, by land
    holes: dict[int, tuple[holes.Hole, ...]] = {}  # noqa: RUF012 - in a floor, by place (see holes.py)


def load(master: Path) -> Levers:
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


def _name(script: str) -> str:
    return next(iter(re.findall(r"^\s*(?:scn|scriptname)\s+(\w+)", script)), "")


def _astride(pos: tuple[float, float, float], points: bytes, links: bytes) -> tuple[Any, ...]:
    """Both ends of the link of the path that this gate stands across, when the path grid names none.

    The gate out of the third chamber of Xedilian has none, though its two sisters do, and rt_life_04 ran
    into it for four minutes (AI-584). The path runs through it all the same."""
    pts = [struct.unpack_from("<3f", points, at) for at in range(0, len(points) - 15, 16)]
    ways: list[list[int]] = []
    at = 0
    for i in range(len(pts)):
        n = min(points[16 * i + 12], (len(links) - at) // 2)
        ways.append([j for j in struct.unpack_from(f"<{n}H", links, at) if j < len(pts)])
        at += 2 * n
    best = None
    for i, near in enumerate(ways):
        for j in near:
            a, b = pts[i], pts[j]
            dx, dy = b[0] - a[0], b[1] - a[1]
            if not (length := dx * dx + dy * dy):
                continue
            t = max(0.0, min(1.0, ((pos[0] - a[0]) * dx + (pos[1] - a[1]) * dy) / length))
            off = math.hypot(pos[0] - a[0] - t * dx, pos[1] - a[1] - t * dy)
            if off <= ASTRIDE and abs(a[2] + t * (b[2] - a[2]) - pos[2]) <= FLOOR and (
                    best is None or off < best[0]):
                best = off, i, j
    return tuple(pts[k] for k in best[1:]) if best else ()


def _parted(pos: tuple[float, float, float], points: bytes) -> tuple[Any, ...]:
    """The nearest two points of the path with this wall between them."""
    pts = [p for at in range(0, len(points) - 15, 16) if math.dist((p := struct.unpack_from(
        "<3f", points, at))[:2], pos[:2]) <= WALL_XY and abs(p[2] - pos[2]) <= FLOOR]
    best = None
    for n, a in enumerate(pts):
        for b in pts[n + 1:]:
            dx, dy, far = b[0] - a[0], b[1] - a[1], math.dist(a, b)
            if abs(a[2] - b[2]) > WALL_DZ or not (length := dx * dx + dy * dy) or best and far >= best[0]:
                continue
            t = ((pos[0] - a[0]) * dx + (pos[1] - a[1]) * dy) / length
            off = math.hypot(pos[0] - a[0] - t * dx, pos[1] - a[1] - t * dy)
            if 0.1 < t < 0.9 and off <= ASTRIDE:
                best = far, a, b
    return best[1:] if best else ()


def _secret(placed: dict[int, Any], still: dict[int, Any], rooms: dict[int, int], called: dict[str, int],
            grids: dict[int, tuple[bytes, bytes]], name: Callable[[int], str], script: Callable[[int], str],
            doors: set[int]) -> list[Gate]:
    """Walls without a name that a switch in a room moves by calling them. The cellar of Anvil Castle lies
    behind one, with a movable pillar beside it. rt_shara_35 ran against that wall for half a minute."""
    by: dict[int, list[int]] = {}
    for ref in placed:
        calls = re.findall(r"\b(\w+)\s*\.\s*playgroup\s+forward", _block(script(ref), "onactivate"))
        for wall in {called[c] for c in calls if c in called} - {ref} if name(ref) else ():
            if wall in still or wall in placed and not name(wall):
                by.setdefault(wall, []).append(ref)
    out = []
    for wall, switches in sorted(by.items()):
        pos, cell = still.get(wall) or (placed[wall][1], rooms[wall])
        points = _astride(pos, *grids[cell]) or _parted(pos, grids[cell][0]) if cell in grids else ()
        if points or wall in doors:  # behind the one in Bravil's manor there are no paths
            out.append(Gate(P.fmt_id(wall), "Hidden door", cell, points, tuple(
                Switch(P.fmt_id(s), name(s), placed[s][1], rooms[s] if rooms[s] != cell else 0)
                for s in sorted(switches)), marked=False, hidden=True, at=None if points else pos))
    return out


def _shut_at_first(script: str) -> bool:
    return "disablelinkedpathpoints" in _block(script, "onreset")


def _plates(gates: set[int], placed: dict[int, Any], named: Callable[[int], str], script: Callable[[int], str]
            ) -> dict[int, tuple[tuple[float, float, float], ...]]:
    """The pressure plates and zones that open the gates that are shut at first, by gate."""
    out: dict[int, list[tuple[float, float, float]]] = {}
    for ref, (_, pos, parent) in placed.items():
        if named(ref) or ref in gates or not parent or "getparentref" not in (text := script(ref)) or (
                ".activate" not in text):
            continue
        for _ in range(CHAIN):
            if parent not in placed:
                break
            if parent in gates and _shut_at_first(script(parent)):
                out.setdefault(parent, []).append(pos)
            parent = placed[parent][2]
    return {gate: tuple(spots) for gate, spots in out.items()}


def _lifts(placed: dict[int, Any], rooms: dict[int, int], name: Callable[[int], str],
           script: Callable[[int], str]) -> dict[int, tuple[Lift, ...]]:
    """What two trigger zones straight above each other work is a lift."""
    kids: dict[int, list[int]] = {}
    for ref, (_, _, parent) in placed.items():
        if parent in placed and "getparentref" in script(ref) and ".activate" in script(ref):
            kids.setdefault(parent, []).append(ref)
    out: dict[int, list[Lift]] = {}
    for ref, rows in sorted(kids.items()):
        pos = placed[ref][1]
        zones = sorted(placed[kid][1][2] for kid in rows if _block(script(kid), "ontrigger") and math.dist(
            placed[kid][1][:2], pos[:2]) <= ASTRIDE)
        if len(zones) == 2 and zones[1] - zones[0] >= RISES and _block(script(ref), "onactivate"):
            calls = tuple(Switch(P.fmt_id(kid), name(kid), placed[kid][1]) for kid in rows
                          if name(kid) and _block(script(kid), "onactivate"))
            out.setdefault(rooms[ref], []).append(Lift(
                P.fmt_id(ref), name(ref), rooms[ref], pos, (*pos[:2], pos[2] + zones[1] - zones[0]), calls))
    return {cell: tuple(rows) for cell, rows in out.items()}


def _walls(placed: dict[int, Any], outside: dict[int, Any], rooms: dict[int, int], called: dict[str, int],
           name: Callable[[int], str], script: Callable[[int], str]) -> tuple[Gate, ...]:
    """The great gates of the planes of Oblivion. Nothing opens one on the spot: a switch high in a tower sets
    `GatesOpen`, and a trigger zone at the doors of that tower then has the gate, and the one linked to it,
    swing open. rt_shara_13 ran into three of them round one keep (AI-588)."""
    gates = {ref for ref, (_, (x, y, _)) in outside.items() if name(ref) and max(abs(x), abs(y)) < TILTED
             and "opened elsewhere" in script(ref)}
    by: dict[int, set[int]] = {}
    for ref, (_, _, gate) in placed.items():
        works = {called[s] for s in re.findall(r"(\w+)\.gatesopen\s*==\s*1", script(ref)) if s in called}
        for _ in range(CHAIN) if works else ():
            if gate not in placed:
                break
            by.setdefault(gate, set()).update(works)
            gate = placed[gate][2]
    return tuple(Gate(
        P.fmt_id(ref), name(ref), outside[ref][0], (placed[ref][1],), tuple(
            Switch(P.fmt_id(s), name(s), placed[s][1], rooms[s]) for s in sorted(by[ref])),
        marked=True, facing=outside[ref][1][2]) for ref in sorted(gates & by.keys()))


def _block(script: str, name: str) -> str:
    found = re.search(rf"begin\s+{name}\b(.*?)\n\s*end\b", script, re.S)
    return found.group(1) if found else ""


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> Levers:
    buf = memoryview(master.read_bytes())
    scripts: dict[int, str] = {}
    things: dict[int, tuple[str, int]] = {}
    placed: dict[int, tuple[int, tuple[float, float, float], int]] = {}
    rooms: dict[int, int] = {}
    closed: dict[int, tuple[int, tuple[tuple[float, float, float], ...]]] = {}
    grids: dict[int, tuple[bytes, bytes]] = {}
    outside: dict[int, tuple[int, tuple[float, ...]]] = {}  # the land, and how it is turned
    called: dict[str, int] = {}
    pieces: dict[int, tuple[float, float, float, float]] = {}
    open_floors: dict[int, list[holes.Hole]] = {}
    models: dict[int, str] = {}
    still: dict[int, tuple[tuple[float, float, float], int]] = {}  # called by name, without a script
    leaves: set[int] = set()  # what looks like a door

    def walk(off: int, end: int, cell: int, land: int = 0) -> None:
        while off + 20 <= end:
            if buf[off:off + 4] == b"GRUP":
                _, length, label, kind = E._GRP.unpack_from(buf, off)
                label = struct.unpack("<I", label)[0]
                walk(off + 20, off + length, label if kind in (6, 8, 9, 10) else cell,
                     label if kind == 1 else land)
                off += length
                continue
            tag, length, flags, fid = E._REC.unpack_from(buf, off)
            body, off = off + 20, off + 20 + length
            if tag not in (b"SCPT", b"ACTI", b"STAT", b"REFR", b"PGRD"):
                continue
            subs = list(E._subrecords(E._record_data(buf, body, length, flags)))
            row = dict(subs)
            if tag == b"SCPT":
                scripts[fid] = re.sub(r";[^\n]*", "", E._zstr(row.get(b"SCTX", b""))).lower()
            elif tag == b"ACTI":
                models[fid] = E._zstr(row.get(b"MODL", b"")).casefold()
            if tag == b"ACTI" and len(row.get(b"SCRI", b"")) == 4:
                things[fid] = E._zstr(row.get(b"FULL", b"")), struct.unpack("<I", row[b"SCRI"])[0]
            elif tag == b"STAT":
                if piece := holes.shape(E._zstr(row.get(b"MODL", b""))):
                    pieces[fid] = piece
            elif tag == b"REFR" and len(row.get(b"NAME", b"")) == 4 and len(row.get(b"DATA", b"")) >= 12:
                base = struct.unpack("<I", row[b"NAME"])[0]
                if base in pieces and cell and len(row[b"DATA"]) >= 24:
                    size = struct.unpack("<f", row[b"XSCL"])[0] if len(row.get(b"XSCL", b"")) == 4 else 1.0
                    open_floors.setdefault(cell, []).append(
                        holes.placed(pieces[base], struct.unpack_from("<6f", row[b"DATA"]), size))
                if base in models and cell and b"EDID" in row:
                    called[E._zstr(row[b"EDID"]).lower()] = fid
                    if "door" in models[base]:
                        leaves.add(fid)
                    if base not in things:
                        still[fid] = struct.unpack_from("<3f", row[b"DATA"]), cell
                if base in things:  # the forms come before the cells in the file
                    link = row.get(b"XESP", b"")
                    parent = struct.unpack_from("<I", link)[0] if len(link) >= 4 else 0
                    placed[fid] = base, struct.unpack_from("<3f", row[b"DATA"]), parent
                    rooms[fid] = cell
                    if land and len(row[b"DATA"]) >= 24:
                        outside[fid] = land, struct.unpack_from("<3f", row[b"DATA"], 12)
                    if b"EDID" in row:
                        called[E._zstr(row[b"EDID"]).lower()] = fid
            elif tag == b"PGRD":
                raw = row.get(b"PGRP", b"")
                grids[cell] = bytes(raw), bytes(row.get(b"PGRR", b""))
                for name, data in subs:
                    if name == b"PGRL" and len(data) >= 8:
                        ref, *points = struct.unpack(f"<{len(data) // 4}I", data[:len(data) // 4 * 4])
                        closed[ref] = cell, tuple(struct.unpack_from("<3f", raw, 16 * n)
                                                  for n in points if 16 * n + 12 <= len(raw))

    walk(20 + E._REC.unpack_from(buf, 0)[1], len(buf), 0)

    def script(ref: int) -> str:
        return scripts.get(things[placed[ref][0]][1], "")

    gates = {ref for ref in placed if ref in closed and "enablelinkedpathpoints" in script(ref) and (
        things[placed[ref][0]][0] or "disablelinkedpathpoints" in _block(script(ref), "onreset"))}
    kinds, marked = {placed[ref][0] for ref in gates}, frozenset(gates)
    doors = {ref for ref, (base, _, _) in placed.items() if ref not in gates and things[base][0] and (
        base in kinds or "enablelinkedpathpoints" in script(ref))}
    # Of 62 nameless Ayleid walls the path grid names the points of 30. The path runs through the others too:
    # rt_life_23 stood before the one that leads out of Morimath, and took it for the way in (AI-656).
    walled = {}
    for ref, (base, pos, _) in placed.items():
        if base in kinds and ref not in gates and ref not in closed and not things[base][0] and (
                rooms[ref] in grids and _shut_at_first(script(ref))) and (
                points := _astride(pos, *grids[rooms[ref]])):
            walled[ref] = closed[ref] = rooms[ref], points
    gates |= walled.keys()
    switches: dict[int, list[Switch]] = {}
    for ref, (base, pos, parent) in placed.items():
        name = things[base][0]
        if not name or ref in gates or ref in doors or (
                "getparentref" not in script(ref) or ".activate" not in script(ref)):
            continue
        for _ in range(CHAIN):  # a switch can work a gate by way of another thing, and one gate the next
            if parent not in placed:
                break
            if parent in gates or parent in doors:
                switches.setdefault(parent, []).append(Switch(P.fmt_id(ref), name, pos))
            parent = placed[parent][2]
    for ref in doors:  # the path grid names no points for these
        base, pos, _ = placed[ref]
        points = _astride(pos, *grids[rooms[ref]]) if rooms[ref] in grids else ()
        if points and base in kinds or ref in switches:
            closed[ref] = rooms[ref], points
            gates.add(ref)
    drops = {P.fmt_id(ref): Drop(ref, things[base][0], rooms[ref], pos, placed[parent][1])
             for ref, (base, pos, parent) in placed.items()
             if things[base][0] and parent in placed and parent not in gates
             and "disablelinkedpathpoints" in _block(script(parent), "onactivate")
             and "trapfloor" in _name(script(parent))
             and math.dist(pos, placed[parent][1]) <= FEET}
    plates = _plates(gates, placed, lambda ref: things[placed[ref][0]][0], script)
    cells: dict[int, list[Gate]] = {}
    works: dict[str, list[Gate]] = {}
    for ref in sorted(gates):
        cell, points = closed[ref]
        name = things[placed[ref][0]][0] or "Hidden door"
        gate = Gate(P.fmt_id(ref), name, cell, points, tuple(switches.get(ref, ())),
                    bool(points and re.search(r"\blowered\b", script(ref))), ref in marked,
                    at=None if points else placed[ref][1], hidden=ref in walled, plates=plates.get(ref, ()))
        cells.setdefault(cell, []).append(gate)
        for switch in gate.switches:
            works.setdefault(switch.ref, []).append(gate)
    walls = _walls(placed, outside, rooms, called, lambda ref: things[placed[ref][0]][0], script)
    secret = _secret(placed, still, rooms, called, grids, lambda ref: things[placed[ref][0]][0], script,
                     leaves)
    for gate in (*walls, *(gate for gate in secret if P.parse_hex_id(gate.ref) not in gates)):
        cells.setdefault(gate.cell, []).append(gate)
        for switch in gate.switches:
            works.setdefault(switch.ref, []).append(gate)
    return Levers({cell: tuple(rows) for cell, rows in cells.items()},
                  {ref: tuple(rows) for ref, rows in works.items()}, drops,
                  _lifts(placed, rooms, lambda ref: things[placed[ref][0]][0], script), walls,
                  {cell: tuple(rows) for cell, rows in open_floors.items()})


# --- What she knows of the gates here ---

def _known(session: Any) -> dict[str, dict[str, Any]]:
    """Gates she found shut or opened, with the hour. Kept with the storage state, like places searched."""
    state = getattr(session, "_stash", None)
    home = state if isinstance(state, dict) else session.__dict__
    return home.setdefault("gates", {})


def _note(session: Any, ref: str, is_open: bool) -> None:
    from vibqa.play import loot

    now = (getattr(session, "cur", None) or {}).get("world_frame")
    row = {"open": is_open, "at": loot._hours(session), "frame": now, "quests": _quests(session)}
    before = _known(session).get(ref) or {}
    if not is_open and before.get("open") is False and before.get("quests") == row["quests"]:
        row["again"] = min(HOURS, 2 * before.get("again", AGAIN))
    _known(session)[ref] = row


def _opened(session: Any, gate: Gate, now: bool = True) -> None:
    _note(session, gate.ref, now)
    falls = getattr(session, "fall_spots", None)
    if now and gate.hole and isinstance(falls, dict):  # there is a floor now where she fell
        for cell in [c for c in falls if P.parse_hex_id(c) == gate.cell]:
            falls[cell] = [p for p in falls[cell] if min(math.dist(p, q) for q in gate.points) > BRIDGE]


def is_open(session: Any, gate: Gate) -> bool | None:
    """None: not met yet, or too long ago."""
    from vibqa.play import loot

    row = _known(session).get(gate.ref)
    if row is None or (gone := loot._hours(session) - row["at"]) >= HOURS:
        return None
    # A gate without a switch is opened by its quest: it may stand open once that has moved on (AI-573). And
    # she may have been wrong: rt_life_05 got stuck at a wall near one, and ran in a circle for five minutes
    # before a way out that stood open (AI-584).
    if not row["open"] and not gate.switches and (
            row.get("quests") != _quests(session) or gone >= row.get("again", AGAIN)):
        return None
    return row["open"]


def _bars(session: Any, gate: Gate) -> bool:
    """Whether to count on it being shut."""
    state = is_open(session, gate)
    return state is False or state is None and (gate.marked or gate.hole or gate.hidden)


def _quests(session: Any) -> int:
    """A number for what the journal says now."""
    from vibqa.play import quest_log

    return zlib.crc32(repr(sorted(quest_log.current(session).items())).encode())


def here(session: Any) -> tuple[Gate, ...]:
    """The gates of this place, or of this whole land."""
    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers):
        return ()
    cell = P.parse_hex_id((getattr(session, "cur", None) or {}).get("cell_id"))
    plane = getattr(getattr(session, "world", None), "plane", None) if levers.walls else None
    return levers.cells.get(cell) or levers.cells.get(plane(cell) if plane else None, ())


def stand_open(session: Any) -> frozenset[str]:
    """The gates of open lands that she has opened."""
    levers = getattr(session, "levers", None)
    return frozenset(gate.ref for gate in levers.walls if is_open(session, gate)) if isinstance(
        levers, Levers) else frozenset()


def _by(session: Any, switch: Switch) -> str:
    """The switch, and where it is when that is another place."""
    name = getattr(getattr(session, "world", None), "_cell_name", None)
    place = name(switch.cell) if name and switch.cell else ""
    return f"{switch.name} {switch.ref}{f' in {place}' if place else ''}"


def observe(session: Any, before: dict[str, Any], text: str) -> None:
    """Someone used a switch: its gate was shut and opens, or the other way round."""
    from vibqa.play import skills

    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers) or f"key_down 0x{P.KEY_DIK['activate']:02X}" not in text:
        return
    for gate in levers.works.get(skills._target_ref(before) or "", ()):
        _opened(session, gate, gate.facing is not None or not is_open(session, gate))


# --- The way through ---

class _Floor:
    """The path grid of this place with the points that shut gates close. A gate that has none of its own gets
    one, in the middle of the link it stands across."""

    def __init__(self, grid: Any, gates: Iterable[Gate]):
        self.grid, self.pts, self.adj = grid, grid.pts, grid.adj
        self.of: dict[int, Gate] = {}
        self.links: dict[int, list[tuple[int, int]]] = {}  # of the grid itself, by closed point
        for gate in gates:
            at = [i for i in map(self._node, gate.points) if i is not None]
            if gate.marked:
                self.of.update(dict.fromkeys(at, gate))
                self.links.update({i: [(i, j) for j in grid.adj[i]] for i in at})
            elif len(at) == 2 and at[1] in self.adj[at[0]]:
                self._cut(*at, gate)

    def _node(self, point: Any) -> int | None:
        near = [(math.dist(self.grid.pts[i], point), i) for _, i in self.grid.near(*point[:2], 5.0)]
        return min(near)[1] if near and min(near)[0] <= 5.0 else None

    def _cut(self, a: int, b: int, gate: Gate) -> None:
        if self.pts is self.grid.pts:
            self.pts, self.adj = list(self.pts), [list(row) for row in self.adj]
        new = len(self.pts)
        self.pts.append(tuple((x + y) / 2 for x, y in zip(self.pts[a], self.pts[b], strict=False)))
        for i, j in ((a, b), (b, a)):
            self.adj[i] = [new if k == j else k for k in self.adj[i]]
        self.adj.append([a, b])
        self.of[new], self.links[new] = gate, [(a, b)]

    def spot(self, pos: Any) -> int | None:
        beyond = self._beyond(pos)
        rows = [(math.dist(self.grid.pts[i], pos), i) for _, i in self.grid.near(
                    *pos[:2], SPOT + NEAR if beyond else SPOT)
                if i not in self.of and i not in beyond and abs(self.grid.pts[i][2] - pos[2]) <= FLOOR]
        return min(rows)[1] if rows else None

    def _beyond(self, pos: Any) -> set[int]:
        """The points behind a gate that she stands at. Beside the iron gate in Miscarcand the nearest point
        is one behind it, so rt_life_24 had "walked through", the gate counted as open, and nobody pressed
        its block (AI-659)."""
        out: set[int] = set()
        for c in self.of:
            at = self.pts[c]
            if math.dist(at[:2], pos[:2]) > NEAR or abs(at[2] - pos[2]) > FLOOR:
                continue
            sides: list[dict[int, int]] = []
            for j in self.adj[c]:
                if not any(j in side for side in sides):
                    sides.append(self.reached(j, lambda i, c=c: i != c))
            if len(sides) != 2:  # there is another way between its two sides, or none at all
                continue
            mid = [[sum(self.pts[j][k] for j in own) / len(own) for k in (0, 1)]
                   for own in ([j for j in self.adj[c] if j in side] for side in sides)]
            ahead = sum((mid[1][k] - mid[0][k]) * (pos[k] - at[k]) for k in (0, 1))
            out |= sides[0 if ahead > 0 else 1].keys()
        return out

    def reached(self, start: int, through: Callable[[int], bool]) -> dict[int, int]:
        """Every point one can walk to from `start`, with the one before it."""
        came, queue = {start: -1}, [start]
        for i in queue:
            for j in self.adj[i]:
                if j not in came and through(j):
                    came[j] = i
                    queue.append(j)
        return came

    def ways(self, start: int, through: Callable[[int], bool]) -> tuple[dict[int, float], dict[int, int]]:
        """How far it is to every point one can walk to, and the point before it."""
        far, came, heap = {start: 0.0}, {start: -1}, [(0.0, start)]
        while heap:
            gone, i = heapq.heappop(heap)
            if gone > far[i]:
                continue
            for j in self.adj[i]:
                there = gone + math.dist(self.pts[i], self.pts[j])
                if there < far.get(j, math.inf) and through(j):
                    far[j], came[j] = there, i
                    heapq.heappush(heap, (there, j))
        return far, came


def _floor(session: Any, bare: bool = False) -> _Floor | None:
    """`bare`: also when no gate stands on a path here."""
    from vibqa.play import skills

    gates, obs = here(session), session.cur
    grid = skills.nav_for(session, obs) if gates and obs.get("pos") else None
    if grid is None or getattr(grid, "z_tol", None) is None or not hasattr(grid, "near"):
        return None
    floor = _Floor(grid, gates)
    return floor if floor.of or bare else None


def across(session: Any, goal: Any, bars: Callable[[Gate], bool] = lambda gate: True) -> Gate | None:
    """The first gate on the way to `goal`, when every way there leads through one that may be shut. `bars`
    tells which of them count."""
    floor = _floor(session) if goal else None
    if floor is None:
        return None
    start, end = floor.spot(session.cur["pos"]), floor.spot(goal)
    if start is None or end is None:
        return None
    on = {i: gate for i, gate in floor.of.items() if bars(gate)}
    if end in floor.reached(start, lambda i: i not in on):
        return None
    came = floor.reached(start, lambda i: True)
    if end not in came:
        return None
    way = [end]
    while came[way[-1]] != -1:
        way.append(came[way[-1]])
    return next(on[i] for i in reversed(way) if i in on)


def shut_off(session: Any, goal: Any) -> None:
    """Routes go round a shut gate from the start, where there is a way round. In Bleak Flats Cave the short
    way leads through a rock wall. rt_shara_06 walked up to it three times and turned round, though its place
    and its lever are in the game's data (AI-546). It is a price and no ban, like a trap or a barred link.
    A gate that every way to `goal` leads through has none. There is nothing to choose, and any price is saved
    by walking off the path: rt_life_05 was sent straight through a wall beside the way out (AI-584)."""
    floor = _floor(session)
    risk = getattr(floor.grid, "risk", None) if floor else None
    if risk is None:
        return
    prices = {}
    needed = {gate for gate in here(session) if across(session, goal, lambda other, it=gate: other is it)}
    for i, gate in floor.of.items():
        price = CLOSED if _bars(session, gate) and gate not in needed else 0.0
        for a, b in floor.links[i]:
            for link in ((a, b), (b, a)):
                prices[link] = max(price, prices.get(link, 0.0))
    for link, price in prices.items():
        if price:
            risk[link] = max(price, risk.get(link, 0.0))
        elif risk.get(link) == CLOSED:
            del risk[link]


def shorter(session: Any, goal: Any) -> Gate | None:
    """A shut gate whose lever is at hand and that saves a long way round. The lever of the rock wall in
    Bleak Flats Cave hangs on the far side: 9,000 units to the door instead of 14,000 (AI-546)."""
    floor = _floor(session) if goal and P.is_interior(session.cur) else None
    start = floor.spot(session.cur["pos"]) if floor else None
    end = floor.spot(goal) if floor else None
    if start is None or end is None:
        return None
    opened = {i for i, gate in floor.of.items() if not _bars(session, gate)}
    round_it, _ = floor.ways(start, lambda i: i not in floor.of or i in opened)
    best = None
    for gate in dict.fromkeys(floor.of.values()) if end in round_it else ():
        if not _bars(session, gate):
            continue
        for switch in gate.switches:
            at = floor.spot(switch.pos)
            if at not in round_it:
                continue
            beyond, _ = floor.ways(at, lambda i, g=gate: i not in floor.of or i in opened or floor.of[i] is g)
            way = round_it[at] + beyond.get(end, math.inf)
            if best is None or way < best[0]:
                best = way, gate
    least, share = SAVES
    return best[1] if best and best[0] <= min(round_it[end] - least, round_it[end] * (1 - share)) else None


def in_reach(session: Any, gate: Gate) -> list[Switch]:
    """The switches of this gate on our side of it, the nearest first."""
    from vibqa.play import navguide

    pos = session.cur.get("pos")
    if not pos or not gate.switches:
        return []
    floor = _floor(session, bare=True)
    start = floor.spot(pos) if floor else None
    free = floor.reached(start, lambda i: i not in floor.of or not _bars(session, floor.of[i])) if (
        start is not None) else {}
    rows = [s for s in gate.switches if free and floor.spot(s.pos) in free
            or not s.cell and navguide.own_way(session, s.pos) is not None]
    return sorted(rows, key=lambda s: math.dist(s.pos, pos))


def met(session: Any, out: dict[str, Any], goal: Any) -> Gate | None:
    """The gate that ended this walk, by where it ended."""
    pos = session.cur.get("pos")
    if out.get("outcome") == "timeout":  # stepping aside took her back: what counts is where she was blocked
        met_at = getattr(getattr(session, "_trip", None), "blocked", ())
    elif out.get("outcome") in ("stuck", "same_blocked_route", "target_given_up"):
        met_at = (pos,)
    else:
        return None
    gate = across(session, goal, lambda gate: any(
        math.dist(p, at) <= NEAR for p in gate.points for at in met_at)) if pos and met_at else None
    gate = gate or _against(session, [at for at in met_at if at])
    if gate is None:
        return None
    _note(session, gate.ref, False)
    return gate


def stops(session: Any) -> Gate | None:
    """The gate she runs against right now, when a switch for it is in reach and has not been tried on this
    walk. rt_life_13 stood before one in Sancre Tor and jumped, stepped aside and planned anew for 29 seconds,
    with the lever 380 units behind her (AI-622)."""
    trip, target = getattr(session, "_trip", None), _looks_at(session)
    if trip is None or not any(
            gate.ref == target and gate.switches and gate.ref not in trip.worked for gate in here(session)):
        return None
    gate = met(session, {"outcome": "stuck"}, trip.where())
    return gate if gate and gate.ref == target and in_reach(session, gate) else None


def _looks_at(session: Any) -> str | None:
    from vibqa.play import skills

    return skills._target_ref(session.cur)


def _against(session: Any, met_at: list[Any]) -> Gate | None:
    """The gate off every path that she stands against. The passage behind the Shrine of Dagon has no points
    of the path grid, and ends at a rock wall whose handle hangs at its start. rt_life_10 ran against that
    wall until the end (AI-603)."""
    target = _looks_at(session)
    return next((gate for gate in here(session) if gate.at and is_open(session, gate) is not True and any(
        math.dist(gate.at, at) <= BLOCKS for at in met_at) and (
            target == gate.ref or in_reach(session, gate))), None)


def passed(session: Any, start: Any) -> None:
    """She has walked here from `start`: a gate that every way between the two leads through is open. Nobody
    told rt_life_03, and her plan called the gate behind her shut (AI-576)."""
    for gate in here(session):
        if not gate.hole and is_open(session, gate) is not True and across(
                session, start, lambda other, it=gate: other is it):
            _note(session, gate.ref, True)


def known_shut(session: Any, goal: Any) -> Gate | None:
    """The gate on the way that has to be opened first. A drawbridge is up until somebody lowers it, and no
    wall tells her so: Shara fell off the edge before one twice, past the handle that lowers it (AI-426)."""
    def shut(gate: Gate) -> bool:
        state = is_open(session, gate)
        return state is False or state is None and (
            (gate.hole or gate.hidden) and bool(gate.switches) or _from_beyond(session, gate))

    return across(session, goal, shut)  # one before it that is open, or not met yet, hid it (AI-573)


def _from_beyond(session: Any, gate: Gate) -> bool:
    """Whether all that opens it lies behind it, and another way leads there: it is the short way out of a
    ruin, and no way in (AI-656). Without another way she goes and looks."""
    if not gate.plates or in_reach(session, gate):
        return False
    floor = _floor(session)
    start = floor.spot(session.cur["pos"]) if floor else None
    if start is None:
        return False
    side = floor.reached(start, lambda i: floor.of.get(i) is not gate)
    if any((spot := floor.spot(plate)) is None or spot in side for plate in gate.plates):
        return False
    known = session.__dict__.setdefault("_ways_round", {})
    if gate.ref not in known:
        known[gate.ref] = _way_round(session, floor, side)
    return known[gate.ref]


def _way_round(session: Any, floor: _Floor, side: Any) -> bool:
    """Whether she can get behind one of the doors that are on the other side."""
    from vibqa.play import floorroute

    world, pos = getattr(session, "world", None), session.cur["pos"]
    cell = P.parse_hex_id(session.cur.get("cell_id"))
    far = {}
    for door in floorroute._doors_by_cell(world).get(cell, ()) if hasattr(world, "_by_ref") else ():
        spot = floor.spot(front) if (front := floorroute._front(door)) else None
        if spot is not None and spot not in side:
            far[P.fmt_id(door.ref)] = world._by_ref[door.link]
    return any(
        floorroute.ways_out(session.nav, world, cell, pos, far) if world._cells[beyond.cell].world is not None
        else floorroute.chain(session.nav, world, cell, pos, beyond.cell, floorroute._front(beyond), shut=far)
        for beyond in far.values())


def barred(session: Any, goal: Any) -> Gate | None:
    """The gate that shuts her off from there, when she has found it shut and has no switch for it."""
    gate = known_shut(session, goal)
    return gate if gate and not in_reach(session, gate) else None


def between(session: Any, foe: Any, still: bool = False) -> tuple[bool, dict[str, Any]]:
    """(whether the only way to this enemy leads through a gate that may be shut, what to say when it is).
    `still`: she runs at it and does not get on.

    rt_life_10 stood before a gate for 55 seconds, waiting for a guard behind it to come round, with the lever
    a few steps away (AI-601)."""
    if across(session, foe, lambda gate: is_open(session, gate) is not True) is None:
        return False, {}
    gate = known_shut(session, foe) or (met(session, {"outcome": "stuck"}, foe) if still else None)
    if gate is None:
        return True, {}
    text = f"The {gate.name} between you is shut. "
    switch = next(iter(in_reach(session, gate)), None)
    return True, {"blocked_by": gate.ref, "hint": text + (
        f"{switch.name} {switch.ref} opens it: go_to that ref and activate it, or leave this one alone."
        if switch else "No lever for it is known on this side. Leave this one alone and go on.")}


def drops(session: Any) -> dict[str, Drop]:
    levers = getattr(session, "levers", None)
    return levers.drops if isinstance(levers, Levers) else {}


def doors_off(session: Any) -> set[str]:
    """The doors of this place behind such a gate. The way to the second nexus of Xedilian began with a pad
    behind a gate that only the end of the quest opens. rt_life_01 went back to it twelve times (AI-573)."""
    from vibqa.play import floorroute

    if not any(gate.plates or is_open(session, gate) is False for gate in here(session)) or (
            not hasattr(world := getattr(session, "world", None), "_by_ref")):
        return set()
    cell = P.parse_hex_id(session.cur.get("cell_id"))
    return {P.fmt_id(door.ref) for door in floorroute._doors_by_cell(world).get(cell, ())
            if (front := floorroute._front(door)) and barred(session, front)}


def settle(session: Any, goal: Any) -> None:
    """Let a drawbridge on the way come down. shara_after_046 used the handle herself, set out 3 seconds
    later and walked off the edge while the bridge was still coming."""
    gate = across(session, goal)
    row = _known(session).get(gate.ref) if gate and gate.hole else None
    now, then = session.cur.get("world_frame"), (row or {}).get("frame")
    if not row or not row["open"] or not isinstance(now, int) or not isinstance(then, int):
        return
    left = LOWER * P.SHIM_FPS // 1000 - (now - then)
    while now >= then and left > 0 and session.cur.get("mode") == 1:
        some = min(left, SWING * P.SHIM_FPS // 1000)
        session.step(P.TurnFile(session.seq, some, False), "lever")
        left -= some


def pull(session: Any, gate: Gate) -> dict[str, Any]:
    """Open this gate from here, or say what would."""
    from vibqa.play import navguide, skills

    steps = frames = 0
    near = None  # a switch on our side that this walk did not get to
    for switch in in_reach(session, gate):
        for _ in range(3):  # a trap on the way ends a walk once
            walk = navguide.back(session, switch.pos)
            if walk.get("outcome") not in navguide.CUT:
                steps, frames = steps + walk["steps"], frames + walk["frames"]
                walk = skills._go_to(session, switch.ref)
            steps, frames = steps + int(walk.get("steps") or 0), frames + int(walk.get("frames") or 0)
            if walk.get("outcome") not in ("hazard_near", "timeout"):
                break
        if session.cur.get("mode") != 1 or walk.get("outcome") in ("hostile_near", "hp_drop", "cell_changed"):
            return {**walk, "steps": steps, "frames": frames}
        if skills._target_ref(session.cur) != switch.ref or session.cur.get("crime_warning"):
            near = near or switch
            continue
        _note(session, gate.ref, False)
        rest = {"type": "wait", "ms": SWING}
        for action in ({"type": "activate"}, *[rest] * (LOWER // SWING if gate.hole else 1)):
            obs = session.step(P.compile_action(action, session.seq), "lever")
            steps, frames = steps + 1, frames + int(obs.get("frames_run") or 0)
        _opened(session, gate)
        session.failed_walk = None
        if gate.at:
            walk = navguide.back(session, gate.at)
            steps, frames = steps + walk["steps"], frames + walk["frames"]
        return {"outcome": OVER, "steps": steps, "frames": frames, "used": f"{switch.name} {switch.ref}"}
    return {"outcome": SHUT, "steps": steps, "frames": frames, "blocked_by": gate.ref,
            "hint": _shut(gate, near)}


def _shut(gate: Gate, near: Switch | None = None) -> str:
    text = f"The {gate.name} is shut across the only way there. "
    if near:
        return text + (f"{near.name} {near.ref} opens it, on this side, but the walk to it ended early: "
                       "go_to that ref and activate it.")
    if gate.switches:
        name = f"{gate.switches[0].name} {gate.switches[0].ref}"
        return text + (f"{name} opens it, and that is on the other side or out of reach. Another door of "
                       "this place may lead round to it: survey doors. Else leave it.")
    return text + "No lever for it is known here. Look for another way round, or leave it."


def row_note(session: Any, ref: str) -> dict[str, Any]:
    """What a switch or a gate in sight is for."""
    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers):
        return {}
    if ref in levers.drops:
        return {"opens": DROPS}
    if gates := levers.works.get(ref):
        return {"opens": gates[0].name, **({"used": True} if is_open(session, gates[0]) else {})}
    gate = next((g for g in here(session) if g.ref == ref), None)
    if gate is None or is_open(session, gate):
        return {"stands_open": True} if gate else {}
    if not gate.switches and not _bars(session, gate):
        return {}
    return {"opened_by": _by(session, gate.switches[0])} if gate.switches else {
        "no_switch": True}


def at_gate(session: Any, ref: str) -> str | None:
    """What there is to do at this gate, or None when it is none. An open one has sunk into the floor, and the
    crosshair never finds it. rt_life_03 stood over one, looked down a dozen times, walked through, turned
    round and looked down once more from the other side (AI-576)."""
    gate = next((g for g in here(session) if g.ref == ref), None)
    if gate is None:
        return None
    if is_open(session, gate):
        return f"The {gate.name} stands open. There is nothing to use here: go on to what lies behind it."
    by = f"{_by(session, gate.switches[0])} opens it" if gate.switches else (
        "no switch for it is known")
    return f"A gate is not opened by hand: {by}. If the way is free, go on to what lies behind it."


def needless(session: Any, ref: str | None) -> bool:
    """Whether all that this switch opens stands open: used once more it shuts it."""
    levers = getattr(session, "levers", None)
    gates = levers.works.get(ref) if isinstance(levers, Levers) else None
    return bool(gates) and all(is_open(session, gate) for gate in gates)


def opens(session: Any, ref: str | None) -> bool:
    """Whether this is a switch with something left to open."""
    levers = getattr(session, "levers", None)
    return isinstance(levers, Levers) and ref in levers.works and not needless(session, ref)


def told(session: Any) -> str:
    """The part of this place that a gate still shuts off, and the switch at hand."""
    for gate in here(session):
        if _bars(session, gate) and (rows := in_reach(session, gate)):
            return (f"Part of this place lies behind the {gate.name}. {rows[0].name} {rows[0].ref} opens it: "
                    "go_to that ref and activate it. ")
    return ""
