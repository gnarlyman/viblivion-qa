"""Gates that a lever, a block or a button opens, from the master file (AI-382).

An iron gate has no lock, and tells whoever tries it only that it is "opened remotely". In Fort Blueblood
life_01_009 ran against one, tried the gate, its lever behind the bars, a step aside and a way back to the
path, and then found the way round: eight decisions.

The game knows it all. A switch activates its parent, the script of a gate says that it opens a path
(`enableLinkedPathPoints`), and the path grid names the points that are closed until then (`PGRL`)."""

from __future__ import annotations

import heapq
import itertools
import math
import re
import struct
import zlib
from collections.abc import Callable, Container, Iterable
from functools import lru_cache
from itertools import chain
from pathlib import Path
from typing import Any, NamedTuple

from vibqa.play import dialogue_gates, holes
from vibqa.play import esm_names as E
from vibqa.play import protocol as P
from vibqa.play import zones as Z
from vibqa.play.nav import cages, moved, pathside
from vibqa.play.nav.memory import fall_place
from vibqa.play.navgrid import ARM_UP
from vibqa.play.state.memory import world_memory

NEAR = 250.0  # a walk that ends this close to the shut gate on its way was ended by it
BRIDGE = 450.0  # falls this close to a drawbridge were falls off its edge
SPOT = 260.0  # from a point of the path grid to something beside it
ROPE = 450.0  # and a rope from the ceiling, where its position is. The highest in the game: 410
HOURS = 72.0  # a place is as it was after three days
ALL_USED = "bridges have been extended"  # what a lever says once the other one was used too
AGAIN = 3.0  # hours until a gate without a switch is worth another look, twice as many each time it is shut
SWING = 2500  # ms for a gate to open
USED_UP = ("the plate that opens it works a single time and was used on an earlier visit. Nothing opens it "
           "again, and what lies behind it is lost to you")
MOVES = 0.5  # hours of the game, one minute for her, after which a gate whose plate was stepped on has moved
UNMOVED = ("You stood on the spot that opens the {} and it did not move. Something else has to happen first, "
           "such as the fight before it.")
SLIDES = 45.0  # units that a gate goes up or down by, for its middle to tell
WIDE = 150.0  # the radius of one that swings: its middle goes far enough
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
BARS = 400.0  # units to a gate that she and an enemy fight through
WING, WINDS = 150.0, 60.0  # half as wide as such a gate at most, and how much the path may turn in it
BLOCKS = 150.0  # units to a gate off every path that a walk ran against
UPON = 45.0  # units from the middle of a plate that she walks up to
STEPS = 150.0  # units that one turn takes her at most
FIRES = 60.0  # a plate fires when she is within 64 units of it
PACE = 2.5  # units a frame from one end of a gate to the other: slower, and she may have gone round
DECK = re.compile(r"bridge\w*anim\.nif$")  # the mesh of a bridge that moves
SPAN, DECK_DZ = 2600.0, 1000.0  # from the middle of one to its ends at most


class Switch(NamedTuple):
    ref: str
    name: str
    pos: tuple[float, float, float]
    cell: int = 0  # when it may be somewhere else than its gate
    # What has to be put into it, and its name: a Judgment Nexus of Xedilian takes a Focus Crystal.
    needs: tuple[int, str] | None = None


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
    zones: tuple[Z.Zone | None, ...] = ()  # and the boxes of those that have one (AI-755)
    first: bool = False  # it is shut until something opens it
    locked: bool = False  # a door that she found locked, and can neither pick nor open with a key (AI-677)
    called: bool = False  # and a script of the game may do that, wherever she is
    # Of a bridge that is drawn back at first (AI-732): how many of its switches bring it, and at how many it
    # goes again.
    locks: int = 0
    until: int = 99
    leaf: tuple[float, float, float] | None = None  # where the bars themselves are, among its points
    ordered: bool = False
    radius: float = FIRES
    resets: tuple[tuple[float, float, float], ...] = ()
    stairs: tuple[tuple[float, ...], tuple[float, ...]] | None = None  # moving mesh bounds
    slow: int = 0  # ms until it begins to move
    over: cages.Box | None = None  # a cage, and the room under it (see nav/cages.py)
    span: cages.Box | None = None  # from one end of its leaf to the other, and from its foot to its top
    once: bool = False  # its plates work once and for all, also when the place is new again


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


class Smasher(NamedTuple):
    """A plate that carries whoever steps on it into the spikes above, or below (see smashers.py)."""

    ref: str
    pos: tuple[float, float, float]
    zone: Z.Zone  # where it feels somebody
    sinks: bool = False


class Levers(NamedTuple):
    cells: dict[int, tuple[Gate, ...]]
    works: dict[str, tuple[Gate, ...]]  # by switch
    drops: dict[str, Drop] = {}  # noqa: RUF012 - nobody writes to it
    lifts: dict[int, tuple[Lift, ...]] = {}  # noqa: RUF012 - by place
    walls: tuple[Gate, ...] = ()  # the gates of open lands, which are in `cells` too, by land
    holes: dict[int, tuple[holes.Hole, ...]] = {}  # noqa: RUF012 - in a floor, by place (see holes.py)
    smashers: dict[int, tuple[Smasher, ...]] = {}  # noqa: RUF012 - by place
    requirements: tuple[Switch, ...] = ()  # item-operated gates, for the atlas
    # Of a gate: its script, the variable that keeps how it stands, and its value while the way is free. Of a
    # lever that works gates or bridges from afar: the variable that keeps whether it was used, and 1.
    states: dict[int, tuple[int, int, int]] = {}  # noqa: RUF012
    # Vertical gates whose live NiBound mid Z distinguishes rest (shut) vs open: ref -> (rest_dz, scale).
    poses: dict[int, tuple[float, float]] = {}  # noqa: RUF012
    # Named ACTI base forms whose activation by the player does nothing.
    inert: frozenset[int] = frozenset()
    # Of a gate that is only made to move: what does so, whose variable tells (see nav/moved.py).
    told_by: dict[int, int] = {}  # noqa: RUF012
    cages: dict[int, tuple[Gate, ...]] = {}  # noqa: RUF012 - over things, by place. They bar no way
    # Of a thing that some script opens: the quests that do so, by title. None named: it may be any time.
    opened_by: dict[str, tuple[str, ...]] = {}  # noqa: RUF012
    # Gates that swing, not by hand: where in the world the middle of each is while it is at rest.
    swings: dict[int, tuple[float, float, float]] = {}  # noqa: RUF012
    by_hand: frozenset[str] = frozenset()  # what bars the way and opens to whoever uses it, as a door does


def load(master: Path, plugins: Iterable[str | Path] | None = None) -> Levers:
    files = E.load_order(master, plugins)
    return _load(files, E.signature(files))


def _name(script: str) -> str:
    return next(iter(re.findall(r"^\s*(?:scn|scriptname)\s+(\w+)", script)), "")


def _secret(placed: dict[int, Any], still: dict[int, Any], rooms: dict[int, int], called: dict[str, int],
            grids: dict[int, tuple[bytes, bytes]], name: Callable[[int], str], script: Callable[[int], str],
            doors: set[int]) -> list[Gate]:
    """Walls without a name that a switch in a room moves by calling them, or that their own script opens
    for somebody else. The cellar of Anvil Castle lies behind one, with a movable pillar beside it. An
    assassin comes out of the one in the Sanctum, and every new character has to leave that way."""
    by: dict[int, list[int]] = {}
    for ref in placed:
        calls = re.findall(r"\b(\w+)\s*\.\s*playgroup\s+forward", _block(script(ref), "onactivate"))
        for wall in {called[c] for c in calls if c in called} - {ref} if name(ref) else ():
            if wall in still or wall in placed and not name(wall):
                by.setdefault(wall, []).append(ref)
        if not name(ref) and rooms[ref] in grids and _opens_itself(script(ref)):
            by.setdefault(ref, [])
    for ref, (_, _, parent) in placed.items():
        if parent in by and name(ref) and "getparentref" in script(ref) and ".activate" in script(ref):
            by[parent].append(ref)
    out = []
    for wall, switches in sorted(by.items()):
        pos, cell = still.get(wall) or (placed[wall][1], rooms[wall])
        points = () if cell not in grids else (
            pathside.astride(pos, *grids[cell]) or pathside.parted(pos, grids[cell][0]))
        if points or wall in doors:  # behind the one in Bravil's manor there are no paths
            out.append(Gate(P.fmt_id(wall), "Hidden door", cell, points, tuple(
                Switch(P.fmt_id(s), name(s), placed[s][1], rooms[s] if rooms[s] != cell else 0)
                for s in sorted(set(switches))), marked=False, hidden=True, at=None if points else pos,
                called=not switches))
    return out


def _guarded(block: str) -> Iterable[tuple[str, tuple[str, ...]]]:
    """Commands with their enclosing conditions. A sibling else is not a player activation."""
    guards: list[str] = []
    for raw in block.splitlines():
        line = " ".join(raw.split())
        if line.startswith("if "):
            guards.append(line[3:].strip("() "))
        elif guards and line.startswith(("elseif ", "else if ")):
            guards[-1] = line.split("if ", 1)[1].strip("() ")
        elif guards and (line == "else" or line.startswith("else ")):
            guards[-1] = ""
        elif guards and line == "endif":
            guards.pop()
        elif line:
            yield line, tuple(guards)


def _player_activates(script: str) -> bool:
    """Whether an OnActivate block executes any substantive command when activated by the player."""
    body = _block(script, "onactivate")
    if not body:
        return False
    # Each stack frame: (excluded_for_player, prior_branch_was_player_only)
    stack: list[tuple[bool, bool]] = []
    for raw in body.splitlines():
        line = " ".join(raw.split())
        if not line:
            continue
        if line.startswith("if "):
            cond = line[3:].strip("() ")
            p_excl = bool(re.search(r"\bisactionref\s+player\s*(?:==\s*0|!=\s*1)\b", cond))
            p_only = bool(re.fullmatch(r"isactionref\s+player\s*==\s*1", cond))
            stack.append((p_excl, p_only))
        elif stack and line.startswith(("elseif ", "else if ")):
            cond = line.split("if ", 1)[1].strip("() ")
            _, prev_only = stack.pop()
            now_excl = prev_only or bool(re.search(r"\bisactionref\s+player\s*(?:==\s*0|!=\s*1)\b", cond))
            now_only = prev_only or bool(re.fullmatch(r"isactionref\s+player\s*==\s*1", cond))
            stack.append((now_excl, now_only))
        elif stack and (line == "else" or line.startswith("else ")):
            _, prev_only = stack.pop()
            stack.append((prev_only, prev_only))
        elif stack and line == "endif":
            stack.pop()
        elif not any(excl for excl, _ in stack):
            if re.match(r"^(?:message|messagebox)\b", line) or line == "return":
                continue
            if re.match(r"^set\s+(?:myself|myparent)\s+to\b", line):
                continue
            return True
    return False


def _shut_at_first(script: str) -> bool:
    if "disablelinkedpathpoints" in _block(script, "onreset"):
        return True
    for event in ("onload", "gamemode"):
        for cmd, guards in _guarded(_block(script, event)):
            if cmd == "disablelinkedpathpoints" and (
                    (event == "onload" and not guards) or any(
                        re.fullmatch(r"(?:init|open)\s*==\s*0", cond) for cond in guards)):
                return True
    return False


def _state(script: str) -> tuple[str, int] | None:
    """The variable that keeps how a gate stands, and its value while the way is free: the one that is set to
    one value where the script opens the path, and to the other where it shuts it. One that never shuts again
    is only asked for that other value, each time the place loads: the stair under the Knights of the Nine
    Symbol was open in the save, and shut to batch1_good_184 on every way out of the priory."""
    free, barred = set(), set()
    for line, guards in _guarded(_block(script, "onload")):
        if line == "disablelinkedpathpoints" and len(guards) == 1 and (
                m := re.fullmatch(r"(\w+)\s*==\s*([01])", guards[0])):
            barred.add((m[1], int(m[2])))
    for event in ("onactivate", "gamemode"):
        branches: dict[tuple[str, ...], list[str]] = {}
        for line, guards in _guarded(_block(script, event)):
            branches.setdefault(guards, []).append(line)
        for lines in branches.values():
            found = [re.fullmatch(r"set (\w+) to ([01])", line) for line in lines]
            values = {(m[1], int(m[2])) for m in found if m}
            free |= values if "enablelinkedpathpoints" in lines else set()
            barred |= values if "disablelinkedpathpoints" in lines else set()
    found = sorted((name, value) for name, value in free if (name, 1 - value) in barred)
    return found[0] if len(found) == 1 else None


def _opens_itself(script: str) -> bool:
    """Whether this is a wall that opens once, for good, and keeps that in its variable `open`."""
    if "linkedpathpoints" in script or re.search(r"playgroup\s+backward", script):
        return False
    lines = list(_guarded(_block(script, "onactivate")))
    moved = {guards for line, guards in lines if line.startswith("playgroup forward")}
    return any(line == "set open to 1" and guards in moved for line, guards in lines)


def _asked(names: Iterable[str], scripts: str) -> str | None:
    """The one variable of this lever that other scripts ask for, to know whether it was used."""
    found = {var for name in names for var in re.findall(rf"\b{re.escape(name)}\.(\w+)\s*==\s*1", scripts)}
    return found.pop() if len(found) == 1 else None


def _self_switch(ref: int, name: str, pos: Any, script: str,
                 items: dict[str, tuple[int, str]]) -> Switch | None:
    for cmd, guards in _guarded(_block(script, "onactivate")):
        if cmd != "enablelinkedpathpoints" or not any(
                re.fullmatch(r"isactionref player\s*==\s*1", cond) for cond in guards):
            continue
        wants = [cond for cond in guards if "getitemcount" in cond]
        if not wants:
            return Switch(P.fmt_id(ref), name, pos)
        if len(wants) == 1 and (m := _PUT_IN.fullmatch(wants[0])) and m[1] in items:
            return Switch(P.fmt_id(ref), name, pos, needs=items[m[1]])
    return None


def _takes(script: str) -> tuple[str, str] | None:
    """What a wall that moves aside for good asks the player for, and its variable that keeps that it has. The
    block before the crown in Lindai says nothing of the paths, so they ran through it, and Mograsha got stuck
    at it with the carved stone in the pack."""
    if "linkedpathpoints" in script:
        return None
    lines = list(_guarded(_block(script, "onactivate")))
    for cmd, guards in lines:
        asks = [cond.strip("() ") for guard in guards for cond in guard.split("&&")]
        wants = [m[1] for cond in asks if (m := _PUT_IN.fullmatch(cond))]
        keeps = [m[1] for cond in asks if (m := re.fullmatch(r"(\w+)\s*==\s*0", cond))
                 and (f"set {m[1]} to 1", guards) in lines]
        if cmd.startswith("playgroup forward") and len(wants) == len(keeps) == 1 and any(
                re.fullmatch(r"isactionref player\s*==\s*1", cond) for cond in asks):
            return wants[0], keeps[0]
    return None


def _opens_to_hand(script: str) -> bool:
    """Whether this moves aside for the player who uses it, and asks for nothing first."""
    for cmd, guards in _guarded(_block(script, "onactivate")):
        asks = [re.sub(r"\s*==\s*", " == ", cond.strip("() "))
                for guard in guards for cond in guard.split("&&")]
        if cmd.startswith("playgroup forward") and "isactionref player == 1" in asks and all(
                cond == "isactionref player == 1" or re.fullmatch(r"\w+ == 0", cond) for cond in asks):
            return True
    return False


def _gives_way(data: Path, model: str) -> bool:
    """Whether some of it is in the way only until it moves."""
    from vibqa.play import nif

    rest, rid = (nif.of(data, model, rest=still) for still in (True, False))
    return bool(rest and rid and len(rest.faces) > len(rid.faces))


class _Trigger(NamedTuple):
    refs: tuple[int, ...]
    radius: float
    resets: tuple[int, ...] = ()
    slow: int = 0


def _by_motion(gates: set[int], placed: dict[int, Any], rooms: dict[int, int], called: dict[str, int],
               script: Callable[[int], str]) -> dict[int, dict[int, moved.Mover]]:
    """The gates that something in the same place makes move by their names, and what does. Not those that
    another script moves back: of the four levers of Nornal each works two or three gates, in turns."""
    forth: dict[int, dict[int, moved.Mover]] = {}
    returned: dict[int, set[str]] = {}
    for ref in placed:
        if "playgroup" not in (text := script(ref)) or "." not in text:
            continue
        used, always, entered = (list(_guarded(_block(text, event))) for event in (
            "onactivate", "gamemode", "ontrigger player"))
        for name in moved.back(used, always, entered):
            returned.setdefault(called.get(name, 0), set()).add(text)
        for name, mover in moved.movers(used, always, entered).items():
            if (gate := called.get(name)) in gates and gate != ref and rooms[gate] == rooms[ref]:
                forth.setdefault(gate, {})[ref] = mover
    return {gate: by for gate, by in forth.items()
            if gate not in returned or len(returned[gate] | {script(ref) for ref in by}) == 1}


