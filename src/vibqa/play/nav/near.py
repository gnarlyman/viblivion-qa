"""The path to a spot that one walks to without a door: the points to go by.

One answer for every walk and for what the survey says of it. Along the paths, round a gate that is known to
be shut, down a ledge where only that leads there, and over open land where the paths have an end. None where
the way would be a fall.

What stands in the way within a few steps no path tells. `footing` looks for that on the floor itself."""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any, NamedTuple

from vibqa.play import footing, ground, levers, solid
from vibqa.play import protocol as P
from vibqa.play.nav import Way, ask, walks
from vibqa.play.nav.motor import WAYPOINT_ARRIVE, body_of, can_walk_path, dist_xy, swimming

LAND_GOAL_NODE = 300.0  # a goal this close to a path is on land among paths: price legs off them high
OFF_GRID_LAND = 6.0
FLOATS = 60.0  # what lies this far above the water at most is afloat, or on its floor
GOAL_NODE = 260.0  # path points this near a goal are where its route can end
TO_PATHS = 3500.0  # how far over open land she looks to rejoin a road network
TO_PATHS_APART = 250.0
TO_PATHS_TRIES = 3
BLIND_DROP_MAX = 300.0  # without a path, a goal this far below...
BLIND_DROP_SLOPE = 0.5  # ...and steeper than this drop per unit of ground distance is not walked
BESIDE_GATE = 150.0  # who wants something this near a gate wants the gate
DOORWAY, DOOR_HEIGHT = 110.0, 150.0  # a way that crosses the plane of a door this near to it leads through it
UNSAFE = "No connected path down. Stay on this level and survey for a door across the walkway."


class Near(NamedTuple):
    points: list[list[float]]  # without the goal itself
    round: frozenset[str] = frozenset()  # the shut gates it goes round
    drops: bool = False  # it goes down a ledge, and there may be no way back up


def path(session: Any, grid: Any, obs: dict[str, Any], goal: Sequence[float],
         avoid: list[list[float]] | tuple = (), shut: Mapping[str, Any] | None = None) -> Near | None:
    """The points to go by from where she is. None when that would be a fall. No points: straight there.

    `shut`: gates that do not open for her, each with its spot and the side she met it from."""
    avoid, goal, indoors = list(avoid), [float(v) for v in goal[:3]], P.is_interior(obs)
    if grid is None or in_a_lake(session, obs, goal):
        return None if _falls(obs["pos"], goal, BLIND_DROP_SLOPE) and not swimming(obs) else Near([])
    if around := None if indoors else levers.way_round(session, goal):
        return Near(around[1], frozenset((around[0].ref,)))
    to = to_level(session, grid, obs, goal)
    if indoors and (wet := _through_water(session, grid, obs, to)):
        (here, first), (last, there) = wet
        way = path(session, grid, {**obs, "pos": first or here}, last or there, avoid, shut)
        if way is None:
            return None
        known = [list(p) for p in way.points]
        before, after = ([p] if p and p not in known else [] for p in (first, last))
        return way._replace(points=[*before, *way.points, *after])
    way = _round_gates(grid, obs["pos"], to, avoid, shut or {}) or _down(session, grid, obs, to, avoid)
    if way is None:
        among = indoors or can_walk_path(obs) and (
            not hasattr(grid, "near") or grid.near(to[0], to[1], LAND_GOAL_NODE))
        way = Near(route(grid, from_level(grid, obs), to, avoid, **(
            {"off_factor": OFF_GRID_LAND} if among else {})))
        way = _not_through(grid, obs["pos"], to, avoid, shut or {}, way.points) or way
    if indoors:
        if hasattr(grid, "over_pit") and grid.over_pit(way.points[-1] if way.points else obs["pos"], to):
            return None
        return None if not way.points and _falls(obs["pos"], goal, 0.0) and not swimming(obs) else way
    points, sure = _over_land(session, grid, obs, way.points, goal, avoid)
    if not (sure or swimming(obs)):
        # No path vouches for the first leg and the last one.
        steep = ground.STEEP if points else BLIND_DROP_SLOPE
        ends = [(obs["pos"], points[0]), (points[-1], goal)] if points else [(obs["pos"], goal)]
        if any(_falls(*leg, steep) for leg in ends):
            return None
    return way._replace(points=points)


