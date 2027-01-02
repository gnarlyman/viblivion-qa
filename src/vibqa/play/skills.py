"""Authored motor skills (spec section 14.3): the model chooses, the harness walks.

`go_to {ref}` runs as a series of short harness turns through the same turn gate and synthetic input
path as every other action (mouse counts and movement keys only; no position or camera writes). Each
step re-reads the shim observation, re-aims at the ref's current position and holds forward. The skill
knows nothing about goals: it only follows a ref the model picked from `nearby`.
"""

from __future__ import annotations

import dataclasses
import math
from typing import Any

from vibqa.play import (
    attackers,
    bodies,
    breath,
    companions,
    danger,
    deadly,
    edges,
    engagement,
    esm_names,
    floorroute,
    hazards,
    hurting,
    lava,
    levers,
    passage,
    plates,
    quest_spots,
    smalltalk,
    smashers,
    sunken,
    trip,
)
from vibqa.play import protocol as P
from vibqa.play.combat import combat_memory
from vibqa.play.nav import ask, cleared, dive, leaves, near, pathside, sight, traps
from vibqa.play.nav.memory import door_memory, fall_place
from vibqa.play.nav.motor import (
    CLOSE as CLOSE,
)
from vibqa.play.nav.motor import (
    CLOSE_FRAMES as CLOSE_FRAMES,
)
from vibqa.play.nav.motor import (
    CLOSE_PACE as CLOSE_PACE,
)
from vibqa.play.nav.motor import (
    CLOSE_TRIES as CLOSE_TRIES,
)
from vibqa.play.nav.motor import (
    EDGE_LOOKAHEAD as EDGE_LOOKAHEAD,
)
from vibqa.play.nav.motor import (
    HOLD_RUN as HOLD_RUN,
)
from vibqa.play.nav.motor import (
    STEEP as STEEP,
)
from vibqa.play.nav.motor import (
    STEP_FRAMES as STEP_FRAMES,
)
from vibqa.play.nav.motor import (
    STUCK_MIN_PROGRESS as STUCK_MIN_PROGRESS,
)
from vibqa.play.nav.motor import (
    STUCK_STEPS as STUCK_STEPS,
)
from vibqa.play.nav.motor import (
    SWIM_EYE as SWIM_EYE,
)
from vibqa.play.nav.motor import (
    TRAVEL_Z_TOL as TRAVEL_Z_TOL,
)
from vibqa.play.nav.motor import (
    UNSTUCK as UNSTUCK,
)
from vibqa.play.nav.motor import (
    WALK_MAX_BEARING as WALK_MAX_BEARING,
)
from vibqa.play.nav.motor import (
    WAYPOINT_ARRIVE as WAYPOINT_ARRIVE,
)
from vibqa.play.nav.motor import (
    body_of as _body,
)
from vibqa.play.nav.motor import (
    can_walk_path as _can_walk_path,
)
from vibqa.play.nav.motor import (
    close_step as close_step,
)
from vibqa.play.nav.motor import (
    dist_xy as _dist_xy,
)
from vibqa.play.nav.motor import (
    edge_aim as edge_aim,
)
from vibqa.play.nav.motor import (
    level_pitch as level_pitch,
)
from vibqa.play.nav.motor import (
    mouse_lines as _mouse_lines,
)
from vibqa.play.nav.motor import (
    route_length as route_length,
)
from vibqa.play.nav.motor import (
    submerged as _submerged,
)
from vibqa.play.nav.motor import (
    swim_pitch as swim_pitch,
)
from vibqa.play.nav.motor import (
    swimming as swimming,
)
from vibqa.play.nav.motor import (
    swims as swims,
)
from vibqa.play.nav.motor import (
    unstuck_step as unstuck_step,
)
from vibqa.play.nav.motor import (
    walk_step as walk_step,
)
from vibqa.play.nav.motor import (
    waypoint_passed as waypoint_passed,
)
from vibqa.play.nav.walker import IN_THE_WAY, Walker, in_the_way
from vibqa.play.results import ActionResult
from vibqa.play.state.memory import world_memory
from vibqa.play.ui.memory import ui_memory

MAX_FRAMES = 8 * P.SHIM_FPS  # 8 s of game time
ARRIVE_DIST = 110.0  # xy units: close enough to stop walking and aim
PICK_DIST = 150.0  # the game's activate pick length
BLOCKED_REACH = 210.0  # a wide fixture stops us this far from its middle, its face within pick length
EYE_HEIGHT = 110.0  # camera above the feet, roughly, for what is in reach. To aim at a thing: `eye_z`
REPLAN_REF_MOVED = 150.0  # xy units: indoors, plan the route again when the ref has moved this far
REPLAN_REF_MOVED_OUT = 400.0  # outdoors (a bigger graph; refs there are farther)
OUTDOOR_ROUTE_MIN = 500.0  # xy units to start a normal exterior pathgrid approach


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
                    floorroute.let_through(land, levers.stand_open(session))
                return land
            if space != "0000003C":
                return None
        return grid
    pick = getattr(grid, "for_cell", None)
    if pick is None:
        return grid
    cleared.lay(session, cell := P.parse_hex_id(obs.get("cell_id")))
    levers.tell(session)
    return pick(cell)


def _off_ledge(grid: Any, before: dict[str, Any], after: dict[str, Any]) -> bool:
    """This fall is the drop that the way leads over."""
    return hasattr(grid, "drops_here") and grid.drops_here(before["pos"], after["pos"])


def _travel_pause(session: Any, obs: dict) -> tuple[int, str] | None:
    if frames := engagement.ramp_pause(session, obs):
        return frames, "wait_impact"
    if frames := engagement.approach_pause(session, obs):
        return frames, "wait_contact"
    return None


def shut_gates(session: Any) -> dict[str, Any]:
    """The gates that do not open for her, each with its spot and the side she met it from. In this area only,
    and the gate itself can still be a goal."""
    return {**(getattr(session, "blocked_gates", None) or {}), **{
        ref: row[:2] for ref, row in dict(door_memory(session).refused).items()
        if _turned_away(session, ref)}}


