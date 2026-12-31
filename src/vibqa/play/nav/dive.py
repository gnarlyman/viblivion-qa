"""How a swimmer gets to a place under water: through the open water between floors and roofs.

The door of Deepscorn Hollow is at the inner end of a tunnel of rock, 640 below the surface. Its mouth is 330
farther south. Who swims to the spot over the door comes down on the roof, and no path of the game goes there.

A column of the map has room for her between something below and the next thing above. She gets from one to
the next at a height that is open in both.

The same map tells where the nearest air is. vanilla_new_evil_025 swam up under a ledge of Fort Nikel, twice,
and gave up, with the open water 45 beside her."""

from __future__ import annotations

import heapq
import math
from collections.abc import Callable, Sequence
from typing import Any

from vibqa.play import footing, solid
from vibqa.play import protocol as P
from vibqa.play.nav.motor import STUCK_MIN_PROGRESS, dist_xy, submerged, swims, walk_step

Cell = tuple[int, int]
At = tuple[int, int, int]  # a column, and which of its openings

ROOM = 700.0  # units round her and the place that are looked at
SPACE = 40.0  # so far she keeps from floors and roofs where there is room
WIDTHS = (2, 1)  # columns to each side that have to be open: with room to spare, else only her own width
REACHED = 40.0  # units from a point of the way
AT_GOAL = 48.0
STEEPEST = 85.0  # degrees
STILL = 4  # steps without getting nearer: something is there that the map does not have


class Water:
    """Where a swimmer's feet can be, column by column."""

    def __init__(self, ground: solid.Surfaces, wide: int) -> None:
        self.ground, self.wide = ground, wide
        self._open: dict[Cell, list[tuple[float, float]]] = {}

    def open(self, cell: Cell) -> list[tuple[float, float]]:
        if (known := self._open.get(cell)) is not None:
            return known
        g, (i, j), w = self.ground, cell, self.wide
        out: list[tuple[float, float]] = []
        if w <= i < g.n - w and w <= j < g.n - w:
            top = float(g._afloat[i * g.n + j])
            if math.isfinite(top):
                near = [(i + a) * g.n + j + b for a in range(-w, w + 1) for b in range(-w, w + 1)
                        if abs(a) + abs(b) <= w]
                there = sorted(h for c in near for h in g._all[g._first[c]:g._first[c + 1]])
                for low, high in zip(there, [*there[1:], math.inf], strict=True):
                    if (most := min(top, high - solid.BODY)) >= low:
                        out.append((low, most))
        self._open[cell] = out
        return out

    def at(self, p: Sequence[float]) -> At | None:
        """The opening she is in, or the one nearest to that height."""
        cell = self.ground.column(p[0], p[1])
        rows = [(abs(p[2] - _within(p[2], o)), k) for k, o in enumerate(self.open(cell))] if cell else []
        return (*cell, min(rows)[1]) if cell and rows and min(rows)[0] <= solid.BODY else None

    def beside(self, p: Sequence[float]) -> At | None:
        """The nearest opening next to one who is pressed against a wall."""
        near = sorted((math.hypot(a, b), a, b) for a in range(-self.wide, self.wide + 1)
                      for b in range(-self.wide, self.wide + 1) if a or b)
        return next((at for _, a, b in near if (at := self.at(
            [p[0] + a * solid.GRAIN, p[1] + b * solid.GRAIN, p[2]]))), None)

    def clear(self, a: Sequence[float], b: Sequence[float]) -> bool:
        """Whether she can swim straight from one to the other."""
        n = math.ceil(math.dist(a, b) / solid.GRAIN)
        for k in range(1, n):
            x, y, z = (u + (v - u) * k / n for u, v in zip(a, b, strict=True))
            cell = self.ground.column(x, y)
            if cell is None or not any(low - 1.0 <= z <= high + 1.0 for low, high in self.open(cell)):
                return False
        return True

    def way(self, start: Sequence[float], goal: Sequence[float]) -> list[list[float]] | None:
        """The points to go by, the last one at the goal."""
        def there(at: At) -> list[float] | None:
            here = self.open(at[:2])[at[2]]
            end = [*goal[:2], _within(goal[2], here)]
            near = math.dist(self.ground.spot(*at[:2], 0.0)[:2], goal[:2]) <= AT_GOAL
            return end if near and abs(end[2] - goal[2]) <= AT_GOAL else None

        return self._search(start, there, lambda spot: math.dist(spot, goal))

    def air(self, start: Sequence[float]) -> list[list[float]] | None:
        """The points to the nearest place where her head comes out of the water."""
        def there(at: At) -> list[float] | None:
            high = self.open(at[:2])[at[2]][1]
            top = float(self.ground._afloat[at[0] * self.ground.n + at[1]])
            return self.ground.spot(*at[:2], high) if high >= top else None

        return self._search(start, there, lambda spot: 0.0)

    def _search(self, start: Sequence[float], there: Callable[[At], list[float] | None],
                left: Callable[[Sequence[float]], float]) -> list[list[float]] | None:
        """The shortest way to where `there` names an end. `left`: at least so far it still is from a spot."""
        first = self.at(start) or self.beside(start)
        if first is None:
            return None
        z0 = _within(start[2], self.open(first[:2])[first[2]])
        depth: dict[At, float] = {first: z0}
        cost, back, done = {first: 0.0}, {}, set()
        queue = [(0.0, first)]
        while queue:
            _, at = heapq.heappop(queue)
            if at in done:
                continue
            done.add(at)
            z, here = depth[at], self.open(at[:2])[at[2]]
            if (end := there(at)) is not None:
                return self._points(start, at, back, depth, end)
            for a, b in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                cell = at[0] + a, at[1] + b
                for k, room in enumerate(self.open(cell)):
                    if room[0] > here[1] or room[1] < here[0]:
                        continue
                    level = _within(_within(z, _middle(room)), here)
                    to, price = (*cell, k), cost[at] + solid.GRAIN + abs(level - z)
                    if price < cost.get(to, math.inf):
                        cost[to], depth[to], back[to] = price, level, at
                        heapq.heappush(queue, (price + left(self.ground.spot(*cell, level)), to))
        return None

    def _points(self, start: Sequence[float], at: At, back: dict[At, At], depth: dict[At, float],
                goal: list[float]) -> list[list[float]]:
        cells = [at]
        while cells[-1] in back:
            cells.append(back[cells[-1]])
        cells.reverse()
        line = [list(start[:3])]
        for k, c in enumerate(cells):
            after = depth[cells[k + 1]] if k + 1 < len(cells) else goal[2]
            line += [self.ground.spot(c[0], c[1], depth[c]), self.ground.spot(c[0], c[1], after)]
        line.append(goal)
        out, k = [], 0
        while k < len(line) - 1:
            # Not over all of them: a straight stretch is long, and the look back from its end is short.
            k = next((m for m in range(len(line) - 1, k + 1, -1) if self.clear(line[k], line[m])), k + 1)
            out.append(line[k])
        return out