def in_a_lake(session: Any, obs: dict[str, Any], goal: Sequence[float]) -> bool:
    """She swims outdoors, and what she wants is in the water as well, or nobody knows: straight there. To
    the land she needs a shore. Elara swam at the rock below the door of Infested Mine."""
    if P.is_interior(obs) or can_walk_path(obs):
        return False
    world = getattr(session, "world", None)
    level = getattr(world, "water", lambda cell: None)(obs.get("cell_id"))
    if level is None:
        return True
    goal_level = level
    space = (
        P.parse_hex_id(world.worldspace(P.fmt_id(P.parse_hex_id(obs.get("cell_id")))))
        if hasattr(world, "worldspace")
        else None
    )
    if space is not None and hasattr(world, "water_at"):
        goal_square = (math.floor(goal[0] / ground.CELL), math.floor(goal[1] / ground.CELL))
        goal_level = world.water_at(space, goal_square)
        if goal_level is None or abs(goal_level - level) > 1.0:
            return False
    if goal[2] > goal_level + FLOATS:
        return False
    land = getattr(session, "ground", None)
    pos = obs.get("pos")
    if space is not None and isinstance(land, ground.Ground) and pos:
        far = dist_xy(pos, goal)
        steps = max(1, min(256, math.ceil(far / ground.STEP)))
        for k in range(1, steps):
            x = pos[0] + (goal[0] - pos[0]) * k / steps
            y = pos[1] + (goal[1] - pos[1]) * k / steps
            h = land.height(space, x, y)
            if h is not None and h > goal_level + FLOATS:
                return False
    return True


def route(grid: Any, start: Sequence[float], goal: Sequence[float], avoid: list[list[float]] | tuple = (),
          **kw: Any) -> list[list[float]]:
    """The points of the paths from here to there, without the goal itself."""
    try:
        return grid.route(start, goal, avoid=list(avoid), **kw)[:-1]
    except TypeError:  # a route() without off_factor
        return grid.route(start, goal, avoid=list(avoid))[:-1]


def _falls(here: Sequence[float], there: Sequence[float], slope: float) -> bool:
    """Straight there would be a fall. A lake of lava lies 640 below a ledge with the door beyond it."""
    drop = here[2] - there[2]
    return drop > BLIND_DROP_MAX and drop > slope * dist_xy(here, there)


def _round_gates(grid: Any, here: list[float], goal: list[float], avoid: list[list[float]],
                 shut: Mapping[str, Any]) -> Near | None:
    """Round the gates that are between here and there. The gate itself stays a goal like any other."""
    gates = {ref: point for ref, (point, normal) in shut.items()
             if _side(here, point, normal) > 0 > _side(goal, point, normal)
             and dist_xy(goal, point) > BESIDE_GATE}
    points = grid.detour(here, goal, avoid, list(gates.values())) if gates and hasattr(grid, "detour") else []
    return Near(points, frozenset(gates)) if points else None


def _side(p: Sequence[float], point: Sequence[float], normal: Sequence[float]) -> float:
    return sum((p[i] - point[i]) * normal[i] for i in range(2))


def _not_through(grid: Any, here: list[float], goal: list[float], avoid: list[list[float]],
                 shut: Mapping[str, Any], points: list[list[float]]) -> Near | None:
    """Round the gates that this way goes through, whichever side the goal is on. Veyra stood before the
    locked armory of Vitharn. The nearest path point lay behind its door, and each way began with that."""
    gates = {ref: point for ref, (point, normal) in shut.items()
             if _side(here, point, normal) > 0 and dist_xy(goal, point) > BESIDE_GATE
             and leads_through(here, points, goal, point)}
    more = grid.detour(here, goal, avoid, list(gates.values())) if gates and hasattr(grid, "detour") else []
    return Near(more, frozenset(gates)) if more else None