def _distance_plates(gates: set[int], rooms: dict[int, int], called: dict[str, int],
                     script: Callable[[int], str]) -> dict[int, _Trigger]:
    """Join distance triggers by script reference, counter variable and cell, never by proximity."""
    advances: dict[tuple[int, str], dict[int, list[int]]] = {}
    resets: dict[tuple[int, str], list[int]] = {}
    opens = []
    for ref, cell in rooms.items():
        text = script(ref)
        if "getdistance" not in text:
            continue
        aliases = {}
        for cmd, guards in _guarded(_block(text, "gamemode")):
            if m := re.fullmatch(r"set (\w+) to (\w+)", cmd):
                aliases[m[1]] = m[2]
            distance = next((float(m[1]) for cond in guards if (
                m := re.fullmatch(r"getdistance player\s*<\s*(\d+(?:\.\d+)?)", cond))), None)
            if not distance:
                continue
            if m := re.fullmatch(r"set (\w+)\.(\w+) to (\d+)", cmd):
                main, var, n = called.get(m[1]), m[2], int(m[3])
                if main is None or rooms.get(main) != cell:
                    continue
                if n == 0:
                    resets.setdefault((main, var), []).append(ref)
                elif any(re.fullmatch(rf"{m[1]}\.{var}\s*==\s*{n - 1}", c) for c in guards):
                    advances.setdefault((main, var), {}).setdefault(n, []).append(ref)
            elif m := re.match(r"(\w+)\.activate\b", cmd):
                gate = called.get(aliases.get(m[1], m[1]))
                if gate in gates and rooms[gate] == cell:
                    opens.append((gate, ref, distance, guards))

    out = {}
    for gate, ref, radius, guards in opens:
        checks = [(m[1], int(m[2])) for c in guards if (m := re.fullmatch(r"(\w+)\s*==\s*([1-9]\d*)", c))]
        if not checks:
            out[gate] = _Trigger((ref,), radius)
        elif len(checks) == 1:
            var, n = checks[0]
            steps = advances.get((ref, var), {})
            if len(steps) == n and all(len(steps.get(i, ())) == 1 for i in range(1, n + 1)):
                order = tuple(steps[i][0] for i in range(1, n + 1))
                out[gate] = _Trigger((*order, ref), radius, tuple(resets.get((ref, var), ())))
    return out


_ONCE = re.compile(r"\w+\s*==\s*0")  # a zone that asks its own variable whether it was entered before


def _for_good(text: str) -> bool:
    """Whether a plate by this script works a single time. After three days the place is as it was and its
    gates are shut again, but the plate in Fanacas still knows that it was used: nothing opens them any more.
    Veyra walked to it and back through the falling blades three times."""
    used = [guards for cmd, guards in _guarded(_block(text, "gamemode"))
            if re.search(r"(^|\.)activate\b", cmd)]
    own = {m[1] for guards in used for c in guards if (m := re.fullmatch(r"(\w+)\s*==\s*0", c))}
    return bool(own) and all(
        re.fullmatch(r"\w+\s*==\s*0|getdistance player\s*<\s*[\d.]+", c) for guards in used for c in guards
    ) and any(f"set {name} to 1" in text and f"set {name} to 0" not in text for name in own)


def _by_name(ref: int, rooms: dict[int, int], called: dict[str, int], script: Callable[[int], str]
             ) -> set[int]:
    """What a zone in the same room works by its name as soon as the player steps in, whatever else holds.
    The stairs out of the pit before Umaril rise like that, and Veyra held them for shut for good."""
    calls = {m[1] for cmd, guards in _guarded(_block(script(ref), "ontrigger player"))
             if (m := re.match(r"(\w+)\s*\.\s*activate\b", cmd)) and all(map(_ONCE.fullmatch, guards))}
    return {called[name] for name in calls if name in called and rooms.get(called[name]) == rooms[ref]}


def _plates(gates: set[int], placed: dict[int, Any], rooms: dict[int, int], called: dict[str, int],
            named: Callable[[int], str], script: Callable[[int], str]) -> dict[int, tuple[int, ...]]:
    """The pressure plates and zones that open the gates that are shut at first, by gate."""
    out: dict[int, list[int]] = {}
    for ref, (_, _, parent) in placed.items():
        if not named(ref) and ref not in gates:
            for gate in _by_name(ref, rooms, called, script) & gates:
                if _shut_at_first(script(gate)):
                    out.setdefault(gate, []).append(ref)
        if named(ref) or ref in gates or not parent or "getparentref" not in (text := script(ref)) or (
                ".activate" not in text):
            continue
        for _ in range(CHAIN):
            if parent not in placed:
                break
            if parent in gates and _shut_at_first(script(parent)):
                out.setdefault(parent, []).append(ref)
            parent = placed[parent][2]
    return {gate: tuple(refs) for gate, refs in out.items()}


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
            placed[kid][1][:2], pos[:2]) <= pathside.ASTRIDE)
        if len(zones) == 2 and zones[1] - zones[0] >= RISES and _block(script(ref), "onactivate"):
            calls = tuple(Switch(P.fmt_id(kid), name(kid), placed[kid][1]) for kid in rows
                          if name(kid) and _block(script(kid), "onactivate"))
            out.setdefault(rooms[ref], []).append(Lift(
                P.fmt_id(ref), name(ref), rooms[ref], pos, (*pos[:2], pos[2] + zones[1] - zones[0]), calls))
    return {cell: tuple(rows) for cell, rows in out.items()}


def _smashers(placed: dict[int, Any], rooms: dict[int, int], models: dict[int, str],
              boxes: dict[int, Z.Zone]) -> dict[int, tuple[Smasher, ...]]:
    zones = {parent: boxes[ref] for ref, (_, _, parent) in placed.items() if ref in boxes}
    out: dict[int, list[Smasher]] = {}
    for ref, (base, pos, _) in sorted(placed.items()):
        sinks = Z.lid(model := models.get(base, ""))
        if (sinks or "arfloorsmasher" in model) and rooms[ref] and ref in zones:  # else nothing works it
            out.setdefault(rooms[ref], []).append(Smasher(P.fmt_id(ref), pos, zones[ref], sinks))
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


def _bridges(placed: dict[int, Any], outside: dict[int, Any], called: dict[str, int], rooms: dict[int, int],
             models: dict[int, str], name: Callable[[int], str], script: Callable[[int], str]
             ) -> tuple[Gate, ...]:
    """The bridges between the towers of a plane that are drawn back at first. Each of its two side towers has
    a lever high up. The first one used brings the bridge from tower to tower, and the second one takes that
    away and has a zone at the lower doors bring those to the keep.

    The path data runs over them all. rt_shara_56 had used no lever, walked on where the bridge ended, and
    fell 4,000 units: 337 of her health were 50 (AI-732)."""
    decks = {ref for ref in placed.keys() & outside.keys() if DECK.search(models.get(placed[ref][0], ""))}
    by: dict[int, set[int]] = {}
    zoned: set[int] = set()
    for ref, (_, _, deck) in placed.items():
        text = script(ref)
        if "getparentref" not in text or ".activate" not in text:
            continue
        asks = re.findall(r"(\w+)\.\w+\s*==\s*1", _block(text, "ontrigger"))
        if deck in decks and (works := {called[s] for s in asks if s in called}):
            by.setdefault(deck, set()).update(works)
            zoned.add(deck)
        for _ in range(CHAIN) if name(ref) else ():
            if deck in decks:
                by.setdefault(deck, set()).add(ref)
            if deck not in placed:
                break
            deck = placed[deck][2]
    return tuple(Gate(
        P.fmt_id(ref), "drawn back bridge", outside[ref][0], (placed[ref][1],), tuple(
            Switch(P.fmt_id(s), name(s), placed[s][1], rooms[s]) for s in sorted(by[ref])),
        hole=True, facing=outside[ref][1][2] + math.pi / 2, locks=len(by[ref]) if ref in zoned else 1,
        until=99 if ref in zoned else 2) for ref in sorted(decks & by.keys()))


def _bounds(data: Path, model: str, at: tuple[float, ...], size: float) -> cages.Box | None:
    """The room that this model takes up where it stands, before anything has moved it."""
    from vibqa.play import nif, solid

    mesh = nif.of(data, model, rest=True)
    if mesh is None or not len(mesh.corners):
        return None
    points = mesh.corners @ (solid._turn(*at[3:]).T * size) + at[:3]
    return tuple(points.min(0).tolist()), tuple(points.max(0).tolist())


def _span(data: Path, model: str, at: tuple[float, ...], size: float) -> cages.Box | None:
    """Both ends of the leaf of this gate, while it is shut. None when the model is no leaf."""
    from vibqa.play import nif, solid

    mesh = nif.of(data, model, rest=True)
    if mesh is None or not len(mesh.corners):
        return None
    low, high = mesh.corners.min(0), mesh.corners.max(0)
    wide, thin = (0, 1) if high[0] - low[0] > high[1] - low[1] else (1, 0)
    if high[wide] - low[wide] < 2 * (high[thin] - low[thin]):
        return None
    low[thin] = high[thin] = (low[thin] + high[thin]) / 2
    a, b = ((solid._turn(*at[3:]) @ end * size + at[:3]).tolist() for end in (low, high))
    return tuple(a), tuple(b)


def _cages(refs: set[int], placed: dict[int, Any], rooms: dict[int, int], goods: dict[int, list[Any]],
           name: Callable[[int], str], script: Callable[[int], str],
           bounds: Callable[[int], cages.Box | None]) -> list[tuple[Gate, tuple[str, int]]]:
    """The cages over things, with what raises them, and how each keeps that it is up. What moves in the same
    way and has nothing under it is none: the wards round a Sigil Stone, the great gates of a citadel."""
    kinds = {ref: kept for ref in refs if (text := script(ref)) and (
        kept := cages.raised(_guarded(_block(text, "onactivate")), text))}
    by: dict[int, list[Switch]] = {}
    for ref, (_, pos, parent) in placed.items():
        if ref in kinds or not name(ref) or (
                ".activate" not in (text := script(ref)) or "getparentref" not in text):
            continue
        for _ in range(CHAIN):  # one cage raises the next
            if parent in kinds:
                by.setdefault(parent, []).append(Switch(P.fmt_id(ref), name(ref), pos))
            if parent not in placed:
                break
            parent = placed[parent][2]
    return [(Gate(P.fmt_id(ref), name(ref) or "cage", rooms[ref], (), tuple(switches), marked=False,
                  first=True, over=box), kinds[ref])
            for ref, switches in sorted(by.items()) if rooms[ref] in goods and (box := bounds(ref))
            and any(cages.inside(box, spot) for spot in goods[rooms[ref]])
            and not any(cages.inside(box, switch.pos) for switch in switches)]


def _block(script: str, name: str) -> str:
    found = re.search(rf"begin\s+{name}\b(.*?)\n\s*end\b", script, re.S)
    return found.group(1) if found else ""


# Read first, whichever file has them.
_FORMS = {b"SCPT", b"ACTI", b"DOOR", b"STAT", b"QUST", b"DIAL", b"INFO"}
_PLACES = {b"CELL", b"WRLD", b"PGRD"}
_ITEMS = {b"ALCH", b"AMMO", b"APPA", b"ARMO", b"BOOK", b"CLOT", b"INGR", b"KEYM", b"MISC", b"SGST", b"SLGM",
          b"WEAP"}
_OPENS = re.compile(r"(?:\b(\w+)\s*\.\s*)?\b(?:unlock|activate|setopenstate|disable)\b")
_PUT_IN = re.compile(r"\bplayer\s*\.\s*getitemcount\s+(\w+)\s*(?:>\s*0|>=\s*1|==\s*1)\b")


