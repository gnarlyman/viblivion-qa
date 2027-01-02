"""Her feet: the turns of the game that walk, swim and get loose, and when a point of a path counts as passed.

Nothing here decides where to go (`near`, `plan`) or whether to go on (`walker`)."""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Any

from vibqa.play import climb
from vibqa.play import protocol as P

STEP_FRAMES = 10
BEND = 120.0  # the sharpest turn that is run through in a hurry
WALK_MAX_BEARING = 45.0  # turn in place first when the ref is further off than this
STUCK_STEPS = 3  # steps without STUCK_MIN_PROGRESS of approach count as blocked
STUCK_MIN_PROGRESS = 10.0
WAYPOINT_ARRIVE = 120.0
TRAVEL_Z_TOL = 90.0
EDGE_LOOKAHEAD = 150.0  # aim this far along the current route edge, not at its far node
STEEP = 0.5  # rise over run. One in ten of the mapped legs outdoors is steeper
SWIM_EYE = 20.0  # camera above the reference position while swimming, approximate
STEEPEST = 85.0  # degrees that a swimmer looks up or down
# Unstuck ladder (AI_PLAY_DESIGN.md): strafe, other strafe, back off then jump forward.
UNSTUCK = (
    [("left", 24, True)],
    [("right", 48, True)],
    [("back", 24, False), ("jump", 30, True)],
)
# Walks hold the Run key (the seed saves' character walks otherwise: X3_run1 reached the door in 612 frames,
# walking took 1,700). VIBQA_PLAY_HOLD_RUN=0 walks.
HOLD_RUN = os.environ.get("VIBQA_PLAY_HOLD_RUN", "1").strip() != "0"
CLOSE = 90.0  # units from an exact spot. A running step covers 60, and the key stays down until the next one
CLOSE_PACE, CLOSE_FRAMES, CLOSE_TRIES = 2.0, 14, 12  # units a frame at a walk, until she has seen her own
RUN_FRAMES = 24


def dist_xy(a: list[float], b: list[float]) -> float:
    return math.dist(a[:2], b[:2])


def route_length(start, waypoints, goal) -> int:
    """Estimate this leg along all waypoints, including the final approach."""
    points = [start, *waypoints, goal]
    return round(sum(math.dist(a[:3], b[:3]) for a, b in zip(points, points[1:], strict=False)))


def mouse_lines(dx: int, dy: int, start: int = 0) -> tuple[list[str], int]:
    n = max(1, math.ceil(max(abs(dx), abs(dy)) / P.MAX_COUNTS_PER_FRAME))
    lines = []
    if dx or dy:
        for i, (sx, sy) in enumerate(zip(P._spread(dx, n), P._spread(dy, n), strict=True)):
            if sx or sy:
                lines.append(f"{start + i} mouse_move {sx} {sy}")
    return lines, n


@dataclass(slots=True)
class FlowTurnFile(P.TurnFile):
    """TurnFile carrying per-step flow grace or carried-run deduction in real-time flow mode."""

    grace: int = 0
    deduct_carry: bool = False

    def text(self) -> str:
        body = super().text()
        if not self.hold:
            extra = ""
            if self.grace > 6 and "\ncarry " in body:
                extra += f"grace {min(120, int(self.grace))}\n"
            if self.deduct_carry and "\ncarry " not in body:
                extra += "deduct_carry 1\n"
            if extra and "hold 0\n" in body:
                return body.replace("hold 0\n", f"hold 0\n{extra}", 1)
        return body


