"""Up onto a walkway she has slid off: to its foot, then a run and a jump (AI-620).

`rt_shara_20` went over the edge of a walkway in Oblivion and stood below it for ten minutes. The land rises
to 78 units under it, and the paths know no way there. The walk's own ways out of a corner step back before
they jump, and the step back took her down the slope again.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Any

from vibqa.play import protocol as P
from vibqa.play import solid
from vibqa.play.nav import motor
from vibqa.play.state.memory import world_memory

LOW = 30.0  # less than this above her feet she walks up
HIGH = 110.0  # more is no jump: of 135 recorded ones the best rose 96, and she gets hold of a little more
NEAR = 350.0  # a path farther away than this over the ground does not end at the ledge in front of her
LEVEL = 40.0
FOOT = 45.0  # units between the places that are tried for the highest ground
AROUND = 4  # of them to each side
RUN = 50  # frames, landing included
PACE = 5.0  # units a frame in the air
LEAVES, PULL = 8.0, 0.356  # units a frame she leaves the ground with, and what each frame takes from it
STRIDE = 31.0  # what she steps up onto, in the air too
ONTO = 45.0  # units forward once she is over the edge
APEX = LEAVES ** 2 / (2 * PULL)  # how high her feet come
# For what is higher than that she has to meet the wall at the top of the jump. Whoever touches it on the way
# up hangs on its first ledge, and can neither climb nor jump from there.
RUN_UP, TURNS = 100.0, (0, 20, -20, 40, -40)  # units to the spot, and degrees off the way that goes on there
TRIES = ((8, None), (0, None), (8, "left"), (8, "right"))  # frames back for a run-up, and a step to the side
SIDE = 24
LANDS, LAND = 12, 8  # looks until she is down, and frames between them
THERE, DOWN = 8.0, 1.5  # units: over the spot, and what she sinks between two looks when she stands
SERIES = 2  # at one place
KIND = "climb"
STEP_FROM, STEP_NEAR, STEEP = 45.0, 110.0, 0.7  # a step in the path: how high, how near, and rise by distance
FLAT = 8.0  # units: on a stair the last few paces would have brought her higher
FRESH = 30  # frames between the two looks that tell this


def step_ahead(session: Any, obs: dict[str, Any], to: list[float]) -> bool:
    """Whether a step too high to walk up lies before the next point of her path. Asked at every pace.

    The way into the Test of Perception goes down such a step, 72 units. On the way back rt_shara_28 ran
    against it, slid along it and off the walkway, into the pit."""
    now, pos = obs.get("world_frame"), obs.get("pos")
    if not isinstance(now, int) or not pos or len(to) < 3:
        return False
    then, was = world_memory(session).paced or (now, None)
    world_memory(session).paced = now, list(pos[:3])
    up, far = to[2] - pos[2], math.dist(pos[:2], to[:2])
    toward = bool(was) and (
        (to[0] - was[0]) * (pos[0] - was[0]) + (to[1] - was[1]) * (pos[1] - was[1]) >= -1e-3
    )
    return bool(was and 0 < now - then <= FRESH and STEP_FROM < up <= HIGH and far <= STEP_NEAR
                and up >= STEEP * far and abs(pos[2] - was[2]) < FLAT and toward
                and math.dist(pos[:2], was[:2]) < STEP_NEAR)


def _rise(up: float) -> float:
    """Frames until she is high enough in a jump to step onto something that much higher."""
    return (LEAVES - math.sqrt(max(0.0, LEAVES ** 2 - 2.0 * PULL * max(0.0, up - STRIDE)))) / PULL


def _brow(ground: Any, top: list[float], way: tuple[float, float]) -> float:
    """How high she has to come to stand there. Right behind the spot the floor may go up another step: the
    sill of a wall opening has a lip in front, a hand wide, and her way names that lip (AI-943)."""
    high = top[2]
    for n in range(1, math.floor(ONTO / solid.GRAIN) + 1):
        x, y = (top[k] + way[k] * n * solid.GRAIN for k in (0, 1))
        high = max([high, *(h for h in ground.heights(x, y) if h - high <= STRIDE)])
    return high


def _start(ground: Any, pos: list[float], top: list[float], way: tuple[float, float]) -> list[float] | None:
    """Where she can take that run-up from, on the floor she stands on."""
    for turn in map(math.radians, TURNS):
        x = top[0] - RUN_UP * (way[0] * math.cos(turn) - way[1] * math.sin(turn))
        y = top[1] - RUN_UP * (way[0] * math.sin(turn) + way[1] * math.cos(turn))
        floor = next((h for h in ground.heights(x, y) if abs(h - pos[2]) <= STRIDE), None)
        if floor is not None and ground.clear(list(pos[:3]), [x, y, floor]):
            return [x, y, floor]
    return None


def onto(session: Any, top: list[float], beyond: Sequence[float] | None = None) -> dict[str, Any] | None:
    """Jump up that step. None after a few tries at it. `beyond`: the next point of her way."""
    from vibqa.play import footing, skills

    spot = tuple(round(v) for v in top[:3])
    tried = world_memory(session).steps_up
    if tried.get(spot, 0) >= len(TRIES) or skills._submerged(session.cur):
        return None
    out: dict[str, Any] = {"outcome": "no_hold", "steps": 0, "frames": 0}
    a, b = (top, beyond) if beyond and math.dist(top[:2], beyond[:2]) > 1.0 else (session.cur["pos"], top)
    far, brow = math.dist(a[:2], b[:2]), top[2]
    way = ((b[0] - a[0]) / far, (b[1] - a[1]) / far) if far else (0.0, 0.0)
    ground = footing._surfaces(session, session.cur, footing.REACH[0]) if far and session.cur.get(
        "cell_id") else None
    if ground is not None:
        brow = _brow(ground, top, way)
    for back in (0, 8):
        tried[spot] = tried.get(spot, 0) + 1
        pos = session.cur["pos"]
        if ground is not None and brow - pos[2] > APEX and (start := _start(ground, pos, top, way)):
            back = 0
            if not footing._reach(session, start, pos, out, []) and out.get("over"):
                break
            pos = session.cur.get("pos")
            if session.cur.get("mode") != 1 or not pos:
                break
        # Right against the wall she has to press on until she is over its edge.
        there = max(math.dist(pos[:2], top[:2]) / PACE, 1.0 + _rise(brow - pos[2]))
        obs = session.step(_hop(session, session.cur, top, back, None, run=round(there + ONTO / PACE)), KIND)
        out["steps"] += 1
        out["frames"] += int(obs.get("frames_run") or 0)
        obs = _land(session, top, out, origin=pos)
        if obs.get("mode") != 1 or not obs.get("pos") or motor.swims(obs):
            break
        up = obs["pos"][2] - top[2]
        if up >= -FLAT or up >= -LOW and math.dist(obs["pos"][:2], top[:2]) <= THERE:
            return {**out, "outcome": "climbed"}
    return out


def _land(session: Any, top: list[float], out: dict[str, Any],
          origin: Sequence[float] | None = None) -> dict[str, Any]:
    """Go on toward that spot until she is down. In the air she makes 2 to 5 units a frame, by the hill she
    leaves and what she carries. Eight of 14 jumps ended in the air, and rt_life_47 was 50 above a bank with
    the key let go: down she came on the steep side, three times (AI-719)."""
    from vibqa.play import skills

    dx, dy = (top[0] - origin[0], top[1] - origin[1]) if origin is not None else (0.0, 0.0)
    span = math.hypot(dx, dy)
    obs, level = session.cur, 0
    for _ in range(LANDS):
        pos = obs.get("pos")
        if obs.get("mode") != 1 or not pos or motor.swims(obs):  # nobody jumps while she swims
            break
        frames = LAND
        past_top = span > 1.0 and ((pos[0] - top[0]) * dx + (pos[1] - top[1]) * dy) >= -THERE * span
        if (far := math.dist(pos[:2], top[:2])) > THERE and not past_top:
            frames = max(3, min(LAND, round(far / PACE)))
            turn = P.bearing_deg(pos, P.yaw_deg_of(obs) or 0.0, top)
            try:
                step = skills.walk_step(
                    session.seq, turn, -(P.pitch_deg_of(obs) or 0.0),
                    frames=frames, smooth=True, air=True,
                )
            except TypeError:
                step = skills.walk_step(session.seq, turn, -(P.pitch_deg_of(obs) or 0.0), frames=frames)
        else:
            step = P.TurnFile(seq=session.seq, frames=frames, stop_on_target=False, lines=[])
        obs = session.step(step, KIND)
        out["steps"] += 1
        out["frames"] += int(obs.get("frames_run") or 0)
        if obs.get("pos") and frames == LAND:
            level = level + 1 if abs(obs["pos"][2] - pos[2]) < DOWN else 0
        if level > 1 or _stands_up_there(obs, top):  # level at the top of a jump for one look only
            break
    return obs


def _stands_up_there(obs: dict[str, Any], top: list[float]) -> bool:
    """She has floor under her feet, as high as the spot. To go on for the very spot then is no help: a
    step lasts until the next one is there. It took vanilla_new_good_062 20 units past it, to and fro on a
    broken wall in the Lost Catacombs, until she ran back over its edge. She had been up twice."""
    return obs.get("mode") == 1 and bool(obs.get("pos")) and motor.body_of(obs).get("support") == 2 and (
        -FLAT <= obs["pos"][2] - top[2] <= STRIDE)


def spots(grid: Any, pos: list[float], reach: float) -> list[tuple[float, list[float]]]:
    """The nearest point of each path around, with how far it is over the ground."""
    out, x, y = [], float(pos[0]), float(pos[1])
    adj = getattr(grid, "adj", None) or []
    for _, i in grid.near(x, y, reach + 250.0):
        a = [float(v) for v in grid.pts[i][:3]]
        ends = [[float(v) for v in grid.pts[j][:3]] for j in (adj[i] if i < len(adj) else ())] or [a]
        for b in ends:
            vx, vy = b[0] - a[0], b[1] - a[1]
            n2 = vx * vx + vy * vy
            t = 0.0 if n2 <= 0.0 else max(0.0, min(1.0, ((x - a[0]) * vx + (y - a[1]) * vy) / n2))
            p = [a[k] + t * (b[k] - a[k]) for k in range(3)]
            if (d := math.hypot(p[0] - x, p[1] - y)) <= reach:
                out.append((d, p))
    return sorted(out)


def ledge(grid: Any, pos: list[float]) -> list[float] | None:
    """The point of a path above her that a jump may reach. None where a path runs at her own height."""
    if grid is None or not hasattr(grid, "near"):
        return None
    found = None
    for _, p in spots(grid, pos, NEAR):
        up = p[2] - float(pos[2])
        if abs(up) <= LOW:
            return None
        if found is None and LOW < up <= HIGH:
            found = p
    return found


def foot(session: Any, obs: dict[str, Any], top: list[float]) -> list[float] | None:
    """The highest ground beside her on the way to it: she can jump no higher than she can."""
    land, world, pos = getattr(session, "ground", None), getattr(session, "world", None), obs["pos"]
    if P.is_interior(obs) or not hasattr(land, "height") or not hasattr(world, "worldspace"):
        return None
    space = P.parse_hex_id(world.worldspace(P.fmt_id(P.parse_hex_id(obs.get("cell_id")))))
    here = land.height(space, *pos[:2])
    if here is None or abs(here - pos[2]) > LEVEL:
        return None
    best, high = None, here + 6.0
    for i in range(-AROUND, AROUND + 1):
        for j in range(-AROUND, AROUND + 1):
            p = [pos[0] + i * FOOT, pos[1] + j * FOOT]
            h = land.height(space, *p)
            if h is None or not high < h < top[2] or math.dist(p, top[:2]) > NEAR:
                continue
            if land.clear(space, list(pos[:3]), [*p, h]):
                best, high = [*p, h], h
    return best


def _hop(session: Any, obs: dict[str, Any], top: list[float], back: int, side: str | None,
         run: int = RUN) -> P.TurnFile:
    """`run`: frames forward from the jump on. She is in the air for longer, and the step may be narrow: what
    is left of the jump is for `_land`."""
    turn = P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, top)
    dx, dy = P.look_counts(turn, -(P.pitch_deg_of(obs) or 0.0))
    if dx or dy:
        min_n = max(1, math.ceil(max(abs(dx), abs(dy)) / P.MAX_COUNTS_PER_FRAME))
        span = max(min_n, min(28, max(3, math.ceil(max(abs(dx), abs(dy)) / 42))))
        lines, at = motor.smooth_mouse_lines(dx, dy, span, ease=0.45)
    else:
        lines, at = [], 1

    def hold(key: str, start: int, frames: int) -> int:
        lines.extend([f"{start} key_down 0x{P.KEY_DIK[key]:02X}",
                      f"{start + frames - 1} key_up 0x{P.KEY_DIK[key]:02X}"])
        return start + frames

    at += 1
    if side:
        at = hold(side, at, SIDE)
    if back:
        at = hold("back", at, back)
    lead = back - 2 if back else 1  # frames she runs before it
    hold("jump", at + lead, 4)
    at = hold("forward", at, min(lead + run, RUN))
    return P.TurnFile(seq=session.seq, frames=at, stop_on_target=False,
                      lines=sorted(lines, key=lambda line: int(line.split()[0])))


def up(session: Any) -> dict[str, Any] | None:
    """Jump onto the walkway above her. None when there is none in reach, or it has been tried here."""
    from vibqa.play import footing, navguide, skills

    obs = session.cur
    pos = obs.get("pos")
    if obs.get("mode") != 1 or not pos or skills._submerged(obs):
        return None
    if skills._hostiles(obs, skills.HOSTILE_NEAR):
        return None
    grid = skills.nav_for(session, obs)
    if (top := ledge(grid, pos)) is None:
        return None
    if (ground := footing._surfaces(session, obs, footing.REACH[0])) is not None and not ground.way(
        [float(v) for v in pos[:3]], [(top, 0.0)]
    ):
        return None
    tried = world_memory(session).climbs
    if sum(cell == obs.get("cell_id") and math.dist(p, pos[:3]) < 150.0 for cell, p in tried) >= SERIES:
        return None
    tried.append((obs.get("cell_id"), [float(v) for v in pos[:3]]))
    out: dict[str, Any] = {"outcome": "no_hold", "steps": 0, "frames": 0}
    for back, side in TRIES:
        if (stand := foot(session, session.cur, top)) is not None:
            walked = navguide._walk_points(session, grid, [stand])
            out["steps"] += walked.get("steps", 0)
            out["frames"] += walked.get("frames", 0)
        obs = session.cur
        if obs.get("mode") != 1 or not obs.get("pos") or motor.swims(obs):
            break
        obs = session.step(_hop(session, obs, top, back, side), KIND)
        out["steps"] += 1
        out["frames"] += int(obs.get("frames_run") or 0)
        obs = _land(session, top, out, origin=pos if side is None else None)
        if obs.get("mode") != 1 or not obs.get("pos") or skills._hostiles(obs, skills.HOSTILE_NEAR):
            break
        if obs["pos"][2] >= top[2] - LOW and any(
                abs(p[2] - obs["pos"][2]) <= LOW for _, p in spots(grid, obs["pos"], NEAR)):
            return {**out, "outcome": "climbed"}
    return out
