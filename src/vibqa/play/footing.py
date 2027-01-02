"""The way out of a place where the mapped path does not go on under her feet (AI-648).

`rt_shara_36` followed a path in Oblivion to the foot of a rock that rises 106 units there, steeper than
anybody can walk. `rt_life_22` ran for minutes against a block of stone, 88 high, that lies across a path,
and before that at a rock face with the path 700 above it: a fight had taken it off the edge. The walks' ways
out of a corner were tried blindly. Here the surfaces around her are looked at (`solid`), and she walks, jumps
and drops to where the path goes on, or to another path when there is no way back up to hers.
"""

from __future__ import annotations

import math
import time
from collections.abc import Sequence
from typing import Any

import numpy as np

from vibqa.play import climb, floorroute, lava, navgrid, solid, trip
from vibqa.play import protocol as P
from vibqa.play.nav import cleared, motor
from vibqa.play.state.memory import world_memory

REACH = (1000.0, 2000.0)  # units to each side: first the near surroundings
ASHORE = 3000.0  # and so far from the water, when no nearer way leads out of it. That look takes five seconds
CLOSE = 20.0  # she stands at a point
LEVEL = 60.0  # and at its height
PACE = 5.0  # units a frame at a run
STILL = 6.0  # less than this in a step is none
SPARE = 3  # such steps before a point is given up
HOP = 34.0  # higher than this she jumps
ON_PATH = 150.0, 100.0  # so near to a path, over the ground and in height, she is on it
BEYOND = 80.0  # to go down an edge she walks on past it
ON_GROUND, LANDING = 12.0, 24  # units, and frames until she is down again
LANDINGS, A_JUMP = 4, 100  # so often at most, and frames that one lasts
MAPPED = 0.7  # what a unit along her path counts: people walk there
OTHER_PART = 3000.0  # as if this much farther: a path that does not lead to where she wants to go
LOST_UP, LOST_STEEP = 150.0, 1.0
SAME, SERIES = 120.0, 2  # so often at one place, on the way to one side, within `WITHIN` steps
LOOKS = 3  # and each time so many ways, when she does not get through
AHEAD = 24.0  # what holds her up is this far in front of her
FAR = 160.0  # over the ground: with a run she is still 75 up there
FIRST_LEG = 150.0  # a shorter one to the path is left to the walk
LEG, ROOM, SHORT = 650.0, 200.0, 60.0  # so much of a stretch is looked at, so far to its sides
ASIDE, MORE = 1.6, 200.0  # a way round may be so much longer
AGAIN, WITHIN = 4, 300  # and she looks so often at one stretch within so many steps
AROUND, BESIDE, BACK_UP = 2500.0, 500.0, 90.0  # round to a foe: so far, so far to the sides, no deeper drop
OVER, GOT_ON = 130.0, 45.0  # over what lies in the way: down so far on, and it has to bring this much
RUN_UPS: tuple[tuple[tuple[int, str | None], ...], ...] = (
    ((8, None),), ((8, "left"), (8, "right")))  # frames back and a step aside, by the look
# Down from a place with no other way: the ring halfway up a tower of Oblivion lies 547 over the floor. One
# fall of 633 took 27 health (batch1_good_080, AI-867).
FARTHER, HEALTHY = 590.0, 100.0
UNDER, SPACE = 250.0, 40.0  # so far ahead a swimmer looks for the opening, and keeps so far from its edges
KIND = "footing"
_ROUND = (0, 0), (1, 0), (0, 1), (-1, 0), (0, -1), (.7, .7), (.7, -.7), (-.7, .7), (-.7, -.7)
WIDTH = 40.0  # from the middle of somebody to the spots round them that are avoided: two bodies need 56 units


def _dives(session: Any, obs: dict[str, Any]) -> bool:
    """She is under water, and not only with her head for a moment as she passes below a rock on a lake."""
    if not motor.submerged(obs) or P.is_interior(obs):
        return motor.submerged(obs)
    level = getattr(getattr(session, "world", None), "water", lambda cell: None)(obs.get("cell_id"))
    return level is None or obs["pos"][2] < level - lava.AFLOAT - solid.STEP


