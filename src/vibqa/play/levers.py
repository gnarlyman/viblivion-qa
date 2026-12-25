"""Gates that a lever, a block or a button opens, from the master file (AI-382).

An iron gate has no lock, and tells whoever tries it only that it is "opened remotely". In Fort Blueblood
life_01_009 ran against one, tried the gate, its lever behind the bars, a step aside and a way back to the
path, and then found the way round: eight decisions.

The game knows it all. A switch activates its parent, the script of a gate says that it opens a path
(`enableLinkedPathPoints`), and the path grid names the points that are closed until then (`PGRL`)."""

from __future__ import annotations

import math
import re
import struct
from collections.abc import Callable, Iterable
from functools import lru_cache
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import esm_names as E
from vibqa.play import protocol as P

NEAR = 450.0  # a walk that ends this close to the shut gate on its way was ended by it
SPOT = 260.0  # from a point of the path grid to something beside it
FLOOR = 170.0  # and in height: a lever hangs on the wall
HOURS = 72.0  # a place is as it was after three days
SWING = 2500  # ms for a gate to open
LOWER = 10000  # ms for a drawbridge: its handle takes 2 seconds, it takes 4.5, and she must not be early
CHAIN = 6
OVER = "opened"
SHUT = "shut_gate"


class Switch(NamedTuple):
    ref: str
    name: str
    pos: tuple[float, float, float]


class Gate(NamedTuple):
    ref: str
    name: str
    cell: int
    points: tuple[tuple[float, float, float], ...]  # of the path grid, closed while it is shut
    switches: tuple[Switch, ...]
    hole: bool = False  # it has to be lowered, and until then there is a drop where it will lie


class Levers(NamedTuple):
    cells: dict[int, tuple[Gate, ...]]
    works: dict[str, tuple[Gate, ...]]  # by switch


def load(master: Path) -> Levers:
    stat = master.stat()
    return _load(master, stat.st_size, stat.st_mtime_ns)


def _block(script: str, name: str) -> str:
    found = re.search(rf"begin\s+{name}\b(.*?)\n\s*end\b", script, re.S)
    return found.group(1) if found else ""


@lru_cache(maxsize=2)
def _load(master: Path, size: int, mtime_ns: int) -> Levers:
    buf = memoryview(master.read_bytes())
    scripts: dict[int, str] = {}
    things: dict[int, tuple[str, int]] = {}
    placed: dict[int, tuple[int, tuple[float, float, float], int]] = {}
    closed: dict[int, tuple[int, tuple[tuple[float, float, float], ...]]] = {}

    def walk(off: int, end: int, cell: int) -> None:
        while off + 20 <= end:
            if buf[off:off + 4] == b"GRUP":
                _, length, label, kind = E._GRP.unpack_from(buf, off)
                walk(off + 20, off + length, struct.unpack("<I", label)[0] if kind in (6, 8, 9, 10) else cell)
                off += length
                continue
            tag, length, flags, fid = E._REC.unpack_from(buf, off)
            body, off = off + 20, off + 20 + length
            if tag not in (b"SCPT", b"ACTI", b"REFR", b"PGRD"):
                continue
            subs = list(E._subrecords(E._record_data(buf, body, length, flags)))
            row = dict(subs)
            if tag == b"SCPT":
                scripts[fid] = re.sub(r";[^\n]*", "", E._zstr(row.get(b"SCTX", b""))).lower()
            elif tag == b"ACTI" and len(row.get(b"SCRI", b"")) == 4:
                things[fid] = E._zstr(row.get(b"FULL", b"")), struct.unpack("<I", row[b"SCRI"])[0]
            elif tag == b"REFR" and len(row.get(b"NAME", b"")) == 4 and len(row.get(b"DATA", b"")) >= 12:
                base = struct.unpack("<I", row[b"NAME"])[0]
                if base in things:  # the forms come before the cells in the file
                    link = row.get(b"XESP", b"")
                    parent = struct.unpack_from("<I", link)[0] if len(link) >= 4 else 0
                    placed[fid] = base, struct.unpack_from("<3f", row[b"DATA"]), parent
            elif tag == b"PGRD":
                raw = row.get(b"PGRP", b"")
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
    switches: dict[int, list[Switch]] = {}
    for ref, (base, pos, parent) in placed.items():
        name = things[base][0]
        if not name or ref in gates or "getparentref" not in script(ref) or ".activate" not in script(ref):
            continue
        for _ in range(CHAIN):  # a switch can work a gate by way of another thing, and one gate the next
            if parent not in placed:
                break
            if parent in gates:
                switches.setdefault(parent, []).append(Switch(P.fmt_id(ref), name, pos))
            parent = placed[parent][2]
    cells: dict[int, list[Gate]] = {}
    works: dict[str, list[Gate]] = {}
    for ref in sorted(gates):
        cell, points = closed[ref]
        name = things[placed[ref][0]][0] or "Hidden door"
        gate = Gate(P.fmt_id(ref), name, cell, points, tuple(switches.get(ref, ())),
                    bool(re.search(r"\blowered\b", script(ref))))
        cells.setdefault(cell, []).append(gate)
        for switch in gate.switches:
            works.setdefault(switch.ref, []).append(gate)
    return Levers({cell: tuple(rows) for cell, rows in cells.items()},
                  {ref: tuple(rows) for ref, rows in works.items()})