@lru_cache(maxsize=2)
def _load(files: tuple[Path, ...], signature: str) -> Levers:
    scripts: dict[int, str] = {}
    variables: dict[int, dict[str, int]] = {}
    things: dict[int, tuple[str, int]] = {}
    placed: dict[int, tuple[int, tuple[float, float, float], int]] = {}
    rooms: dict[int, int] = {}
    closed: dict[int, tuple[int, tuple[tuple[float, float, float], ...]]] = {}
    grids: dict[int, tuple[bytes, bytes]] = {}
    outside: dict[int, tuple[int, tuple[float, ...]]] = {}
    poised: dict[int, tuple[tuple[float, ...], float]] = {}  # how each thing stands, and its size
    boxes: dict[int, Z.Zone] = {}  # of the trigger zones
    called: dict[str, int] = {}
    pieces: dict[int, tuple[float, float, float, float]] = {}
    open_floors: dict[int, list[holes.Hole]] = {}
    models: dict[int, str] = {}
    named_actis: dict[int, int] = {}
    upright_scales: dict[int, float] = {}
    still: dict[int, tuple[tuple[float, float, float], int]] = {}  # called by name, without a script
    leaves: set[int] = set()  # what looks like a door
    worked: set[str] = set()  # activated by name in some script
    items: dict[str, tuple[int, str]] = {}  # by the name that scripts use
    opens: dict[str, set[int]] = {}  # what scripts open by name, and the quests they belong to. 0: another
    titles: dict[int, str] = {}  # of the quests
    by_name: dict[str, int] = {}  # everything placed that has a name
    doors_with: dict[int, int] = {}  # the kinds of doors that have a script
    own_way: dict[int, int] = {}  # the doors of such a kind, and that script

    goods: dict[int, list[tuple[float, float, float]]] = {}  # where something lies that she can take

    source = E.IndexRecords(files, _FORMS | _ITEMS | _PLACES)
    for _, flags, fid, _, _, rec in source.select(_ITEMS):
        row = dict(E._subrecords(rec))
        if b"EDID" in row and not flags & E.DELETED:
            items[E._zstr(row[b"EDID"]).lower()] = fid, E._zstr(row.get(b"FULL", b""))
    takeable = {fid for fid, _ in items.values()}
    for tag, flags, fid, land, cell, rec in chain(source.select(_FORMS), source.select(_PLACES)):
        if flags & E.DELETED:
            continue
        cell = cell or 0
        subs = list(E._subrecords(rec))
        row = dict(subs)
        for text in (data for name, data in subs if name == b"SCTX"):
            worked.update(re.findall(r"^[^;\n]*?\b(\w+)\s*\.\s*(?:activate|playgroup\s+forward)\b",
                                     E._zstr(text).lower(), re.M))
            quest = fid if tag == b"QUST" else struct.unpack_from("<I", row[b"QSTI"])[0] if (
                tag == b"INFO" and len(row.get(b"QSTI", b"")) >= 4) else 0
            for name in _OPENS.findall(re.sub(r";[^\n]*", "", E._zstr(text)).lower()):
                opens.setdefault(name, set()).add(quest)
        if tag == b"QUST":
            titles[fid] = E._zstr(row.get(b"FULL", b""))
        elif tag == b"REFR" and b"EDID" in row:
            by_name[E._zstr(row[b"EDID"]).lower()] = fid
        if tag == b"REFR" and len(base := row.get(b"NAME", b"")) == 4 and (
                own := doors_with.get(struct.unpack("<I", base)[0])):
            own_way[fid] = own
        if tag == b"SCPT":
            scripts[fid] = re.sub(r";[^\n]*", "", E._zstr(row.get(b"SCTX", b""))).lower()
            numbers = [struct.unpack_from("<I", data)[0] for name, data in subs if name == b"SLSD"]
            names = [E._zstr(data).lower() for name, data in subs if name == b"SCVR"]
            variables[fid] = dict(zip(names, numbers, strict=False))
        elif tag == b"DOOR":
            if len(row.get(b"SCRI", b"")) == 4:
                doors_with[fid] = struct.unpack("<I", row[b"SCRI"])[0]
        elif tag == b"ACTI":
            models[fid] = E._zstr(row.get(b"MODL", b"")).casefold()
            full_name = E._zstr(row.get(b"FULL", b""))
            scr_raw = row.get(b"SCRI", b"")
            scr_id = struct.unpack("<I", scr_raw)[0] if len(scr_raw) == 4 else 0
            if full_name:
                named_actis[fid] = scr_id
            if scr_id:
                things[fid] = full_name, scr_id
        elif tag == b"STAT":
            if piece := holes.shape(E._zstr(row.get(b"MODL", b""))):
                pieces[fid] = piece
        elif tag == b"REFR" and len(row.get(b"NAME", b"")) == 4 and len(row.get(b"DATA", b"")) >= 12:
            base = struct.unpack("<I", row[b"NAME"])[0]
            if base in takeable and cell:
                goods.setdefault(cell, []).append(struct.unpack_from("<3f", row[b"DATA"]))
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
            if base in things:
                link = row.get(b"XESP", b"")
                parent = struct.unpack_from("<I", link)[0] if len(link) >= 4 else 0
                placed[fid] = base, struct.unpack_from("<3f", row[b"DATA"]), parent
                rooms[fid] = cell
                if len(row[b"DATA"]) >= 24:
                    grown, at = row.get(b"XSCL", b""), struct.unpack_from("<6f", row[b"DATA"])
                    size = struct.unpack("<f", grown)[0] if len(grown) == 4 else 1.0
                    if abs(at[3]) < 0.05 and abs(at[4]) < 0.05:
                        upright_scales[fid] = size
                    poised[fid] = at, size
                    if box := Z.zone(models.get(base, ""), at[:3], size, at[5]):
                        boxes[fid] = box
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

    def script(ref: int) -> str:
        return scripts.get(things[placed[ref][0]][1], "")

    gates = {ref for ref in placed if ref in closed and "enablelinkedpathpoints" in script(ref) and (
        things[placed[ref][0]][0] or _shut_at_first(script(ref)))}
    kinds, marked = {placed[ref][0] for ref in gates}, frozenset(gates)
    doors = {ref for ref, (base, _, _) in placed.items() if ref not in gates and things[base][0] and (
        base in kinds or "enablelinkedpathpoints" in script(ref))}
    takes = {ref: asked for ref, (base, pos, _) in placed.items()
             if things[base][0] and ref not in gates and ref not in doors and (asked := _takes(script(ref)))
             and asked[0] in items and rooms[ref] in grids and pathside.astride(pos, *grids[rooms[ref]])
             and _gives_way(files[0].parent, models[base])}
    doors |= takes.keys()
    # Of 62 nameless Ayleid walls the path grid names the points of 30. The path runs through the others too:
    # rt_life_23 stood before the one that leads out of Morimath, and took it for the way in (AI-656).
    # No path runs through six others that a button or a plate opens. Behind one in Vitharn Keep lies a dagger
    # that a quest asks for, and batch1_neutral_162 got stuck at that wall five times.
    walled = {}
    works_one = {parent for ref, (base, _, parent) in placed.items() if things[base][0] and (
        "getparentref" in script(ref) and ".activate" in script(ref))}
    for ref, (base, pos, _) in placed.items():
        if base in kinds and ref not in gates and ref not in closed and not things[base][0] and (
                rooms[ref] in grids and _shut_at_first(script(ref))) and (
                (points := pathside.astride(pos, *grids[rooms[ref]])) or ref in works_one):
            points = points or pathside.only_way(pos, *grids[rooms[ref]])
            walled[ref] = closed[ref] = rooms[ref], points
    gates |= walled.keys()
    switches: dict[int, list[Switch]] = {}
    for ref, (base, pos, parent) in placed.items():
        name = things[base][0]
        if not name or ref in gates or ref in doors or (
                "getparentref" not in script(ref) or ".activate" not in script(ref)):
            continue
        put_in = {items.get(item) for item in _PUT_IN.findall(_block(script(ref), "onactivate"))}
        needs = put_in.pop() if len(put_in) == 1 else None
        for _ in range(CHAIN):  # a switch can work a gate by way of another thing, and one gate the next
            if parent not in placed:
                break
            if parent in gates or parent in doors:
                switches.setdefault(parent, []).append(Switch(P.fmt_id(ref), name, pos, needs=needs))
            parent = placed[parent][2]
    plates = _plates(gates | doors, placed, rooms, called, lambda ref: things[placed[ref][0]][0], script)
    triggers = _distance_plates(gates | doors, rooms, called, script)
    motion = _by_motion(gates | doors, placed, rooms, called, script)
    for gate, ref, mover in ((gate, ref, mover) for gate, by in motion.items() for ref, mover in by.items()):
        name = things[placed[ref][0]][0]
        if mover.how == moved.USED and name:
            switches.setdefault(gate, []).append(Switch(P.fmt_id(ref), name, placed[ref][1]))
        elif mover.how == moved.TROD:
            triggers.setdefault(gate, _Trigger((ref,), mover.radius, slow=mover.delay_ms))
        elif mover.how == moved.ENTERED:
            plates[gate] = (*plates.get(gate, ()), ref)
    bounds = {}
    requirements = []
    for ref in sorted((gates | doors) - switches.keys() - triggers.keys() - plates.keys()):
        base, pos, _ = placed[ref]
        if own := Switch(P.fmt_id(ref), things[base][0], pos, needs=items[takes[ref][0]]) if (
                ref in takes) else _self_switch(ref, things[base][0], pos, script(ref), items):
            if "stair" in models[base] and ref in poised and ref not in closed and (
                    box := _bounds(files[0].parent, models[base], *poised[ref])):
                bounds[ref] = box
                own = own._replace(pos=(*pos[:2], box[1][2]))
            if own.needs:
                requirements.append(own)
            switches[ref] = [own]
    for ref in doors:  # the path grid names no points for these
        base, pos, _ = placed[ref]
        points = pathside.astride(pos, *grids[rooms[ref]]) if rooms[ref] in grids else ()
        shut_gate = _shut_at_first(script(ref)) and (base in kinds or "enablelinkedpathpoints" in script(ref))
        if (points and (base in kinds or shut_gate)) or shut_gate or (
                ref in switches or ref in triggers or ref in plates):
            closed[ref] = rooms[ref], points
            gates.add(ref)
    drops = {P.fmt_id(ref): Drop(ref, things[base][0], rooms[ref], pos, placed[parent][1])
             for ref, (base, pos, parent) in placed.items()
             if things[base][0] and parent in placed and parent not in gates
             and "disablelinkedpathpoints" in _block(script(parent), "onactivate")
             and "trapfloor" in _name(script(parent))
             and math.dist(pos, placed[parent][1]) <= FEET}
    quests = set()  # gates that a script opens, by themselves or by way of what works them
    for ref in {called[name] for name in worked if name in called}:
        for _ in range(CHAIN):
            quests.add(ref)
            if ref not in placed or not (ref := placed[ref][2]):
                break
    cells: dict[int, list[Gate]] = {}
    works: dict[str, list[Gate]] = {}
    for ref in sorted(gates):
        cell, points = closed[ref]
        name = things[placed[ref][0]][0] or "Hidden door"
        trigger = triggers.get(ref)
        pads = trigger.refs if trigger else plates.get(ref, ())
        gate = Gate(P.fmt_id(ref), name, cell, points, tuple(switches.get(ref, ())),
                    bool(points and re.search(r"\blowered\b", script(ref))), ref in marked,
                    at=None if points else placed[ref][1], hidden=ref in walled,
                    plates=tuple(placed[plate][1] for plate in pads),
                    zones=tuple(map(boxes.get, pads)),
                    ordered=bool(trigger and len(pads) > 1), radius=trigger.radius if trigger else FIRES,
                    resets=tuple(placed[p][1] for p in trigger.resets) if trigger else (),
                    stairs=bounds.get(ref), first=ref in takes or _shut_at_first(script(ref)),
                    called=ref in quests,
                    leaf=placed[ref][1], slow=max(
                        (mover.delay_ms for mover in motion.get(ref, {}).values()), default=0),
                    span=_span(files[0].parent, models[placed[ref][0]], *poised[ref])
                    if points and ref in poised and placed[ref][0] in models else None,
                    once=bool(pads) and all(_for_good(script(plate)) for plate in pads))
        cells.setdefault(cell, []).append(gate)
        for switch in gate.switches:
            works.setdefault(switch.ref, []).append(gate)
    states = {}
    for ref in gates:
        form = things[placed[ref][0]][1]
        state = (takes[ref][1], 1) if ref in takes else _state(script(ref))
        if state and state[0] in variables[form]:
            states[ref] = form, variables[form][state[0]], state[1]
    told_by = {}
    for gate, by in motion.items():
        states.pop(gate, None)  # its own variable never hears of it
        ref, mover = next(iter(by.items()))
        form = things[placed[ref][0]][1]
        if len(by) == 1 and mover.told_by in variables.get(form, {}):
            states[ref], told_by[gate] = (form, variables[form][mover.told_by], 1), ref
    walls = _walls(placed, outside, rooms, called, lambda ref: things[placed[ref][0]][0], script)
    walls += _bridges(placed, outside, called, rooms, models, lambda ref: things[placed[ref][0]][0], script)
    every = "\n".join(scripts.values())
    for ref in {P.parse_hex_id(switch.ref) for gate in walls for switch in gate.switches}:
        form = things[placed[ref][0]][1]
        names = [name for name, one in called.items() if one == ref]
        if (var := _asked(names, every)) in variables.get(form, {}):
            states[ref] = form, variables[form][var], 1
    secret = _secret(placed, still, rooms, called, grids, lambda ref: things[placed[ref][0]][0], script,
                     leaves)
    for ref in {P.parse_hex_id(gate.ref) for gate in secret} & placed.keys() - states.keys():
        if _opens_itself(script(ref)):
            states[ref] = things[placed[ref][0]][1], variables[things[placed[ref][0]][1]]["open"], 1
    for gate in (*walls, *(gate for gate in secret if P.parse_hex_id(gate.ref) not in gates)):
        cells.setdefault(gate.cell, []).append(gate)
        for switch in gate.switches:
            works.setdefault(switch.ref, []).append(gate)
    over = _cages({ref for ref in placed.keys() & poised.keys() if ref not in gates}, placed, rooms, goods,
                  lambda ref: things[placed[ref][0]][0], script,
                  lambda ref: _bounds(files[0].parent, models[placed[ref][0]], *poised[ref]))
    for gate, (var, up) in over:
        form = things[placed[ref := P.parse_hex_id(gate.ref)][0]][1]
        if var in variables[form]:
            states[ref] = form, variables[form][var], up
        for switch in gate.switches:
            works.setdefault(switch.ref, []).append(gate)
    lifts_map = _lifts(placed, rooms, lambda ref: things[placed[ref][0]][0], script)
    poses: dict[int, tuple[float, float]] = {}
    swings: dict[int, tuple[float, float, float]] = {}
    if gates:
        from vibqa.play import nif

        decks = {P.parse_hex_id(lift.ref) for rows in lifts_map.values() for lift in rows}
        for ref in gates | decks:
            if (scale := upright_scales.get(ref)) is None or not (
                    rest := nif.rest_bound(files[0].parent, models.get(placed[ref][0], ""))):
                continue
            (x, y, z), radius, slides = rest
            if slides >= SLIDES:
                poses[ref] = (z * scale, scale)
            elif ref in gates and radius * scale >= WIDE and P.fmt_id(ref) not in works:
                at = poised[ref][0]
                c, s = math.cos(at[5]) * scale, math.sin(at[5]) * scale
                swings[ref] = (at[0] + x * c + y * s, at[1] - x * s + y * c, at[2] + z * scale)
    active_bases = (
        {placed[r][0] for s in works if (r := P.parse_hex_id(s)) in placed}
        | {placed[d.ref][0] for d in drops.values() if d.ref in placed}
        | {placed[r][0] for ls in lifts_map.values() for lf in ls for c in lf.calls
           if (r := P.parse_hex_id(c.ref)) in placed}
    )
    inert = frozenset(
        base for base, scr_id in named_actis.items()
        if base not in active_bases and (scr_id == 0 or not _player_activates(scripts.get(scr_id, "")))
    )
    by_hand = frozenset(
        P.fmt_id(ref) for ref, (base, _, parent) in placed.items()
        if not parent and base in named_actis and base in models and P.fmt_id(ref) not in works
        and _opens_to_hand(script(ref)) and _gives_way(files[0].parent, models[base]))
    opened_by = {
        P.fmt_id(by_name[name]): tuple(sorted(map(titles.get, by))) if all(map(titles.get, by)) else ()
        for name, by in opens.items() if name in by_name}
    opened_by |= {P.fmt_id(ref): () for ref, own in own_way.items()
                  if any(not name for name in _OPENS.findall(scripts.get(own, "")))}
    return Levers({cell: tuple(rows) for cell, rows in cells.items()},
                  {ref: tuple(rows) for ref, rows in works.items()}, drops,
                  lifts_map, walls,
                  {cell: tuple(rows) for cell, rows in open_floors.items()},
                  _smashers(placed, rooms, models, boxes), tuple(requirements), states, poses, inert, told_by,
                  {cell: tuple(gate for gate, _ in over if gate.cell == cell) for cell in {
                      gate.cell for gate, _ in over}}, opened_by, swings, by_hand)


# --- What she knows of the gates here ---

def _known(session: Any) -> dict[str, dict[str, Any]]:
    """Gates she found shut or opened, with the hour. Kept with the storage state, like places searched."""
    state = getattr(session, "_stash", None)
    if not isinstance(state, dict):
        return world_memory(session).gates
    return state.setdefault("gates", {})


def _note(session: Any, ref: str, is_open: bool) -> None:
    from vibqa.play import loot

    now = (getattr(session, "cur", None) or {}).get("world_frame")
    before = _known(session).get(ref) or {}
    by = opened_by(session, ref) or () if "lock" in before or "passage" in before else ()
    row = {"open": is_open, "at": loot._hours(session), "frame": now, "quests": _quests(session, by)}
    if not is_open and before.get("open") is False and before.get("quests") == row["quests"]:
        row["again"] = min(HOURS, 2 * before.get("again", AGAIN))
    row.update({k: before[k] for k in ("lock", "pos", "cell", "name", "passage", "doors") if k in before})
    if before.get("worn") and not is_open:
        row.update(worn=True, behind=before.get("behind", []))
    _known(session)[ref] = row


def _opened(session: Any, gate: Gate, now: bool = True) -> None:
    _note(session, gate.ref, now)
    falls = getattr(session, "fall_spots", None)
    if now and gate.hole and isinstance(falls, dict):  # there is a floor now where she fell
        reach = SPAN if gate.locks else BRIDGE
        there = P.parse_hex_id(fall_place(session, P.fmt_id(gate.cell)))
        for place in [c for c in falls if P.parse_hex_id(c) == there]:
            falls[place] = [p for p in falls[place] if min(math.dist(p, q) for q in gate.points) > reach]


def learn(session: Any) -> None:
    """How the gates stand, by the save that was just made or loaded. What is seen later comes on top.

    A gate of Xedilian stood open, nobody remembered it, and the button that should open it shut it: Veyra
    ran at the bars for 250 steps."""
    from vibqa.play import loot

    levers, saved = getattr(session, "levers", None), getattr(session, "saved_journal", None)
    if not isinstance(levers, Levers) or (stands := getattr(saved, "gates", None)) is None:
        return
    known, gates = _known(session), _by_ref(session, levers)
    # Nobody has opened a wall yet that opens by its own script and is not in the save.
    never = {ref: False for ref in levers.states
             if (gate := gates.get(P.fmt_id(ref))) and gate.hidden and gate.called and not gate.switches}
    moved_by = {gate: stands.get(ref, False) for gate, ref in levers.told_by.items()}
    for ref, is_open in ((P.fmt_id(ref), now) for ref, now in {**never, **stands, **moved_by}.items()):
        if ref not in gates:
            continue
        if (known.get(ref) or {}).get("open") is not is_open:
            _opened(session, gates[ref], is_open)
        known[ref].update(at=loot._hours(session), quests=_quests(session))
    for gate in levers.walls if stands else ():
        _by_its_levers(session, gate, levers.states, stands)


def _by_its_levers(session: Any, gate: Gate, states: dict[int, Any], stands: dict[int, bool]) -> None:
    """A bridge or a great gate, by which of its levers were used. One that was never used is not in a save.

    Urzara had used both levers of a plane, and a note from an older rule kept both bridges drawn back. They
    went up and down the two side towers in eight sessions, and never to the keep with the Sigil Stone."""
    from vibqa.play import loot

    pulled = {switch.ref: stands.get(ref, False) for switch in gate.switches
              if (ref := P.parse_hex_id(switch.ref)) in states}
    known, many = _known(session), sum(pulled.values())
    if len(pulled) < len(gate.switches) or not many and gate.ref not in known:
        return
    for ref, used in pulled.items() if gate.locks else ():
        if used and ref not in known:
            _note(session, ref, True)
        elif not used:
            known.pop(ref, None)
    now = gate.locks <= many < gate.until if gate.locks else many > 0
    if (known.get(gate.ref) or {}).get("open") is not now:
        _opened(session, gate, now)
    known[gate.ref].update(at=loot._hours(session), quests=_quests(session))


def _by_ref(session: Any, levers: Levers) -> dict[str, Gate]:
    memory = world_memory(session)
    if memory.gates_by_ref is None or memory.gates_by_ref[0] is not levers:
        memory.gates_by_ref = levers, {
            g.ref: g for place in (levers.cells, levers.cages) for gates in place.values() for g in gates}
    return memory.gates_by_ref[1]


def _used(session: Any, ref: str) -> bool:
    """Whether she has used this lever of a bridge. It does nothing more then, however long ago that was:
    these scripts work once and keep that. Urzara came back to the plane 24 days later, by another gate, took
    both levers for new, used one, and walked out where the bridge had been: 352 health were 25 (AI-897)."""
    return ref in _known(session)


def _drawn(session: Any, ref: str, gates: tuple[Gate, ...]) -> None:
    """She used a lever that moves bridges: one more of those that each of them needs. The game may say that
    all of them were used, whatever is known here."""
    said = (getattr(session, "cur", None) or {}).get("hud_since") or ()
    told = any(ALL_USED in str(line).casefold() for line in said)
    for lever in {s.ref for gate in gates for s in gate.switches} | {ref} if told else (ref,):
        _note(session, lever, True)
    for gate in gates:
        many = sum(_used(session, s.ref) for s in gate.switches)
        _opened(session, gate, gate.locks <= many < gate.until)


def is_open(session: Any, gate: Gate) -> bool | None:
    """None: not met yet, or too long ago."""
    from vibqa.play import loot

    row = _known(session).get(gate.ref)
    if row is not None and row.get("worn"):
        return False
    if row is not None and gate.locked and not row["open"]:
        may = _stale(session, gate.ref) or _unlocks(session, gate.ref, row.get("lock"))
        return None if may else False
    if row is None or (gone := loot._hours(session) - row["at"]) >= HOURS and not gate.locks:
        return None
    # A gate without a switch, or one that a script works too, is opened by its quest: it may stand open when
    # that has moved on (AI-573). And she may have been wrong: rt_life_05 got stuck at a wall near one, and
    # ran in a circle for five minutes before a way out that stood open (AI-584).
    if not row["open"] and (gate.called or not gate.switches) and (
            gone >= row.get("again", AGAIN) or row.get("quests") != _quests(session)):
        return None
    return row["open"]


