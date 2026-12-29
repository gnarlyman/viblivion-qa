"""Authored motor skills (spec section 14.3): the model chooses, the harness walks.

`go_to {ref}` runs as a series of short harness turns through the same turn gate and synthetic input
path as every other action (mouse counts and movement keys only; no position or camera writes). Each
step re-reads the shim observation, re-aims at the ref's current position and holds forward. The skill
knows nothing about goals: it only follows a ref the model picked from `nearby`.
"""

from __future__ import annotations

import dataclasses
import math
import os
from typing import Any

from vibqa.play import (
    aside,
    attackers,
    bodies,
    breath,
    climb,
    companions,
    danger,
    deadly,
    edges,
    engagement,
    esm_names,
    floorroute,
    footing,
    ground,
    hazards,
    hurting,
    lava,
    leaps,
    levers,
    lifts,
    passage,
    plates,
    smalltalk,
    smashers,
    swings,
    trip,
)
from vibqa.play import protocol as P

STEP_FRAMES = 10
MAX_FRAMES = 8 * P.SHIM_FPS  # 8 s of game time
ARRIVE_DIST = 110.0  # xy units: close enough to stop walking and aim
PICK_DIST = 150.0  # the game's activate pick length
WALK_MAX_BEARING = 45.0  # turn in place first when the ref is further off than this
BLOCKED_REACH = 210.0  # a wide fixture stops us this far from its middle, its face within pick length
STUCK_STEPS = 3  # steps without STUCK_MIN_PROGRESS of approach count as blocked
STUCK_MIN_PROGRESS = 10.0
EYE_HEIGHT = 110.0  # camera above the feet, roughly, for what is in reach. To aim at a thing: `eye_z`
REPLAN_REF_MOVED = 150.0  # xy units: indoors, plan the route again when the ref has moved this far
REPLAN_REF_MOVED_OUT = 400.0  # outdoors (a bigger graph; refs there are farther)
OUTDOOR_ROUTE_MIN = 500.0  # xy units to start a normal exterior pathgrid approach
# Unstuck ladder (AI_PLAY_DESIGN.md): strafe, other strafe, back off then jump forward.
UNSTUCK = (
    [("left", 24, True)],
    [("right", 48, True)],
    [("back", 24, False), ("jump", 30, True)],
)


def interrupted(obs: dict[str, Any]) -> str | None:
    """Why a walk cannot go on: a menu or a conversation is open, or the sample is no good. The stop reason
    names the menu only when it cut a turn short. In shara_after_003 a monk spoke up on the last frame of a
    step ("completed"), and she turned in front of him for two minutes."""
    reason = str(obs.get("stop_reason", ""))
    if reason.startswith(("menu_opened", "invalid_sample")):
        return reason.split("+")[0]
    return "menu_opened" if obs.get("mode") == 2 else None


def _entered_other_space(obs: dict[str, Any], start_cell: Any, start_interior: bool | None) -> bool:
    """A door was taken: the cell changed and the old or the new one is an interior. Walking over an
    exterior cell border (one worldspace, one grid) is not a change of place."""
    if obs.get("cell_id") == start_cell:
        return False
    return bool(P.is_interior(obs)) or bool(start_interior)


def nav_for(session: Any, obs: dict[str, Any]) -> Any:
    """The pathgrid to route on where `obs` stands: the worldspace graph outdoors, the current cell's own
    graph indoors (None when the cell has none). Never the worldspace graph indoors: interior coordinates
    would match Tamriel nodes that are nowhere near. A graph without `for_cell` (a test double) is used as
    it is."""
    grid = getattr(session, "nav", None)
    if grid is None:
        return None
    if not P.is_interior(obs):
        world = getattr(session, "world", None)
        if world:
            space = world.worldspace(obs.get("cell_id"))
            if hasattr(grid, "for_world"):
                floorroute.bridge(grid, world)
                land = grid.for_world(P.parse_hex_id(space))
                if land is not None:
                    lava = hasattr(world, "lava") and world.lava(obs["cell_id"]) is not None
                    floorroute.close_gaps(land, P.parse_hex_id(space), getattr(session, "ground", None), lava)
                    floorroute.let_through(land, levers.stand_open(session))
                return land
            if space != "0000003C":
                return None
        return grid
    pick = getattr(grid, "for_cell", None)
    if pick is None:
        return grid
    levers.tell(session)
    return pick(P.parse_hex_id(obs.get("cell_id")))


def _route(
    grid: Any, start: list[float], goal: list[float], avoid: list[list[float]], **kw: Any
) -> list[list[float]]:
    """Waypoints from `grid.route` without the goal itself."""
    try:
        return grid.route(start, goal, avoid=avoid, **kw)[:-1]
    except TypeError:  # a route() without off_factor
        return grid.route(start, goal, avoid=avoid)[:-1]


def route_length(start, waypoints, goal) -> int:
    """Estimate this leg along all waypoints, including the final approach."""
    points = [start, *waypoints, goal]
    return round(sum(math.dist(a[:3], b[:3]) for a, b in zip(points, points[1:], strict=False)))


def _descent(
    session: Any, grid: Any, start: list[float], goal: list[float], avoid: list[list[float]]
) -> list[list[float]]:
    if not getattr(session, "new_game", False) or not hasattr(grid, "descent"):
        return []
    if path := grid.descent(start, goal, avoid):
        return path
    cell = P.parse_hex_id((getattr(session, "cur", None) or {}).get("cell_id"))
    if not getattr(grid, "drops", None) or floorroute.chain(
            getattr(session, "nav", None), getattr(session, "world", None), cell, start, cell, goal) != []:
        return []  # no ledge here, or doors lead there
    return grid.off_ledge(start, goal, avoid)


def _off_ledge(grid: Any, before: dict[str, Any], after: dict[str, Any]) -> bool:
    """This fall is the drop that the way leads over."""
    return hasattr(grid, "drops_here") and grid.drops_here(before["pos"], after["pos"])


def _travel_pause(session: Any, obs: dict) -> tuple[int, str] | None:
    if frames := engagement.ramp_pause(session, obs):
        return frames, "wait_impact"
    if frames := engagement.approach_pause(session, obs):
        return frames, "wait_contact"
    return None


def steep_route(session: Any, obs: dict, goal: list, avoid: list | None = None) -> list | None:
    """Refuse shortcuts between floors. Outdoors require mapped joins at both ends."""
    pos = obs.get("pos")
    if not pos or not goal or not engagement.enabled(session):
        return None
    drop = pos[2] - goal[2]
    if drop <= BLIND_DROP_MAX or drop <= BLIND_DROP_SLOPE * _dist_xy(pos, goal) or swimming(obs):
        return None
    # sig_c09. Ordinary routing bridged disconnected levels with an off-grid
    # walk toward a door 2068 below the player. Only the upper bridge was safe.
    grid = nav_for(session, obs)
    if P.is_interior(obs):
        # c18: an ordinary route to a lower platform went straight into
        # the shaft. Preserve the normal ramp planner on connected floors.
        if not getattr(grid, "pts", None):
            return None
        here, there = (floorroute.part_at(grid, p, whole=True) for p in (pos, goal))
        apart = here is not None and there is not None and here != there
        return [] if apart and not _descent(session, grid, pos, goal, avoid or []) else None
    if not hasattr(grid, "anchored_route"):
        return []
    return grid.anchored_route(pos, goal, avoid=avoid or [])


def _over_pit(grid: Any, pos: list[float], way: list[list[float]], goal: list[float]) -> bool:
    return hasattr(grid, "over_pit") and grid.over_pit(way[-1] if way else pos, goal)


UNSAFE_DESCENT = "No connected path down. Stay on this level and survey for a door across the walkway."


def _island(session: Any, grid: Any, start: list[float], goal: list[float], avoid: list, ref: str) -> list:
    """AI-329: once an approach to this target has failed, enter a pathgrid island round it by its join
    to the rest of the grid, instead of the straight line over whatever blocked it."""
    if not getattr(session, "new_game", False) or not hasattr(grid, "island_route"):
        return []
    if not (getattr(session, "stuck_targets", None) or {}).get(ref):
        return []
    try:
        if wps := grid.island_route(start, goal, avoid=avoid, off_factor=OFF_GRID_LAND)[:-1]:
            return wps
        # AI-330: a goal past the grid's end (Sideways Cave's exit, 536 units beyond its last node)
        # plans as one straight line through the rock. Walk the grid to its nearest node first.
        if hasattr(grid, "tail_route") and not _route(grid, start, goal, avoid, off_factor=OFF_GRID_LAND):
            return grid.tail_route(start, goal, avoid=avoid, off_factor=OFF_GRID_LAND)[:-1]
    except (AttributeError, IndexError, KeyError, TypeError, ValueError):
        pass
    return []


LADDER_RESET = 150.0  # xy units walked on from wherever the unstuck ladder was used
LADDER_RESET_OPEN = 450.0  # ...where no waypoint shows that she got on
DOORWAY, DOOR_HEIGHT = 110.0, 150.0  # a way that crosses the plane of a door this near to it leads through it
LOCK_NEAR = 700.0  # xy units: a locked door met this near to where she is stuck may be the reason


def _fresh_ladder(rung: int, pos: list[float], climbed: list, far: float = LADDER_RESET) -> int:
    """AI-333: a waypoint reached well past where the unstuck ladder was last used gives it back in full.
    Haiku fe33 spent the ladder (its jump among it) on one rock lip in Sideways Cave, met the next lip
    four waypoints on with none left, and ended `stuck` after three steps there, every time.

    `climbed` holds where each rung began and, last, where the latest took her. Its step to the side is 270
    units long: at a fence across the way that alone gave the ladder back, and she went to and fro there and
    never jumped."""
    if rung and climbed and min(_dist_xy(pos, spot) for spot in climbed) > far:
        climbed.clear()
        return 0
    return rung


def _lock_met(locks: dict[str, list[float]], pos: list[float]) -> str | None:
    """The locked door met on this walk that may be why she is stuck here, not one far back on the way."""
    near = sorted((_dist_xy(pos, at), ref) for ref, at in locks.items())
    return near[0][1] if near and near[0][0] <= LOCK_NEAR else None


def _avoid_waypoint(grid: Any, avoid: list, wps: list, goal: list[float]) -> None:
    """Leave the waypoint the walker stuck on out of the next plan, unless the route cannot do without it
    (AI-331: a cave's chain of nodes). Then the unstuck ladder, a jump among it, gets over the lip."""
    if hasattr(grid, "splits") and grid.splits(wps[0], wps[1] if len(wps) > 1 else goal):
        return
    avoid.append(list(wps[0]))


def _barred(session: Any, grid: Any, obs: dict[str, Any], avoid: list, wps: list, seg_from: Any,
            goal: list[float]) -> str:
    """She is stopped on the way from `seg_from` to the next waypoint. Between two linked nodes the link gets
    a price, for this walk and the later ones: "round" when the plan now leads another way, "through" when it
    still leads over this link and has to be freed. "unknown" when it is no such link.

    Not with somebody standing there: they move on."""
    if not wps or seg_from is None or not hasattr(grid, "block") or not getattr(session, "new_game", False):
        return "unknown"
    if any(r["type"] in ("NPC_", "CREA") and not r["dead"] and r["dist"] <= IN_THE_WAY
           for r in P.nearby_raw(obs)):
        return "unknown"
    ahead = list(wps[0])
    if not grid.block(list(seg_from), ahead) and not grid.block(list(obs["pos"]), ahead):
        return "unknown"
    way = _route(grid, obs["pos"], goal, avoid, off_factor=OFF_GRID_LAND)
    before = way[:2] if len(way) > 1 and _dist_xy(way[0], obs["pos"]) <= WAYPOINT_ARRIVE else way[:1]
    return "through" if not way or ahead in [list(p) for p in before] else "round"


def _another_side(grid: Any, here: list[float], wps: list, goal: list[float], avoid: list,
                  turned: set) -> list[list[float]]:
    """The rest of the way, coming at the next waypoint from another side, when no route does without it.
    Once for each waypoint."""
    spot = tuple(wps[0])
    if spot in turned or not hasattr(grid, "other_side") or not grid.splits(
            wps[0], wps[1] if len(wps) > 1 else goal):
        return []
    turned.add(spot)
    way = grid.other_side(here, wps[0], avoid)
    return [*way, *wps] if way and route_length(here, way, wps[0]) <= ROUND_MAX else []


def detour(session, grid, obs, goal, avoid, bypassing=None):
    """Remember a locked approach in this area only. Never disable targeting the gate itself."""
    if not getattr(session, "new_game", False) or not hasattr(grid, "detour"):
        return []
    here = obs["pos"]
    gates = {}

    def direction(p, point, side):
        return sum((p[i] - point[i]) * side[i] for i in range(2))

    shut = {**getattr(session, "blocked_gates", {}), **{
        ref: row[:2] for ref, row in dict(getattr(session, "refused_gates", {})).items()
        if _turned_away(session, ref)}}
    for ref, (point, side) in shut.items():
        if (
            direction(here, point, side) > 0
            and direction(goal, point, side) < 0
            and _dist_xy(goal, point) > PICK_DIST
        ):
            gates[ref] = point
    path = grid.detour(here, goal, avoid, list(gates.values())) if gates else []
    if path and bypassing is not None:
        bypassing.update(gates)
    return path


def _through(grid: Any, here: list[float], goal: list[float], door: list[float],
             avoid: list[list[float]]) -> bool:
    """Whether the way from here to `goal` leads through this door. A locked room upstairs in the Grey Mare,
    under the crosshair, ended two walks to Valus, who stood right below it (life_01_012).

    Nobody nearer than the door on this side of it is behind it. At the meeting in the sewers a walk to
    Baurus, 75 units away, ended at the gate behind him (onward_try_035, AI-423)."""
    same_side = sum((goal[i] - door[i]) * (here[i] - door[i]) for i in range(2)) > 0
    if same_side and _dist_xy(here, goal) < _dist_xy(here, door):
        return False
    way = _route(grid, here, goal, avoid, off_factor=OFF_GRID_LAND) if grid is not None else []
    if not way:
        return True  # nothing is known but the straight line
    side = [here[i] - door[i] for i in range(2)]
    points = [here, *way, goal]
    for a, b in zip(points, points[1:], strict=False):
        before, after = (sum((p[i] - door[i]) * side[i] for i in range(2)) for p in (a, b))
        if before > 0 >= after:
            t = before / (before - after)
            at = [a[i] + t * (b[i] - a[i]) for i in range(3)]
            if _dist_xy(at, door) <= DOORWAY and abs(at[2] - door[2]) <= DOOR_HEIGHT:
                return True
    return False


def lock_key(session, obs, ref):
    """Static key association and live ownership. Only using the lock proves it worked."""
    index = getattr(session, "names_index", None)
    key = getattr(index, "lock_keys", {}).get(ref)
    if not key:
        return None
    return _key_status(session, obs, key)


def lock_hint(session, obs, ref):
    """Advisory only. Paired-door metadata does not give the walker permission to act."""
    if direct := lock_key(session, obs, ref):
        return direct
    index = getattr(session, "names_index", None)
    if getattr(index, "reciprocal_lock_keys", None) and (key := esm_names.reciprocal_key(index, ref)):
        return {**_key_status(session, obs, key), "source": "opposite side of paired door"}
    return None


KEY_NOTE = "You carry its key ({}): activate opens it."
KEY_NO_CRIME = (" The game marks every locked door that is not yours as a crime. With the key it is none, "
                "and nobody is alarmed.")


def key_held(session, obs, ref):
    """The name of the key to the locked door under the crosshair, if she carries it. The crime mark says
    nothing there: IsCrimeToActivate never asks for a key, and opening with one raises no alarm. It kept
    shara_after_014 out of the castle's private quarters for 25 decisions, with the Countess' own key."""
    if not ref or locked_target(obs) != ref:
        return None
    key = lock_hint(session, obs, ref) or {}
    return key["name"] if key.get("carried") else None


def _key_status(session, obs, key):
    bag = obs.get("possessions") or {}
    carried = any(
        P.fmt_id(P.parse_hex_id(item.get("id"))) == key and item.get("count", 0) > 0
        for item in bag.get("items", [])
    )
    complete = "items" in bag and bag.get("items_complete", bag.get("complete")) is True
    return {
        "id": key,
        "name": session.name_of(None, key) or key,
        "carried": carried if carried or complete else None,
    }


def _locked_passage(session, obs):
    """A locked transition to another cell does not seal a path across this one."""
    ref = locked_target(obs)
    # Require a positive XTEL match. Unknown doors may still be local gates.
    if ref and ref in (getattr(getattr(session, "names_index", None), "load_doors", None) or ()):
        return None
    return ref


def remember_gate(session, obs):
    """A lock prompt is evidence of a barrier from this direction, until the gate is used."""
    ref = _locked_passage(session, obs)
    if ref and (door := _find(obs, ref)) and door["type"] == "DOOR":
        if not hasattr(session, "blocked_gates"):
            session.blocked_gates = {}
        levers.lock(session, door)
        if (lock_key(session, obs, ref) or {}).get("carried"):
            session.blocked_gates.pop(ref, None)
            return
        point = door["pos"]
        session.blocked_gates[ref] = (point, [obs["pos"][i] - point[i] for i in range(2)])


REFUSED_FOR = 24.0  # game hours a gate that turned her away counts as shut


def _turned_away(session: Any, gate: str) -> bool:
    """Whether this gate refused her a while ago, and stands shut still."""
    from vibqa.play import loot

    known = session.__dict__.get("refused_gates") or {}
    if gate not in known:
        return False
    if _open_state(session, gate) in (1, 2) or not 0 <= loot._hours(session) - known[gate][2] < REFUSED_FOR:
        del known[gate]
        return False
    return True


def _turns_away(session: Any, gate: str, before: dict[str, Any]) -> bool:
    """The use of this gate brought up a message, and it stays shut: it has refused. The message is closed.

    "No matter how hard you try, the gate will not move", says the Arcane University to whoever is not in the
    guild. The walk took that for a menu that had come up, and went to the same gate 21 times (AI-841)."""
    from vibqa.play import care, loot

    if session.cur.get("mode") != 2 or not care._close_message(session):
        return False
    door = _find(session.cur, gate) or _find(before, gate)
    if session.cur.get("mode") != 1 or not door or _open_state(session, gate) != 3:
        return False
    point = door["pos"]
    session.__dict__.setdefault("refused_gates", {})[gate] = (
        point, [before["pos"][i] - point[i] for i in range(2)], loot._hours(session))
    return True


def _find(obs: dict[str, Any], ref: str) -> dict[str, Any] | None:
    for r in P.nearby_raw(obs):
        if r["ref"] == ref:
            return r
    return None


def _target_ref(obs: dict[str, Any]) -> str | None:
    tgt = obs.get("target")
    if not isinstance(tgt, dict) or int(obs.get("mode", 0)) != 1:
        return None
    return P.fmt_id(P.parse_hex_id(tgt.get("ref")))


def _mouse_lines(dx: int, dy: int, start: int = 0) -> tuple[list[str], int]:
    n = max(1, math.ceil(max(abs(dx), abs(dy)) / P.MAX_COUNTS_PER_FRAME))
    lines = []
    if dx or dy:
        for i, (sx, sy) in enumerate(zip(P._spread(dx, n), P._spread(dy, n), strict=True)):
            if sx or sy:
                lines.append(f"{start + i} mouse_move {sx} {sy}")
    return lines, n


# Walks hold the Run key (the seed saves' character walks otherwise: X3_run1 reached the door in 612 frames,
# walking took 1,700). VIBQA_PLAY_HOLD_RUN=0 walks.
HOLD_RUN = os.environ.get("VIBQA_PLAY_HOLD_RUN", "1").strip() != "0"


def walk_step(seq: int, bearing: float, dpitch: float = 0.0, *, run: bool = True, frames: int = 0
              ) -> P.TurnFile:
    """Re-aim by `bearing` degrees (and `dpitch`, used when swimming) over the first frames; hold forward
    unless the ref is far off-axis."""
    dx, dy = P.look_counts(bearing, dpitch)
    lines, n = _mouse_lines(dx, dy)
    frames = max(frames or STEP_FRAMES, n + 1)
    if abs(bearing) <= WALK_MAX_BEARING:
        fwd = P.KEY_DIK["forward"]
        lines += [f"0 key_down 0x{fwd:02X}", f"{frames - 1} key_up 0x{fwd:02X}"]
        if HOLD_RUN and run:  # the Run key too (it would invert Always Run, which the saves leave off)
            key = P.KEY_DIK["run"]
            lines += [f"0 key_down 0x{key:02X}", f"{frames - 1} key_up 0x{key:02X}"]
    return P.TurnFile(seq=seq, frames=frames, stop_on_target=False, lines=lines)


CLOSE = 90.0  # units from an exact spot. A running step covers 60, and the key stays down until the next one
CLOSE_PACE, CLOSE_FRAMES, CLOSE_TRIES = 2.0, 14, 12  # units a frame at a walk, until she has seen her own


def close_step(seq: int, bearing: float, dist: float, pace: float = CLOSE_PACE) -> P.TurnFile:
    """Turn to the spot, walk as far as it is, and let go of the key. In real time an ordinary step goes on
    until the next one is there: start_03_001 arrived under the window, and ran 50 units past it."""
    dx, dy = P.look_counts(bearing, 0.0)
    lines, n = _mouse_lines(dx, dy)
    n = n if lines else 0
    walk = max(2, min(CLOSE_FRAMES, round(dist / pace)))
    fwd = P.KEY_DIK["forward"]
    lines += [f"{n} key_down 0x{fwd:02X}", f"{n + walk} key_up 0x{fwd:02X}"]
    return P.TurnFile(seq=seq, frames=n + walk + 3, stop_on_target=False, lines=lines)


def _before_the_blade(session: Any, hold: int, ref: str | None) -> tuple[dict[str, Any], int]:
    """Stand still until it has swung past."""
    since = session.cur.get("world_frame")
    if (back := session.__dict__.get("_swing_back")) and session.cur.get("pos"):
        trip.because(session, "rocks come down over her: back the way she came", ref)
        bearing = P.bearing_deg(session.cur["pos"], P.yaw_deg_of(session.cur) or 0.0, back)
        obs = session.step(walk_step(session.seq, bearing), "swing_back")
        trip.waited(session, since)
        return obs, int(obs.get("frames_run", 0))
    trip.because(session, "a trap moves across the way: waits for it to pass", ref)
    obs = session.step(P.TurnFile(session.seq, hold, False), "swing_wait")
    trip.waited(session, since)
    trip.because(session, "runs through behind it", ref)
    return obs, int(obs.get("frames_run", 0))


def unstuck_step(seq: int, rung: int) -> P.TurnFile:
    lines: list[str] = []
    t = 0
    for key, frames, with_fwd in UNSTUCK[rung]:
        dik = P.KEY_DIK[key]
        if key == "jump":
            lines += [f"{t} key_down 0x{dik:02X}", f"{t + 3} key_up 0x{dik:02X}"]
        else:
            lines += [f"{t} key_down 0x{dik:02X}", f"{t + frames - 1} key_up 0x{dik:02X}"]
        if with_fwd:
            fwd = P.KEY_DIK["forward"]
            lines += [f"{t} key_down 0x{fwd:02X}", f"{t + frames - 1} key_up 0x{fwd:02X}"]
        t += frames
    return P.TurnFile(
        seq=seq, frames=t, stop_on_target=False, lines=sorted(lines, key=lambda s: int(s.split()[0]))
    )


FLAT_DOOR, LIES = 200.0, 30.0  # its radius at most; how far its middle is above its hinge at most
GLANCE = 150.0  # radius of what is seen whole from beside it. The middle of an altar or a gate says little


def eye_z(obs: dict[str, Any]) -> float:
    """The height of her eyes in the world. The session knows it from her race. Swimming too: the reference
    sits at the feet, head above water."""
    return float(obs["pos"][2]) + float(obs.get("eye") or bodies.CAMERA)


def drawn_at(ent: dict[str, Any]) -> list[float] | None:
    """The middle of what is drawn for this thing, when it is small enough to aim at (AI-370).

    shara_kv_p2 stood beside the Sigil Keeper it had killed and aimed at the body's reference position for 80
    steps. The body lay 11 degrees to the left, and was sliding down a ramp."""
    mid, rad = ent.get("mid"), ent.get("rad")
    if not mid or not isinstance(rad, (int, float)):
        return None
    # A door as high as its own hinge lies in the floor or the ceiling. In the flooded shaft of the Test of
    # Courage the middle of one is 103 beside the hinge, and she looked for it above that (AI-494).
    flat = ent.get("type") == "DOOR" and rad <= FLAT_DOOR and abs(mid[2] - ent["pos"][2]) < LIES
    return mid if rad <= GLANCE or ent.get("apart") or flat else None


def aim_pitch_deg(obs: dict[str, Any], ent: dict[str, Any], dist: float) -> float:
    """Pitch change that levels the view on the ref's lower half (positive looks down)."""
    cur = P.pitch_deg_of(obs) or 0.0
    eye = eye_z(obs)
    # A person's middle; a creature (a fish, a corpse) lies low around its origin. A door's reference
    # sits at its base: AI-316 aimed 15 units above it from 48 away and pitched the view 80 degrees down.
    rise = {"NPC_": 60.0, "DOOR": DOOR_AIM_RISE}.get(ent.get("type"), 15.0)
    aim_z = float(ent["pos"][2]) + rise
    if mid := drawn_at(ent):
        aim_z, dist = mid[2], math.dist(obs["pos"][:2], mid[:2])
        if ent.get("apart"):  # the middle of a ladder is far overhead: its part at eye level
            aim_z = max(mid[2] - ent["rad"], min(mid[2] + ent["rad"], eye))
    want = math.degrees(math.atan2(eye - aim_z, max(dist, 1.0)))
    return max(-60.0, min(60.0, want - cur))


STILL = P.ITEM_TYPES | {"FLOR", "CONT"}  # what lies or stands where it is until she takes it


def next_at_hand(obs: dict[str, Any], rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """`rows` with those she reaches from where she stands first, the smallest turn of the view before the
    others. By distance alone the view went to and fro between things that lay side by side (AI-847)."""
    if not obs.get("pos"):
        return rows
    yaw = P.yaw_deg_of(obs) or 0.0

    def turn(row: dict[str, Any]) -> float | None:
        spot = drawn_at(row) or row["pos"]
        eye = (*obs["pos"][:2], eye_z(obs))
        if not spot or row["dist"] > ARRIVE_DIST or math.dist(eye, spot) > PICK_DIST:
            return None
        return abs(P.bearing_deg(obs["pos"], yaw, spot)) + abs(aim_pitch_deg(obs, row, row["dist"]))

    near = {id(row): turn(row) for row in rows}
    return sorted(rows, key=lambda row: (near[id(row)] is None, near[id(row)] or 0.0))


def _view_on(obs: dict[str, Any], ent: dict[str, Any], bearing: float, pitch: float) -> float:
    """`pitch`, or for the last steps to a thing that keeps still: on it, and not level. She looked up for
    every two steps between two plants, and down again at the next (AI-847)."""
    if ent["type"] not in STILL or ent["dist"] > 2 * PICK_DIST or (
            abs(bearing) > WALK_MAX_BEARING or swims(obs)):
        return pitch
    return aim_pitch_deg(obs, ent, max(LOW_FIXTURE_MIN, ent["dist"] - CLOSE))


# Aim points around the ref, as (yaw, pitch) offsets in degrees from the line of sight to it.
AIM_OFFSETS = ((0.0, 0.0), (-10.0, 0.0), (10.0, 0.0), (0.0, 12.0), (0.0, -12.0), (-20.0, 0.0), (20.0, 0.0))
AIM_MAX_STEPS = 12
CONFIRM_FRAMES = 6  # still frames after the crosshair finds the ref, to see that it stays on it
CONFIRM_MAX = 4
SWEEP_YAWS = (0.0, -15.0, 15.0)  # headings (off the line to the ref) of the fallback sweep
SWEEP_PITCHES = (-60.0, 0.0, 60.0, 80.0)  # absolute pitches: start looking up, then down in stages
DOOR_AIM_RISE = 64.0  # about the middle of a door, above its base reference point
LEVEL_AFTER_MISS = 30.0  # a missed aim steeper than this is levelled before control returns


PAGE_SHARE = 0.75  # of a page to scroll on by, so that two looks at a list overlap
LOW_FIXTURE_REACH = PICK_DIST - 8.0  # eye-to-center distance to stop at for a low activator
LOW_FIXTURE_MIN = 45.0  # never ask to stand closer than this (a fixture's own body is in the way)
OTHER_SIDE = 260.0  # a walkable point this near a thing may show it from another side
OTHER_ANGLE = 0.7  # cosine: at least 45 degrees round it
OTHER_WAY = 1500.0  # and no longer way than this for one more look


def low_fixture_reach(obs: dict, ent: dict) -> float:
    """How close (xy) to walk before aiming at an activator below eye level.

    AI-308: Haiku v17cg stopped about 100 units from Anvil's Altar of the Nine, a floor-level
    octagon. Its central bowl was then ~169 units from the eye, beyond the 150-unit activate pick, so
    the aim fell back to a steep sweep that landed on the rim: the HUD showed no prompt and activate
    did nothing. The run that worked stood ~70 units away with the crosshair on the bowl.
    """
    if ent.get("type") != "ACTI" or not obs.get("pos"):
        return ARRIVE_DIST
    drop = eye_z(obs) - (float(ent["pos"][2]) + 15.0)
    if drop <= 0 or drop >= LOW_FIXTURE_REACH:
        return ARRIVE_DIST
    return max(LOW_FIXTURE_MIN, min(ARRIVE_DIST, math.sqrt(LOW_FIXTURE_REACH**2 - drop**2)))


def _fine_aim(obs: dict, ent: dict, side: int) -> tuple[float, float]:
    """Probe the near face of a small item at its own height, a few units either side."""
    dist = max(1.0, ent["dist"])
    yaw = side * min(8.0, math.degrees(math.atan2(3.0, dist)))
    height = eye_z(obs) - ent["pos"][2]
    pitch = math.degrees(math.atan2(height, max(dist - 8.0, dist / 2)))
    return yaw, pitch - (P.pitch_deg_of(obs) or 0.0)


COMB_STEP = 2.0  # degrees between two looks at a thing that is mostly hidden. A long look turns 5 a frame


def _comb(session: Any, ref: str, obs: dict[str, Any]) -> tuple[dict[str, Any], int, int]:
    """Look for the part of a small thing that shows, over its whole width, in three rows.

    Gelebourne's Journal lies behind drawers in an inn, with a red edge showing. shara_after_051 swept over
    it from nearby and never had it under the crosshair (AI-446)."""
    steps = frames = 0
    ent = _find(obs, ref)
    if ent is None or ent["type"] not in P.ITEM_TYPES or not ent.get("rad"):
        return obs, steps, frames
    spot = drawn_at(ent) or ent["pos"]
    flat = max(1.0, math.dist(obs["pos"][:2], spot[:2]))
    far = math.hypot(flat, eye_z(obs) - spot[2])
    wide, high = (min(12.0, math.degrees(math.atan2(ent["rad"], d))) for d in (flat, far))
    middle = math.degrees(math.atan2(eye_z(obs) - spot[2], flat))
    n = max(1, math.ceil(wide / COMB_STEP))
    for row, up in enumerate((0.0, -0.6, 0.6)):
        for k in range(-n, n + 1) if row % 2 == 0 else range(n, -n - 1, -1):
            yaw = P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, spot) + wide * k / n
            obs = session.step(P.compile_action(
                {"type": "look", "yaw_deg": P.wrap180(yaw), "stop_on_target": True,
                 "pitch_deg": middle + up * high - (P.pitch_deg_of(obs) or 0.0)}, session.seq), "comb")
            steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
            if _target_ref(obs) == ref or obs.get("mode", 1) != 1 or trip.met(session, obs):
                return obs, steps, frames
    return obs, steps, frames


STREWN_PITCHES = (64.0, 52.0, 76.0, 38.0)  # rings on the floor around her, about 55 to 90 units away
STREWN_SPIN = 3.0  # degrees a frame: 5 units of floor, and an arm is 10 wide
STREWN_RING = 0.6  # of the radius of the remains: where to stand next, once their two centres gave nothing
STREWN_CLOSE = 40.0
SLID_RIM = 0.85  # of the radius: the place of death this far from the middle is on the rim
SLID_TRIES = 3
STREWN_LOOKS = 40  # looks of one ring at most: every change of what is under the crosshair ends one


def strewn(row: dict[str, Any] | None) -> bool:
    """Whether this body lies in pieces: what is drawn of it is far wider than anybody is long."""
    return bool(row and row.get("dead") and row.get("mid") and isinstance(row.get("rad"), (int, float))
                and row["rad"] > GLANCE)


def slid(row: dict[str, Any] | None) -> list[float] | None:
    """Where the body lies that slid away from its own glow, or None.

    The game goes on saying that a Will-o-the-Wisp is where it died, and its glow stays there. Its body slides
    down the slope, 900 units in one case and 6,700 in another. What is drawn is one ball around both, so with
    the glow on the rim the body is at the rim across. batch1_good_054 looked around the place of death and
    the middle for 700 steps (AI-740)."""
    if not strewn(row) or not row.get("point"):
        return None
    if math.dist(row["mid"], row["point"]) < SLID_RIM * row["rad"]:
        return None  # pieces on all sides
    return [2.0 * m - p for m, p in zip(row["mid"], row["point"], strict=True)]