def leads_through(here: Sequence[float], way: Sequence[Sequence[float]], goal: Sequence[float],
                  door: Sequence[float]) -> bool:
    """Whether the way from here to `goal` by these points crosses the doorway from this side."""
    side = [here[i] - door[i] for i in range(2)]
    points = [here, *way, goal]
    for a, b in zip(points, points[1:], strict=False):
        before, after = (sum((p[i] - door[i]) * side[i] for i in range(2)) for p in (a, b))
        if before > 0 >= after:
            t = before / (before - after)
            at = [a[i] + t * (b[i] - a[i]) for i in range(3)]
            if dist_xy(at, door) <= DOORWAY and abs(at[2] - door[2]) <= DOOR_HEIGHT:
                return True
    return False


def _down(session: Any, grid: Any, obs: dict[str, Any], goal: list[float], avoid: list[list[float]]
          ) -> Near | None:
    """Down from one part of a room to another that no path joins to it. Doors come first."""
    if not hasattr(grid, "descent"):
        return None
    if points := grid.descent(obs["pos"], goal, avoid):
        return Near(points, drops=True)
    if not getattr(grid, "drops", None):
        return None
    way = ask.way(session, obs, P.parse_hex_id(obs.get("cell_id")), goal)
    if not isinstance(way, Way) or way.steps:
        return None
    points = grid.off_ledge(obs["pos"], goal, avoid)
    return Near(points, drops=True) if points else None


def to_level(session: Any, grid: Any, obs: dict[str, Any], goal: list[float]) -> list[float]:
    """Where to plan to. A body in a flooded room rises to the surface, 200 above the paths, and no point of
    them counts as near it any more."""
    level = getattr(getattr(session, "world", None), "water", lambda cell: None)(obs.get("cell_id"))
    if level is None or getattr(grid, "z_tol", None) is None or goal[2] > level + FLOATS:
        return goal
    near = [grid.pts[i][2] for _, i in grid.near(*goal[:2], GOAL_NODE)]
    if not near or any(abs(z - goal[2]) <= grid.z_tol for z in near):
        return goal
    return [*goal[:2], max((z for z in near if z < goal[2]), default=goal[2])]


def _through_water(session: Any, grid: Any, obs: dict[str, Any], goal: list[float]) -> Any:
    """Both ends of a way in a flooded place, where the paths do not lead: ((from, the path point that she
    swims to), (the one that she leaves for the goal, goal)). None where the paths have both ends, or one
    swims straight there. Nobody falls in water, so a point of them that lies in it will do, however deep it
    goes.

    The paths of Nornal end at the pool, and the chest is a thousand units farther in, behind a gate. Veyrala
    was told that no path leads down, and once at the gate found no way out either."""
    level = getattr(getattr(session, "world", None), "water", lambda cell: None)(obs.get("cell_id"))
    if level is None or getattr(grid, "z_tol", None) is None:
        return None
    here = from_level(grid, obs)
    off = [spot[2] < level and not any(
        abs(grid.pts[i][2] - spot[2]) <= grid.z_tol for _, i in grid.near(*spot[:2], GOAL_NODE))
        for spot in (here, goal)]
    wet = [list(p) for p in grid.pts if p[2] < level] if any(off) else []
    first, last = (min(wet, key=lambda p: math.dist(p, spot)) if out and wet else None
                   for spot, out in zip((here, goal), off, strict=True))
    if not (first or last) or all(off) and (
            math.dist(here, goal) <= math.dist(here, first) + math.dist(last, goal)):
        return None
    return (here, first), (last, goal)


def from_level(grid: Any, obs: dict[str, Any]) -> list[float]:
    """Where to plan from. A swimmer in a flooded room is above the paths, too far for them to count as near:
    each new plan would begin with the point behind."""
    pos = list(obs["pos"])
    if body_of(obs).get("swimming") != 1 or getattr(grid, "z_tol", None) is None:
        return pos
    below = [p for _, i in grid.near(*pos[:2], WAYPOINT_ARRIVE * 2.5) if (p := grid.pts[i])[2] <= pos[2]]
    return [*pos[:2], min(below, key=lambda p: math.dist(p, pos))[2]] if below else pos


# Over open land