# --- What she knows of the gates here ---

def _known(session: Any) -> dict[str, dict[str, Any]]:
    """Gates she found shut or opened, with the hour. Kept with the storage state, like places searched."""
    state = getattr(session, "_stash", None)
    home = state if isinstance(state, dict) else session.__dict__
    return home.setdefault("gates", {})


def _note(session: Any, ref: str, is_open: bool) -> None:
    from vibqa.play import loot

    now = (getattr(session, "cur", None) or {}).get("world_frame")
    _known(session)[ref] = {"open": is_open, "at": loot._hours(session), "frame": now}


def _opened(session: Any, gate: Gate, now: bool = True) -> None:
    _note(session, gate.ref, now)
    falls = getattr(session, "fall_spots", None)
    if now and gate.hole and isinstance(falls, dict):  # there is a floor now where she fell
        for cell in [c for c in falls if P.parse_hex_id(c) == gate.cell]:
            falls[cell] = [p for p in falls[cell] if min(math.dist(p, q) for q in gate.points) > NEAR]


def is_open(session: Any, gate: Gate) -> bool | None:
    """None: not met yet, or too long ago."""
    from vibqa.play import loot

    row = _known(session).get(gate.ref)
    return row["open"] if row and loot._hours(session) - row["at"] < HOURS else None


def here(session: Any) -> tuple[Gate, ...]:
    levers = getattr(session, "levers", None)
    obs = getattr(session, "cur", None) or {}
    return levers.cells.get(P.parse_hex_id(obs.get("cell_id")), ()) if isinstance(levers, Levers) else ()


def observe(session: Any, before: dict[str, Any], text: str) -> None:
    """Someone used a switch: its gate was shut and opens, or the other way round."""
    from vibqa.play import skills

    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers) or f"key_down 0x{P.KEY_DIK['activate']:02X}" not in text:
        return
    for gate in levers.works.get(skills._target_ref(before) or "", ()):
        _opened(session, gate, not is_open(session, gate))


# --- The way through ---

class _Floor:
    """The path grid of this place with the points that shut gates close."""

    def __init__(self, grid: Any, gates: Iterable[Gate]):
        self.grid = grid
        self.of: dict[int, Gate] = {}
        for gate in gates:
            for point in gate.points:
                near = [(math.dist(grid.pts[i], point), i) for _, i in grid.near(*point[:2], 5.0)]
                if near and min(near)[0] <= 5.0:
                    self.of[min(near)[1]] = gate

    def spot(self, pos: Any) -> int | None:
        rows = [(math.dist(self.grid.pts[i], pos), i) for _, i in self.grid.near(*pos[:2], SPOT)
                if i not in self.of and abs(self.grid.pts[i][2] - pos[2]) <= FLOOR]
        return min(rows)[1] if rows else None

    def reached(self, start: int, through: Callable[[int], bool]) -> dict[int, int]:
        """Every point one can walk to from `start`, with the one before it."""
        came, queue = {start: -1}, [start]
        for i in queue:
            for j in self.grid.adj[i]:
                if j not in came and through(j):
                    came[j] = i
                    queue.append(j)
        return came