def _within(z: float, room: tuple[float, float]) -> float:
    return max(room[0], min(room[1], z))


def _middle(room: tuple[float, float]) -> tuple[float, float]:
    edge = min(SPACE, (room[1] - room[0]) / 2)
    return room[0] + edge, room[1] - edge


def way(session: Any, obs: dict[str, Any], goal: Sequence[float]) -> list[list[float]] | None:
    """None when there is no map of the place, or no way in it."""
    pos = obs["pos"]
    middle = [(a + b) / 2 for a, b in zip(pos[:3], goal[:3], strict=True)]
    ground = footing._surfaces(session, {**obs, "pos": middle}, dist_xy(pos, goal) / 2 + ROOM, keep=False)
    if ground is None:
        return None
    return next((found for wide in WIDTHS if (found := Water(ground, wide).way(pos, goal))), None)


def to_air(session: Any, obs: dict[str, Any]) -> list[list[float]] | None:
    """The way to the nearest air. None when there is no map of the place, or no air in reach."""
    ground = footing._surfaces(session, obs, ROOM, keep=False)
    if ground is None:
        return None
    return next((found for wide in WIDTHS if (found := Water(ground, wide).air(obs["pos"]))), None)


def along(session: Any, points: list[list[float]], up: bool = False) -> tuple[dict[str, Any], int, int]:
    """Swim by these points: the last look, the steps and the frames. Ends early when her air does. `up`: they
    lead to the air, and nothing is won by an early end."""
    from vibqa.play import breath

    obs, steps, frames, left = session.cur, 0, 0, list(points)
    near, still = math.inf, 0
    while left and obs.get("mode") == 1 and (swims(obs) or submerged(obs)):
        pos, to = obs["pos"], left[0]
        gap = math.dist(pos[:3], to)
        if gap <= REACHED:
            left.pop(0)
            near, still = math.inf, 0
            continue
        still = still + 1 if gap > near - STUCK_MIN_PROGRESS else 0
        rest = gap + sum(math.dist(a, b) for a, b in zip(left, left[1:], strict=False))
        if still >= STILL or not up and breath.ends(session, obs, left=rest):
            break
        near, flat = min(near, gap), dist_xy(pos, to)
        pitch = max(-STEEPEST, min(STEEPEST, math.degrees(math.atan2(pos[2] - to[2], max(flat, 1.0)))))
        bearing = P.bearing_deg(pos, P.yaw_deg_of(obs) or 0.0, to) if flat > STUCK_MIN_PROGRESS else 0.0
        obs = session.step(walk_step(session.seq, bearing, pitch - (P.pitch_deg_of(obs) or 0.0)), "walk")
        steps += 1
        frames += int(obs.get("frames_run", 0))
    return obs, steps, frames