# --- Doors that are locked ---

def _unlocks(session: Any, ref: str, level: Any) -> bool:
    """Whether she has the key to this door, enough lockpicks and skill to try it or a spell that opens it, or
    it is her guild's, or it opens when she uses it."""
    from vibqa.play import alignment, locks

    if _lets_her(session, ref):
        return True
    memory = world_memory(session)
    kept = memory.picks_and_skill
    if kept is None or kept[0] is not session.cur:
        kept = memory.picks_and_skill = (session.cur, locks.picks_carried(session), locks.security(session),
                                         locks.strongest(session))
    _, picks, skill, strongest = kept
    if strongest >= locks.TUMBLERS.get(str(level or "").casefold(), math.inf):
        return True
    return locks.any_chance(level, skill, picks) if alignment.no_other_way(session, ref) else (
        locks.worth_it(level, skill, picks, door=True))


def _lets_her(session: Any, ref: str) -> bool:
    """Whether this door is no hindrance to her: her guild's, or one that her use or her key opens."""
    from vibqa.play import skills
    from vibqa.play import told as wants

    return _hers(session, ref) or wants.opens_by_use(session, ref) or bool(
        (skills.lock_key(session, session.cur, ref) or {}).get("carried"))


def _sides(session: Any, ref: str) -> list[Any]:
    """Both sides of a door, as the world index has them."""
    doors = getattr(getattr(session, "world", None), "_by_ref", None) or {}
    door = doors.get(P.parse_hex_id(ref))
    return [side for side in (door, doors.get(door.link) if door is not None else None) if side is not None]


def opened_by(session: Any, ref: str) -> tuple[str, ...] | None:
    """The quests whose scripts open this door. Empty: some script does, at a time nobody can tell. None: none
    does, and only a key, a pick or whoever lives there opens it. So it is with 9 of 10 locked doors."""
    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers):
        return ()
    refs = {ref, *(P.fmt_id(side.ref) for side in _sides(session, ref))}
    found = [levers.opened_by[one] for one in refs if one in levers.opened_by]
    if not found:
        return None
    return tuple(sorted({title for by in found for title in by})) if all(found) else ()


def _stale(session: Any, ref: str) -> bool:
    """Whether a door that she found locked may stand open by now, or be worth another look.

    Every new line in the journal used to be a reason. Elara went into the Howling Halls five times for what
    lies behind one door, and only "Symbols of Office" opens it."""
    from vibqa.play import loot

    row, by = _known(session)[ref], opened_by(session, ref)
    if by is not None and row.get("quests") != _quests(session, by):
        return True
    owners = getattr(getattr(session, "world", None), "_owners", None)
    lived_in = owners is None or ref in owners or any(
        P.fmt_id(at) in owners for side in _sides(session, ref) for at in (side.ref, side.cell))
    return (by == () or lived_in) and loot._hours(session) - row["at"] >= row.get("again", AGAIN)


def _hers(session: Any, ref: str) -> bool:
    """Whether this door is her guild's. The game takes no notice of the lock then (TESObjectDOOR::Activate).
    The owner stands with either side of the door, never with the room. batch1_good_140 was a member of the
    Fighters Guild and took its hall for locked until the morning (AI-948)."""
    world = getattr(session, "world", None)
    owners, doors = getattr(world, "_owners", None), getattr(world, "_by_ref", None)
    if not owners or not doors:
        return False
    door = doors.get(P.parse_hex_id(ref))
    sides = (ref, P.fmt_id(door.link) if door is not None and door.link else None)
    owner, least = next((owners[side] for side in sides if owners.get(side)), (None, 0))
    rank = world.ranks().get(P.fmt_id(owner)) if owner else None
    return type(rank) is int and rank >= least


def _lock_word(level: Any) -> str | None:
    if not isinstance(level, (int, float)):
        return None
    val = int(level)
    if val >= E.NEEDS_KEY:
        return "needs a key"
    if val <= 7:
        return "very easy"
    if val <= 20:
        return "easy"
    if val <= 40:
        return "average"
    if val <= 80:
        return "hard"
    return "very hard"


HAND = 20.0  # units: as big as the plate that a hand is put to


def _at_hand(levers: Levers, ref: str, row: dict[str, Any]) -> None:
    """Stairs that are their own switch have their place at the foot, a floor below the one they are used
    from. She walks to and looks at that spot instead (AI-944)."""
    hand = next((s.pos for g in levers.works.get(ref, ()) if g.stairs
                 for s in g.switches if s.ref == ref), None)
    if hand:
        row.update(own={k: row[k] for k in ("pos", "mid", "rad") if k in row},
                   pos=list(hand), mid=list(hand), rad=HAND)


def _stands(levers: Levers, row: dict[str, Any]) -> bool | None:
    """Whether this gate has moved from where its mesh rests, by the middle that the game tells."""
    ref, mid, pos = P.parse_hex_id(row.get("ref")), row.get("mid"), row.get("pos")
    if not mid or not pos or ref not in levers.poses and ref not in levers.swings:
        return None
    rest, scale = levers.poses.get(ref, (0.0, 1.0))
    off = math.dist(mid, levers.swings[ref]) if ref in levers.swings else abs(mid[2] - pos[2] - rest)
    return True if off >= 28.0 * scale else False if off <= 15.0 * scale else None


def observe_live(session: Any, obs: dict[str, Any] | None) -> None:
    """Update gate open/shut state and interior door locks from live shim `obs['nearby']` telemetry."""
    from vibqa.play import skills
    from vibqa.play import told as wants
    from vibqa.play.combat.memory import combat_memory

    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers) or not isinstance(obs, dict) or not obs.get("nearby"):
        return
    known, by_ref, changed = _known(session), _by_ref(session, levers), False
    interior = P.is_interior(obs)
    names_index = getattr(session, "names_index", None)
    load_doors = getattr(names_index, "load_doors", None) or ()
    names_map = getattr(names_index, "names", None) or {}
    mem = combat_memory(session)
    for row in obs.get("nearby") or ():
        ft = row.get("ft")
        ref_int = P.parse_hex_id(row.get("ref"))
        if not ref_int:
            continue
        ref_str = P.fmt_id(ref_int)
        if "own" in row:
            continue  # seen to already
        if ft == 18 and (ref_int in levers.poses or ref_int in levers.swings):
            gate = by_ref.get(ref_str)
            if gate is not None and (moved := _stands(levers, row)) is not None:
                want = gate.first if moved else not gate.first
                told = known.get(ref_str) or {}
                if told.get("open") and not want and not told.get("seen") and isinstance(
                        at := told.get("frame"), int) and (
                        0 <= (obs.get("world_frame") or 0) - at < SWING * P.SHIM_FPS // 1000):
                    continue  # she has just opened it. It stands for half a second before it moves
                if told.get("open") is not want:
                    _opened(session, gate, want)
                    changed = True
                if want:
                    known[ref_str]["seen"] = True
                if not want and gate.once and not known[ref_str].get("worn") and _used_up(session, gate):
                    known[ref_str].update(worn=True, behind=[])
                    changed = True
        elif ft == 24 and interior:
            if row.get("locked") == 1 and wants.opens_by_use(session, ref_str):
                row["opens_by_use"] = True
            if row.get("open_state") in (1, 2) or row.get("locked") == 0 or row.get("opens_by_use"):
                mem.keyed_doors.discard(ref_str)
                if ref_str in known and ("lock" in known[ref_str] or "passage" in known[ref_str]):
                    unlocked(session, ref_str)
                    changed = True
            elif row.get("open_state") == 3 and row.get("locked") == 1:
                word = _lock_word(row.get("lock_level"))
                if word is None:
                    continue
                if word == "needs a key" and not (
                        skills.lock_key(session, obs, ref_str) or {}).get("carried"):
                    mem.keyed_doors.add(ref_str)
                if _unlocks(session, ref_str, word):
                    unlocked(session, ref_str)
                elif row.get("link") or ref_str in load_doors:
                    if not _no_way(session, ref_str):
                        known.setdefault(ref_str, {})["passage"] = word
                        _note(session, ref_str, False)
                        changed = True
                elif row.get("pos") and not any(g.ref == ref_str and not g.locked for g in here(session)):
                    prev = known.get(ref_str)
                    if prev is None or "lock" not in prev:
                        known[ref_str] = {
                            "open": True, "lock": word, "pos": _frame(row),
                            "cell": P.parse_hex_id(obs.get("cell_id")),
                            "name": str(names_map.get(ref_int) or "door"),
                        }
                        if not _locked(session).get(ref_str):
                            del known[ref_str]
                        else:
                            _note(session, ref_str, False)
                            changed = True
                    elif is_open(session, _locked(session)[ref_str]) is not False:
                        _note(session, ref_str, False)
                        changed = True
    for row in obs["nearby"]:
        if row.get("ft") == 18 and "own" not in row and (ref := P.parse_hex_id(row.get("ref"))):
            _at_hand(levers, P.fmt_id(ref), row)
    if changed:
        tell(session)


def _frame(door: dict[str, Any]) -> list[float]:
    """The middle of a shut door. Its reference sits on the hinge, and the path into a cell of the
    House of Dementia passes 40.4 units from that, so its bars were no wall (batch1_neutral_160)."""
    return [*(door.get("mid") or door["pos"])[:2], door["pos"][2]]


def locked_off(session: Any, pos: Any) -> bool:
    """Whether a door that she cannot open is between her and this spot. Veyra went to talk to the same
    prisoner 14 times, and stood before the bars each time."""
    if not pos or getattr(session, "nav", None) is None or not any(
            gate.cell == P.parse_hex_id(session.cur.get("cell_id")) for gate in _locked(session).values()):
        return False
    gate = known_shut(session, pos)
    return gate is not None and gate.locked


def kept_from_her(session: Any, pos: Any) -> bool:
    """Whether whoever is there cannot come to her: every way leads through a gate that is shut, and no step
    on a plate opens it. A Skeleton Hero behind the Stone Door of Malada ended each walk to that door."""
    gate = known_shut(session, pos) if pos else None
    return gate is not None and not gate.plates


def lock(session: Any, door: dict[str, Any]) -> None:
    """She looks at a locked door inside a place. If she cannot open it, it is a wall like any shut gate.

    Whoever takes the Great Welkynd Stone is locked in by two of them. rt_life_29 went to and fro between the
    two for five minutes, as each walk only knew the one it had just run into (AI-677)."""
    from vibqa.play import skills

    obs, ref = session.cur, door["ref"]
    grid = skills.nav_for(session, obs) if P.is_interior(obs) else None
    level = next((word for line in obs.get("hud") or () if (
        word := str(line).strip().casefold()) in P.LOCK_PROMPTS), None)
    if level is None or getattr(grid, "told", None) is None or any(
            gate.ref == ref and not gate.locked for gate in here(session)):
        return
    if _unlocks(session, ref, level):
        unlocked(session, ref)
        return
    row = _known(session).get(ref)
    if row is None or "lock" not in row:
        _known(session)[ref] = row = {"open": True, "lock": level, "pos": _frame(door),
                                      "cell": P.parse_hex_id(obs.get("cell_id")),
                                      "name": str(door.get("name") or "door")}
        if not _locked(session).get(ref):  # no way leads through it
            del _known(session)[ref]
            return
    elif is_open(session, _locked(session)[ref]) is False:
        return
    _note(session, ref, False)
    tell(session)


def unlocked(session: Any, ref: str) -> None:
    """This door is no longer locked, or she can open it now."""
    if "passage" in (_known(session).get(ref) or {}):
        del _known(session)[ref]
    elif "lock" in (_known(session).get(ref) or {}):
        del _known(session)[ref]
        _locked(session)
        tell(session)


def no_passage(session: Any, ref: str) -> None:
    """She stands at a door to another place that is locked, and can neither pick nor open it with a key.

    The entrance of the shrine at Lake Arrius locks itself behind whoever comes in. The search for a way out
    led batch1_good_026 to it again and again, and the three sessions after it too (AI-799). Outdoors only a
    door without a lock to pick is remembered, and not when somebody opens that house in the morning. Two
    characters went 21 times to the secret entrance of Xaselm, once from within by the front door."""
    obs, load_doors = session.cur, getattr(getattr(session, "names_index", None), "load_doors", None) or ()
    level = next((word for line in obs.get("hud") or () if (
        word := str(line).strip().casefold()) in P.LOCK_PROMPTS), None)
    if level is None or ref not in load_doors:
        return
    if not P.is_interior(obs) and (level != "needs a key" or any(
            side.cell in getattr(session.world, "opened_daily", ()) for side in _sides(session, ref))):
        return
    if _unlocks(session, ref, level):
        unlocked(session, ref)
    elif not _no_way(session, ref):
        _known(session).setdefault(ref, {})["passage"] = level
        _note(session, ref, False)


def _no_way(session: Any, ref: str) -> bool:
    """Whether to count on that door being locked still. Its quest may open it, or somebody in the house."""
    row = _known(session).get(ref) or {}
    return "passage" in row and not _stale(session, ref) and not _unlocks(session, ref, row["passage"])


def shut_passage(session: Any, ref: str | None) -> bool:
    """Whether this door to another place counts as locked for her."""
    return bool(ref) and "passage" in (_known(session).get(ref) or {}) and _no_way(session, ref)


def _locked(session: Any) -> dict[str, Gate]:
    """The locked doors that count as walls, by ref. The path grids of their places know them too."""
    rows = {ref: row for ref, row in _known(session).items() if "lock" in row}
    kept = world_memory(session).locked_doors
    if kept is not None and kept[0] == rows.keys():
        return kept[1]
    gates: dict[str, Gate] = {}
    nav, levers = getattr(session, "nav", None), getattr(session, "levers", None)
    before = kept[1] if kept else {}
    for cell in {row["cell"] for row in rows.values()} | {gate.cell for gate in before.values()}:
        grid = nav.for_cell(cell) if hasattr(nav, "for_cell") else None
        if grid is None:
            continue
        for ref, row in rows.items():
            if row["cell"] == cell and (ends := pathside.on_a_link(row["pos"], grid.pts, grid.adj)):
                gates[ref] = Gate(ref, row["name"], cell, ends, (), marked=False, locked=True)
        grid.gates = (*(levers.cells.get(cell, ()) if isinstance(levers, Levers) else ()),
                      *(gate for gate in gates.values() if gate.cell == cell))
        grid.told = getattr(nav, "told", grid.told)
    if nav is not None:
        world_memory(session).locked_doors = set(rows), gates
    return gates


def locked_doors(session: Any) -> dict[str, Gate]:
    tell(session)
    return _locked(session)


def shut_by(session: Any, gate: Gate) -> str:
    """What to say of a thing behind this gate."""
    if not gate.locked:
        return f"by the {gate.name}, and " + (
            USED_UP if gate.once and not gate.plates else
            "what opens it is out of reach from here" if gate.switches or gate.plates else
            "no switch for it is known")
    world, by = getattr(session, "world", None), opened_by(session, gate.ref)
    place = world.place(P.fmt_id(gate.cell)) if hasattr(world, "place") else None
    from vibqa.play import locks, skills

    key = None if by else skills.lock_hint(session, session.cur, gate.ref)
    where = locks.whereabouts(session, session.cur, key["id"]) if key else None
    return f"by the locked {gate.name}{f' in {place}' if place else ''}, and " + (
        f"only the quest {' or '.join(by)} opens it" if by else
        f"your lockpicks may open it: go_to {gate.ref}" if _try_it(session, gate) else
        "you have nothing that opens it") + (
        f". Its key is {key['name']}. {where}".removesuffix(".") if where else "")


def _try_it(session: Any, gate: Gate) -> bool:
    """Whether the lock of this door is worth her picks all the same: a quest waits for what is behind it."""
    from vibqa.play import locks

    level = (_known(session).get(gate.ref) or {}).get("lock")
    return locks.door_worth(session, gate.ref, level, locks.security(session), locks.picks_carried(session))


def lies_behind(session: Any, gate: Gate, ref: str | None) -> None:
    """Keep in mind what such a gate has shut away for good, for when she is far from it."""
    row = _known(session).get(gate.ref) or {}
    if row.get("worn") and ref and ref not in row["behind"]:
        row["behind"].append(ref)


def lost(session: Any, ref: str | None) -> str | None:
    """Why nobody gets at this thing any more, by what she has seen of its gate."""
    levers = getattr(session, "levers", None)
    if not ref or not isinstance(levers, Levers):
        return None
    return next((f"by the {gate.name} there, and {USED_UP}" for at, row in _known(session).items()
                 if ref in row.get("behind", ()) and (gate := _by_ref(session, levers).get(at))), None)


def lost_any(session: Any) -> bool:
    return any(row.get("behind") for row in _known(session).values())


def _bars(session: Any, gate: Gate) -> bool:
    """Whether to count on it being shut."""
    state = is_open(session, gate)
    return state is False or state is None and (gate.marked or gate.hole or gate.hidden)


def _quests(session: Any, only: tuple[str, ...] = ()) -> int:
    """A number for what the journal says now, of these quests or of all."""
    from vibqa.play import quest_log

    return zlib.crc32(repr(sorted((title, text) for title, text in quest_log.current(session).items()
                                  if not only or title in only)).encode())


def here(session: Any) -> tuple[Gate, ...]:
    """The gates of this place, or of this whole land."""
    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers):
        return ()
    cell = P.parse_hex_id((getattr(session, "cur", None) or {}).get("cell_id"))
    plane = getattr(getattr(session, "world", None), "plane", None) if levers.walls else None
    own = levers.cells.get(cell) or levers.cells.get(plane(cell) if plane else None, ())
    if land := _in_the_open(session, levers, cell):
        own = (*own, *(gate for gate in land if gate not in own))
    if any(gate.once for gate in own):
        known = _known(session)
        if worn := frozenset(gate.ref for gate in own if gate.once and known.get(gate.ref, {}).get("worn")):
            own = _without(own, worn)
    locked = tuple(gate for gate in _locked(session).values() if gate.cell == cell)
    return (*own, *locked) if locked else own