def _floor(session: Any) -> _Floor | None:
    from vibqa.play import skills

    gates, obs = here(session), session.cur
    grid = skills.nav_for(session, obs) if gates and obs.get("pos") else None
    if grid is None or getattr(grid, "z_tol", None) is None or not hasattr(grid, "near"):
        return None
    floor = _Floor(grid, gates)
    return floor if floor.of else None


def across(session: Any, goal: Any) -> Gate | None:
    """The first gate on the way to `goal`, when every way there leads through one that may be shut."""
    floor = _floor(session) if goal else None
    if floor is None:
        return None
    start, end = floor.spot(session.cur["pos"]), floor.spot(goal)
    if start is None or end is None:
        return None
    if end in floor.reached(start, lambda i: i not in floor.of):
        return None
    came = floor.reached(start, lambda i: True)
    if end not in came:
        return None
    way = [end]
    while came[way[-1]] != -1:
        way.append(came[way[-1]])
    return next(floor.of[i] for i in reversed(way) if i in floor.of)


def in_reach(session: Any, gate: Gate) -> list[Switch]:
    """The switches of this gate on our side of it, the nearest first."""
    floor = _floor(session)
    pos = session.cur.get("pos")
    start = floor.spot(pos) if floor else None
    if floor is None or start is None:
        return []
    free = floor.reached(start, lambda i: i not in floor.of or is_open(session, floor.of[i]) is True)
    rows = [s for s in gate.switches if (at := floor.spot(s.pos)) is not None and at in free]
    return sorted(rows, key=lambda s: math.dist(s.pos, pos))


def met(session: Any, out: dict[str, Any], goal: Any) -> Gate | None:
    """The gate that ended this walk, by where it ended."""
    pos = session.cur.get("pos")
    if out.get("outcome") not in ("stuck", "same_blocked_route", "target_given_up") or not pos:
        return None
    gate = across(session, goal)
    if gate is None or min(math.dist(p, pos) for p in gate.points) > NEAR:
        return None
    _note(session, gate.ref, False)
    return gate


def known_shut(session: Any, goal: Any) -> Gate | None:
    """The gate on the way that has to be opened first. A drawbridge is up until somebody lowers it, and no
    wall tells her so: Shara fell off the edge before one twice, past the handle that lowers it (AI-426)."""
    gate = across(session, goal)
    state = is_open(session, gate) if gate else True
    return gate if state is False or state is None and gate.hole and gate.switches else None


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
    from vibqa.play import skills

    steps = frames = 0
    near = None  # a switch on our side that this walk did not get to
    for switch in in_reach(session, gate):
        for _ in range(3):  # a trap on the way ends a walk once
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
    if gates := levers.works.get(ref):
        return {"opens": gates[0].name, **({"used": True} if is_open(session, gates[0]) else {})}
    gate = next((g for g in here(session) if g.ref == ref), None)
    if gate is None or is_open(session, gate):
        return {}
    return {"opened_by": f"{gate.switches[0].name} {gate.switches[0].ref}"} if gate.switches else {}


def told(session: Any) -> str:
    """The part of this place that a gate still shuts off, and the switch at hand."""
    for gate in here(session):
        if is_open(session, gate) is not True and (rows := in_reach(session, gate)):
            return (f"Part of this place lies behind the {gate.name}. {rows[0].name} {rows[0].ref} opens it: "
                    "go_to that ref and activate it. ")
    return ""
