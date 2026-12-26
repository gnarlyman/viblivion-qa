"""Lava (AI-616).

In the planes of Oblivion the water is lava, and it takes 41 health a second. Nothing here knew that: to the
harness it was water. In 120 recordings somebody got into it three times, and died each time. rt_shara_17 ran
after a Dremora off a rock and went on fencing down there. rt_shara_18 walked to a body, got stuck at the
foot of a wall, looked up and stepped back "for a second": whoever looks up while swimming back dives.

The game hurts only who has the head under (`Actor::IsPointDeepUnderwater`, seven eighths of her height). On
the surface rt_shara_16 swam for a minute without a scratch. So three rules. No key that leads into it is
pressed, whoever wants it: a walk, a fight or a step aside. Whoever is under comes up before anything else.
And whoever swims in it goes to the nearest shore that she can climb.

Where it is follows from the height of the land and of the lava. Rocks, walls and bridges are not in there,
but they have paths: with a path within PATH_NEAR, not above her, a step is safe. Of 48,000 places in these
planes where somebody once stood dry this is wrong for 17. Indoors the land has no height: there only the last
two rules hold."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import ground
from vibqa.play import protocol as P

UNDER = 104.0  # units below the surface at which her head goes under: a swimmer's feet are 102 below it
PATH_NEAR = 130.0
PATH_ABOVE = 150.0  # a path higher above her than this is no help
PACE = 5.0  # units in a frame, running
MARGIN = 60.0  # to stop in
HIGH = 150.0  # above the land: from here she falls or slides
FALL = 450.0  # so far, over the ground
PROBE = 40.0
SHORES = 60  # points of the paths that are tried
SHORE_FAR = 3000.0
SHORES_FOUND = 6
RECENT = 3 * P.SHIM_FPS
TURNS = 4  # shores she swims to before she gives up
NAME = "in_lava"
HINT = "You are in lava. It burns only who has the head under. Swim to a shore, and look level."
SUNK = "it lies in the lava, and nobody gets it out again"
SUNK_HINT = "That lies in the lava. Nobody gets it out again: do without it, and go on."
AHEAD = "Lava lies that way, and no path leads over it."
_ARROWS = {P.KEY_DIK[key]: turn for key, turn in (("forward", 0.0), ("right", 90.0), ("back", 180.0),
                                                 ("left", -90.0))}


def level(session: Any, obs: dict[str, Any]) -> float | None:
    """The height of the lava in this place. None where there is only water, or nothing."""
    look = getattr(getattr(session, "world", None), "lava", None)
    return look(obs.get("cell_id")) if look and obs.get("cell_id") else None


def inside(session: Any, obs: dict[str, Any]) -> bool:
    """Whether she swims in it."""
    return bool((obs.get("body") or {}).get("in_water") == 1 and obs.get("pos")
                and (top := level(session, obs)) is not None and obs["pos"][2] < top + ground.DEEP)


def sunk(session: Any, obs: dict[str, Any], pos: Any) -> bool:
    """Whether what is there has fallen into it. Farwil Indarys fell off a bridge in rt_life_23, and Mazgra
    went to look for a way down to his body for three minutes."""
    if not pos or len(pos) < 3 or not isinstance(pos[2], (int, float)):
        return False
    land, world = getattr(session, "ground", None), getattr(session, "world", None)
    top = level(session, obs)
    if top is None or pos[2] >= top or P.is_interior(obs) or not isinstance(land, ground.Ground):
        return False
    floor = land.height(P.parse_hex_id(world.worldspace(P.fmt_id(P.parse_hex_id(obs["cell_id"])))), *pos[:2])
    return floor is not None and floor < top + ground.DEEP


def under(session: Any, obs: dict[str, Any]) -> bool:
    """Whether it is burning her."""
    return inside(session, obs) and obs["pos"][2] < level(session, obs) - UNDER


def observe(session: Any, obs: dict[str, Any]) -> None:
    """Called with every new observation: the last place where she stood dry."""
    if obs.get("mode") == 1 and obs.get("pos") and level(session, obs) is not None and not (
            inside(session, obs)):
        session._dry, session._lava_tries = [float(v) for v in obs["pos"][:3]], 0


class _Map:
    """The land around her, when there is lava in it."""

    def __init__(self, session: Any, obs: dict[str, Any]) -> None:
        from vibqa.play import skills

        self.land = getattr(session, "ground", None)
        self.top = level(session, obs)
        self.world = None
        if self.top is not None and isinstance(self.land, ground.Ground) and not P.is_interior(obs):
            self.world = P.parse_hex_id(session.world.worldspace(P.fmt_id(P.parse_hex_id(obs["cell_id"]))))
            grid = skills.nav_for(session, obs)
            self.grid = grid if hasattr(grid, "near") else None

    def deep(self, x: float, y: float) -> bool:
        floor = self.land.height(self.world, x, y) if self.world else None
        return floor is not None and floor < self.top + ground.DEEP

    def path(self, x: float, y: float, z: float) -> bool:
        """Whether a path runs near this spot, not above her."""
        if self.grid is None:
            return False
        for _, i in self.grid.near(x, y, 450.0):
            ax, ay, az = self.grid.pts[i][:3]
            if az <= z + PATH_ABOVE and math.hypot(x - ax, y - ay) <= PATH_NEAR:
                return True
            for j in self.grid.adj[i]:
                bx, by, bz = self.grid.pts[j][:3]
                n2 = (bx - ax) ** 2 + (by - ay) ** 2
                t = max(0.0, min(1.0, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / n2)) if n2 else 0.0
                if az + t * (bz - az) <= z + PATH_ABOVE and math.hypot(
                        x - ax - t * (bx - ax), y - ay - t * (by - ay)) <= PATH_NEAR:
                    return True
        return False

    def into(self, pos: list[float], heading: float, reach: float) -> bool:
        """Whether `reach` units that way lead into it. From high up she does not stop at the edge."""
        x, y, z = (float(v) for v in pos[:3])
        ux, uy = math.sin(math.radians(heading)), math.cos(math.radians(heading))
        floor = self.land.height(self.world, x, y)
        high = floor is not None and z - floor > HIGH
        far = max(reach, FALL) if high else reach
        for n in range(1, math.ceil(far / PROBE) + 1):
            k = min(n * PROBE, far)
            if self.deep(x + ux * k, y + uy * k) and not self.path(x + ux * k, y + uy * k, z):
                edge = min(k, reach)
                return k <= reach or not self.path(x + ux * edge, y + uy * edge, z)
        return False


def _map(session: Any, obs: dict[str, Any]) -> _Map | None:
    if obs.get("mode") != 1 or not obs.get("pos") or level(session, obs) is None or P.is_interior(obs):
        return None
    here = _Map(session, obs)
    return here if here.world else None


def mind(session: Any, obs: dict[str, Any], turn: P.TurnFile) -> P.TurnFile:
    """The same step without the keys that lead into lava."""
    pressed = {int(line.split()[2], 16) for line in turn.lines if " key_down " in line} & set(_ARROWS)
    if not pressed or not (here := _map(session, obs)) or inside(session, obs):
        return turn
    yaw = (P.yaw_deg_of(obs) or 0.0) + math.degrees(sum(
        int(line.split()[2]) for line in turn.lines if " mouse_move " in line) / P.COUNTS_PER_RAD)
    reach = MARGIN + PACE * turn.frames
    shut = {key for key in pressed if here.into(obs["pos"], yaw + _ARROWS[key], reach)}
    if not shut:
        return turn
    session._lava_ahead = obs.get("world_frame")
    turn.lines = [line for line in turn.lines
                  if " key_" not in line or int(line.split()[2], 16) not in shut]
    return turn


def stopped(session: Any) -> bool:
    """Whether that held her back just now."""
    then, obs = getattr(session, "_lava_ahead", None), getattr(session, "cur", None) or {}
    now = obs.get("world_frame")
    return isinstance(then, int) and isinstance(now, int) and 0 <= now - then <= RECENT


def swims(session: Any, obs: dict[str, Any], foe: dict[str, Any]) -> bool:
    """Whether that one is in it. The Dremora do not mind."""
    top, pos = level(session, obs), foe.get("pos")
    return top is not None and bool(pos) and pos[2] < top + ground.DEEP


def between(session: Any, obs: dict[str, Any], goal: list[float], start: list[float] | None = None) -> bool:
    """Whether the straight line to that place leads through it, or ends in it."""
    here = _map(session, obs)
    if not here or inside(session, obs):
        return False
    x, y, z = (float(v) for v in (start or obs["pos"])[:3])
    far = math.hypot(goal[0] - x, goal[1] - y)
    return any(here.deep(px, py) and not here.path(px, py, z) for px, py in (
        (x + (goal[0] - x) * k / far, y + (goal[1] - y) * k / far)
        for k in (min(n * PROBE, far) for n in range(1, math.ceil(far / PROBE) + 1)))) if far else False


def shores(session: Any, obs: dict[str, Any]) -> list[list[list[float]]]:
    """The ways out of it, the shortest first: each ends at a path."""
    here = _map(session, obs)
    if not here or here.grid is None:
        return []
    pos, out = [*obs["pos"][:2], here.top - UNDER], []
    near = sorted(here.grid.near(pos[0], pos[1], SHORE_FAR))
    for _, i in [row for row in near if not here.deep(*here.grid.pts[row[1]][:2])][:SHORES]:
        node = [float(v) for v in here.grid.pts[i][:3]]
        floor = here.land.height(here.world, *node[:2])
        if floor is not None and abs(node[2] - floor) <= ground.ON_LAND and (
                way := here.land.way(here.world, [(pos, 0.0)], node)):
            points = way[1]
            out.append((sum(math.dist(a[:2], b[:2]) for a, b in zip([pos, *points], points, strict=False)),
                        points))
            if len(out) == SHORES_FOUND:
                break
    return [points for _, points in sorted(out, key=lambda row: row[0])]


def leave(session: Any) -> dict[str, Any]:
    """Up, and to a shore."""
    from vibqa.play import navguide, skills

    steps = frames = 0
    hp, tried = session.cur.get("hp"), []
    for _ in range(TURNS):
        obs = session.cur
        if obs.get("mode") != 1 or not inside(session, obs):
            break
        if under(session, obs):
            up = skills.surface(session)
            steps, frames = steps + up["steps"], frames + up["frames"]
            obs = session.cur
        ways = [way for way in shores(session, obs) if all(
            math.dist(way[-1][:2], end[:2]) > PATH_NEAR for end in tried)]
        back = [session._dry] if not tried and getattr(session, "_dry", None) else []
        if not (way := next(iter(ways), None) or back):
            break
        tried.append(way[-1])
        out = navguide._walk_points(session, None, way, through=True)
        steps, frames = steps + out["steps"], frames + out["frames"]
    out = session.cur
    over = out.get("mode") == 1 and not inside(session, out)
    lost = round(hp - out["hp"]) if all(isinstance(v, (int, float)) for v in (hp, out.get("hp"))) else None
    return {"outcome": "arrived" if over else "stuck", "steps": steps, "frames": frames, NAME: not over,
            **({"hp_lost": lost} if lost else {}), **({} if over else {"hint": HINT})}
