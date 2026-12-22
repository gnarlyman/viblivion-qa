"""Door chains between the separate floors of interiors.

An interior pathgrid can fall apart into parts that no walk joins: the Kvatch gate's Blood Feast
(0001D0C8) has four, one per stretch of its tower, and the way from one to the next goes out through a
door into another cell (Rending Halls, Corridors of Dark Salvation) and back in higher up. The world index
plans between cells only, so a go_to of a door on another floor of the same cell walked the floor and
returned wrong_floor (sig_p8 stalled on 0001D4F0 for 13 turns, from the floor that holds 0001D580, the
door that climbs). Here each node is one pathgrid part of one cell, and each load door is an edge from the
part in front of it to the part in front of its paired door.
"""
from __future__ import annotations

import heapq
import math
from typing import Any

from vibqa.play.protocol import fmt_id, parse_hex_id

PART_XY = 400.0  # a point this close (xy) to a node of a part, at its level, stands on that part
PART_DZ = 150.0
DOOR_COST = 400.0  # a door costs as much as this much walking: prefer fewer transitions
MAX_DOORS = 8
_CACHE: dict[tuple[str, int], tuple[Any, Any]] = {}  # (kind, id(obj)) -> (obj, value); NavGrid has slots


def _cached(kind: str, obj: Any) -> Any:
    hit = _CACHE.get((kind, id(obj)))
    return hit[1] if hit is not None and hit[0] is obj else None


def _parts(grid: Any) -> list[int]:
    """The part (lowest node index reached) of each node, cached on the grid."""
    cached = _cached("parts", grid)
    if cached is not None and len(cached) == len(grid.pts):
        return cached
    part = [-1] * len(grid.pts)
    for i in range(len(grid.pts)):
        if part[i] >= 0:
            continue
        part[i] = i
        stack = [i]
        while stack:
            for j in grid.adj[stack.pop()]:
                if part[j] < 0:
                    part[j] = i
                    stack.append(j)
    _CACHE[("parts", id(grid))] = (grid, part)
    return part


def part_at(grid: Any, p: list[float] | tuple[float, ...]) -> int | None:
    """The part `p` stands on, or None when no node is near it at its level."""
    if grid is None or not grid.pts or len(p) < 3:
        return None
    best, best_d = None, math.inf
    for i, q in enumerate(grid.pts):
        if abs(q[2] - p[2]) > PART_DZ:
            continue
        d = math.hypot(q[0] - p[0], q[1] - p[1])
        if d < best_d:
            best, best_d = i, d
    if best is None or best_d > PART_XY:
        return None
    return _parts(grid)[best]


def _doors_by_cell(world: Any) -> dict[int, list[Any]]:
    cached = _cached("doors", world)
    if cached is None:
        cached = {}
        for rec in world._by_ref.values():
            if rec.link is not None and rec.link in world._by_ref:
                cached.setdefault(rec.cell, []).append(rec)
        _CACHE[("doors", id(world))] = (world, cached)
    return cached


def _front(rec: Any) -> tuple[float, float, float] | None:
    if rec.approach is not None:
        return tuple(rec.approach[:3])
    return tuple(rec.pos[:3]) if rec.pos is not None else None


