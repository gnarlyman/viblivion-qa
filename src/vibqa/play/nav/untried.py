"""The doors of a region that she has not been through: where there is still something to find.

A character shut in by a gate of Oblivion went round between two places for an hour, with five towers beside
the way that it had never entered. Nothing said so. A door counts as tried once she has come through it or
its other side, or through another door onto the same floor. Only those count that she gets to by ways she
knows: what lies behind a door nobody has opened is for later. One that does not open now is told apart,
with what it takes.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping, MutableMapping
from typing import Any, NamedTuple

from vibqa.play.nav import Way
from vibqa.play.protocol import fmt_id, parse_hex_id

MOST = 8  # doors told at once
KEPT = 600  # doors in the book: more than a character passes in some twenty dungeons


class Doors(NamedTuple):
    """The nearest first, each as its name and its number."""

    untried: list[str]
    later: list[str]  # and why it does not open now


def note(world: Any, book: MutableMapping[str, Any], came_by: Any, gate: Any) -> None:
    """Called with every decision. `came_by`: the door she stands at after coming through it. `gate`: the one
    she went into Oblivion by. Behind another one the same plane is a new one."""
    passed = book.setdefault("passed", [])
    if gate != book.get("passed_behind"):
        book["passed_behind"] = gate
        passed[:] = [ref for ref in passed if not _behind(world, ref)]
    if came_by and came_by not in passed[-4:]:
        if came_by in passed:
            passed.remove(came_by)
        passed.append(came_by)
        del passed[:-KEPT]


def _behind(world: Any, ref: Any) -> bool:
    door = world._by_ref.get(parse_hex_id(ref))
    return door is not None and bool(world.behind_gate(fmt_id(door.cell)))


def _label(world: Any, door: Any) -> str:
    return f"{world._name(door)} {fmt_id(door.ref)}"


def _firm(plan: Any, cell: int, at: Any) -> tuple[int, Any]:
    """In the water or on a rock no path tells which floor she is on: then it is that of the nearest path."""
    space, part = plan.place(cell, at)
    paths = plan._paths(space) if part is None and at is not None else None
    if paths is None or not len(paths.pts):
        return cell, at
    return cell, tuple(min(paths.pts, key=lambda p: math.dist(p[:3], at[:3]))[:3])


def doors(plan: Any, here: tuple[int, Any], cells: Iterable[Any], book: Mapping[str, Any],
          shut: Mapping[str, str]) -> Doors:
    """`plan`: the atlas. `here`: her cell and where in it she stands. `cells`: the region. `shut`: doors that
    do not open for her now, each with the reason."""
    world = plan.world
    region = {world._space(cell) for cell in map(parse_hex_id, cells) if cell in world._cells}
    passed = {ref for ref in map(parse_hex_id, book.get("passed", ())) if ref in world._by_ref}
    passed |= {world._by_ref[ref].link for ref in passed} & world._by_ref.keys()
    floors = {plan.stand(world._by_ref[ref], out=True)[0] for ref in passed}
    been = {space[:2] for space, _ in floors}
    here = _firm(plan, *here)
    floors.add(plan.place(*here))

    def new(rec: Any) -> bool:
        """Whether this door on the way is one she has not been through. Of a place she was in before the book
        was kept nobody knows by which door."""
        beyond = world._by_ref.get(getattr(rec, "link", None))
        if beyond is None or rec.ref in passed:
            return False
        return world._space(beyond.cell) not in region or world._space(beyond.cell) in been

    rows: dict[Any, tuple[float, int, str]] = {}  # by the floor they lead to
    later = []
    for space in [space for space in plan.doors if space[:2] in region]:
        for door in plan.doors[space]:
            beyond = world._by_ref.get(door.link)
            if beyond is None or door.ref in passed:
                continue
            to = world._space(beyond.cell)
            if to[0] and to[1] not in world.planes:
                continue  # it leads out
            floor = plan.stand(beyond, out=True)[0]
            # Of a place she was in before the book was kept nobody knows which of its floors she saw.
            if floor in floors or to in region and (to not in been or floor[1] is None):
                continue
            if why := shut.get(fmt_id(door.ref)):
                later.append(f"{_label(world, door)}: {why}")
                continue
            way = plan.plan(here, (door.cell, plan.stand(door)[1]))
            if isinstance(way, Way) and not way.unsure and not any(new(rec) for rec, _ in way.steps):
                row = way.cost, door.ref, _label(world, door)
                rows[floor] = min(row, rows.get(floor, row))
    return Doors([label for _, _, label in sorted(rows.values())[:MOST]], later[:MOST])