@lru_cache(maxsize=64)
def _without(gates: tuple[Gate, ...], worn: frozenset[str]) -> tuple[Gate, ...]:
    """The gates of a place, where a plate that is used up is none."""
    return tuple(g._replace(plates=(), zones=()) if g.ref in worn else g for g in gates)


def _in_the_open(session: Any, levers: Levers, cell: int | None) -> tuple[Gate, ...]:
    """The gates on the paths of this whole land. The map has a cell for each square of it, and the gate of
    Castle Kvatch is in the next one to the spot before it. batch1_knight_083 ran against it for 20 minutes
    (AI-872)."""
    cells = getattr(getattr(session, "world", None), "_cells", None) or {}
    land = cells[cell].world if cell in cells else None
    if land is None:
        return ()
    made = world_memory(session).land_gates
    if land not in made:
        made[land] = tuple(gate for at, gates in levers.cells.items() if at in cells
                           and cells[at].world == land for gate in gates if gate.marked and gate.points)
    return made[land]


def stand_open(session: Any) -> frozenset[str]:
    """The gates of open lands that she has opened, and the levers of bridges that she has used."""
    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers):
        return frozenset()
    used = (s.ref for gate in levers.walls if gate.locks for s in gate.switches if _used(session, s.ref))
    return frozenset((*(gate.ref for gate in levers.walls if is_open(session, gate)), *used))


def _by(session: Any, switch: Switch) -> str:
    """The switch, and where it is when that is another place."""
    name = getattr(getattr(session, "world", None), "_cell_name", None)
    place = name(switch.cell) if name and switch.cell else ""
    return f"{switch.name} {switch.ref}{f' in {place}' if place else ''}"


def observe(session: Any, before: dict[str, Any], text: str) -> None:
    """Someone used a switch: its gate was shut and opens, or the other way round."""
    from vibqa.play import lifts, skills

    lifts.observe(session)
    _tread(session, before)
    _cross(session)
    _came(session)
    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers) or f"key_down 0x{P.KEY_DIK['activate']:02X}" not in text:
        return
    if (before.get("target") or {}).get("form_type") == 18 and hasattr(
            grid := skills.nav_for(session, before), "try_again"):
        grid.try_again()  # a quest may watch this thing, and move a wall that no list names
    works = levers.works.get(ref := skills._target_ref(before) or "", ())
    if works and works[0].locks:
        return _drawn(session, ref, works)
    for gate in works:
        if any(s.ref == ref and _lacks(before, s) for s in gate.switches):
            continue  # nothing happened
        _opened(session, gate, gate.facing is not None or bool(gate.stairs or gate.over)
                or not is_open(session, gate))


def _lacks(obs: dict[str, Any], switch: Switch) -> bool:
    """Whether the switch wants something that she does not carry. Veyra used a Judgment Nexus before she
    had a Focus Crystal. The gate counted as open and the Nexus as used from then on, and with the crystal in
    hand she looked for another one for half an hour."""
    has = dialogue_gates.carried(obs.get("possessions")) if switch.needs else None
    return has is not None and not has.get(switch.needs[0])


def _plate_state(session: Any) -> dict[str, float]:
    state = getattr(session, "_stash", None)
    return state.setdefault("plates", {}) if isinstance(state, dict) else world_memory(session).plates


def _next_plate(session: Any, gate: Gate) -> int:
    from vibqa.play import loot

    done, now = _plate_state(session), loot._hours(session)
    if 0 <= now - done.get(f"{gate.ref} at", -math.inf) < HOURS:
        return int(done.get(f"{gate.ref} count", 0))
    return 0


def _plate_key(gate: Gate, plate: tuple[float, float, float]) -> str:
    return f"{gate.ref} {plate[0]:.0f} {plate[1]:.0f}"


def _used_up(session: Any, gate: Gate) -> bool:
    """Whether she has set off every plate of this gate, and not just now: it takes its time to move."""
    from vibqa.play import loot

    done, now = _plate_state(session), loot._hours(session)
    return bool(gate.plates) and all(
        now - done.get(_plate_key(gate, plate), math.inf) > MOVES for plate in gate.plates)


def _sequence(session: Any, gate: Gate, was: Any, now: Any) -> None:
    """Count distance triggers along this short stride, including reset plates, in crossing order."""
    from vibqa.play import loot

    hits = []
    for i, plate in enumerate((*gate.plates, *gate.resets)):
        t, off = pathside.nearest(was, now, plate)
        if off < gate.radius:
            hits.append((t, i))
    if not hits or is_open(session, gate):
        return
    done, count = _plate_state(session), _next_plate(session, gate)
    for _, i in sorted(hits):
        if i >= len(gate.plates):
            count = 0
        elif i == count:
            count += 1
            if count == len(gate.plates):
                _opened(session, gate)
                count = 0
                break
        else:
            continue
        done[f"{gate.ref} at"] = loot._hours(session)
    done[f"{gate.ref} count"] = count


def _tread(session: Any, before: dict[str, Any]) -> None:
    """She walked over a plate, wherever she was going: every gate that it works is open, each one opening
    the next. rt_life_29 stepped on the plate behind the King of Miscarcand in passing. For 20 minutes she
    held the last of its three walls for shut, and looked for another way out of Morimath (AI-675)."""
    now, was = session.cur.get("pos"), before.get("pos")
    if not now or not any(gate.plates for gate in here(session)):
        return
    if not was or before.get("cell_id") != session.cur.get("cell_id") or math.dist(was, now) > STEPS:
        was = now
    middle = [(a + b) / 2 for a, b in zip(was, now, strict=True)]
    done = _plate_state(session)
    hours = None
    for gate in here(session):
        if gate.ordered:
            _sequence(session, gate, was, now)
            continue
        for plate, zone in itertools.zip_longest(gate.plates, gate.zones):
            if not (zone.crossed(was, now) if zone else min(
                    math.dist(plate, p) for p in (was, middle, now)) <= gate.radius):
                continue
            from vibqa.play import loot

            hours = loot._hours(session) if hours is None else hours
            key = _plate_key(gate, plate)  # it works once, until the place is new again
            if key not in done or not 0 <= hours - done[key] < HOURS:
                done[key] = hours
                _opened(session, gate)


def _cross(session: Any) -> None:
    """She has walked from one end of a gate straight to its other end, so it is open. Three flights of steps
    rise out of the pit in Morimath. Each may have been the one she took, so `passed` learned nothing, and
    what lies above them counted as out of reach (AI-677)."""
    now, frame = session.cur.get("pos"), session.cur.get("world_frame")
    if not now or not isinstance(frame, int):
        return
    ends = world_memory(session).gate_ends
    for gate in here(session):
        if gate.hole or len(gate.points) != 2:
            continue
        for i, point in enumerate(gate.points):
            if math.dist(point, now) > FIRES:
                continue
            ends[gate.ref, i] = frame
            took = frame - ends.get((gate.ref, 1 - i), -math.inf)
            if 0 < took <= math.dist(*gate.points) / PACE and is_open(session, gate) is not True:
                _note(session, gate.ref, True)


def _came(session: Any) -> None:
    """She is where no door leads but through a gate that is shut at first. So it was opened, and nobody told
    her: a saved game was loaded behind it. rt_life_53 walked to and fro through the open rock wall in Hrota
    Cave, and then found no way out, as the wall opens only from its other side (AI-755)."""
    from vibqa.play import floorroute

    cell, world = session.cur.get("cell_id"), getattr(session, "world", None)
    if world_memory(session).came_in == cell or session.cur.get("mode") != 1 or not session.cur.get("pos"):
        return
    world_memory(session).came_in = cell
    unsure = [gate for gate in here(session) if (gate.first or gate.hidden) and not gate.hole
              and is_open(session, gate) is None]
    floor = _floor(session) if unsure and hasattr(world, "_by_ref") else None
    start = floor.spot(session.cur["pos"]) if floor else None
    if start is None:
        return
    fronts = map(floorroute._front, floorroute._doors_by_cell(world).get(P.parse_hex_id(cell), ()))
    doors = {spot for front in fronts if front and (spot := floor.spot(front)) is not None}
    if any(start in floor.reached(door, lambda i: True) for door in doors):
        for gate in unsure:
            if not any(start in floor.reached(door, lambda i, it=gate: floor.of.get(i) is not it)
                       for door in doors):
                _note(session, gate.ref, True)


# --- The way through ---

class _Condensation:
    """Strongly connected components of non-gate nodes plus singleton gate nodes."""

    def __init__(self, floor: _Floor, falls: bool) -> None:
        self.floor = floor
        n = len(floor.pts)
        adj = floor.adj
        drops = floor.drops if falls else {}
        gate_nodes = sorted(floor.of)
        gate_set = set(gate_nodes)

        # Iterative Tarjan SCC over non-gate nodes.
        index = 0
        indices = [-1] * n
        lowlink = [0] * n
        on_stack = bytearray(n)
        tarjan_stack: list[int] = []
        scc = [-1] * n
        scc_count = 0
        call_stack: list[tuple[int, int, list[int]]] = []
        for root in range(n):
            if root in gate_set or indices[root] != -1:
                continue
            indices[root] = lowlink[root] = index
            index += 1
            tarjan_stack.append(root)
            on_stack[root] = 1
            nbrs = adj[root]
            if falls and root in drops:
                nbrs = (*nbrs, drops[root])
            call_stack.append((root, 0, list(nbrs)))
            while call_stack:
                v, pos, vn = call_stack[-1]
                if pos < len(vn):
                    call_stack[-1] = (v, pos + 1, vn)
                    w = vn[pos]
                    if w in gate_set:
                        continue
                    if indices[w] == -1:
                        indices[w] = lowlink[w] = index
                        index += 1
                        tarjan_stack.append(w)
                        on_stack[w] = 1
                        wn = adj[w]
                        if falls and w in drops:
                            wn = (*wn, drops[w])
                        call_stack.append((w, 0, list(wn)))
                    elif on_stack[w]:
                        if indices[w] < lowlink[v]:
                            lowlink[v] = indices[w]
                else:
                    call_stack.pop()
                    if call_stack:
                        pv = call_stack[-1][0]
                        if lowlink[v] < lowlink[pv]:
                            lowlink[pv] = lowlink[v]
                    if lowlink[v] == indices[v]:
                        while True:
                            w = tarjan_stack.pop()
                            on_stack[w] = 0
                            scc[w] = scc_count
                            if w == v:
                                break
                        scc_count += 1

        super_of = list(scc)
        self.super_gate: dict[int, int] = {}
        for off, g in enumerate(gate_nodes):
            sid = scc_count + off
            super_of[g] = sid
            self.super_gate[sid] = g
        total = scc_count + len(gate_nodes)
        counts = [0] * total
        members: list[list[int]] = [[] for _ in range(total)]
        for i, sid in enumerate(super_of):
            counts[sid] += 1
            members[sid].append(i)
        cadj_sets: list[set[int]] = [set() for _ in range(total)]
        for i in range(n):
            si = super_of[i]
            row = cadj_sets[si]
            for j in adj[i]:
                sj = super_of[j]
                if sj != si:
                    row.add(sj)
            if falls and i in drops:
                sj = super_of[drops[i]]
                if sj != si:
                    row.add(sj)
        self.super_of = super_of
        self.node_counts = counts
        self._members = members
        self.cadj: list[tuple[int, ...]] = [tuple(s) for s in cadj_sets]
        self._cache: dict[tuple[int, frozenset[int]], frozenset[int]] = {}

    def reach_super(self, start: int, blocked: frozenset[int]) -> frozenset[int]:
        s0 = self.super_of[start]
        key = (s0, blocked)
        if (hit := self._cache.get(key)) is not None:
            return hit
        seen = {s0}
        queue = [s0]
        cadj = self.cadj
        for u in queue:
            for v in cadj[u]:
                if v not in seen and v not in blocked:
                    seen.add(v)
                    queue.append(v)
        out = frozenset(seen)
        if len(self._cache) >= 256:
            self._cache.clear()
        self._cache[key] = out
        return out

    def first_gate(self, start: int, end: int, on_supers: dict[int, Gate]) -> Gate | None:
        s0, s1 = self.super_of[start], self.super_of[end]
        if s0 == s1:
            return on_supers.get(s0)
        came = {s0: -1}
        queue = [s0]
        cadj = self.cadj
        found = False
        for u in queue:
            for v in cadj[u]:
                if v not in came:
                    came[v] = u
                    if v == s1:
                        found = True
                        break
                    queue.append(v)
            if found:
                break
        if not found:
            return None
        path = [s1]
        while came[path[-1]] != -1:
            path.append(came[path[-1]])
        return next((on_supers[s] for s in reversed(path) if s in on_supers), None)


class _NodeSet:
    """Set/mapping-compatible view of original nodes represented by condensation supernodes."""

    def __init__(self, cond: _Condensation, supers: frozenset[int]) -> None:
        self.cond = cond
        self.supers = supers

    def __contains__(self, item: object) -> bool:
        return isinstance(item, int) and 0 <= item < len(self.cond.super_of) and (
            self.cond.super_of[item] in self.supers
        )

    def __len__(self) -> int:
        return sum(self.cond.node_counts[s] for s in self.supers)

    def __iter__(self):
        members = self.cond._members
        for s in self.supers:
            yield from members[s]

    def keys(self) -> _NodeSet:
        return self

    def __and__(self, other: Any) -> Any:
        if isinstance(other, _NodeSet) and other.cond is self.cond:
            return _NodeSet(self.cond, self.supers & other.supers)
        return set(self) & set(other)

    def __rand__(self, other: Any) -> Any:
        return self.__and__(other)


def _crosses(gate: Gate, p: Any, q: Any) -> bool:
    """Whether the straight way from one spot to the other leads through the leaf of this gate."""
    a, b = gate.span
    before, behind = _side(p, a, b), _side(q, a, b)
    if before * behind >= 0 or _side(a, p, q) * _side(b, p, q) >= 0:
        return False
    return a[2] - Z.TALL <= p[2] + (q[2] - p[2]) * before / (before - behind) <= b[2]


def _side(at: Any, a: Any, b: Any) -> float:
    """More than 0 when it lies to the left of the line from `a` to `b`, less to the right of it."""
    return (b[0] - a[0]) * (at[1] - a[1]) - (b[1] - a[1]) * (at[0] - a[0])