def _spread_smooth(total: int, n: int, *, ease: float = 0.0) -> list[int]:
    """Spread integer `total` across `n` frames with exact sum (`sum(out) == total`).

    `ease=0.0` is uniform constant velocity (ideal across back-to-back carried walk slices);
    `ease>0.0` uses a blended linear + raised-cosine CDF (`ease` in 0..1) for smooth start/stop turns."""
    if n <= 1 or total == 0:
        return [total] + [0] * max(0, n - 1)
    if ease <= 0.0:
        return P._spread(total, n)
    e = max(0.0, min(1.0, float(ease)))
    two_pi = 2.0 * math.pi
    out: list[int] = []
    prev = 0
    for i in range(1, n + 1):
        u = i / n
        cdf = (1.0 - e) * u + e * (u - math.sin(two_pi * u) / two_pi)
        cur = round(total * cdf) if i < n else total
        out.append(cur - prev)
        prev = cur
    return out


def smooth_mouse_lines(dx: int, dy: int, span: int, *, start: int = 0, ease: float = 0.0
                       ) -> tuple[list[str], int]:
    """Spread `(dx, dy)` smoothly across `span` frames starting at `start`, preserving exact sums."""
    n = max(1, int(span))
    lines: list[str] = []
    if dx or dy:
        for i, (sx, sy) in enumerate(zip(
            _spread_smooth(dx, n, ease=ease), _spread_smooth(dy, n, ease=ease), strict=True
        )):
            if sx or sy:
                lines.append(f"{start + i} mouse_move {sx} {sy}")
    return lines, n


def walk_step(seq: int, bearing: float, dpitch: float = 0.0, *, run: bool = True, frames: int = 0,
              smooth: bool = False, tight: bool = False, air: bool = False, grace: int = 0,
              hurry: bool = False) -> P.TurnFile:
    """Re-aim by `bearing` degrees (and `dpitch`, used when swimming); hold forward unless far off-axis.
    With `hurry` she turns at once and runs on through the bend, 40 units wide of it: to stop, turn and get
    going again cost 20 to 30 frames at each corner.

    When `smooth=True` (H-541, decoupled from flow grace):
    - `> 45 deg`: turn in place with raised-cosine ease-in/ease-out (no forward key, 0 sideways drift).
    - `tight`: finish within 3-4 frames (micro-ramp with minimal sideways drift).
    - `air`: spread `< 35 deg` across all `frames` and `35..45 deg` over `>= 6` frames.
    - open ground `< 20 deg`: spread across all `frames` at uniform angular velocity (no 6 Hz pulsing).
    - open ground `20..45 deg`: finish within ~4 frames (keeping sideways arc error <= 6 units)."""
    dx, dy = P.look_counts(bearing, dpitch)
    if smooth:
        min_n = max(1, math.ceil(max(abs(dx), abs(dy)) / P.MAX_COUNTS_PER_FRAME))
        ab = abs(bearing)
        if ab > WALK_MAX_BEARING:
            turn_span = max(min_n, min(42, max(8, math.ceil(max(abs(dx), abs(dy)) / 38))))
            frames = max(frames or STEP_FRAMES, turn_span + 1)
            lines, _ = smooth_mouse_lines(dx, dy, turn_span, ease=0.55)
        elif tight:
            frames = max(frames or STEP_FRAMES, min_n + 1)
            target_span = 4 if (not run or ab < 15.0) else 3
            span = min(frames, max(min_n, target_span))
            lines, _ = smooth_mouse_lines(dx, dy, span, ease=0.0)
        elif air:
            frames = max(frames or STEP_FRAMES, min_n + 1)
            if ab < 35.0:
                lines, _ = smooth_mouse_lines(dx, dy, frames, ease=0.0)
            else:
                span = min(frames, max(6, min_n))
                lines, _ = smooth_mouse_lines(dx, dy, span, ease=0.15)
        elif ab < 20.0:
            frames = max(frames or STEP_FRAMES, min_n + 1)
            lines, _ = smooth_mouse_lines(dx, dy, frames, ease=0.0)
        else:
            frames = max(frames or STEP_FRAMES, min_n + 1)
            span = min(frames, max(4, min_n))
            lines, _ = smooth_mouse_lines(dx, dy, span, ease=0.20)
    else:
        lines, n = mouse_lines(dx, dy)
        frames = max(frames or STEP_FRAMES, n + 1)
    if abs(bearing) <= (BEND if hurry else WALK_MAX_BEARING):
        fwd = P.KEY_DIK["forward"]
        lines += [f"0 key_down 0x{fwd:02X}", f"{frames - 1} key_up 0x{fwd:02X}"]
        if HOLD_RUN and run:  # the Run key too (it would invert Always Run, which the saves leave off)
            key = P.KEY_DIK["run"]
            lines += [f"0 key_down 0x{key:02X}", f"{frames - 1} key_up 0x{key:02X}"]
        if grace > 6:
            return FlowTurnFile(
                seq=seq, frames=frames, stop_on_target=False, lines=lines, grace=min(120, int(grace))
            )
    return P.TurnFile(seq=seq, frames=frames, stop_on_target=False, lines=lines)


