"""Floors of pressure plates, some of them linked to a trap and some to nothing (AI-491).

The Test of Patience is three such floors. A picture in the scroll at its door shows which plates to tread on.
The mapped path goes straight over the others. Each of those fires darts for 90 health, and life_01 died there
twice."""

from __future__ import annotations

import math
from collections import deque
from typing import Any, NamedTuple

from vibqa.play import protocol as P
from vibqa.play.nav import near as paths

FEW = 6  # plates that make a floor of them
APART = 1.5  # times the distance between two neighbors: farther off it is another floor
TIGHT = 24.0  # how near to the middle of a plate she comes before she turns to the next
OFF_COURSE = 10.0  # degrees: more than that she turns on the spot
WALK = 2.0  # units a frame at a walk, about
MOST_STEPS = 60  # for one plate
NEXT_NODE, LEVEL, CLEAR = 500.0, 90.0, 1.2
LOST = 0.25  # of her health, which ends it


class Plate(NamedTuple):
    pos: tuple[float, float, float]
    reach: float  # her distance at which it fires
    trap: bool


def catalog(placements: dict, parents: dict[int, int], forms: dict, scripts: dict) -> dict[str, dict]:
    """The plates of the game that fire what they are linked to, for the world index."""
    out = {}
    for ref, placed in placements.items():
        spec = forms.get(placed.base)
        reach = scripts.get(spec[2], {}).get("plate") if spec else None
        if not reach or placed.pos is None:
            continue
        parent = placements.get(parents.get(ref))
        behind = forms.get(parent.base) if parent else None
        out[P.fmt_id(ref)] = {"plate": reach, "cell": P.fmt_id(placed.cell), "pos": list(placed.pos),
                              "trap": bool(behind and "effect" in scripts.get(behind[2], {}))}
    return out


def floors(rows: list[Plate]) -> list[list[Plate]]:
    """The groups of neighboring plates where only some are linked to a trap."""
    if len(rows) < FEW:
        return []
    gap = APART * min(math.dist(a.pos, b.pos) for i, a in enumerate(rows) for b in rows[:i])
    left, out = set(range(len(rows))), []
    while left:
        group, todo = [], [left.pop()]
        while todo:
            i = todo.pop()
            group.append(rows[i])
            near = [j for j in left if math.dist(rows[i].pos, rows[j].pos) <= gap]
            left.difference_update(near)
            todo += near
        if len(group) >= FEW and len({p.trap for p in group}) == 2:
            out.append(group)
    return out


def _over(line: list[Any], plates: list[Plate]) -> list[tuple[float, float]]:
    """The points of this way, 20 units apart, at which one of these plates would fire."""
    hits = []
    for a, b in zip(line, line[1:], strict=False):
        n = max(1, math.ceil(math.dist(a[:2], b[:2]) / 20.0))
        for k in range(n + 1):
            p = [u + (v - u) * k / n for u, v in zip(a, b, strict=False)]
            if any(math.dist(p, q.pos) <= q.reach for q in plates):
                hits.append((p[0], p[1]))
    return hits


def crossing(line: list[Any], rows: list[Plate]) -> list[tuple[float, float]] | None:
    """The safe way over the first such floor on this line: a point before it, its plates, a point beyond."""
    met = []
    for group in floors(rows):
        if _over(line, [p for p in group if p.trap]):
            met.append((next(i for i in range(2, len(line) + 1) if _over(line[:i], group)), group))
    if not met:
        return None
    group = min(met, key=lambda m: m[0])[1]
    hits, start = _over(line, group), line[0][:2]  # where the line comes onto this floor and leaves it
    spots = [p.pos[:2] for p in group]
    safe = [p.pos[:2] for p in group if not p.trap]
    pitch = min(math.dist(u, v) for i, u in enumerate(spots) for v in spots[:i])
    (west, east), (south, north) = ((min(v), max(v)) for v in zip(*spots, strict=True))

    def outside(p: tuple[float, float]) -> bool:
        """Beyond the rim. A gap between the plates is a pillar or a hole."""
        rim = pitch / 2
        return not (west - rim <= p[0] <= east + rim and south - rim <= p[1] <= north + rim)

    around = ((pitch, 0.0), (-pitch, 0.0), (0.0, pitch), (0.0, -pitch))
    edges = [(t, p) for t in safe for dx, dy in around if outside(p := (t[0] + dx, t[1] + dy))]
    if min(math.dist(p, start) for p in spots) <= 0.7 * pitch:  # she stands on it
        begins = [(min(safe, key=lambda t: math.dist(t, start)), None)]
    else:
        begins = sorted(edges, key=lambda e: math.dist(e[1], hits[0]))
    for tile, before in begins:
        came: dict[tuple[float, float], Any] = {tile: None}
        todo = deque([tile])
        while todo:
            at = todo.popleft()
            for other in safe:
                if other not in came and math.dist(at, other) <= 1.2 * pitch:
                    came[other] = at
                    todo.append(other)
        ends = [e for e in edges if e[0] in came and math.dist(e[1], hits[-1]) < math.dist(e[1], hits[0])]
        if ends:
            at, beyond = min(ends, key=lambda e: math.dist(e[1], hits[-1]))
            way = [beyond]
            while at is not None:
                way.append(at)
                at = came[at]
            return [*([before] if before else []), *reversed(way)]
    return None