def chain(nav: Any, world: Any, cell: int, pos: list[float], goal_cell: int,
          goal: list[float] | tuple[float, ...]) -> list[dict[str, Any]] | None:
    """The doors to take, in order, from `pos` to stand on the part of `goal` (both interior points).

    None when there is no pathgrid to judge by, when `pos` already shares a part with `goal`, or when no
    chain of interior doors joins them."""
    if nav is None or world is None:
        return None
    grid = nav.for_cell(cell)
    goal_grid = nav.for_cell(goal_cell)
    if grid is None or goal_grid is None:
        return None
    start = (cell, part_at(grid, pos))
    target = (goal_cell, part_at(goal_grid, goal))
    if start[1] is None or target[1] is None or start == target:
        return None
    doors = _doors_by_cell(world)
    best: dict[tuple[int, int | None], float] = {start: 0.0}
    heap: list[tuple[float, int, tuple[int, int | None], tuple[float, ...], tuple[Any, ...]]] = [
        (0.0, 0, start, tuple(pos[:3]), ())
    ]
    tie = 0
    while heap:
        cost, _, node, at, path = heapq.heappop(heap)
        if node == target:
            return [_step(world, rec, i == 0, at0) for i, (rec, at0) in enumerate(path)]
        if cost > best.get(node, math.inf) or len(path) >= MAX_DOORS:
            continue
        here = nav.for_cell(node[0])
        for rec in doors.get(node[0], ()):
            front = _front(rec)
            if front is None or here is None or part_at(here, front) != node[1]:
                continue
            other = world._by_ref[rec.link]
            there = nav.for_cell(other.cell)
            landing = _front(other)
            if there is None or landing is None:
                continue  # an exterior or an unmapped cell: not a floor of this building
            nxt = (other.cell, part_at(there, landing))
            if nxt[1] is None:
                continue
            step_cost = cost + math.dist(at, front) + DOOR_COST
            if step_cost < best.get(nxt, math.inf):
                best[nxt] = step_cost
                tie += 1
                heapq.heappush(heap, (step_cost, tie, nxt, landing, (*path, (rec, at))))
    return None


def _step(world: Any, rec: Any, first: bool, at: tuple[float, ...]) -> dict[str, Any]:
    other = world._by_ref[rec.link]
    place = world._cell_name(other.cell) or fmt_id(other.cell)
    step: dict[str, Any] = {"ref": fmt_id(rec.ref), "leads_to": place}
    front = _front(rec)
    if first and front is not None:
        step["dist"] = round(math.dist(at[:2], front[:2]))
        step["dz"] = round(front[2] - at[2])
    return step


def for_target(session: Any, obs: dict[str, Any], target: dict[str, Any] | None) -> dict[str, Any] | None:
    """A door chain to the floor of `target` (a live nearby entry) in the player's own interior cell."""
    nav, world = getattr(session, "nav", None), getattr(session, "world", None)
    cell = parse_hex_id(str(obs.get("cell_id") or obs.get("cell") or ""))
    if nav is None or world is None or cell is None or not target or not obs.get("pos"):
        return None
    ref = parse_hex_id(str(target.get("ref") or ""))
    rec = world._by_ref.get(ref) if ref is not None else None
    goal = _front(rec) if rec is not None and rec.cell == cell else target.get("pos")
    if not goal:
        return None
    steps = chain(nav, world, cell, obs["pos"], cell, goal)
    if not steps:
        return None
    session._floor_route = {"steps": steps, "goal": (cell, part_at(nav.for_cell(cell), goal)), "at": 0}
    return {
        "via_ref": steps[0]["ref"], "via_leads_to": steps[0]["leads_to"],
        "door_chain": steps,
        "hint": "That is on another floor that no walk here reaches. go_to via_ref and activate it, "
                "then follow door_chain door by door: each door's far side is the floor of the next.",
    }


def pending(session: Any, obs: dict[str, Any]) -> list[dict[str, Any]] | None:
    """The doors of the last door_chain still ahead, from the floor the player stands on now.

    The chain is cleared once the player reaches the goal's floor, or stands on no floor the chain uses."""
    route = getattr(session, "_floor_route", None)
    nav, world = getattr(session, "nav", None), getattr(session, "world", None)
    cell = parse_hex_id(str(obs.get("cell_id") or obs.get("cell") or ""))
    if not route or nav is None or world is None or cell is None or not obs.get("pos"):
        return None
    grid = nav.for_cell(cell)
    here = (cell, part_at(grid, obs["pos"])) if grid is not None else (cell, None)
    if here == route["goal"]:
        session._floor_route = None
        return None
    for i in range(route["at"], len(route["steps"])):
        rec = world._by_ref.get(parse_hex_id(route["steps"][i]["ref"]))
        front = _front(rec) if rec is not None else None
        if rec is not None and rec.cell == cell and front is not None and part_at(grid, front) == here[1]:
            route["at"] = i
            return [{"ref": step["ref"], "leads_to": step["leads_to"]} for step in route["steps"][i:]]
    if here[1] is not None:
        session._floor_route = None  # off the chain: a different plan now
    return None