def _through(grid: Any, here: list[float], goal: list[float], door: list[float],
             avoid: list[list[float]]) -> bool:
    """Whether the way from here to `goal` leads through this door. A locked room upstairs in the Grey Mare,
    under the crosshair, ended two walks to Valus, who stood right below it (life_01_012).

    Nobody nearer than the door on this side of it is behind it. At the meeting in the sewers a walk to
    Baurus, 75 units away, ended at the gate behind him (onward_try_035, AI-423)."""
    same_side = sum((goal[i] - door[i]) * (here[i] - door[i]) for i in range(2)) > 0
    if same_side and _dist_xy(here, goal) < _dist_xy(here, door):
        return False
    way = near.route(grid, here, goal, avoid, off_factor=near.OFF_GRID_LAND) if grid is not None else []
    if not way:
        return True  # nothing is known but the straight line
    return near.leads_through(here, way, goal, door)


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

    known = door_memory(session).refused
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
    door_memory(session).refused[gate] = (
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


FLAT_DOOR, LIES = 200.0, 30.0  # its radius at most; how far its middle is above its hinge at most
GLANCE = 150.0  # radius of what is seen whole from beside it. The middle of an altar or a gate says little


def eye_z(obs: dict[str, Any]) -> float:
    """The height of her eyes in the world. The session knows it from her race. Swimming too: the reference
    sits at the feet, head above water."""
    return float(obs["pos"][2]) + float(obs.get("eye") or bodies.CAMERA)


HATCH = 60.0  # from the middle of a door in the floor: one was hit from 50, 60, 68, and not from 88, 43, 0
HATCH_OFF, HATCH_STEPS = 10.0, 4


def _hatch(obs: dict[str, Any], ent: dict[str, Any]) -> list[float] | None:
    """The middle of a door that lies in the floor she stands on. None for any other thing."""
    mid = drawn_at(ent) if ent["type"] == "DOOR" else None
    return mid if mid and max(abs(mid[2] - z) for z in (ent["pos"][2], obs["pos"][2])) < LIES else None


def _up_to_hatch(session: Any, ent: dict[str, Any], grid: Any) -> tuple[int, int]:
    """She steps to where a door in the floor shows its near half: the steps and frames it took. None for
    other doors, or when she is there already.

    The one in the barracks of the Northwest Watch is sunk a little into the stones. From 88 units, and from
    on top of it, every look ended at the floor, and batch1_good_216 and 217 found no way out. A few degrees
    decide, so from there her view goes over it in rows (`_comb`)."""
    steps = frames = 0
    if not (mid := _hatch(session.cur, ent)):
        return steps, frames
    around = [grid.pts[i] for d, i in grid.near(*mid[:2], OTHER_SIDE) if d >= HATCH] if hasattr(
        grid, "near") else []
    while steps < HATCH_STEPS and (obs := session.cur).get("mode") == 1:
        far = _dist_xy(obs["pos"], mid)
        to = mid if far > HATCH else min(around, key=lambda p: _dist_xy(obs["pos"], p), default=None)
        if abs(far - HATCH) <= HATCH_OFF or to is None:
            break
        after = session.step(close_step(session.seq, P.bearing_deg(
            obs["pos"], P.yaw_deg_of(obs) or 0.0, list(to)), abs(far - HATCH)), "walk")
        steps, frames = steps + 1, frames + int(after.get("frames_run") or 0)
    return steps, frames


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
ON_PATH = 20.0  # this near to a place she is at it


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


HELD_FRAMES = 4  # after a look that stopped: by then the crosshair says what the view is on now
BACK_MOST = 3  # frames of the look to take back


def _hold_on(session: Any, ref: str, obs: dict[str, Any],
             turn: P.TurnFile) -> tuple[dict[str, Any], int, int]:
    """The search stopped as the crosshair crossed the thing. Is the view still on it?

    The game picks what is under the crosshair a frame late, so a look that stops there has already turned one
    frame further. That lost the thing again in 16 of 33 arrivals, against 3 of 40 after a look that ran to
    its end. What moved last is taken back, one frame at a time, until it is there and stays."""
    steps = frames = 0
    if _target_ref(obs) != ref or not str(obs.get("stop_reason", "")).startswith("target_changed"):
        return obs, steps, frames
    ran = int(obs.get("frames_run") or 0)
    moved = [line.split() for line in turn.lines if " mouse_move " in line]
    played = [(int(dx), int(dy)) for at, _, dx, dy in moved if int(at) < ran]
    for back in [None, *played[::-1][:BACK_MOST]]:
        lines = [f"0 mouse_move {-back[0]} {-back[1]}"] if back else []
        obs = session.step(P.TurnFile(session.seq, HELD_FRAMES, False, lines), "aim")
        steps, frames = steps + 1, frames + int(obs.get("frames_run", 0))
        if _target_ref(obs) == ref or obs.get("mode", 1) != 1 or trip.met(session, obs):
            break
    return obs, steps, frames


COMB_STEP = 2.0  # degrees between two looks at a thing that is mostly hidden. A long look turns 5 a frame


def _comb(session: Any, ref: str, obs: dict[str, Any]) -> tuple[dict[str, Any], int, int]:
    """Look for the part of a small thing that shows, over its whole width, in three rows.

    Gelebourne's Journal lies behind drawers in an inn, with a red edge showing. shara_after_051 swept over
    it from nearby and never had it under the crosshair (AI-446)."""
    steps = frames = 0
    ent = _find(obs, ref)
    if ent is None or not ent.get("rad") or ent["type"] not in P.ITEM_TYPES and not _hatch(obs, ent):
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
            obs, more, spent = _hold_on(session, ref, obs, tf)
            steps, frames = steps + more, frames + spent
            if _target_ref(obs) == ref or obs.get("mode", 1) != 1:
                break
            i += 1
            continue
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
            frames += int(obs.get("frames_run", 0))
            obs, more, spent = _hold_on(session, ref, obs, tf)
            steps, frames = steps + 1 + more, frames + spent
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
            frames += int(obs.get("frames_run", 0))
            obs, more, spent = _hold_on(session, ref, obs, tf)
            steps, frames = steps + 1 + more, frames + spent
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
        path = near.route(grid, pos, floor, avoid, off_factor=near.OFF_GRID_LAND)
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


def _other_side(grid, pos, ent, avoid, someone=False, sees=None):
    """A way to look at a thing from elsewhere, when a post, a shelf or a counter is before it here.
    Or at a person, when it is `someone` else.

    life_01_011 stood behind a beam with a sack within arm's reach. In 60 sessions `loot` searched 263 things
    and left 86 as out of reach. The Unusual Painting in Castle Chorrol hangs behind crates.
    The shortest walk decides: Gelebourne's Journal lies behind the drawers of an inn room, and the place
    nearest to it is in the next room, behind the wall (shara_after_050).
    `sees`: where the walls of the room are known they tell from which places it shows (`sight`)."""
    goal = ent["pos"]
    if ent["type"] not in ("CONT", "ACTI") and ent["type"] not in P.ITEM_TYPES and not (
            someone and ent["type"] == "NPC_") or not hasattr(grid, "near"):
        return []
    if sees and not someone and not sees(pos) and (
            way := _soonest(grid, pos, sight.spots(grid, goal, sees, OTHER_SIDE), avoid, sees)):
        return way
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
        path = near.route(grid, pos, spot, avoid, off_factor=near.OFF_GRID_LAND)
        if path and path[-1] == spot and (far := route_length(pos, path, spot)) <= least:
            best, least = path, far - 1.0  # of two alike the one nearer to it
    return best


def _soonest(grid, pos, spots, avoid, sees):
    """The shortest way to one of these places on the paths."""
    best: list[list[float]] = []
    least = OTHER_WAY
    for spot in sorted(spots, key=lambda spot: _dist_xy(pos, spot)):
        if _dist_xy(pos, spot) > least:
            break
        path = near.route(grid, pos, spot, avoid, off_factor=near.OFF_GRID_LAND)
        if len(path) > 1 and pathside.nearest(path[-2], path[-1], spot)[1] < ON_PATH:
            path = path[:-1]  # it lies before the last point
        if (path or sees.open(pos, spot)) and (far := route_length(pos, path, spot)) < least:
            best, least = [*path, spot], far
    return best


def interaction_approach(session, ref, kind, pos):
    """Route elevated controls and shelf items to a reachable floor like a door landing."""
    if landing := door_approach(session, ref) or levers.before(session, ref):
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

    if kind == "ACTI":
        return levers.below(session, ref)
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


DOOR_LOOK, DOOR_SWING = 20, 180  # frames between two looks at a door that opens, and at most in all


def _open_state(session: Any, ref: str) -> int | None:
    return _state_in(getattr(session, "cur", None) or {}, ref)


def _locked_now(obs: dict[str, Any], ref: str) -> bool:
    return any(n.get("locked") == 1 and P.fmt_id(P.parse_hex_id(n.get("ref"))) == ref
               for n in obs.get("nearby") or ())


def _state_in(obs: dict[str, Any], ref: str | None) -> int | None:
    """The game's own GetOpenState: 1 open, 2 opening, 3 closed, 4 closing."""
    return next((n.get("open_state") for n in obs.get("nearby") or ()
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
        line = door_memory(self.session).lines.get(gate)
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

    def opens(self, to: list[float]) -> bool:
        """The shut door that keeps her from this spot right before her, opened. In Baenlin's House the floors
        led into the crawlspace, and she pushed at its shut door from three sides instead of using it."""
        s, pos = self.session, self.session.cur["pos"]
        far = _dist_xy(pos, to) or 1.0
        beyond = [pos[k] + (to[k] - pos[k]) / far * PICK_DIST for k in (0, 1)] + [pos[2]]
        door = shut_door_between(s, s.cur, beyond) if self.nav else None
        if (door is None or door == self.ref or self._spent(door) or not passage.local(s, door)
                or door in getattr(s, "blocked_gates", {}) or _turned_away(s, door)
                or seen_locked(s, s.cur, door) or self._foe(s.cur)):
            return False
        self.tried.add(door)
        self.passed.discard(door)
        opened = open_door(s, door)
        self.waited = [opened.get("steps") or 0, opened.get("frames") or 0]
        self.events.append(dict(ref=door, source="walk", delivered=opened["outcome"] == "opened",
                                outcome=opened["outcome"]))
        while self.waited[1] < DOOR_SWING and _open_state(s, door) == 2 and s.cur.get("mode") == 1:
            after = s.step(P.TurnFile(s.seq, DOOR_LOOK, False), "gate_opens")
            self.waited[0] += 1
            self.waited[1] += int(after.get("frames_run") or 0)
        return gate_seen(s, door) == "open"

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
        into the post. Then it looked for the open leaf until the gate fell shut, three times (AI-842). If it
        swung toward her, it is between her and the gap: batch1_good_234 was swept beside a wing of that gate,
        pushed at it, shut it, and opened it again. So back past its free end first."""
        row = next((r for r in obs.get("nearby") or () if P.fmt_id(P.parse_hex_id(r.get("ref"))) == gate), {})
        shut, pos = (getattr(self.session, "_doorways", None) or {}).get(gate), obs.get("pos")
        at, mid = row.get("pos"), row.get("mid")
        if row.get("open_state") != 1 or gate in self.lined or not (shut and pos and at and mid):
            return []
        nx, ny = mid[0] - shut[0], mid[1] - shut[1]  # both wings of a gate together swing straight ahead
        free = long = 2 * math.hypot(nx, ny)  # from the middle to the side of the gap, and out along a wing
        if (half := _dist_xy(at, shut)) >= 20.0:  # one leaf, on a hinge
            ux, uy = (shut[0] - at[0]) / half, (shut[1] - at[1]) / half
            side = math.copysign(1.0, ux * ny - uy * nx)
            nx, ny = -uy * side, ux * side
            free, long = half, 2 * half
        if (length := math.hypot(nx, ny)) < 0.5 or _dist_xy(mid, shut) < 20.0:
            return []
        nx, ny = nx / length, ny / length
        x, y = pos[0] - shut[0], pos[1] - shut[1]
        out, off = x * nx + y * ny, abs(x * ny - y * nx)
        beyond = (aim[0] - shut[0]) * nx + (aim[1] - shut[1]) * ny
        if not BESIDE_IT <= off <= PICK_DIST or beyond * out >= 0:
            return []
        self.lined.add(gate)
        if out > 0:
            past = max(out, long + BESIDE_IT)
            behind = off > free - BESIDE_IT
            way = [[pos[0] + (past - out) * nx, pos[1] + (past - out) * ny, pos[2]]] if behind else []
            return way + [[shut[0] + n * nx, shut[1] + n * ny, pos[2]]
                          for n in (past if behind else BEFORE_IT, -BEFORE_IT)]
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
        if blocked and gate in levers.by_hand(self.session) and not self._foe(obs):
            # Three in the cage at the start of the Tournament of Ten Bloods pushed at its bars. Two of them
            # never used it, and their sessions ended there.
            self.tried.add(gate)
            self.events.append(dict(ref=gate, source="walk", delivered=True, outcome="opened"))
            return self._press(gate)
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
                door_memory(self.session).lines[gate] = self.realign[-1]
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
FARTHER_FAIL = 60.0  # units nearer to it than where a walk failed: that walk proves nothing for her here


SENT_ROUND = 2  # times she is told to come to the same thing through a door


def _behind_the_wall(session: Any, obs: dict[str, Any], ref: str, ent: dict[str, Any]) -> dict | None:
    """The doors to it, when it is near but in a room that no walk from here gets to. The Suspicious Letter in
    Cheydinhal lies in Ulrich's quarters, 70 units behind the wall of the guard room. In 24 sessions three
    characters looked at that wall, and gave the letter up (AI-821)."""
    if not getattr(session, "new_game", False) or not hasattr(getattr(session, "world", None), "_by_ref"):
        return None
    sent = door_memory(session).sent_round
    if sent.get(ref, 0) >= SENT_ROUND or not (
            chain := ask.by_doors(session, obs, ent)):
        return None
    sent[ref] = sent.get(ref, 0) + 1
    return chain


def given_up(session: Any, ref: str, kind: str | None, pos: list[float] | None) -> int:
    """Failed approaches that still count against `ref`. People and creatures move: a failure recorded
    with them somewhere else (or replayed from a parent session, where no position is kept) is no
    evidence that they cannot be reached now (bb60 v15y: refused Chanel with a mapped 2,037 route).
    A failure at a locked door counts while the door is shut and still in the way: Orok gro-Ghoth unlocked his
    and walked past shara_after_014, who was told that he could not be reached.
    A walk that ended farther away than she stands now proves nothing for her here. Four failed on the deck of
    Old Bridge. Then Veyrala stood below it, 57 units from the box, and was told that it could not be reached.
    """
    stuck = getattr(session, "stuck_targets", None)
    n = stuck.get(ref, 0) if isinstance(stuck, dict) else 0
    if not n:
        return n
    where = (getattr(session, "stuck_where", None) or {}).get(ref) or []
    mover = kind in ("NPC_", "CREA")
    if mover and not pos:
        return 0
    here = [p for p in where if not mover or math.dist(p[:2], pos[:2]) <= MOVER_FAIL_RADIUS]
    past = {door for door in {p[3] for p in here if len(p) > 3 and p[3]} if _lets_by(session, door, pos)}
    now = (getattr(session, "cur", None) or {}).get("pos") if _in_sight(session, ref) else None
    return (len(here) if mover else n) - sum(
        1 for p in here if len(p) > 3 and p[3] in past or now and pos and len(p) > 4 and (
            math.dist(now[:3], pos[:3]) + FARTHER_FAIL < math.dist(p[4][:3], p[:3])))


def _in_sight(session: Any, ref: str) -> bool:
    """Whether the game tells of this thing here, so that the distance to it means something."""
    want = P.parse_hex_id(ref)
    return any(P.parse_hex_id(row.get("ref")) == want
               for row in (getattr(session, "cur", None) or {}).get("nearby") or ())


def reached(session: Any, ref: str) -> None:
    """She got there, so the walks that failed before prove nothing any more. Elara had just traded with
    Sergius Verus, and was told that he could not be reached."""
    for kept in (getattr(session, "stuck_targets", None), getattr(session, "stuck_where", None)):
        if isinstance(kept, dict):
            kept.pop(ref, None)
    world_memory(session).stuck_outdoors.pop(ref, None)


def failed_from_here(session: Any, obs: dict[str, Any], ref: str) -> int:
    """Failed walks to it that tell something about the way from here. Under the open sky there are many sides
    to come from. The castle stood between Veyrala and a cave by the sea. She swam 60 meters from it later on,
    and was sent back round the castle, as no way was to lead through that door any more."""
    count = (getattr(session, "stuck_targets", None) or {}).get(ref, 0)
    ended = world_memory(session).stuck_outdoors.get(ref, ())
    return count - sum(cell != P.parse_hex_id(obs.get("cell_id")) for cell in ended)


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


GET_UP_TRIES, GET_UP_WAITS = 3, 6
PASSIVE_TARGETS = (28, 30, 32)  # scenery and furniture: the use key passes them by, or gets her up


def _before(session: Any, ref: str | None, pos: list[float] | None) -> list[float] | None:
    """Where a walk to this thing ends: before a door. The door itself may hang between two floors, on the
    paths of neither, and then no gate on the way to it is known (AI-944)."""
    return pos and door_approach(session, ref) or pos


def go_to(session: Any, ref: str, *, open_gates: bool = True, following: bool = False,
          escape_from: set[str] | None = None) -> dict[str, Any]:
    """Walk to `ref` until it is the activate target; at a friendly person, put the weapon away (AI-348)."""
    if not following and (spot := levers.before(session, ref)):
        return levers.come(session, ref, travel(session, spot, escape_from=escape_from, within=levers.UPON))
    if not following and lava.sunk(session, session.cur, (_find(session.cur, ref) or {}).get("pos")):
        return {"outcome": "out_of_reach", "steps": 0, "frames": 0, "hint": lava.SUNK_HINT}
    if not following and sunken.gone(session, ref):
        return {"outcome": "out_of_reach", "steps": 0, "frames": 0, "hint": sunken.HINT}
    if not following and (burnt := lava.first(session)):
        return burnt

    def leg() -> dict[str, Any]:
        return _over_plates(
            session, (_find(session.cur, ref) or {}).get("pos"),
            lambda: _go_to(session, ref, open_gates=open_gates, following=following, escape_from=escape_from))

    result = leg() if following or escape_from is not None else trip.run(
        session, leg, lambda: _before(session, ref, (_find(session.cur, ref) or {}).get("pos")),
        lambda at: _travel(session, at), goal=ref)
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


class _ToThing(Walker):
    """The walk to something she wants to use, take or talk to: she may go round it for a look."""

    def __init__(self, session: Any, grid: Any, gates: _GateWalk, ref: str, *, doors: bool) -> None:
        super().__init__(session, grid, gates, ref)
        self.light = ui_memory(session).light_walk
        self.doors = doors  # whether to open one that is not on her path, when nothing else helps
        self.thing: dict[str, Any] = {}
        self.straight: list[float] | None = None  # the spot before a door that no path leads to
        self.routed = self.following = False
        self.walled = False  # the straight walk outdoors met a wall: from here on the paths lead there
        self.looked_round = self.tried_offset = self.held_off = self.laned = self.pushed = False
        self.tries: dict[str, int] = {}
        self.sees: sight.Sight | None = None  # from where the thing shows, once she has looked in vain

    def round_it(self, obs: dict[str, Any], thing: dict[str, Any], someone: bool = False) -> list[Any]:
        """The way to where it can be seen from."""
        self.sees = sight.of(self.session, obs, thing, eye_z(obs) - float(obs["pos"][2]), PICK_DIST)
        return _other_side(self.grid, obs["pos"], thing, self.avoid, someone, self.sees)

    def pitch(self, obs: dict[str, Any], aim: list[float], turn: float) -> float:
        thing = self.thing
        if self.points or aim is not thing["pos"] or self.depth is not None:
            return super().pitch(obs, aim, turn)
        if (up := self.comes_up(obs, thing["pos"])) is not None:
            return up
        pitch = swim_pitch(obs, thing["pos"], thing["dist"])
        return pitch if self.following else _view_on(obs, thing, turn, pitch)

    def at_it(self, obs: dict[str, Any]) -> bool:
        if self.looked_round and len(self.points) == 1 and _dist_xy(
                obs["pos"], self.points[0]) <= (
                WAYPOINT_ARRIVE if self.sees is None or self.sees(obs["pos"]) else ON_PATH):
            self.left_from = self.points.pop()  # something stands on the very spot: look from here
            self.held_off = self.sees is not None and self.sees(obs["pos"])
            self.gains.clear()
            return True
        if self.thing["type"] != "ACTI" or self.thing["dist"] > BLOCKED_REACH or self.following or (
                self.pushed or self.looked_round and self.points):  # on the way round it nobody looks
            return False
        # The fixture's own body stops us short of low_fixture_reach. Aim from here. The base of the Altar of
        # the Nine stops us 143 from its middle, and nat_01_zn never looked at it. Then from the other side:
        # crates kept onward_try_036 from a painting in Castle Chorrol.
        self.held_off = True
        self.gains.clear()
        return True

    def other_way(self, obs: dict[str, Any], goal: list[float]) -> bool:
        session, thing = self.session, self.thing
        if not getattr(session, "new_game", False):
            return False
        if not self.indoors:
            if self.routed or self.walled or self.grid is None or not _can_walk_path(obs):
                return False
            # shara_after_009 picked a plant 330 from Luther Broad's door and walked at the wall beside it
            # until the ladder ran out, twice. The street led round it in four corners.
            trip.because(session, "a wall in the way: plans a way round it", self.ref)
            self.walled, self.goal = True, None
            self.gains.clear()
            return True
        if not self.routed or self.points:
            return False
        if not self.tried_offset and not self.straight:
            self.tried_offset = True
            if offset := (_offset_approach(self.grid, obs["pos"], thing, self.avoid)
                          or self.round_it(obs, thing)):
                self.lay(obs, offset, thing["pos"])
                return True
        if thing["type"] == "DOOR" and self.straight and not self.laned and (
                lane := _lane(session, self.ref, self.straight)):
            self.laned = True
            self.lay(obs, lane, goal)
            return True
        return False

    def last_way(self, obs: dict[str, Any]) -> ActionResult | bool:
        gate = gate_to_open(self.session, obs, self.tries) if self.doors else None
        if gate is None or gate == self.ref:
            return False
        trip.because(self.session, "nothing else helped: opens the door in the way", gate)
        self.tries[gate] = self.tries.get(gate, 0) + 1
        opened = open_door(self.session, gate)
        self.spent(opened)
        self.gains.clear()
        self.rung = 0
        if opened["outcome"] == "locked_door":
            return self._end("locked_door", blocked_by=gate)
        return self._end(opened["outcome"]) if opened["outcome"] in ("menu_opened", "cell_changed") else True


def _go_to(session: Any, ref: str, *, open_gates: bool = True, following: bool = False,
           escape_from: set[str] | None = None) -> dict[str, Any]:
    """Walk to `ref` until it is the activate target. Returns {"outcome", "steps", "frames", ...}.

    `session.step(turnfile, kind)` runs one harness turn and returns the new shim observation.
    Outcomes: arrived, arrived_no_target, wrong_floor, stuck, lost, timeout, cell_changed, menu_opened,
    invalid_sample.
    """
    trip.because(session, "goes to it", ref)
    breath.sink(session, (_find(session.cur, ref) or {}).get("pos"))
    start_cell = session.cur.get("cell_id")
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
    initial = _find(obs, ref) or {}
    leader_anchor = initial.get("pos")
    leader_motion_frame = faded = beside = 0
    way = doorway(session, obs, ref, grid)
    approach = way or interaction_approach(session, ref, initial.get("type"), initial.get("pos"))
    levers.shut_off(session, approach or initial.get("pos"))
    door_anchor = _door_path_anchor(
        grid, initial["pos"], approach) if initial.get("type") == "DOOR" and not way else None
    approach_cleared = False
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
    looked_up = dived = False
    w = _ToThing(session, grid, gates, ref, doors=open_gates and not gates.nav)
    w.following = following
    replan_moved = REPLAN_REF_MOVED if w.indoors else REPLAN_REF_MOVED_OUT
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
            w.goal, w.left_from, w.points = paused["goal"], paused["from"], paused["remaining"]
            gates.realign = paused.get("realign") or []
            gates.align_until = paused.get("align_steps", 0)

    def plan(o: dict[str, Any], goal: list[float]) -> bool:
        if not w.plan(o, goal, shut_gates(session)):
            return False
        # A door pivot can be on another storey. Try the nearby landing directly before
        # committing to a long detour. If obstructed the normal replan can still take it.
        if (
            approach and not door_anchor and not w.round and w.replans == 1 and not w.walled
            and abs(o["pos"][2] - goal[2]) <= ARRIVE_DIST
        ):
            distance = _dist_xy(o["pos"], goal)
            if distance < OUTDOOR_ROUTE_MIN and any(
                _dist_xy(p, goal) > distance + 2 * PICK_DIST for p in w.points
            ):
                w.points = []
        return True

    def done(outcome: str, **extra: Any) -> dict[str, Any]:
        trip.because(session, None)
        last = extra.pop("_obs", None) or obs
        ent = _find(last, ref)
        if outcome == "stuck" and (alert := _too_heavy(last)):
            outcome, extra = "over_encumbered", {"hint": alert}
        elif outcome == "stuck" and "hint" not in extra and edges.stopped(session):
            extra["hint"] = edges.HINT
        elif outcome == "arrived_no_target" and w.indoors and ent and (
                chain := _behind_the_wall(session, last, ref, ent)):
            outcome, extra = "wrong_floor", {**extra, **chain}
        out = {"outcome": outcome, "steps": w.steps, "frames": w.frames, "unstuck": w.rung}
        if outcome == "arrived_no_target" and (high := _height(last, ent)):
            out["height"] = high
        ahead = w.points[0] if w.points else ent["pos"] if ent else None
        who = {r["ref"]: r["pos"] for r in in_the_way(last, ahead) if not r["hostile"] and r["ref"] != ref
               } if outcome == "stuck" and ahead else {}
        if outcome == "stuck" and ent and getattr(session, "new_game", False):
            session.failed_walk = dict(
                ref=ref, cell=start_cell, pos=obs["pos"], target=ent["pos"], seq=session.seq,
                **({"who": who} if who else {}),
            )
            if chain := ask.by_doors(session, last, ent):
                out.update(chain)  # it is on a part of this place that no walk from here reaches (AI-385)
        if who:
            out["hint"] = "Someone stands in the way. Give them a moment: wait 3000 ms, then try again."
        elif outcome == "stuck" and lava.stopped(session):
            out["hint"] = lava.AHEAD
        if outcome == "arrived":
            reached(session, ref)
        failed = not who and (outcome in ("stuck", "arrived_no_target", "locked_door", "gate_refused") or (
            outcome == "wrong_floor" and not w.indoors and "door_chain" not in extra))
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
                if not P.is_interior(last):
                    world_memory(session).stuck_outdoors.setdefault(ref, []).append(
                        P.parse_hex_id(last.get("cell_id")))
                if ent.get("pos") and isinstance(where := getattr(session, "stuck_where", None), dict):
                    door = extra.get("blocked_by") if outcome == "locked_door" else None
                    where.setdefault(ref, []).append([
                        *ent["pos"][:3], door, *([list(last["pos"][:3])] if last.get("pos") else [])])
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
            out["next"] = "You are at this door and it is under the crosshair: " + (
                "it is locked." if locked_target(last) else "activate it now.")
        if getattr(session, "new_game", False):
            barred = door_memory(session).barred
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
        if w.round:
            out["detour_around"] = sorted(w.round)
        if grid is not None:
            out["replans"] = w.replans
        if ent is not None:
            open_way = doorway(session, last, ref, grid)
            out["dist"] = round(_dist_xy(last["pos"], open_way) if open_way else ent["dist"])
            if (
                outcome == "timeout" and w.long and w.replans == 1 and w.points
                and initial.get("type") not in ("NPC_", "CREA")
                and w.goal and not w.exact and ent["pos"] == initial["pos"]
            ):
                out["route_progress"] = dict(
                    start=w.long, remaining=route_length(obs["pos"], w.points, w.goal),
                )
            if following and initial.get("pos"):
                out["leader_moved"] = round(_dist_xy(initial["pos"], ent["pos"]))
        out.update(extra)
        if outcome == "locked_door":
            out.setdefault("hint", locked_route(session, out.get("blocked_by")))
        return out


    confirms = 0
    previous = obs
    last_seen = initial.get("pos")
    while True:
        if carried := smashers.ride(session):
            w.spent(carried)
            obs = previous = session.cur
            w.again()
        gates.observe(obs)
        if getattr(session, "new_game", False):
            if w.steps and (hazard := danger.travel_hazard(previous, obs)) and not (
                hazard == "hp_drop"
                and (getattr(session, "_walk_under_fire", False) or trip.rushing(session)
                     or hurting.passing(session))
            ) and not (hazard == "fell" and _off_ledge(grid, previous, obs)):
                return done(hazard, **({"hint": FELL_HINT} if hazard == "fell" else {}))
            fetching = getattr(session, "_fetching", False)  # a weapon for bare hands (loot._walk_to)
            if w.steps and (risk := hazards.approaching(session, previous, obs)) and not (
                    fetching or trip.past(session, obs, risk)):
                if w.points and w.indoors and obs.get("cell_id") == start_cell:
                    session.paused_route = {
                        "ref": ref, "seq": session.seq, "cell": start_cell, "pos": list(obs["pos"]),
                        "goal": w.goal, "from": w.left_from, "remaining": w.points,
                        "realign": gates.realign, "align_steps": max(0, gates.align_until - w.steps),
                    }
                    return done(
                        "hazard_near", hazard=risk, route_paused=True, **hazards.advice(session, risk))
                return done("hazard_near", hazard=risk, **hazards.advice(session, risk))
            prior, previous = previous, obs
            if (met := locked_target(obs)) and met != ref:
                w.locks[met] = list(obs["pos"])
            if (block := _locked_passage(session, obs)) and block != ref:
                goal_entry = _find(obs, ref)
                if (
                    goal_entry
                    and block not in w.round
                    and not (goal_entry["type"] in ("NPC_", "CREA") and not goal_entry.get("dead")
                             and goal_entry["dist"] <= ARRIVE_DIST)  # there: `_aim` looks between the bars
                    and abs(P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0, goal_entry["pos"])) < 40
                    and _through(grid, obs["pos"], door_anchor or approach or goal_entry["pos"],
                                 (_find(obs, block) or goal_entry)["pos"], w.avoid)
                ):
                    remember_gate(session, obs)
                    if (lock_key(session, obs, block) or {}).get("carried"):
                        return done("locked_door", blocked_by=block)
                    goal = door_anchor or approach or goal_entry["pos"]
                    alt = near.path(session, grid, obs, goal, w.avoid, shut_gates(session))
                    if not alt or not alt.round:
                        return done("locked_door", blocked_by=block)
                    w.round.add(block)
                    w.locks[block] = list(obs["pos"])
                    trip.another_way(session)
                    w.points, w.goal, w.left_from = alt.points, list(goal), list(obs["pos"])
                    w.replans += 1
                    w.gains.clear()
            if w.steps and watch and obs.get("mode") == 1:
                if seen := engagement.first_contact(session, obs, contacts, prior):
                    return done("hostile_near", hostile=seen, hint=engagement.CONTACT_HINT)
                if not following and (guard := engagement.flare_target(session, obs, prior)):
                    extra_steps, extra_frames = engagement.flare_pull(session, guard)
                    w.steps += extra_steps
                    w.frames += extra_frames
                    obs = session.cur
                    w.gains.clear()
                    continue
            if w.steps and not following and (news := trip.heed(session, obs, w.left(obs), w.goal)):
                return done(**news)
            if w.steps and w.points and not w.exact and trip.new_traps(session, obs, grid):
                w.goal = None
            if (
                w.steps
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
                obs = w.step(P.TurnFile(session.seq, 10, False), "watch")
                continue
            faded = 0
            if _entered_other_space(obs, start_cell, w.indoors):
                return done("cell_changed")
            if breath.ends(session, obs):  # Urzara followed a swimmer down and drowned
                w.spent(surface(session))
                return done("low_breath", hint=breath.CAME_UP)
            obs = session.cur  # she may have cast something to breathe there
            leader = _find(obs, ref)
            if not leader:
                return done("lost")
            if leader["type"] not in ("NPC_", "CREA") or leader["dead"] != 0 or leader["hostile"] != 0:
                return done("unsuitable_leader")
            if _hostiles(obs, HOSTILE_NEAR):
                return done("hostile_near")
            if w.steps and not obs.get("frames_run"):
                return done("invalid_sample")
            if _dist_xy(leader_anchor, leader["pos"]) >= 30:
                leader_motion_frame, leader_anchor, beside = w.frames, leader["pos"], 0
            remaining = FOLLOW_FRAMES - w.frames
            if remaining < STEP_FRAMES:
                return done("followed" if leader_motion_frame else "stationary")
            still = w.frames - leader_motion_frame
            level = abs(obs["pos"][2] - leader["pos"][2]) <= PICK_DIST
            if level and leader["dist"] < BEHIND and (beside >= STAND_BESIDE or still >= 2 * LEADER_WAITS):
                return done("stationary")
            if level and leader["dist"] < (BEHIND if still < GUIDE_LOOKS_BACK else BESIDE):
                if off := smashers.aside(session):  # no place to wait for anybody
                    w.spent({**off, "frames": max(1, off["frames"])})
                    obs = previous = session.cur
                    w.again()
                    if off["off_plate"]:
                        continue
                obs = w.step(P.TurnFile(session.seq, min(30, remaining), False), "watch")
                beside += int(obs.get("frames_run", 0)) if leader["dist"] < BESIDE else 0
                w.gains.clear()
                continue
        elif _target_ref(obs) == ref:
            # A floating corpse drifts: hold still a moment and see that the crosshair is still on it.
            if confirms >= CONFIRM_MAX:
                return done("arrived")
            obs = w.step(P.TurnFile(session.seq, CONFIRM_FRAMES, False), "confirm")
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
                return _aim(session, ref, obs, w.steps, w.frames, done)
            continue
        if w.steps and _entered_other_space(obs, start_cell, w.indoors):
            return done("cell_changed")
        if w.steps and (why := interrupted(obs)):
            return done(why)
        if w.steps and escape_from is not None and (pause := _escape_pause(obs, escape_from, w.frames)):
            return done("escape_reassess", **pause)
        budget = getattr(session, "walk_frames", None) or MAX_FRAMES
        # Opening a gate can take the last frames: try the way through before giving up. Never let a
        # succession of doors extend the walk without end.
        through = min(2 * MAX_FRAMES, w.gate_at + 3 * P.SHIM_FPS) if w.gate_at else 0
        if not following and w.frames >= max(through, 3 * budget if w.round else budget):
            return done("timeout")
        if watch and not following and (pause := _travel_pause(session, obs)):
            since = obs.get("world_frame")
            obs = session.step(P.TurnFile(session.seq, pause[0], False), pause[1])
            trip.waited(session, since)
            w.steps += 1
            w.frames += max(1, int(obs.get("frames_run", 0)))
            w.gains.clear()
            continue
        ent = _find(obs, ref)
        if ent is None:
            # A door goes out of sight on a long way round. One stands before it where one always did, and
            # what is drawn may hang a floor higher: Veyra ended under the bridge of Castle Skingrad for that.
            spot = approach or last_seen
            return done("lost", **({"last_seen": [round(v, 1) for v in spot[:3]]} if spot else {}))
        last_seen = ent["pos"]
        d = ent["dist"]
        now_open = doorway(session, obs, ref, grid)
        if bool(now_open) != bool(way):  # someone opened or shut it on the way
            approach = now_open or interaction_approach(session, ref, ent["type"], ent["pos"])
            door_anchor = None if now_open else _door_path_anchor(grid, ent["pos"], approach)
            approach_cleared, w.goal = False, None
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
        # Outdoors somebody may stand on a wall, and the way up may pass right below. In Vitharn it goes on
        # for 2,000 units from there, round by a ramp, and lab_rise2 stopped at the foot of the wall.
        way_goes_on = (
            ent["type"] in ("NPC_", "CREA") and bool(w.points) and not swims(obs)
            and abs(obs["pos"][2] - ent["pos"][2]) >= OFF_LEVEL
            and abs(w.points[-1][2] - ent["pos"][2]) < OFF_LEVEL)
        # Outdoors the game's data says where one stands before a load door, and a roof or a terrace may lie
        # over it. All but 7 of 3,904 arrivals were within 150 of that height.
        other_floor = (
            (w.indoors or out_of_height or way_goes_on or ent["type"] == "DOOR" and approach and not way)
            and getattr(session, "new_game", False)
            and landing is not None and abs(obs["pos"][2] - landing[2]) > PICK_DIST
        )
        if other_floor and d <= ARRIVE_DIST and not dived and swims(obs) and (w.held_off or not w.points):
            dived = True  # in the water it is no other floor, only another depth
            trip.because(session, "it is deeper in the water: dives", ref)
            obs, sunk, spent = _dive(session, landing)
            w.spent({"steps": sunk, "frames": spent})
            if why := interrupted(obs):
                return done(why)
            w.held_off, w.goal = False, None
            w.gains.clear()
            continue
        at_anchor = (
            door_anchor and _dist_xy(obs["pos"], door_anchor) <= WAYPOINT_ARRIVE / 3
            and abs(obs["pos"][2] - door_anchor[2]) <= TRAVEL_Z_TOL / 2
        )
        # On the way round a thing she is within reach of it all the time, and would look again from where she
        # has just looked in vain.
        if not following and not way and not (w.looked_round and w.points) and (
            w.held_off or (at_anchor and d <= PICK_DIST)
            or (not door_anchor and d <= low_fixture_reach(obs, ent) and not other_floor)
        ):
            short, w.held_off = w.held_off and d > PICK_DIST and not w.pushed, False
            if _submerged(obs):
                for swim, to in ((_to_depth, (landing or ent["pos"])[2]), (_swim_up_to, ref)):
                    obs, sunk, spent = swim(session, to)
                    w.spent({"steps": sunk, "frames": spent})
                if why := interrupted(obs):
                    return done(why)
            result = _aim(session, ref, obs, w.steps, w.frames, done, hidden=w.looked_round or w.pushed)
            if (
                result["outcome"] == "arrived_no_target" and not dived and swims(session.cur)
                and (points := dive.way(session, session.cur, landing or ent["pos"]))
            ):
                # A roof can lie between them.
                dived = True
                trip.because(session, "could not see it from there: swims round to it", ref)
                obs, sunk, spent = dive.along(session, points)
                w.frames, w.steps = result["frames"] + spent, result["steps"] + sunk
                if why := interrupted(obs):
                    return done(why)
                w.gains.clear()
                continue
            if (
                # life_01_015 stood in the foot of a staircase, where every look ends at the stairs. A
                # guild member in the way had already cost it the one detour of this walk.
                result["outcome"] != "arrived_no_target" or w.looked_round or not w.indoors
                or not getattr(session, "new_game", False) or approach and ent["type"] == "DOOR"
                or not (side := w.round_it(session.cur, ent, _someone_before(session.cur, ref)))
            ):
                if short and result["outcome"] == "arrived_no_target":
                    # Not its own body but a low rim held batch1_neutral_025 off the Sigil Stone, 207 away.
                    # She looked at it from there four times, and the next session stepped across (AI-786).
                    trip.because(session, "out of reach from here: tries to get closer", ref)
                    w.pushed, obs = True, session.cur
                    w.frames, w.steps = result["frames"], result["steps"]
                    w.gains.clear()
                    continue
                if result["outcome"] == "arrived_no_target" and not w.pushed:
                    trip.because(session, "not seen from here: if it lies in the floor, steps up to it", ref)
                    more, spent = _up_to_hatch(session, ent, grid)
                    if more:
                        w.pushed, obs = True, session.cur
                        w.frames, w.steps = result["frames"] + spent, result["steps"] + more
                        w.gains.clear()
                        continue
                return result
            trip.because(session, "could not see it from there: goes round to its other side", ref)
            # A pillar hid a Push Block in Nornal from the spot set to press it from, too (AI-1207).
            w.looked_round = w.tried_offset = w.strict = approach_cleared = True
            obs = session.cur
            w.frames, w.steps = result["frames"], result["steps"]
            w.lay(obs, side, ent["pos"])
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
            w.goal = list(ent["pos"]) if d <= 2 * PICK_DIST else None
            w.left_from, w.points = None, []
            w.gains.clear()
        if (
            approach and not door_anchor and not approach_cleared
            and _dist_xy(obs["pos"], approach) > WAYPOINT_ARRIVE
        ):
            aim = approach
        # The last corner can lie inside the radius at which we would start a direct walk.
        # Finish the existing approach to fixed scenery. Never chase a moving actor's old route.
        on_path = bool(w.points) and ent["type"] not in ("NPC_", "CREA")
        routed = (
            grid is not None
            and obs.get("pos")
            and (w.indoors or w.exact and w.points or (
                (door_anchor or d > OUTDOOR_ROUTE_MIN or on_path or w.walled or other_floor)
                and not near.in_a_lake(session, obs, door_anchor or ent["pos"])
            ))
        )
        if routed:
            goal = door_anchor or (approach if not approach_cleared else None) or ent["pos"]
            # On another terrace of a plane of Oblivion (AI-568). It was asked for doors only, and rt_life_21
            # set out for Farwil Indarys over the rocks once more, though two caves lead to him (AI-645).
            # Under a roof only a great height tells: the path data may have a gap where the floor has none.
            # rt_shara_39 pushed at a wall for 11 seconds below a door 680 units up (AI-653).
            apart = abs(goal[2] - obs["pos"][2]) > floorroute.LAND_DZ if w.indoors else (
                ent["type"] == "DOOR" or d > floorroute.OTHER_LEVEL)
            if w.goal is None and apart and ask.apart(session, obs) and (
                    chain := ask.by_doors(session, obs, ent)):
                return done("wrong_floor", **chain)
            if w.goal is None or _dist_xy(w.goal, goal) > replan_moved:
                if not plan(obs, goal):
                    if w.indoors and (chain := ask.by_doors(session, obs, ent)):
                        return done("wrong_floor", **chain)
                    return done("no_safe_route", hint=near.UNSAFE)
            if ride := w.carried():
                if ride is not True:
                    return done(**ride.detail)
                obs = previous = session.cur
                continue
            w.advance(obs)
            aim = w.aim(obs, aim)
        else:
            w.points, w.left_from, w.goal = [], None, None
        if other_floor and out_of_height and d <= ARRIVE_DIST and not w.points and not looked_up:
            looked_up, w.goal = True, None  # where she set out no path may have been near
            continue
        if other_floor and d <= ARRIVE_DIST and not w.points:
            # A shelf can sit above the reach measured from the feet. Only
            # look for a live pick when no mapped landing or stair route remains.
            if (
                ent["type"] in P.ITEM_TYPES and approach is None
                and math.hypot(d, ent["pos"][2] - eye_z(obs)) <= PICK_DIST
            ):
                result = _aim(session, ref, obs, w.steps, w.frames, done)
                if (
                    result["outcome"] == "arrived_no_target" and not w.tried_offset
                    and (session.cur.get("target") or {}).get("form_type") == 28
                    and (offset := _offset_approach(grid, session.cur["pos"], ent, w.avoid, occluded=True))
                ):
                    trip.because(session, "something hides it: goes to another spot before it", ref)
                    w.tried_offset, obs = True, session.cur
                    w.frames, w.steps = result["frames"], result["steps"]
                    w.lay(obs, offset, ent["pos"])
                    continue
                return result
            if ent["type"] == "DOOR" and math.hypot(d, ent["pos"][2] - eye_z(obs)) <= BLOCKED_REACH:
                # Its sill can be in reach where its floor is not. Elara swam in the lava below the door out,
                # had it under the crosshair twice in passing, and burned there (AI-806).
                result = _aim(session, ref, obs, w.steps, w.frames, done)
                if result["outcome"] != "arrived_no_target":
                    return result
                obs, w.frames, w.steps = session.cur, result["frames"], result["steps"]
            if w.leaves_the_path(ent["pos"]):
                obs = session.cur
                continue
            dz = round(landing[2] - obs["pos"][2])
            if w.indoors and out_of_height and dz > 0 and ent["type"] in ("ACTI", "CONT"):
                return _aim(session, ref, obs, w.steps, w.frames, done)  # no way leads higher: it hangs there
            return done("wrong_floor", approach_dz=dz, **(
                (ask.by_doors(session, obs, ent) or {}) if w.indoors else
                {"hint": HEIGHT_HINT.format(abs(dz), "above" if dz > 0 else "below")}))
        w.thing, w.routed = ent, bool(routed)
        w.straight = None if door_anchor or approach_cleared else approach
        if end := w.go_on(obs, aim, w.goal or aim):
            return done(**end.detail)
        obs = session.cur


# ---- senses v3 skills (spec section 16) ----

AFLOAT_REACH, AFLOAT_STILL = PICK_DIST - 40.0, 3  # units from her eyes; steps that bring her no nearer
CEILING_STEPS = 4
RISE = 5.0  # units in a step of `surface`: less is a ceiling
STRAIGHT_DOWN, DEPTH_STEPS = 85.0, 12  # degrees; steps at most
MARKER_ARRIVE = 300.0  # xy units: a marker stands on a creature that moves; close enough to see it in nearby
ARRIVED_IDLE_FRAMES = 3 * P.SHIM_FPS  # go_to a marker already reached: wait this long instead
HOSTILE_NEAR = 450.0
LOW_BREATH_PCT = 30
TRAVEL_MAX_FRAMES = 120 * P.SHIM_FPS
HP_DROP_FRAC = 0.25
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


def locked_route(session: Any, ref: str | None) -> str:
    """What a walk says that a locked door ended: its key and where that lies, if the game's data tells."""
    from vibqa.play import locks

    return locks.bars_the_way(session, ref) or LOCKED_ROUTE_HINT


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


def level_move(obs: dict[str, Any], turn: P.TurnFile) -> P.TurnFile:
    """Recenter before a manual move, retaining the requested key duration and heading."""
    pitch = level_pitch(obs)
    if not pitch:
        return turn
    correction, n = _mouse_lines(*P.look_counts(0, pitch))
    shifted = [f"{_frame_of(line) + n} {line.split(' ', 1)[1]}" for line in turn.lines]
    return P.TurnFile(turn.seq, turn.frames + n, turn.stop_on_target, correction + shifted)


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


def door_approach(session: Any, ref: str | None) -> list[float] | None:
    """Where the game sets the player down coming out through `ref`'s paired door (esm_names): walkable,
    just in front of `ref` on the side the player uses it from. None when unknown."""
    p = _set_down(session, ref)
    return list(p[:3]) if p else None


def _set_down(session: Any, ref: str | None) -> Any:
    """That place with the way one looks there. Of two doors that have each other's, the right one. A place
    far from the door, in another room even, is not in front of it. The game never sets anyone down there."""
    idx = getattr(session, "names_index", None)
    if not ref or idx is None:
        return None
    doors = getattr(getattr(session, "world", None), "_by_ref", None)
    door = doors.get(P.parse_hex_id(ref)) if isinstance(doors, dict) else None
    if stand := getattr(door, "stand", None):
        return stand
    down, at = (getattr(idx, "door_approach", None) or {}).get(ref), getattr(door, "pos", None)
    return None if down and at and math.dist(down[:2], at[:2]) > esm_names.CROSSED else down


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


def stands_open(session: Any, ref: str) -> bool:
    """Whether a gate has swung all the way: while it swings its leaf is still in the way."""
    return _open_state(session, ref) == 1


DOOR_HALF_WIDTH = 0.7  # of the drawn radius, which also spans the height


def shut_door_between(
    session: Any, obs: dict[str, Any], goal: list[float], reach: float = GATE_REACH,
) -> str | None:
    """The shut swing door that stands across the straight line to `goal`, within `reach` of us, or None.

    From where the door is drawn: its reference sits on the hinge or above the frame, 200 units off. A tall
    one in a deep frame has its middle behind her once she stands at it, and there the crosshair says it.
    batch1_knight_180 stood like that before a door of Milchar, in five attacks on the Elytra behind it."""
    pos, found = obs.get("pos"), []
    if not pos or not goal:
        return None
    before = _target_ref(obs) if abs(
        P.bearing_deg(pos, P.yaw_deg_of(obs) or 0.0, goal)) <= WALK_MAX_BEARING else None
    dx, dy = goal[0] - pos[0], goal[1] - pos[1]
    length = math.hypot(dx, dy)
    for row in obs.get("nearby") or ():
        mid, rad, ref = row.get("mid"), row.get("rad"), P.fmt_id(P.parse_hex_id(row.get("ref")))
        if (row.get("ft") != 24 or row.get("open_state") != 3 or not mid or not rad or not ref or length < 1.0
                or is_load_door(session, ref)):
            continue
        ox, oy = mid[0] - pos[0], mid[1] - pos[1]
        along, off = (ox * dx + oy * dy) / length, abs(ox * dy - oy * dx) / length
        ahead = along > 0.0 or ref == before and row.get("pos") and _dist_xy(pos, row["pos"]) < length
        across = off <= DOOR_HALF_WIDTH * rad and abs(mid[2] - pos[2]) <= rad
        if ahead and across and along < min(length, reach) and not leaves.same_side(
                getattr(session, "door_leaves", None), row, door_rot(session, ref), pos, goal):
            found.append((along, ref))
    return min(found)[1] if found else None


def shut_door_on_the_way(session: Any, obs: dict[str, Any], goal: list[float]) -> str | None:
    """A shut swing door that the way to `goal` leads through. The gate of the armory of Vitharn is drawn 280
    above its doorway and to the side of it, so its own spot counts as well."""
    way = near.path(session, nav_for(session, obs), obs, goal, (), shut_gates(session))
    between = way.points if way else []
    for row in P.nearby_raw(obs):
        if row["type"] == "DOOR" and gate_seen(session, row["ref"]) == "shut" and not is_load_door(
                session, row["ref"]) and near.leads_through(obs["pos"], between, goal, row["pos"]):
            return row["ref"]
    points = [obs["pos"], *between, goal]
    unseen = {**obs, "target": None}  # the crosshair speaks for where she stands, not for the way ahead
    return next((door for a, b in zip(points, points[1:], strict=False)
                 if (door := shut_door_between(session, {**unseen, "pos": a}, b, math.inf))), None)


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
    if ref and door_memory(session).blocked_open.get(ref):
        return (
            "not passable from here: it stopped you even after you had opened it, so the gate is not "
            "what blocks you (a step, a ledge or its open leaf). Do not activate it again; take another "
            "route or exit."
        )
    if not is_load_door(session, ref) and (seen := gate_seen(session, ref)):
        if seen == "shut":
            if _locked_now(session.cur, ref):
                key = lock_hint(session, session.cur, ref) or {}
                name = f" ({key['name']})" if key else ""
                return "shut and locked: " + (
                    f"you carry its key{name}, activate it." if key.get("carried") else
                    f"it takes its key{name}, a lockpick or a spell.")
            return "shut: activate it once, then walk through."
        goal = door_memory(session).barred.get(ref)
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
            blocked = door_memory(session).blocked_open
            blocked[bumped] = blocked.get(bumped, 0) + 1
        known[bumped] = "shut"
    gate = gate_toggled(session, before, after, compiled)
    toggles = getattr(session, "gate_toggles", None)
    if not gate or not isinstance(toggles, dict):
        return
    toggles[gate] = toggles.get(gate, 0) + 1
    if isinstance(known, dict) and gate in known:
        known[gate] = "open" if known[gate] == "shut" else "shut"
    if gate_state(session, gate) != "shut":
        place_changed(session, after, GATE_CLEARS_WITHIN)


def place_changed(session: Any, obs: dict[str, Any], within: float = math.inf) -> None:
    """Something moved here that can open a way: walks that failed before it prove nothing any more. The fire
    before the Shield of the Crusader was out, and three failures from before kept Veyra from going there."""
    walks = world_memory(session)
    for kept in (walks.footings, walks.strayed, walks.held_up):
        kept[:] = [row for row in kept if obs.get("cell_id") not in row]
    stuck = getattr(session, "stuck_targets", None)
    here = {r["ref"] for r in P.nearby_raw(obs) if r["dist"] <= within} if isinstance(stuck, dict) else ()
    for ref in [r for r in stuck if r in here] if here else ():
        reached(session, ref)


def locked_target(obs: dict[str, Any]) -> str | None:
    """The *current* door prompt. An older failure must not veto a newly opened route, and nor does the word
    that is still on the screen for a moment after somebody has opened the door, nor a lock that goes when
    she uses the door (`levers.observe_live` marks it)."""
    target = obs.get("target") or {}
    if target.get("form_type") != 24 or not any(
            str(line).strip().casefold() in P.LOCK_PROMPTS for line in obs.get("hud") or ()):
        return None
    ref = _target_ref(obs)
    return None if _state_in(obs, ref) in (1, 2) or any(
        row.get("opens_by_use") and P.fmt_id(P.parse_hex_id(row.get("ref"))) == ref
        for row in obs.get("nearby") or ()) else ref


PROMPT_FRAMES = 120  # the word for its lock has come up to 77 frames after the door was in view


def no_lock_on(session: Any, obs: dict[str, Any], target: dict[str, Any]) -> bool:
    """Whether the door before her, for which the game shows no lock, has none. The word may only not be there
    yet: after the lockpick menu batch1_neutral_093 took the Very Hard gate for open, and was sent to it as
    the way out of the fight in which it died (AI-873)."""
    ref, frame = target["ref"], obs.get("world_frame")
    since = ui_memory(session).no_prompt
    first = since.get(ref, frame)
    since.clear()
    if ref not in combat_memory(session).keyed_doors or _open_state(session, ref) in (1, 2):
        return True
    names = f"{target.get('name')} {target.get('leads_to')}".casefold()
    if any(str(line).strip() and str(line).strip().casefold() in names for line in obs.get("hud") or ()):
        return True  # it shows where the door leads
    if type(frame) is not int or frame - first >= PROMPT_FRAMES:
        return True
    since[ref] = first
    return False


def seen_locked(session: Any, obs: dict[str, Any], ref: str) -> bool:
    """A door she has found locked and carries no key for."""
    return not (lock_key(session, obs, ref) or {}).get("carried") and (
        ref in combat_memory(session).keyed_doors or locked_target(obs) == ref)


def shut_to_her(session: Any, obs: dict[str, Any], ref: str) -> bool:
    """A door that is locked and that she carries no key for. It is no way out of a fight.

    life_01_036 stood at the farm with four goblins. The nearest door was the locked farmhouse, and each of
    four fights ended with a walk to it and the lockpick menu, after two blows in all (AI-467).

    The game tells the lock of each door nearby, and its key. Only without its word does it count what she
    has seen at the door: Veyrala fled from the Gatekeeper to the gate that stays shut until it is dead."""
    told = next((e for e in obs.get("nearby") or () if P.fmt_id(P.parse_hex_id(e.get("ref"))) == ref), {})
    if told.get("locked") not in (0, 1) or told.get("opens_by_use"):
        return seen_locked(session, obs, ref)
    key = P.fmt_id(P.parse_hex_id(told.get("key")))
    return told["locked"] == 1 and not (key and _key_status(session, obs, key)["carried"])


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
    """Walk or swim to compass marker `marker`, which moves with its creature. Ends `arrived` beside it,
    `at_door` with the crosshair on the load door it lies behind, `marker_gone`, `already_here` (after a wait
    of 3 s) when it starts within reach, or as `travel` ends."""
    from vibqa.play import v3 as V3

    rows = V3.markers_raw(session.cur)
    row = want = rows[marker] if 0 <= marker < len(rows) else None
    steps = frames = 0

    def done(outcome: str, **extra: Any) -> dict[str, Any]:
        here = session.cur.get("pos")
        at = {"dist": round(_dist_xy(here, row["pos"]))} if row and here else {}
        return {"replans": 0, **extra, "outcome": outcome, "steps": steps, "frames": frames, **at}

    while row is not None:
        if row.get("door"):
            walk = go_to(session, row["door"])
            outcome = {"arrived": "at_door", "menu_opened": "menu_opened", "cell_changed": "cell_changed",
                       "invalid_sample": "invalid_sample"}.get(walk["outcome"], "door_" + walk["outcome"])
            steps, frames = steps + walk["steps"], frames + walk["frames"]
            return done(outcome, door=row["door"])
        if _dist_xy(session.cur["pos"], row["pos"]) <= MARKER_ARRIVE:
            if steps:
                return done("arrived")
            # Let game time pass: quest scripts run every few seconds, and a marker moves on only when one
            # has. Head above water first.
            if _body(session.cur).get("underwater") == 1:
                up = surface(session)
                steps, frames = up["steps"], up["frames"]
                if up["outcome"] != "surfaced":
                    return done(up["outcome"])
            obs = session.step(P.TurnFile(session.seq, ARRIVED_IDLE_FRAMES, False), "idle")
            frames += int(obs.get("frames_run", 0))
            return done("already_here")
        height = row["pos"][2] if len(row["pos"]) > 2 else session.cur["pos"][2]
        walk = _travel(session, [*row["pos"][:2], height], within=MARKER_ARRIVE)
        steps, frames = steps + walk["steps"], frames + walk["frames"]
        if walk["outcome"] != "arrived" or frames >= TRAVEL_MAX_FRAMES or not walk["steps"]:
            return done(**walk) if walk["outcome"] != "arrived" else done("timeout")
        row = next((r for r in V3.markers_raw(session.cur) if want["target"] in (None, r["target"])), None)
    return done("marker_gone")


def _remember_fall(session: Any, cell: Any, *points: Any) -> None:
    """AI-345: DeepSeek `20261219_213635_4b59` (Grayrock Cave, t45-t54) walked one route to a bedroll five
    times; each time it climbed a loop and walked off the same ledge back down beside its start. Keep the
    waypoint the walk left from and the spot the fall began out of later plans in this place."""
    if not getattr(session, "new_game", False):
        return
    spots = getattr(session, "fall_spots", None)
    if not isinstance(spots, dict):
        spots = {}
        try:
            session.fall_spots = spots
        except AttributeError:
            return
    row = spots.setdefault(fall_place(session, cell), [])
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
    return trip.run(session, leg, lambda: _before(session, door, pos), goal=door)


def _travel(session: Any, pos: list[float], *, door: str | None = None,
            escape_from: set[str] | None = None, within: float = ARRIVE_DIST) -> dict[str, Any]:
    from vibqa.play import navguide  # navguide imports this module

    trip.because(session, "on the way", door)
    # AI-352: a caster can attack well outside HOSTILE_NEAR. Offer a decision once, then
    # allow deliberate repositioning even while the same attacker is still alive.
    rushing = trip.rushing(session)
    guard_route = (getattr(session, "goal", None) or {}).get("finish_targets") and not rushing
    known = set(attackers.outstanding(session)) if guard_route else set()
    watch = engagement.enabled(session) and not (getattr(session, "_walk_under_fire", False) or rushing)
    contacts = engagement.contacts(session.cur) if watch else set()
    put = sheathe_if_peaceful(session)  # AI-348: walking among people, weapon away
    obs = session.cur
    goal = door_approach(session, door) if door else None
    if goal is None:
        goal = pos
    if len(goal) != 3 or not all(isinstance(v, (float, int)) and math.isfinite(v) for v in goal):
        return {"outcome": "invalid_goal", "steps": 0, "frames": 0, "dist": None}
    if breath.sink(session, goal):
        obs = session.cur
    start_cell = obs.get("cell_id")
    hp0 = obs.get("hp")
    near0 = _hostiles(obs, HOSTILE_NEAR) | getattr(session, "_running_from", set())
    grid = nav_for(session, obs)
    hazards.prepare(session, obs, grid)
    levers.shut_off(session, goal)
    gates = _GateWalk(session, door)
    # AI-345: the edges a walk here fell off before stay out of every plan in this place.
    falls = (getattr(session, "fall_spots", None) or {}).get(fall_place(session, start_cell), ())
    w = Walker(session, grid, gates, door, [list(q) for q in falls])
    w.light = ui_memory(session).light_walk
    w.spent(put or {})
    close, pace, dived = 0, CLOSE_PACE, False
    previous = obs

    def done(outcome: str, **extra: Any) -> dict[str, Any]:
        trip.because(session, None)
        p = obs.get("pos")
        valid = (
            isinstance(p, (list, tuple))
            and len(p) >= 3
            and all(isinstance(v, (int, float)) and math.isfinite(v) for v in p[:3])
        )
        if outcome == "stuck" and (alert := _too_heavy(obs)):
            outcome, extra = "over_encumbered", {"hint": alert}
        if outcome == "locked_door":
            extra.setdefault("hint", locked_route(session, extra.get("blocked_by")))
        if outcome == "timeout" and valid and w.long and w.replans == 1 and w.points:
            extra["route_progress"] = dict(start=w.long, remaining=route_length(p, w.points, goal))
        return {
            "outcome": outcome,
            "steps": w.steps,
            "frames": w.frames,
            "dist": round(_dist_xy(p, goal)) if valid else None,
            "replans": w.replans,
            **gates.summary(obs),
            **extra,
        }

    while True:
        if carried := smashers.ride(session):
            w.spent(carried)
            obs = previous = session.cur
            hp0 = obs.get("hp")
            w.again()
        gates.observe(obs)
        if (met := locked_target(obs)) and met != door and obs.get("pos"):
            w.locks[met] = list(obs["pos"])
        if w.steps and _entered_other_space(obs, start_cell, w.indoors):
            return done("cell_changed")
        if why := interrupted(obs):
            return done(why)
        if int(obs.get("mode", 1)) != 1:
            return done("menu_opened")
        if w.steps and getattr(session, "new_game", False):
            if (hazard := danger.travel_hazard(previous, obs)) and not (
                    hazard == "fell" and (_off_ledge(grid, previous, obs) or w.no_fall(obs))):
                if hazard == "fell":
                    _remember_fall(session, start_cell, w.left_from, previous.get("pos"))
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
                hp < hp0 * (1 - HP_DROP_FRAC)) and not traps.paying(session, w.left(obs), w.goal):
            return done("hp_drop")
        if watch and (seen := engagement.first_contact(session, obs, contacts, prior)):
            return done("hostile_near", hostile=seen, hint=engagement.CONTACT_HINT)
        if watch and (guard := engagement.flare_target(session, obs, prior)):
            extra_steps, extra_frames = engagement.flare_pull(session, guard)
            w.spent({"steps": extra_steps, "frames": extra_frames})
            obs = session.cur
            w.gains.clear()
            continue
        if w.steps and (news := trip.heed(session, obs, w.left(obs), w.goal)):
            return done(**news)
        if w.steps and w.points and trip.new_traps(session, obs, grid):
            w.goal = None
        if guard_route and (threats := set(attackers.outstanding(session)) - known):
            return done(
                "hostile_near", hostile=sorted(threats)[0],
                hint="An enemy just attacked. Fight it if it bars your way or keeps after you, then go on.",
            )
        new = _hostiles(obs, HOSTILE_NEAR) - near0
        if new and not rushing:
            return done("hostile_near", hostile=sorted(new)[0])
        if breath.ends(session, obs, left=w.left(obs)):
            return done("low_breath")
        d = _dist_xy(p, goal)
        if d <= within and abs(p[2] - goal[2]) <= TRAVEL_Z_TOL:
            return done("at_door" if door else "arrived", **({"door": door} if door else {}))
        if w.steps and escape_from is not None and (pause := _escape_pause(obs, escape_from, w.frames)):
            return done("escape_reassess", **pause)
        if max(w.frames, w.steps) >= max(TRAVEL_MAX_FRAMES, getattr(session, "walk_frames", None) or 0):
            return done("timeout")
        if watch and (pause := _travel_pause(session, obs)):
            since = obs.get("world_frame")
            obs = session.step(P.TurnFile(session.seq, pause[0], False), pause[1])
            trip.waited(session, since)
            w.steps += 1
            w.frames += max(1, int(obs.get("frames_run", 0)))
            w.gains.clear()
            continue
        if w.goal is None and not w.plan(obs, goal, shut_gates(session)):
            chain = ask.by_doors(session, obs, {"ref": door, "pos": goal}) if w.indoors else None
            return done("wrong_floor", **chain) if chain else done(
                "no_safe_route", dz=round(goal[2] - p[2]), hint=near.UNSAFE)
        if ride := w.carried():
            if ride is not True:
                return done(**ride.detail)
            obs = previous = session.cur
            continue
        w.advance(obs)
        if d <= ARRIVE_DIST and abs(p[2] - goal[2]) > TRAVEL_Z_TOL and not w.points:
            if swims(obs) and not dived:
                dived = True
                obs, sunk, spent = _dive(session, goal)
                w.spent({"steps": sunk, "frames": spent})
                w.gains.clear()
                if why := interrupted(obs):
                    return done(why)
                continue
            if w.leaves_the_path(goal):
                obs = previous = session.cur
                continue
            chain = ask.by_doors(session, obs, {"ref": door, "pos": goal})
            return done("wrong_floor", **(chain or {}))
        aim = w.aim(obs, goal)
        if navguide.crosses_shaft(obs, list(p), aim):
            # sig_c84 log turn 9452: on a bare ledge under the upper ring, with no route off it, this walked
            # straight at a door across the open shaft and fell 5000 units with every attacker dead.
            return done("no_safe_route", hint=ACROSS_SHAFT)
        if within < ARRIVE_DIST and not w.points and d <= CLOSE and not swimming(obs):
            close += 1
            if close > CLOSE_TRIES:
                return done("stuck")
            tf = close_step(session.seq, P.bearing_deg(list(p), P.yaw_deg_of(obs) or 0.0, aim), d, pace)
            obs = w.step(tf, "walk")
            walked = tf.frames - 3 - (len(tf.lines) - 2)  # the rest is the turn and the letting go
            if (moved := _dist_xy(p, obs.get("pos") or p)) > 4:
                pace = max(1.0, min(8.0, moved / max(1, walked)))
            w.gains.clear()
            continue
        if end := w.go_on(obs, aim, goal):
            return done(**end.detail)
        obs = session.cur


NO_AIR = ("There is a ceiling above you and no air under it. Do not surface here again. Leave at once: go_to "
          "way_out, or back the way you came.")


def _nearest_way_out(session: Any, obs: dict[str, Any]) -> dict[str, Any] | None:
    doors = [r for r in P.nearby_raw(obs) if r["type"] == "DOOR" and is_load_door(session, r["ref"])]
    if not doors:
        return None
    door = min(doors, key=lambda r: r["dist"])
    return {"ref": door["ref"], "name": session.name_of(door["ref"], door["base"]) or "door",
            "dist": round(door["dist"])}


def _dive(session: Any, goal: list[float]) -> tuple[dict[str, Any], int, int]:
    """To a place at another depth: through the open water, or straight down where no map tells."""
    points = dive.way(session, session.cur, goal)
    return dive.along(session, points) if points else _to_depth(session, goal[2], from_the_top=True)


def _to_depth(session: Any, z: float, from_the_top: bool = False) -> tuple[dict[str, Any], int, int]:
    """Under water she can be right over a door, or right under it, and out of its reach. courage_lab_1 came
    down a shaft to 216 above one and looked for it in vain (AI-494). Straight down or up, as far as she
    gets. `from_the_top`: from the surface too."""
    obs, steps, frames = session.cur, 0, 0
    most = max(DEPTH_STEPS, int(abs(z - obs["pos"][2]) / STUCK_MIN_PROGRESS)) if from_the_top else DEPTH_STEPS
    while steps < most and (_submerged(obs) or from_the_top and swims(obs)) and obs.get("mode") == 1:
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
    """Swim up, from under a ceiling to the nearest air beside it, then undo the climb angle so swimming
    backward won't undo the ascent."""
    obs = session.cur
    frames = steps = 0
    fwd = P.KEY_DIK["forward"]
    jump = P.KEY_DIK["jump"]
    top, held, looked = (obs.get("pos") or [0, 0, -math.inf])[2], 0, False
    breath.ends(session, obs)  # what she has against it is used now (AI-493)

    def ceiling() -> dict[str, Any]:
        return {"outcome": "ceiling", "steps": steps, "frames": frames, "hint": NO_AIR,
                **({"way_out": way} if (way := _nearest_way_out(session, obs)) else {})}

    roof = combat_memory(session).air_tries.get("roof")
    if roof and _submerged(obs) and math.dist(roof, obs["pos"][:3]) <= RISE:
        return ceiling()  # 26 of 61 such ends had the same push after them, each in vain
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
        if steps and breath.helped(session, obs):  # the spell may end on the way
            obs = session.cur
        height = (obs.get("pos") or [0, 0, math.inf])[2]
        held = 0 if not steps or height > top + RISE else held + 1
        top = max(top, height)
        if held >= CEILING_STEPS and not looked:
            looked = True
            if points := dive.to_air(session, obs):
                obs, swum, spent = dive.along(session, points, up=True)
                steps, frames, held = steps + swum, frames + spent, 0
                top = (obs.get("pos") or [0, 0, -math.inf])[2]
                continue
        if held >= CEILING_STEPS:  # eight seconds of air went into this, twice, and she had nine
            combat_memory(session).air_tries["roof"] = list(obs["pos"][:3])
            return ceiling()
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


OVERHEAR_S = 120.0  # an hour of the game: Nelrene was due at midnight and set out at half past one
PAUSES_S = 24.0  # between two lines of theirs: the last one came 20 seconds after the one before
ENDURE_S, UNDER_S = 90, 400  # looks of a second each. The longest trial under water takes 360
ENDURE_FLOOR = 0.35  # share of full health at which she takes no more
ENDURE_NEAR = 3000.0  # whoever means her harm from here is on the way
SEEN_EYE = 3  # what the sneak eye shows when somebody sees her
IN_VIEW = ("You crouched, and still somebody saw you. People who must not notice you do not speak freely "
           "then. Go behind a corner or a wall, out of their sight and still within about 13 m of where they "
           "meet, and listen unseen again. Do not go up to them or speak to them before.")
NOT_YET = ("Nobody spoke, and somebody saw you meanwhile. If those you wait for have not come yet, listen "
           "unseen here again. If they stood here and said nothing, they saw you: hide out of their sight.")


def crouch(session: Any, down: bool) -> None:
    """Crouch, or stand up again, unless she does so already or a menu is open."""
    if session.cur.get("mode") == 1 and (_body(session.cur).get("sneaking") == 1) is not down:
        session.step(P.compile_action({"type": "press", "key": "sneak"}, session.seq), "hide")


def overhear(session: Any) -> dict[str, Any]:
    """Listen from hiding. The two of The Lady of Paranoia speak only while they do not see her, and night
    after night Veyra stood upright beside them (AI-953)."""
    crouch(session, True)
    out = listen(session, OVERHEAR_S, looks=60, rest=PAUSES_S, watch=True)
    for _ in range(BEHIND_TRIES):
        if out["outcome"] != "in_their_sight" or (spot := _behind(session, session.cur)) is None:
            break
        _travel(session, spot)
        crouch(session, True)
        out = listen(session, OVERHEAR_S, looks=60, rest=PAUSES_S, watch=True)
    crouch(session, False)
    eyed, spoke = out.pop("eyed", 0), out.pop("spoke", False)
    if out["outcome"] == "in_their_sight":
        return {**out, "seen": True, "hint": IN_VIEW}
    # The eye lags at first.
    return {**out, "seen": True, "hint": IN_VIEW if spoke else NOT_YET} if eyed > 1 else out


def _next_to(obs: dict[str, Any]) -> str | None:
    """The person beside her."""
    rows = [r for r in P.nearby_raw(obs) if r["type"] == "NPC_" and r["dead"] == 0 and r["hostile"] == 0
            and r["dist"] <= BEHIND]
    return min(rows, key=lambda r: r["dist"])["ref"] if rows else None


def _shielded(session: Any, obs: dict[str, Any], held: bool) -> P.TurnFile:
    """A second of bearing it: the shield held towards the nearest who strikes at her, or just still."""
    from vibqa.play import chores  # it imports this module

    near = _hostiles(obs, chores.SPAR_REACH)
    foe = min((r for r in P.nearby_raw(obs) if r["ref"] in near), key=lambda r: r["dist"], default=None)
    if foe is None or swims(obs) or not chores.shield_ready(session):
        return P.TurnFile(session.seq, P.SHIM_FPS, False)
    if _body(obs).get("weapon_out") != 1:
        return P.compile_action({"type": "press", "key": "ready"}, session.seq)
    _, lines, _ = chores.face(session, obs, foe)
    return P.TurnFile(session.seq, P.SHIM_FPS, False, lines if held else ["0 mouse_button 1 down", *lines],
                      keep_buttons=2)


def endure(session: Any) -> dict[str, Any]:
    """Stand still and take the blows, behind the shield if she has one on, where she must not strike back.
    Kynareth's bear has to be borne for
    15 seconds. `listen` gave up at the sight of it, and Urzara fought it and failed the trial (AI-963).

    Under water it is a trial of breath: six minutes beside a teacher on the bed of the Niben. She stays with
    the one next to her, and renews what lets her breathe there."""
    steps = frames = 0
    quiet = 0.0
    under = _submerged(session.cur)
    whom = _next_to(session.cur) if under else None
    held = False

    def done(outcome: str, **more: Any) -> dict[str, Any]:
        if held and session.cur.get("mode") == 1:
            session.step(P.TurnFile(session.seq, 2, False, ["0 mouse_button 1 up"]), "endure")
        return {"outcome": outcome, "steps": steps, "frames": frames, **more}

    while steps < (UNDER_S if under else ENDURE_S):
        if under and breath.ends(session, session.cur):
            up = surface(session)
            steps, frames = steps + up["steps"], frames + up["frames"]
            return done("low_breath", hint=breath.CAME_UP)
        obs = session.cur  # she may have cast something to breathe there
        if obs.get("mode") != 1:
            return done("menu_opened")
        if whom and (them := _find(obs, whom)) and them["dist"] > BEHIND:
            walk = go_to(session, whom, open_gates=False, following=True)
            steps, frames = steps + max(1, walk["steps"]), frames + walk["frames"]
            if walk["outcome"] not in ("followed", "stationary", "arrived"):
                return done(walk["outcome"], **{k: walk[k] for k in ("hint",) if k in walk})
            continue
        full = (obs.get("possessions") or {}).get("max_hp") or 0
        if swims(obs) and not under:
            return done("entered_liquid", hint="You swim. Stand on firm ground, or dive to them.")
        if (obs.get("hp") or 0) < ENDURE_FLOOR * full:
            return done("hp_low", hint="Too hurt to bear any more of it. Heal, and do not strike back.")
        turn = _shielded(session, obs, held)
        held = bool(turn.keep_buttons)
        obs = session.step(turn, "endure")
        steps, frames = steps + 1, frames + int(obs.get("frames_run") or 0)
        if obs.get("stop_reason") in ("invalid_sample", "cell_changed"):
            return done(obs["stop_reason"])
        quiet = 0.0 if _hostiles(obs, ENDURE_NEAR) else quiet + 1.0
        if quiet >= PAUSES_S and not under:
            return done("quiet")
    return done("time_limit")


VIEW = 95.0  # degrees to each side in which somebody sees, by the game's own test
STANDS = 4  # looks for which whom she watches has not moved
BEHIND_TRIES = 2
AT_THEIR_BACK = 200.0, 900.0  # units from them


def _faces(obs: dict[str, Any], who: dict[str, Any], pos: list[float], view: float = VIEW) -> bool:
    """Whether somebody looks towards this spot, walls or not."""
    yaw = next((e.get("yaw") for e in obs.get("nearby") or ()
                if P.fmt_id(P.parse_hex_id(e.get("ref"))) == who["ref"]), None)
    return yaw is not None and abs(P.bearing_deg(who["pos"], math.degrees(float(yaw)), pos)) <= view


def _behind(session: Any, obs: dict[str, Any]) -> list[float] | None:
    """The nearest spot on the paths behind the back of whom she watches. Quill-Weave lays the meat only
    while the player is out of their sight, and stood face to face with her for three hours."""
    who, grid = quest_spots.watched(session, obs), nav_for(session, obs)
    if who is None or grid is None:
        return None
    x, y, z = who["pos"]
    spots = [list(grid.pts[i][:3]) for far, i in grid.near(x, y, AT_THEIR_BACK[1])
             if far >= AT_THEIR_BACK[0] and abs(grid.pts[i][2] - z) < AT_THEIR_BACK[0]]
    return min((p for p in spots if not _faces(obs, who, p, VIEW + 15.0)),
               key=lambda p: math.dist(p, who["pos"]), default=None)


def _eyes_on(session: Any, obs: dict[str, Any]) -> list[str]:
    """The turn of the head towards whom she lies in wait for, as lines of a turn."""
    who, yaw = quest_spots.watched(session, obs), P.yaw_deg_of(obs)
    if who is None or yaw is None:
        return []
    turn = P.bearing_deg(obs["pos"], yaw, who["pos"])
    look = {"type": "look", "yaw_deg": turn, "pitch_deg": aim_pitch_deg(obs, who, who["dist"])}
    return P.compile_action({**look, "stop_on_target": False}, session.seq).lines


def listen(session: Any, silence: float = QUIET_S, looks: int = 15, rest: float = QUIET_S,
           watch: bool = False) -> dict[str, Any]:
    """Wait through unprompted speech, yielding on instructions, danger, silence or repetition. `silence`:
    how long to wait for the first line, `rest`: for the next one. `watch`: keep whom she waits for in sight.
    A wait of five seconds in an empty inn took twelve (AI-558)."""
    start = session.cur
    guide = session.guide
    expected = guide.current() if guide else None
    frames = steps = 0
    quiet = 0.0
    seen: set[str] = set()
    obs = start
    eyed = still = 0
    at = None

    def done(outcome: str) -> dict[str, Any]:
        # Once the journal moves the talk was heard, whoever saw her.
        spoiled = eyed and outcome not in ("menu_opened", "instruction_changed")
        return {"outcome": outcome, "steps": steps, "frames": frames,
                **({"eyed": eyed, "spoke": bool(seen)} if spoiled else {})}

    while steps < looks:
        patience = rest if seen else silence
        look = min(4.0, patience / 2)
        if obs.get("mode") != 1:
            return done("menu_opened")
        if _hostiles(obs, HOSTILE_NEAR) or swims(obs):
            return done("danger")
        if who := quest_spots.watched(session, obs) if watch and not seen else None:
            still, at = still + 1 if at == who["pos"] else 0, who["pos"]
            if still >= STANDS and _faces(obs, who, obs["pos"]):
                return done("in_their_sight")
        obs = session.step(
            P.TurnFile(seq=session.seq, frames=int(look * P.SHIM_FPS), stop_on_target=False,
                       lines=_eyes_on(session, obs) if watch else []), "listen")
        steps += 1
        eyed += _body(obs).get("sneaking") == 1 and _body(obs).get("detected") == SEEN_EYE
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
            strides = ui_memory(session).list_strides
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