def rummage(session: Any, ref: str) -> dict[str, Any]:
    """Look for a piece of a body that came apart, over the floor it is strewn on.

    Warden Kastav has the key to his prison. His bones lay over four metres, an arm to the left of a boulder
    and one behind it, and shara_after_061 aimed at the middle of them nine times: at the boulder (AI-488).

    Or for one that is smaller than its glow. Of a Will-o-the-Wisp some drops are left on the floor, and the
    middle of what is drawn hangs above them. rt_shara_59 stood 95 units from that and 190 from the drops, and
    went to buy the Glow Dust (AI-740)."""
    steps = frames = 0
    row = _find(session.cur, ref)

    def done(outcome: str, **extra: Any) -> dict[str, Any]:
        return {"outcome": outcome, "steps": steps, "frames": frames, **extra}

    def look(turn: P.TurnFile, kind: str) -> str | None:
        """One step of it, and what ends the search, if anything does."""
        nonlocal steps, frames
        obs = session.step(turn, kind)
        steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
        if _target_ref(obs) == ref:
            return "arrived"
        if obs.get("mode", 1) != 1:
            return "menu_opened"
        return "hostile_near" if trip.met(session, obs) else None

    def tilt(pitch: float, kind: str) -> str | None:
        return look(P.compile_action(
            {"type": "look", "yaw_deg": 0.0, "stop_on_target": True,
             "pitch_deg": pitch - (P.pitch_deg_of(session.cur) or 0.0)}, session.seq), kind)

    def spin(yaw: float) -> str | None:
        n = max(1, math.ceil(yaw / STREWN_SPIN))
        parts = P._spread(P.look_counts(yaw, 0.0)[0], n)
        moves = [f"{i} mouse_move {part} 0" for i, part in enumerate(parts)]
        return look(P.TurnFile(session.seq, n + 1, True, moves), "rummage")

    def search(spot: Any) -> dict[str, Any] | None:
        """Go there and look over the floor around. None: nothing of it is there, or no way leads there."""
        nonlocal steps, frames
        walk = travel(session, list(spot))
        steps, frames = steps + walk.get("steps", 0), frames + walk.get("frames", 0)
        if _target_ref(session.cur) == ref:
            return done("arrived")
        if walk.get("outcome") in ("hostile_near", "hp_drop", "hazard_near", "menu_opened", "fell",
                                   "cell_changed", "low_breath"):
            return done(walk["outcome"], **{k: walk[k] for k in ("hazard", "hostile", "hint") if walk.get(k)})
        if walk.get("outcome") != "arrived":
            return None
        for _ in range(8):  # `travel` stops 110 units off, and from there the floor is out of reach
            at = session.cur["pos"]
            if _dist_xy(at, spot) <= STREWN_CLOSE:
                break
            if end := look(walk_step(session.seq, P.bearing_deg(
                    at, P.yaw_deg_of(session.cur) or 0.0, spot)), "walk"):
                return done(end)
            if _dist_xy(session.cur["pos"], at) < 5.0:
                break
        if abs(spot[2] - session.cur["pos"][2]) >= OFF_LEVEL:
            return None  # right below it: it is not on this floor
        for pitch in STREWN_PITCHES:
            if end := tilt(pitch, "rummage"):
                return done(end)
            left = 360.0
            for _ in range(STREWN_LOOKS):
                before = P.yaw_deg_of(session.cur) or 0.0
                if end := spin(min(left, 90.0)):
                    return done(end)
                left -= max(STREWN_SPIN, abs(P.wrap180((P.yaw_deg_of(session.cur) or 0.0) - before)))
                if left <= 0.0:
                    break
        return None

    if not (row and row.get("dead") and row.get("mid")):
        return done("arrived_no_target")
    for _ in range(SLID_TRIES):  # it may still be sliding when she gets there
        if not (end := slid(_find(session.cur, ref))):
            break
        if found := search(end):
            return found
        if not (now := slid(_find(session.cur, ref))) or math.dist(now, end) < STREWN_CLOSE:
            break
    row = _find(session.cur, ref) or row
    mid, out = row["mid"], row["rad"] * STREWN_RING if strewn(row) else 0.0
    ring = [[mid[0] + out * x, mid[1] + out * y, mid[2]] for x, y in ((1, 0), (0, 1), (-1, 0), (0, -1))]
    for spot in (row["point"], mid, *(ring if out else ())):
        if found := search(spot):
            return found
        # Up on a wall, with no way there: the rest of it is not on this floor either. Veyra looked for a
        # skeleton on the ramparts of Fort Grief in four places on the ground below (AI-904).
        if spot is row["point"] and spot and abs(spot[2] - session.cur["pos"][2]) >= OFF_LEVEL:
            break
    tilt(0.0, "level")
    return done("arrived_no_target")


def _aim(session: Any, ref: str, obs: dict[str, Any], steps: int, frames: int, done: Any, *,
         hidden: bool = False) -> dict[str, Any]:
    """Face the ref and level the view on it, then try the points of AIM_OFFSETS. Every look is computed
    from the current pose, so a look that a passing target stopped early is simply resumed. `hidden`: it
    could not be seen from another place already."""
    if gate := levers.at_gate(session, ref):
        return done("arrived", steps=steps, frames=frames, next=gate)
    trip.because(session, "at it: brings it under the crosshair", ref)
    i = 0
    n = 0
    barred = None  # a locked door between her and somebody near enough to speak to
    while i < len(AIM_OFFSETS) and n < AIM_MAX_STEPS:
        ent = _find(obs, ref)
        if ent is None:
            return done("lost")
        yaw = P.yaw_deg_of(obs) or 0.0
        b = P.bearing_deg(obs["pos"], yaw, drawn_at(ent) or ent["pos"])
        if 1 <= i <= 3 and getattr(session, "new_game", False) and ent["type"] in P.ITEM_TYPES:
            # A wide sweep can jump straight from one neighboring item to the other.
            # Keep the initial aim, the same look budget and the broad fallback.
            oy, dpitch = _fine_aim(obs, ent, (0, -1, 1)[i - 1])
        else:
            oy, op = AIM_OFFSETS[i]
            dpitch = aim_pitch_deg(obs, ent, ent["dist"]) + op
            if (
                abs(oy) == 20 and getattr(session, "new_game", False)
                and ent["type"] == "DOOR" and ent["dist"] <= ARRIVE_DIST
                and (obs.get("target") or {}).get("form_type") == 28
            ):
                # A door pivot can lie on a static center post. Use the two
                # outer looks to check either side at eye level. A fixed angle
                # spans less and less of the door as the player gets closer.
                side = math.degrees(math.atan2(64.0, ent["dist"]))
                oy = math.copysign(min(65.0, side), oy)
                dpitch = -(P.pitch_deg_of(obs) or 0.0)
        dyaw = P.wrap180(b + oy)
        dpitch = max(-60.0, min(60.0, dpitch))
        if abs(dyaw) < 0.3 and abs(dpitch) < 0.3:
            i += 1
            continue
        # The first look goes to the middle of it, past whatever lies on the way: stopping there took a
        # second look in 111 of 125 (AI-847). The others search, and stop at the first bit of it.
        tf = P.compile_action(
            {"type": "look", "yaw_deg": dyaw, "pitch_deg": dpitch, "stop_on_target": i > 0 or hidden},
            session.seq,
        )
        before, obs = obs, session.step(tf, "aim")
        n += 1
        steps += 1
        frames += int(obs.get("frames_run", 0))
        if getattr(session, "new_game", False) and danger.travel_hazard(before, obs) == "fell":
            # stop_a_s2 aimed at a chest for twenty looks on her way down a shaft.
            return done("fell", steps=steps, frames=frames, _obs=obs, hint=FELL_HINT)
        if obs.get("mode", 1) != 1:  # a quest's box came up: shara_after_050 looked at it nineteen times
            return done("menu_opened", steps=steps, frames=frames, _obs=obs)
        if foe := trip.met(session, obs):
            return done("hostile_near", steps=steps, frames=frames, _obs=obs, hostile=foe, hint=trip.MET)
        if (
            getattr(session, "new_game", False) and ent["type"] in ("NPC_", "CREA")
            and not ent.get("dead") and obs.get("mode") == 1 and (block := locked_target(obs))
        ):
            # A prisoner is spoken to between the bars. Jorundr of Bruma stood 98 units from batch1_knight_056
            # with a bar before the crosshair, and the first look ended the visit. From 4 units beside
            # that spot another had talked to him (AI-837).
            if ent["dist"] > PICK_DIST:
                return done("locked_door", blocked_by=block, steps=steps, frames=frames, _obs=obs)
            barred = block
        if _target_ref(obs) == ref:
            break
        if not str(obs.get("stop_reason", "")).startswith("target_changed"):
            i += 1  # reached this aim point without the ref: next point
    if barred and _target_ref(obs) != ref:
        return done("locked_door", blocked_by=barred, steps=steps, frames=frames, _obs=obs)
    ent = _find(obs, ref)
    if (getattr(session, "in_passing", False) and ent and ent["type"] in P.ITEM_TYPES
            and _target_ref(obs) != ref):
        # A potato by the road. Something lies in front of it, and the search below takes five seconds.
        return done("arrived_no_target", steps=steps, frames=frames, _obs=obs)
    if hidden and _target_ref(obs) != ref:
        trip.because(session, "not seen from the other side either: looks along its outline", ref)
        obs, more, spent = _comb(session, ref, obs)
        steps, frames = steps + more, frames + spent
        if obs.get("mode", 1) != 1:
            return done("menu_opened", steps=steps, frames=frames, _obs=obs)
        if foe := trip.met(session, obs):
            return done("hostile_near", steps=steps, frames=frames, _obs=obs, hostile=foe, hint=trip.MET)
    # A corpse's reference position can sit well off where its body came to rest (a fish floats): sweep the
    # view from high to low on a few headings; a look stops as soon as the crosshair crosses the ref.
    for oy in SWEEP_YAWS:
        if _target_ref(obs) == ref:
            break
        ent = _find(obs, ref)
        if ent is None:
            return done("lost")
        yaw = P.yaw_deg_of(obs) or 0.0
        dyaw = P.wrap180(P.bearing_deg(obs["pos"], yaw, drawn_at(ent) or ent["pos"]) + oy)
        trip.because(session, "not under the crosshair where it should be: sweeps the view up and down", ref)
        for k, target_pitch in enumerate(SWEEP_PITCHES):
            dpitch = target_pitch - (P.pitch_deg_of(obs) or 0.0)
            tf = P.compile_action(
                {
                    "type": "look",
                    "yaw_deg": dyaw if k == 0 else 0.0,
                    "pitch_deg": max(-70.0, min(70.0, dpitch)),
                    "stop_on_target": k > 0,
                },
                session.seq,
            )
            obs = session.step(tf, "sweep")
            steps += 1
            frames += int(obs.get("frames_run", 0))
            if _target_ref(obs) == ref:
                break
    # A tent's exit door can have its reference point at the peak above the centre pole while the
    # flap is at eye level on the wall. DeepSeek v15ay (`20261218_181043_b0e3`) stood under Savlian
    # Matius's tent door (dz 126, 30 units away) for 12 turns, every look landing on the pole.
    # Turn a full circle at eye level and stop as soon as the crosshair crosses the door.
    ent = _find(obs, ref)
    if (
        _target_ref(obs) != ref and getattr(session, "new_game", False) and ent
        and ent.get("type") == "DOOR" and float(ent["pos"][2]) - float(obs["pos"][2]) > ELEVATED_DOOR_DZ
    ):
        level = -(P.pitch_deg_of(obs) or 0.0)
        trip.because(session, "a door above her that she cannot see: turns a full circle", ref)
        for k in range(RING_LOOKS):
            tf = P.compile_action(
                {"type": "look", "yaw_deg": 360.0 / RING_LOOKS, "pitch_deg": level if k == 0 else 0.0,
                 "stop_on_target": True},
                session.seq,
            )
            obs = session.step(tf, "ring")
            steps += 1
            frames += int(obs.get("frames_run", 0))
            if _target_ref(obs) == ref:
                break
    ent = _find(obs, ref)
    if (
        _target_ref(obs) != ref and ent and ent.get("type") == "DOOR"
        and float(ent["pos"][2]) - float(obs["pos"][2]) > ELEVATED_DOOR_DZ
        and (rot := door_rot(session, ref)) is not None
    ):
        obs, more_steps, more_frames, halt = _probe_door_face(session, ref, obs, ent, rot)
        steps += more_steps
        frames += more_frames
        if halt:  # no further input after a menu, a cell change or a hit
            return done(halt, steps=steps, frames=frames, _obs=obs)
    if _target_ref(obs) != ref and abs(P.pitch_deg_of(obs) or 0.0) > LEVEL_AFTER_MISS:
        # AI-316: Haiku v17cs (`20261219_150623_f3eb` t156-t161) was left looking at the floor after the
        # sweep missed a door, with four imps attacking; it spent turns on look before it could act.
        tf = P.compile_action(
            {"type": "look", "yaw_deg": 0.0, "stop_on_target": True,
             "pitch_deg": max(-70.0, min(70.0, -(P.pitch_deg_of(obs) or 0.0)))},
            session.seq,
        )
        obs = session.step(tf, "level")
        steps += 1
        frames += int(obs.get("frames_run", 0))
    # `done` reads the step and frame counts from the enclosing go_to through these extras.
    outcome = "arrived" if _target_ref(obs) == ref else "arrived_no_target"
    return done(outcome, steps=steps, frames=frames, _obs=obs)


DOOR_PROBE_FLOOR = (80.0, 140.0, 200.0, 260.0)  # floor samples along a door axis, from its pivot
DOOR_PROBE_OUT = 280.0  # walk this far out along an axis before turning back
DOOR_PROBE_IN = 40.0  # and back to this far from the pivot
DOOR_PROBE_MS = 300.0
DOOR_PROBE_MAX_STEPS = 60
DOOR_PROBE_HEADING = 6.0  # degrees off the axis (or pitch off level) before walking: look again first
DOOR_PROBE_LEAD = 150.0  # steer at the axis this far ahead
DOOR_PROBE_HP_DROP = 10.0


def door_rot(session: Any, ref: str | None) -> float | None:
    """A door reference's z rotation in radians (esm_names), or None."""
    idx = getattr(session, "names_index", None)
    rot = (getattr(idx, "door_rot", None) or {}).get(ref) if ref else None
    return float(rot) if rot is not None else None


def door_axes(grid: Any, pivot: list[float], z: float, rot: float) -> list[tuple[float, float]]:
    """The door's own axes (local +x, +y, -x, -y as world xy) with walkable floor at our height."""
    from vibqa.play import navguide  # navguide imports this module

    if not hasattr(grid, "near"):
        return []
    c, s = math.cos(rot), math.sin(rot)
    scored = []
    for k, (ux, uy) in enumerate(((c, -s), (s, c), (-c, s), (-s, -c))):
        hits = 0
        for n, r in enumerate(DOOR_PROBE_FLOOR):
            x, y = pivot[0] + ux * r, pivot[1] + uy * r
            # Interior pathgrids are sparse: the floor through a doorway can be one long link.
            if any(abs(grid.pts[i][2] - z) <= 48.0 for _, i in grid.near(x, y, 48.0)) or (
                navguide._on_grid_near(grid, [x, y, z])
            ):
                hits += 1
            elif n == 0:
                break
        if hits >= 3:
            scored.append((-hits, k, (ux, uy)))
    return [u for _, _, u in sorted(scored)]


def _probe_door_face(
    session: Any, ref: str, obs: dict[str, Any], ent: dict[str, Any], rot: float
) -> tuple[dict[str, Any], int, int, str | None]:
    """Walk out along each floored door axis looking ahead, then back looking at the pivot.

    sig_p37 (t4880-t4923) held the Sigil Keep Key under the Citadel Hall Door's pivot, 248 units
    up, for 40 turns: from there the panel stood ~180 units out on the door's local +x, past the
    150-unit pick, so every look missed. Runs that opened it stood 64-185 units out on that axis.
    The last value is why it stopped early (`menu_opened`, `cell_changed`, `hp_drop`, `lost`), or None.
    """
    steps = frames = 0
    grid = nav_for(session, obs)
    pivot = [float(v) for v in ent["pos"]]
    cell = obs.get("cell_id")
    hp0 = obs.get("hp")

    def halted(o: dict[str, Any]) -> str | None:
        # Checked after every step, before its position is read or another step is sent.
        if o.get("cell_id") != cell:
            return "cell_changed"
        if o.get("mode") not in (None, 1, "game"):
            return "menu_opened"
        hp = o.get("hp")
        if isinstance(hp, (int, float)) and (
            hp <= 0 or (isinstance(hp0, (int, float)) and hp0 - hp >= DOOR_PROBE_HP_DROP)
        ):
            return "hp_drop"
        if not isinstance(o.get("pos"), (list, tuple)) or len(o["pos"]) < 3:
            return "lost"
        return None

    for ax, ay in door_axes(grid, pivot, float(obs["pos"][2]), rot):
        for sign in (1.0, -1.0):
            stalls = 0
            while _target_ref(obs) != ref and steps < DOOR_PROBE_MAX_STEPS:
                along = (obs["pos"][0] - pivot[0]) * ax + (obs["pos"][1] - pivot[1]) * ay
                if (sign > 0 and along >= DOOR_PROBE_OUT) or (sign < 0 and along <= DOOR_PROBE_IN):
                    break
                # Steer onto the axis a little ahead, not parallel to it: a start off to the side
                # would otherwise keep its offset past the door's narrow pick band.
                ahead = along + sign * DOOR_PROBE_LEAD
                goal = [pivot[0] + ax * ahead, pivot[1] + ay * ahead, obs["pos"][2]]
                err = P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, goal)
                pitch = P.pitch_deg_of(obs) or 0.0
                if abs(err) > DOOR_PROBE_HEADING or abs(pitch) > DOOR_PROBE_HEADING:
                    # A look that a passing target stopped early is resumed, never walked on.
                    action = {"type": "look", "yaw_deg": err, "pitch_deg": -pitch, "stop_on_target": True}
                    moved = None
                else:
                    action = {"type": "move", "dir": "forward", "ms": DOOR_PROBE_MS, "stop_on_target": True}
                    moved = list(obs["pos"])
                obs = session.step(P.compile_action(action, session.seq), "probe")
                steps += 1
                frames += int(obs.get("frames_run", 0))
                if halt := halted(obs):
                    return obs, steps, frames, halt
                if moved is not None:
                    stalls = stalls + 1 if _dist_xy(moved, obs["pos"]) < 8.0 else 0
                    if stalls >= 2:
                        break
            if _target_ref(obs) == ref or steps >= DOOR_PROBE_MAX_STEPS:
                return obs, steps, frames, None
    return obs, steps, frames, None


def _offset_approach(grid, pos, ent, avoid, *, occluded=False):
    """After a blocked direct leg, approach a raised fixture via a nearby connected floor."""
    goal = ent["pos"]
    ceiling = EYE_HEIGHT + PICK_DIST if occluded else PICK_DIST
    if (
        ent["type"] not in ("ACTI", "CONT") and ent["type"] not in P.ITEM_TYPES
        or not EYE_HEIGHT < goal[2] - pos[2] <= ceiling
        or _dist_xy(pos, goal) > 3 * PICK_DIST or not hasattr(grid, "near")
    ):
        return []
    for d, i in grid.near(*goal[:2], PICK_DIST * 1.5)[:16]:
        floor = list(grid.pts[i])
        if (
            d <= PICK_DIST or not EYE_HEIGHT < goal[2] - floor[2] <= ceiling
            or abs(pos[2] - floor[2]) > 48 or _dist_xy(pos, floor) <= WAYPOINT_ARRIVE
        ):
            continue
        if occluded and sum((pos[k] - goal[k]) * (floor[k] - goal[k]) for k in (0, 1)) >= 0:
            continue  # Another approach from this side is likely to hit the same wall.
        path = _route(grid, pos, floor, avoid, off_factor=OFF_GRID_LAND)
        if len(path) < 2 or path[-1] != floor or any(abs(p[2] - floor[2]) > 48 for p in path):
            continue
        # Keep the final corner until we are alongside the fixture. A full waypoint arrival radius
        # here can cut back across the very obstruction this detour is intended to bypass.
        return [*path, [goal[0], goal[1], floor[2]]]
    return []


def _someone_before(obs, ref) -> bool:
    """Whether another person stands in the line to this one. Caminalda did, before Arielle Jurard, and
    onward_try_010 walked up to the two of them and turned away five times."""
    target = obs.get("target") or {}
    return target.get("form_type") == 35 and _target_ref(obs) != ref


def _other_side(grid, pos, ent, avoid, someone=False):
    """A way to look at a thing from elsewhere, when a post, a shelf or a counter is before it here.
    Or at a person, when it is `someone` else.

    life_01_011 stood behind a beam with a sack within arm's reach. In 60 sessions `loot` searched 263 things
    and left 86 as out of reach. The Unusual Painting in Castle Chorrol hangs behind crates.
    The shortest walk decides: Gelebourne's Journal lies behind the drawers of an inn room, and the place
    nearest to it is in the next room, behind the wall (shara_after_050)."""
    goal = ent["pos"]
    if ent["type"] not in ("CONT", "ACTI") and ent["type"] not in P.ITEM_TYPES and not (
            someone and ent["type"] == "NPC_") or not hasattr(grid, "near"):
        return []
    here = (pos[0] - goal[0], pos[1] - goal[1])
    best: list[list[float]] = []
    least = OTHER_WAY
    for d, i in grid.near(*goal[:2], OTHER_SIDE):
        spot = list(grid.pts[i])
        there = (spot[0] - goal[0], spot[1] - goal[1])
        if d < WAYPOINT_ARRIVE / 4 or not -60 <= goal[2] - spot[2] <= PICK_DIST:
            continue
        if here[0] * there[0] + here[1] * there[1] > OTHER_ANGLE * math.hypot(*here) * d:
            continue  # the same side
        path = _route(grid, pos, spot, avoid, off_factor=OFF_GRID_LAND)
        if path and path[-1] == spot and (far := route_length(pos, path, spot)) <= least:
            best, least = path, far - 1.0  # of two alike the one nearer to it
    return best


def interaction_approach(session, ref, kind, pos):
    """Route elevated controls and shelf items to a reachable floor like a door landing."""
    if landing := door_approach(session, ref):
        return landing
    if not getattr(session, "new_game", False) or not pos:
        return None
    if kind not in ("ACTI", "DOOR", "CONT") and kind not in P.ITEM_TYPES:
        return None
    grid = nav_for(session, session.cur)
    if not P.is_interior(session.cur) or not hasattr(grid, "near"):
        return None
    nearby = grid.near(*pos[:2], PICK_DIST)
    for _, i in nearby:
        floor = grid.pts[i]
        dz = pos[2] - floor[2]
        if -60 <= dz <= EYE_HEIGHT:
            return None
        if EYE_HEIGHT < dz <= PICK_DIST:
            return list(floor)

    if kind != "DOOR" or not ref or is_load_door(session, ref):
        return None
    # Tall local gates can have a pivot above the opening. Use a close floor point only
    # when its links confirm a corridor and the surrounding graph offers one plausible story.
    max_drop = 288.0
    floor_tolerance = 48.0
    for distance, i in nearby:
        if distance > 72.0:
            break
        floor = grid.pts[i]
        if not PICK_DIST < pos[2] - floor[2] <= max_drop:
            continue
        floor_links = {
            j
            for j in grid.adj[i]
            if abs(grid.pts[j][2] - floor[2]) <= floor_tolerance
            and 32.0 <= _dist_xy(grid.pts[j], floor) <= 2 * PICK_DIST
        }
        if len(floor_links) < 2:
            continue
        if any(
            -60 <= pos[2] - grid.pts[j][2] <= max_drop
            and abs(grid.pts[j][2] - floor[2]) > floor_tolerance
            for _, j in nearby
        ):
            return None
        return list(floor)
    return None


def _door_path_anchor(grid, door: list[float], landing: list[float] | None) -> list[float] | None:
    """A remote arrival marker can be below the stairs or well away from the door it serves."""
    if not landing or not hasattr(grid, "near") or math.dist(door, landing) <= 2 * PICK_DIST:
        return None
    side = [landing[i] - door[i] for i in range(2)]
    for _, i in grid.near(*door[:2], PICK_DIST):
        point = grid.pts[i]
        # The visible model's pivot can be high. Look for a linked floor on the arrival side.
        if (
            grid.adj[i] and -TRAVEL_Z_TOL <= door[2] - point[2] <= 2 * PICK_DIST
            and sum((point[k] - door[k]) * side[k] for k in range(2)) >= 0
        ):
            return list(point)
    return None


BOUNCE_TURN, BOUNCES = 120.0, 4  # turns right round, this many of them in one spot
BOUNCE_STEPS, BOUNCE_AREA = 16, 80.0


class _Bounce:
    """Running past a turning point and back, for ever. A step covers 48 units, so a point that must be met
    within 45 can lie beside every step. nat_01_zn ran to and fro in The Grey Mare for 560 steps, and each
    step moved, so it never counted as stuck (the user: "Turning infinitely")."""

    def __init__(self) -> None:
        self.turns: list[tuple[int, list[float]]] = []
        self.times = 0

    def seen(self, step: int, pos: list[float], bearing: float) -> int:
        """How often it was caught bouncing, at the moment it is caught again. Else 0."""
        if abs(bearing) < BOUNCE_TURN:
            return 0
        self.turns.append((step, list(pos)))
        # In height too: life_01_040 sank down a flooded shaft, where every step turns, and lost the point at
        # its foot, 500 below her. She swam on against the wall above the tunnel (AI-494).
        near = [t for t in self.turns if step - t[0] <= BOUNCE_STEPS and math.dist(t[1], pos) <= BOUNCE_AREA]
        if len(near) < BOUNCES:
            return 0
        self.turns.clear()
        self.times += 1
        return self.times


STEEP = 0.5  # rise over run. One in ten of the mapped legs outdoors is steeper


def _climb(a: list[float], b: list[float]) -> float:
    return abs(float(b[2]) - float(a[2])) / max(1.0, _dist_xy(a, b))


def waypoint_passed(
    pos: list[float], path: list[list[float]], *, interior: bool, rejoined: bool = False,
    detouring: bool = False,
) -> bool:
    """Do not cut across a landing or skip a waypoint on a floor overhead."""
    start = path[0]
    distance = _dist_xy(pos, start)
    if rejoined or (detouring and len(path) > 1):
        # The ordinary shortcut can skip the very turn taking us around a barrier.
        return distance <= 45 and abs(pos[2] - start[2]) <= TRAVEL_Z_TOL
    if interior:
        if abs(pos[2] - start[2]) > TRAVEL_Z_TOL:
            return False
        if start[2] - pos[2] > climb.STEP_FROM:
            return distance <= 40  # she is not up there yet: from below she would turn off along the edge
        if len(path) > 1 and abs(path[1][2] - pos[2]) > TRAVEL_Z_TOL:
            # Get close to the foot of the stairs before turning onto them.
            return distance <= WAYPOINT_ARRIVE / 2
        if len(path) > 1:
            # A full arrival radius can swallow both ends of a short indoor
            # link. Keep the turn, allowing a walking step of tolerance and
            # accepting an overshoot when already nearer the next point.
            length = _dist_xy(start, path[1])
            radius = min(WAYPOINT_ARRIVE, max(40.0, length / 2))
            return distance <= radius or _dist_xy(pos, path[1]) < min(distance, length)
    elif (len(path) > 1 and abs(path[1][2] - pos[2]) > TRAVEL_Z_TOL
          and _climb(pos, path[1]) > max(STEEP, 1.2 * _climb(start, path[1]))):
        # Nearer the next point, and it would be a steeper climb from here than the mapped one: beside the
        # stair in Henantier's arena, under its top. She went that way three times (element_lab_1).
        return distance <= WAYPOINT_ARRIVE / 2
    return distance <= WAYPOINT_ARRIVE or (
        len(path) > 1 and _dist_xy(pos, path[1]) < _dist_xy(start, path[1])
    )


DOOR_LOOK, DOOR_SWING = 20, 180  # frames between two looks at a door that opens, and at most in all


def _open_state(session: Any, ref: str) -> int | None:
    """The game's own GetOpenState: 1 open, 2 opening, 3 closed, 4 closing."""
    return next((n.get("open_state") for n in (getattr(session, "cur", None) or {}).get("nearby") or ()
                 if n.get("ft") == 24 and P.fmt_id(P.parse_hex_id(n.get("ref"))) == ref), None)


class _GateWalk:
    """At most one use per obstruction. Both walkers resume the chosen leg after the input."""

    def __init__(self, session: Any, ref: str | None, *, enabled: bool = True):
        self.session = session
        self.ref = ref
        self.tried: set[str] = set()
        self.passed: set[str] = set()  # those of them she went through
        self.shut: set[str] = set()  # doors whose open leaf stood in her way
        self.lined: set[str] = set()  # doors before whose middle she went first
        self.events: list[dict] = []
        self.waited = [0, 0]  # steps and frames of the last use but for its last step, for the walk's count
        self.nav = getattr(session, "navigation", None) if enabled else None
        self.realign: list[list[float]] = []
        self.align_until = 0
        if self.nav:
            self.nav.select(session, ref)

    def steer(self, pos: list[float], aim: list[float], steps: int, history: list) -> list[float]:
        if self.realign and (_dist_xy(pos, self.realign[0]) < 36 or steps >= self.align_until):
            self.realign.pop(0)
            self.align_until = steps + 5
            history.clear()
        return self.realign[0] if self.realign else aim

    def line_up(self, gate: str, steps: int) -> bool:
        """Go back and take the line on which this gate was opened. Its leaf swung toward us then."""
        line = (getattr(self.session, "gate_lines", None) or {}).get(gate)
        if not line:
            return False
        self.tried.add(gate)
        self.realign, self.align_until = [list(line)], steps + 8
        self.events.append(dict(ref=gate, source="walk", delivered=False, outcome="realigned"))
        return True

    def _spent(self, gate: str) -> bool:
        """Used on this walk already. One that fell shut again behind her may be used once more."""
        return gate in self.tried and not (gate in self.passed and _open_state(self.session, gate) == 3)

    def _press(self, gate: str) -> dict:
        """One use of the door. Where the game shows it swing, she watches it instead of standing there blind
        for three seconds: in gate_c_2 an enemy came up behind it."""
        press = P.compile_action({"type": "activate"}, self.session.seq)
        if _open_state(self.session, gate) == 3:
            press = dataclasses.replace(press, frames=DOOR_LOOK)
        return self.session.step(press, "open_gate")

    def _foe(self, obs: dict) -> Any:
        """On a trip the enemies that end it, and no others: one on the floor above does not bar a door."""
        return trip.met(self.session, obs) if trip.on(self.session) else _hostiles(obs, HOSTILE_NEAR)

    def _shut(self, door: str) -> dict | None:
        """Out of the corner behind an open door: shut it. shara_after_049 was swept behind the leaf of an inn
        room as it swung open, and for sixteen decisions nothing she tried got her past it (AI-444)."""
        s = self.session
        self.shut.add(door)
        looked = _aim(s, door, s.cur, 0, 0, lambda outcome, **more: {"outcome": outcome, **more})
        self.waited = [looked.get("steps") or 0, looked.get("frames") or 0]
        if looked["outcome"] != "arrived":
            self.waited[0] -= 1  # the walk counts one step for the use of the door
            self.waited[1] -= int(s.cur.get("frames_run", 0))
            self.events.append(dict(ref=door, source="walk", delivered=False, outcome="out_of_reach"))
            return s.cur
        after = self._press(door)
        self.tried.discard(door)  # it may be opened again, from the other side of the leaf
        self.nav.gate = None
        if isinstance(known := getattr(s, "gate_known", None), dict):
            known[door] = "shut"
        self.events.append(dict(ref=door, source="walk", delivered=True, outcome="shut"))
        return after

    def _in_line(self, gate: str, obs: dict, aim: list[float]) -> list[list[float]]:
        """Before the middle of a door that swung away from her, and behind it, when she stands to its side.
        batch1_good_043 opened the gate of the Arcane University from 79 units beside its middle, and walked
        into the post. Then it looked for the open leaf until the gate fell shut, three times (AI-842)."""
        row = next((r for r in obs.get("nearby") or () if P.fmt_id(P.parse_hex_id(r.get("ref"))) == gate), {})
        shut, pos = (getattr(self.session, "_doorways", None) or {}).get(gate), obs.get("pos")
        at, mid = row.get("pos"), row.get("mid")
        if row.get("open_state") != 1 or gate in self.lined or not (shut and pos and at and mid):
            return []
        nx, ny = mid[0] - shut[0], mid[1] - shut[1]  # both wings of a gate together swing straight ahead
        if (half := _dist_xy(at, shut)) >= 20.0:  # one leaf, on a hinge
            ux, uy = (shut[0] - at[0]) / half, (shut[1] - at[1]) / half
            side = math.copysign(1.0, ux * ny - uy * nx)
            nx, ny = -uy * side, ux * side
        if (length := math.hypot(nx, ny)) < 0.5 or _dist_xy(mid, shut) < 20.0:
            return []
        nx, ny = nx / length, ny / length
        x, y = pos[0] - shut[0], pos[1] - shut[1]
        if x * nx + y * ny >= 0 or not BESIDE_IT <= abs(x * ny - y * nx) <= PICK_DIST or (
                (aim[0] - shut[0]) * nx + (aim[1] - shut[1]) * ny <= 0):
            return []
        self.lined.add(gate)
        return [[shut[0] + n * nx, shut[1] + n * ny, pos[2]] for n in (-BEFORE_IT, BEFORE_IT)]

    def _leaf(self, obs: dict, aim: list[float], blocked: bool) -> str | None:
        """The open door that holds her up, by where it is drawn, or because she stands still with its leaf
        before her eyes. rt_life_28 pushed at the leaf of a gate of two wings for 20 seconds, while a Skeleton
        Hero shot at her: the game drew the middle of both, and an enemy in sight forbade the use (AI-667)."""
        gate = _target_ref(obs)
        if leaf := open_leaf_between(self.session, obs, aim):
            return leaf
        held = blocked and gate and gate != self.ref and _open_state(self.session, gate) == 1 and (
            passage.local(self.session, gate) and not is_load_door(self.session, gate))
        return gate if held else None

    def attempt(self, obs: dict, aim: list[float], steps: int, *, blocked: bool = False) -> dict | None:
        gate, self.waited = _target_ref(obs), [0, 0]
        if not self.nav:
            return None
        new = bool(gate) and gate != self.ref and not self._spent(gate)
        if new and gate_state(self.session, gate) == "open" and self.line_up(gate, steps):
            return obs
        leaf = self._leaf(obs, aim, blocked)
        if leaf and leaf not in self.shut and not _hostiles(obs, ATTACK_REACH):
            if line := self._in_line(leaf, obs, aim):
                self.realign, self.align_until = line, steps + 8
                self.events.append(dict(ref=leaf, source="walk", delivered=False, outcome="realigned"))
                return obs
            return self._shut(leaf)
        if not new:
            return None
        if (
            obs["target"].get("form_type") != 24
            or not passage.local(self.session, gate)
            or is_load_door(self.session, gate)
            or locked_target(obs)
            or gate in getattr(self.session, "blocked_gates", {})
            # Known open: activating it now would swing it shut in our face.
            or gate_state(self.session, gate) == "open"
            or self._foe(obs)
            or (obs.get("hp") or 0) <= 0
            or abs(P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0, aim)) > WALK_MAX_BEARING
        ):
            return None
        # The crosshair is the game's word that it is in reach. Its reference point may be far inside the
        # wall: shara_kv_tr1 pushed along a shut Citadel door for ten steps, 267 from that point.
        door = _find(obs, gate)
        if not door or door["type"] != "DOOR":
            return None
        if _turned_away(self.session, gate):
            self.events.append(dict(ref=gate, source="walk", delivered=False, outcome="refused"))
            return obs
        self.nav.update(obs, self.session.seq)
        prior = self.nav.gate
        if prior and prior["ref"] == gate and prior["delivered"] and prior["outcome"] != "advanced":
            return None
        self.tried.add(gate)
        self.passed.discard(gate)
        known = getattr(self.session, "gate_known", None)
        if isinstance(known, dict):
            # It stopped this walk, so it is shut, and the step below records it open. nat_01_zn pressed one
            # again on the next walk, and shut it (the user: "got stuck at fences leading to chapel").
            known[gate] = "shut"
        pressed = after = self._press(gate)
        event = passage.activate(obs, pressed, "walk")
        while (self.waited[1] < DOOR_SWING and after.get("mode") == 1 and _open_state(self.session, gate) == 2
               and not trip.met(self.session, after)):
            after = self.session.step(P.TurnFile(self.session.seq, DOOR_LOOK, False), "gate_opens")
            self.waited[0] += 1
            self.waited[1] += int(pressed.get("frames_run", 0))
            pressed = after
        if event["outcome"] == "attempted" and _turns_away(self.session, gate, obs):
            after, event["outcome"] = self.session.cur, "refused"
        if event["outcome"] == "attempted":
            # Outdoors too: a churchyard gate swung out and pushed nat_01_zn 81 aside, in front of its post.
            self.realign = passage.realign(obs, after, aim) or []
            if self.realign:
                self.align_until = steps + self.waited[0] + 6
                self.session.__dict__.setdefault("gate_lines", {})[gate] = self.realign[-1]
                event["realign"] = [[round(x) for x in p] for p in self.realign]
            elif line := self._in_line(gate, after, aim):
                self.realign, self.align_until = line, steps + self.waited[0] + 8
                event["realign"] = [[round(x) for x in p] for p in line]
        self.events.append(event)
        if after.get("mode") == 1 and after.get("cell_id") == obs.get("cell_id"):
            self.nav.record(event, obs, self.session.seq, aim)
        if event["delivered"]:
            self.session.failed_walk = None
        return after

    def observe(self, obs: dict) -> None:
        # Capture the first forward progress before the route turns around another corner.
        if self.nav and self.nav.gate:
            self.nav.update(obs, self.session.seq)
            if self.events and self.nav.gate and self.nav.gate["ref"] == self.events[-1]["ref"]:
                self.events[-1].update(self.nav.gate)
                if self.nav.gate["outcome"] == "advanced":
                    self.passed.add(self.nav.gate["ref"])

    def in_front(self, obs: dict, aim: list[float]) -> bool:
        """A shut door across the way, under the crosshair: open it, do not walk into it first."""
        gate = _target_ref(obs)
        return bool(self.nav and gate and gate != self.ref and not self._spent(gate)
                    and shut_door_between(self.session, obs, aim) == gate)

    def summary(self, obs: dict) -> dict:
        self.observe(obs)
        return {"gates": self.events} if self.events else {}


