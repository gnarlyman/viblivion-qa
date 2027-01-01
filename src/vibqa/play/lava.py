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
two rules hold.

A bridge can be wider than that. One before Leyawiin has a fallen blade across its path, and only 40 units at
its rim are free, 160 from the path. Brienne was kept from them for two sessions, by this. So a floor on the
map of the shapes is dry too, and a step on a way that was found on those floors needs no room to stop in.

The way to a shore comes from the shapes of the rocks (`solid`, AI-671). The land alone does not know them:
rt_shara_44 swam against the same rock in three tries, 60 units beside the place where one can walk out, and
then against one that leans over. It pushed her under, and she swam on for five seconds, 156 -> 0. Whoever is
pushed under turns back at once to where she was afloat.

Where it is shallow she wades, and nothing happens to her (AI-699). Of 8,400 recorded moments in water less
than 90 units deep she swam in 61, and in all 4,150 at 100 and more. The pit of the Anguish Keep is 69 deep.
The map had no floor there, and rt_shara_47 and rt_shara_49 found no way out of it."""

from __future__ import annotations

import math
from typing import Any

from vibqa.play import ground
from vibqa.play import protocol as P
from vibqa.play.state.memory import world_memory

WADE = 85.0  # units below the surface to which she walks on the bottom
UNDER = 104.0  # units below the surface at which her head goes under: a swimmer's feet are 102 below it
PATH_NEAR = 130.0
PATH_ABOVE = 150.0  # a path higher above her than this is no help
PACE = 5.0  # units in a frame, running
MARGIN = 60.0  # to stop in
KNOWS = {"climb", "footing"}  # steps on a way that was found on the floors
HIGH = 150.0  # above the land: from here she falls or slides
FALL = 450.0  # so far, over the ground
PROBE = 40.0
SHORES = 60  # points of the paths that are tried
SHORE_FAR = 3000.0
SHORES_FOUND = 6
RECENT = 3 * P.SHIM_FPS
TURNS = 4  # shores she swims to before she gives up
AFLOAT = 102.0  # a swimmer's feet are so far below the surface
AROUND = (1000.0, 2000.0, 3500.0)  # units to each side: the last takes four seconds to look through
LOOKS = 5  # ways she tries, each round what stopped her
CLOSE, STILL, SPARE = 24.0, 6.0, 3
UP_STEPS = 8
TRIES = 3  # then somebody has to think
STEEP, STEEP_MORE = 1.5, 10.0  # she fell when she came down more than so much a unit, and so much besides
DOOR = 24  # the game's number for that kind of thing
NAME = "in_lava"
HINT = "You are in lava. It burns only who has the head under. Swim to a shore, and look level."
SUNK = "it lies in the lava, and nobody gets it out again"
SUNK_HINT = "That lies in the lava. Nobody gets it out again: do without it, and go on."
AHEAD = "Lava lies that way, and no path leads over it."
ARROWS = {P.KEY_DIK[key]: turn for key, turn in (("forward", 0.0), ("right", 90.0), ("back", 180.0),
                                                 ("left", -90.0))}


def level(session: Any, obs: dict[str, Any]) -> float | None:
    """The height of the lava in this place. None where there is only water, or nothing."""
    look = getattr(getattr(session, "world", None), "lava", None)
    return look(obs.get("cell_id")) if look and obs.get("cell_id") else None


def inside(session: Any, obs: dict[str, Any]) -> bool:
    """Whether she swims in it."""
    return bool((obs.get("body") or {}).get("in_water") == 1 and obs.get("pos")
                and (top := level(session, obs)) is not None and obs["pos"][2] < top - WADE)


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
    return floor is not None and floor < top - WADE


def under(session: Any, obs: dict[str, Any]) -> bool:
    """Whether it is burning her."""
    return inside(session, obs) and obs["pos"][2] < level(session, obs) - UNDER


def way_off(session: Any, obs: dict[str, Any], outcome: Any) -> dict[str, Any]:
    """The next step of whoever swims in it. The door that her walk just ended at is a way out too.

    vanilla_new_good_031 swam twice to the door out of a cave, had it under the crosshair, and was led 800
    units back to a shore each time."""
    target = obs.get("target") or {}
    if outcome == "arrived" and target.get("form_type") == DOOR and not under(session, obs):
        return {"type": "activate"}
    return {"type": "rejoin_path"}


def observe(session: Any, obs: dict[str, Any]) -> None:
    """Called with every new observation: the last place where she stood dry, and where she was afloat."""
    if obs.get("mode") != 1 or not obs.get("pos") or level(session, obs) is None:
        return
    at = [float(v) for v in obs["pos"][:3]]
    memory = world_memory(session)
    last, memory.lava_last = memory.lava_last, at
    if not inside(session, obs):
        # Not where she was in the middle of a fall: straight above her, and the way back there was over
        # before it began (AI-894)
        if not last or last[2] - at[2] <= STEEP * math.dist(last[:2], at[:2]) + STEEP_MORE:
            memory.dry = at
        session._lava_tries, memory.floated = 0, None
    elif not under(session, obs):
        memory.floated = at


class _Map:
    """The land around her, when there is lava in it."""

    def __init__(self, session: Any, obs: dict[str, Any]) -> None:
        from vibqa.play import skills

        self.session, self.obs, self.floors = session, obs, None
        self.land = getattr(session, "ground", None)
        self.top = level(session, obs)
        self.world = None
        if self.top is not None and isinstance(self.land, ground.Ground) and not P.is_interior(obs):
            self.world = P.parse_hex_id(session.world.worldspace(P.fmt_id(P.parse_hex_id(obs["cell_id"]))))
            grid = skills.nav_for(session, obs)
            self.grid = grid if hasattr(grid, "near") else None

    def deep(self, x: float, y: float) -> bool:
        floor = self.land.height(self.world, x, y) if self.world else None
        return floor is not None and floor < self.top - WADE

    def dry(self, x: float, y: float, z: float) -> bool:
        """Whether something carries her over it there."""
        return self.path(x, y, z) or self.floor(x, y, z)

    def floor(self, x: float, y: float, z: float) -> bool:
        """Whether there is a floor over the lava at this spot, about as high as she is."""
        from vibqa.play import edges, solid

        if self.floors is None:
            self.floors = edges._map(self.session, self.obs) or False
        return bool(self.floors) and self.floors.column(x, y) is not None and any(
            h > self.top - WADE and z - edges.LOW <= h <= z + solid.STEP for h in self.floors.heights(x, y))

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
            if self.deep(x + ux * k, y + uy * k) and not self.dry(x + ux * k, y + uy * k, z):
                edge = min(k, reach)
                return k <= reach or not self.dry(x + ux * edge, y + uy * edge, z)
        return False


def _map(session: Any, obs: dict[str, Any]) -> _Map | None:
    if obs.get("mode") != 1 or not obs.get("pos") or level(session, obs) is None or P.is_interior(obs):
        return None
    here = _Map(session, obs)
    return here if here.world else None


def facing(obs: dict[str, Any], turn: P.TurnFile) -> float:
    """Where she looks once she has turned as this step says, in degrees."""
    return (P.yaw_deg_of(obs) or 0.0) + math.degrees(sum(
        int(line.split()[2]) for line in turn.lines if " mouse_move " in line) / P.COUNTS_PER_RAD)


def without(turn: P.TurnFile, shut: set[int]) -> P.TurnFile:
    """The same step without these keys."""
    turn.lines = [line for line in turn.lines
                  if " key_" not in line or int(line.split()[2], 16) not in shut]
    return turn


def mind(session: Any, obs: dict[str, Any], turn: P.TurnFile, kind: str | None = None) -> P.TurnFile:
    """The same step without the keys that lead into lava. Without the jump too, which carries a runner on:
    batch1_good_065 ran to the broken end of a bridge, and with no key but that one flew over it (AI-854)."""
    pressed = {int(line.split()[2], 16) for line in turn.lines if " key_down " in line} & set(ARROWS)
    if not pressed or not (here := _map(session, obs)) or inside(session, obs):
        return turn
    yaw, reach = facing(obs, turn), PACE * turn.frames + (0.0 if kind in KNOWS else MARGIN)
    shut = {key for key in pressed if here.into(obs["pos"], yaw + ARROWS[key], reach)}
    if not shut:
        return turn
    world_memory(session).lava_ahead = obs.get("world_frame")
    return without(turn, shut | {P.KEY_DIK["jump"]})


def stopped(session: Any) -> bool:
    """Whether that held her back just now."""
    then, obs = world_memory(session).lava_ahead, getattr(session, "cur", None) or {}
    now = obs.get("world_frame")
    return isinstance(then, int) and isinstance(now, int) and 0 <= now - then <= RECENT


def swims(session: Any, obs: dict[str, Any], foe: dict[str, Any]) -> bool:
    """Whether that one is in it. The Dremora do not mind."""
    top, pos = level(session, obs), foe.get("pos")
    return top is not None and bool(pos) and pos[2] < top - WADE


def between(session: Any, obs: dict[str, Any], goal: list[float], start: list[float] | None = None) -> bool:
    """Whether the straight line to that place leads through it, or ends in it."""
    here = _map(session, obs)
    if not here or inside(session, obs):
        return False
    x, y, z = (float(v) for v in (start or obs["pos"])[:3])
    far = math.hypot(goal[0] - x, goal[1] - y)
    return any(here.deep(px, py) and not here.dry(px, py, z) for px, py in (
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


def _way_out(session: Any, obs: dict[str, Any], held: list[list[float]]) -> list[list[float]] | None:
    """The shortest way out by the shapes around her: over the surface to where she can walk up, and on to a
    path. None when they are not known, or no way is."""
    from vibqa.play import skills, solid
    from vibqa.play.nav import cleared

    top, grid, placed = level(session, obs), skills.nav_for(session, obs), cleared.standing(session)
    if placed is None or top is None or not hasattr(grid, "near"):
        return None
    at = [*(float(v) for v in obs["pos"][:2]), top - AFLOAT]
    space = None if P.is_interior(obs) else P.parse_hex_id(
        session.world.worldspace(P.fmt_id(P.parse_hex_id(obs["cell_id"]))))
    for reach in AROUND:
        dry = [([float(v) for v in grid.pts[i][:3]], 0.0) for _, i in grid.near(at[0], at[1], reach)
               if grid.pts[i][2] > top]
        kept = world_memory(session).lava_map
        if not kept or kept[0] != (space or obs["cell_id"], reach) or math.dist(kept[1], at[:2]) > reach / 4:
            kept = world_memory(session).lava_map = (space or obs["cell_id"], reach), at[:2], solid.surfaces(
                placed, getattr(session, "ground", None), space, P.parse_hex_id(obs["cell_id"]), at, reach,
                top - AFLOAT, top - AFLOAT)
        if dry and (found := kept[2].way(at, dry, avoid=held)):
            return found[1]
    return None


def _over(obs: dict[str, Any], cell: Any) -> bool:
    return obs.get("mode") != 1 or not obs.get("pos") or obs.get("cell_id") != cell and P.is_interior(obs)


def _back_up(session: Any, afloat: list[float], out: dict[str, Any]) -> None:
    """Under a rock that leans over her there is no way up. Back to where she was on the surface."""
    from vibqa.play import skills

    cell = session.cur.get("cell_id")
    for _ in range(UP_STEPS):
        obs = session.cur
        if _over(obs, cell) or not under(session, obs):
            return
        pos = obs["pos"]
        rise = math.degrees(math.atan2(afloat[2] - pos[2], max(math.dist(pos[:2], afloat[:2]), 1.0)))
        turn = P.bearing_deg(pos, P.yaw_deg_of(obs) or 0.0, afloat)
        up = -max(rise, 20.0) - (P.pitch_deg_of(obs) or 0.0)
        obs = session.step(skills.walk_step(session.seq, turn, up), "surface")
        out["steps"] += 1
        out["frames"] += int(obs.get("frames_run") or 0)


def _swim(session: Any, way: list[list[float]], out: dict[str, Any]) -> list[float] | None:
    """Swim that way until she stands. The spot that she did not get past, or None."""
    from vibqa.play import skills

    cell, afloat = session.cur.get("cell_id"), [float(v) for v in session.cur["pos"][:3]]
    for to in way:
        still = 0
        for _ in range(int(math.dist(session.cur["pos"][:2], to[:2]) / 30.0) + 10):
            obs = session.cur
            if _over(obs, cell) or not inside(session, obs):
                return None
            pos, far = obs["pos"], math.dist(obs["pos"][:2], to[:2])
            if under(session, obs):
                _back_up(session, afloat, out)
                return [pos[k] + (to[k] - pos[k]) / max(far, 1.0) * min(far, 24.0) for k in (0, 1)] + [
                    afloat[2]]
            afloat = [float(v) for v in pos[:3]]
            if far <= CLOSE:
                break
            turn = P.bearing_deg(pos, P.yaw_deg_of(obs) or 0.0, to)
            after = session.step(skills.walk_step(
                session.seq, turn, -(P.pitch_deg_of(obs) or 0.0),
                frames=max(4, min(skills.STEP_FRAMES, round(far / PACE)))), "walk")
            out["steps"] += 1
            out["frames"] += int(after.get("frames_run") or 0)
            still = still + 1 if after.get("pos") and abs(turn) <= skills.WALK_MAX_BEARING and math.dist(
                after["pos"][:2], pos[:2]) < STILL else 0
            if still >= SPARE:
                return [pos[k] + (to[k] - pos[k]) / far * min(far, 24.0) for k in (0, 1)] + [afloat[2]]
    return None


def _by_shapes(session: Any, out: dict[str, Any]) -> None:
    """Out of it the way the shapes around her lead."""
    from vibqa.play import footing

    begin, held = session.cur, []
    for _ in range(LOOKS):
        obs = session.cur
        if _over(obs, begin.get("cell_id")) or not inside(session, obs):
            return
        if not (way := _way_out(session, obs, held)):
            return
        out["by"] = [[round(v) for v in p] for p in way]
        first = [float(v) for v in obs["pos"][:3]]
        stop = _swim(session, way, out)
        now = session.cur
        if write := getattr(session, "_append", None):
            write("footings.jsonl", {"seq": session.seq, "cell": begin.get("cell_id"), NAME: True, "at": [
                round(v) for v in first], "by": out["by"], "held": stop and [round(v) for v in stop], "pos": [
                round(v) for v in now.get("pos") or []]})
        if stop is not None:
            held.append(stop)
            continue
        if _over(now, begin.get("cell_id")) or inside(session, now):
            return
        # She stands. The way goes on up the shore to a path, or over a bar and in again.
        at = [float(v) for v in now["pos"][:3]]
        k = min(range(len(way)), key=lambda n: math.dist(way[n], at))
        if (stop := footing._follow(session, at, way[k:], out, now)) is not None:
            held.append(stop)


def first(session: Any) -> dict[str, Any] | None:
    """A walk that begins in it begins with the way out. What came of it, when she is still in there.

    rt_shara_44 swam towards a door for 90 steps, along a rock that pushed her under again and again: 162
    health."""
    if not inside(session, getattr(session, "cur", None) or {}) or (
            tries := getattr(session, "_lava_tries", 0)) >= TRIES:
        return None
    session._lava_tries = tries + 1
    out = leave(session)
    return out if out[NAME] or session.cur.get("mode") != 1 else None


def leave(session: Any) -> dict[str, Any]:
    """Up, and to a shore."""
    from vibqa.play import navguide, skills

    gone: dict[str, Any] = {"steps": 0, "frames": 0}
    hp, tried = session.cur.get("hp"), []
    memory = world_memory(session)
    if under(session, session.cur) and memory.floated:
        _back_up(session, memory.floated, gone)
    _by_shapes(session, gone)
    steps, frames = gone["steps"], gone["frames"]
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
        back = [memory.dry] if not tried and memory.dry else []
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