def _over_land(session: Any, grid: Any, obs: dict[str, Any], way: list[list[float]], goal: list[float],
               avoid: list[list[float]]) -> tuple[list[list[float]], bool]:
    """The points she goes by, with more of them where the straight line to the paths, from their end to the
    goal, or all the way without them, leads over a cliff. Unchanged where the land knows no way either. And
    whether the land is known to bear her on those legs."""
    land, world, pos = getattr(session, "ground", None), getattr(session, "world", None), obs["pos"]
    if not (ground.ON and isinstance(land, ground.Ground) and hasattr(world, "worldspace")):
        return way, False
    space = P.parse_hex_id(world.worldspace(P.fmt_id(P.parse_hex_id(obs.get("cell_id")))))
    dry = hasattr(world, "lava") and world.lava(obs["cell_id"]) is not None
    if space not in ground.WORLDS and not dry:
        return way, False
    if goal[2] < ground.AFLOAT and (land.height(space, *goal[:2]) or 0.0) < ground.DEEP and not dry:
        goal = [*goal[:2], ground.AFLOAT]  # one swims there, and dives. The land's way ends on the water
    joined_road = False
    ramp: list[list[float]] = []
    if not way and grid is not None and not land.clear(space, list(pos[:3]), goal, dry):
        if joined := _to_paths(session, grid, obs, space, goal, avoid, dry):
            ramp, way = joined
            joined_road = True
    points = [list(pos[:3]), *way, goal]
    if not joined_road and (
            _high(land, space, points[-2]) or _on_a_ledge(session, obs, space, points[-2], goal, dry)) and (
            down := _from_below(session, grid, obs, space, goal, avoid, dry)):
        return down, True
    legs = [(points[0], points[1])] if len(points) == 2 else [points[:2], points[-2:]]
    rows, sure = [], True
    for idx, (a, b) in enumerate(legs):
        if idx == 0 and joined_road:
            rows.append(ramp)
            continue
        floors = [land.height(space, *p[:2]) for p in (a, b)]
        on_it = all(_on_land(session, obs, p, h) for p, h in zip((a, b), floors, strict=True))
        if not on_it or land.clear(space, a, b, dry):
            sure &= on_it
            rows.append([])
        elif not rows or len(way) < 2:
            more = land.way(space, [(a, 0.0)], b, avoid, dry)
            sure &= bool(more)
            rows.append(more[1][:-1] if more else [])
        elif more := land.way(space, (starts := _leaves(session, obs, space, points[:-1])), b, avoid, dry):
            # Off the paths where that is best, and not always at their end: that may be a dead end.
            at = next(k for k, p in enumerate(points) if p is starts[more[0]][0])
            if at == 0:
                return more[1][:-1], True
            way = way[:at]
            rows.append(more[1][:-1])
        else:
            sure = False
            rows.append([])
    return [*rows[0], *way, *(rows[1] if len(rows) > 1 else [])], sure


def _to_paths(session: Any, grid: Any, obs: dict[str, Any], space: int, goal: list[float],
              avoid: list[list[float]], dry: bool) -> tuple[list[list[float]], list[list[float]]] | None:
    """When off the path network over open land, rejoin a nearby connected road over the heightfield."""
    land, pos = session.ground, list(obs["pos"][:3])
    if not hasattr(grid, "near") or dist_xy(pos, goal) <= TO_PATHS:
        return None
    if not _on_land(session, obs, pos, land.height(space, *pos[:2])):
        return None
    candidates: list[list[float]] = []
    for _, i in grid.near(pos[0], pos[1], TO_PATHS):
        pt = list(grid.pts[i][:3])
        if any(dist_xy(pt, a) <= ground.AVOID for a in avoid):
            continue
        if any(dist_xy(pt, c) < TO_PATHS_APART for c in candidates):
            continue
        if not _on_land(session, obs, pt, land.height(space, *pt[:2])):
            continue
        candidates.append(pt)
        if len(candidates) >= TO_PATHS_TRIES:
            break
    kw = {"off_factor": OFF_GRID_LAND} if grid.near(goal[0], goal[1], LAND_GOAL_NODE) else {}
    for pt in candidates:
        road = route(grid, pt, goal, avoid, **kw)
        if not road or dist_xy(road[-1], goal) >= dist_xy(pt, goal):
            continue
        joined_way = road if dist_xy(road[0], pt) <= 1.0 else [pt, *road]
        if land.clear(space, pos, pt, dry):
            return [], joined_way
        if ramp := land.way(space, [(pos, 0.0)], pt, avoid, dry):
            return ramp[1][:-1], joined_way
    return None