def _rejoin(session, grid, obs, aim, goal):
    """Learn blocked headings locally across different destinations. Never persist them to disk."""
    if (
        not getattr(session, "new_game", False) or not hasattr(grid, "rejoin") or not _can_walk_path(obs)
        or getattr(session, "blocked_gates", None) or _hostiles(obs, HOSTILE_NEAR)
    ):
        return []
    pos = obs["pos"]
    distance = _dist_xy(pos, aim)
    if distance < STUCK_MIN_PROGRESS:
        return []
    recent = [
        row for row in getattr(session, "blocked_approaches", ())
        if row[0] == obs.get("cell_id") and 0 <= session.seq - row[1] < 90
        and math.dist(row[2], pos) <= 2 * WAYPOINT_ARRIVE and abs(row[2][2] - pos[2]) <= TRAVEL_Z_TOL
    ]
    direction = tuple((aim[i] - pos[i]) / distance for i in (0, 1))
    recent.append((obs.get("cell_id"), session.seq, list(pos), direction))
    session.blocked_approaches = recent[-6:]
    if len(recent) < 2:
        return []
    return grid.rejoin(pos, goal, [row[3] for row in recent], OFF_GRID_LAND)[:-1]


FOLLOW_FRAMES = 60 * P.SHIM_FPS  # Baurus led Shara through the sewers in legs of 12 s, a decision each
LEADER_WAITS = 8 * P.SHIM_FPS  # one who stands this long has arrived, or has something to say
BEHIND, BESIDE = 360.0, 150.0  # units to a leader who walks, and to one who has stopped
GUIDE_LOOKS_BACK, STAND_BESIDE = 2 * P.SHIM_FPS, 4 * P.SHIM_FPS
FADE_WAITS = 5 * P.SHIM_FPS


def follow(session: Any, ref: str) -> dict[str, Any]:
    """Use the ordinary walker to keep up, never opening doors or initiating conversation.

    A guide who stops may only be waiting for her. Baurus stood in the sewers until onward_try_034 was some
    200 units from him. She kept 281 to 328, waited in turn, and went off to find the way alone (AI-422)."""
    companions.go_with(session, ref)
    return go_to(session, ref, open_gates=False, following=True)


TARGET_GIVE_UP = 4
MOVER_FAIL_RADIUS = 400.0  # a person's failed approach counts only while they stand about where it failed


SENT_ROUND = 2  # times she is told to come to the same thing through a door


def _behind_the_wall(session: Any, obs: dict[str, Any], ref: str, ent: dict[str, Any]) -> dict | None:
    """The doors to it, when it is near but in a room that no walk from here gets to. The Suspicious Letter in
    Cheydinhal lies in Ulrich's quarters, 70 units behind the wall of the guard room. In 24 sessions three
    characters looked at that wall, and gave the letter up (AI-821)."""
    if not getattr(session, "new_game", False) or not hasattr(getattr(session, "world", None), "_by_ref"):
        return None
    sent = session.__dict__.setdefault("_sent_round", {})
    if sent.get(ref, 0) >= SENT_ROUND or not (
            chain := floorroute.for_target(session, obs, ent)):
        return None
    sent[ref] = sent.get(ref, 0) + 1
    return chain


def given_up(session: Any, ref: str, kind: str | None, pos: list[float] | None) -> int:
    """Failed approaches that still count against `ref`. People and creatures move: a failure recorded
    with them somewhere else (or replayed from a parent session, where no position is kept) is no
    evidence that they cannot be reached now (bb60 v15y: refused Chanel with a mapped 2,037 route).
    A failure at a locked door counts while the door is shut and still in the way: Orok gro-Ghoth unlocked his
    and walked past shara_after_014, who was told that he could not be reached."""
    stuck = getattr(session, "stuck_targets", None)
    n = stuck.get(ref, 0) if isinstance(stuck, dict) else 0
    if not n:
        return n
    where = (getattr(session, "stuck_where", None) or {}).get(ref) or []
    mover = kind in ("NPC_", "CREA")
    if mover and not pos:
        return 0
    here = [p for p in where if not mover or math.dist(p[:2], pos[:2]) <= MOVER_FAIL_RADIUS]
    past = {door for door in {p[3] for p in here if len(p) > 3} if _lets_by(session, door, pos)}
    return (len(here) if mover else n) - sum(1 for p in here if len(p) > 3 and p[3] in past)


def _lets_by(session: Any, door: str, pos: list[float] | None) -> bool:
    """Whether a door that ended a walk no longer bars the way to `pos`."""
    if gate_seen(session, door) == "open":
        return True
    obs = getattr(session, "cur", None) or {}
    row = _find(obs, door)
    return bool(pos and row and obs.get("pos")) and not _through(
        nav_for(session, obs), obs["pos"], pos, row["pos"], [])


def _too_heavy(obs: dict[str, Any]) -> str | None:
    """What to do when she cannot walk for the weight she carries. Then nothing is in the way: for 30 turns
    life_01_035 was refused the walk as a blocked one (AI-451)."""
    from vibqa.play.care import encumbrance  # it imports this module

    return (encumbrance(obs) or {}).get("alert")


SHEATHE_CLEAR = 1500.0  # no living hostile this close before the weapon is put away
SHEATHE_PEOPLE = 1500.0  # a living friendly person this close makes the spot a peaceful, populated one


def sheathe_if_peaceful(session: Any, *, ref: str | None = None) -> dict[str, Any] | None:
    """AI-348: a drawn weapon lowers disposition and people comment on it. Put it away before talking to
    a friendly person (`ref`), or before walking where friendly people are about, with no hostile near.
    `attack` draws it again. The ready key toggles, so it is pressed only when the weapon is out."""
    obs = session.cur
    if not getattr(session, "new_game", False) or int(obs.get("mode", 1) or 1) != 1:
        return None
    if _body(obs).get("weapon_out") != 1:
        return None
    rows = P.nearby_raw(obs)
    if any((r.get("hostile") == 1 or r.get("away")) and not r.get("dead")
           and danger.within_reach(obs, r, SHEATHE_CLEAR) for r in rows):
        return None  # `away`: a Dremora on a ledge is a person who was let go (reach.py), not a friendly one

    def friendly(r: dict) -> bool:
        return r.get("type") == "NPC_" and r.get("dead") == 0 and r.get("hostile") == 0

    if ref is not None:
        row = next((r for r in rows if r["ref"] == ref), None)
        if row is None or not friendly(row):
            return None
    elif not any(friendly(r) and danger.within_reach(obs, r, SHEATHE_PEOPLE) for r in rows):
        return None
    dik = P.KEY_DIK["ready"]
    after = session.step(
        P.TurnFile(seq=session.seq, frames=45, stop_on_target=False,
                   lines=[f"0 key_down 0x{dik:02X}", f"3 key_up 0x{dik:02X}"]),
        "sheathe",
    )
    return {"steps": 1, "frames": int(after.get("frames_run", 0)),
            "sheathed": _body(after).get("weapon_out") == 0}


IN_THE_WAY = 130.0  # a person this near as we get stuck is likely what stopped us
GET_UP_TRIES, GET_UP_WAITS = 3, 6
PASSIVE_TARGETS = (28, 30, 32)  # scenery and furniture: the use key passes them by, or gets her up


def go_to(session: Any, ref: str, *, open_gates: bool = True, following: bool = False,
          escape_from: set[str] | None = None) -> dict[str, Any]:
    """Walk to `ref` until it is the activate target; at a friendly person, put the weapon away (AI-348)."""
    if not following and lava.sunk(session, session.cur, (_find(session.cur, ref) or {}).get("pos")):
        return {"outcome": "out_of_reach", "steps": 0, "frames": 0, "hint": lava.SUNK_HINT}
    if not following and (burnt := lava.first(session)):
        return burnt

    def leg() -> dict[str, Any]:
        return _over_plates(
            session, (_find(session.cur, ref) or {}).get("pos"),
            lambda: _go_to(session, ref, open_gates=open_gates, following=following, escape_from=escape_from))

    result = leg() if following or escape_from is not None else trip.run(
        session, leg, lambda: (_find(session.cur, ref) or {}).get("pos"), lambda at: _travel(session, at),
        goal=ref)
    if result.get("outcome") == "arrived_no_target" and (shut := _sealed(session, ref)):
        return {**result, "outcome": "out_of_reach", "hint": shut}
    if result.get("outcome") == "arrived" and not following and (
        put := sheathe_if_peaceful(session, ref=ref)
    ):
        result = {**result, "steps": result["steps"] + put["steps"],
                  "frames": result["frames"] + put["frames"], "weapon_put_away": put["sheathed"]}
    return result


def _over_plates(session: Any, goal: list[float] | None, walk: Any) -> dict[str, Any]:
    """This walk, after the trap floors on its way are crossed over their safe plates (AI-491)."""
    led = plates.lead(session, goal)
    if led and led["outcome"] != "clear":
        return led
    out = walk()
    return {**out, "steps": out.get("steps", 0) + led["steps"], "frames": out.get("frames", 0) + led["frames"]
            } if led else out


UNDER_THE_FLOOR = 150.0  # its middle, and as far from any path
SEALED = ("This door is set {} units below the floor, and no way leads down to it: the game has shut the way "
          "back. The way out is through this place. Go on with what it asks for.")


def _sealed(session: Any, ref: str) -> str | None:
    """She stands right above a door that nobody can get to: under the floor, with no path at its height and
    no water to dive in. life_01_042 aimed five times at the portal back from the Test of Patience."""
    obs, ent = session.cur, _find(session.cur, ref)
    grid = nav_for(session, obs)
    if not ent or ent["type"] != "DOOR" or ent["dist"] > PICK_DIST or not P.is_interior(obs) or not hasattr(
            grid, "near") or (obs.get("body") or {}).get("swimming"):
        return None
    deep = obs["pos"][2] - (ent["mid"][2] if ent.get("mid") else ent["pos"][2] + DOOR_AIM_RISE)
    level = session.world.water(obs["cell_id"]) if hasattr(getattr(session, "world", None), "water") else None
    around = [abs(grid.pts[i][2] - ent["pos"][2]) for _, i in grid.near(ent["pos"][0], ent["pos"][1], 400.0)]
    shut = deep >= UNDER_THE_FLOOR and around and min(around) >= UNDER_THE_FLOOR
    return SEALED.format(round(deep)) if shut and (level is None or level < ent["pos"][2]) else None


OFF_LEVEL = 120.0  # units up or down from which on it is out of reach from right above or below it


def _height(obs: dict[str, Any], ent: dict[str, Any] | None) -> str | None:
    """`dist` is along the level. Elara "arrived" 23 units from a Slaughterfish that swam 185 below, and
    struck at it four times (AI-890)."""
    if not ent or not ent.get("pos") or not obs.get("pos"):
        return None
    up = float((ent.get("mid") or ent["pos"])[2]) - float(obs["pos"][2])
    if abs(up) < OFF_LEVEL:
        return None
    wet = up < 0 and (obs.get("body") or {}).get("in_water")
    return (f"It is {abs(round(up))} units {'above' if up > 0 else 'below'} you"
            f"{', in deeper water' if wet else ''}, out of reach from here.")


def _going_round(bar: str) -> str:
    return f"blocked{f' by a barred link, {bar}' if bar else ''}: goes round"