def _in_water(session: Any, obs: dict[str, Any], at: list[float]) -> bool:
    """She swims or wades outdoors."""
    level = getattr(getattr(session, "world", None), "water", lambda cell: None)(obs.get("cell_id"))
    return level is not None and at[2] < level and not P.is_interior(obs)


def _under_way(session: Any, obs: dict[str, Any]) -> bool:
    """She goes over a floor of the map: on her feet, or over the water of a lake with her head in the air."""
    return motor.can_walk_path(obs) or not (P.is_interior(obs) or _dives(session, obs))


def lost(obs: dict[str, Any], to: list[float]) -> bool:
    """The next point of her path lies far above or below, and nearly straight: she is off the path."""
    pos = obs["pos"]
    up = abs(to[2] - pos[2])
    return up > LOST_UP and up > LOST_STEEP * math.dist(pos[:2], to[:2])


def feet(session: Any, obs: dict[str, Any]) -> list[float]:
    """Where she comes down when she is in the middle of a jump, else where she is. She jumps as she runs, 180
    units high by now, and 28 of 44 looks at the ground that began in the air were for a path that she was on
    (AI-914). Whoever is up there for longer than a jump lasts stands on something."""
    pos, now, land = obs["pos"], obs.get("world_frame"), getattr(session, "ground", None)
    if land is None or not isinstance(now, int) or not obs.get("cell_id") or P.is_interior(obs):
        return pos
    space = P.parse_hex_id(session.world.worldspace(P.fmt_id(P.parse_hex_id(obs["cell_id"]))))
    floor = land.height(space, pos[0], pos[1]) if space else None
    memory = world_memory(session)
    if floor is None or pos[2] - floor <= ON_GROUND:
        memory.aloft = None
        return pos
    since, asked = memory.aloft or (now, now)
    if not 0 <= now - asked <= A_JUMP / 2:  # not asked for a while: that was another jump
        since = now
    memory.aloft = since, now
    return [pos[0], pos[1], floor] if now - since <= A_JUMP else pos


def off(session: Any, obs: dict[str, Any], to: list[float]) -> bool:
    """`lost`, judged from the ground under her."""
    return lost(obs, to) and lost({"pos": feet(session, obs)}, to)