class _Floor:
    """The path grid of this place with the points that shut gates close. A gate that has none of its own gets
    one, in the middle of the link it stands across."""

    def __init__(self, grid: Any, gates: Iterable[Gate]):
        self.grid, self.pts, self.adj = grid, grid.pts, grid.adj
        self.drops = getattr(grid, "drops", None) or {}  # ways down that there is no way back up
        self.of: dict[int, Gate] = {}
        self._openers: dict[Gate, list[int | None]] = {}
        self.first: dict[Any, Gate | None] = {}  # see known_shut
        self.links: dict[int, list[tuple[int, int]]] = {}  # of the grid itself, by closed point
        self._cond: dict[bool, _Condensation] = {}
        for gate in gates:
            at = [i for i in map(self._node, gate.points) if i is not None]
            if gate.marked:
                self.of.update(dict.fromkeys(at, gate))
                self.links.update({i: [(i, j) for j in grid.adj[i]] for i in at})
            elif len(at) == 2 and at[1] in self.adj[at[0]]:
                self._cut(*at, gate)
            else:
                continue
            for link in self._past(gate):
                self._cut(*link, gate)

    def _condensation(self, falls: bool = True) -> _Condensation:
        key = bool(falls and self.drops)
        if (cond := self._cond.get(key)) is None:
            cond = self._cond[key] = _Condensation(self, key)
        return cond

    def _gate_supers(self, cond: _Condensation, shut: Iterable[Gate]) -> frozenset[int]:
        bars = set(shut)
        return frozenset(cond.super_of[i] for i, g in self.of.items() if g in bars)

    def _workable_super(self, cond: _Condensation, gate: Gate, free_s: frozenset[int]) -> bool:
        spots = self.openers(gate)
        super_of = cond.super_of
        if gate.ordered:
            n = len(gate.plates)
            return any(i is not None and super_of[i] in free_s for i in spots[:-n]) or all(
                i is not None and super_of[i] in free_s for i in spots[-n:]
            )
        return any(i is not None and super_of[i] in free_s for i in spots)

    def _opened_supers(self, start: int, shut: set[Gate], falls: bool = True,
                       only: set[Gate] | None = None) -> tuple[frozenset[int], set[Gate]]:
        cond = self._condensation(falls)
        while True:
            free_s = cond.reach_super(start, self._gate_supers(cond, shut))
            more = {gate for gate in shut if (only is None or gate in only)
                    and self._workable_super(cond, gate, free_s)}
            if not more:
                return free_s, shut
            shut = shut - more

    def _node(self, point: Any) -> int | None:
        near = [(math.dist(self.grid.pts[i], point), i) for _, i in self.grid.near(*point[:2], 5.0)]
        return min(near)[1] if near and min(near)[0] <= 5.0 else None

    def _past(self, gate: Gate) -> list[tuple[int, int]]:
        """The links of the path that run through the leaf of this gate beside the points that it closes. The
        gates of the Tournament of Ten Bloods are 1,190 wide and close four points in the middle, so the way
        led round those, into the bars. In Fanacas three links meet under a gate that opens from behind. One
        was closed, and Veyra pressed against the bars on the way to the statue four times (AI-1192)."""
        if not gate.span or gate.hole:
            return []
        a, b = gate.span
        found = set()
        for _, i in self.grid.near((a[0] + b[0]) / 2, (a[1] + b[1]) / 2, math.dist(a[:2], b[:2])):
            for j in self.adj[i]:
                if i in self.of or j in self.of or j >= len(self.grid.pts):
                    continue
                if _crosses(gate, self.pts[i], self.pts[j]):
                    found.add((min(i, j), max(i, j)))
        return sorted(found)

    def _cut(self, a: int, b: int, gate: Gate) -> None:
        if self.pts is self.grid.pts:
            self.pts, self.adj = list(self.pts), [list(row) for row in self.adj]
        new = len(self.pts)
        self.pts.append(tuple((x + y) / 2 for x, y in zip(self.pts[a], self.pts[b], strict=False)))
        for i, j in ((a, b), (b, a)):
            self.adj[i] = [new if k == j else k for k in self.adj[i]]
        self.adj.append([a, b])
        self.of[new], self.links[new] = gate, [(a, b)]

    def spot(self, pos: Any, passed: Container[Gate] = ()) -> int | None:
        """The point of the path that one is at there. One of a gate is none, unless it is in `passed`."""
        beyond = self._beyond(pos)
        rows = [(math.dist(self.grid.pts[i], pos), i) for _, i in self.grid.near(
                    *pos[:2], SPOT + NEAR if beyond else SPOT)
                if (i not in self.of or self.of[i] in passed) and i not in beyond and abs(
                    self.grid.pts[i][2] - pos[2]) <= pathside.FLOOR]
        return min(rows)[1] if rows else None

    def beside(self, switch: Switch) -> int | None:
        """The point where somebody stands to use it. The rope for the rock wall in the Gutted Mine hangs from
        190 above the floor, and rt_shara_59 heard that no lever for the wall was known (AI-746). The button
        in Vitharn Keep is 177 above it."""
        # The activation surface of a retracting stair is above its lower landing.
        # A horizontal gate-side test projects it onto the wrong floor.
        for gate in self.of.values():
            if gate.stairs and gate.ref == switch.ref and gate.points:
                return self._node(gate.points[0])
        rope = "Rope" in switch.name
        if not rope and (level := self.spot(switch.pos)) is not None:
            return level
        x, y, z = switch.pos
        under = next((self.grid.pts[i][2] for _, i in self.grid.near(x, y, SPOT)
                      if 0 <= z - self.grid.pts[i][2] <= (ROPE if rope else ARM_UP)), z)
        return self.spot((x, y, under))

    def stands(self, switch: Switch) -> list[int | None]:
        """Every point where somebody can use it. A door that opens to her hand does so from both sides.
        The point nearest to the Stone Door of Malada lies behind it. Brienne had its key, and heard that what
        opens it is out of reach."""
        sides = {j for i, gate in self.of.items() if gate.ref == switch.ref and not gate.stairs
                 for j in self.adj[i] if self.of.get(j) is not gate}
        return sorted(sides) or [self.beside(switch)]

    def tread(self, gate: Gate, plate: tuple[float, float, float]) -> tuple[float, float, float]:
        """Where one stands to set this plate off. A box that nobody sees is placed by its middle, which may
        be far above the floor that it reaches down to. In the Tournament of Ten Bloods that is 180: Veyra
        heard that no switch for the gate to the next fight was known, and ran to the last one of the ring."""
        zone = dict(zip(gate.plates, gate.zones, strict=False)).get(plate)
        if zone is None or self.spot(plate) is not None:
            return plate
        x, y, _ = plate
        under = next((z for _, i in sorted(self.grid.near(x, y, SPOT)) if zone.reaches(
            z := self.grid.pts[i][2])), None)
        return plate if under is None else (x, y, under)

    def _beyond(self, pos: Any, shut: Iterable[int] | None = None) -> set[int]:
        """The points behind a gate that she stands at. Beside the iron gate in Miscarcand the nearest point
        is one behind it, so rt_life_24 had "walked through", the gate counted as open, and nobody pressed
        its block (AI-659). Before the gate of Castle Kvatch it is one of a scrap of 7 points, so
        batch1_knight_084 had "walked through" by walking away, and was led back to it twice (AI-872)."""
        out: set[int] = set()
        for c in self.of if shut is None else shut:
            at = self.pts[c]
            if math.dist(at[:2], pos[:2]) > NEAR or abs(at[2] - pos[2]) > pathside.FLOOR:
                continue
            sides: list[_NodeSet] = []
            cond = self._condensation(False)
            blocked_c = frozenset((cond.super_of[c],))
            for j in self.adj[c]:
                if not any(j in side for side in sides):
                    sides.append(_NodeSet(cond, cond.reach_super(j, blocked_c)))
            if len(sides) > 2:  # some are scraps of the path beside it that hang on this point alone
                near = math.dist(at, pos)
                own = [side for side in sides
                       if any(j in side and math.dist(self.pts[j], pos) < near for j in self.adj[c])]
                if own:
                    mine = max(own, key=len)
                    out |= {i for side in sides if side is not mine for i in side}
                continue
            if len(sides) != 2:  # there is another way between its two sides
                if (gate := self.of.get(c)) and gate.span and not gate.hole:
                    out |= {i for _, i in self.grid.near(*pos[:2], SPOT + NEAR) if _crosses(
                        gate, pos, self.grid.pts[i])}
                continue
            mid = [[sum(self.pts[j][k] for j in own) / len(own) for k in (0, 1)]
                   for own in ([j for j in self.adj[c] if j in side] for side in sides)]
            bars = self._bars_at(c)
            ahead = sum((mid[1][k] - mid[0][k]) * (pos[k] - bars[k]) for k in (0, 1))
            if self.of[c].stairs:  # one floor over the other: she stands on the stairs' lid, not beside it
                heights = [max(self.pts[j][2] for j in self.adj[c] if j in side) for side in sides]
                ahead = (heights[1] - heights[0]) * (pos[2] - at[2])
            out.update(sides[0 if ahead > 0 else 1])
        return out

    def _bars_at(self, c: int) -> Any:
        """Where the bars are that close this point. A gate may close the point on either side of it. Between
        the two, both sides counted as beyond the gate, and Veyra had no switch on hers."""
        return self.of[c].leaf if any(self.parted(c, other) for other in self.adj[c]) else self.pts[c]

    def parted(self, c: int, other: int) -> bool:
        """Whether the bars of the gate that closes both points are between them."""
        at, leaf = self.pts[c], self.of[c].leaf
        if not leaf or self.of.get(other) is not self.of[c]:
            return False
        way = [b - a for a, b in zip(at[:2], self.pts[other][:2], strict=True)]
        along = sum(d * (v - a) for d, v, a in zip(way, leaf, at, strict=False))
        return 0 <= along <= sum(d * d for d in way)

    def reached(self, start: int, through: Callable[[int], bool], falls: bool = True) -> dict[int, int]:
        """Every point one can get to from `start`, with the one before it."""
        came, queue = {start: -1}, [start]
        for i in queue:
            down = [self.drops[i]] if falls and i in self.drops else []
            for j in (*self.adj[i], *down):
                if j not in came and through(j):
                    came[j] = i
                    queue.append(j)
        return came

    def openers(self, gate: Gate) -> list[int | None]:
        """Where one stands to open it: None for a switch or a plate that is off the paths."""
        if gate not in self._openers:
            self._openers[gate] = [*(i for s in gate.switches if not s.cell for i in self.stands(s)),
                                   *(self.spot(self.tread(gate, plate)) for plate in gate.plates)]
        return self._openers[gate]

    def workable(self, gate: Gate, free: Iterable[int]) -> bool:
        """A lever is an alternative to a whole sequence, even on the far side of the gate."""
        spots = self.openers(gate)
        if gate.ordered:
            n = len(gate.plates)
            return any(i in free for i in spots[:-n]) or all(i in free for i in spots[-n:])
        return any(i in free for i in spots)

    def opened_from(self, start: int, shut: set[Gate], falls: bool = True, only: set[Gate] | None = None
                    ) -> tuple[_NodeSet, set[Gate]]:
        """(every point one can get to from `start`, opening gates on the way, the gates that stay shut).
        `only`: the gates to open."""
        cond = self._condensation(falls)
        free_s, left = self._opened_supers(start, shut, falls, only)
        return _NodeSet(cond, free_s), left

    def ways(self, start: int, through: Callable[[int], bool],
             stop_at: set[int] | None = None) -> tuple[dict[int, float], dict[int, int]]:
        """How far it is to every point one can walk to, and the point before it."""
        remaining = set(stop_at) if stop_at is not None else None
        far, came, heap = {start: 0.0}, {start: -1}, [(0.0, start)]
        while heap:
            gone, i = heapq.heappop(heap)
            if gone > far[i]:
                continue
            if remaining is not None:
                remaining.discard(i)
                if not remaining:
                    break
            for j in self.adj[i]:
                there = gone + math.dist(self.pts[i], self.pts[j])
                if there < far.get(j, math.inf) and through(j):
                    far[j], came[j] = there, i
                    heapq.heappush(heap, (there, j))
        return far, came


    def needed(self, start: int, end: int, shut: set[Gate]) -> Gate | None:
        """The gate to open first on a way from `start` to `end`, when it can be opened from here and helps.
        In Sel Vanua the plate of one gate and the block of another can both be got at, and only the second
        one leads to the door. She was told that the first was in her way (AI-661)."""
        cond = self._condensation(True)
        free_s, left = self._opened_supers(start, shut)
        if cond.super_of[end] not in free_s:
            return None
        now_s = cond.reach_super(start, self._gate_supers(cond, shut))
        need = shut - left
        candidates = [g for g in need if self._workable_super(cond, g, now_s)]
        if len(need) <= 1:
            return candidates[0] if candidates else None
        if not candidates:
            return None
        target_spots = {spot for g in need for spot in self.openers(g) if spot is not None}
        far, _ = self.ways(start, lambda i: self.of.get(i) not in left, stop_at=target_spots)

        def cost(gate: Gate) -> float:
            return min((far.get(spot, math.inf) for spot in self.openers(gate)), default=math.inf)

        for gate in sorted(need, key=cost, reverse=True):
            if cond.super_of[end] in self._opened_supers(start, shut, only=need - {gate})[0]:
                need = need - {gate}
        return min((g for g in need if self._workable_super(cond, g, now_s)), key=cost, default=None)


    def gone(self, start: int, end: int, shut: set[Gate]) -> Gate | None:
        """The gate that nothing opens any more and without which there is no way from `start` to `end`. What
        else she can open leads no nearer: Veyra crossed the blades of Fanacas to do so, and back."""
        end_s = self._condensation(True).super_of[end]
        worn = sorted((gate for gate in shut if gate.once and not gate.plates), key=lambda gate: gate.ref)
        return next((gate for gate in worn if end_s in self._opened_supers(start, shut - {gate})[0]), None)


def _floor(session: Any, bare: bool = False) -> _Floor | None:
    """`bare`: also when no gate stands on a path here, or none at all and there is a cage to raise."""
    from vibqa.play import skills

    gates, obs = here(session), session.cur
    some = gates or bare and _cages_here(session)
    grid = skills.nav_for(session, obs) if some and obs.get("pos") else None
    if grid is None or not hasattr(grid, "near"):
        return None
    if getattr(grid, "z_tol", None) is None:  # an open land: `floorroute` knows its great gates
        gates = _in_the_open(session, session.levers, P.parse_hex_id(obs.get("cell_id")))
        if not gates:
            return None
    floor = _floor_of(grid, gates)
    return floor if floor.of or bare else None


_FLOORS: dict[int, tuple[Any, Any, _Floor]] = {}  # by path grid, which has slots


def _floor_of(grid: Any, gates: tuple[Gate, ...]) -> _Floor:
    # A supposed passage that was none is taken out of the grid, and so is a ledge.
    now = gates, sum(map(len, grid.adj)), len(getattr(grid, "drops", None) or ())
    kept = _FLOORS.get(id(grid))
    if kept is None or kept[0] is not grid or kept[1] != now:
        kept = _FLOORS[id(grid)] = grid, now, _Floor(grid, gates)
    return kept[2]


# --- A place in the parts that its shut gates leave ---

class Split(NamedTuple):
    floor: _Floor
    walls: frozenset[Gate]
    part: list[int]  # of each point of the path grid: the lowest one of it
    cut: frozenset[tuple[int, int]]  # links that nobody can take in this direction


def _starts_shut(gate: Gate) -> bool:
    return gate.first or gate.hole or gate.hidden


def tell(session: Any) -> None:
    """The path grids learn which gates she knows open or shut."""
    levers, told = getattr(session, "levers", None), getattr(getattr(session, "nav", None), "told", None)
    if told is None or not isinstance(levers, Levers):
        return
    gates = _by_ref(session, levers)
    if locked := _locked(session):
        gates = {**gates, **locked}
    now = {ref: is_open(session, gates[ref]) for ref in _known(session) if ref in gates}
    # A known shut gate can still be opened. Keep a distinct fact for a missing item so
    # acquiring it also invalidates the atlas's cached routes.
    if levers.requirements:
        has = dialogue_gates.carried(session.cur.get("possessions"))
        if has is not None:
            for switch in levers.requirements:
                if switch.needs and not has.get(switch.needs[0]) and not now.get(switch.ref):
                    now[f"missing:{switch.ref}"] = True
    if now != told:
        told.clear()
        told.update(now)


def _place(session: Any, floor: _Floor, pos: Any) -> int | None:
    """The point of the path at `pos`. In an open gateway every point may be one of the gate. Urzara stood in
    one 1,190 wide, so no way from there was known to lead through a shut gate, and the walk to the last
    fight went round the whole ring, up to the bars that open only from behind."""
    at = floor.spot(pos)
    return at if at is not None else floor.spot(
        pos, {gate for gate in dict.fromkeys(floor.of.values()) if is_open(session, gate)})


def behind(grid: Any, pos: Any) -> set[int]:
    """The points beyond a shut gate that one stands at. The nearest point of the path may be one of them."""
    if (made := split(grid)) is None:
        return set()
    shut = {i for i, gate in made.floor.of.items() if gate in made.walls}
    out = made.floor._beyond(pos, shut)
    far = {made.part[i] for i in out if i < len(made.part)}
    return out | {i for i in shut if i < len(made.part) and made.part[i] in far}  # and the gate itself


def split(grid: Any) -> Split | None:
    """A gate is a way from the side on which it can be opened, and a wall from the other. So are all of them,
    in every place, for doors, enemies and switches alike (AI-661). None when nothing is shut here."""
    if not (gates := getattr(grid, "gates", None)):
        return None
    missing = {g.ref for g in gates if grid.told.get(f"missing:{g.ref}")}
    if missing:
        gates = tuple(g._replace(switches=()) if g.ref in missing else g for g in gates)
    floor, walls = _floor_of(grid, gates), set()
    for gate in dict.fromkeys(floor.of.values()):
        state = grid.told.get(gate.ref)
        opens = floor.openers(gate)
        if gate.ref in missing or state is False or (
                state is None and _starts_shut(gate) and not gate.called and opens and None not in opens):
            walls.add(gate)
    if not walls:
        return None
    kept = getattr(floor, "split", None)
    if kept is None or kept.walls != walls:
        kept = floor.split = _split(floor, frozenset(walls))
    return kept


def _split(floor: _Floor, walls: frozenset[Gate]) -> Split:
    part = [-1] * len(floor.pts)
    for i in range(len(part)):
        if part[i] < 0 and floor.of.get(i) not in walls:
            for j in floor.reached(i, lambda k: floor.of.get(k) not in walls, falls=False):
                part[j] = i
    cut = set()
    for i in [i for i, gate in floor.of.items() if gate in walls]:
        # Not the side of a point behind the bars: a chamber in Xedilian was beyond its own gate, on no floor.
        near = sorted((math.dist(floor.pts[i], floor.pts[j]), j) for j in floor.adj[i]
                      if part[j] >= 0 and not floor.parted(i, j))
        if i < len(floor.grid.pts):  # a point of the grid itself is on the side of the one next to it
            part[i] = part[near[0][1]] if near else i
        gate = floor.of[i]
        openers = {part[spot] for spot in floor.openers(gate) if spot is not None}
        if gate.ordered:
            spots = floor.openers(gate)
            openers = {p for p in openers if floor.workable(gate, {
                k for k in spots if k is not None and part[k] == p})}
        for a, b in ((a, b) for x, y in floor.links[i] for a, b in ((x, y), (y, x))):
            if part[a] not in openers and (part[a] != part[b] or i >= len(floor.grid.pts)):
                cut.add((a, b))
    return Split(floor, walls, part[:len(floor.grid.pts)], frozenset(cut))