def _go_to(session: Any, ref: str, *, open_gates: bool = True, following: bool = False,
           escape_from: set[str] | None = None) -> dict[str, Any]:
    """Walk to `ref` until it is the activate target. Returns {"outcome", "steps", "frames", ...}.

    `session.step(turnfile, kind)` runs one harness turn and returns the new shim observation.
    Outcomes: arrived, arrived_no_target, wrong_floor, stuck, lost, timeout, cell_changed, menu_opened,
    invalid_sample.
    """
    frames = 0
    steps = 0
    rung = 0
    trip.because(session, "goes to it", ref)
    climbed: list[list[float]] = []  # where the unstuck ladder was used, see _fresh_ladder (AI-333)
    hist: list[float] = []
    start_cell = session.cur.get("cell_id")
    start_interior = P.is_interior(session.cur)
    start = obs = session.cur
    watch = engagement.enabled(session) and not (
        getattr(session, "_walk_under_fire", False) or trip.rushing(session))
    contacts = engagement.contacts(obs) if watch else set()
    # Walk the pathgrid instead of a straight line into what stands between: indoors the cell's own graph
    # round the furniture (a bar, tables); outdoors Tamriel's round fences and walls, for a ref on land
    # farther than OUTDOOR_ROUTE_MIN (V1_sonnet_r1/r2: a straight walk from a Weye house to the inn door
    # ended `stuck`). Near refs and swimming stay straight walks (a fish, a corpse in the lake).
    grid = nav_for(session, obs)
    hazards.prepare(session, obs, grid)
    # A load door's own position is inside its wall: route to where the game sets a player down in front of
    # it (AI-5), then the last stretch aims at the door itself.
    open_gates = open_gates and not following
    gates = _GateWalk(session, ref, enabled=open_gates)
    resume_until = 0
    initial = _find(obs, ref) or {}
    leader_anchor = initial.get("pos")
    leader_motion_frame = faded = beside = 0
    way = doorway(session, obs, ref, grid)
    approach = way or interaction_approach(session, ref, initial.get("type"), initial.get("pos"))
    levers.shut_off(session, approach or initial.get("pos"))
    door_anchor = _door_path_anchor(
        grid, initial["pos"], approach) if initial.get("type") == "DOOR" and not way else None
    approach_cleared = False
    rejoined = False
    # go_to and travel share the same walker. Don't retry a motion that already
    # exhausted its replans at this position, even if the driver changed verbs.
    tries = getattr(getattr(session, "progress", None), "plants", ())
    if initial.get("type") == "FLOR" and _target_ref(obs) != ref and list(tries).count(ref) >= 2:
        # Plants are optional. Two approaches or harvests already failed or emptied this one.
        return {
            "outcome": "plant_given_up", "steps": 0, "frames": 0, "ref": ref,
            "hint": "Already tried twice. Survey for another plant of this kind or a different ingredient.",
        }
    if _target_ref(obs) != ref and deadly.holds(session, initial.get("pos")):
        return {
            "outcome": "target_given_up", "steps": 0, "frames": 0, "ref": ref,
            "hint": "It lies in a column of fire that kills at a touch. Leave it.",
        }
    if _target_ref(obs) != ref and (high := no_walk(session, obs, ref, initial.get("pos"))):
        return {"outcome": "wrong_floor", "steps": 0, "frames": 0, "ref": ref, **high}
    counted = given_up(session, ref, initial.get("type"), initial.get("pos"))
    if (
        counted >= TARGET_GIVE_UP and _target_ref(obs) != ref and initial  # one out of sight has left
        and getattr(session, "new_game", False)
        # A load door may be the only way out (AI-251 v15e: a tent exit was refused). Give up on one
        # only after it was seen locked.
        and (not is_load_door(session, ref) or ref in (getattr(session, "locked_refs", None) or ()))
    ):
        # Hints were not enough: v14 returned to a book in a locked case after 8 failures.
        return {
            "outcome": "target_given_up", "steps": 0, "frames": 0, "ref": ref,
            "failed_approaches": counted,
            "hint": "Unreachable this session. Drop it from your plan and choose another goal.",
        }
    failure = getattr(session, "failed_walk", None)
    recent_miss = (
        failure
        and failure["ref"] == ref
        and failure["cell"] == start_cell
        and initial.get("pos")
        and _target_ref(obs) != ref
        and 0 <= session.seq - failure["seq"] < 30
        and math.dist(failure["target"], initial["pos"]) < WAYPOINT_ARRIVE
    )
    if recent_miss and (who := failure.get("who")):
        # People walk on. nat_01_zzzg gave up on an altar for a worshipper in the aisle.
        now = {r["ref"]: r["pos"] for r in P.nearby_raw(obs)}
        recent_miss = all(r in now and _dist_xy(now[r], at) < IN_THE_WAY / 2 for r, at in who.items())
    if recent_miss and math.dist(failure["pos"], obs["pos"]) < WAYPOINT_ARRIVE:
        return {
            "outcome": "same_blocked_route",
            "steps": 0,
            "frames": 0,
            "ref": ref,
            "hint": "Someone stands in the way. Give them a moment: wait 3000 ms, then try again."
            if failure.get("who") else
            "Change position or interact with the obstacle before trying the same target.",
        }
    looked_up = False
    walled = False  # the straight walk outdoors met a wall: from here on the paths lead there
    diving = False
    sink, sinks = 0.0, list(SINKS)  # how far off the depth of the path she swims
    replan_moved = REPLAN_REF_MOVED if start_interior else REPLAN_REF_MOVED_OUT
    wps: list[list[float]] = []
    avoid: list[list[float]] = []
    planned_for: list[float] | None = None
    seg_from: list[float] | None = None
    replans = 0
    # A warning can interrupt a stair climb. From midway up the stairs the
    # closest path node may be across a railing. Keep the unfinished leg when
    # the driver elects to continue from the very same physical observation.
    paused = getattr(session, "paused_route", None)
    if paused:
        session.paused_route = None
        if (
            paused["ref"] == ref and paused["seq"] == session.seq and paused["cell"] == start_cell
            and paused["pos"] == obs.get("pos") and grid is not None
        ):
            planned_for, seg_from, wps = paused["goal"], paused["from"], paused["remaining"]
            gates.realign = paused.get("realign") or []
            gates.align_until = paused.get("align_steps", 0)

    initial_length = None

    def plan(o: dict[str, Any], goal: list[float]) -> bool:
        nonlocal wps, planned_for, seg_from, replans, initial_length
        planned_for = list(goal)
        seg_from = list(o["pos"])
        replans += 1
        goal = _under_goal(session, grid, o, goal)
        steep = steep_route(session, o, goal, avoid)
        if steep == []:
            return False
        wps = steep[:-1] if steep is not None else (
            detour(session, grid, o, goal, avoid, bypassing)
            or _descent(session, grid, o["pos"], goal, avoid)
            or _island(session, grid, o["pos"], goal, avoid, ref)
            or _route(grid, _over_path(grid, o), goal, avoid, off_factor=OFF_GRID_LAND)
        )
        # A door pivot can be on another storey. Try the nearby landing directly before
        # committing to a long detour. If obstructed the normal replan can still take it.
        if (
            approach and not door_anchor and not bypassing and replans == 1 and not walled
            and abs(o["pos"][2] - goal[2]) <= ARRIVE_DIST
        ):
            distance = _dist_xy(o["pos"], goal)
            if distance < OUTDOOR_ROUTE_MIN and any(
                _dist_xy(w, goal) > distance + 2 * PICK_DIST for w in wps
            ):
                wps = []
        wps = ground.round_cliffs(session, o, wps, goal, avoid)
        if _over_pit(grid, o["pos"], wps, goal):
            return False
        if start_interior and not wps and o["pos"][2] - goal[2] > BLIND_DROP_MAX and not swimming(o):
            # Off the paths, on a ledge, with the door 640 units below and 1,640 away: not steep enough for
            # `steep_route`, and no pit to `_over_pit`, which knows the floors by their paths. A lake of
            # lava has none. batch1_good_035 walked straight into it (AI-806).
            return False
        if wps and replans == 1 and steps == 0 and initial.get("type") not in ("NPC_", "CREA"):
            initial_length = route_length(o["pos"], wps, planned_for)
        return True

    def done(outcome: str, **extra: Any) -> dict[str, Any]:
        trip.because(session, None)
        last = extra.pop("_obs", None) or obs
        ent = _find(last, ref)
        if outcome == "stuck" and (alert := _too_heavy(last)):
            outcome, extra = "over_encumbered", {"hint": alert}
        elif outcome == "stuck" and "hint" not in extra and edges.stopped(session):
            extra["hint"] = edges.HINT
        elif outcome == "arrived_no_target" and start_interior and ent and (
                chain := _behind_the_wall(session, last, ref, ent)):
            outcome, extra = "wrong_floor", {**extra, **chain}
        out = {"outcome": outcome, "steps": steps, "frames": frames, "unstuck": rung}
        if outcome == "arrived_no_target" and (high := _height(last, ent)):
            out["height"] = high
        who = {r["ref"]: r["pos"] for r in P.nearby_raw(last) if r["type"] == "NPC_" and not r["dead"]
               and not r["hostile"] and r["ref"] != ref and r["dist"] <= IN_THE_WAY
               } if outcome == "stuck" and last.get("pos") else {}
        if outcome == "stuck" and ent and getattr(session, "new_game", False):
            session.failed_walk = dict(
                ref=ref, cell=start_cell, pos=obs["pos"], target=ent["pos"], seq=session.seq,
                **({"who": who} if who else {}),
            )
            if floorroute.apart(session, last) and (chain := floorroute.for_target(session, last, ent)):
                out.update(chain)  # it is on a part of this place that no walk from here reaches (AI-385)
        if who:
            out["hint"] = "Someone stands in the way. Give them a moment: wait 3000 ms, then try again."
        elif outcome == "stuck" and lava.stopped(session):
            out["hint"] = lava.AHEAD
        failed = not who and (outcome in ("stuck", "arrived_no_target", "locked_door", "gate_refused") or (
            outcome == "wrong_floor" and not start_interior and "door_chain" not in extra))
        if outcome == "locked_door" and getattr(session, "new_game", False):
            locked = getattr(session, "locked_refs", None)
            if not isinstance(locked, set):
                locked = set()
                session.locked_refs = locked
            locked.add(ref)
        if failed and ent and getattr(session, "new_game", False):
            # Rejoining the grid between tries dodges same_blocked_route; count per target instead.
            # AI-251 v9 spent ~60 turns on a lever behind a closed gate this way.
            stuck = getattr(session, "stuck_targets", None)
            if isinstance(stuck, dict):
                stuck[ref] = stuck.get(ref, 0) + 1
                if ent.get("pos") and isinstance(where := getattr(session, "stuck_where", None), dict):
                    door = extra.get("blocked_by") if outcome == "locked_door" else None
                    where.setdefault(ref, []).append([*ent["pos"][:3], *([door] if door else [])])
                if (count := given_up(session, ref, ent.get("type"), ent.get("pos"))) >= 3:
                    out["repeated_stuck"] = {
                        "count": count,
                        "hint": (
                            "Failed to reach or aim at this target from several spots. It is likely "
                            "behind a locked door, bars, a gate or a wall, or too high on a shelf, so more "
                            "tries will fail. Look for another way (a different lever, door or "
                            "passage), consult the guide for this place, or set it aside."
                        ),
                    }
        case = last.get("target") if isinstance(last, dict) else None
        if (
            outcome == "arrived" and ent and ent.get("type") == "DOOR" and _target_ref(last) == ref
            and getattr(session, "new_game", False)
        ):
            # AI-289: Haiku v17bm took "arrived" 63-76 units from the Chorrol gate for stopping short and
            # sent go_to and forward moves eleven times until the run stalled. It never activated.
            out["next"] = "You are at this door and it is under the crosshair: activate it now."
        if getattr(session, "new_game", False):
            barred = session.__dict__.setdefault("_barred", {})
            if outcome == "locked_door" and extra.get("blocked_by") not in (None, ref):
                barred[extra["blocked_by"]] = ref
            elif outcome == "arrived":
                for block in [b for b, goal in barred.items() if goal == ref]:
                    del barred[block]
                if doorway(session, last, ref, grid):
                    out["next"] = "You stand in this doorway and the door is " + swing_note(session, ref)
        if (
            outcome == "arrived_no_target" and ent and ent.get("type") not in ("NPC_", "CREA", "DOOR", "CONT")
            and isinstance(case, dict) and case.get("form_type") == 23
        ):
            # AI-251 v15j: a skill book behind the glass of a Display Case took ten look turns.
            # The container under the crosshair is what can be opened.
            out["inside_container"] = {
                "ref": P.fmt_id(P.parse_hex_id(case.get("ref"))),
                "hint": "The crosshair stops on a container in front of this item, so the item is "
                        "inside or behind it. Activate the container to open it (check the crime "
                        "warning first) instead of aiming again.",
            }
        out.update(gates.summary(obs))
        if rejoined:
            out["rejoined"] = True
        if bypassing:
            out["detour_around"] = sorted(bypassing)
        if grid is not None:
            out["replans"] = replans
        if ent is not None:
            open_way = doorway(session, last, ref, grid)
            out["dist"] = round(_dist_xy(last["pos"], open_way) if open_way else ent["dist"])
            if (
                outcome == "timeout" and initial_length and replans == 1 and wps
                and planned_for and not offset_path and ent["pos"] == initial["pos"]
            ):
                out["route_progress"] = dict(
                    start=initial_length, remaining=route_length(obs["pos"], wps, planned_for),
                )
            if following and initial.get("pos"):
                out["leader_moved"] = round(_dist_xy(initial["pos"], ent["pos"]))
        out.update(extra)
        return out

    confirms = 0
    bounce = _Bounce()
    tried_offset = looked_round = held_off = laned = pushed = False
    offset_path = False
    turned: set[tuple] = set()  # waypoints she has come at from another side
    gate_tries: dict[str, int] = {}
    bypassing: set[str] = set()
    # Locked doors under the crosshair at any step of this walk, and where she stood (AI-288).
    locks_met: dict[str, list[float]] = {}
    previous = obs
    last_seen = initial.get("pos")
    while True:
        if carried := smashers.ride(session):
            steps, frames = steps + carried["steps"], frames + carried["frames"]
            obs = previous = session.cur
            planned_for, seg_from, wps = None, None, []
            hist.clear()
        gates.observe(obs)
        if getattr(session, "new_game", False):
            if steps and (hazard := danger.travel_hazard(previous, obs)) and not (
                hazard == "hp_drop"
                and (getattr(session, "_walk_under_fire", False) or trip.rushing(session)
                     or hurting.passing(session))
            ) and not (hazard == "fell" and _off_ledge(grid, previous, obs)):
                return done(hazard, **({"hint": FELL_HINT} if hazard == "fell" else {}))
            fetching = getattr(session, "_fetching", False)  # a weapon for bare hands (loot._walk_to)
            if steps and (risk := hazards.approaching(session, previous, obs)) and not (
                    fetching and not hazards.no_way_past(risk)) and not trip.past(session, obs, risk):
                if wps and start_interior and obs.get("cell_id") == start_cell:
                    session.paused_route = {
                        "ref": ref, "seq": session.seq, "cell": start_cell, "pos": list(obs["pos"]),
                        "goal": planned_for, "from": seg_from, "remaining": wps,
                        "realign": gates.realign, "align_steps": max(0, gates.align_until - steps),
                    }
                    return done(
                        "hazard_near", hazard=risk, route_paused=True, **hazards.advice(session, risk))
                return done("hazard_near", hazard=risk, **hazards.advice(session, risk))
            prior, previous = previous, obs
            if (met := locked_target(obs)) and met != ref:
                locks_met[met] = list(obs["pos"])
            if (block := _locked_passage(session, obs)) and block != ref:
                goal_entry = _find(obs, ref)
                if (
                    goal_entry
                    and block not in bypassing
                    and not (goal_entry["type"] in ("NPC_", "CREA") and not goal_entry.get("dead")
                             and goal_entry["dist"] <= ARRIVE_DIST)  # there: `_aim` looks between the bars
                    and abs(P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0, goal_entry["pos"])) < 40
                    and _through(grid, obs["pos"], door_anchor or approach or goal_entry["pos"],
                                 (_find(obs, block) or goal_entry)["pos"], avoid)
                ):
                    remember_gate(session, obs)
                    if (lock_key(session, obs, block) or {}).get("carried"):
                        return done("locked_door", blocked_by=block, hint=LOCKED_ROUTE_HINT)
                    goal = door_anchor or approach or goal_entry["pos"]
                    alt = detour(session, grid, obs, goal, avoid)
                    if not alt:
                        return done("locked_door", blocked_by=block, hint=LOCKED_ROUTE_HINT)
                    bypassing.add(block)
                    locks_met[block] = list(obs["pos"])
                    trip.another_way(session)
                    wps, planned_for, seg_from = alt, list(goal), list(obs["pos"])
                    replans += 1
                    hist.clear()
            if steps and watch and obs.get("mode") == 1:
                if seen := engagement.first_contact(session, obs, contacts, prior):
                    return done("hostile_near", hostile=seen, hint=engagement.CONTACT_HINT)
                if not following and (guard := engagement.flare_target(session, obs, prior)):
                    extra_steps, extra_frames = engagement.flare_pull(session, guard)
                    steps += extra_steps
                    frames += extra_frames
                    obs = session.cur
                    hist.clear()
                    continue
            known = wps and planned_for and obs.get("pos")
            left = route_length(obs["pos"], wps, planned_for) if known else None
            if steps and not following and (news := trip.heed(session, obs, left)):
                return done(**news)
            if steps and wps and not offset_path and trip.new_traps(session, obs, grid):
                planned_for = None
            if (
                steps
                and obs.get("mode") == 1
                and not fetching
                and not trip.rushing(session)
                and not (getattr(session, "_walk_under_fire", False) and engagement.enabled(session))
                and _hostiles(obs, HOSTILE_NEAR) - _hostiles(start, HOSTILE_NEAR)
            ):
                return done("hostile_near")
        if following:
            if obs.get("mode") != 1:
                return done("menu_opened" if obs.get("mode") == 2 else "invalid_sample")
            if obs.get("fade_lock"):  # it ends by itself once the game runs: 60 of 359 follows ended here
                faded += 1
                if faded * 10 > FADE_WAITS:
                    return done("invalid_sample")
                obs = session.step(P.TurnFile(session.seq, 10, False), "watch")
                steps += 1
                frames += int(obs.get("frames_run", 0))
                continue
            faded = 0
            if _entered_other_space(obs, start_cell, start_interior):
                return done("cell_changed")
            leader = _find(obs, ref)
            if not leader:
                return done("lost")
            if leader["type"] not in ("NPC_", "CREA") or leader["dead"] != 0 or leader["hostile"] != 0:
                return done("unsuitable_leader")
            if _hostiles(obs, HOSTILE_NEAR):
                return done("hostile_near")
            if steps and not obs.get("frames_run"):
                return done("invalid_sample")
            if _dist_xy(leader_anchor, leader["pos"]) >= 30:
                leader_motion_frame, leader_anchor, beside = frames, leader["pos"], 0
            remaining = FOLLOW_FRAMES - frames
            if remaining < STEP_FRAMES:
                return done("followed" if leader_motion_frame else "stationary")
            still = frames - leader_motion_frame
            level = abs(obs["pos"][2] - leader["pos"][2]) <= PICK_DIST
            if level and leader["dist"] < BEHIND and (beside >= STAND_BESIDE or still >= 2 * LEADER_WAITS):
                return done("stationary")
            if level and leader["dist"] < (BEHIND if still < GUIDE_LOOKS_BACK else BESIDE):
                if off := smashers.aside(session):  # no place to wait for anybody
                    steps, frames = steps + off["steps"], frames + max(1, off["frames"])
                    obs = previous = session.cur
                    planned_for, seg_from, wps = None, None, []
                    hist.clear()
                    if off["off_plate"]:
                        continue
                obs = session.step(P.TurnFile(session.seq, min(30, remaining), False), "watch")
                steps += 1
                frames += int(obs.get("frames_run", 0))
                beside += int(obs.get("frames_run", 0)) if leader["dist"] < BESIDE else 0
                hist.clear()
                continue
        elif _target_ref(obs) == ref:
            # A floating corpse drifts: hold still a moment and see that the crosshair is still on it.
            if confirms >= CONFIRM_MAX:
                return done("arrived")
            obs = session.step(
                P.TurnFile(seq=session.seq, frames=CONFIRM_FRAMES, stop_on_target=False), "confirm"
            )
            steps += 1
            frames += int(obs.get("frames_run", 0))
            confirms += 1
            hazard = danger.travel_hazard(previous, obs) if getattr(session, "new_game", False) else None
            if hazard and not (hazard == "hp_drop" and (
                    getattr(session, "_walk_under_fire", False) or trip.rushing(session)
                    or hurting.passing(session))):
                return done(hazard)
            if _target_ref(obs) == ref:
                return done("arrived")
            ent = _find(obs, ref)
            if ent is not None and ent["dist"] <= ARRIVE_DIST and not doorway(session, obs, ref, grid):
                return _aim(session, ref, obs, steps, frames, done)
            continue
        if steps and _entered_other_space(obs, start_cell, start_interior):
            return done("cell_changed")
        if steps and (why := interrupted(obs)):
            return done(why)
        if steps and escape_from is not None and (pause := _escape_pause(obs, escape_from, frames)):
            return done("escape_reassess", **pause)
        budget = getattr(session, "walk_frames", None) or MAX_FRAMES
        if not following and frames >= max(resume_until, 3 * budget if bypassing else budget):
            return done("timeout")
        if watch and not following and (pause := _travel_pause(session, obs)):
            since = obs.get("world_frame")
            obs = session.step(P.TurnFile(session.seq, pause[0], False), pause[1])
            trip.waited(session, since)
            steps += 1
            frames += max(1, int(obs.get("frames_run", 0)))
            hist.clear()
            continue
        ent = _find(obs, ref)
        if ent is None:
            return done("lost", **({"last_seen": [round(v, 1) for v in last_seen[:3]]} if last_seen else {}))
        last_seen = ent["pos"]
        yaw = P.yaw_deg_of(obs) or 0.0
        d = ent["dist"]
        now_open = doorway(session, obs, ref, grid)
        if bool(now_open) != bool(way):  # someone opened or shut it on the way
            approach = now_open or interaction_approach(session, ref, ent["type"], ent["pos"])
            door_anchor = None if now_open else _door_path_anchor(grid, ent["pos"], approach)
            approach_cleared, planned_for = False, None
        way = now_open
        if way and _dist_xy(obs["pos"], way) <= WAYPOINT_ARRIVE and abs(obs["pos"][2] - way[2]) <= PICK_DIST:
            return done("arrived")
        # A landing, shelf or actor can be directly overhead. Continue along
        # the path to its floor instead of aiming at the ceiling.
        landing = (door_anchor or approach) if ent["type"] == "DOOR" else None
        if ent["type"] in P.ITEM_TYPES:
            landing = approach or ent["pos"]
        if ent["type"] in ("NPC_", "CREA") or (
                ent["type"] in ("CONT", "ACTI") and ent["pos"][2] < obs["pos"][2]):
            # No chest was ever opened from more than 25 above it. life_01_011 aimed at a sack 179 below her.
            landing = ent["pos"]
        # A thing can stand at the top of a stair, and the way up may pass beneath it. The Element of Resolve
        # is 390 above the floor, and life_01_047 "arrived" beneath it three times. In a tower of the Great
        # Gate the ramp winds up below the switch, and rt_life_34 looked for it 1,550 units too low (AI-686).
        out_of_height = (
            not way and ent["type"] not in ("NPC_", "CREA", "DOOR")
            and not swims(obs) and abs(eye_z(obs) - ent["pos"][2]) > PICK_DIST)
        if out_of_height:
            landing = ent["pos"]
        # Outdoors the game's data says where one stands before a load door, and a roof or a terrace may lie
        # over it. All but 7 of 3,904 arrivals were within 150 of that height.
        other_floor = (
            (start_interior or out_of_height or ent["type"] == "DOOR" and approach and not way)
            and getattr(session, "new_game", False)
            and landing is not None and abs(obs["pos"][2] - landing[2]) > PICK_DIST
        )
        at_anchor = (
            door_anchor and _dist_xy(obs["pos"], door_anchor) <= WAYPOINT_ARRIVE / 3
            and abs(obs["pos"][2] - door_anchor[2]) <= TRAVEL_Z_TOL / 2
        )
        # On the way round a thing she is within reach of it all the time, and would look again from where she
        # has just looked in vain.
        if not following and not way and not (looked_round and wps) and (
            held_off or (at_anchor and d <= PICK_DIST)
            or (not door_anchor and d <= low_fixture_reach(obs, ent) and not other_floor)
        ):
            short, held_off = held_off and d > PICK_DIST and not pushed, False
            if _submerged(obs):
                for swim, to in ((_to_depth, (landing or ent["pos"])[2]), (_swim_up_to, ref)):
                    obs, sunk, spent = swim(session, to)
                    steps, frames = steps + sunk, frames + spent
                if why := interrupted(obs):
                    return done(why)
            result = _aim(session, ref, obs, steps, frames, done, hidden=looked_round)
            if (
                # life_01_015 stood in the foot of a staircase, where every look ends at the stairs. A
                # guild member in the way had already cost it the one detour of this walk.
                result["outcome"] != "arrived_no_target" or looked_round or not start_interior
                or not getattr(session, "new_game", False) or approach
                or not (side := _other_side(grid, session.cur["pos"], ent, avoid,
                                            _someone_before(session.cur, ref)))
            ):
                if short and result["outcome"] == "arrived_no_target":
                    # Not its own body but a low rim held batch1_neutral_025 off the Sigil Stone, 207 away.
                    # She looked at it from there four times, and the next session stepped across (AI-786).
                    trip.because(session, "out of reach from here: tries to get closer", ref)
                    pushed, obs = True, session.cur
                    frames, steps = result["frames"], result["steps"]
                    hist.clear()
                    continue
                return result
            trip.because(session, "could not see it from there: goes round to its other side", ref)
            looked_round = tried_offset = offset_path = True
            obs = session.cur
            frames, steps = result["frames"], result["steps"]
            wps, seg_from, planned_for = side, list(obs["pos"]), list(ent["pos"])
            replans += 1
            hist.clear()
            continue
        aim = door_anchor or ent["pos"]
        if (
            ent["type"] == "DOOR" and approach and not door_anchor and not approach_cleared
            and not other_floor and _dist_xy(obs["pos"], approach) <= WAYPOINT_ARRIVE
        ):
            # From now on pursue the ref rather than traversing the arrival radius in both directions.
            approach_cleared = True
            # A nearby raised pivot is an aim point, not a new floor to route to.
            # Try the short final walk first. A blocked leg can still replan.
            planned_for = list(ent["pos"]) if d <= 2 * PICK_DIST else None
            seg_from, wps = None, []
            hist.clear()
        if (
            approach and not door_anchor and not approach_cleared
            and _dist_xy(obs["pos"], approach) > WAYPOINT_ARRIVE
        ):
            aim = approach
        # The last corner can lie inside the radius at which we would start a direct walk.
        # Finish the existing approach to fixed scenery. Never chase a moving actor's old route.
        on_path = bool(wps) and (rejoined or ent["type"] not in ("NPC_", "CREA"))
        routed = (
            grid is not None
            and obs.get("pos")
            and (start_interior or (
                (door_anchor or d > OUTDOOR_ROUTE_MIN or on_path or walled or other_floor)
                and _can_walk_path(obs)
            ))
        )
        if routed:
            goal = door_anchor or (approach if not approach_cleared else None) or ent["pos"]
            # On another terrace of a plane of Oblivion (AI-568). It was asked for doors only, and rt_life_21
            # set out for Farwil Indarys over the rocks once more, though two caves lead to him (AI-645).
            # Under a roof only a great height tells: the path data may have a gap where the floor has none.
            # rt_shara_39 pushed at a wall for 11 seconds below a door 680 units up (AI-653).
            apart = abs(goal[2] - obs["pos"][2]) > floorroute.LAND_DZ if start_interior else (
                ent["type"] == "DOOR" or d > floorroute.OTHER_LEVEL)
            if planned_for is None and apart and floorroute.apart(session, obs) and (
                    chain := floorroute.for_target(session, obs, ent)):
                return done("wrong_floor", **chain)
            if planned_for is None or _dist_xy(planned_for, goal) > replan_moved:
                if not plan(obs, goal):
                    if start_interior and (chain := floorroute.for_target(session, obs, ent)):
                        return done("wrong_floor", **chain)
                    return done("no_safe_route", hint=UNSAFE_DESCENT)
            if carried := lifts.ride(session, wps):
                steps, frames = steps + carried["steps"], frames + carried["frames"]
                if carried["outcome"] == lifts.AWAY:
                    return done(lifts.AWAY, lift=carried["lift"], hint=carried["hint"])
                obs = previous = session.cur
                wps, seg_from = wps[carried["points"]:], list(obs["pos"])
                hist.clear()
                continue
            # Drop waypoints reached or passed.
            afloat = start_interior and not diving and _body(obs).get("swimming") == 1 and not _submerged(obs)
            while wps and waypoint_passed(
                [*obs["pos"][:2], wps[0][2]] if afloat else obs["pos"], wps,
                interior=bool(start_interior or door_anchor),
                detouring=offset_path or footing.exact(session, wps),
                # 74 units before the other side of the drawers the journal was still behind them (AI-446).
                rejoined=rejoined or looked_round,
            ):
                seg_from = wps.pop(0)
                rung = _fresh_ladder(rung, obs["pos"], climbed)
                sink, sinks = 0.0, list(SINKS)
            if way := [] if afloat else footing.ahead(session, obs, wps):
                wps[:0], seg_from = way, list(obs["pos"])
            if wps:
                aim = edge_aim(obs["pos"], seg_from, wps[0]) if seg_from is not None else wps[0]
        elif steep_route(session, obs, approach or aim) is not None:
            return done("no_safe_route", hint=UNSAFE_DESCENT)
        if other_floor and out_of_height and d <= ARRIVE_DIST and not wps and not looked_up:
            looked_up, planned_for = True, None  # where she set out no path may have been near
            continue
        if other_floor and d <= ARRIVE_DIST and not wps:
            # A shelf can sit above the reach measured from the feet. Only
            # look for a live pick when no mapped landing or stair route remains.
            if (
                ent["type"] in P.ITEM_TYPES and approach is None
                and math.hypot(d, ent["pos"][2] - eye_z(obs)) <= PICK_DIST
            ):
                result = _aim(session, ref, obs, steps, frames, done)
                if (
                    result["outcome"] == "arrived_no_target" and not tried_offset
                    and (session.cur.get("target") or {}).get("form_type") == 28
                    and (offset := _offset_approach(grid, session.cur["pos"], ent, avoid, occluded=True))
                ):
                    trip.because(session, "something hides it: goes to another spot before it", ref)
                    tried_offset = offset_path = True
                    obs = session.cur
                    frames, steps = result["frames"], result["steps"]
                    wps, seg_from, planned_for = offset, list(obs["pos"]), list(ent["pos"])
                    replans += 1
                    hist.clear()
                    continue
                return result
            if ent["type"] == "DOOR" and math.hypot(d, ent["pos"][2] - eye_z(obs)) <= BLOCKED_REACH:
                # Its sill can be in reach where its floor is not. Elara swam in the lava below the door out,
                # had it under the crosshair twice in passing, and burned there (AI-806).
                result = _aim(session, ref, obs, steps, frames, done)
                if result["outcome"] != "arrived_no_target":
                    return result
                obs, frames, steps = session.cur, result["frames"], result["steps"]
            dz = round(landing[2] - obs["pos"][2])
            if start_interior and out_of_height and dz > 0 and ent["type"] in ("ACTI", "CONT"):
                return _aim(session, ref, obs, steps, frames, done)  # no way leads higher: it hangs there
            return done("wrong_floor", approach_dz=dz, **(
                (floorroute.for_target(session, obs, ent) or {}) if start_interior else
                {"hint": HEIGHT_HINT.format(abs(dz), "above" if dz > 0 else "below")}))
        if not wps:
            rung = _fresh_ladder(rung, obs["pos"], climbed, LADDER_RESET_OPEN)
        aim = gates.steer(obs["pos"], aim, steps, hist)
        b = P.bearing_deg(obs["pos"], yaw, aim)
        if again := bounce.seen(steps, obs["pos"], b):
            if again > 2 or not wps:
                return done("stuck")
            seg_from = wps.pop(0)
            hist.clear()
            continue
        sit_v1 = P.situational(session)
        wall_grind = sit_v1 and len(hist) >= 2 and sum(hist[-2:]) < 32.0
        ahead = abs(b) <= WALK_MAX_BEARING
        blocked = ahead and (
            wall_grind or (len(hist) >= STUCK_STEPS and sum(hist[-STUCK_STEPS:]) < STUCK_MIN_PROGRESS))
        if blocked and looked_round and len(wps) == 1 and _dist_xy(obs["pos"], wps[0]) <= WAYPOINT_ARRIVE:
            seg_from = wps.pop()  # something stands on the very spot: look from here
            hist.clear()
            continue
        if blocked and not diving and _path_below(obs, wps):
            diving = True  # AI-381: the wall she is at has an opening under water
            hist.clear()
            blocked = False
        if blocked and start_interior and sinks and _submerged(obs):
            sink = sinks.pop(0)  # ... or just below its edge
            hist.clear()
            blocked = False
        if blocked and ent["type"] == "ACTI" and d <= BLOCKED_REACH and not following and not pushed and not (
                looked_round and wps):  # on the way round it nobody looks: ten minutes at a door (AI-861)
            # AI-308: the fixture's own body stops us short of low_fixture_reach. Aim from here. The base
            # of the Altar of the Nine stops us 143 from its middle, and nat_01_zn never looked at it.
            # Then from the other side: crates kept onward_try_036 from a painting in Castle Chorrol (AI-434).
            held_off = True
            hist.clear()
            continue
        if (blocked or ahead and gates.in_front(obs, aim)) and (
                after := gates.attempt(obs, aim, steps, blocked=blocked)) is not None:
            obs = after
            steps += 1 + gates.waited[0]
            frames += int(obs.get("frames_run", 0)) + gates.waited[1]
            hist.clear()
            rung = 0
            if gates.events[-1]["outcome"] == "refused":
                return done("gate_refused", blocked_by=gates.events[-1]["ref"])
            # The activation can consume the last frames. Test passage on the same path
            # before yielding. Never let a succession of doors extend the walk indefinitely.
            resume_until = min(2 * MAX_FRAMES, frames + 3 * P.SHIM_FPS)
            continue
        if blocked and levers.stops(session):
            return done("stuck")
        # What the paths do not tell: a rock too steep to walk up, a block across the way, a fall from it.
        if (blocked or routed and wps and not start_interior and footing.off(session, obs, wps[0])
                or not following and footing.astray(session, grid, obs, wps, planned_for or aim)) and not (
                following) and (way := footing.past(
                    session, grid, wps, planned_for or aim, ref, blocked=bool(blocked))) is not None:
            obs = session.cur
            steps, frames = steps + way["steps"], frames + way["frames"]
            hist.clear()
            if way["outcome"] == "past":
                rung, planned_for = 0, None
            if way["outcome"] == "past" or way.get("over"):
                continue
        if blocked:
            trip.another_way(session)
            if (
                not routed and not walled and not start_interior and grid is not None
                and getattr(session, "new_game", False) and _can_walk_path(obs)
            ):
                # shara_after_009 picked a plant 330 from Luther Broad's door and walked at the wall beside it
                # until the ladder ran out, twice. The street led round it in four corners.
                trip.because(session, "a wall in the way: plans a way round it", ref)
                walled, planned_for = True, None
                hist.clear()
                continue
            bar = _barred(session, grid, obs, avoid, wps, seg_from, goal) if routed and not bypassing else ""
            trip.because(session, _going_round(bar), ref)
            if bar == "round":
                planned_for = None
                hist.clear()
                continue
            if (
                routed and start_interior and not tried_offset and not wps and not approach
                and getattr(session, "new_game", False)
            ):
                tried_offset = True
                if offset := (_offset_approach(grid, obs["pos"], ent, avoid)
                              or _other_side(grid, obs["pos"], ent, avoid)):
                    offset_path = True
                    wps, seg_from, planned_for = offset, list(obs["pos"]), list(ent["pos"])
                    replans += 1
                    hist.clear()
                    continue
            if routed and start_interior and wps and (
                    around := _another_side(grid, obs["pos"], wps, goal, avoid, turned)):
                wps, seg_from, planned_for, offset_path = around, list(obs["pos"]), list(goal), True
                replans += 1
                hist.clear()
                continue
            if (
                routed and start_interior and approach and ent["type"] == "DOOR" and not wps and not laned
                and not door_anchor and not approach_cleared and (lane := _lane(session, ref, approach))
            ):
                laned = offset_path = True
                wps, seg_from, planned_for = lane, list(obs["pos"]), list(goal)
                replans += 1
                hist.clear()
                continue
            if routed and not rejoined and not bypassing and (
                escape := _rejoin(session, grid, obs, aim, goal)
            ):
                wps, seg_from, planned_for = escape, list(obs["pos"]), list(goal)
                rejoined = True
                resume_until = max(resume_until, min(2 * MAX_FRAMES, frames + MAX_FRAMES))
                replans += 1
                hist.clear()
                continue
            if routed:
                # The next plan goes round where this one got stuck: the waypoint ahead, or on the leg off
                # the graph, the node it left from. A link has its price already (see _barred).
                if bar == "through":
                    pass
                elif wps:
                    _avoid_waypoint(grid, avoid, wps, goal)
                elif seg_from is not None:
                    avoid.append(list(seg_from))
                planned_for = None
            light = bool(session.__dict__.get("_light_walk"))  # not worth more than that (gather.py)
            if rung >= len(UNSTUCK) and not light and (hop := climb.up(session)) is not None:
                obs = session.cur
                steps += hop["steps"]
                frames += hop["frames"]
                hist.clear()
                if hop["outcome"] == "climbed":
                    trip.because(session, "jumped up onto the walkway above her", ref)
                    rung, planned_for = 0, None
                    continue
            if rung >= len(UNSTUCK) and not following and not light and (
                    way := aside.past(session, aim)) is not None:
                obs = session.cur
                steps += way["steps"]
                frames += way["frames"]
                hist.clear()
                if way["outcome"] == "past":
                    trip.because(session, "went aside, past the corner she was in", ref)
                    rung, planned_for = 0, None
                    continue
            if rung >= len(UNSTUCK):
                gate = gate_to_open(session, obs, gate_tries) if open_gates and not gates.nav else None
                if gate is not None and gate != ref:
                    trip.because(session, "nothing else helped: opens the door in the way", gate)
                    gate_tries[gate] = gate_tries.get(gate, 0) + 1
                    gres = open_door(session, gate)
                    obs = session.cur
                    steps += gres["steps"]
                    frames += gres["frames"]
                    hist.clear()
                    rung = 0
                    if gres["outcome"] == "locked_door":
                        return done("locked_door", blocked_by=gate, hint=LOCKED_ROUTE_HINT)
                    if gres["outcome"] in ("menu_opened", "cell_changed"):
                        return done(gres["outcome"])
                    continue
                if block := locked_target(obs) or _lock_met(locks_met, obs["pos"]):
                    # AI-288: Haiku v17bl travelled to inn beds behind locked room doors twelve times;
                    # every walk ended "stuck" after meeting the lock prompt (or detouring round it).
                    return done("locked_door", blocked_by=block, hint=LOCKED_ROUTE_HINT)
                return done("stuck")
            tf = unstuck_step(session.seq, rung)
            if following and frames + tf.frames > FOLLOW_FRAMES:
                return done("timeout")
            trip.because(session, "stuck: jumps and steps aside, then plans the way again", ref)
            rung += 1
            climbed[-1:] = [list(obs["pos"])]
            hist.clear()
            obs = session.step(tf, f"unstuck{rung}")
            climbed.append(list(obs.get("pos") or climbed[-1]))
        else:
            # Measure our progress toward the point we actually steered at.
            # A running actor can lengthen the remaining route even on a clear path.
            # Rotation in place is not a failed forward step.
            distance = _dist_xy(obs["pos"], aim)
            # Under water the way is open at the depth of the path. onward_try_005 swam back through a flooded
            # well at the height of its ladder, 75 above the path, met the arch over the opening and drowned.
            deep = bool(start_interior and (diving or _submerged(obs)) and (wps or aim is not ent["pos"]))
            pitch = (swim_pitch(obs, aim, distance, SWIM_EYE + sink) if deep
                     else swim_pitch(obs, ent["pos"], d))
            if not (wps or following) and aim is ent["pos"]:
                pitch = _view_on(obs, ent, b, pitch)
            if hold := swings.pause(session, obs, [aim, *wps]):
                obs, spent = _before_the_blade(session, hold, ref)
                steps, frames = steps + 1, frames + spent
                hist.clear()
                continue
            if wps and climb.step_ahead(session, obs, wps[0]) and (hop := climb.onto(session, wps[0])):
                trip.because(session, "jumped up a step in the path", ref)
                obs = session.cur
                steps, frames = steps + hop["steps"], frames + hop["frames"]
                hist.clear()
                continue
            tf = leaps.along(session, obs, walk_step(session.seq, b, pitch), [aim, *wps])
            if following and frames + tf.frames > FOLLOW_FRAMES:
                return done("timeout")
            depth = obs["pos"][2]
            obs = session.step(tf, "walk")
            if deep and obs.get("pos") and abs(obs["pos"][2] - depth) >= STUCK_MIN_PROGRESS:
                hist.clear()  # going down is getting on
            if abs(b) <= WALK_MAX_BEARING and obs.get("pos"):
                hist.append(distance - _dist_xy(obs["pos"], aim))
            else:
                hist.clear()
        steps += 1
        frames += int(obs.get("frames_run", 0))


# ---- senses v3 skills (spec section 16) ----

SWIM_EYE = 20.0  # camera above the reference position while swimming, approximate
DIVE = 60.0  # a path this far below a swimmer runs under water
# The arch in the well at Cheydinhal ends just above where one comes in, 440 deep, and the path from there
# back to the ladder rises to 418. onward_try_046 met the edge at 420 four times, out of breath (AI-492).
SINKS = (-45.0, -90.0, 45.0)
RISE = 5.0  # units in a step of `surface`: less is a ceiling
STRAIGHT_DOWN, DEPTH_STEPS = 85.0, 12  # degrees; steps at most
AFLOAT_REACH, AFLOAT_STILL = PICK_DIST - 40.0, 3  # units from her eyes; steps that bring her no nearer
CEILING_STEPS = 4
MARKER_ARRIVE = 300.0  # xy units: a marker stands on a creature that moves; close enough to see it in nearby
MARKER_MAX_FRAMES = 120 * P.SHIM_FPS  # hard cap; a walk that keeps gaining ground is not cut short
NO_GAIN_FRAMES = 20 * P.SHIM_FPS  # ...but `timeout` after this long without getting NO_GAIN_UNITS closer (the
# detour ladder alone runs ~750 frames: it ends `stuck` first)
NO_GAIN_UNITS = 50.0
ROUND_MAX = 900.0  # so far she goes to come at a waypoint from another side
WAYPOINT_ARRIVE = 120.0
ARRIVED_IDLE_FRAMES = 3 * P.SHIM_FPS  # go_to a marker already reached: wait this long instead
REPLAN_MARKER_MOVED = 800.0
# xy units: a marker behind a door is walked to by the route (gates included) until this close, then the
# door is aimed at. Further out a straight walk to it hits walls and fences (X3_bot7 at 571 units).
DOOR_MARKER_REACH = 220.0
HOSTILE_NEAR = 450.0
LOW_BREATH_PCT = 30
HP_DROP_FRAC = 0.25
BLIND_DROP_MAX = 300.0  # with no grid route, a goal this far below...
BLIND_DROP_SLOPE = 0.5  # ...and steeper than this drop per unit of ground distance is not walked
ATTACK_MAX_FRAMES = 10 * P.SHIM_FPS
# In live traces another cast at 61â€“73 frames often had no magicka cost.
# Allow a little under two seconds from the prior successful input.
TOUCH_INTERVAL = 7 * P.SHIM_FPS // 4
ISLAND_HINT = {
    "onto_island": "It is {} units {} you on a balcony, a roof or a deck, and only doors lead there, no walk "
                   "or climb.",
    "off_island": "It is {} units {} you, and only a door leads away from up here. The drop is too deep.",
}


def no_walk(session: Any, obs: dict[str, Any], ref: Any, at: Any = None) -> dict[str, Any] | None:
    """What to know before any step to a place under the open sky that no walk leads to."""
    world = getattr(session, "world", None)
    way = world.no_walk(ref, obs.get("cell_id"), obs.get("pos"), at) if hasattr(world, "no_walk") else None
    if way is None:
        return None
    hint = ISLAND_HINT[way.reason].format(abs(way.up), "above" if way.up > 0 else "below")
    if way.nearest_reachable is None:
        return {"approach_dz": way.up, "hint": hint}
    return {"approach_dz": way.up, "via_ref": way.nearest_reachable,
            "hint": f"{hint} Go in by {way.nearest_reachable}."}


HEIGHT_HINT = (
    "It is {} units {} you, and no mapped path leads there from here. Look for a stair, a slope or a lever."
)
LOCKED_ROUTE_HINT = (
    "A locked door blocks this route, so walking there again will fail the same way. An inn room "
    "opens only after you rent it from the innkeeper (Rent in their dialogue). Otherwise use its key. "
    "In a ruin or a cave, go to that door and activate it: lockpicks open most locks if you carry enough. "
    "Or pick another destination."
)
FELL_HINT = (
    "You walked off a drop and fell (AI-287). This way goes over a cliff and the next drop may kill "
    "you. Travel now plans around this drop in this area; if the same target still leads here, survey "
    "again and pick another option, or turn back to a road."
)
ATTACK_REACH = 140.0  # 3D distance at which a swing can land (fists or a short blade, approximate)
ATTACK_CLOSE = 70.0  # keep moving in until this close
BACKPEDAL_CLOSING = 15.0  # backpedal: the foe came at least this much closer since the last step
# ... but wait at most this many steps in a row. AI-276 lab: a Boar circled just out of reach and
# backpedal waited 25 steps until the attack timed out without striking back.
BACKPEDAL_MAX_WAIT = 4
GUARD_APPROACH = 2.5 * ATTACK_REACH  # guarded: hold block while a hostile is this close but out of reach
NO_PATH_HINT = (
    "A wall or obstacle is between you and it, and attack only walks straight at a foe. Use go_to {ref} "
    "first: it follows the walkable paths around walls. Attack again once it is close and in sight."
)
GUARDED_SWING_FRAMES = 54  # a swing's strike lands late; let it finish before the shield goes up
GUARD_RUN_IN = 1.4 * ATTACK_REACH  # ... and further out only while it closes; otherwise run in unshielded
FUTILE_SWINGS = 4  # swings in a row that neither hurt the target nor moved the player: something is between
ATTACK_MAX_PITCH = 85.0  # a fish below or above: look nearly straight down or up
MELEE_AIM_RISE = {"NPC_": 70.0}  # aim at a person's chest, above the reference at the feet
MELEE_AIM_RISE_CREATURE = 35.0  # a wolf, rat or crab: about the middle of its body
MELEE_BODY_OVERLAP = 60.0  # feet this close in height stand on the same level: no vertical gap to reach
MELEE_MAX_DOWN = 30.0  # same level: never look further down than this at a foe (AI-319)
SURFACE_MAX_FRAMES = 40 * P.SHIM_FPS  # she still rises: a ceiling ends it before (AI-493)
LMB = 0  # turn-file button index of the left mouse button (shim ScriptBtnToSdlBtn: 0 left, 1 right)


def _body(obs: dict[str, Any]) -> dict[str, Any]:
    b = obs.get("body")
    return b if isinstance(b, dict) else {}


def seated(obs: dict[str, Any]) -> bool:
    return _body(obs).get("sit") == P.SIT_SLEEP_SITTING


def get_up(session: Any) -> dict[str, Any]:
    """Leave the chair. The use key does it while the crosshair is on nothing it would use instead
    (PlayerCharacter::ProcessControls), and no walking key does: shara_after_009 sat down beside Baurus as he
    asked, and then walked on the spot for six decisions."""
    steps = frames = 0
    for _ in range(GET_UP_TRIES):
        obs = session.cur
        if obs.get("mode") != 1 or not seated(obs):
            break
        if (obs.get("target") or {}).get("form_type") not in (None, *PASSIVE_TARGETS):
            obs = session.step(P.compile_action(
                {"type": "look", "yaw_deg": 0.0, "stop_on_target": False,
                 "pitch_deg": max(-60.0, -60.0 - (P.pitch_deg_of(obs) or 0.0))}, session.seq), "look_away")
            steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
        obs = session.step(P.compile_action({"type": "activate"}, session.seq), "get_up")
        steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
        for _ in range(GET_UP_WAITS):  # she stands once the state is back at 0
            if seated(obs) or not _body(obs).get("sit") or obs.get("mode") != 1:
                break
            obs = session.step(P.compile_action({"type": "wait", "ms": 500}, session.seq), "get_up_wait")
            steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
    return {"steps": steps, "frames": frames, "up": not seated(session.cur)}


def swimming(obs: dict[str, Any]) -> bool:
    b = _body(obs)
    return b.get("swimming") == 1 or b.get("in_water") == 1


def _can_walk_path(obs: dict[str, Any]) -> bool:
    """Keep following the path through shallows. Water contact still matters to other safety checks."""
    body = _body(obs)
    return not swimming(obs) or (
        body.get("in_water") == 1 and body.get("swimming") == 0 and body.get("underwater") == 0
    )


def swims(obs: dict[str, Any]) -> bool:
    """In water, and not standing on its floor. Who stands in the shallows can cast, block and rest: 7 of 8
    recorded spells went off there. With 50 health left rt_shara_56 stood in 80 units of it for two minutes,
    and four heals were refused because she "swam" (AI-739)."""
    return not _can_walk_path(obs)


def level_pitch(obs: dict[str, Any]) -> float:
    """Return walking view to the horizon without disturbing underwater steering."""
    pitch = P.pitch_deg_of(obs)
    if swimming(obs) or pitch is None or abs(pitch) < 3 or obs.get("mode", 1) != 1:
        return 0.0
    return -pitch


def level_move(obs: dict[str, Any], turn: P.TurnFile) -> P.TurnFile:
    """Recenter before a manual move, retaining the requested key duration and heading."""
    pitch = level_pitch(obs)
    if not pitch:
        return turn
    correction, n = _mouse_lines(*P.look_counts(0, pitch))
    shifted = [f"{_frame_of(line) + n} {line.split(' ', 1)[1]}" for line in turn.lines]
    return P.TurnFile(turn.seq, turn.frames + n, turn.stop_on_target, correction + shifted)


def swim_pitch(obs: dict[str, Any], pos: list[float], dist: float, aim_dz: float = 0.0) -> float:
    """When swimming, the pitch change that points the view at `pos` (+ aim_dz): swimming follows the view.
    On land walk looking ahead. Positive looks down."""
    if not swimming(obs):
        return level_pitch(obs)
    cur = P.pitch_deg_of(obs) or 0.0
    eye = float(obs["pos"][2]) + SWIM_EYE
    want = math.degrees(math.atan2(eye - (float(pos[2]) + aim_dz), max(dist, 1.0)))
    want = max(-60.0, min(60.0, want))
    return max(-30.0, min(30.0, want - cur))