def _high(land: ground.Ground, space: int, p: Sequence[float]) -> bool:
    """Whether a step off the path is a fall there: on a bridge or a wall."""
    under = land.height(space, *p[:2])
    return under is not None and p[2] - max(under, ground.AFLOAT) > BLIND_DROP_MAX


def _on_a_ledge(session: Any, obs: dict[str, Any], space: int, p: Sequence[float], goal: list[float],
                dry: bool) -> bool:
    """Whether the land's way cannot begin there, and the straight one leads nowhere. The paving before Castle
    Anvil lies 39 above the land. Veyrala walked from it at the wall of the castle, six times."""
    land = session.ground
    return not _on_land(session, obs, p, land.height(space, *p[:2])) and not land.clear(
        space, list(p), goal, dry)


def _from_below(session: Any, grid: Any, obs: dict[str, Any], space: int, goal: list[float],
                avoid: list[list[float]], dry: bool) -> list[list[float]] | None:
    """The way to a goal on the land or the water that the paths come nearest to on a bridge: along them to
    the best place where they lie on the ground, and over the land from there. Veyra stood on the bridge
    1600 above the lake with the door of Vanua in it, and read "no connected path down"."""
    land = session.ground
    if not getattr(grid, "adj", None) or not _on_land(session, obs, goal, land.height(space, *goal[:2])) or (
            at := walks.anchor(grid, obs["pos"])) is None:
        return None
    stuck = {i for p in avoid for _, i in grid.near(p[0], p[1], ground.AVOID)}
    around = walks.follow(grid.pts, grid.adj, at[0], walks.AROUND, shut=stuck)
    leave = [i for i in around if (h := land.height(space, *grid.pts[i][:2])) is not None
             and abs(grid.pts[i][2] - h) <= solid.STEP]
    starts = [(list(grid.pts[i][:3]), ground.PATHS * around[i]) for i in leave]
    more = land.way(space, starts, goal, avoid, dry)
    if not more:
        return None
    path = walks.back(grid.pts, grid.adj, around, leave[more[0]])
    return [*(list(grid.pts[i][:3]) for i in path), *more[1][:-1]]


def _on_land(session: Any, obs: dict[str, Any], p: Sequence[float], land: float | None) -> bool:
    """Whether that spot is on the land itself, and not on a rock, a stair or a bridge over it. The door of
    Infested Mine is on a shelf 92 above the land, and the way over the land ended inside the rock. The land
    knows the sea, and who floats on it is on the land's way too."""
    if land is not None and land < ground.DEEP and abs(p[2] - ground.AFLOAT) <= solid.STEP:
        return True
    if land is None or abs(p[2] - land) >= ground.ON_LAND:
        return False
    if abs(p[2] - land) <= solid.STEP:
        return True
    cache = getattr(getattr(session, "ground", None), "_on_land_floors", None)
    ck = (obs.get("cell_id"), round(p[0]), round(p[1]), round(p[2]))
    if cache is not None and ck in cache:
        floors = cache[ck]
    else:
        floors = footing.floors(session, obs, p)
        if cache is not None:
            if len(cache) >= 512:
                cache.clear()
            cache[ck] = floors
    if not floors:
        return True
    return abs(min(floors, key=lambda z: abs(z - p[2])) - land) <= solid.STEP


def _leaves(session: Any, obs: dict[str, Any], space: int, points: list[list[float]]
            ) -> list[tuple[list[float], float]]:
    """The points of a way along the paths that stand on the land, each with what it costs to be there. The
    paths go round what the land does not know of, so their units count for less."""
    out, far = [], 0.0
    for k, p in enumerate(points):
        far += ground.PATHS * dist_xy(p, points[k - 1]) if k else 0.0
        if _on_land(session, obs, p, session.ground.height(space, *p[:2])):
            out.append((p, far))
    return out