def close_step(seq: int, bearing: float, dist: float, pace: float = CLOSE_PACE, run: bool = False
               ) -> P.TurnFile:
    """Turn to the spot, walk as far as it is, and let go of the key. In real time an ordinary step goes on
    until the next one is there: start_03_001 arrived under the window, and ran 50 units past it."""
    dx, dy = P.look_counts(bearing, 0.0)
    lines, n = mouse_lines(dx, dy)
    n = n if lines and not run else 0  # who runs turns on the way
    walk = max(2, min(RUN_FRAMES if run else CLOSE_FRAMES, round(dist / pace)))
    for name in ("forward", "run") if run and HOLD_RUN else ("forward",):
        lines += [f"{n} key_down 0x{P.KEY_DIK[name]:02X}", f"{n + walk} key_up 0x{P.KEY_DIK[name]:02X}"]
    if run:
        return FlowTurnFile(
            seq=seq, frames=n + walk + 3, stop_on_target=False, lines=lines, deduct_carry=True
        )
    return P.TurnFile(seq=seq, frames=n + walk + 3, stop_on_target=False, lines=lines)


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


def _climb(a: list[float], b: list[float]) -> float:
    return abs(float(b[2]) - float(a[2])) / max(1.0, dist_xy(a, b))


def _crossed_corridor(
    pos: list[float], start: list[float], left_from: list[float] | None, next_pt: list[float] | None,
    *, max_past: float, max_lat: float,
) -> bool:
    if left_from is None or (seg := dist_xy(left_from, start)) <= 1.0:
        return False
    ux, uy = (start[0] - left_from[0]) / seg, (start[1] - left_from[1]) / seg
    if next_pt is not None and (nseg := dist_xy(start, next_pt)) > 1.0:
        cos_turn = (ux * (next_pt[0] - start[0]) + uy * (next_pt[1] - start[1])) / nseg
        if cos_turn < 0.5:
            return False
    past = (pos[0] - start[0]) * ux + (pos[1] - start[1]) * uy
    lat = abs((pos[0] - start[0]) * uy - (pos[1] - start[1]) * ux)
    return 0.0 <= past <= max_past and lat <= max_lat