def on_the_way(session: Any, goal: Any) -> list[tuple[float, float]] | None:
    """The crossing of the first trap floor between her and `goal`, or None."""
    from vibqa.play import skills

    obs = getattr(session, "cur", None) or {}
    here = getattr(getattr(session, "world", None), "plates", None) or {}
    rows = here.get(P.fmt_id(P.parse_hex_id(obs.get("cell_id")))) if obs.get("pos") else None
    if not rows or not goal or not getattr(session, "new_game", False):
        return None
    grid = skills.nav_for(session, obs)
    way = paths.route(grid, list(obs["pos"]), list(goal), []) if grid is not None else []
    over = crossing([list(obs["pos"]), *way, list(goal)], rows)
    if over and hasattr(grid, "near"):
        # On to a node of the paths that no plate is near: else the next route begins with one on the floor.
        z = obs["pos"][2]
        traps, near = [p for p in rows if p.trap], (grid.pts[i] for _, i in grid.near(*over[-1], NEXT_NODE))
        node = next((n for n in near if abs(n[2] - z) <= LEVEL and not _over([[*over[-1], z], n], traps)
                     and min(math.dist(n[:2], p.pos[:2]) for p in rows) > CLEAR * rows[0].reach), None)
        over += [(node[0], node[1])] if node else []
    return over


def lead(session: Any, goal: Any) -> dict[str, Any] | None:
    """Cross the trap floors between her and `goal`. None when there are none, else how it ended: "clear" when
    the rest of the way is free of them."""
    from vibqa.play import skills

    steps = frames = 0
    out: dict[str, Any] | None = None
    if getattr(session, "_on_plates", False):
        return None
    session._on_plates = True
    try:
        for _ in range(6):
            way = on_the_way(session, goal)
            if way is None:
                return out and {**out, "outcome": "clear", "steps": steps, "frames": frames}
            z = session.cur["pos"][2]
            out = {"outcome": "arrived"}
            if math.dist(session.cur["pos"][:2], way[0]) > skills.ARRIVE_DIST:
                out = skills.travel(session, [*way[0], z])
                steps, frames = steps + out.get("steps", 0), frames + out.get("frames", 0)
            if out["outcome"] == "arrived":
                out = cross(session, way)
                steps, frames = steps + out["steps"], frames + out["frames"]
            if out["outcome"] != "crossed":
                return {**out, "steps": steps, "frames": frames}
        return {**out, "outcome": "stuck", "steps": steps, "frames": frames}
    finally:
        session._on_plates = False


def cross(session: Any, way: list[tuple[float, float]]) -> dict[str, Any]:
    """Walk from plate to plate, turning on the spot, without running."""
    from vibqa.play import skills, trip

    steps = frames = 0
    hp0, cell = session.cur.get("hp"), session.cur.get("cell_id")

    def done(outcome: str, **extra: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": steps, "frames": frames, **extra}

    for spot in way:
        still = 0
        for _ in range(MOST_STEPS):
            obs = session.cur
            pos = obs["pos"]
            far = math.dist(pos[:2], spot)
            if far <= TIGHT:
                break
            turn = P.bearing_deg(pos, P.yaw_deg_of(obs) or 0.0, [*spot, pos[2]])
            if abs(turn) > OFF_COURSE:
                tf = P.compile_action({"type": "look", "yaw_deg": turn, "pitch_deg": 0.0,
                                       "stop_on_target": False}, session.seq)
            else:
                tf = skills.walk_step(session.seq, turn, run=False, frames=max(6, min(24, int(far / WALK))))
            obs = session.step(tf, "plates")
            steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
            if obs.get("mode", 1) != 1:
                return done("menu_opened")
            if obs.get("cell_id") != cell:
                return done("cell_changed")
            hp = obs.get("hp")
            if isinstance(hp0, (int, float)) and isinstance(hp, (int, float)) and hp < hp0 * (1 - LOST):
                return done("hp_drop", hint="A plate fired. Go on at once: go_to finds the safe ones.")
            if foe := trip.met(session, obs):
                return done("hostile_near", hostile=foe)
            if abs(turn) <= OFF_COURSE:
                still = still + 1 if math.dist(obs["pos"][:2], pos[:2]) < 1.0 else 0
                if still >= 6:
                    return done("stuck")
        else:
            return done("stuck")
    return done("crossed")