def _afloat(world: Any, space: int | None, cell: int, pos: list[float], reach: float) -> Any:
    """How high the feet of a swimmer are round there, column by column: every cell has a water of its own."""
    if space is None:
        level = world.water(P.fmt_id(cell)) if hasattr(world, "water") else None
        return None if level is None else level - lava.AFLOAT
    if not hasattr(world, "water_at"):
        return None
    x, y = solid.middles(pos, reach)
    levels: dict[tuple[int, int], float] = {}
    rows = [[(int(a), int(b)) for b in y // navgrid.CELL] for a in x // navgrid.CELL]
    for square in {square for row in rows for square in row}:
        level = world.water_at(space, square)
        levels[square] = -math.inf if level is None else level - lava.AFLOAT
    return np.array([[levels[square] for square in row] for row in rows])


def _surfaces(session: Any, obs: dict[str, Any], reach: float, keep: bool = True) -> solid.Surfaces | None:
    """The map of what is around her. One is kept while she is near its middle."""
    placed, world = cleared.standing(session), getattr(session, "world", None)
    if placed is None:
        return None
    space = None if P.is_interior(obs) else P.parse_hex_id(
        world.worldspace(P.fmt_id(P.parse_hex_id(obs["cell_id"]))))
    hot = lava.level(session, obs)
    place, pos = (space or obs["cell_id"], reach, hot), obs["pos"]
    kept = world_memory(session).ground_map
    if keep and kept and kept[0] == place and math.dist(kept[1][:2], pos[:2]) < reach / 4 and abs(
            kept[1][2] - pos[2]) < 500.0:
        return kept[2]
    ground = solid.surfaces(placed, getattr(session, "ground", None), space, P.parse_hex_id(obs["cell_id"]),
                            pos, reach, -math.inf if hot is None else hot - lava.WADE,
                            swim=None if hot is not None else _afloat(
                                world, space, P.parse_hex_id(obs["cell_id"]), pos, reach),
                            deadly=[*(getattr(world, "deadly", None) or {}).get(
                                P.fmt_id(P.parse_hex_id(obs["cell_id"])), ()),
                                *(() if space else solid.pits(placed, P.parse_hex_id(obs["cell_id"])))])
    if keep:
        world_memory(session).ground_map = place, [float(v) for v in pos[:3]], ground
    return ground


def floors(session: Any, obs: dict[str, Any], spot: Sequence[float]) -> list[float]:
    """How high one can stand at a spot under the same sky. Empty when nothing is known of it."""
    ground = _surfaces(session, {**obs, "pos": [float(v) for v in spot[:3]]}, 4 * solid.GRAIN, keep=False)
    return [] if ground is None else ground.heights(spot[0], spot[1])


def in_reach(session: Any, cell: int, spot: Sequence[float]) -> bool:
    """Whether she can stand, or swim, where her hand gets to that spot under the open sky. True when nothing
    is known of it."""
    from vibqa.play import skills

    ground = _surfaces(session, {"cell_id": P.fmt_id(cell), "cflags": 0, "pos": [float(v) for v in spot[:3]]},
                       skills.BLOCKED_REACH, keep=False)
    return ground is None or any(
        math.dist((*ground.spot(c // ground.n, c % ground.n, 0.0)[:2], h + skills.EYE_HEIGHT), spot[:3])
        <= skills.BLOCKED_REACH for c, heights in ground.floors.items() for h in heights)


def ahead(session: Any, obs: dict[str, Any], wps: list[list[float]]) -> list[list[float]]:
    """The points round what stands in the next stretch of her path, before she walks it (AI-689).

    The path cuts a corner now and then, and she does so at each point of it, from 120 units away. At the
    World Breaker that led `rt_life_36` along the wrong side of the rail of the stairs, twenty times."""

    pos = obs.get("pos")
    if not wps or not pos or not obs.get("cell_id") or len(wps[0]) < 3 or not _under_way(session, obs) or (
            cleared.standing(session) is None):
        return []
    at, to = [float(v) for v in pos[:3]], [float(v) for v in wps[0][:3]]
    far = math.dist(at[:2], to[:2])
    memory = world_memory(session)
    kept = memory.stretch
    same = kept and kept[0] == (obs["cell_id"], to)
    if far < SHORT or same and (kept[2] or math.dist(kept[1], at[:2]) < LEG - ROOM):
        return []
    memory.stretch = (obs["cell_id"], to), at[:2], far <= LEG
    share = min(1.0, LEG / far)
    middle = [at[k] + (to[k] - at[k]) * share / 2 for k in range(3)]
    need = far * share / 2 + ROOM
    space = None if P.is_interior(obs) else P.parse_hex_id(
        session.world.worldspace(P.fmt_id(P.parse_hex_id(obs["cell_id"]))))
    hot = lava.level(session, obs)
    place = (space or obs["cell_id"], hot)
    kept = world_memory(session).ground_map
    if (
        kept
        and kept[0][0] == place[0]
        and kept[0][2] == place[1]
        and abs(kept[1][2] - middle[2]) < 500.0
        and max(abs(middle[0] - kept[1][0]), abs(middle[1] - kept[1][1])) + need <= kept[0][1]
    ):
        ground = kept[2]
    else:
        ground = _surfaces(session, {**obs, "pos": middle}, max(REACH[0], need), keep=True)
    if ground is None:
        return []
    if share < 1.0:
        to = [at[k] + (to[k] - at[k]) * share for k in range(3)]
        to[2] = min(ground.heights(*to[:2]), key=lambda h: abs(h - to[2]), default=math.inf)
    if ground.clear(at, to) is not False:
        return []
    looks = memory.looks
    first, n = looks.get((obs["cell_id"], *to), (session.seq, 0))
    if session.seq - first > WITHIN:
        first, n = session.seq, 0
    looks[obs["cell_id"], *to] = first, n + 1
    found = ground.ways(at, [to], ASIDE * far * share + MORE) if n < AGAIN else {}
    if not found or any(hop for _, hop in found[0][1]):
        return []
    way = [p for p, _ in found[0][1] if math.dist(p[:2], at[:2]) > CLOSE]
    way = way[:-1] if share == 1.0 else way
    long = sum(math.dist(a[:2], b[:2]) for a, b in zip([at, *way], [*way, to], strict=True))
    if not way or long > ASIDE * far * share + MORE:
        return []
    cell, points = memory.round or (None, ())
    memory.round = obs["cell_id"], {*(points if cell == obs["cell_id"] else ()), *map(tuple, way)}
    memory.stretch = (obs["cell_id"], way[0]), at[:2], True
    trip.because(session, "goes round what stands in the way")
    return way


def around(session: Any, obs: dict[str, Any], goal: list[float], most: float = AROUND) -> list[list[float]]:
    """The points to walk by to somebody behind what stands between them (AI-696). Empty when nothing solid
    is between, or no such way is known."""
    return over_floor(session, obs, goal, most) or []


def over_floor(session: Any, obs: dict[str, Any], goal: list[float], most: float = AROUND
               ) -> list[list[float]] | None:
    """The points to walk by to somebody over the floor itself, without a jump or a drop she can't come back
    up. Empty when it is straight there, and None when no such way is known."""
    pos = obs.get("pos")
    if not pos or not goal or not obs.get("cell_id") or cleared.standing(session) is None:
        return None
    at, to = [float(v) for v in pos[:3]], [float(v) for v in goal[:3]]
    far = math.dist(at[:2], to[:2])
    if far > most:
        return None
    ground = _surfaces(session, {**obs, "pos": [(a + b) / 2 for a, b in zip(at, to, strict=True)]},
                       far / 2 + BESIDE, keep=False)
    if ground is None or (straight := ground.clear(at, to)) is None:
        return None
    if straight:
        return []
    found = ground.ways(at, [to], most, fall=BACK_UP, leaps=False)
    return [p for p, _ in found[0][1] if math.dist(p[:2], at[:2]) > CLOSE] if found else None


def opening(session: Any, obs: dict[str, Any], to: list[float]) -> float | None:
    """How high the feet of a swimmer who is held up have to be to get on towards that point of her path. None
    when nothing over or under her is in the way.

    At Fort Magia the path runs through a flooded tunnel, 40 units below one who floats before it. In a well
    at Cheydinhal it begins 440 deep, just under an arch. A roof that just clears her head on the map is in
    the way too: an arch over a pool, 119 above her feet, held vanilla_new_good_024 for three minutes.

    So every passage is followed that has room for her from here on. Over a thin arch in Nornal there was room
    as well, but higher than a swimmer floats, and Veyrala was sent up instead of under it."""
    pos, far = obs["pos"], math.dist(obs["pos"][:2], to[:2])
    ground, ways = _surfaces(session, obs, REACH[0]), [(-math.inf, math.inf)]
    if ground is None:
        return to[2] if to[2] < pos[2] - HOP else None
    look = min(far, UNDER) / far if far else 0.0
    top = _afloat(getattr(session, "world", None), None, P.parse_hex_id(obs.get("cell_id")), pos, 0.0)
    for n in range(math.ceil(min(far, UNDER) / solid.GRAIN) + 1):
        x, y = (pos[k] + (to[k] - pos[k]) * min(look, n * solid.GRAIN / (far or 1.0)) for k in (0, 1))
        ways = [(low, high) for a, b in ways for floor, roof in ground.rooms(x, y)
                if (high := min(b, roof)) - (low := max(a, floor)) >= solid.BODY - 8.0
                and (top is None or low <= top)]
    if not ways or any(low <= pos[2] and pos[2] + solid.BODY + SPACE <= high for low, high in ways):
        return None
    depths = []
    for low, high in ways:
        edge = min(SPACE, max(0.0, (high - low - solid.BODY) / 2))
        depths.append(max(low + edge, min(to[2], high - solid.BODY - edge)))
    return min(depths, key=lambda z: abs(z - to[2]))


def exact(session: Any, wps: list[list[float]]) -> bool:
    """The next point leads round something: she has to come near it."""
    points = (world_memory(session).round or (None, ()))[1]
    return bool(wps) and tuple(wps[0]) in points


def _on_path(grid: Any, pos: list[float]) -> bool:
    return any(abs(p[2] - pos[2]) <= ON_PATH[1] for _, p in climb.spots(grid, pos, ON_PATH[0]))


def astray(session: Any, grid: Any, obs: dict[str, Any], wps: list[list[float]], goal: list[float]) -> bool:
    """She is off the paths, and cannot walk straight to where they begin for her. Asked at every pace, looked
    at once in a place.

    The way on starts at the node nearest over the ground, which may be behind a rock or on a ledge overhead.
    After a fight `rt_life_22` stood 30 units from such a one, 700 below it."""

    pos, to = obs.get("pos"), wps[0] if wps else goal
    if not pos or not obs.get("cell_id") or len(to) < 3 or grid is None or not hasattr(grid, "near"):
        return False
    seen = world_memory(session).strayed
    if any(cell == obs["cell_id"] and math.dist(p, pos[:3]) < SAME for cell, p in seen):
        return False
    if math.dist(pos[:2], to[:2]) < FIRST_LEG or not _under_way(session, obs) or any(
            _on_path(grid, at) for at in (pos, feet(session, obs))):
        return False
    seen.append((obs["cell_id"], [float(v) for v in pos[:3]]))
    if _over(session, obs, obs) or (ground := _surfaces(session, obs, REACH[0])) is None:
        return False
    if max(abs(to[k] - pos[k]) for k in (0, 1)) >= REACH[0] - 50.0:
        return False
    return ground.clear(pos, to) is False


def _ends(grid: Any, pos: list[float], wps: list[list[float]], goal: list[float], reach: float
          ) -> list[tuple[list[float], float]]:
    """Where she would like to come out, each with what is left to go from there: on along her path. When she
    is not on one, any will do."""
    left, out, after = 0.0, [], None
    for p in [goal, *reversed(wps)]:
        left += MAPPED * math.dist(p[:3], after[:3]) if after else 0.0
        after = p
        if max(abs(p[0] - pos[0]), abs(p[1] - pos[1])) < reach:
            out.append(([float(v) for v in p[:3]], left))
    if grid is None or not hasattr(grid, "near") or _on_path(grid, pos):
        return out
    part = floorroute._parts(grid)
    near = grid.near(wps[-1][0], wps[-1][1], 200.0) if wps else grid.near(goal[0], goal[1], 600.0)
    mine = part[near[0][1]] if near else None
    out += [([float(v) for v in grid.pts[i][:3]], 600.0 + 1.4 * math.dist(grid.pts[i][:3], goal[:3])
             + (0.0 if part[i] == mine else OTHER_PART)) for _, i in grid.near(pos[0], pos[1], reach)]
    return out


def _in_air(ground: solid.Surfaces, at: list[float]) -> bool:
    return all(abs(h - at[2]) > ON_GROUND for h in ground.heights(at[0], at[1]))


def stands(session: Any, obs: dict[str, Any]) -> bool:
    """Her feet are on a floor. Chest-deep in a flooded pit they are, though the game says that she swims."""
    ground = _surfaces(session, obs, REACH[0])
    return ground is not None and not _in_air(ground, obs["pos"])


def _over(session: Any, obs: dict[str, Any], begin: dict[str, Any]) -> bool:
    from vibqa.play import skills

    return obs.get("mode") != 1 or not obs.get("pos") or _dives(session, obs) or bool(
        skills._entered_other_space(obs, begin.get("cell_id"), P.is_interior(begin))
        or skills._hostiles(obs, skills.HOSTILE_NEAR))


def _reach(session: Any, to: list[float], last: list[float], out: dict[str, Any],
           track: list[list[float]]) -> bool:
    """Walk to that point from the last one, over an edge too. False when she does not get there. `track` gets
    the spots she was at."""
    from vibqa.play import skills

    begin, still = session.cur, 0
    for _ in range(int(math.dist(session.cur["pos"][:2], to[:2]) / 30.0) + 8):
        obs = session.cur
        pos = obs["pos"]
        far, down = math.dist(pos[:2], to[:2]), last[2] - to[2] > HOP
        if far <= (BEYOND if down else CLOSE) and pos[2] - to[2] <= (HOP if down else LEVEL):
            return to[2] - pos[2] <= LEVEL
        aim = to
        if down and pos[2] - to[2] > HOP:
            wide = math.dist(last[:2], to[:2]) or 1.0
            aim = [to[k] + (to[k] - last[k]) / wide * BEYOND for k in (0, 1)]
            far += BEYOND
        turn = P.bearing_deg(pos, P.yaw_deg_of(obs) or 0.0, aim)
        frames = max(3, min(skills.STEP_FRAMES, round(far / PACE)))
        level = -(P.pitch_deg_of(obs) or 0.0)
        after = session.step(
            skills.walk_step(session.seq, turn, level, run=down or far > 90.0, frames=frames), KIND
        )
        out["steps"] += 1
        out["frames"] += int(after.get("frames_run") or 0)
        track.append(after.get("pos") or pos)
        if _over(session, after, begin):
            out["over"] = True
            return False
        if abs(turn) <= skills.WALK_MAX_BEARING and math.dist(after["pos"][:3], pos[:3]) < STILL:
            still += 1
            if still >= SPARE:
                return False
        else:
            still = 0
    return False


def _slid_off(ground: solid.Surfaces, last: list[float], to: list[float], track: list[list[float]]
              ) -> list[list[float]]:
    """The spots of a leg she was pushed off, from where she left it to beside where she ended.

    She slides along a rock, or falls off a slope. Where she ends up tells nothing about the leg:
    batch1_good_009 went back to the same one five times. In 61 of 257 second looks it was the same leg
    again, and she had ended 40 units beside it (AI-774)."""
    leg = ground.along(last, to)
    beside = [min(range(len(leg)), key=lambda k: math.dist(leg[k][:2], p[:2])) for p in track]
    on = [math.dist(leg[k][:2], p[:2]) <= solid.GRAIN and abs(leg[k][2] - p[2]) <= LEVEL
          for k, p in zip(beside, track, strict=True)]
    if on[-1]:
        return []  # what holds her up is in front of her
    left = max((k for k, still in zip(beside, on, strict=True) if still), default=0)
    return leg[left + 1:max(left, beside[-1]) + 1 + math.ceil(AHEAD / solid.GRAIN)]


def _follow(session: Any, at: list[float], way: list[list[float]], out: dict[str, Any],
            begin: dict[str, Any], ground: solid.Surfaces | None = None,
            off: list[list[float]] | None = None) -> list[float] | None:
    """Go that way. None when she is there, else the spot she did not get past. `off` gets the spots of the
    way she was pushed off, as `ground` shows them."""
    for last, to, then in zip([at, *way], way, [*way[1:], None], strict=False):
        pos = session.cur["pos"]
        if to[2] - pos[2] > HOP and math.dist(pos[:2], to[:2]) <= FAR and motor.can_walk_path(session.cur):
            hop = climb.onto(session, to, then)
            out["steps"] += hop["steps"] if hop else 0
            out["frames"] += hop["frames"] if hop else 0
            if _over(session, session.cur, begin):
                out["over"] = True
            if hop is None or hop["outcome"] != "climbed" or out.get("over"):
                out["missed"] = True
                return to
        elif not _reach(session, to, last, out, track := [pos]):
            if off is not None and ground is not None:
                off += _slid_off(ground, last, to, track)
            now, far = session.cur.get("pos") or pos, math.dist(pos[:2], to[:2]) or 1.0
            return [now[k] + (to[k] - now[k]) / far * min(far, AHEAD) for k in (0, 1)] + [now[2]]
    return None


def _over_it(session: Any, ground: Any, stop: list[float], look: int, out: dict[str, Any],
             begin: dict[str, Any]) -> bool:
    """Jump over what holds her up where the map has free floor: rubble, a barrel, a body. No map shows what
    lies about loose. Three looks at the ground in a row ended at the same spot in 75 of 105 such cases.
    rt_life_51 pushed against a boulder of a cave-in until it gave up, with the way out before its eyes
    (AI-752)."""
    pos = session.cur["pos"]
    wide = math.dist(pos[:2], stop[:2])
    if look >= len(RUN_UPS) or abs(stop[2] - pos[2]) > ON_GROUND or not wide:
        return False
    ux, uy = (stop[0] - pos[0]) / wide, (stop[1] - pos[1]) / wide
    if any(all(abs(h - pos[2]) > BACK_UP for h in ground.heights(pos[0] + ux * far, pos[1] + uy * far))
           for far in (0.5 * OVER, OVER, 1.3 * OVER)):
        return False  # a wall, or nothing to come down on
    spot, got = [pos[0] + ux * OVER, pos[1] + uy * OVER, pos[2]], False
    for back, side in RUN_UPS[look]:
        session.step(climb._hop(session, session.cur, spot, back, side), KIND)
        out["steps"] += 1
        out["frames"] += int(session.cur.get("frames_run") or 0)
        if not _over(session, session.cur, begin):
            climb._land(session, spot, out)
        if _over(session, session.cur, begin):
            out["over"] = True
            break
        if motor.swims(session.cur):
            break
        now = session.cur["pos"]
        if got := (now[0] - pos[0]) * ux + (now[1] - pos[1]) * uy >= GOT_ON:
            break
    _note(session, begin, at=pos, held=stop, look=look, jumped=got, over=out.get("over"),
          pos=session.cur.get("pos"))
    return got


def past(session: Any, grid: Any, wps: list[list[float]], goal: list[float], ref: str | None = None, *,
         blocked: bool = True, gates: Any = None) -> dict[str, Any] | None:
    """Over, round or down from what stops her. None when nothing is known of this place, no way was found, or
    it has been tried here. `blocked`: something does stop her, she is not merely off her path. `gates` opens
    a shut door on the way: no map of the floors shows one."""
    begin = obs = session.cur
    if not obs.get("pos") or not obs.get("cell_id") or _over(session, obs, obs):
        return None
    first = at = [float(v) for v in obs["pos"][:3]]
    tried, who = world_memory(session).footings, _crowd(obs, at, ref)
    there = [(wps[0] if wps else goal)[k] - at[k] for k in (0, 1)]
    tried[:] = [row for row in tried if session.seq - row[0] <= WITHIN]
    if sum(cell == obs["cell_id"] and math.dist(spot, at) < SAME and others == who
           and there[0] * that[0] + there[1] * that[1] >= 0
           for _, cell, spot, that, others in tried) >= SERIES:
        return None
    out: dict[str, Any] = {"outcome": "no_way", "steps": 0, "frames": 0}
    kept = world_memory(session).held_up  # what held her up a while ago still does
    kept[:] = [row for row in kept if session.seq - row[0] <= WITHIN]
    held = [spot for _, cell, spot in kept if cell == obs["cell_id"]]
    for look in range(LOOKS):
        shut = [*held, *standing(obs, ref)]
        if out.get("missed") and (round_it := _on_foot(session, obs, at, goal, shut, look)):
            return {**out, "outcome": "past", "points": round_it}
        clock, found = time.perf_counter(), None
        for reach in REACH:
            if (ground := _surfaces(session, obs, reach)) is None:
                return None
            if not out["steps"] and _in_air(ground, at):
                # In the middle of a jump, or sliding down: she has to stand first.
                for _ in range(LANDINGS):
                    high = at[2]
                    obs = session.step(P.TurnFile(session.seq, LANDING, False), KIND)
                    out["steps"] += 1
                    out["frames"] += int(obs.get("frames_run") or 0)
                    if _over(session, obs, begin):
                        return {**out, "over": True}
                    at = [float(v) for v in obs["pos"][:3]]
                    if not _in_air(ground, at) or abs(at[2] - high) < 1.0:
                        break
                if not blocked and wps and not lost(obs, wps[0]) and (
                        grid is not None and hasattr(grid, "near") and _on_path(grid, at)
                        or ground.clear(at, wps[0])):
                    return {**out, "outcome": "landed", "over": True}  # on her path after all
            if found := ground.way(at, _ends(grid, at, wps, goal, reach), avoid=shut, slides=True):
                break
        if not found and (obs.get("hp") or 0) >= HEALTHY:
            found = ground.way(at, _ends(grid, at, wps, goal, reach), fall=FARTHER, avoid=shut)
        if not found and _in_water(session, obs, at) and (
                ground := _surfaces(session, obs, ASHORE, keep=False) or ground):
            # Between a hull and the quay of Anvil every path was up on the docks, and the shore half a
            # harbour away. batch1_knight_202 jumped at the quay wall until the session was given up.
            found = ground.way(at, _ends(grid, at, wps, goal, ASHORE), avoid=shut)
        if not look:
            tried.append((session.seq, begin["cell_id"], first, there, who))
        if not found and (round_it := _on_foot(session, obs, at, goal, shut, look)):
            return {**out, "outcome": "past", "points": round_it}
        took = round(time.perf_counter() - clock, 2)
        stood = [round(float(h)) for h in ground.heights(at[0], at[1])]
        stop, off = None, []
        if found:
            out["by"] = [[round(v) for v in p] for p in found[1]]
            trip.because(session, "looks at the ground: goes over or round what is in the way", ref)
            stop = _follow(session, at, found[1], out, begin, ground, off)
        obs = session.cur
        _note(session, begin, at=at, floors=stood, to=wps[0] if wps else goal, goal=goal, look=look,
              took_s=took, by=out.get("by") if found else None, held=stop, off=len(off) or None,
              over=out.get("over"),
              pos=obs.get("pos"))
        if found and stop is None:
            out["outcome"] = "past"
        if not found or stop is None or out.get("over") or not obs.get("pos"):
            break
        if gates is not None and gates.opens(stop):
            trip.because(session, "opens the door that the way over the floor leads through", ref)
            out["steps"] += gates.waited[0]
            out["frames"] += gates.waited[1]
            if _over(session, session.cur, begin):
                out["over"] = True
                break
            obs, held = session.cur, []
            at = [float(v) for v in obs["pos"][:3]]
            continue
        if _over_it(session, ground, stop, look, out, begin):
            trip.because(session, "jumped over something that lies in the way", ref)
        held += [stop, *off]
        kept += [(session.seq, begin["cell_id"], spot) for spot in (stop, *off)
                 if all(math.dist(spot[:2], p[:2]) > WIDTH for p in standing(session.cur, ref))]
        if out.get("over") or not session.cur.get("pos"):
            break
        obs = session.cur
        at = [float(v) for v in obs["pos"][:3]]
    if "by" not in out:
        return None
    if out["outcome"] != "past" and session.cur.get("pos") and math.dist(
            session.cur["pos"][:3], first) > 2 * SAME:
        out["outcome"] = "past"  # not all the way, but well away from where she was held
    return out


def standing(obs: dict[str, Any], ref: str | None = None) -> list[list[float]]:
    """The room that the living people and creatures near her take up, as spots to go round, but not that of
    `ref`, to whom she walks. Nobody gives way to somebody who already leans on them. Four Everscamps stood
    in the wide room of an inn, and every way over the floor led straight through two of them (AI-1219)."""
    who = [r["pos"] for r in P.nearby_raw(obs)
           if r["type"] in ("NPC_", "CREA") and not r["dead"] and r["ref"] != ref]
    return [[x + WIDTH * a, y + WIDTH * b, z] for x, y, z in who for a, b in _ROUND]


def _crowd(obs: dict[str, Any], at: list[float], ref: str | None) -> tuple[tuple[int, int], ...]:
    """Who stands round her and where: once they have moved, a way that was shut may be open."""
    return tuple(sorted((round(x / WIDTH), round(y / WIDTH)) for x, y, _ in standing(obs, ref)[::len(_ROUND)]
                        if math.dist((x, y), at[:2]) < 2 * SAME))


def _on_foot(session: Any, obs: dict[str, Any], at: list[float], goal: list[float],
             held: list[list[float]], look: int) -> list[list[float]] | None:
    """The way there without a jump, however long, once she has missed one or no short way leads there. The
    door of Infested Mine is on a shelf of rock over a pool. Its face looks low enough to jump up, and the way
    on foot comes down to it from behind."""
    if math.dist(at[:2], goal[:2]) > AROUND or (
            ground := _surfaces(session, obs, AROUND, keep=False)) is None:
        return None
    if not (found := ground.way(at, [(goal, 0.0)], avoid=held, leaps=False)):
        return None
    _note(session, obs, at=at, goal=goal, look=look, by=[[round(v) for v in p] for p in found[1]])
    return found[1]


def _note(session: Any, begin: dict[str, Any], **row: Any) -> None:
    """What was seen and done goes into a log of its own: `rt_shara_37` missed a jump, and nothing told where
    it was meant to go."""
    if write := getattr(session, "_append", None):
        spots = {k: [round(v) for v in row[k][:3]] for k in ("at", "to", "goal", "held", "pos") if row.get(k)}
        write("footings.jsonl", {"seq": session.seq, "cell": begin.get("cell_id"), **{
            k: v for k, v in {**row, **spots}.items() if v is not None}})