def _submerged(obs: dict[str, Any]) -> bool:
    """Under water, whether or not she needs air there."""
    return _body(obs).get("underwater") == 1 or _body(obs).get("submerged") == 1


def _path_below(obs: dict[str, Any], wps: list[list[float]]) -> bool:
    """She swims with her head in the air, and the way on runs under water."""
    return bool(
        wps and P.is_interior(obs) and _body(obs).get("swimming") == 1 and not _submerged(obs)
        and wps[0][2] < obs["pos"][2] - DIVE)


FLOATS = 60.0  # what lies this far above the water at most is afloat, or on its floor
GOAL_NODE = 260.0  # path nodes this near a goal are where its route can end


def _under_goal(session: Any, grid: Any, obs: dict[str, Any], goal: list[float]) -> list[float]:
    """Where to plan to. A body in a flooded room rises to the surface, 200 above the path, and no node
    counted as near it any more. The route was a straight line then, into the wall of the well (AI-534)."""
    level = getattr(getattr(session, "world", None), "water", lambda cell: None)(obs.get("cell_id"))
    if level is None or getattr(grid, "z_tol", None) is None or goal[2] > level + FLOATS:
        return goal
    near = [grid.pts[i][2] for _, i in grid.near(*goal[:2], GOAL_NODE)]
    if not near or any(abs(z - goal[2]) <= grid.z_tol for z in near):
        return goal
    return [*goal[:2], max((z for z in near if z < goal[2]), default=goal[2])]


def _over_path(grid: Any, obs: dict[str, Any]) -> list[float]:
    """Where to plan from. A swimmer in a flooded room is above the path, too far for it to count as near.
    In Wellspring Cave rt_life_09 swam in circles for 90 seconds: the point behind her was 92 below, the one
    before her 118, and each new plan began with the one behind (AI-592)."""
    pos = list(obs["pos"])
    if _body(obs).get("swimming") != 1 or getattr(grid, "z_tol", None) is None:
        return pos
    below = [p for _, i in grid.near(*pos[:2], WAYPOINT_ARRIVE * 2.5) if (p := grid.pts[i])[2] <= pos[2]]
    return [*pos[:2], min(below, key=lambda p: math.dist(p, pos))[2]] if below else pos


def _breath_pct(obs: dict[str, Any]) -> float | None:
    b = _body(obs)
    if b.get("underwater") != 1 or not isinstance(b.get("breath"), (int, float)) or b["breath"] < 0:
        return None
    bmax = float(b.get("breath_max") or 20.0)
    return 100.0 * float(b["breath"]) / bmax