def waypoint_passed(
    pos: list[float], path: list[list[float]], *, interior: bool, rejoined: bool = False,
    detouring: bool = False, left_from: list[float] | None = None,
) -> bool:
    """Do not cut across a landing or skip a waypoint on a floor overhead."""
    start = path[0]
    distance = dist_xy(pos, start)
    if rejoined or (detouring and len(path) > 1):
        # The ordinary shortcut can skip the very turn taking us around a barrier.
        if abs(pos[2] - start[2]) > TRAVEL_Z_TOL:
            return False
        if distance <= 45:
            return True
        return not rejoined and _crossed_corridor(
            pos, start, left_from, path[1] if len(path) > 1 else None, max_past=90.0, max_lat=35.0
        )
    if interior:
        if abs(pos[2] - start[2]) > TRAVEL_Z_TOL:
            return False
        if start[2] - pos[2] > climb.STEP_FROM:
            return distance <= 40  # she is not up there yet: from below she would turn off along the edge
        if len(path) > 1 and abs(path[1][2] - pos[2]) > TRAVEL_Z_TOL:
            # Get close to the foot of the stairs before turning onto them.
            return distance <= WAYPOINT_ARRIVE / 2 or _crossed_corridor(
                pos, start, left_from, path[1], max_past=WAYPOINT_ARRIVE, max_lat=45.0
            )
        if len(path) > 1:
            # A full arrival radius can swallow both ends of a short indoor
            # link. Keep the turn, allowing a walking step of tolerance and
            # accepting an overshoot when already nearer the next point.
            length = dist_xy(start, path[1])
            radius = min(WAYPOINT_ARRIVE, max(40.0, length / 2))
            return distance <= radius or dist_xy(pos, path[1]) < min(distance, length)
    elif (len(path) > 1 and abs(path[1][2] - pos[2]) > TRAVEL_Z_TOL
          and _climb(pos, path[1]) > max(STEEP, 1.2 * _climb(start, path[1]))):
        # Nearer the next point, and it would be a steeper climb from here than the mapped one: beside the
        # stair in Henantier's arena, under its top. She went that way three times (element_lab_1).
        return distance <= WAYPOINT_ARRIVE / 2
    return distance <= WAYPOINT_ARRIVE or (
        len(path) > 1 and dist_xy(pos, path[1]) < dist_xy(start, path[1])
    )


def body_of(obs: dict[str, Any]) -> dict[str, Any]:
    b = obs.get("body")
    return b if isinstance(b, dict) else {}


def swimming(obs: dict[str, Any]) -> bool:
    b = body_of(obs)
    return b.get("swimming") == 1 or b.get("in_water") == 1


def can_walk_path(obs: dict[str, Any]) -> bool:
    """Keep following the path through shallows. Water contact still matters to other safety checks."""
    body = body_of(obs)
    return not swimming(obs) or (
        body.get("in_water") == 1 and body.get("swimming") == 0 and body.get("underwater") == 0
    )


def swims(obs: dict[str, Any]) -> bool:
    """In water, and not standing on its floor. Who stands in the shallows can cast, block and rest: 7 of 8
    recorded spells went off there. With 50 health left rt_shara_56 stood in 80 units of it for two minutes,
    and four heals were refused because she "swam"."""
    return not can_walk_path(obs)


def submerged(obs: dict[str, Any]) -> bool:
    """Under water, whether or not she needs air there."""
    return body_of(obs).get("underwater") == 1 or body_of(obs).get("submerged") == 1


def nearer(before: dict[str, Any], after: dict[str, Any], aim: list[float]) -> float:
    """How much nearer a step brought her to what she goes at. Under water down and up are ways as good as
    along: the shaft of the Test of Courage leads 340 down and 40 along."""
    a, b = before["pos"], after["pos"]
    along = dist_xy(a, aim) - dist_xy(b, aim)
    return max(along, math.dist(a[:3], aim[:3]) - math.dist(b[:3], aim[:3])) if submerged(before) else along


def level_pitch(obs: dict[str, Any]) -> float:
    """Return walking view to the horizon without disturbing underwater steering."""
    pitch = P.pitch_deg_of(obs)
    if swimming(obs) or pitch is None or abs(pitch) < 3 or obs.get("mode", 1) != 1:
        return 0.0
    return -pitch


def swim_pitch(obs: dict[str, Any], pos: list[float], dist: float, aim_dz: float = 0.0) -> float:
    """When swimming, the pitch change that points the view at `pos` (+ aim_dz): swimming follows the view.
    On land walk looking ahead. Positive looks down."""
    if not swimming(obs):
        return level_pitch(obs)
    cur = P.pitch_deg_of(obs) or 0.0
    eye = float(obs["pos"][2]) + SWIM_EYE
    want = math.degrees(math.atan2(eye - (float(pos[2]) + aim_dz), max(dist, 1.0)))
    want = max(-STEEPEST, min(STEEPEST, want))
    return max(-30.0, min(30.0, want - cur))