def beyond(grid: Any, part: int, falls: bool) -> dict[int, int]:
    """The other parts she gets to from this one without a door, each with the point where she comes in."""
    if (made := split(grid)) is None:
        return {}
    free, _ = made.floor.opened_from(part, set(made.walls), falls)
    out: dict[int, int] = {}
    for i in free:
        if i < len(made.part) and made.part[i] != part:
            out.setdefault(made.part[i], i)
    return out


def across(session: Any, goal: Any, bars: Callable[[Gate], bool] = lambda gate: True) -> Gate | None:
    """The first gate on the way to `goal`, when every way there leads through one that may be shut. `bars`
    tells which of them count."""
    floor = _floor(session) if goal else None
    if floor is None:
        return None
    start, end = _place(session, floor, session.cur["pos"]), _place(session, floor, goal)
    if start is None or end is None:
        return None
    cond, own = floor._condensation(True), {floor.of.get(start), floor.of.get(end)}  # they stand open
    on_supers = {cond.super_of[i]: gate for i, gate in floor.of.items() if gate not in own and bars(gate)}
    if cond.super_of[end] in cond.reach_super(start, frozenset(on_supers)):
        return None
    return cond.first_gate(start, end, on_supers)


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
    prices, (_, walls) = {}, _reach(session, floor)
    needed = {gate for gate in here(session) if across(session, goal, lambda other, it=gate: other is it)}
    for i, gate in floor.of.items():
        price = CLOSED if (_bars(session, gate) or gate in walls) and gate not in needed else 0.0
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
    start = _place(session, floor, session.cur["pos"]) if floor else None
    end = _place(session, floor, goal) if floor else None
    if start is None or end is None:
        return None
    opened = {i for i, gate in floor.of.items() if not _bars(session, gate)}
    round_it, _ = floor.ways(start, lambda i: i not in floor.of or i in opened)
    best = None
    for gate in dict.fromkeys(floor.of.values()) if end in round_it else ():
        if not _bars(session, gate):
            continue
        for switch in gate.switches:
            at = min((i for i in floor.stands(switch) if i in round_it), key=round_it.get, default=None)
            if at is None:
                continue
            beyond, _ = floor.ways(at, lambda i, g=gate: i not in floor.of or i in opened or floor.of[i] is g)
            way = round_it[at] + beyond.get(end, math.inf)
            if best is None or way < best[0]:
                best = way, gate
    least, share = SAVES
    return best[1] if best and best[0] <= min(round_it[end] - least, round_it[end] * (1 - share)) else None


def _reach(session: Any, floor: _Floor) -> tuple[Any, set[Gate]]:
    """(the points she can get to from where she stands, opening gates on the way, the gates that are walls to
    her). A gate that is shut at first, with all that opens it on the far side of it or of another such gate,
    is a wall, and so is everything behind it, until she has seen it open. It is one of the short ways out of
    a ruin, and no way in (AI-656). It does not matter whether another way there is known: rt_life_25 was
    sent through the gate of Miscarcand again and again, as none was (AI-661)."""
    start = _place(session, floor, session.cur["pos"])
    if start is None:
        return {}, set()
    state = {gate: is_open(session, gate) for gate in dict.fromkeys(floor.of.values())}
    # Nobody can work these now, wherever their switches are.
    dead = {gate for gate in state if gate.switches and not gate.plates and all(
        _lacks(session.cur, s) for s in gate.switches)}
    worn = tuple(gate.ref for gate in state if gate.once and not gate.plates)
    key = session.cur.get("cell_id"), start, len(floor.drops), tuple(state.values()), frozenset(dead), worn
    kept = world_memory(session).reached
    if kept and kept[0] == key:
        return kept[1]
    # One that a script works may stand open when nobody has met it shut since the quest moved on: no wall for
    # `walls` below, and none on the way to a switch. The King of Miscarcand had come out through his, the
    # plate behind it opens the way out, and batch1_neutral_095 heard that no switch was known (AI-874).
    free, shut = floor.opened_from(start, {
        gate for gate, now in state.items() if not (now is None and gate.called) and (
            _bars(session, gate) or now is None and gate.first)}, only=state.keys() - dead)
    walls = {gate for gate in shut if (opens := floor.openers(gate)) and None not in opens
             and (state[gate] is False or _starts_shut(gate) and not gate.called)}
    world_memory(session).reached = key, (free, walls)
    return free, walls


def _our_side(session: Any, floor: _Floor, gate: Gate) -> set[int]:
    """Exclude a return lever accessible only after solving the sequence."""
    start = _place(session, floor, session.cur["pos"])
    if start is None:
        return set()
    cond = floor._condensation(True)
    side = _NodeSet(cond, cond.reach_super(start, floor._gate_supers(cond, (gate,))))
    return side.keys() & _reach(session, floor)[0].keys()


def in_reach(session: Any, gate: Gate) -> list[Switch]:
    """The switches of this gate on our side of it, the nearest first."""
    from vibqa.play import navguide

    pos = session.cur.get("pos")
    if not pos or not gate.switches:
        return []
    floor = _floor(session, bare=True)
    free = {}
    if floor:
        free = _our_side(session, floor, gate) if gate.ordered else _reach(session, floor)[0]
    rows = [s for s in gate.switches if not s.cell and not _lacks(session.cur, s) and (
        floor and any(i in free for i in floor.stands(s)) or
        not gate.ordered and navguide.own_way(session, s.pos) is not None)]
    return sorted(rows, key=lambda s: math.dist(s.pos, pos))


def _plates_here(session: Any, gate: Gate) -> list[tuple[float, float, float]]:
    """The plates that open this gate, on our side of it, the nearest first."""
    floor = _floor(session, bare=True) if gate.plates else None
    if floor is None or in_reach(session, gate):
        return []
    if gate.ordered:
        free = _our_side(session, floor, gate)
        remaining = gate.plates[_next_plate(session, gate):]
        reached = all(floor.spot(floor.tread(gate, p)) in free for p in remaining)
        return list(remaining[:1]) if reached else []
    free, pos = _reach(session, floor)[0], session.cur["pos"]
    return sorted((p for p in gate.plates if floor.spot(floor.tread(gate, p)) in free),
                  key=lambda p: math.dist(p, pos))


def _step_on(session: Any, plate: tuple[float, float, float]) -> dict[str, Any]:
    """Walk inside this plate's trigger radius. The walk knows of
    walls and corners: rt_life_29 went straight for the first point of the path, against a wall, and gave the
    plate up after six steps (AI-675).

    Between the plates of a sequence she goes straight, where that keeps clear of the ones that undo it. The
    paths of Fort Bulwark lead past one of those, and Urzara lost the count there on every try (AI-969)."""
    from vibqa.play import plates, skills

    pos = session.cur["pos"]
    for gate in here(session):
        if gate.ordered and plate in gate.plates[1:] and gate.radius > plates.TIGHT and all(
                pathside.nearest(pos, plate, reset)[1] > gate.radius + plates.TIGHT for reset in gate.resets):
            walk = plates.cross(session, [plate[:2]])
            if walk["outcome"] != "stuck":
                return {**walk, "outcome": "arrived"} if walk["outcome"] == "crossed" else walk
    zone, by = next(((z, gate) for gate in here(session)
                     for p, z in zip(gate.plates, gate.zones, strict=False) if z and p == plate),
                    (None, None))
    within = min(UPON, zone.within()) if zone else UPON
    for gate in here(session):
        if plate in gate.plates and gate.radius < FIRES:
            within = min(within, gate.radius / 2)
    floor = _floor(session, bare=True) if by else None
    return skills._travel(session, list(floor.tread(by, plate) if floor else plate), within=within)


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
    gate = gate or _against(session, [at for at in met_at if at]) or _faced(session, out)
    if gate is None:
        return None
    _note(session, gate.ref, False)
    return gate


def _faced(session: Any, out: dict[str, Any]) -> Gate | None:
    """The gate that she got stuck before and looks at, whatever is known of it and of the way to the goal.
    The way to a pad in Xedilian ends off the paths, so no gate was on it, and one that counted as open held
    Veyra up nine times."""
    target = _looks_at(session) if out.get("outcome") != "timeout" else None
    return next((gate for gate in here(session) if gate.ref == target and not gate.hole), None)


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


def known_shut(session: Any, goal: Any, seen: tuple[_Floor, Any, frozenset[Gate]] | None = None
               ) -> Gate | None:
    """The gate on the way that has to be opened first. A drawbridge is up until somebody lowers it, and no
    wall tells her so: Shara fell off the edge before one twice, past the handle that lowers it (AI-426).
    `seen`: the shut gates, from whoever asks for many goals at once."""
    if not goal or not (seen := seen or shut_now(session)):
        return None
    floor, start, bars = seen
    if (end := _place(session, floor, goal)) is None:
        return None
    key, kept = (start, end, bars), floor.first
    if key not in kept:
        cond = floor._condensation(True)
        on_supers = {cond.super_of[i]: gate for i, gate in floor.of.items() if gate in bars}
        if cond.super_of[end] in cond.reach_super(start, frozenset(on_supers)):
            first = None
        else:
            first = cond.first_gate(start, end, on_supers)
        if len(kept) > 500:
            kept.clear()
        kept[key] = None if first is None else (
            floor.needed(start, end, set(bars)) or floor.gone(start, end, set(bars)) or first)
    return kept[key]


def _cages_here(session: Any) -> tuple[Gate, ...]:
    levers = getattr(session, "levers", None)
    cell = P.parse_hex_id((getattr(session, "cur", None) or {}).get("cell_id"))
    return levers.cages.get(cell, ()) if isinstance(levers, Levers) else ()


def by_hand(session: Any) -> frozenset[str]:
    """What she opens by using it when it is in her way."""
    levers = getattr(session, "levers", None)
    return levers.by_hand if isinstance(levers, Levers) else frozenset()


def caged(session: Any, goal: Any) -> Gate | None:
    """The cage over this spot, unless she has raised it. Brienne ran past wraiths to the helm of Vahtacen
    twice, stood before it, and heard "wrong floor"."""
    return next((gate for gate in _cages_here(session) if goal
                 and cages.inside(gate.over, goal) and not is_open(session, gate)), None)


def shut_now(session: Any) -> tuple[_Floor, Any, frozenset[Gate]] | None:
    """The paths of this place, the point she is at, and the gates that are shut to her from there."""
    if (floor := _floor(session)) is None or (
            start := _place(session, floor, session.cur["pos"])) is None:
        return None
    walls = _reach(session, floor)[1]

    def shut(gate: Gate) -> bool:
        state = is_open(session, gate)
        return gate in walls or state is False or state is None and not gate.called and (
            _starts_shut(gate) and bool(gate.switches or gate.plates))

    return floor, start, frozenset(gate for gate in dict.fromkeys(floor.of.values()) if shut(gate))


def barred(session: Any, goal: Any, seen: tuple[_Floor, Any, frozenset[Gate]] | None = None) -> Gate | None:
    """The gate that shuts her off from there, when nothing on her side opens it."""
    gate = known_shut(session, goal, seen)
    return gate if gate and not in_reach(session, gate) and not _plates_here(session, gate) else None


def parts(session: Any, pos: Any, spot: Any) -> Gate | None:
    """The shut gate that she, at `pos`, and something near by stand on either side of. One sees through its
    bars, but no blow gets through: rt_life_26 fought a goblin behind one for a minute and a half (AI-662)."""
    near = pos and spot and math.dist(pos[:3], spot[:3]) <= 2 * BARS and here(session)
    floor = _floor(session) if near else None
    for i, gate in floor.of.items() if floor else ():
        at = floor.pts[i]
        if max(math.dist(at, pos), math.dist(at, spot)) > BARS or (
                is_open(session, gate) is not False and (
                    is_open(session, gate) or gate.called or not _starts_shut(gate))):
            continue
        for a, b in itertools.combinations([floor.pts[j] for j in floor.adj[i]], 2):
            way = [b[k] - a[k] for k in (0, 1)]
            size = math.hypot(*way)
            mine, its = (sum((p[k] - at[k]) * way[k] for k in (0, 1)) / (size or 1.0) for p in (pos, spot))
            if size < math.dist(a[:2], at[:2]) + math.dist(b[:2], at[:2]) - WINDS or mine * its >= 0:
                continue  # both are neighbours on one side of it, or she and the other are
            share = mine / (mine - its)
            if math.hypot(*(pos[k] + (spot[k] - pos[k]) * share - at[k] for k in (0, 1))) <= WING:
                return gate
    return None


def way_round(session: Any, goal: Any) -> tuple[Gate, list[list[float]]] | None:
    """In a plane: the shut gate on the short way to `goal`, and the points of the way round it. Urzara stood
    before the bars of the last War Gate with the last fighter behind them, 220 units off, and ran into them
    for five minutes. Round the ring it was 48,000, through nine gates that stood open, and any price for a
    step through the bars was less than that."""
    from vibqa.play import ground

    obs, world = getattr(session, "cur", None), getattr(session, "world", None)
    if not goal or not obs or P.is_interior(obs) or not hasattr(world, "worldspace") or P.parse_hex_id(
            world.worldspace(P.fmt_id(P.parse_hex_id(obs.get("cell_id"))))) == ground.WORLD or not (
            seen := shut_now(session)):
        return None
    floor, start, bars = seen
    if not bars or (end := _place(session, floor, goal)) is None:
        return None
    _, came = floor.ways(start, lambda i: True, stop_at={end})
    short = _steps(came, end)
    if (gate := next((floor.of[i] for i in short if floor.of.get(i) in bars), None)) is None:
        return None
    _, came = floor.ways(start, lambda i: floor.of.get(i) not in bars, stop_at={end})
    steps = _steps(came, end)
    return (gate, [[float(v) for v in floor.pts[i][:3]] for i in steps]) if steps else None


def _steps(came: dict[int, int], end: int) -> list[int]:
    out = [end] if end in came else []
    while out and came[out[-1]] >= 0:
        out.append(came[out[-1]])
    return out[::-1]