def watch_pursuit(session: Any, ms: float) -> dict[str, Any]:
    """Break a requested pause after a door crossing as soon as a pursuer appears."""
    start = session.cur
    followers = session.pursuit.refs.copy()
    requested = P.ms_to_frames(ms)
    frames = steps = 0
    outcome = "completed"
    while frames < requested:
        pulse = P.TurnFile(session.seq, min(requested - frames, P.SHIM_FPS // 4), False)
        obs = session.step(pulse, "watch_pursuit")
        steps += 1
        ran = obs.get("frames_run") or 0
        frames += ran
        if obs.get("mode") != 1 or obs.get("cell_id") != start.get("cell_id"):
            outcome = obs.get("stop_reason") or "interrupted"
            break
        if ran <= 0 or not obs.get("nearby_ok") or obs.get("hp") is None:
            outcome = "interrupted"
            break
        if obs["hp"] < start["hp"]:
            outcome = "hp_drop"
            break
        if _hostiles(obs, HOSTILE_NEAR) or any(
            actor["ref"] in followers and actor.get("hostile") and not actor.get("dead")
            for actor in P.nearby_raw(obs)
        ):
            outcome = "hostile_near"
            break
    return dict(outcome=outcome, steps=steps, frames=frames, requested_frames=requested)


def _hostiles(obs: dict[str, Any], radius: float) -> set[str]:
    return {
        r["ref"]
        for r in P.nearby_raw(obs)
        if r.get("hostile") == 1 and not r.get("dead") and danger.within_reach(obs, r, radius)
    }


GATE_REACH = 350.0  # xy units: a swing door or gate this close to where the walk is blocked may be the block
# Activations per gate per walk: the shim cannot see open or shut, so a second one undoes a wrong toggle.
GATE_TRIES = 2


APPROACH_REACH = 120.0  # xy units from a load door's approach point: turn and walk the last bit to the door


def door_approach(session: Any, ref: str | None) -> list[float] | None:
    """Where the game sets the player down coming out through `ref`'s paired door (esm_names): walkable,
    just in front of `ref` on the side the player uses it from. None when unknown."""
    p = _set_down(session, ref)
    return list(p[:3]) if p else None


def _set_down(session: Any, ref: str | None) -> Any:
    """That place with the way one looks there. Of two doors that have each other's, the right one."""
    idx = getattr(session, "names_index", None)
    if not ref or idx is None:
        return None
    doors = getattr(getattr(session, "world", None), "_by_ref", None)
    door = doors.get(P.parse_hex_id(ref)) if isinstance(doors, dict) else None
    return getattr(door, "stand", None) or (getattr(idx, "door_approach", None) or {}).get(ref)


LANE = (290.0, 150.0)  # units out from where one arrives through a door


def _lane(session: Any, ref: str, approach: list[float]) -> list[list[float]]:
    """The way in to a door from straight before it, for one without a path. Whoever comes in through it
    looks away from it, into the open.

    The lower door to the Catacombs of Sancre Tor lies round a bend of its tunnel. shara_after_060 swam in
    the pool before it for 50 decisions, and walked at the rock beside it whenever she got to the shore
    (AI-490)."""
    row = _set_down(session, ref) or ()
    if len(row) < 4 or not approach:
        return []
    x, y, z = approach[:3]
    return [[x + d * math.sin(row[3]), y + d * math.cos(row[3]), z] for d in LANE]


def is_load_door(session: Any, ref: str) -> bool:
    """A door that changes place when activated (XTEL). Unknown (no master file index) counts as one, so the
    skills never open a door they cannot classify."""
    idx = getattr(session, "names_index", None)
    if idx is None or not hasattr(idx, "load_doors"):
        return True
    return ref in idx.load_doors


def refuge(session: Any, ref: str) -> bool:
    """A door that ends a chase: to another place, and not into Oblivion. batch1_neutral_033 lost against two
    creatures that had come out of an Oblivion Gate, and the gate was the nearest door. Two Frost Atronachs
    stood behind it (AI-800)."""
    dives = getattr(getattr(session, "world", None), "into_oblivion", None)
    return is_load_door(session, ref) and not (dives and dives(ref))


def gate_state(session: Any, ref: str | None) -> str | None:
    """`open` or `shut` for a swing door (never a load door) when the player has proof: walking into it
    and not moving shows it shut, and each activation since flips that. None when unknown. The game
    reports neither: saves keep doors as left, and people open and shut them (AI-259 v17f: counting from
    the master file said "open" for a door an earlier session had left open, after one activation shut it)."""
    if not ref or is_load_door(session, ref):
        return None
    return gate_seen(session, ref) or (getattr(session, "gate_known", None) or {}).get(ref)


def gate_seen(session: Any, ref: str | None) -> str | None:
    """What the game says now: GetOpenState is 1 open, 2 opening, 3 closed, 4 closing (the shim, with
    VIBQA_OBS_EXT). Anyone looking at a gate can tell."""
    return {1: "open", 2: "open", 3: "shut", 4: "shut"}.get(_open_state(session, ref) if ref else None)


DOOR_HALF_WIDTH = 0.7  # of the drawn radius, which also spans the height


def shut_door_between(
    session: Any, obs: dict[str, Any], goal: list[float], reach: float = GATE_REACH,
) -> str | None:
    """The shut swing door that stands across the straight line to `goal`, within `reach` of us, or None.

    From where the door is drawn: its reference sits on the hinge or above the frame, 200 units off."""
    pos, found = obs.get("pos"), []
    if not pos or not goal:
        return None
    dx, dy = goal[0] - pos[0], goal[1] - pos[1]
    length = math.hypot(dx, dy)
    for row in obs.get("nearby") or ():
        mid, rad, ref = row.get("mid"), row.get("rad"), P.fmt_id(P.parse_hex_id(row.get("ref")))
        if (row.get("ft") != 24 or row.get("open_state") != 3 or not mid or not rad or not ref or length < 1.0
                or is_load_door(session, ref)):
            continue
        ox, oy = mid[0] - pos[0], mid[1] - pos[1]
        along, off = (ox * dx + oy * dy) / length, abs(ox * dy - oy * dx) / length
        if 0.0 < along < min(length, reach) and off <= DOOR_HALF_WIDTH * rad and abs(mid[2] - pos[2]) <= rad:
            found.append((along, ref))
    return min(found)[1] if found else None


LEAF_NEAR, LEAF_FRAME = 90.0, 40.0  # units to an open leaf she is stopped at, and of frame at its hinge
BESIDE_IT, BEFORE_IT = 35.0, 80.0  # units from the middle of an open door: to the side, and to walk from


def open_leaf_between(session: Any, obs: dict[str, Any], goal: list[float]) -> str | None:
    """The open swing door whose leaf stands between her and `goal`, right beside her.

    The leaf goes from the hinge, where the door has its reference point, through its drawn middle."""
    pos = obs.get("pos")
    for row in (obs.get("nearby") or ()) if pos and goal else ():
        at, mid, rad = row.get("pos"), row.get("mid"), row.get("rad")
        ref = P.fmt_id(P.parse_hex_id(row.get("ref")))
        if row.get("ft") != 24 or row.get("open_state") != 1 or not (at and mid and rad and ref) or (
                is_load_door(session, ref) or abs(mid[2] - pos[2]) > rad):
            continue
        half = _dist_xy(at, mid)
        if not 20.0 <= half <= rad:
            continue  # some doors have their reference point far off
        ux, uy = (mid[0] - at[0]) / half, (mid[1] - at[1]) / half
        rel = [(p[0] - at[0], p[1] - at[1]) for p in (pos, goal)]
        # Along the leaf from its hinge, and to the side of it.
        (a0, s0), (a1, s1) = ((x * ux + y * uy, y * ux - x * uy) for x, y in rel)
        if s0 * s1 < 0 and abs(s0) <= LEAF_NEAR and -LEAF_FRAME <= a0 <= 2 * half + LEAF_FRAME and (
                -LEAF_FRAME <= a0 + (a1 - a0) * s0 / (s0 - s1) <= 2 * half):
            return ref
    return None


def doorway(session: Any, obs: dict[str, Any], ref: str | None, grid: Any = None) -> list[float] | None:
    """Where the way through an open swing door lies, on the floor. None unless the game says it is open.

    An open door leaves nothing in its frame to aim at, and its reference can lie 213 units to the side of the
    way through and 248 up. shara_kv_tr3 looked for one it had just opened for 1,400 frames, walked in and
    out, and was told it was likely behind bars. A house door's middle moves 67 as it swings, so go by where
    it was drawn while shut."""
    if not ref or not getattr(session, "new_game", False) or gate_seen(session, ref) != "open" or (
            is_load_door(session, ref)):
        return None
    row = next((r for r in obs.get("nearby") or () if P.fmt_id(P.parse_hex_id(r.get("ref"))) == ref), None)
    if not row or not row.get("pos"):
        return None
    spot = (getattr(session, "_doorways", None) or {}).get(ref) or row.get("mid") or row["pos"]
    rad, pos = row.get("rad") or PICK_DIST, obs.get("pos")
    grid = grid or nav_for(session, obs)
    floors = [grid.pts[i][2] for _, i in grid.near(*spot[:2], PICK_DIST)
              if spot[2] - rad <= grid.pts[i][2] <= spot[2]] if hasattr(grid, "near") else []
    if floors:
        return [*spot[:2], floors[0]]
    return [*spot[:2], pos[2] if pos and abs(spot[2] - pos[2]) <= rad else spot[2]]


def swing_note(session: Any, ref: str | None) -> str | None:
    """What the player knows about a swing door this session, or None when it never touched it."""
    if ref and (getattr(session, "gate_blocked_open", None) or {}).get(ref):
        return (
            "not passable from here: it stopped you even after you had opened it, so the gate is not "
            "what blocks you (a step, a ledge or its open leaf). Do not activate it again; take another "
            "route or exit."
        )
    if not is_load_door(session, ref) and (seen := gate_seen(session, ref)):
        if seen == "shut":
            return "shut: activate it once, then walk through."
        goal = (getattr(session, "_barred", None) or {}).get(ref)
        return "open: walk through it. Activating it would shut it." + (
            f" It barred your way to {goal} before: go there again now." if goal else "")
    if gate_state(session, ref) == "open":
        return "open: it stopped you while shut, and you activated it once since. Walk through it now."
    if gate_state(session, ref) == "shut":
        return "shut: walking into it did not move you. Activate it once, then walk through."
    if (getattr(session, "gate_toggles", None) or {}).get(ref) and not is_load_door(session, ref):
        return (
            "Each activation swings it open or shut, and it may have started either way. If walking "
            "into it does not move you, it is shut: activate it once, then walk through."
        )
    return None


def gate_toggled(session: Any, before: dict[str, Any], after: dict[str, Any], compiled: str) -> str | None:
    """The swing door this delivered activation toggled, or None. A locked door, a lock-pick menu, a
    teleport or an undelivered key toggles nothing."""
    ref = _target_ref(before)
    if (
        not ref or (before.get("target") or {}).get("form_type") != 24
        or f"key_down 0x{P.KEY_DIK['activate']:02X}" not in compiled
        or not (after.get("delivered") or {}).get("key_down")
        or int(after.get("mode", 0) or 0) != 1 or after.get("cell_id") != before.get("cell_id")
        or locked_target(before) == ref or locked_target(after) == ref
        or is_load_door(session, ref)
    ):
        return None
    return ref


GATE_CLEARS_WITHIN = 1500.0  # xy units from the player: targets an opened door may have made reachable
GATE_TARGET_MIN = 60.0  # closer than this, a tall gate can drop out of the crosshair
ELEVATED_DOOR_DZ = 100.0  # a door reference this far above the player: look around at eye level
RING_LOOKS = 12
GATE_BUMP_REACH = 90.0  # xy units: a swing door this close ahead stops a forward walk only when shut
GATE_BUMP_CONE = 40.0  # degrees either side of the facing
GATE_BUMP_MOVED = 3.0  # xy units: less than this over a forward walk is a stop


def gate_bumped(session: Any, before: dict[str, Any], after: dict[str, Any], compiled: str) -> str | None:
    """The swing door a forward walk ran into and stopped at, or None (v17f: 0.2 units per try)."""
    if (
        f"key_down 0x{P.KEY_DIK['forward']:02X}" not in compiled
        or int(before.get("mode", 0) or 0) != 1 or int(after.get("mode", 0) or 0) != 1
        or after.get("cell_id") != before.get("cell_id")
        or int(after.get("frames_run", 0) or 0) < 15
        or not before.get("pos") or not after.get("pos")
        or _dist_xy(before["pos"], after["pos"]) >= GATE_BUMP_MOVED
    ):
        return None
    yaw = P.yaw_deg_of(before) or 0.0
    for r in P.nearby_raw(before):
        if r["dist"] > GATE_BUMP_REACH:
            break
        if (
            r.get("type") == "DOOR" and not is_load_door(session, r["ref"])
            and abs(P.bearing_deg(before["pos"], yaw, r["pos"])) <= GATE_BUMP_CONE
        ):
            return r["ref"]
    return None


def note_gate_toggle(session: Any, before: dict[str, Any], after: dict[str, Any], compiled: str) -> None:
    """Learn from one delivered turn: a forward walk stopped at a swing door proves it shut; an
    activation flips a known state. Opening a door changes the routes here, so earlier failures to reach
    what is near it stop counting (bb60 t1691 refused Chanel, in view behind the door it had just
    opened, on four failures from before)."""
    known = getattr(session, "gate_known", None)
    if isinstance(known, dict) and (bumped := gate_bumped(session, before, after, compiled)):
        if known.get(bumped) == "open":
            # Stopped by a gate believed open: something else blocks this way. DeepSeek v15at
            # (`20261218_170516_83a8`) opened a raised Iron Gate outside Skingrad, was stopped
            # again, and shut and reopened it until the stall check ended the run.
            blocked = session.__dict__.setdefault("gate_blocked_open", {})
            blocked[bumped] = blocked.get(bumped, 0) + 1
        known[bumped] = "shut"
    gate = gate_toggled(session, before, after, compiled)
    toggles = getattr(session, "gate_toggles", None)
    if not gate or not isinstance(toggles, dict):
        return
    toggles[gate] = toggles.get(gate, 0) + 1
    if isinstance(known, dict) and gate in known:
        known[gate] = "open" if known[gate] == "shut" else "shut"
    stuck = getattr(session, "stuck_targets", None)
    if gate_state(session, gate) != "shut" and isinstance(stuck, dict):
        here = {r["ref"] for r in P.nearby_raw(after) if r["dist"] <= GATE_CLEARS_WITHIN}
        for ref in [r for r in stuck if r in here]:
            del stuck[ref]
            (getattr(session, "stuck_where", None) or {}).pop(ref, None)


def locked_target(obs: dict[str, Any]) -> str | None:
    """The *current* door prompt. An older failure must not veto a newly opened route."""
    target = obs.get("target") or {}
    if target.get("form_type") == 24 and any(
        str(line).strip().casefold() in P.LOCK_PROMPTS for line in obs.get("hud") or ()
    ):
        return _target_ref(obs)
    return None


PROMPT_FRAMES = 120  # the word for its lock has come up to 77 frames after the door was in view


def no_lock_on(session: Any, obs: dict[str, Any], target: dict[str, Any]) -> bool:
    """Whether the door before her, for which the game shows no lock, has none. The word may only not be there
    yet: after the lockpick menu batch1_neutral_093 took the Very Hard gate for open, and was sent to it as
    the way out of the fight in which it died (AI-873)."""
    ref, frame = target["ref"], obs.get("world_frame")
    since = session.__dict__.setdefault("_no_prompt", {})
    first = since.get(ref, frame)
    since.clear()
    if ref not in (session.__dict__.get("keyed_doors") or ()) or _open_state(session, ref) in (1, 2):
        return True
    names = f"{target.get('name')} {target.get('leads_to')}".casefold()
    if any(str(line).strip() and str(line).strip().casefold() in names for line in obs.get("hud") or ()):
        return True  # it shows where the door leads
    if type(frame) is not int or frame - first >= PROMPT_FRAMES:
        return True
    since[ref] = first
    return False


def shut_to_her(session: Any, obs: dict[str, Any], ref: str) -> bool:
    """A door she has seen locked and carries no key for. It is no way out of a fight.

    life_01_036 stood at the farm with four goblins. The nearest door was the locked farmhouse, and each of
    four fights ended with a walk to it and the lockpick menu, after two blows in all (AI-467)."""
    if (lock_key(session, obs, ref) or {}).get("carried"):
        return False
    return ref in (getattr(session, "__dict__", {}).get("keyed_doors") or ()) or locked_target(obs) == ref


def gate_to_open(session: Any, obs: dict[str, Any], tries: dict[str, int]) -> str | None:
    """The nearest swing door or gate within GATE_REACH not yet tried GATE_TRIES times, or None."""
    for r in P.nearby_raw(obs):
        if r["dist"] > GATE_REACH:
            break
        ref = r["ref"]
        if (r.get("type") == "DOOR" and tries.get(ref, 0) < GATE_TRIES and not is_load_door(session, ref)
                and gate_seen(session, ref) != "open"):
            return ref
    return None


def open_door(session: Any, ref: str) -> dict[str, Any]:
    """Walk to a swing door or gate, put the crosshair on it and activate it (the activate turn runs long
    enough for it to swing). Outcomes: `opened`, or go_to's outcome when the gate could not be reached or
    aimed at. Never used on load doors."""
    if locked_target(session.cur) == ref:
        return {"outcome": "locked_door", "blocked_by": ref, "steps": 0, "frames": 0}
    res = go_to(session, ref, open_gates=False)
    if locked_target(session.cur) == ref:
        return {**res, "outcome": "locked_door", "blocked_by": ref}
    if res["outcome"] != "arrived":
        return res
    if gate_seen(session, ref) == "open":  # by someone else, meanwhile: using it would shut it
        return {**res, "outcome": "opened"}
    obs = session.step(P.compile_action({"type": "activate"}, session.seq), "open_gate")
    res["steps"] += 1
    res["frames"] += int(obs.get("frames_run", 0))
    res["outcome"] = "opened"
    return res


# Route following (Fable review of X3_bot8/9, 2026-12-14): of 1,077 return-trip steps only 395 walked
# freely; 273 slid along fences at 4-12 units a step, unseen by a test of 20 units over 5 steps.
REPLAN_OFF_GRID_STEPS = 18  # with no waypoints left, look for the graph again this often (3 s of steps)
LAND_GOAL_NODE = 300.0  # a goal this close to a graph node is on land among paths: price legs off it high
OFF_GRID_LAND = 6.0
EDGE_LOOKAHEAD = 150.0  # aim this far along the current route edge, not at its far node
SLOW_FRAC = 0.4  # progress below this share of the recent free speed is a block (sliding along a fence)
SLOW_STEPS = 3
FREE_SPEED0 = 25.0  # units per 10-frame step before any free walking was seen


def edge_aim(pos: list[float], a: list[float], b: list[float], ahead: float = EDGE_LOOKAHEAD) -> list[float]:
    """A point `ahead` units further along segment a->b than `pos`'s projection on it (clipped to b): the
    walker keeps to the edge instead of cutting the corner from wherever it stands into a fence."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    if L2 < 1e-6:
        return list(b)
    t = ((pos[0] - a[0]) * dx + (pos[1] - a[1]) * dy) / L2
    t = min(1.0, max(0.0, t) + ahead / math.sqrt(L2))
    return [a[0] + dx * t, a[1] + dy * t, a[2] + (b[2] - a[2]) * t]


# Detours when blocked on the way to a marker: (degrees off the line to the marker, frames of walking).
# Sides alternate, starting with the side the marker lies on (a bug-style way round a wall or a house).
DETOURS = ((70.0, 60), (70.0, 90), (100.0, 120), (100.0, 150), (140.0, 150), (140.0, 180))


def _walk_heading(session: Any, heading_deg: float, frames: int) -> tuple[dict[str, Any], int, int]:
    """Walk on a fixed absolute heading for about `frames` frames, re-aiming every step."""
    obs = session.cur
    start_cell = obs.get("cell_id")
    start_interior = P.is_interior(obs)
    done_f = steps = 0
    while done_f < frames:
        yaw = P.yaw_deg_of(obs) or 0.0
        b = P.wrap180(heading_deg - yaw)
        obs = session.step(walk_step(session.seq, b, level_pitch(obs)), "detour")
        done_f += int(obs.get("frames_run", 0)) or STEP_FRAMES
        steps += 1
        if interrupted(obs) or _entered_other_space(obs, start_cell, start_interior):
            break
    return obs, done_f, steps


def go_to_marker(session: Any, marker: int) -> dict[str, Any]:
    """Walk or swim toward compass marker `marker` (its position is re-read every step: the marker moves
    with its creature). Ends `arrived` within MARKER_ARRIVE xy units, `at_door` with the crosshair on the
    load door the marker lies behind (activate it to go through), or on `hostile_near` (a hostile that
    was not near at the start comes within HOSTILE_NEAR), `hp_drop`, `low_breath`, `marker_gone`, `stuck`,
    `timeout`, `cell_changed`, `menu_opened`; `already_here` (after a 3 s wait) when it starts
    within reach."""
    from vibqa.play import v3 as V3

    obs = session.cur
    start_cell = obs.get("cell_id")
    start_interior = P.is_interior(obs)
    hp0 = obs.get("hp")
    near0 = _hostiles(obs, HOSTILE_NEAR)
    frames = steps = rung = 0
    hist: list[list[float]] = []
    first = V3.markers_raw(obs)
    want = first[marker]["target"] if 0 <= marker < len(first) else None
    side0 = 1.0
    grid = nav_for(session, obs)  # the cell's own graph indoors, the worldspace's outdoors
    wps: list[list[float]] = []
    avoid: list[list[float]] = []  # waypoints the walk got stuck short of: the next plan goes round them
    planned_for: list[float] | None = None
    gate_tries: dict[str, int] = {}
    gates: list[dict[str, Any]] = []  # gates opened on the way, reported with the outcome
    seg_from: list[float] | None = None  # start of the route edge being walked
    since_plan = 0
    replans = 0
    speeds: list[float] = []  # xy units per step of recent steps that faced the aim
    free_speed = FREE_SPEED0
    was_swimming = swimming(obs)
    goal_prev: list[float] | None = None
    best_d = math.inf
    gain_at = 0

    def plan(o: dict[str, Any], goal: list[float]) -> None:
        nonlocal wps, planned_for, seg_from, since_plan, replans
        planned_for = list(goal)
        since_plan = 0
        replans += 1
        seg_from = list(o["pos"]) if o.get("pos") else None
        if grid is None or not o.get("pos"):
            wps = []
            return
        land = bool(grid.near(goal[0], goal[1], LAND_GOAL_NODE)) if hasattr(grid, "near") else False
        kw = {"off_factor": OFF_GRID_LAND} if land else {}
        wps = ground.round_cliffs(session, o, _route(grid, o["pos"], goal, avoid, **kw), goal, avoid)

    def done(outcome: str, **extra: Any) -> dict[str, Any]:
        out = {"outcome": outcome, "steps": steps, "frames": frames, "unstuck": rung, "replans": replans}
        if gates:
            out["gates"] = gates
        m = _marker(obs)
        if m is not None:
            out["dist"] = round(V3.dist_xy(obs["pos"], m["pos"]))
        out.update(extra)
        return out

    def _marker(o: dict[str, Any]) -> dict[str, Any] | None:
        ms = V3.markers_raw(o)
        for m in ms:  # follow the same target when the list order changes
            if want and m["target"] == want:
                return m
        return ms[marker] if 0 <= marker < len(ms) else None

    while True:
        if steps and _entered_other_space(obs, start_cell, start_interior):
            return done("cell_changed")
        if steps and (why := interrupted(obs)):
            return done(why)
        m = _marker(obs)
        if m is None:
            return done("marker_gone")
        gd = V3.dist_xy(obs["pos"], goal_prev) if goal_prev is not None else None
        if gd is not None and gd < best_d - NO_GAIN_UNITS:
            best_d, gain_at = gd, frames
        if frames >= MARKER_MAX_FRAMES or frames - gain_at >= NO_GAIN_FRAMES:
            return done("timeout")
        if steps:
            hp = obs.get("hp")
            if (
                isinstance(hp0, (int, float))
                and isinstance(hp, (int, float))
                and hp < hp0 * (1 - HP_DROP_FRAC)
            ):
                return done("hp_drop")
            new = _hostiles(obs, HOSTILE_NEAR) - near0
            if new:
                return done("hostile_near", hostile=sorted(new)[0])
            if breath.ends(session, obs):
                return done("low_breath")
        d = V3.dist_xy(obs["pos"], m["pos"])
        # A marker behind a load door: the walk's goal is the door's approach point (the spot outside it
        # where the game puts a player coming out), not the door, whose position is inside the wall: aiming
        # at it led round the back of Aelwin's house (X3_bot8/9 stuck 577 units away, same spot both runs).
        appr = door_approach(session, m.get("door"))
        goal = appr if appr is not None else m["pos"]
        goal_prev = goal
        near_door = (
            V3.dist_xy(obs["pos"], appr) <= APPROACH_REACH if appr is not None else d <= DOOR_MARKER_REACH
        )
        if m.get("door") and near_door:
            # The marker lies behind a load door (the compass then points at the door: X3_bot6 waited at
            # Aelwin's house door for 40 turns). Walk to the door and leave the crosshair on it; the model
            # activates it.
            gres = go_to(session, m["door"])
            obs = session.cur
            steps += gres["steps"]
            frames += gres["frames"]
            if gres["outcome"] == "arrived":
                return done("at_door", door=m["door"])
            if gres["outcome"] in ("menu_opened", "cell_changed", "invalid_sample"):
                return done(gres["outcome"])
            return done("door_" + gres["outcome"], door=m["door"])
        if d <= MARKER_ARRIVE and not m.get("door"):  # a door marker: keep walking until DOOR_MARKER_REACH
            if not steps:
                # Already here: let game time pass (quest scripts run every few seconds, and a marker moves
                # on only when one has) rather than ending a turn with the game paused. Head above water
                # first: idling under water drowns (X3_explore13 lost ~200 health that way).
                if _body(obs).get("underwater") == 1:
                    sres = surface(session)
                    obs = session.cur
                    steps += sres["steps"]
                    frames += sres["frames"]
                    if sres["outcome"] != "surfaced":
                        return done(sres["outcome"])
                obs = session.step(
                    P.TurnFile(seq=session.seq, frames=ARRIVED_IDLE_FRAMES, stop_on_target=False), "idle"
                )
                frames += int(obs.get("frames_run", 0))
                return done("already_here")
            return done("arrived")
        swim_now = swimming(obs)
        if (
            planned_for is None
            or V3.dist_xy(planned_for, goal) > REPLAN_MARKER_MOVED
            or (was_swimming and not swim_now)  # ashore: the paths start here
            or (not wps and since_plan >= REPLAN_OFF_GRID_STEPS)  # off the graph: is it in reach now?
        ):
            plan(obs, goal)
        was_swimming = swim_now
        since_plan += 1
        # Drop waypoints reached or passed (closer to the next one than this one is).
        while wps and (
            V3.dist_xy(obs["pos"], wps[0]) <= WAYPOINT_ARRIVE
            or (len(wps) > 1 and V3.dist_xy(obs["pos"], wps[1]) < V3.dist_xy(wps[0], wps[1]))
        ):
            seg_from = wps.pop(0)
        if wps:
            aim = edge_aim(obs["pos"], seg_from, wps[0]) if seg_from is not None else wps[0]
        else:
            aim = goal
        yaw = P.yaw_deg_of(obs) or 0.0
        b = P.bearing_deg(obs["pos"], yaw, aim)
        # Blocked: progress far below the free walking speed over the last steps while facing the aim point
        # (sliding along a fence counts; a route may lead away from the marker, so distance to it is no
        # measure).
        hist.append(obs["pos"])
        if len(hist) >= 2 and abs(b) <= 45:
            speeds.append(V3.dist_xy(hist[-2], hist[-1]))
            if len(speeds) >= SLOW_STEPS and min(speeds[-SLOW_STEPS:]) >= SLOW_FRAC * free_speed:
                free_speed = max(FREE_SPEED0 * 0.5, sorted(speeds[-8:])[len(speeds[-8:]) // 2])
        elif abs(b) > 45:
            speeds.clear()
        slow = len(speeds) >= SLOW_STEPS and all(v < SLOW_FRAC * free_speed for v in speeds[-SLOW_STEPS:])
        if slow or (
            len(hist) > STUCK_STEPS + 2
            and V3.dist_xy(hist[-STUCK_STEPS - 3], obs["pos"]) < 2 * STUCK_MIN_PROGRESS
            and abs(b) <= 45
        ):
            speeds.clear()
            # A shut gate or door across the way (Weye's garden gates, X3_bot3): open it before going round.
            gate = gate_to_open(session, obs, gate_tries)
            if gate is not None:
                gate_tries[gate] = gate_tries.get(gate, 0) + 1
                gres = open_door(session, gate)
                obs = session.cur
                steps += gres["steps"]
                frames += gres["frames"]
                gates.append({"ref": gate, "outcome": gres["outcome"]})
                hist.clear()
                if gres["outcome"] in ("menu_opened", "cell_changed"):
                    return done(gres["outcome"])
                plan(obs, goal)
                continue
            bar = _barred(session, grid, obs, avoid, wps, seg_from, goal) if grid is not None else ""
            if bar == "round":
                hist.clear()
                plan(obs, goal)
                continue
            if rung >= len(DETOURS):
                return done("stuck")
            # Go round: first on the side the marker lies, then the other, wider each time.
            if rung == 0:
                side0 = 1.0 if b >= 0 else -1.0
            ang, n = DETOURS[rung]
            sign = side0 if rung % 2 == 0 else -side0
            rung += 1
            hist.clear()
            if bar == "through":
                pass  # the link has its price
            elif wps:
                _avoid_waypoint(grid, avoid, wps, goal)
            elif seg_from is not None:  # blocked on the leg off the graph: leave it from another node
                avoid.append(list(seg_from))
            heading = (P.yaw_deg_of(obs) or 0.0) + b + sign * ang
            obs, f, k = _walk_heading(session, heading, n)
            frames += f
            steps += k
            plan(obs, goal)
            continue
        else:
            # Swim level toward a marker far away (diving only near it); go_to/attack then use depth.
            dp = (
                swim_pitch(obs, [aim[0], aim[1], obs["pos"][2] - SWIM_EYE], d)
                if d > 600 or wps
                else (swim_pitch(obs, m["pos"], d))
            )
            obs = session.step(walk_step(session.seq, b, dp), "walk")
        steps += 1
        frames += int(obs.get("frames_run", 0))


TRAVEL_Z_TOL = 90.0


def _remember_fall(session: Any, cell: Any, *points: Any) -> None:
    """AI-345: DeepSeek `20261219_213635_4b59` (Grayrock Cave, t45-t54) walked one route to a bedroll five
    times; each time it climbed a loop and walked off the same ledge back down beside its start. Keep the
    waypoint the walk left from and the spot the fall began out of later plans in this cell."""
    if not getattr(session, "new_game", False):
        return
    spots = getattr(session, "fall_spots", None)
    if not isinstance(spots, dict):
        spots = {}
        try:
            session.fall_spots = spots
        except AttributeError:
            return
    row = spots.setdefault(cell, [])
    for q in points:
        if isinstance(q, (list, tuple)) and len(q) >= 3 and list(q[:3]) not in row:
            row.append(list(q[:3]))


ESCAPE_GAP = 500.0  # AI-363 c59: the model wanted this much room before deciding how to heal.


def escape_pursuers(obs: dict) -> set[str]:
    """Only arm on close contact. Starting another walk already clear must not instantly stop it."""
    return _hostiles(obs, ESCAPE_GAP)


def _escape_pause(obs: dict, pursuers: set[str], frames: int) -> dict | None:
    """Yield the decision, never infer that a cast is safe from distance alone."""
    nearby = P.nearby_raw(obs)
    tracked = {e["ref"] for e in nearby}
    gaps = [e["dist"] for e in nearby if not e["dead"] and (e["ref"] in pursuers or e["hostile"])]
    nearest = min(gaps, default=None)
    if pursuers and pursuers <= tracked and (nearest is None or nearest > ESCAPE_GAP):
        return {"reason": "separated", "nearest": round(nearest) if nearest is not None else None,
                "hint": "You opened a gap. Check for ranged attacks and heal if safe."}
    if frames >= MAX_FRAMES:
        return {"reason": "limit", "hint": "Escape paused. Check pursuers and cover before moving again."}
    return None


ACROSS_SHAFT = ("The straight way there crosses an open shaft: a fatal fall. Do not walk or jump toward it. "
                "Keep to the outside of the ring, and use rejoin_path or survey to find a way back up.")


def travel(session: Any, pos: list[float], *, door: str | None = None,
           escape_from: set[str] | None = None, within: float = ARRIVE_DIST) -> dict[str, Any]:
    """Walk to a fixed position, or the approach of the first door on the route.

    The caller activates the destination door. A verified local obstruction can be
    tried en route. Positions describe this space or its first door. No compass is needed.
    """
    if lava.sunk(session, session.cur, pos):
        return {"outcome": "out_of_reach", "steps": 0, "frames": 0, "dist": None, "hint": lava.SUNK_HINT}
    if burnt := lava.first(session):
        return {**burnt, "dist": None}

    def leg() -> dict[str, Any]:
        return _over_plates(session, pos,
                            lambda: _travel(session, pos, door=door, escape_from=escape_from, within=within))

    if escape_from is not None or len(pos) != 3 or not all(isinstance(v, (float, int)) for v in pos):
        return leg()
    return trip.run(session, leg, lambda: pos, goal=door)


def _travel(session: Any, pos: list[float], *, door: str | None = None,
            escape_from: set[str] | None = None, within: float = ARRIVE_DIST) -> dict[str, Any]:
    from vibqa.play import navguide  # navguide imports this module

    frames = steps = rung = replans = close = 0
    pace = CLOSE_PACE
    trip.because(session, "on the way", door)
    # AI-352: a caster can attack well outside HOSTILE_NEAR. Offer a decision once, then
    # allow deliberate repositioning even while the same attacker is still alive.
    rushing = trip.rushing(session)
    guard_route = (getattr(session, "goal", None) or {}).get("finish_targets") and not rushing
    known = set(attackers.outstanding(session)) if guard_route else set()
    watch = engagement.enabled(session) and not (getattr(session, "_walk_under_fire", False) or rushing)
    contacts = engagement.contacts(session.cur) if watch else set()
    if put := sheathe_if_peaceful(session):  # AI-348: walking among people, weapon away
        steps, frames = put["steps"], put["frames"]
    obs = session.cur
    climbed: list[list[float]] = []
    gates = _GateWalk(session, door)
    goal = door_approach(session, door) if door else None
    if goal is None:
        goal = pos
    if len(goal) != 3 or not all(isinstance(v, (float, int)) and math.isfinite(v) for v in goal):
        return {"outcome": "invalid_goal", "steps": 0, "frames": 0, "dist": None}
    start_cell = obs.get("cell_id")
    start_interior = P.is_interior(obs)
    hp0 = obs.get("hp")
    near0 = _hostiles(obs, HOSTILE_NEAR) | getattr(session, "_running_from", set())
    grid = nav_for(session, obs)
    hazards.prepare(session, obs, grid)
    levers.shut_off(session, goal)
    # AI-345: the edges a walk here fell off before stay out of every plan in this cell.
    falls = getattr(session, "fall_spots", None)
    turned: set[tuple] = set()  # waypoints she has come at from another side
    avoid: list[list[float]] = [list(q) for q in (falls or {}).get(start_cell, ())]
    wps: list[list[float]] = []
    seg_from: list[float] | None = None
    need_plan = True
    initial_length = None
    rejoined = False
    history: list[list[float]] = []
    bounce = _Bounce()
    previous = obs

    def done(outcome: str, **extra: Any) -> dict[str, Any]:
        trip.because(session, None)
        p = obs.get("pos")
        valid = (
            isinstance(p, (list, tuple))
            and len(p) >= 3
            and all(isinstance(v, (int, float)) and math.isfinite(v) for v in p[:3])
        )
        d = round(_dist_xy(p, goal)) if valid else None
        if outcome == "stuck" and (alert := _too_heavy(obs)):
            outcome, extra = "over_encumbered", {"hint": alert}
        if outcome == "timeout" and valid and initial_length and replans == 1 and wps:
            extra["route_progress"] = dict(start=initial_length, remaining=route_length(p, wps, goal))
        return {
            "outcome": outcome,
            "steps": steps,
            "frames": frames,
            "dist": d,
            "replans": replans,
            **({"rejoined": True} if rejoined else {}),
            **gates.summary(obs),
            **extra,
        }

    # Locked doors under the crosshair at any step of this walk, and where she stood (AI-288).
    locks_met: dict[str, list[float]] = {}
    while True:
        if carried := smashers.ride(session):
            steps, frames = steps + carried["steps"], frames + carried["frames"]
            obs = previous = session.cur
            hp0, need_plan = obs.get("hp"), True
            history.clear()
        gates.observe(obs)
        if (met := locked_target(obs)) and met != door and obs.get("pos"):
            locks_met[met] = list(obs["pos"])
        if steps and _entered_other_space(obs, start_cell, start_interior):
            return done("cell_changed")
        if why := interrupted(obs):
            return done(why)
        if int(obs.get("mode", 1)) != 1:
            return done("menu_opened")
        if steps and getattr(session, "new_game", False):
            if (hazard := danger.travel_hazard(previous, obs)) and not (
                    hazard == "fell" and _off_ledge(grid, previous, obs)):
                if hazard == "fell":
                    _remember_fall(session, start_cell, seg_from, previous.get("pos"))
                return done(hazard, **({"hint": FELL_HINT} if hazard == "fell" else {}))
            risk = hazards.approaching(session, previous, obs)
            if risk and not trip.past(session, obs, risk):
                return done("hazard_near", hazard=risk, **hazards.advice(session, risk))
        prior, previous = previous, obs
        p = obs.get("pos")
        if (
            not isinstance(p, (list, tuple))
            or len(p) != 3
            or not all(isinstance(v, (int, float)) and math.isfinite(v) for v in p)
        ):
            return done("invalid_sample")
        hp = obs.get("hp")
        if not rushing and isinstance(hp0, (int, float)) and isinstance(hp, (int, float)) and (
                hp < hp0 * (1 - HP_DROP_FRAC)):
            return done("hp_drop")
        if watch and (seen := engagement.first_contact(session, obs, contacts, prior)):
            return done("hostile_near", hostile=seen, hint=engagement.CONTACT_HINT)
        if watch and (guard := engagement.flare_target(session, obs, prior)):
            extra_steps, extra_frames = engagement.flare_pull(session, guard)
            steps += extra_steps
            frames += extra_frames
            obs = session.cur
            history.clear()
            continue
        if steps and (news := trip.heed(session, obs, route_length(p, wps, goal) if wps else None)):
            return done(**news)
        if steps and wps and trip.new_traps(session, obs, grid):
            need_plan = True
        if guard_route and (threats := set(attackers.outstanding(session)) - known):
            return done(
                "hostile_near", hostile=sorted(threats)[0],
                hint="An enemy just attacked. Fight it if it bars your way or keeps after you, then go on.",
            )
        new = _hostiles(obs, HOSTILE_NEAR) - near0
        if new and not rushing:
            return done("hostile_near", hostile=sorted(new)[0])
        if breath.ends(session, obs, left=route_length(p, wps, goal) if wps else None):
            return done("low_breath")
        d = _dist_xy(p, goal)
        if d <= within and abs(p[2] - goal[2]) <= TRAVEL_Z_TOL:
            return done("at_door" if door else "arrived", **({"door": door} if door else {}))
        if steps and escape_from is not None and (pause := _escape_pause(obs, escape_from, frames)):
            return done("escape_reassess", **pause)
        if max(frames, steps) >= max(MARKER_MAX_FRAMES, getattr(session, "walk_frames", None) or 0):
            return done("timeout")
        if watch and (pause := _travel_pause(session, obs)):
            since = obs.get("world_frame")
            obs = session.step(P.TurnFile(session.seq, pause[0], False), pause[1])
            trip.waited(session, since)
            steps += 1
            frames += max(1, int(obs.get("frames_run", 0)))
            history.clear()
            continue
        if need_plan:
            seg_from = list(p)
            aim = _under_goal(session, grid, obs, goal)
            steep = steep_route(session, obs, aim, avoid)
            if steep == []:
                target = {"ref": door, "pos": goal}
                if start_interior and (chain := floorroute.for_target(session, obs, target)):
                    return done("wrong_floor", **chain)
                return done("no_safe_route", hint=UNSAFE_DESCENT)
            if steep is not None:
                wps = steep[:-1]
                replans += 1
            elif grid is not None and _can_walk_path(obs):
                land = bool(grid.near(goal[0], goal[1], LAND_GOAL_NODE)) if hasattr(grid, "near") else False
                wps = (
                    detour(session, grid, obs, aim, avoid)
                    or _descent(session, grid, list(p), aim, avoid)
                    or _route(grid, list(p), aim, avoid, **({"off_factor": OFF_GRID_LAND} if land else {}))
                )
                wps = ground.round_cliffs(session, obs, wps, goal, avoid)
                if start_interior and _over_pit(grid, p, wps, aim):
                    return done("no_safe_route", hint=UNSAFE_DESCENT)
                replans += 1
                if wps and replans == 1:
                    initial_length = route_length(p, wps, goal)
            else:
                wps = []
            need_plan = False
            drop = p[2] - goal[2]
            if not wps and drop > BLIND_DROP_MAX and drop > BLIND_DROP_SLOPE * _dist_xy(p, goal):
                # DeepSeek v15be (`20261218_194408_28a5` t2) walked straight at a portal 2071 below
                # and 880 away with "no grid route confirmed", off an Oblivion walkway, and died.
                return done(
                    "no_safe_route", dz=round(-drop),
                    hint="The target is far below with no mapped path: walking straight at it means a "
                         "fatal fall. Follow the walkway or ramp you came by, or pick another target.",
                )
        if carried := lifts.ride(session, wps):
            steps, frames = steps + carried["steps"], frames + carried["frames"]
            if carried["outcome"] == lifts.AWAY:
                return done(lifts.AWAY, lift=carried["lift"], hint=carried["hint"])
            obs = previous = session.cur
            wps, seg_from = wps[carried["points"]:], list(obs["pos"])
            history.clear()
            continue
        while wps and waypoint_passed(
                p, wps, interior=bool(start_interior), rejoined=rejoined,
                detouring=bool(turned) or footing.exact(session, wps)):
            seg_from = wps.pop(0)
            rung = _fresh_ladder(rung, p, climbed)
        if way := footing.ahead(session, obs, wps):
            wps[:0], seg_from = way, list(p)
        if not wps:
            rung = _fresh_ladder(rung, p, climbed, LADDER_RESET_OPEN)
        if d <= ARRIVE_DIST and abs(p[2] - goal[2]) > TRAVEL_Z_TOL and not wps:
            chain = floorroute.for_target(session, obs, {"ref": door, "pos": goal})
            return done("wrong_floor", **(chain or {}))
        aim = edge_aim(list(p), seg_from, wps[0]) if wps and seg_from is not None else goal
        if navguide.crosses_shaft(obs, list(p), aim):
            # sig_c84 log turn 9452: on a bare ledge under the upper ring, with no route off it, this walked
            # straight at a door across the open shaft and fell 5000 units with every attacker dead.
            return done("no_safe_route", hint=ACROSS_SHAFT)
        aim = gates.steer(list(p), aim, steps, history)
        b = P.bearing_deg(list(p), P.yaw_deg_of(obs) or 0.0, aim)
        if within < ARRIVE_DIST and not wps and d <= CLOSE and not swimming(obs):
            close += 1
            if close > CLOSE_TRIES:
                return done("stuck")
            tf = close_step(session.seq, b, d, pace)
            obs = session.step(tf, "walk")
            walked = tf.frames - 3 - (len(tf.lines) - 2)  # the rest is the turn and the letting go
            if (moved := _dist_xy(p, obs.get("pos") or p)) > 4:
                pace = max(1.0, min(8.0, moved / max(1, walked)))
            steps += 1
            frames += int(obs.get("frames_run", 0))
            history.clear()
            continue
        if again := bounce.seen(steps, list(p), b):
            if again > 2 or not wps:
                return done("stuck")
            seg_from = wps.pop(0)  # near enough: go on to the next one
            history.clear()
            continue
        if abs(b) <= WALK_MAX_BEARING:
            history.append(list(p))
        else:
            history.clear()
        sit_v1 = P.situational(session)
        wall_grind = sit_v1 and len(history) >= 3 and _dist_xy(history[-3], p) < 32.0
        blocked = wall_grind or (
            len(history) > STUCK_STEPS and _dist_xy(history[-STUCK_STEPS - 1], p) < STUCK_MIN_PROGRESS)
        if (blocked or abs(b) <= WALK_MAX_BEARING and gates.in_front(obs, aim)) and (
                after := gates.attempt(obs, aim, steps, blocked=blocked)) is not None:
            obs = after
            steps += 1 + gates.waited[0]
            frames += int(obs.get("frames_run", 0)) + gates.waited[1]
            history.clear()
            rung = 0
            if gates.events[-1]["outcome"] == "refused":
                return done("gate_refused", blocked_by=gates.events[-1]["ref"])
            continue
        if blocked and levers.stops(session):
            return done("stuck")
        if (blocked or wps and not start_interior and footing.off(session, obs, wps[0])
                or footing.astray(session, grid, obs, wps, goal)) and (
                way := footing.past(session, grid, wps, goal, door, blocked=bool(blocked))) is not None:
            obs = session.cur
            steps, frames = steps + way["steps"], frames + way["frames"]
            history.clear()
            if way["outcome"] == "past":
                rung, need_plan = 0, True
            if way["outcome"] == "past" or way.get("over"):
                continue
        if blocked:
            trip.another_way(session)
            bar = _barred(session, grid, obs, avoid, wps, seg_from, goal) if grid is not None else ""
            trip.because(session, _going_round(bar), door)
            if bar == "round":
                need_plan = True
                history.clear()
                continue
            if start_interior and wps and (
                    around := _another_side(grid, list(p), wps, goal, avoid, turned)):
                wps, seg_from = around, list(p)
                replans += 1
                history.clear()
                continue
            if not rejoined and (escape := _rejoin(session, grid, obs, aim, goal)):
                wps, seg_from = escape, list(p)
                rejoined = True
                replans += 1
                history.clear()
                continue
            if rung >= len(UNSTUCK) and (hop := climb.up(session)) is not None:
                obs = session.cur
                steps += hop["steps"]
                frames += hop["frames"]
                history.clear()
                if hop["outcome"] == "climbed":
                    trip.because(session, "jumped up onto the walkway above her", door)
                    rung, need_plan = 0, True
                    continue
            if rung >= len(UNSTUCK) and (way := aside.past(session, aim)) is not None:
                obs = session.cur
                steps += way["steps"]
                frames += way["frames"]
                history.clear()
                if way["outcome"] == "past":
                    trip.because(session, "went aside, past the corner she was in", door)
                    rung, need_plan = 0, True
                    continue
            if rung >= len(UNSTUCK):
                if block := locked_target(obs) or _lock_met(locks_met, p):
                    return done("locked_door", blocked_by=block, hint=LOCKED_ROUTE_HINT)  # AI-288
                return done("stuck")
            if bar == "through":
                pass
            elif wps:
                _avoid_waypoint(grid, avoid, wps, goal)
            elif seg_from is not None:
                avoid.append(list(seg_from))
            need_plan = True
            history.clear()
            rung += 1
            climbed[-1:] = [list(p)]
            trip.because(session, "stuck: jumps and steps aside, then plans the way again", door)
            tf = unstuck_step(session.seq, rung - 1)
            kind = f"unstuck{rung}"
        elif hold := swings.pause(session, obs, [aim, *wps]):
            obs, spent = _before_the_blade(session, hold, door)
            steps, frames = steps + 1, frames + spent
            history.clear()
            continue
        elif wps and climb.step_ahead(session, obs, wps[0]) and (hop := climb.onto(session, wps[0])):
            trip.because(session, "jumped up a step in the path", door)
            obs = session.cur
            steps, frames = steps + hop["steps"], frames + hop["frames"]
            history.clear()
            continue
        else:
            tf = leaps.along(session, obs, walk_step(session.seq, b, swim_pitch(obs, aim, _dist_xy(p, aim))),
                             [aim, *wps])
            kind = "walk"
        obs = session.step(tf, kind)
        if kind != "walk":
            climbed.append(list(obs.get("pos") or climbed[-1]))
        steps += 1
        frames += int(obs.get("frames_run", 0))


NO_AIR = ("There is a ceiling above you and no air under it. Do not surface here again. Leave at once: go_to "
          "way_out, or back the way you came.")


def _nearest_way_out(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    doors = [r for r in P.nearby_raw(obs) if r["type"] == "DOOR" and is_load_door(session, r["ref"])]
    if not doors:
        return None
    door = min(doors, key=lambda r: r["dist"])
    return {"ref": door["ref"], "name": session.name_of(door["ref"], door["base"]) or "door",
            "dist": round(door["dist"])}


def _to_depth(session: Any, z: float) -> tuple[dict[str, Any], int, int]:
    """Under water she can be right over a door, or right under it, and out of its reach. courage_lab_1 came
    down a shaft to 216 above one and looked for it in vain (AI-494). Straight down or up, as far as she
    gets."""
    obs, steps, frames = session.cur, 0, 0
    while steps < DEPTH_STEPS and _submerged(obs) and obs.get("mode") == 1:
        dz = z - obs["pos"][2]
        if abs(dz) <= TRAVEL_Z_TOL / 2:
            break
        want = math.copysign(STRAIGHT_DOWN, -dz)
        obs = session.step(walk_step(session.seq, 0.0, want - (P.pitch_deg_of(obs) or 0.0)), "walk")
        steps += 1
        frames += int(obs.get("frames_run", 0))
        if steps > 1 and abs(z - obs["pos"][2]) > abs(dz) - STUCK_MIN_PROGRESS:
            break  # not after the first one, which turns the view
    return obs, steps, frames


def _swim_up_to(session: Any, ref: str) -> tuple[dict[str, Any], int, int]:
    """Under water: on toward it until it is as near to her eyes as an arm is long.

    A walk counts from her feet, and the game from her eyes, 120 above them. rt_shara_26 came down the shaft
    of the Test of Courage in 26 seconds, with ten seconds of air left, and stopped 112 from the hatch: 220
    from her eyes. She turned her view about over it, 40 times, until she drowned (AI-637)."""
    obs, steps, frames, near, still = session.cur, 0, 0, math.inf, 0
    while steps < DEPTH_STEPS and _submerged(obs) and obs.get("mode") == 1 and _target_ref(obs) != ref:
        ent = _find(obs, ref)
        if ent is None:
            break
        spot, eye = drawn_at(ent) or ent["pos"], eye_z(obs)
        flat = _dist_xy(obs["pos"], spot)
        gap = math.hypot(flat, eye - spot[2])
        still = still + 1 if gap > near - STUCK_MIN_PROGRESS else 0
        if gap <= AFLOAT_REACH or still >= AFLOAT_STILL:
            break
        near = min(near, gap)
        pitch = math.degrees(math.atan2(eye - spot[2], max(flat, 1.0)))
        pitch = max(-STRAIGHT_DOWN, min(STRAIGHT_DOWN, pitch))
        bearing = P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, spot) if flat > 1.0 else 0.0
        obs = session.step(walk_step(session.seq, bearing, pitch - (P.pitch_deg_of(obs) or 0.0)), "walk")
        steps += 1
        frames += int(obs.get("frames_run", 0))
    return obs, steps, frames


def surface(session: Any) -> dict[str, Any]:
    """Swim up, then undo the climb angle so swimming backward won't undo the ascent."""
    obs = session.cur
    frames = steps = 0
    fwd = P.KEY_DIK["forward"]
    jump = P.KEY_DIK["jump"]
    top, held = (obs.get("pos") or [0, 0, -math.inf])[2], 0
    breath.ends(session, obs)  # what she has against it is used now (AI-493)
    while True:
        if obs.get("mode") != 1 or _body(obs).get("underwater") not in (0, 1):
            return {"outcome": "interrupted", "steps": steps, "frames": frames}
        if not _submerged(obs):
            if not steps:
                return {"outcome": "not_underwater", "steps": 0, "frames": 0}
            pitch = P.pitch_deg_of(obs)
            if pitch is not None and abs(pitch) >= 3:
                turn = P.compile_action(
                    {"type": "look", "yaw_deg": 0, "pitch_deg": -pitch, "stop_on_target": False}, session.seq
                )
                obs = session.step(turn, "surface")
                steps += 1
                frames += int(obs.get("frames_run", 0))
            clear = obs.get("mode") == 1 and _body(obs).get("underwater") == 0 and not _submerged(obs)
            return {"outcome": "surfaced" if clear else "interrupted", "steps": steps, "frames": frames}
        height = (obs.get("pos") or [0, 0, math.inf])[2]
        held = 0 if not steps or height > top + RISE else held + 1
        top = max(top, height)
        if held >= CEILING_STEPS:  # eight seconds of air went into this, twice, and she had nine
            session.__dict__.setdefault("_air_tries", {})["roof"] = 1
            return {"outcome": "ceiling", "steps": steps, "frames": frames, "hint": NO_AIR,
                    **({"way_out": way} if (way := _nearest_way_out(session, obs)) else {})}
        if frames >= SURFACE_MAX_FRAMES:
            return {"outcome": "timeout", "steps": steps, "frames": frames}
        cur = P.pitch_deg_of(obs) or 0.0
        dx, dy = P.look_counts(0.0, max(-60.0, -60.0 - cur))
        lines, n = _mouse_lines(dx, dy)
        f = max(STEP_FRAMES * 2, n + 1)
        lines += [f"0 key_down 0x{fwd:02X}", f"{f - 1} key_up 0x{fwd:02X}"]
        lines += [f"0 key_down 0x{jump:02X}", f"{f - 1} key_up 0x{jump:02X}"]
        obs = session.step(
            P.TurnFile(seq=session.seq, frames=f, stop_on_target=False, lines=sorted(lines, key=_frame_of)),
            "surface",
        )
        steps += 1
        frames += int(obs.get("frames_run", 0))


def _dist_xy(a: list[float], b: list[float]) -> float:
    return math.dist(a[:2], b[:2])


def _frame_of(line: str) -> int:
    return int(line.split()[0])


def chase_gap(obs, ent):
    """An indoor enemy above or below melee reach needs a route, not a straight chase."""
    if not ent or not P.is_interior(obs) or swims(obs) or _target_ref(obs) == ent["ref"]:
        return None
    dz = ent["pos"][2] - obs["pos"][2]
    return round(dz) if abs(dz) > PICK_DIST else None


def _touch_bystander(obs: dict, ref: str) -> bool:
    """The actor picked at cast start can move before the spell takes effect."""
    yaw = P.yaw_deg_of(obs)
    if yaw is None:
        return True
    for other in P.nearby_raw(obs):
        if (
            other["ref"] == ref or other["type"] not in ("NPC_", "CREA")
            or other["dead"] == 1 or other["hostile"] == 1
            or other["dist"] > PICK_DIST + ATTACK_CLOSE
            or abs(other["pos"][2] - obs["pos"][2]) > EYE_HEIGHT
        ):
            continue
        bearing = math.radians(P.bearing_deg(obs["pos"], yaw, other["pos"]))
        # Leave one close step of clearance beside and beyond the pick.
        if math.cos(bearing) > 0 and abs(math.sin(bearing)) * other["dist"] <= ATTACK_CLOSE:
            return True
    return False


def _measured_hp(value: Any) -> float | None:
    return float(value) if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def _live_opponent_hp(actor: dict[str, Any] | None) -> float | None:
    if actor and actor.get("dead") == 0 and actor.get("hostile") == 1:
        return _measured_hp(actor.get("hp"))
    return None


NEARLY_DEAD = 0.25  # a foe at or below this health share is finished, not fled from
# ...but only while the player keeps this share of max health. Haiku v17bb (`20261219_000153_6723`
# t1716-t1728) fought a bear cub at 22-30% from 34 HP down to 14 on that rule and then died.
FINISH_HP_FLOOR = 0.25


def can_finish(obs: dict[str, Any]) -> bool:
    hp, cap = obs.get("hp"), (obs.get("possessions") or {}).get("max_hp")
    return (
        isinstance(hp, (int, float)) and isinstance(cap, (int, float)) and cap > 0
        and hp >= cap * FINISH_HP_FLOOR
    )


def _nearly_dead(ent: dict[str, Any] | None) -> bool:
    hp, base = (ent or {}).get("hp"), (ent or {}).get("hp_base")
    return (
        isinstance(hp, (int, float)) and isinstance(base, (int, float)) and base > 0
        and (ent or {}).get("dead") == 0 and 0 < hp <= base * NEARLY_DEAD
    )


def attack(
    session: Any,
    ref: str,
    spell: dict | None = None,
    *,
    guarded: bool = False,
    backpedal: bool = False,
    tactical: bool = False,
) -> dict[str, Any]:
    """Ready the weapon (or fists), face the ref (yaw and pitch), close in and swing until it is dead.
    A foe at NEARLY_DEAD health or less is fought on past the hp_low stop.
    `backpedal` (implies `guarded`) steps back during each swing and lets a closing foe come into the
    blade with the shield up, the way a person fights a fast biter, instead of walking into its lunge.
    `tactical` (implies `backpedal` & `guarded`, used by `situation-v1`) adds fatigue-aware pacing,
    block-with-footwork, and anti-pin lateral circle-strafing to defeat superior/scaled foes.
    Ends `killed`, `lost`, `hp_low` (half lost or crossed half health), `low_breath`, `timeout`,
    `stuck` (blocked closing in, after the detours), `menu_opened`, `cell_changed`, or
    `exchange_reversed` (the opponent recovered the ground lost while the player took damage)."""
    backpedal = backpedal or tactical
    guarded = guarded or backpedal
    obs = session.cur
    start_cell = obs.get("cell_id")
    start_interior = P.is_interior(obs)
    hp0 = obs.get("hp")
    prev_d = None  # foe distance on the last step, to tell a closing foe
    waited = 0  # backpedal: steps spent waiting behind the shield in a row
    strafe_sign = 1  # tactical: +1 right, -1 left; flips when backpedal hits an obstacle
    pinned_steps = 0  # tactical: consecutive low-displacement backpedal steps
    receding_steps = 0  # tactical: consecutive steps where foe opened distance (drop approach shield to Run)
    touch_misses = 0  # tactical: consecutive missed/ignored touch casts before falling back to melee
    ranged_refs: set[str] = getattr(session, "_ranged_refs", None) or set()
    ranged_foe = bool(tactical and ref in ranged_refs)  # remember ranged casters across attack() calls
    recoil_window = 0  # tactical: safe counter-strikes earned after blocking an enemy blow
    block_slices = 0  # tactical: consecutive short reactive block slices without being struck
    last_swing_hit = False  # tactical: whether our previous swing actually reduced foe HP
    prev_foe_hp: float | None = None
    player_start = _measured_hp(hp0) if guarded else None
    opponent_start = _live_opponent_hp(_find(obs, ref)) if guarded else None
    opponent_low = opponent_start
    opponent_recovered = 0.0
    hurt_at = 0  # when the foe last lost health
    frames = steps = swings = guards = 0
    half_health = 0.0
    if getattr(session, "new_game", False):
        from vibqa.play.care import target_hp

        if (gap := chase_gap(obs, _find(obs, ref))) and not (tactical and abs(gap) <= 240):
            return dict(outcome="wrong_floor", dz=gap, steps=0, frames=0, swings=0)
        half_health = target_hp(obs, getattr(session, "peak_hp", 0)) * (0.35 if tactical else 0.5)
    casts = []
    touch_skipped = False
    last_cast = None
    prior = obs
    if _body(obs).get("weapon_out") != 1:
        dik = P.KEY_DIK["ready"]
        obs = session.step(
            P.TurnFile(
                seq=session.seq,
                frames=45,
                stop_on_target=False,
                lines=[f"0 key_down 0x{dik:02X}", f"3 key_up 0x{dik:02X}"],
            ),
            "ready",
        )
        steps += 1
        frames += int(obs.get("frames_run", 0))

    def done(outcome: str) -> dict[str, Any]:
        out: dict[str, Any] = {"outcome": outcome, "steps": steps, "frames": frames, "swings": swings}
        ent = _find(obs, ref)
        if guarded:
            out["block_attempts"] = guards
            if outcome not in ("cell_changed", "menu_opened", "invalid_sample") and obs.get("mode") == 1:
                health = {}
                player_end = _measured_hp(obs.get("hp"))
                if player_start is not None and player_end is not None:
                    health["player_hp"] = [round(player_start, 2), round(player_end, 2)]
                opponent_end = _live_opponent_hp(ent)
                if opponent_start is not None and opponent_end is not None:
                    health["opponent_hp"] = [round(opponent_start, 2), round(opponent_end, 2)]
                if opponent_recovered >= 0.1:
                    health["opponent_recovered_hp"] = round(opponent_recovered, 2)
                if health:
                    out["exchange"] = health
        if casts:
            out["casts"] = casts
        if touch_skipped:
            out["touch_skipped"] = "bystander nearby"
        if ent is not None:
            out["dist"] = round(ent["dist"])
        return out

    hist: list[list[float]] = []  # positions over the last close-in steps
    rung = 0
    # Swings that cannot land: in reach by distance, but a rock between (X3_walk_full1 swung 90 turns at
    # static 00119F43 in front of a fish stranded on the shore, its health never moving).
    swing_hist: list[tuple[list[float], Any]] = []
    while True:
        if steps and _entered_other_space(obs, start_cell, start_interior):
            return done("cell_changed")
        if steps and (why := interrupted(obs)):
            return done(why)
        ent = _find(obs, ref)
        if ent is None:
            return done("lost")
        if ent.get("dead"):
            return done("killed")
        if guarded and (ent.get("hostile") != 1 or ent.get("dead") != 0):
            return done("unconfirmed_hostile")
        opponent_hp = _live_opponent_hp(ent) if guarded else None
        if opponent_hp is not None and opponent_low is not None:
            opponent_recovered = max(opponent_recovered, opponent_hp - opponent_low)
            if opponent_hp <= opponent_low - 0.5:
                hurt_at = frames
            opponent_low = min(opponent_low, opponent_hp)
        else:
            opponent_low = opponent_hp
        hp = obs.get("hp")
        # Let the driver use emergency supplies even when the fight started
        # injured. A deliberate second attack below half is still allowed.
        if isinstance(hp0, (int, float)) and isinstance(hp, (int, float)):
            # Haiku v17ba (`20261218_234505_594b` t688-t709): two attacks on an Imp stopped at hp_low
            # with the Imp at 46% and then 11%. Haiku then ran, and the Imp killed it at range.
            # A foe this close to death is finished, not left.
            if (hp < hp0 * 0.5 or hp <= half_health < hp0) and not (_nearly_dead(ent) and can_finish(obs)):
                return done("hp_low")
        if getattr(session, "new_game", False) and (hit := hazards.newly_picked(session, prior, obs)):
            return dict(done("hazard_near"), hazard=hit)
        if getattr(session, "new_game", False) and (gap := chase_gap(obs, ent)):
            if not (tactical and abs(gap) <= 240):
                return dict(done("wrong_floor"), dz=gap)
        # Blocked while closing in (a rock between the player and a fish in the shallows): go round it
        # the way go_to {marker} does, then close in again.
        futile = (
            len(swing_hist) >= FUTILE_SWINGS
            and swing_hist[-FUTILE_SWINGS][1] == ent.get("hp")
            and _dist_xy(swing_hist[-FUTILE_SWINGS][0], obs["pos"]) < 2 * STUCK_MIN_PROGRESS
        )
        tactical_wall_hit = (
            tactical
            and len(hist) >= 3
            and _dist_xy(hist[-3], obs["pos"]) < 35.0
            and ent["dist"] > ATTACK_REACH
        )
        if futile or tactical_wall_hit or (
            len(hist) > STUCK_STEPS + 2
            and _dist_xy(hist[-STUCK_STEPS - 3], obs["pos"]) < 2 * STUCK_MIN_PROGRESS
            and ent["dist"] > ATTACK_REACH
        ):
            swing_hist.clear()
            if rung >= len(DETOURS):
                return done("stuck")
            if rung >= 1 and start_interior and getattr(session, "new_game", False) and not futile:
                # AI-325: indoors a sidestep cannot get round a wall. Haiku 0d7d (t62-t63) pushed at a
                # Fort Urasek wall for 10 s twice while a goblin walked off on the other side.
                return dict(done("no_path"), hint=NO_PATH_HINT.format(ref=ref))
            yaw0 = P.yaw_deg_of(obs) or 0.0
            b0 = P.bearing_deg(obs["pos"], yaw0, ent["pos"])
            ang, n_f = DETOURS[rung]
            sign = 1.0 if rung % 2 == 0 else -1.0
            rung += 1
            hist.clear()
            prior = obs
            obs, f_, k_ = _walk_heading(session, yaw0 + b0 + sign * ang, n_f)
            frames += f_
            steps += k_
            continue
        if companions.turned(session, obs):
            return done("friend_hit")
        if breath.ends(session, obs, LOW_BREATH_PCT - 10):
            return done("low_breath")
        max_frames = getattr(session, "_attack_max_frames", None) or ATTACK_MAX_FRAMES
        # A fight that goes well is not cut short. All 16 guarded fights of nat_01 and life_01 that ran out
        # of time had hurt the foe, and 15 went on with the same attack.
        going_well = isinstance(hp, (int, float)) and 0 < half_health < hp
        if frames - (hurt_at if going_well else 0) >= max_frames:
            return done("timeout")
        player_hp = _measured_hp(hp) if guarded else None
        if (
            player_start is not None and player_hp is not None and player_start - player_hp >= 1
            and opponent_start is not None and opponent_hp is not None and opponent_hp >= opponent_start
            and opponent_recovered >= max(1.0, opponent_start * 0.1)
        ):
            return done("exchange_reversed")
        yaw = P.yaw_deg_of(obs) or 0.0
        b = P.bearing_deg(obs["pos"], yaw, ent["pos"])
        d = ent["dist"]
        eye = (
            float(obs["pos"][2]) + EYE_HEIGHT
        )  # swimming too: the reference sits at the feet, head above water
        aim_z = float(ent["pos"][2]) + bodies.middle(
            session, ent, MELEE_AIM_RISE.get(ent.get("type"), MELEE_AIM_RISE_CREATURE))
        want_p = math.degrees(math.atan2(eye - aim_z, max(d, 1.0)))
        feet_dz = abs(float(obs["pos"][2]) - float(ent["pos"][2]))
        if swims(obs):
            d3 = math.hypot(d, eye - aim_z)  # a fish: from the eyes, which sit at the water's surface
        else:
            # AI-319: reach is body to body. Measuring from the eyes to a point near a wolf's feet
            # put a wolf pressed against Haiku 0b3f (108 units apart) beyond the 140-unit reach:
            # 3 swings in 3 fights, 0 damage, and the view pitched 40 degrees into the floor.
            d3 = math.hypot(d, max(0.0, feet_dz - MELEE_BODY_OVERLAP))
            if feet_dz < MELEE_BODY_OVERLAP:
                want_p = min(want_p, MELEE_MAX_DOWN)
        if d > 2 * ATTACK_REACH and not swims(obs):
            want_p = 0.0
        dp = max(-ATTACK_MAX_PITCH, min(ATTACK_MAX_PITCH, want_p)) - (P.pitch_deg_of(obs) or 0.0)
        dx, dy = P.look_counts(b, max(-40.0, min(40.0, dp)))
        lines, n = _mouse_lines(dx, dy)
        fwd = P.KEY_DIK["forward"]
        # AI-334: the game's own pick is proof of aim. Haiku 6c7a's Timber Wolf stood on a rock right
        # over it (5-30 units across, 70-150 up) under the crosshair; the bearing swung from step to
        # step, so six steps went on turning while the wolf bit.
        lined_up = (abs(b) < 25 and abs(dp) < 25) or (
            _target_ref(obs) == ref and d < ATTACK_CLOSE and getattr(session, "new_game", False)
        )
        unknown_pace = prev_d is None  # first look: assume it may be charging
        closing = prev_d is not None and d < prev_d - BACKPEDAL_CLOSING
        receding_steps = receding_steps + 1 if (prev_d is not None and d > prev_d + 4.0) else 0
        prev_d = d
        # Tactical: if VIBQA_OBS_EXT=1 reports live MP >= 20 on a CREA (Scamp, Imp, etc.),
        # immediately classify as a ranged caster so we sprint-strafe rush instead of backpedaling.
        if tactical and not ranged_foe and ent.get("type") == "CREA":
            for raw_n in obs.get("nearby") or ():
                if isinstance(raw_n, dict) and P.fmt_id(P.parse_hex_id(raw_n.get("ref"))) == ref:
                    if isinstance(raw_n.get("mp"), (int, float)) and float(raw_n["mp"]) >= 20.0:
                        ranged_foe = True
                    break
        # Tactical multi-enemy anti-surround: detect nearest secondary hostile and steer strafe_sign
        # away from its flank so the primary target stays between us and the second foe (body-blocking).
        has_flanker = False
        if tactical:
            nearest_other: tuple[float, float] | None = None
            for other in P.nearby_raw(obs):
                if (
                    other.get("ref") != ref
                    and other.get("hostile") == 1
                    and other.get("dead") == 0
                    and other.get("pos")
                ):
                    od = float(other.get("dist") or 9999.0)
                    if od < 550.0 and (nearest_other is None or od < nearest_other[0]):
                        ob = P.bearing_deg(obs["pos"], yaw, other["pos"])
                        nearest_other = (od, ob)
            if nearest_other is not None:
                has_flanker = True
                strafe_sign = -1 if nearest_other[1] >= 0.0 else 1
        # On slopes the distance from our eyes to a point near an actor's
        # feet can overstate the gap. Preserve a verified close pick for touch.
        weak_tactical_spell = bool(
            tactical
            and spell
            and (
                float(spell.get("damage") or spell.get("magnitude") or 15.0) < 10.0
                or "absorb health" in str(spell.get("name") or "").lower()
            )
        )
        can_cast = (
            spell and not weak_tactical_spell
            and lined_up and ent["hostile"] and ent["dead"] == 0
            and _target_ref(obs) == ref
            and (d3 <= (92.0 if tactical else ATTACK_REACH) or math.dist(obs["pos"], ent["pos"]) <= PICK_DIST)
            and (obs.get("possessions") or {}).get("selected_spell") == spell["id"]
            and (obs.get("mp") or 0) >= spell["cost"] + (
                max(25.0, float(spell.get("reserve", 0.0)))
                if tactical
                else spell.get("reserve", 0.0)
            )
            and not swims(obs)
            # Tactical weapon-first: use Destruction touch at most once as a close-range opener
            # (d3 <= 92u, swings == 0, guards == 0) so we never whiff at 125u or eat unblocked
            # blows during touch_recover, and keep MP reserved for healing.
            and (not tactical or (swings == 0 and guards == 0 and not casts))
        )
        if can_cast and _touch_bystander(obs, ref):
            can_cast = False
            touch_skipped = True
        if can_cast:
            hist.clear()
            now_frame = obs.get("world_frame")
            elapsed = now_frame - last_cast if last_cast is not None and type(now_frame) is int else None
            if elapsed is not None and 0 <= elapsed < TOUCH_INTERVAL:
                # One bounded rest only if another cast is possible. The next
                # iteration checks injury, menus, target, spell and MP again.
                kind, lines, f = "touch_recover", [], min(P.SHIM_FPS, TOUCH_INTERVAL - elapsed)
                if guarded and f > 2:  # shield up while the next cast recovers
                    lines = ["0 mouse_button 1 down", f"{f - 1} mouse_button 1 up"]
                    if tactical:
                        mv_key = (
                            "right" if strafe_sign > 0 else "left"
                        ) if (pinned_steps or ent.get("type") == "NPC_") else "back"
                        mv = P.KEY_DIK[mv_key]
                        lines += [f"0 key_down 0x{mv:02X}", f"{f - 1} key_up 0x{mv:02X}"]
                    guards += 1
                last_cast = None
            else:
                key = P.KEY_DIK["cast"]
                if tactical:
                    # Fire cast immediately on frame 0 so fast chargers don't lunge first;
                    # backstep at frame 22 against melee beasts, but stay close vs NPC_/ranged.
                    lines = [f"0 key_down 0x{key:02X}", f"3 key_up 0x{key:02X}"]
                    if not ranged_foe and ent.get("type") != "NPC_" and d3 < ATTACK_REACH * 0.90:
                        back = P.KEY_DIK["back"]
                        lines += [f"22 key_down 0x{back:02X}", f"{P.SHIM_FPS - 1} key_up 0x{back:02X}"]
                else:
                    lines = [f"0 key_down 0x{key:02X}", f"3 key_up 0x{key:02X}"]
                kind, f = "touch_cast", P.SHIM_FPS
                last_cast = now_frame if type(now_frame) is int else None
        elif (
            tactical
            and not swims(obs)
            and isinstance(obs.get("fatigue"), (int, float))
            and float(obs["fatigue"]) < 35.0
            and not _nearly_dead(ent)
            and d3 <= ATTACK_REACH * 1.25
        ):
            # Fatigue-aware counter-guard: low fatigue cuts weapon damage up to 50% in Oblivion.
            # Hold shield while kiting/strafing for 0.6s to recover fatigue and absorb lunges.
            hist.clear()
            guards += 1
            f = n + 36
            lines.extend([f"{n} mouse_button 1 down", f"{f - 2} mouse_button 1 up"])
            mv = P.KEY_DIK["right" if strafe_sign > 0 else "left"] if pinned_steps else P.KEY_DIK["back"]
            lines += [f"0 key_down 0x{mv:02X}", f"{f - 1} key_up 0x{mv:02X}"]
            kind = "block_recover"
        elif (
            guarded
            and lined_up
            and d3 <= ATTACK_REACH
            and _target_ref(obs) == ref
            and not swims(obs)
            and (
                (
                    # Tactical reactive "Block-Until-Struck -> Recoil Counter":
                    # Poll shield in short 20f slices (max 2 = 40f) while strafing in range.
                    # As soon as shield impact is detected, recoil_window opens for immediate counter-attack.
                    # If 2 slices pass with no strike, break stalemate with a Forward Power Attack.
                    tactical
                    and not ranged_foe
                    and recoil_window <= 0
                    and block_slices < 2
                    and not (
                        isinstance(ent.get("hp"), (int, float))
                        and float(ent["hp"]) <= 10.0
                        and d3 <= 105.0
                        and last_swing_hit
                    )
                )
                or (
                    not tactical
                    and guards <= swings
                )
            )
        ):
            # Alternate a short right-button hold with a normal attack. A delivered
            # input alone is no proof that a blow landed or the Block skill advanced.
            hist.clear()
            guards += 1
            if tactical:
                block_slices += 1
                f = max(24, n + 20)  # 0.40s reactive block slice, raised immediately at frame 0!
                lines.extend(["0 mouse_button 1 down", f"{f - 1} mouse_button 1 up"])
            else:
                f = n + P.SHIM_FPS * 3 // 4
                lines.extend([f"{n} mouse_button 1 down", f"{f - 2} mouse_button 1 up"])
            if tactical:
                # Strafe laterally inside ATTACK_REACH (never backpedal out of reach!) so the
                # enemy hits our shield at 80-115u and our recoil counter connects immediately.
                strafe = P.KEY_DIK["right" if strafe_sign > 0 else "left"]
                lines += [f"0 key_down 0x{strafe:02X}", f"{f - 1} key_up 0x{strafe:02X}"]
                if d3 < 65.0 and pinned_steps == 0:
                    back = P.KEY_DIK["back"]
                    lines += [f"0 key_down 0x{back:02X}", f"{f - 1} key_up 0x{back:02X}"]
            kind = "block"
        elif d3 > ATTACK_REACH or not lined_up:
            f = max(STEP_FRAMES, n + 1)
            # Guarded: keep the shield up while a hostile is about to close. Haiku v17p took four
            # boar hits of 18 HP in the approach steps between its few explicit blocks.
            # In tactical mode, keep shield DOWN outside 155u so we sprint cleanly into range
            # (preventing infinite walking ping-pong against kiting Dremora/Scamps), raising it
            # only inside 155u against melee chargers.
            shielded = (
                guarded
                and ent.get("hostile") == 1
                and ent.get("dead") == 0
                and d3 <= (155.0 if tactical else GUARD_APPROACH)
                and not swims(obs)
                and not (tactical and ranged_foe)
                and (
                    closing
                    or unknown_pace
                    or d3 <= (148.0 if (tactical and receding_steps < 1) else GUARD_RUN_IN)
                )
            )
            if shielded:
                lines.extend(["0 mouse_button 1 down", f"{f - 1} mouse_button 1 up"])
            if (
                backpedal
                and shielded
                and closing
                and not ranged_foe
                and (not tactical or d3 <= 150.0)
                and waited < (2 if tactical else BACKPEDAL_MAX_WAIT)
            ):
                hist.clear()  # it is coming: wait for it behind the shield, do not walk into the lunge
                waited += 1
            elif abs(b) <= WALK_MAX_BEARING and d3 > ATTACK_CLOSE:
                waited = 0
                lines += [f"0 key_down 0x{fwd:02X}", f"{f - 1} key_up 0x{fwd:02X}"]
                if tactical and ranged_foe and d3 > 155.0:
                    # Zig-zag diagonal strafe while rushing a caster/archer to evade projectiles
                    strafe = P.KEY_DIK["right" if (steps % 4) < 2 else "left"]
                    lines += [f"0 key_down 0x{strafe:02X}", f"{f - 1} key_up 0x{strafe:02X}"]
                # Match overland travel speed while pursuing a retreating opponent.
                # Release Run before fine positioning, guarding or swinging.
                if (
                    HOLD_RUN and not shielded and getattr(session, "new_game", False) and d > ATTACK_REACH
                    and ent.get("hostile") == 1 and ent.get("dead") == 0
                    and not swims(obs) and _body(obs).get("sneaking") == 0
                ):
                    run = P.KEY_DIK["run"]
                    lines += [f"0 key_down 0x{run:02X}", f"{f - 1} key_up 0x{run:02X}"]
                hist.append(list(obs["pos"]))  # only steps that push forward count towards "blocked"
            else:
                hist.clear()
            kind = "close_in"
        elif side := companions.in_the_way(session, obs, ref):
            hist.clear()  # a friend is where the blow would go: round to a clear line, behind the shield
            f, key = n + 12, P.KEY_DIK["right" if side > 0 else "left"]
            lines += ["0 mouse_button 1 down", f"{f - 1} mouse_button 1 up",
                      f"0 key_down 0x{key:02X}", f"{f - 1} key_up 0x{key:02X}"]
            kind = "friend_near"
        else:
            hist.clear()
            swing_hist.append((list(obs["pos"]), ent.get("hp")))
            # AI-324: guarded raises the shield next, and a block cancels a swing still under way.
            # DeepSeek 192d's blows landed 30+ frames after the press; each swing followed by a block
            # did no damage to a Boar while it took 38 HP.
            cur_fat = float(obs["fatigue"]) if isinstance(obs.get("fatigue"), (int, float)) else 0.0
            # Tactical: punish recoil stun or stalemate with a 2x Power Attack (22f LMB hold)
            # whenever fatigue >= 75; use fast 30f counter-swings when low on fatigue or on follow-up.
            stalemate_break = tactical and block_slices >= 2
            power_atk = (
                tactical
                and not swims(obs)
                and cur_fat >= 75.0
                and (ranged_foe or recoil_window > 0 or stalemate_break)
            )
            hold_f = 22 if power_atk else 8
            f = n + (50 if power_atk else (GUARDED_SWING_FRAMES if guarded else 30))
            lines += [f"{n} mouse_button {LMB} down", f"{n + hold_f} mouse_button {LMB} up"]
            if tactical:
                block_slices = 0
                if recoil_window > 0:
                    recoil_window = 0 if power_atk else recoil_window - 1
            if backpedal and not swims(obs):
                if tactical and ranged_foe:
                    # Stay in a ranged caster's face while circling laterally so they can't kite
                    strafe = P.KEY_DIK["right" if strafe_sign > 0 else "left"]
                    lines += [f"0 key_down 0x{fwd:02X}", f"{f - 1} key_up 0x{fwd:02X}"]
                    lines += [f"0 key_down 0x{strafe:02X}", f"{f - 1} key_up 0x{strafe:02X}"]
                elif tactical:
                    # Step forward THROUGH the entire swing when d3 >= 75u (BOTH NPC_ and CREA!)
                    # so our blade connects even when a recoiling foe steps back during wind-up.
                    if d3 >= 75.0:
                        lines += [f"0 key_down 0x{fwd:02X}", f"{f - 1} key_up 0x{fwd:02X}"]
                    elif d3 < 60.0 and pinned_steps == 0 and ent.get("type") != "NPC_":
                        # Brief spacing step only if hugging a melee beast too closely
                        back = P.KEY_DIK["back"]
                        lines += [f"{n + hold_f} key_down 0x{back:02X}", f"{f - 1} key_up 0x{back:02X}"]
                    if has_flanker or pinned_steps > 0:
                        strafe = P.KEY_DIK["right" if strafe_sign > 0 else "left"]
                        lines += [f"0 key_down 0x{strafe:02X}", f"{f - 1} key_up 0x{strafe:02X}"]
                else:
                    back = P.KEY_DIK["back"]  # swing while stepping back out of its reach
                    lines += [f"0 key_down 0x{back:02X}", f"{f - 1} key_up 0x{back:02X}"]
            elif d3 > ATTACK_CLOSE:  # a fish keeps moving: keep closing while the swing runs
                lines += [f"0 key_down 0x{fwd:02X}", f"{f - 1} key_up 0x{fwd:02X}"]
            swings += 1
            kind = "swing"
        prev_foe_hp = float(ent["hp"]) if isinstance(ent.get("hp"), (int, float)) else None
        prior = obs
        obs = session.step(
            P.TurnFile(seq=session.seq, frames=f, stop_on_target=False, lines=sorted(lines, key=_frame_of)),
            kind,
        )
        if tactical:
            hp_p, hp_c = prior.get("hp"), obs.get("hp")
            fat_p, fat_c = prior.get("fatigue"), obs.get("fatigue")
            hp_drop = (
                float(hp_p) - float(hp_c)
                if isinstance(hp_p, (int, float)) and isinstance(hp_c, (int, float))
                else 0.0
            )
            fat_drop = (
                float(fat_p) - float(fat_c)
                if isinstance(fat_p, (int, float)) and isinstance(fat_c, (int, float))
                else 0.0
            )
            # Detect ranged damage at > 160u (both CREA and NPC_ like Dremora Fireball!)
            if not ranged_foe and d3 > 160.0 and hp_drop >= 5.0:
                ranged_foe = True
                ranged_refs.add(ref)
                session._ranged_refs = ranged_refs
            # Detect shield block impact -> enemy enters ~0.85s recoil stun -> counter immediately!
            if kind in ("block", "block_recover", "close_in") and (
                fat_drop >= 1.5 or (0.05 < hp_drop < 7.5 and kind in ("block", "block_recover"))
            ):
                recoil_window = 2
                block_slices = 0
            # Track whether our last swing actually landed damage (prevents unsafe finish-spam while whiffing)
            if kind == "swing":
                now_ent = _find(obs, ref)
                now_hp = (
                    float(now_ent["hp"])
                    if (now_ent and isinstance(now_ent.get("hp"), (int, float)))
                    else None
                )
                last_swing_hit = bool(
                    (now_ent and now_ent.get("dead"))
                    or (prev_foe_hp is not None and now_hp is not None and now_hp < prev_foe_hp - 0.5)
                )
            if kind == "touch_cast" and recoil_window > 0:
                recoil_window = max(0, recoil_window - 1)
        if tactical and kind in ("block", "block_recover", "swing") and prior.get("pos") and obs.get("pos"):
            moved_xy = _dist_xy(prior["pos"], obs["pos"])
            if moved_xy < 18.0:
                pinned_steps += 1
                strafe_sign = -strafe_sign
            else:
                pinned_steps = 0
        if kind == "touch_cast":
            now = _find(obs, ref) or {}
            hp, left = ent.get("hp"), now.get("hp")
            casts.append(dict(name=spell["name"], target_hp=[hp, left], mp=[prior.get("mp"), obs.get("mp")]))
            mp_spent = obs.get("mp", 0) < prior["mp"]
            dmg_done = hp is not None and left is not None and left < hp
            if dmg_done and mp_spent:
                touch_misses = 0
            elif tactical and not mp_spent and touch_misses < 1:
                touch_misses += 1  # tolerate one animation-lock ignore; abandon on 0-dmg whiff
            else:
                spell = None  # No measured change or cost. Fall back to melee.
        steps += 1
        frames += int(obs.get("frames_run", 0))


MENU_SETTLE_FRAMES = 30
MENU_CLICK_TRIES = 2
DIALOGUE_MAX_LINES = 16
DIALOGUE_LINE_FRAMES = 30
LINE_CLICK_Y = 0.3  # of the screen's height


def _dialogue_line(obs: dict[str, Any]) -> str | None:
    for t in obs.get("menu_tiles") or []:
        if isinstance(t, dict) and t.get("n") == "dialog_text" and t.get("v") and t.get("s"):
            return str(t["s"]).strip()
    return None


def waiting_for_dialogue(session: Any) -> bool:
    """The boot-gated game plays voiced lines and omits hidden topic tiles."""
    from vibqa.play import v3 as V3

    obs = session.cur
    if obs.get("mode") != 2 or obs.get("top_menu") != 1009 or not _dialogue_line(obs):
        return False
    menu = V3.menu_of(obs, width=session.opt.width, height=session.opt.height, clean=True)
    return bool(menu and not menu["options"])


def _click_line(session: Any, obs: dict[str, Any]) -> P.TurnFile | None:
    """A click on the text, or None while the cursor is unknown. It goes to the upper half of the screen. The
    list of topics comes up at two thirds, so a click that is late cannot choose one."""
    cursor = obs.get("cursor")
    if not cursor or cursor == [0, 0]:
        return None
    x, y = session.opt.width / 2, session.opt.height * LINE_CLICK_Y
    dx, dy = round(x - cursor[0]), round(y - cursor[1])
    lines, n = _mouse_lines(dx if abs(dx) > 1 else 3, dy)
    lines += [f"{n + 2} mouse_button {LMB} down", f"{n + 5} mouse_button {LMB} up"]
    return P.TurnFile(session.seq, n + DIALOGUE_LINE_FRAMES, False, lines)


def advance_dialogue(session: Any) -> dict[str, Any]:
    """Read each spoken line and click it away, as a player would: a click on the full-screen text layout
    (DialogMenu id 4) stops the voice and shows the next line. In legacy sessions audio never ends a voice
    line on its own. A small cursor wiggle first makes the interface re-pick the tile under it.
    Returns {"lines": [...], "clicks": n, "outcome": "topics" | "closed" | "max_lines"}."""
    from vibqa.play import v3 as V3

    lines: list[str] = []
    clicked: dict[str, int] = {}
    clicks = 0
    obs = session.cur
    while True:
        line = _dialogue_line(obs)
        if line and (not lines or lines[-1] != line):
            lines.append(line)
        if int(obs.get("mode", 0)) == 1 or int(obs.get("top_menu", 0) or 0) != 1009:
            return {
                "lines": lines,
                "waits" if getattr(session, "new_game", False) else "clicks": clicks,
                "outcome": "closed",
            }
        if getattr(session, "new_game", False):
            if not waiting_for_dialogue(session):
                return {"lines": lines, "waits": clicks, "outcome": "topics"}
            if clicks >= DIALOGUE_MAX_LINES:
                return {"lines": lines, "waits": clicks, "outcome": "max_lines"}
            clicked[line or ""] = clicked.get(line or "", 0) + 1
            tf = _click_line(session, obs) if clicked[line or ""] <= MENU_CLICK_TRIES else None
            obs = session.step(tf or P.TurnFile(session.seq, 2 * P.SHIM_FPS, False), "dialogue")
            clicks += 1
            continue
        if not V3.dialogue_speaking(obs):
            return {"lines": lines, "clicks": clicks, "outcome": "topics"}
        if clicks >= DIALOGUE_MAX_LINES:
            return {"lines": lines, "clicks": clicks, "outcome": "max_lines"}
        # A net cursor move (alternating side so the cursor stays put over many lines): the interface
        # picks the tile under the cursor only while it is in motion (InterfaceManager::Update).
        step_px = 3 if clicks % 2 == 0 else -3
        tl = [
            f"0 mouse_move {step_px} 0",
            f"3 mouse_button {LMB} down",
            f"6 mouse_button {LMB} up",
        ]
        obs = session.step(
            P.TurnFile(seq=session.seq, frames=DIALOGUE_LINE_FRAMES, stop_on_target=False, lines=tl),
            "dialogue",
        )
        clicks += 1


RETREAT_STALLS = 4  # stalled steps (two per side) before a retreat reports "blocked"
RETREAT_CAST_TRIES = 3  # heal presses per retreat until the magicka is spent (AI-303)
RETREAT_CAST_GAP = 3  # steps between presses: a cast that started takes time to spend it


def retreat(session: Any, ref: str, *, healing_spell: tuple[str, float] | None = None) -> dict[str, Any]:
    """Back away from a selected live reference while facing it. Stop at cover or on danger."""
    start = obs = session.cur
    steps = frames = stalled = 0
    cast = landed = False
    cast_mp = None
    presses: list[int] = []
    while True:
        ent = _find(obs, ref)
        if obs.get("mode") != 1 or obs.get("cell_id") != start.get("cell_id"):
            outcome = "interrupted"
            break
        if not ent:
            outcome = "lost"
            break
        if (obs.get("hp") or 0) < (start.get("hp") or 0) or swims(obs):
            outcome = "danger"
            break
        if stalled >= RETREAT_STALLS or frames >= 4 * P.SHIM_FPS:
            outcome = "blocked" if stalled >= RETREAT_STALLS else "retreated"
            break
        pos = obs["pos"]
        angle = P.bearing_deg(pos, P.yaw_deg_of(obs) or 0, ent["pos"])
        lines, n = _mouse_lines(*P.look_counts(angle, level_pitch(obs)))
        length = max(18, n + 1)
        moving = abs(angle) < 35
        if moving:
            # AI-296: straight back hits a cave wall. After a stalled step, back away diagonally,
            # first to one side, then the other, still facing the foe.
            key = P.KEY_DIK["back"]
            lines.extend([f"0 key_down 0x{key:02X}", f"{length - 1} key_up 0x{key:02X}"])
            if stalled:
                side = P.KEY_DIK["left" if stalled % 2 else "right"]
                lines.extend([f"0 key_down 0x{side:02X}", f"{length - 1} key_up 0x{side:02X}"])
            # A closing menu accepts movement before it accepts a fresh spell key.
            # AI-303: 175 of 446 retreat heals never left the hand (magicka did not drop), often
            # after a hit. Press again, a few steps apart, until the magicka is spent.
            if healing_spell and isinstance(obs.get("mp"), (int, float)) and cast_mp is not None:
                landed = landed or obs["mp"] < cast_mp - healing_spell[1] / 2
            if (
                healing_spell and not landed and len(presses) < RETREAT_CAST_TRIES
                and (not presses or steps - presses[-1] >= RETREAT_CAST_GAP) and not obs.get("fade_lock")
            ):
                selected, cost = healing_spell
                book = obs.get("possessions") or {}
                if (
                    book.get("selected_spell") == selected and (obs.get("mp") or 0) >= cost
                    and 0 < (obs.get("hp") or 0) < (book.get("max_hp") or 0) - 0.5
                    and ent.get("hostile") == 1 and ent.get("dead") == 0
                ):
                    lines.extend(P.compile_action({"type": "press", "key": "cast"}, session.seq).lines)
                    cast = True
                    presses.append(steps)
                    if cast_mp is None:
                        cast_mp = obs.get("mp")
        obs = session.step(P.TurnFile(session.seq, length, False, sorted(lines, key=_frame_of)), "retreat")
        steps += 1
        frames += max(1, int(obs.get("frames_run", 0)))
        stalled = stalled + 1 if moving and obs.get("pos") and _dist_xy(pos, obs["pos"]) < 5 else 0
    escape = {}
    if outcome == "blocked" and obs.get("pos"):
        # AI-296: name the nearest door. Going through a load door ends the chase. One that is locked to her
        # does not: life_01_050 was sent to a gate at 37 of 277 health, and refused there (AI-519).
        gates = getattr(session, "blocked_gates", None) or {}
        doors = [r for r in P.nearby_raw(obs) if r["type"] == "DOOR" and refuge(session, r["ref"])
                 and r["ref"] not in gates and not shut_to_her(session, obs, r["ref"])]
        if doors:
            door = doors[0]
            name = session.name_of(door["ref"], door["base"]) if hasattr(session, "name_of") else None
            where = {"ref": door["ref"], "name": name or "door", "dist": round(door["dist"])}
            escape = {"escape_door": where,
                      "hint": "Walls block backing away. go_to this door and activate it: a door "
                              "to another area ends the chase, and you can heal on the other side."}
    return {
        "outcome": outcome,
        "steps": steps,
        "frames": frames,
        "moved": round(_dist_xy(start["pos"], obs["pos"])) if obs.get("pos") else None,
        **escape,
        **({"healing_attempt": {
            "hp": [start.get("hp"), obs.get("hp")], "mp": [start.get("mp"), obs.get("mp")],
            "presses": len(presses), "cast_landed": landed or (
                isinstance(obs.get("mp"), (int, float)) and cast_mp is not None
                and obs["mp"] < cast_mp - healing_spell[1] / 2
            ),
        }} if cast and healing_spell else {}),
    }


def console_tcl(session: Any) -> dict[str, Any]:
    """Toggle collision clipping using the game console's ``tcl`` command.

    A console overlay changes game mode, so opening it, typing the command and
    closing it are three harness turns. The console is only reachable when the
    session was explicitly launched with ``allow_console=True``.
    """
    # Without the opt-in the key press would still be recorded and break checkpoint verification.
    if not getattr(session.opt, "allow_console", False):
        return {"outcome": "console_not_allowed", "steps": 0, "frames": 0}
    steps = frames = 0

    def tap(dik: int) -> None:
        nonlocal steps, frames
        tf = P.TurnFile(
            seq=session.seq,
            frames=5,
            stop_on_target=False,
            lines=[f"0 key_down 0x{dik:02X}", f"1 key_up 0x{dik:02X}"],
        )
        session.step(tf, "console")
        steps += 1
        frames += int(session.cur.get("frames_run", 0) or 0)

    start = session.cur
    if int(start.get("mode", 0) or 0) == 1:
        tap(0x29)  # open the console overlay
        if int(session.cur.get("mode", 0) or 0) != 2:
            return {"outcome": "console_not_opened", "steps": steps, "frames": frames}
    elif int(start.get("mode", 0) or 0) != 2:
        return {"outcome": "not_in_game", "steps": 0, "frames": 0}

    # Already in a menu: assume the explicitly-allowed console is open and type
    # the restricted recovery command. Physical DIK taps keep this in the same
    # shim vocabulary as every other play action.
    lines: list[str] = []
    f = 0
    for dik in (0x14, 0x2E, 0x26):  # t c l
        lines.append(f"{f} key_down 0x{dik:02X}")
        lines.append(f"{f + 1} key_up 0x{dik:02X}")
        f += 3
    f += 6
    lines.append(f"{f} key_down 0x1C")
    lines.append(f"{f + 1} key_up 0x1C")
    f += 12
    session.step(
        P.TurnFile(seq=session.seq, frames=f + 4, stop_on_target=False, lines=lines),
        "console",
    )
    steps += 1
    frames += int(session.cur.get("frames_run", 0) or 0)

    # Enter executes tcl; the console usually remains open. Close it with the
    # same grave key. If the game already closed it, don't reopen it.
    if int(session.cur.get("mode", 0) or 0) == 2:
        tap(0x29)
    outcome = "toggled" if int(session.cur.get("mode", 0) or 0) == 1 else "console_still_open"
    if outcome == "toggled":
        session.tcl_enabled = not bool(getattr(session, "tcl_enabled", False))
    return {
        "outcome": outcome,
        "tcl_enabled": bool(getattr(session, "tcl_enabled", False)),
        "steps": steps,
        "frames": frames,
    }


_CONSOLE_DIK = {
    **{ord(c): code + i for code, row in ((16, "qwertyuiop"), (30, "asdfghjkl"), (44, "zxcvbnm"))
       for i, c in enumerate(row)},
    **{ord(c): code for code, c in enumerate("1234567890", start=2)},
    ord(" "): 0x39,
    ord("-"): 0x0C,
    ord("."): 0x34,
}


def _console_line(lines: list[str], frame: int, text: str) -> int:
    """Queue physical key taps for one ASCII console command and its Enter."""
    for char in text:
        dik = _CONSOLE_DIK[ord(char)]
        lines.append(f"{frame} key_down 0x{dik:02X}")
        lines.append(f"{frame + 1} key_up 0x{dik:02X}")
        frame += 3
    lines.append(f"{frame} key_down 0x1C")
    lines.append(f"{frame + 1} key_up 0x1C")
    return frame + 12


def console_run(session: Any, command: str) -> dict[str, Any]:
    """Type one whitelisted fight-lab console command (AI-276), then close the console."""
    if not getattr(session.opt, "allow_console", False):
        return {"outcome": "console_not_allowed", "steps": 0, "frames": 0}
    steps = frames = 0

    def tap(dik: int) -> None:
        nonlocal steps, frames
        session.step(P.TurnFile(seq=session.seq, frames=5, stop_on_target=False,
                                lines=[f"0 key_down 0x{dik:02X}", f"1 key_up 0x{dik:02X}"]), "console")
        steps += 1
        frames += int(session.cur.get("frames_run", 0) or 0)

    if int(session.cur.get("mode", 0) or 0) == 1:
        tap(0x29)
        if int(session.cur.get("mode", 0) or 0) != 2:
            return {"outcome": "console_not_opened", "steps": steps, "frames": frames}
    lines: list[str] = []
    frame = _console_line(lines, 0, command.lower())
    session.step(P.TurnFile(seq=session.seq, frames=frame + 4, stop_on_target=False, lines=lines), "console")
    steps += 1
    frames += int(session.cur.get("frames_run", 0) or 0)
    if int(session.cur.get("mode", 0) or 0) == 2:
        tap(0x29)
    outcome = "ran" if int(session.cur.get("mode", 0) or 0) == 1 else "console_still_open"
    return {"outcome": outcome, "command": command, "steps": steps, "frames": frames}


def console_set_pos(session: Any, target: list[float]) -> dict[str, Any]:
    """Place the player at a pathgrid node with the console's ``player.setpos``.

    This is recovery only, not a movement command. The caller determines the
    target from the live nearest pathgrid node. ``allow_console`` is the
    explicit session opt-in; collision clipping is not toggled.
    """
    if not getattr(session.opt, "allow_console", False):
        return {"outcome": "console_not_allowed", "steps": 0, "frames": 0}
    steps = frames = 0

    def tap(dik: int) -> None:
        nonlocal steps, frames
        tf = P.TurnFile(
            seq=session.seq,
            frames=5,
            stop_on_target=False,
            lines=[f"0 key_down 0x{dik:02X}", f"1 key_up 0x{dik:02X}"],
        )
        session.step(tf, "console")
        steps += 1
        frames += int(session.cur.get("frames_run", 0) or 0)

    if int(session.cur.get("mode", 0) or 0) == 1:
        tap(0x29)
        if int(session.cur.get("mode", 0) or 0) != 2:
            return {"outcome": "console_not_opened", "steps": steps, "frames": frames}
    elif int(session.cur.get("mode", 0) or 0) != 2:
        return {"outcome": "not_in_game", "steps": 0, "frames": 0}

    # Z first, then the horizontal coordinates. Keep three decimals: enough
    # precision to land on the game's own node without exponent notation.
    lines: list[str] = []
    frame = 0
    for axis, value in zip(("z", "x", "y"), (target[2], target[0], target[1]), strict=True):
        frame = _console_line(lines, frame, f"player.setpos {axis} {float(value):.3f}")
    session.step(
        P.TurnFile(seq=session.seq, frames=frame + 4, stop_on_target=False, lines=lines),
        "console",
    )
    steps += 1
    frames += int(session.cur.get("frames_run", 0) or 0)
    if int(session.cur.get("mode", 0) or 0) == 2:
        tap(0x29)
    outcome = "snapped" if int(session.cur.get("mode", 0) or 0) == 1 else "console_still_open"
    return {
        "outcome": outcome,
        "target": [round(float(v), 3) for v in target[:3]],
        "steps": steps,
        "frames": frames,
    }


LONG_WAIT = 2000  # ms


def lets_a_scene_play(obs: dict[str, Any], ms: float) -> bool:
    """Whether a wait is for people to finish, or for what she has set off: then `listen` does it in one go.

    All 45 waits this long in 37 sessions were for that, three or five seconds each. For the welcome at Cloud
    Ruler Temple life_01_032 took twelve, and asked four times whether it was over (AI-425)."""
    return ms >= LONG_WAIT and obs.get("mode") == 1 and not _hostiles(obs, HOSTILE_NEAR) and not swims(obs)


QUIET_S = 12.0  # seconds without a new line after which nobody goes on speaking


def listen(session: Any, silence: float = QUIET_S) -> dict[str, Any]:
    """Wait through unprompted speech, yielding on instructions, danger, silence or repetition. `silence`:
    how long to wait for the first line. A wait of five seconds in an empty inn took twelve (AI-558)."""
    start = session.cur
    guide = session.guide
    expected = guide.current() if guide else None
    frames = steps = 0
    quiet = 0.0
    seen: set[str] = set()
    obs = start

    def done(outcome: str) -> dict[str, Any]:
        return {"outcome": outcome, "steps": steps, "frames": frames}

    while steps < 15:
        patience = QUIET_S if seen else silence
        look = min(4.0, patience / 2)
        if obs.get("mode") != 1:
            return done("menu_opened")
        if _hostiles(obs, HOSTILE_NEAR) or swims(obs):
            return done("danger")
        obs = session.step(
            P.TurnFile(seq=session.seq, frames=int(look * P.SHIM_FPS), stop_on_target=False), "listen")
        steps += 1
        frames += int(obs.get("frames_run", 0))
        if obs.get("mode") != 1 or obs.get("stop_reason") in ("invalid_sample", "cell_changed"):
            return done(obs.get("stop_reason") or "menu_opened")
        if (obs.get("hp") or 0) < (start.get("hp") or 0):
            return done("hp_drop")
        if guide and guide.current() != expected:
            return done("instruction_changed")
        # Two mages went on about Morrowind, and rt_shara_11 heard them out for a minute (AI-581).
        lines = smalltalk.meant(obs.get("hud_since") or [], getattr(session, "small_talk", None))
        if lines & seen:
            return done("repeated_line")
        seen.update(lines)
        quiet = 0.0 if lines else quiet + look
        if quiet >= patience:
            return done("quiet")
    return done("time_limit")


def inspect_view(session: Any, action: dict[str, Any]) -> dict[str, Any]:
    """A still inspection costs zero frames. A directed one uses an ordinary deliberate look."""
    yaw, pitch = action.get("yaw_deg", 0), action.get("pitch_deg", 0)
    if not yaw and not pitch:
        return {"outcome": "view", "steps": 0, "frames": 0}
    tf = P.compile_action(
        {"type": "look", "yaw_deg": yaw, "pitch_deg": pitch, "stop_on_target": False}, session.seq
    )
    obs = session.step(tf, "look")
    return {
        "outcome": "view" if obs.get("mode") == 1 else "interrupted",
        "steps": 1, "frames": obs.get("frames_run", 0),
    }


def name_character(session: Any, name: str) -> dict[str, Any]:
    """Focus the visible field, type once, and verify the requested name on screen."""
    from vibqa.play import v3 as V3

    def field():
        raw = session.cur
        menu = V3.menu_of(raw, width=session.opt.width, height=session.opt.height, clean=True)
        if not menu or menu["kind"] != "character_creation":
            return None
        tiles = {t["i"] for t in raw.get("menu_tiles", []) if t.get("n") == "race_name"}
        return next((row for row in menu["options"] if row["_tile"] in tiles), None)

    row = field()
    result = {"steps": 0, "frames": 0}
    if not row:
        return {**result, "outcome": "no_name_field"}
    if row["label"] == "Enter character name.":
        result = menu_select(session, row["i"])
        row = field()
    if row and row["label"] == name:
        return {**result, "outcome": "name_verified"}
    if not row or row["label"] != "Name (ready to type)":
        return {**result, "outcome": "name_not_ready"}
    tf = P.compile_action({"type": "name_character", "name": name}, session.seq)
    obs = session.step(tf, "type_name")
    row = field()
    return {
        "outcome": "name_verified" if row and row["label"] == name else "name_unconfirmed",
        "steps": result["steps"] + 1,
        "frames": result["frames"] + int(obs.get("frames_run", 0)),
    }


def set_hours(session: Any, hours: int) -> dict[str, Any]:
    return _set_slider(session, hours, quantity=False)


def set_quantity(session: Any, count: int) -> dict[str, Any]:
    return _set_slider(session, count, quantity=True)


SLIDER_TURNS = 8  # of 32 taps each


def _set_slider(session: Any, goal: int, *, quantity: bool) -> dict[str, Any]:
    """Adjust the visible slider with arrow taps, as long as they bring it nearer. Leave confirmation to the
    player."""
    from vibqa.play import v3 as V3

    menu_id = 1016 if quantity else 1012
    button = "quantity_button_okay" if quantity else "sleep_button_sleep_wait"
    label = "quantity_count_text" if quantity else "rest_time_text"
    limit = 999999 if quantity else 24
    field = "count" if quantity else "hours"
    action = "set_quantity" if quantity else "set_hours"

    def controls(obs):
        if (obs.get("menu_class") or obs.get("top_menu")) != menu_id or obs.get("mode") != 2:
            return {}
        return {t["n"]: t for t in obs.get("menu_tiles", []) if t.get("n") and t.get("v")}

    obs = session.cur
    tiles = controls(obs)
    knob = tiles.get("horizontal_scroll_marker", {})
    current = tiles.get(label, {}).get("s", "")
    if (
        not knob.get("tg") or not tiles.get(button, {}).get("tg")
        or not str(current).isdigit() or not 1 <= int(current) <= limit or not obs.get("cursor")
        or not all(k in knob for k in ("x", "y", "w", "h"))
    ):
        return dict(outcome="no_slider", frames=0, steps=0)
    if int(current) == goal:
        return dict(outcome="set", frames=0, steps=0, **{field: goal})
    sx, sy = V3._px_scale(session.opt.width, session.opt.height)
    x = (knob["x"] + knob["w"] / 2) * sx
    y = (knob["y"] + knob["h"] / 2) * sy
    lines, n = _mouse_lines(round(x - obs["cursor"][0]), round(y - obs["cursor"][1]))
    # The first tap can focus the slider. Correct from the displayed
    # value, without another mouse movement that could take focus again.
    frames = 0
    actual = int(current)
    for step in range(1, SLIDER_TURNS + 1):
        away = abs(goal - actual)
        key = "0xCD" if goal > actual else "0xCB"
        n += 3
        for _ in range(min(32, abs(goal - actual))):
            lines.extend([f"{n} key_down {key}", f"{n + 2} key_up {key}"])
            n += 4
        after = session.step(P.TurnFile(session.seq, n + MENU_SETTLE_FRAMES, False, lines), action)
        frames += after.get("frames_run", 0)
        tiles = controls(after)
        text = tiles.get(label, {}).get("s")
        if (
            not tiles.get(button, {}).get("tg")
            or not tiles.get("horizontal_scroll_marker", {}).get("tg")
            or not str(text).isdigit() or not 1 <= int(text) <= limit
        ):
            return dict(outcome="unconfirmed", frames=frames, steps=step)
        actual = int(text)
        if actual == goal:
            return dict(outcome="set", frames=frames, steps=step, **{field: actual})
        if step > 1 and abs(goal - actual) >= away:
            break
        lines, n = [], 0
    return dict(outcome="unconfirmed", frames=frames, steps=step, **{field: actual})


PAST_END = 6.0  # pixels beyond the track, held: the thumb stops at the end by itself


ROW_TRIES = 3


def select_row(session: Any, option: int) -> dict[str, Any]:
    """`menu_select`, and once more on the same row when the list only moved under it. onward_try_002 asked
    five times out of twelve for a row that had shifted, and nothing had been clicked."""
    def options() -> list[dict[str, Any]]:
        from vibqa.play import v3 as V3

        menu = V3.menu_of(session.cur or {}, width=session.opt.width, height=session.opt.height, clean=True)
        return (menu or {}).get("options") or []

    def same(row: dict[str, Any]) -> tuple:
        stats = row.get("stats") or {}
        return (row.get("label"), *(stats.get(k) for k in ("value", "weight", "count", "condition")))

    wanted = next((same(o) for o in options() if o.get("i") == option and o.get("stats")), None)
    steps = frames = 0
    for _ in range(ROW_TRIES):
        out = menu_select(session, option)
        steps, frames = steps + out["steps"], frames + out["frames"]
        found = [o["i"] for o in options() if same(o) == wanted] if (
            wanted and out["outcome"] in ("recheck_list", "outside_list")) else []
        if len(found) != 1:
            break
        option = found[0]
    return {**out, "steps": steps, "frames": frames}


WHOLE_LIST = "All items tab"


LIST_DRAGS = 8  # tries to bring a row of a list into view, a quarter of a second each


WHEEL_SETTLE = 6  # frames after the wheel: the list has moved in the frame that reads it


def _open_list(session: Any) -> dict[str, Any] | None:
    """The open menu, if the shim tells its whole list. Such a shim also turns the wheel."""
    from vibqa.play import v3 as V3

    menu = V3.menu_of(session.cur or {}, width=session.opt.width, height=session.opt.height,
                      clean=getattr(session, "new_game", False))
    return menu if menu and menu.get("_rows") is not None else None


def _in_view(menu: dict[str, Any]) -> list[tuple[int, dict[str, Any]]]:
    """The rows of the open list that can be clicked as they are, with their places."""
    return sorted(((o["_place"], o) for o in menu["options"]
                   if o.get("_place") is not None and not o.get("_scroll_px") and not o.get("_clipped")),
                  key=lambda r: r[0])


def _wheel(session: Any, menu: dict[str, Any], rows: int) -> dict[str, Any]:
    """Turn the wheel over the open list: down by `rows`, all in one frame. The game moves a list one row a
    notch, and takes any number of notches at once (AI-846)."""
    view, cursor = _in_view(menu), session.cur.get("cursor")
    if not rows or not view or not cursor:
        return {"outcome": "no_change", "steps": 0, "frames": 0}
    x, y = view[len(view) // 2][1]["_px"]  # the menu under the cursor gets it
    lines, n = _mouse_lines(round(x - cursor[0]) or 1, round(y - cursor[1]))
    lines.append(f"{n + 1} mouse_wheel {-rows}")
    obs = session.step(P.TurnFile(session.seq, n + 2 + WHEEL_SETTLE, False, lines), "wheel")
    now = _open_list(session)
    moved = now and now["kind"] == menu["kind"] and [r[0] for r in _in_view(now)] != [r[0] for r in view]
    return {"outcome": "scrolled" if moved else "no_change" if now else "menu_changed",
            "steps": 1, "frames": int(obs.get("frames_run", 0))}


def bring_up(session: Any, wanted: Any, *, below: bool = False) -> dict[str, Any]:
    """Bring the first row of the open list that is `wanted` (a name, a set of names or a test) into view,
    in one move. `absent`: the list does not have it, and there is nothing to look through. `unknown`: this
    shim does not tell. `below`: only look further down than what is in view. Of several copies of a thing,
    which stand together, all come into view: one was broken, and the sound one a row below (AI-850).

    Elara went through the 84 rows of her pack for a hammer 21 pages at a time, 15 seconds each, on every
    repair (AI-846)."""
    if isinstance(wanted, str):
        wanted = {wanted}
    test = wanted if callable(wanted) else lambda name: name in wanted
    steps = frames = 0
    place = None
    for _ in range(ROW_TRIES):
        menu = _open_list(session)
        if menu is None:
            return {"outcome": "unknown", "steps": steps, "frames": frames}
        view = _in_view(menu)
        if place is None or not below:
            place = next((li for li, name in menu["_rows"] if test(name) and not (
                below and (not view or li <= view[-1][0]))), None)
        if place is None:
            return {"outcome": "absent", "steps": steps, "frames": frames}
        if not view:  # a short list has no bar, and every row of it is in view
            return {"outcome": "shown" if any(test(o["label"]) for o in menu["options"]) else "unknown",
                    "steps": steps, "frames": frames}
        names, last, rows = dict(menu["_rows"]), place, place - (view[0][0] + 1)
        while names.get(last + 1) == names[place]:
            last += 1
        there = {li for li, _ in view}
        if place in there and (last in there or rows <= 0):
            return {"outcome": "shown", "steps": steps, "frames": frames}
        out = _wheel(session, menu, rows)  # one row above it stays: others follow it
        steps, frames = steps + out["steps"], frames + out["frames"]
        if out["outcome"] != "scrolled":
            if place in there and out["outcome"] == "no_change":
                return {"outcome": "shown", "steps": steps, "frames": frames}
            break
    return {"outcome": "unknown", "steps": steps, "frames": frames}


def _drag_next(asked: dict[str, Any], before: dict[str, Any], now: dict[str, Any] | None, end: float,
               tried: dict[str, float]) -> float | None:
    """How far to drag the thumb of a list next, when the row is still out of view after a drag to `end`.

    A list moves by whole rows and rounds down, so a short drag snaps back. The next one went to the end of
    the track, past the row: rt_life_23 had 17 spells, Heal Minor Wounds one row below the pane, and found "no
    confirmed spell" three times (AI-655). `now` is None when the row is not in the list's sample any more: it
    lies far behind."""
    _, start, _ = asked["_scroll_px"]
    edge = asked["_scroll_edge_y"]
    way = 1 if edge >= start else -1
    past = now is None or (now["_scroll_edge_y"] - now["_scroll_px"][1]) * way < 0
    tried["past" if past else "short"] = end
    short, over = tried.get("short", start), tried.get("past")
    if over is not None:
        target = (short + over) / 2
        limit = over
    else:
        target = start + 3 * (short - start)
        limit = edge
    if now is not None and now.get("_scroll_off") is not None and before.get("_px"):
        slid = now["_scroll_px"][1] - before["_scroll_px"][1]
        moved = before["_px"][1] - now["_px"][1]
        if abs(slid) >= 1 and slid * moved > 0:  # the list has told how far a drag moves it
            aim = now["_scroll_px"][1] + now["_scroll_off"] * slid / moved
            if (aim - short) * way > 0 and (limit - aim) * way > 0:
                target = aim
    if (target - edge) * way > 0:
        target = edge
    return target if abs(target - short) >= 1 and (over is None or abs(over - target) >= 1) else None


def menu_select(session: Any, option: int, *, drop: bool = False) -> dict[str, Any]:
    """Move the menu cursor onto option `option` of the current menu and click it. The cursor moves one
    screen pixel per mouse count (InterfaceManager::UpdateCursor at heights up to 1080). Re-reads the cursor
    and clicks again once if the menu did not change. Ends `clicked` (the menu changed or closed),
    `no_change`, `no_option`, `no_cursor`."""
    from vibqa.play import v3 as V3

    obs = session.cur
    frames = steps = 0

    def read_menu(raw: dict[str, Any]) -> dict[str, Any] | None:
        return V3.menu_of(
            raw, width=session.opt.width, height=session.opt.height, clean=getattr(session, "new_game", False)
        )

    initial = read_menu(obs)
    if initial and 0 <= option < len(initial["options"]):
        requested = initial["options"][option]
        if getattr(session, "new_game", False) and initial["kind"] == "lockpick":
            # The first mouse input can move the cursor out of the tumbler area
            # and reset its origin, even after a long idle. Resolve without a click.
            if drop or not obs.get("cursor"):
                return dict(outcome="not_inventory" if drop else "no_cursor", steps=0, frames=0)
            px = requested["_px"]
            dx, dy = (round(x - c) for x, c in zip(px, obs["cursor"], strict=True))
            lines, n = _mouse_lines(dx or 1, dy)
            obs = session.step(
                P.TurnFile(session.seq, n + MENU_SETTLE_FRAMES, False, lines), "hover_lock_button"
            )
            steps, frames = 1, int(obs.get("frames_run", 0))
            current = read_menu(obs)
            if (
                obs.get("mode") != 2 or obs.get("fade_lock") or not current
                or V3.public_menu(current) != V3.public_menu(initial)
                or current["options"][option]["_tile"] != requested["_tile"]
            ):
                return dict(outcome="recheck_list", steps=steps, frames=frames)
            if not obs.get("cursor") or obs["cursor"] == [0, 0]:
                return dict(outcome="no_cursor", steps=steps, frames=frames)
        if (
            getattr(session, "new_game", False) and initial["kind"] == "level_up"
            and (obs.get("mode") == 3 or obs.get("fade_lock"))
        ):
            # During the sleep fade the menu is readable before it accepts input.
            # Let the cursor settle and verify the exact intended toggle again.
            obs = session.step(P.TurnFile(session.seq, P.SHIM_FPS, False, []), "settle_level_menu")
            frames = int(obs.get("frames_run", 0))
            current = read_menu(obs)
            if (
                not current or current["kind"] != "level_up" or obs.get("mode") != 2
                or obs.get("fade_lock") or option >= len(current["options"])
                or any(current["options"][option].get(k) != requested.get(k)
                       for k in ("_tile", "label", "detail"))
            ):
                return dict(outcome="recheck_list", steps=1, frames=frames)
            selected = menu_select(session, option, drop=drop)
            return {**selected, "steps": 1 + selected["steps"], "frames": frames + selected["frames"]}
        if getattr(session, "new_game", False) and obs.get("menu_class") and obs.get("cursor") == [0, 0]:
            # On the first menu after a load the rendered cursor can be centered
            # while the sampler still reports zero. Resolve it without clicking.
            obs = session.step(
                P.TurnFile(session.seq, 6, False, ["0 mouse_move 1 1"]), "resolve_cursor"
            )
            frames = int(obs.get("frames_run", 0))
            current = read_menu(obs)
            if not current or current["kind"] != initial["kind"] or option >= len(current["options"]):
                return dict(outcome="menu_changed", steps=1, frames=frames)
            updated = current["options"][option]
            if any(
                updated.get(k) != requested.get(k)
                for k in ("label", "category", "stats", "equipped", "_tile", "_list_row")
            ):
                return dict(outcome="recheck_list", steps=1, frames=frames)
            if not obs.get("cursor") or obs["cursor"] == [0, 0]:
                return dict(outcome="no_cursor", steps=1, frames=frames)
            selected = menu_select(session, option, drop=drop)
            return {**selected, "steps": 1 + selected["steps"], "frames": frames + selected["frames"]}
        whole = initial.get("_rows") is not None and _in_view(initial)
        if whole and requested.get("_scroll_only"):
            if drop:
                return {"outcome": "not_inventory", "steps": 0, "frames": 0}
            page = max(1, len(whole) - 1)  # the last row in view stays in view
            return _wheel(session, initial, page if requested["label"] == "Scroll down" else -page)
        if whole and requested.get("_place") is not None and (
                requested.get("_scroll_px") or requested.get("_clipped")):
            above = requested["_place"] < whole[0][0]
            moved = _wheel(session, initial, requested["_place"] - whole[0 if above else -1][0])
            rows = [r for r in (read_menu(session.cur) or {}).get("options") or ()
                    if r.get("_place") == requested["_place"] and r["label"] == requested["label"]
                    and not r.get("_scroll_px") and not r.get("_clipped")]
            if moved["outcome"] != "scrolled" or len(rows) != 1:
                return {**moved, "outcome": "recheck_list"}
            chosen = menu_select(session, rows[0]["i"], drop=drop)
            return {**chosen, "steps": moved["steps"] + chosen["steps"],
                    "frames": moved["frames"] + chosen["frames"]}
        if requested.get("_scroll_px"):
            if drop and requested.get("_scroll_only"):
                return {"outcome": "not_inventory", "steps": 0, "frames": 0}
            scroll_only = requested.get("_scroll_only")
            start_scroll = prior_scroll = initial.get("_scroll_state")
            if scroll_only and (not start_scroll or initial.get("barter") and not initial.get("showing")):
                return {"outcome": "recheck_list", "steps": 0, "frames": 0}
            row = requested
            tried: dict[str, float] = {}
            snap_retry = False
            # A quarter of the track is four pages of a long list, and each time the thumb went back three of
            # them: rt_life_14 spent 20 seconds on her books. The list says how far a page is (AI-631).
            strides = session.__dict__.setdefault("_list_strides", {})
            listed = (initial["kind"], str(initial.get("showing")), str(initial.get("barter")))
            if scroll_only and (stride := strides.get(listed)):
                x, y, end = row["_scroll_px"]
                low, high = start_scroll["bounds"]
                far = math.copysign(start_scroll["page"] * PAGE_SHARE * stride, end - y)
                if abs(far) >= 1:
                    row = {"_scroll_px": (x, y, min(high, max(low, y + far)))}
            for _ in range(LIST_DRAGS if "_scroll_edge_y" in requested else 3):
                cur = session.cur.get("cursor")
                if not cur:
                    return {"outcome": "no_cursor", "steps": steps, "frames": frames}
                x, y, end = row["_scroll_px"]
                settle = MENU_SETTLE_FRAMES if obs.get("mode") != 2 else 0
                lines, n = _mouse_lines(round(x - cur[0]), round(y - cur[1]), settle)
                drag, duration = _mouse_lines(0, round(end - y), settle + n + 5)
                lines += [f"{settle + n + 2} mouse_button {LMB} down", *drag]
                up = settle + n + duration + 7
                lines.append(f"{up} mouse_button {LMB} up")
                obs = session.step(
                    P.TurnFile(session.seq, up + 1 + MENU_SETTLE_FRAMES, False, lines), "click"
                )
                steps += 1
                frames += int(obs.get("frames_run", 0))
                current = read_menu(obs)
                if not current or current["kind"] != initial["kind"]:
                    return {"outcome": "menu_changed", "steps": steps, "frames": frames}
                if any(current.get(k) != initial.get(k) for k in ("showing", "barter", "your_gold")):
                    return {"outcome": "menu_changed", "steps": steps, "frames": frames}
                if initial["kind"] == "dialogue" and current.get("text") != initial.get("text"):
                    return {"outcome": "menu_changed", "steps": steps, "frames": frames}
                if scroll_only:
                    scroll = current.get("_scroll_state")
                    if not scroll or any(scroll[k] != start_scroll[k] for k in ("bounds", "page")):
                        return dict(outcome="recheck_list", steps=steps, frames=frames)
                    direction = 1 if requested["label"] == "Scroll down" else -1
                    change = direction * (start_scroll["content_y"] - scroll["content_y"])
                    moved = prior_scroll["content_y"] - scroll["content_y"]
                    slid = scroll["thumb"][1] - prior_scroll["thumb"][1]
                    if abs(slid) >= 1 and slid * moved > 0:
                        strides[listed] = slid / moved
                    if 0 < change < start_scroll["page"]:
                        return dict(outcome="scrolled", steps=steps, frames=frames)
                    snapped = abs(scroll["thumb"][1] - start_scroll["thumb"][1]) < 1
                    if change == 0 and snapped and not snap_retry and scroll.get("bounds"):
                        # AI-347: a list one row longer than its pane snaps back, thumb and all, from a
                        # quarter-track drag (DeepSeek 6e76 t152). Drag the thumb to the track end once.
                        snap_retry = True
                        low, high = scroll["bounds"]
                        x, y = scroll["thumb"]
                        # Whole pixels fell 0.4 short of the last row, and the game rounds down: a new Steel
                        # Shield at the end of the list was never put on (nat_01_zzv).
                        row = {"_scroll_px": (x, y, (high if direction > 0 else low) + direction * PAST_END)}
                        if abs(row["_scroll_px"][2] - y) >= 1:
                            prior_scroll = scroll
                            continue
                    if change <= 0:
                        return dict(outcome="no_change" if change == 0 else "recheck_list",
                                    steps=steps, frames=frames)
                    # Keep the old and new pages overlapping. Infer how far the fixed-size
                    # thumb must move from the content motion it actually produced.
                    x, y = scroll["thumb"]
                    dy = y - prior_scroll["thumb"][1]
                    dc = prior_scroll["content_y"] - scroll["content_y"]
                    if abs(dy) < 1 or dy * dc <= 0:
                        return dict(outcome="recheck_list", steps=steps, frames=frames)
                    end = y + direction * (start_scroll["page"] * PAGE_SHARE - change) * dy / dc
                    low, high = scroll["bounds"]
                    row = {"_scroll_px": (x, y, min(high, max(low, end)))}
                    if abs(row["_scroll_px"][2] - y) < 1:
                        return dict(outcome="recheck_list", steps=steps, frames=frames)
                    prior_scroll = scroll
                    continue
                matches = [
                    r for r in current["options"]
                    if r.get("_list_row") == requested["_list_row"]
                    and r["label"] == requested["label"] and r.get("stats") == requested.get("stats")
                ]
                updated = matches[0] if len(matches) == 1 else None
                if updated is None and (matches or "_scroll_edge_y" not in requested):
                    return {"outcome": "recheck_list", "steps": steps, "frames": frames}
                if updated and not updated.get("_scroll_px"):
                    selected = menu_select(session, updated["i"], drop=drop)
                    return {
                        **selected, "steps": steps + selected["steps"], "frames": frames + selected["frames"]
                    }
                if "_scroll_edge_y" in requested:
                    thumb = next((r["_scroll_px"][:2] for r in current["options"]
                                  if r.get("_scroll_px") and not r.get("_scroll_only")), None)
                    if thumb is None:
                        return {"outcome": "recheck_list", "steps": steps, "frames": frames}
                    if (end := _drag_next(requested, row, updated, end, tried)) is None:
                        break
                    row = {**(updated or row), "_scroll_px": [*thumb, end]}
                    continue
                if updated["_px"] == row["_px"]:
                    break
                row = updated
            outcome = "recheck_list" if scroll_only else "outside_list"
            return {"outcome": outcome, "steps": steps, "frames": frames}
        if requested.get("_clipped"):
            tab = {
                "Weapons": "Weapons tab",
                "Armor": "Armor and clothing tab",
                "Apparel": "Armor and clothing tab",
                "Potions": "Alchemy tab",
                "Ingredients": "Alchemy tab",
                "Food": "Alchemy tab",
                "Misc": "Miscellaneous tab",
                "Keys": "Miscellaneous tab",
                "Books": "Miscellaneous tab",
            }.get(requested["category"])
            button = next(
                (r for r in initial["options"] if r["label"] == tab and not r.get("_clipped")), None
            )
            if button is None:
                # AI-347: the list already shows that tab. Scroll it instead, then pick the row.
                down = next((r for r in initial["options"] if r["label"] == "Scroll down"), None)
                if down is None:
                    return {"outcome": "outside_list", "steps": 0, "frames": 0}
                button = down
            opened = menu_select(session, button["i"])
            current = read_menu(session.cur)
            if (
                not current
                or current["kind"] != initial["kind"]
                or current.get("showing") != initial.get("showing")
            ):
                return {**opened, "outcome": "menu_changed"}
            matches = [
                r
                for r in current["options"]
                if not r.get("_clipped")
                and all(requested.get(k) == r.get(k) for k in ("category", "label", "stats", "equipped"))
            ]
            if len(matches) != 1:
                return {**opened, "outcome": "recheck_list"}
            selected = menu_select(session, matches[0]["i"], drop=drop)
            clicks = [opened, selected]
            # Back to the list she was in. Nobody asked for that tab, and it hides the rest.
            now = read_menu(session.cur)
            whole = next((r for r in (now or {}).get("options") or () if r["label"] == WHOLE_LIST), None)
            if (whole and button["label"] != "Scroll down" and now["kind"] == initial["kind"]
                    and now.get("showing") == initial.get("showing")
                    and all(r["label"] != WHOLE_LIST for r in initial["options"])):
                clicks.append(menu_select(session, whole["i"]))
            return {**selected, "steps": sum(c["steps"] for c in clicks),
                    "frames": sum(c["frames"] for c in clicks)}
    before = V3.public_menu(initial)
    # Equipment and spell selection can leave every sampled label unchanged.
    # A second click can undo the first one or consume another item.
    single = drop or bool(
        getattr(session, "new_game", False)
        and before
        and before["kind"] in (
            "inventory", "container", "magic", "sleep_wait", "level_up", "alchemy", "item_selection",
            "training", "quantity", "lockpick", "persuasion",
        )
    )
    for _try in range(1 if single else MENU_CLICK_TRIES):
        menu = read_menu(obs)
        if menu is None or not 0 <= option < len(menu["options"]):
            return {
                "outcome": "no_option" if menu is not None else "menu_closed",
                "steps": steps,
                "frames": frames,
            }
        cur = obs.get("cursor")
        if not cur:
            return {"outcome": "no_cursor", "steps": steps, "frames": frames}
        px = menu["options"][option]["_px"]
        dx, dy = int(round(px[0] - float(cur[0]))), int(round(px[1] - float(cur[1])))
        if abs(dx) < 2 and abs(dy) < 2:
            dx = 2 if _try % 2 == 0 else -2  # the interface re-picks the tile only while the cursor moves
        lines, n = _mouse_lines(dx, dy)
        if drop:
            if menu["kind"] != "inventory" or not (
                "category" in menu["options"][option] or "stats" in menu["options"][option]
            ):
                return {"outcome": "not_inventory", "frames": 0, "steps": 0}
            lines.append(f"{n} key_down 0x2A")
        lines += [f"{n + 2} mouse_button {LMB} down", f"{n + 5} mouse_button {LMB} up"]
        if drop:
            lines.append(f"{n + 6} key_up 0x2A")
        obs = session.step(
            P.TurnFile(seq=session.seq, frames=n + 6 + MENU_SETTLE_FRAMES, stop_on_target=False, lines=lines),
            "click",
        )
        steps += 1
        frames += int(obs.get("frames_run", 0))
        after = V3.public_menu(read_menu(obs))
        if (
            single and before and before["kind"] == "lockpick"
            and before["options"][option]["label"] == "Auto Attempt"
            and obs.get("mode") == 2 and after == before
        ):
            # An opening animation can leave the skill and picks unchanged until
            # the container takes over. Never click again to learn the result.
            obs = session.step(P.TurnFile(session.seq, 2 * P.SHIM_FPS, False, []), "settle_lock")
            steps += 1
            frames += int(obs.get("frames_run", 0))
            after = V3.public_menu(read_menu(obs))
        if int(obs.get("mode", 0)) == 1 or after != before:
            result = {"outcome": "clicked", "steps": steps, "frames": frames}
            if before and after and (change := V3.persuasion_result(before, option, after, obs)):
                result["persuasion_round"] = change
            if (
                obs.get("mode") == 1 and menu.get("_clock")
                and menu["options"][option]["label"] == "Cancel"
            ):
                result["clock_before_cancel"] = menu["_clock"]
            return result
    return {"outcome": "unconfirmed" if single else "no_change", "steps": steps, "frames": frames}