def between(session: Any, foe: Any, still: bool = False) -> tuple[bool, dict[str, Any]]:
    """(whether the only way to this enemy leads through a gate that may be shut, what to say when it is).
    `still`: she runs at it and does not get on.

    rt_life_10 stood before a gate for 55 seconds, waiting for a guard behind it to come round, with the lever
    a few steps away (AI-601)."""
    if across(session, foe, lambda gate: is_open(session, gate) is not True) is None:
        gate = parts(session, session.cur.get("pos"), foe) if still else None
        if gate is None or way_round(session, foe) is None:
            return False, {}
        return True, {"blocked_by": gate.ref, "hint": (
            f"The {gate.name} between you is shut, and no blow gets through. An open way leads round to "
            "the other side: go_to this one walks it.")}
    gate = known_shut(session, foe) or (met(session, {"outcome": "stuck"}, foe) if still else None)
    if gate is None or _plates_here(session, gate):  # it opens when she walks there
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
    behind a gate that only the end of the quest opens. rt_life_01 went back to it twelve times (AI-573).
    And every door that opens only with a thing she does not have (AI-697), or that she found locked."""
    return _behind(session) | _shut_themselves(session)


def _shut_themselves(session: Any) -> set[str]:
    from vibqa.play import told as wants

    return wants.shut_doors(session) | {ref for ref in _known(session) if shut_passage(session, ref)}


def only_behind(session: Any, gates: Iterable[str]) -> set[str]:
    """The doors that nothing but these gates shut off."""
    known = _known(session)
    behind = {door for ref in gates for door in known.get(ref, {}).get("doors") or ()}
    return behind - _shut_themselves(session)


def locked_in(session: Any) -> str | None:
    """Why nothing leads out of this building: every way outside is behind a door that she found locked.

    To batch1_good_140 the hall of the Fighters Guild was such a place. Three times the map refused her
    indoors, four times there was "no_route", and nothing said why (AI-948)."""
    shut = _shut_ways_out(session, lambda ref: (
        _known(session)[ref]["passage"] if shut_passage(session, ref) else None))
    return f"every way out of here is locked: {', '.join(list(shut.values())[:4])}" if shut else None


def only_by_force(session: Any, door: str | None) -> bool:
    """Whether this door leads out, and nothing but a picked lock lets her out of this building. The host of
    vanilla_new_knight_053 asked them in by a door that was open from the street and locked from within, and
    went nowhere that day or night."""
    words = _lock_words(session)
    if door not in words:
        return False
    shut = _shut_ways_out(session, lambda ref: None if _lets_her(session, ref) else words.get(ref)) or {}
    return door in shut and (_outside(session, door) or not any(_outside(session, ref) for ref in shut))


def _lock_words(session: Any) -> dict[str, str]:
    """The locks of the doors about her and of those she found shut elsewhere, whether or not she could pick
    them: `_known` leaves out a door that she could."""
    shut = {ref: row["passage"] for ref, row in _known(session).items()
            if "passage" in row and not _stale(session, ref)}
    for row in session.cur.get("nearby") or ():
        if row.get("ft") == 24 and (ref := P.parse_hex_id(row.get("ref"))):
            shut.pop(P.fmt_id(ref), None)
            if row.get("open_state") == 3 and row.get("locked") == 1:
                shut[P.fmt_id(ref)] = _lock_word(row.get("lock_level")) or "locked"
    return shut


def _outside(session: Any, ref: str) -> bool:
    world, door = session.world, session.world._by_ref.get(P.parse_hex_id(ref))
    beyond = world._by_ref.get(door.link) if door is not None else None
    return beyond is not None and (
        beyond.cell not in world._cells or world._cells[beyond.cell].world is not None)


def _shut_ways_out(session: Any, word: Callable[[str], str | None]) -> dict[str, str] | None:
    """The shut doors between her and the open, or None when a way is left."""
    from vibqa.play import floorroute

    world, obs = getattr(session, "world", None), session.cur
    cell = P.parse_hex_id(obs.get("cell_id"))
    if not P.is_interior(obs) or not hasattr(world, "_by_ref") or cell not in getattr(world, "_cells", ()):
        return None
    rooms, shut = [cell], {}
    for room in rooms:
        for door in floorroute._doors_by_cell(world).get(room, ()):
            ref = P.fmt_id(door.ref)
            beyond = world._by_ref.get(door.link)
            if beyond is None:  # a door to one of several places
                return None
            if lock := word(ref):
                shut[ref] = f"{door.name or 'door'} {ref} ({lock})"
            elif _outside(session, ref):
                return None
            elif beyond.cell not in rooms:
                rooms.append(beyond.cell)
    return shut


def _behind(session: Any) -> set[str]:
    from vibqa.play import floorroute

    tell(session)
    if not any(gate.first or is_open(session, gate) is False for gate in here(session)) or (
            not hasattr(world := getattr(session, "world", None), "_by_ref")):
        return set()
    cell, off = floorroute._space(world, P.parse_hex_id(session.cur.get("cell_id"))), {}
    seen = shut_now(session)
    for door in floorroute._doors_by_cell(world).get(cell, ()) if seen else ():
        if (front := floorroute._front(door)) and (gate := barred(session, front, seen)):
            off[P.fmt_id(door.ref)] = gate.ref
    if (floor := _floor(session)) and _place(session, floor, session.cur["pos"]) is not None:
        for gate in dict.fromkeys(floor.of.values()):
            if (row := _known(session).get(gate.ref)) is not None:
                row["doors"] = sorted(door for door, by in off.items() if by == gate.ref)
    pos = (getattr(session, "cur", None) or {}).get("pos")
    off_grid = [g for g in here(session) if g.at and not g.points
                and is_open(session, g) is not True
                and (is_open(session, g) is False or g.first)
                and not in_reach(session, g) and not _plates_here(session, g)]
    if off_grid and pos and (floor := _floor(session, bare=True)) and (
            spot_idx := floor.spot(pos)) is not None:
        ax, ay = floor.pts[spot_idx][:2]
        for door in floorroute._doors_by_cell(world).get(cell, ()):
            dref = P.fmt_id(door.ref)
            if dref in off or not door.pos:
                continue
            dx, dy = door.pos[0] - ax, door.pos[1] - ay
            seg_sq = dx * dx + dy * dy
            if seg_sq < 1.0:
                continue
            for g in off_grid:
                if math.dist(g.at[:2], door.pos[:2]) > 500.0 or abs(g.at[2] - door.pos[2]) > pathside.FLOOR:
                    continue
                t = ((g.at[0] - ax) * dx + (g.at[1] - ay) * dy) / seg_sq
                if 0.05 <= t <= 0.95 and math.hypot(
                        g.at[0] - (ax + t * dx), g.at[1] - (ay + t * dy)) <= BLOCKS:
                    off[dref] = g.ref
                    break
    return set(off)


def doors_behind(session: Any) -> frozenset[int]:
    """The doors that a gate she found shut kept her from, wherever she is now. Out of the chapel, the
    nearest way into the passage of Castle Kvatch is the trap door behind its gate again (AI-872)."""
    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers):
        return frozenset()
    if getattr(session, "cur", None):
        _behind(session)  # she may have found it shut a moment ago
    rows = {ref: row for ref, row in _known(session).items() if row.get("doors")}
    if not rows:
        return frozenset()
    gates = {gate.ref: gate for own in levers.cells.values() for gate in own if gate.ref in rows}
    return frozenset(P.parse_hex_id(door) for ref, gate in gates.items() if is_open(session, gate) is False
                     for door in rows[ref]["doors"])


def coming_down(session: Any, gate: Gate | None) -> int:
    """The frames until this drawbridge lies, or this wall has moved. What works it has been used, so it
    counts as open already."""
    row = _known(session).get(gate.ref) if gate and (gate.hole or gate.slow) else None
    now, then = session.cur.get("world_frame"), (row or {}).get("frame")
    if not row or not row["open"] or not isinstance(now, int) or not isinstance(then, int) or now < then:
        return 0
    return max(0, (LOWER if gate.hole else gate.slow + SWING) * P.SHIM_FPS // 1000 - (now - then))


def settle(session: Any, goal: Any) -> None:
    """Let a drawbridge on the way come down. shara_after_046 used the handle herself, set out 3 seconds
    later and walked off the edge while the bridge was still coming. A lift that carries her has to stand."""
    from vibqa.play import lifts

    lifts.settle(session)
    _let_down(session)
    _until_it_stands(session, across(session, goal))


def _until_it_stands(session: Any, gate: Gate | None) -> int:
    """Wait for a bridge or a wall that still moves. The frames that took."""
    whole = left = coming_down(session, gate)
    while left > 0 and session.cur.get("mode") == 1:
        some = min(left, SWING * P.SHIM_FPS // 1000)
        session.step(P.TurnFile(session.seq, some, False), "lever")
        left -= some
    return whole - left


def below(session: Any, ref: str | None) -> list[float] | None:
    """Where one stands to pull this rope. Its position is on the ceiling, up to 423 above the floor, and no
    walk takes that floor for its goal. Elara pressed against the rock that lay between her and one."""
    rope = next((s for g in here(session) for s in g.switches if s.ref == ref and "Rope" in s.name), None)
    floor = _floor(session, bare=True) if rope else None
    at = floor.beside(rope) if floor else None
    return None if at is None else [float(v) for v in floor.pts[at][:3]]


def before(session: Any, ref: str | None) -> list[float] | None:
    """Where one stands at a gate that is placed far under or over the floor: on the spot that opens it, or
    else in its way. The gates of the Tournament of Ten Bloods sink into the lava, 480 down: Veyra climbed
    after the open one again and again, and heard that nobody gets the others out of there."""
    gate = next((g for g in here(session) if g.ref == ref and g.leaf and g.points and not g.switches), None)
    if gate is None or any(abs(p[2] - gate.leaf[2]) <= pathside.FLOOR for p in gate.points):
        return None
    if not is_open(session, gate) and (plates := _plates_here(session, gate)):
        return list(_floor(session, bare=True).tread(gate, plates[0]))
    return list(min(gate.points, key=lambda p: math.dist(p, session.cur["pos"])))


def come(session: Any, ref: str, walk: dict[str, Any]) -> dict[str, Any]:
    """What a walk to the spot `before` such a gate has led to. The crosshair never finds the gate down there.
    Urzara was sent to the one that opens the way to the last fight, and heard six times that it lies in the
    lava and that nobody gets it out again."""
    gate = next((g for g in here(session) if g.ref == ref), None)
    if walk.get("outcome") != "arrived" or gate is None:
        return walk
    if not is_open(session, gate) and _plates_here(session, gate):
        done = pull(session, gate)
        walk = {**walk, **done, "outcome": "arrived" if done["outcome"] == OVER else done["outcome"],
                **{k: walk[k] + done[k] for k in ("steps", "frames")}}
    return walk if walk["outcome"] != "arrived" else {**walk, "hint": at_gate(session, ref)}


def _let_down(session: Any) -> None:
    """The bridge at the door she came out of begins to move only as she comes. Wait for it once."""
    pos = session.cur.get("pos")
    for gate in here(session) if pos else ():
        row = _known(session).get(gate.ref) if gate.locks and is_open(session, gate) else None
        if row is None or row.get("down"):
            continue
        x, y, z = gate.points[0]
        if math.dist(pos[:2], (x, y)) > SPAN or abs(pos[2] - z) > DECK_DZ:
            continue
        row["down"] = True
        for _ in range(LOWER // SWING):
            if session.cur.get("mode") == 1:
                session.step(P.TurnFile(session.seq, SWING * P.SHIM_FPS // 1000, False), "lever")


def pull(session: Any, gate: Gate) -> dict[str, Any]:
    """Open this gate from here, or say what would."""
    from vibqa.play import locks, navguide, skills
    from vibqa.play.nav import traps

    if gate.locked:
        if not _try_it(session, gate):
            level = (_known(session).get(gate.ref) or {}).get("lock")
            return {"outcome": SHUT, "steps": 0, "frames": 0, "blocked_by": gate.ref, "hint": (
                f"The {gate.name} {gate.ref} on the only way there is locked, and she has no key for it. "
                f"{locks.short_of(session, level, gate.ref)}")}
        walk = skills._go_to(session, gate.ref)
        return walk if walk["outcome"] != "arrived" else {
            **walk, "outcome": "locked_door", "blocked_by": gate.ref,
            "hint": "You are at the locked door on the only way there: activate it and pick it."}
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
            if off := traps.out(session):  # it fires at whoever waits here
                steps, frames = steps + off["steps"], frames + off["frames"]
        _opened(session, gate)
        session.failed_walk = None
        if gate.at:
            walk = navguide.back(session, gate.at)
            steps, frames = steps + walk["steps"], frames + walk["frames"]
        return {"outcome": OVER, "steps": steps, "frames": frames, "used": f"{switch.name} {switch.ref}"}
    for _ in range(2 * len(gate.plates) if gate.ordered else 1):  # once more from the start
        if not (plates := _plates_here(session, gate)):
            break
        count = _next_plate(session, gate)
        plate = plates[0]
        walk = _step_on(session, plate)
        steps, frames = steps + walk["steps"], frames + walk["frames"]
        if session.cur.get("mode") != 1 or walk["outcome"] in navguide.CUT:
            return {**walk, "steps": steps, "frames": frames}
        if gate.ordered and not is_open(session, gate):
            if count <= _next_plate(session, gate) <= gate.plates.index(plate):
                break  # stopped short. After a reset she begins again
            continue
        if walk["outcome"] == "arrived" or is_open(session, gate):
            obs = session.step(P.compile_action({"type": "wait", "ms": SWING}, session.seq), "lever")
            if _stands(session.levers, next((row for row in obs.get("nearby") or () if P.fmt_id(
                    P.parse_hex_id(row.get("ref"))) == gate.ref), {})) == (not gate.first):
                _note(session, gate.ref, False)
                return {"outcome": SHUT, "steps": steps + 1, "blocked_by": gate.ref,
                        "frames": frames + int(obs.get("frames_run") or 0), "hint": UNMOVED.format(gate.name)}
            _opened(session, gate)
            late = _until_it_stands(session, gate)
            session.failed_walk = None
            return {"outcome": OVER, "steps": steps + 1,
                    "frames": frames + late + int(obs.get("frames_run") or 0),
                    "used": "the plate in the floor"}
    return {"outcome": SHUT, "steps": steps, "frames": frames, "blocked_by": gate.ref,
            "hint": _shut(gate, near, next((s for s in gate.switches if _lacks(session.cur, s)), None),
                          bool(near) and skills.given_up(
                              session, near.ref, "ACTI", list(near.pos)) >= skills.TARGET_GIVE_UP)}


def _shut(gate: Gate, near: Switch | None = None, empty: Switch | None = None, vain: bool = False) -> str:
    text = (f"It is under a {gate.name}, which nobody raises by hand. " if gate.over else
            f"The {gate.name} is shut across the only way there. ")
    if gate.once and not gate.plates:
        return f"{text}For {USED_UP}. Leave it for good."
    if near and vain:
        return text + (f"{near.name} {near.ref} opens it, on this side, but every walk to it has failed. "
                       "Another door of this place may lead round to it: survey doors. Else leave it.")
    if near:
        return text + (f"{near.name} {near.ref} opens it, on this side, but the walk to it ended early: "
                       "go_to that ref and activate it.")
    if empty:
        return text + (f"{empty.name} {empty.ref} opens it once a {empty.needs[1]} is put into it, and she "
                       "carries none: find one first.")
    if gate.ordered:
        return text + "Walk over the floor plates in order, avoiding the reset plates."
    if gate.switches:
        name = f"{gate.switches[0].name} {gate.switches[0].ref}"
        return text + (f"{name} opens it, and that is on the other side or out of reach. Another door of "
                       "this place may lead round to it: survey doors. Else leave it.")
    return text + "No lever for it is known here. Look for another way round, or leave it."


def player_inert(session: Any, ref: str, base: int | None = None) -> bool:
    """Whether activating this named ACTI as the player does nothing."""
    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers) or not levers.inert:
        return False
    if base is None:
        rid = P.parse_hex_id(ref)
        world = getattr(session, "world", None)
        rec = (getattr(world, "_by_ref", None) or {}).get(rid) if rid else None
        base = getattr(rec, "base", None)
    return base in levers.inert


def row_note(session: Any, ref: str, base: int | None = None) -> dict[str, Any]:
    """What a switch or a gate in sight is for."""
    levers = getattr(session, "levers", None)
    if not isinstance(levers, Levers):
        return {}
    if ref in levers.drops:
        return {"opens": DROPS}
    if gates := levers.works.get(ref):
        done = _used(session, ref) if gates[0].locks else is_open(session, gates[0])
        switch = next(s for s in gates[0].switches if s.ref == ref)
        needs = {"needs": switch.needs[1], "carried": not _lacks(session.cur, switch)} if (
            switch.needs and not done) else {}
        if not done and (shut := across(session, switch.pos, lambda at: at in gates and _bars(session, at))):
            needs["beyond"] = shut.name  # what it opens keeps her from it: another way, or none
        return {"opens": gates[0].name, **({"used": True} if done else needs)}
    gate = next((g for g in here(session) if g.ref == ref), None)
    if gate is None or is_open(session, gate):
        if gate:
            return {"stands_open": True}
        return {"inert": True} if player_inert(session, ref, base) else {}
    if not gate.switches and not (_bars(session, gate) or gate.first):
        return {"inert": True} if player_inert(session, ref, base) else {}
    if gate.switches:
        return {"opened_by": _by(session, gate.switches[0])}
    return {"no_switch": True, **({"how": _walk_up(session, gate)} if gate.plates else {})}


def _walk_up(session: Any, gate: Gate) -> str:
    """What opens a gate without a switch."""
    if not (plates := _plates_here(session, gate)):
        return "what opens it is out of reach from here" if gate.plates else "no switch for it is known"
    spot = _floor(session, bare=True).tread(gate, plates[0])
    if first := known_shut(session, spot):
        return ("it opens for whoever comes from its other side" if first is gate else
                f"it opens for whoever comes from the far side of the {first.name} {first.ref}")
    return "it opens by itself for whoever walks up to it"


def at_gate(session: Any, ref: str) -> str | None:
    """What there is to do at this gate, or None when it is none. An open one has sunk into the floor, and the
    crosshair never finds it. rt_life_03 stood over one, looked down a dozen times, walked through, turned
    round and looked down once more from the other side (AI-576)."""
    gate = next((g for g in here(session) if g.ref == ref), None)
    if gate is None:
        return None
    if gate.locked:
        return None  # a door: the crosshair finds it, and says what lock it has
    if is_open(session, gate):
        return f"The {gate.name} stands open. There is nothing to use here: go on to what lies behind it."
    for switch in gate.switches:
        if switch.ref == gate.ref:
            # Let go_to aim at the gate itself when the player can operate it.
            return _shut(gate, empty=switch) if _lacks(session.cur, switch) else None
    by = f"{_by(session, gate.switches[0])} opens it" if gate.switches else _walk_up(session, gate)
    return f"A gate is not opened by hand: {by}. If the way is free, go on to what lies behind it."


def needless(session: Any, ref: str | None) -> bool:
    """Whether all that this switch opens stands open: used once more it shuts it."""
    levers = getattr(session, "levers", None)
    gates = levers.works.get(ref) if isinstance(levers, Levers) else None
    if gates and gates[0].locks:
        return _used(session, ref)
    return bool(gates) and all(is_open(session, gate) for gate in gates)


def opens(session: Any, ref: str | None) -> bool:
    """Whether this is a switch with something left to open."""
    levers = getattr(session, "levers", None)
    return isinstance(levers, Levers) and ref in levers.works and not needless(session, ref)


def known(session: Any, ref: str | None) -> bool:
    """Whether this is a switch of a gate, or such a gate."""
    levers = getattr(session, "levers", None)
    return isinstance(levers, Levers) and (ref in levers.works or any(
        gate.ref == ref for gates in levers.works.values() for gate in gates))


def told(session: Any) -> str:
    """The part of this place that a gate still shuts off, and the switch at hand."""
    for gate in here(session):
        if _bars(session, gate) and (rows := in_reach(session, gate)):
            return (f"Part of this place lies behind the {gate.name}. {rows[0].name} {rows[0].ref} opens it: "
                    "go_to that ref and activate it. ")
    return ""
