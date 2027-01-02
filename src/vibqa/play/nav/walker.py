"""One walk on her own feet, whoever asked for it: to a thing, a door, a spot, or behind somebody.

The caller says where to and when to end: at an enemy, a menu, the thing itself. The walker keeps to the path
(`near`), sees when she is held up, and gets her on: through a gate, round or over what the floor shows
(`footing`), under water, by another link of the paths. Blind jumps and steps aside come last.

    while True:
        ...                                # the caller's own reasons to end
        walker.advance(obs)
        if end := walker.go_on(obs, walker.aim(obs, spot), spot):
            return end                     # she cannot get on, and why
"""

from __future__ import annotations

import math
from collections.abc import Mapping, Sequence
from typing import Any

from vibqa.play import climb, companions, edges, footing, lava, leaps, levers, lifts, solid, swings, trip
from vibqa.play import protocol as P
from vibqa.play.nav import dive, near
from vibqa.play.nav.motor import (
    EDGE_LOOKAHEAD,
    STEP_FRAMES,
    STUCK_MIN_PROGRESS,
    SWIM_EYE,
    TRAVEL_Z_TOL,
    UNSTUCK,
    WALK_MAX_BEARING,
    WAYPOINT_ARRIVE,
    body_of,
    close_step,
    dist_xy,
    edge_aim,
    nearer,
    route_length,
    submerged,
    swim_pitch,
    unstuck_step,
    walk_step,
    waypoint_passed,
)
from vibqa.play.results import ActionResult
from vibqa.play.state.memory import world_memory

LADDER_RESET = 150.0  # so far from wherever she last got loose blindly, that has helped
LADDER_RESET_OPEN = 450.0  # ...where no point of a path shows that she got on
GRIND = 32.0  # less than this in two steps is sliding along a wall
IN_THE_WAY = 130.0  # a person this near as we get stuck is likely what stopped us
DRAWS = 3  # times in a walk that she makes those who follow her come out of a narrow
BACK_OFF, STILL = 800.0, 3  # units she goes back for it, and steps without one of them nearer: all came
DRAW_STEPS = 16  # of half a second, at most
ABOVE_IT = 40.0  # a swimmer so near to a point of the path is over it or under it
ROUND_MAX = 900.0  # so far she goes to come at a point from another side
LOCK_NEAR = 700.0  # a locked door met this near to where she is stuck may be the reason
BOUNCE_TURN, BOUNCES = 120.0, 4  # turns right round, this many of them in one spot
BOUNCE_STEPS, BOUNCE_AREA = 16, 80.0
DEEP = solid.FALL / 3  # below the highest point of a flight. On a steep path she drops 240 more from here
SETTLE, SETTLES = 6, 10  # frames of a step without a key, and so many of them until she stands
WORD = "walk"  # the kind of an ordinary step
GOAL_SHORT = 90.0  # stop short of goal when avoiding obstacles on a direct leg


def _ahead_targets(pos: Sequence[float], points: list[list[float]], goal: list[float] | None
                   ) -> list[list[float]]:
    """Targets for `footing.ahead`: remaining waypoints, or a clamped direct leg toward `goal`."""
    if points:
        return points
    if goal is None:
        return []
    far = dist_xy(pos, goal)
    if far > footing.LEG:
        return [goal]
    if far > near.GOAL_NODE:
        t = (far - GOAL_SHORT) / far
        return [[pos[0] + (goal[0] - pos[0]) * t, pos[1] + (goal[1] - pos[1]) * t,
                 pos[2] + (goal[2] - pos[2]) * t]]
    return []


def blades_about(session: Any, obs: dict[str, Any]) -> bool:
    """Whether any swinging or falling blade hazard is within `swings.NEAR`."""
    if swings.look(session, obs):
        return True
    known = swings._known(session)
    pos = obs.get("pos")
    if not known or not pos:
        return False
    for row in obs.get("nearby") or ():
        at = row.get("pos")
        if at and swings._id(row.get("ref")) in known and math.dist(at[:2], pos[:2]) <= swings.NEAR:
            return True
    return False


class Bounce:
    """Running past a turning point and back, for ever. A step covers 48 units, so a point that must be met
    within 45 can lie beside every step. Each step moves her, so it never counts as stuck."""

    def __init__(self) -> None:
        self.turns: list[tuple[int, list[float]]] = []
        self.times = 0

    def seen(self, step: int, pos: list[float], bearing: float) -> int:
        """How often it was caught bouncing, at the moment it is caught again. Else 0."""
        if abs(bearing) < BOUNCE_TURN:
            return 0
        self.turns.append((step, list(pos)))
        # In height too: who sinks down a flooded shaft turns at every step.
        close = [t for t in self.turns if step - t[0] <= BOUNCE_STEPS and math.dist(t[1], pos) <= BOUNCE_AREA]
        if len(close) < BOUNCES:
            return 0
        self.turns.clear()
        self.times += 1
        return self.times


class Walker:
    def __init__(self, session: Any, grid: Any, gates: Any, ref: str | None = None,
                 avoid: list[list[float]] | None = None) -> None:
        self.session, self.grid, self.gates, self.ref = session, grid, gates, ref
        self.indoors = P.is_interior(session.cur)
        self.steps = self.frames = self.rung = self.replans = 0
        self.points: list[list[float]] = []  # what is left of the path, without the goal
        self.left_from: list[float] | None = None  # the last point she passed
        self.goal: list[float] | None = None  # what the path was planned for. None: plan again
        self.long: int | None = None  # how long the first path was
        self.exact = False  # the path leads round something: pass every point of it
        self.strict = False  # ...and the last one too
        self.light = False  # not worth a climb
        self.gate_at = 0  # when she last used a gate, in frames of this walk
        self.round: set[str] = set()  # the shut gates it goes round
        self.avoid = avoid if avoid is not None else []
        self.locks: dict[str, list[float]] = {}  # locked doors met on this walk, and where she stood
        self.gains: list[float] = []  # how much nearer the last steps brought her
        self.depth: float | None = None  # how high her feet have to be under water to get through
        self._freed: list[list[float]] = []
        self._tried: list[list[float]] = []  # where she was before each blind try of this walk
        self._turned: set[tuple[float, ...]] = set()
        self._bounce = Bounce()
        self._swam_round = self._left_it = False
        self._stride: list[list[float]] = []  # where her last step began and ended
        self._draws = 0  # how often she went back to make those who follow her come after her
        self._turn_at: list[float] | None = None  # where she waits for them
        self._left_out: list[list[float]] = []  # points taken out of the paths on this walk
        self.high = self.top = -math.inf  # where she is, and the highest point since she left the ground
        self.aloft, self.drop = False, 0.0
        self._feel(session.cur)

    # The path

    def plan(self, obs: dict[str, Any], goal: list[float], shut: Mapping[str, Any] | None = None) -> bool:
        """Lay the path to that spot. False when there is no safe one."""
        self.goal, self.left_from, self.exact = list(goal), list(obs["pos"]), False
        self._stride = []
        self.replans += 1
        way = near.path(self.session, self.grid, obs, goal, self.avoid, shut)
        self.points = list(way.points) if way else []
        self.round |= way.round if way else set()
        if self.points and self.replans == 1:
            self.long = route_length(obs["pos"], self.points, goal)
        self.gains.clear()
        return way is not None

    def lay(self, obs: dict[str, Any], points: list[list[float]], goal: list[float]) -> None:
        """Go by these points, and pass each of them."""
        self.points, self.goal, self.left_from, self.exact = points, list(goal), list(obs["pos"]), True
        self._stride = []
        self.replans += 1
        self.gains.clear()

    def again(self) -> None:
        """Something has moved her: lay the path anew."""
        self._stride = []
        self.points, self.left_from, self.goal = [], None, None
        self.gains.clear()

    def left(self, obs: dict[str, Any]) -> int | None:
        """How far it is yet, along the path."""
        return route_length(obs["pos"], self.points, self.goal) if self.points and self.goal else None

    def carried(self) -> ActionResult | bool:
        """Be taken up or down by a lift on the path. True when she was."""
        if not (ride := lifts.ride(self.session, self.points, self.goal)):
            return False
        self.spent(ride)
        if ride["outcome"] != lifts.CARRIED:
            return self._end(ride["outcome"], lift=ride["lift"], hint=ride["hint"])
        if not ride["points"]:  # it was not on this way: she had been on it already
            self.again()
            return True
        self.points, self.left_from = self.points[ride["points"]:], list(self.session.cur["pos"])
        self.gains.clear()
        return True

    def advance(self, obs: dict[str, Any]) -> None:
        """Drop the points she has passed, and look at the floor on the way to the next one."""
        pos = obs["pos"]
        if self.points and self.depth is not None and dist_xy(pos, self.points[0]) <= ABOVE_IT:
            self.depth = None  # under what was in the way: now to the height of the point itself
        afloat = self.indoors and self.depth is None and body_of(obs).get("swimming") == 1 and not submerged(
            obs)
        stride, self._stride = self._stride, []
        if not stride or stride[1] != pos:
            stride = []  # something else has moved her since
        while self.points and (self._passed(pos, afloat) or (stride := self._ran_over(stride, afloat))):
            self.left_from = self.points.pop(0)
            self.depth = None
            self._fresh(pos, LADDER_RESET)
        if not afloat and (
            more := footing.ahead(self.session, obs, _ahead_targets(pos, self.points, self.goal))
        ):
            self.points[:0], self.left_from = more, list(pos)

    def _passed(self, pos: list[float], afloat: bool) -> bool:
        return waypoint_passed(
            [*pos[:2], self.points[0][2]] if afloat else pos, self.points, interior=self.indoors,
            rejoined=self.strict, detouring=self.exact or footing.exact(self.session, self.points),
            left_from=self.left_from)

    def _ran_over(self, stride: list[list[float]], afloat: bool) -> list[list[float]]:
        """What is left of her last step after the next point, if that lay on it. A step lasts until the next
        one is there, and in a full inn it was 160 units long: it began before a corner and ended behind it,
        and she ran to and fro over it until the time was up. Where a point must be met she slows down."""
        if not stride or self._tight(stride[0]):
            return []
        (a, b), p = stride, self.points[0]
        dx, dy = b[0] - a[0], b[1] - a[1]
        part = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / ((dx * dx + dy * dy) or 1.0)
        part = max(0.0, min(1.0, part))
        beside = [u + (v - u) * part for u, v in zip(a[:3], b[:3], strict=True)]
        return [beside, b] if self._passed(beside, afloat) else []

    def _tight(self, pos: list[float]) -> bool:
        """The next point has to be met: the way turns there round something, or onto a stair."""
        return bool(self.points) and (
            self.strict or self.exact or footing.exact(self.session, self.points)
            or (self.indoors and len(self.points) > 1 and abs(self.points[1][2] - pos[2]) > TRAVEL_Z_TOL)
        )

    def aim(self, obs: dict[str, Any], goal: list[float]) -> list[float]:
        """What to walk at now. She keeps to the edge of the path between two points, looking smoothly
        around gentle open corners so the carrot never collapses right before a waypoint pops."""
        if not self.points:
            return goal
        if self.left_from is None:
            return self.points[0]
        p0 = self.points[0]
        if (
            len(self.points) >= 2
            and not self._tight(obs["pos"])
            and abs(self.points[1][2] - p0[2]) <= TRAVEL_Z_TOL
        ):
            rem = dist_xy(obs["pos"], p0)
            if rem < EDGE_LOOKAHEAD:
                p1 = self.points[1]
                s0 = dist_xy(self.left_from, p0)
                s1 = dist_xy(p0, p1)
                if s0 > 1.0 and s1 > 1.0:
                    ux, uy = (p0[0] - self.left_from[0]) / s0, (p0[1] - self.left_from[1]) / s0
                    vx, vy = (p1[0] - p0[0]) / s1, (p1[1] - p0[1]) / s1
                    if ux * vx + uy * vy > 0.25:
                        extra = min(s1, (EDGE_LOOKAHEAD - rem) * 0.55)
                        t = extra / s1
                        return [p0[0] + (p1[0] - p0[0]) * t, p0[1] + (p1[1] - p0[1]) * t,
                                p0[2] + (p1[2] - p0[2]) * t]
        return edge_aim(obs["pos"], self.left_from, p0)

    def _fresh(self, pos: list[float], far: float) -> None:
        """Well past where she got loose blindly she has all the tries again. The step to the side alone is
        270 units long: at a fence across the way she would go to and fro there and never jump."""
        if self.rung and self._freed and min(dist_xy(pos, spot) for spot in self._freed) > far:
            self._freed.clear()
            self.rung = 0

    # A step

    def spent(self, part: Mapping[str, Any]) -> None:
        self.steps += int(part.get("steps") or 0)
        self.frames += int(part.get("frames") or 0)

    def step(self, turn: P.TurnFile, kind: str) -> dict[str, Any]:
        obs = self.session.step(turn, kind)
        self.steps += 1
        self.frames += int(obs.get("frames_run") or 0)
        self._feel(obs)
        return obs

    def go_on(self, obs: dict[str, Any], aim: list[float], goal: list[float]) -> ActionResult | None:
        """One step on the way, or whatever it takes to get her loose. The result when she cannot get on."""
        self.session._cut_walk_clear_ahead = 0.0
        if self._turn_at and (not self.points or dist_xy(obs["pos"], self._turn_at) <= WAYPOINT_ARRIVE):
            self._let_them_come()
            return None
        if not self.points:
            self._fresh(obs["pos"], LADDER_RESET_OPEN)
        aim = self.gates.steer(obs["pos"], aim, self.steps, self.gains)
        turn = P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, aim)
        if submerged(obs) and dist_xy(obs["pos"], aim) <= STUCK_MIN_PROGRESS:
            turn = 0.0  # straight over it or under it: down or up, with no turning round
        if again := self._bounce.seen(self.steps, obs["pos"], turn):
            if again > 2 or not self.points:
                return self._end("stuck")
            self.left_from = self.points.pop(0)  # near enough: go on to the next one
            self.gains.clear()
            return None
        ahead = abs(turn) <= WALK_MAX_BEARING
        held = ahead and self._held(obs, goal)
        if held and (self.dives(obs, goal) or self.swims_round(obs, goal)):
            return None
        if held and self.at_it(obs):
            return None
        if held or ahead and self.gates.in_front(obs, aim):
            if (after := self.gates.attempt(obs, aim, self.steps, blocked=held)) is not None:
                self.steps += 1 + self.gates.waited[0]
                self.frames += int(after.get("frames_run") or 0) + self.gates.waited[1]
                self.gains.clear()
                self.rung, self.gate_at = 0, self.frames
                last = self.gates.events[-1]
                return self._end("gate_refused", blocked_by=last["ref"]) if (
                    last["outcome"] == "refused") else None
        if held and levers.stops(self.session):
            return self._end("stuck")
        if self._on_the_floor(obs, goal, held):
            return None
        if held:
            return self._get_loose(obs, goal)
        self._pace(obs, aim, turn)
        return None

    def _held(self, obs: dict[str, Any], goal: list[float]) -> bool:
        """She walks and gets no nearer to what she walks at."""
        return len(self.gains) >= 2 and sum(self.gains[-2:]) < GRIND

    def _pace(self, obs: dict[str, Any], aim: list[float], turn: float) -> None:
        before = obs["pos"]
        if self._lets_go(obs):
            return
        if hold := swings.pause(self.session, obs, [aim, *self.points]):
            self._before_the_blade(obs, hold)
            return
        if self.points and climb.step_ahead(self.session, obs, self.points[0]) and (
                hop := climb.onto(self.session, *self.points[:2])):
            trip.because(self.session, "jumped up a step in the path", self.ref)
            self.spent(hop)
            self.gains.clear()
            return
        tight = self._tight(before)
        far = math.dist if submerged(obs) else dist_xy  # a swimmer has the way down before her too
        near_wp = far(before[:3], self.points[0][:3]) if tight else math.inf
        slow = near_wp <= 105.0 and abs(turn) <= WALK_MAX_BEARING
        step_frames = max(4, min(STEP_FRAMES, round(near_wp / 4.5))) if slow else 0
        pitch = self.pitch(obs, aim, turn)
        edge_recent = edges.last_intervened_seq(self.session) >= self.session.seq - 2
        hurried = world_memory(self.session).hurried
        can_flow_grace = (
            not hurried
            and not slow
            and not tight
            and not self.aloft
            and not submerged(obs)
            and not edge_recent
        )
        eff_turn = turn
        grace = 0
        near_blades = False
        target_pt = self.points[0] if self.points else aim
        self.session._cut_walk_clear_ahead = 0.0
        if can_flow_grace:
            if abs(turn) < 8.0 and (not self.points or dist_xy(before, self.points[0]) > 140.0):
                eff_turn = 0.0 if abs(turn) < 0.35 else turn * 0.78
            if abs(eff_turn) < 15.0:
                near_blades = blades_about(self.session, obs)
                clear_ahead = dist_xy(before, target_pt) - 100.0
                if not near_blades and clear_ahead > 54.0:
                    grace = min(18, max(6, int(clear_ahead / 9.0)))
        if hurried:  # as long as it turns, and never past the corner
            corner = dist_xy(before, self.points[0] if self.points else aim)
            pace = max(world_memory(self.session).strides, default=5.0)
            paced = walk_step(self.session.seq, turn, pitch, hurry=True, frames=(
                1 if abs(turn) > WALK_MAX_BEARING else
                max(4, min(STEP_FRAMES, round(corner / pace)))))
        elif slow:
            try:
                paced = walk_step(
                    self.session.seq, turn, pitch, run=False, frames=step_frames,
                    smooth=True, tight=True,
                )
            except TypeError:
                paced = walk_step(self.session.seq, turn, pitch)
        elif abs(turn) <= WALK_MAX_BEARING and (
                stop := swings.halt(self.session, obs, [aim, *self.points])):
            self.session._cut_walk_clear_ahead = 0.0
            paced = close_step(self.session.seq, turn, *stop, run=True)
        else:
            is_tight = tight or edge_recent
            try:
                paced = walk_step(
                    self.session.seq,
                    eff_turn,
                    pitch,
                    smooth=True,
                    tight=is_tight,
                    air=self.aloft and not is_tight,
                    grace=grace,
                )
            except TypeError:
                paced = walk_step(self.session.seq, eff_turn, pitch)
        after = self.step(leaps.along(self.session, obs, paced, [aim, *self.points]), WORD)
        if (
            can_flow_grace
            and abs(eff_turn) < 15.0
            and not near_blades
            and after.get("mode") == 1
            and after.get("pos")
            and not blades_about(self.session, after)
        ):
            self.session._cut_walk_clear_ahead = max(0.0, dist_xy(after["pos"], target_pt) - 100.0)
        else:
            self.session._cut_walk_clear_ahead = 0.0
        self._stride = [list(before), list(after["pos"])] if after.get("pos") else []
        if not after.get("pos") or abs(turn) > WALK_MAX_BEARING or (
                submerged(obs) and abs(after["pos"][2] - before[2]) >= STUCK_MIN_PROGRESS):
            self.gains.clear()  # turning is no failed step, and going down is getting on
        else:
            self.gains.append(nearer(obs, after, aim))

    def _feel(self, obs: dict[str, Any]) -> None:
        """How far she is below the highest point of this flight, or came down from it. That decides whether
        it hurts, after a hop as well: in 948 recorded flights landings did from 477 on."""
        if not obs.get("pos"):
            return
        body, high = body_of(obs), obs["pos"][2]
        stands = body.get("support") != 0 or bool(body.get("in_water")) or not body.get("fall_time")
        if self.aloft:
            self.top = max(self.top, high)
        else:
            self.top = high if stands else max(self.high, high)
        self.drop, self.aloft, self.high = self.top - high, not stands, high

    def _lets_go(self, obs: dict[str, Any]) -> bool:
        """Running down a steep path she leaves the ground and comes down ever further below. Without a key
        she drops straight down, so she lets go early and runs on once she stands."""
        self._feel(obs)
        if not self.aloft or self.drop < DEEP or self.points and (
                hasattr(self.grid, "drops_here") and self.grid.drops_here(obs["pos"], self.points[0])):
            return False
        trip.because(self.session, "in the air over a steep path: lets go until she stands", self.ref)
        for _ in range(SETTLES):
            after = self.step(P.TurnFile(self.session.seq, SETTLE, False), "let_go")
            if after.get("mode") != 1 or not after.get("pos") or not self.aloft:
                break
        self.gains.clear()
        return True

    def no_fall(self, obs: dict[str, Any]) -> bool:
        """However fast she came down: it was not deep, and she is in the air yet or on her way again."""
        if self.drop >= solid.FALL or self.aloft:
            return self.drop < solid.FALL  # in the air she lets go first
        way = [p for p in (self.left_from, *self.points[:3]) if p]
        spots = [edge_aim(obs["pos"], a, b, 0.0) for a, b in zip(way, way[1:], strict=False)]
        return any(max(dist_xy(obs["pos"], s), abs(obs["pos"][2] - s[2])) <= trip.ON_PATH for s in spots)

    def pitch(self, obs: dict[str, Any], aim: list[float], turn: float) -> float:
        """How far to turn the view down: who swims goes where she looks. A path across a river leads along
        its bed, and she goes along at the surface."""
        if self.depth is not None:
            aim = [*aim[:2], self.depth]
        elif (up := self.comes_up(obs, aim)) is not None:
            return up
        elif self.points and submerged(obs) and (top := self._open_water(obs)) is not None:
            aim = [*aim[:2], top - lava.AFLOAT]
        elif self.points and not submerged(obs):
            aim = [*aim[:2], obs["pos"][2]]  # with her head in the air as long as nothing is in the way
        return swim_pitch(obs, aim, dist_xy(obs["pos"], aim), SWIM_EYE)

    def comes_up(self, obs: dict[str, Any], to: list[float]) -> float | None:
        """The pitch for who is deep in open water and goes straight to something on the land: first all the
        way up. batch1_good_232 swam from the bed of a lake at a house on an island, into its rock."""
        if self.points or not submerged(obs):
            return None
        top = self._open_water(obs)
        return None if top is None or to[2] <= top else swim_pitch(obs, [*to[:2], top], 0.0)

    def _open_water(self, obs: dict[str, Any]) -> float | None:
        """The height of the water she is in, with nothing but the sky over it."""
        world = getattr(self.session, "world", None)
        if P.is_interior(obs) is not False or not hasattr(world, "water"):
            return None
        return world.water(obs.get("cell_id"))

    def _before_the_blade(self, obs: dict[str, Any], hold: int) -> None:
        """Stand still until it has swung past."""
        since = obs.get("world_frame")
        if back := getattr(self.session, "_swing_back", None):
            trip.because(self.session, "rocks come down over her: back the way she came", self.ref)
            turn = P.bearing_deg(obs["pos"], P.yaw_deg_of(obs) or 0.0, back)
            self.step(walk_step(self.session.seq, turn), "swing_back")
            trip.waited(self.session, since)
        else:
            trip.because(self.session, "a trap moves across the way: waits for it to pass", self.ref)
            self.step(P.TurnFile(self.session.seq, hold, False), "swing_wait")
            trip.waited(self.session, since)
            trip.because(self.session, "runs through behind it", self.ref)
        self.gains.clear()

    # Held up

    def at_it(self, obs: dict[str, Any]) -> bool:
        """For whoever walks to a thing: whether it is the thing itself that holds her up."""
        return False

    def other_way(self, obs: dict[str, Any], goal: list[float]) -> bool:
        """For whoever knows other spots to go to instead. True when a path to one is laid."""
        return False

    def last_way(self, obs: dict[str, Any]) -> ActionResult | bool:
        """For whoever may open doors that are not on the path. True when it is worth going on."""
        return False

    def dives(self, obs: dict[str, Any], goal: list[float]) -> bool:
        """What holds her up in the water has an opening under it, or she is not at its height yet."""
        if not self.indoors or not (submerged(obs) or body_of(obs).get("swimming") == 1):
            return False
        depth = footing.opening(self.session, obs, self.points[0] if self.points else goal)
        if depth is None or abs(depth - (obs["pos"][2] if self.depth is None else self.depth)) < (
                STUCK_MIN_PROGRESS):
            return False
        trip.because(self.session, "the way on is under water: dives", self.ref)
        self.depth = depth
        self.gains.clear()
        return True

    def swims_round(self, obs: dict[str, Any], goal: list[float]) -> bool:
        """Off the paths a wall under water holds her up: through the open water round it, or out from under a
        rock to the air. Once a walk."""
        if self._swam_round or self.points or not submerged(obs):
            return False
        up = not self.indoors and self.comes_up(obs, goal) is not None
        if not (up or self.indoors):
            return False
        if not (way := dive.to_air(self.session, obs) if up else dive.way(self.session, obs, goal)):
            return False
        self._swam_round, self.depth = True, None
        trip.because(self.session, "a wall under water is in the way: swims round it", self.ref)
        _, steps, frames = dive.along(self.session, way, up=up)
        self.spent({"steps": steps, "frames": frames})
        self.gains.clear()
        return True

    def _on_the_floor(self, obs: dict[str, Any], goal: list[float], held: bool) -> bool:
        """What the paths do not tell: a rock too steep to walk up, a block across the way, a fall from it."""
        if self.indoors and body_of(obs).get("swimming") == 1 and not (held and footing.stands(
                self.session, obs)):
            return False  # her feet are on no floor
        lost = self.points and not self.indoors and footing.off(self.session, obs, self.points[0])
        if not (held or lost or footing.astray(self.session, self.grid, obs, self.points, goal)):
            return False
        way = footing.past(
            self.session, self.grid, self.points, goal, self.ref, blocked=held, gates=self.gates)
        if way is None:
            return False
        self.spent(way)
        self.gains.clear()
        if way["outcome"] == "past":
            self.rung, self.goal = 0, None
            if points := way.get("points"):
                self.lay(self.session.cur, points, goal)
        return way["outcome"] == "past" or bool(way.get("over"))

    def leaves_the_path(self, goal: list[float]) -> bool:
        """Over the ground itself to what lies high above or deep below the end of the path. Once a walk, and
        only in the open: under a roof doors and ledges lead there. True when it is worth going on."""
        if self.indoors or self._left_it:
            return False
        self._left_it = True
        way = footing.past(self.session, None, [], goal, self.ref, gates=self.gates)
        if way is None:
            return False
        self.spent(way)
        self.gains.clear()
        if way["outcome"] == "past" and (points := way.get("points")):
            self.lay(self.session.cur, points, goal)
        return way["outcome"] == "past" or bool(way.get("over"))

    def _get_loose(self, obs: dict[str, Any], goal: list[float]) -> ActionResult | None:
        trip.another_way(self.session)
        link = self._bar(obs, goal)
        trip.because(self.session, going_round(link), self.ref)
        if link == "round":
            self.goal = None
            self.gains.clear()
            return None
        if self.other_way(obs, goal) or self._other_side(obs, goal) or self._draws_off(obs, goal):
            return None
        # The next plan goes round where this one got stuck: the point ahead, or on the leg off the paths the
        # point it left from. A link has its price already.
        if link != "through":
            self._leave_out(goal)
        # Between two such places each run to the other one gave her all the tries again, and it never ended.
        self.rung = max(self.rung, sum(math.dist(p, obs["pos"][:3]) <= LADDER_RESET for p in self._tried))
        if self.rung >= len(UNSTUCK) and not self.light and (hop := climb.up(self.session)) is not None:
            self.spent(hop)
            self.gains.clear()
            if hop["outcome"] == "climbed":
                trip.because(self.session, "jumped up onto the walkway above her", self.ref)
                self.rung, self.goal = 0, None
                return None
            obs = self.session.cur
        if self.rung >= len(UNSTUCK):
            if (end := self.last_way(obs)) is not False:
                return None if end is True else end
            if block := self.lock_met(obs):
                return self._end("locked_door", blocked_by=block)
            return self._end("stuck")
        self.goal = None
        trip.because(self.session, "stuck: jumps and steps aside, then plans the way again", self.ref)
        self._freed[-1:] = [list(obs["pos"])]
        self._tried.append(list(obs["pos"][:3]))
        self.gains.clear()
        after = self.step(unstuck_step(self.session.seq, self.rung), f"unstuck{self.rung + 1}")
        self.rung += 1
        self._freed.append(list(after.get("pos") or self._freed[-1]))
        return None

    def _draws_off(self, obs: dict[str, Any], goal: list[float]) -> bool:
        """Those who follow her stand still as long as she is near, and in a narrow nobody gets past them.
        Pushing wedges them in for good: four Everscamps in a flooded passage of Nornal ended four sessions.
        So she goes back to where it is wide, and comes again once they are there."""
        if self._draws >= DRAWS or self._turn_at or not self.rung:
            return False
        ahead = self.points[0] if self.points else goal
        after_her = companions.followers(obs) - {self.ref}
        who = [r["pos"] for r in in_the_way(obs, ahead) if r["ref"] in after_her]
        if not who or not (back := self._came_by(obs, who)):
            return False
        self._draws += 1
        trip.because(self.session, "those who follow her fill the way: goes back until they have come out",
                     self.ref)
        self.lay(obs, back, goal)
        self._turn_at = back[-1]
        return True

    def _came_by(self, obs: dict[str, Any], who: list[list[float]]) -> list[list[float]]:
        """Her own steps back from here, without the loops, to where she is far enough off, or to the end of a
        shorter dead end. Not by the paths: those of Nornal end under water where she has to turn."""
        here, back, best = list(obs["pos"][:3]), [], []
        for cell, at in reversed(getattr(self.session, "_trail", None) or ()):
            if cell != str(obs.get("cell_id")) or any(math.dist(at, w) < math.dist(at, here) for w in who):
                break
            again = next((i for i, p in enumerate(back) if math.dist(p, at) <= WAYPOINT_ARRIVE), None)
            back = [*(back if again is None else back[:again]), list(at)]
            if not best or math.dist(at, here) > math.dist(best[-1], here):
                best = back
            if math.dist(at, here) >= BACK_OFF:
                break
        return best if best and math.dist(best[-1], here) >= BACK_OFF / 3 else []

    def _let_them_come(self) -> None:
        """She stands still until nobody who follows her comes nearer any more. Then all is as at first."""
        self._turn_at, still, far = None, 0, math.inf
        for _ in range(DRAW_STEPS):
            since = self.session.cur.get("world_frame")
            obs = self.step(P.TurnFile(self.session.seq, 30, False), "let_them_come")
            trip.waited(self.session, since)
            after_her = companions.followers(obs)
            now = sum(r["dist"] for r in P.nearby_raw(obs) if r["ref"] in after_her)
            still, far = (0 if now < far - GRIND else still + 1), min(far, now)
            if obs.get("mode") != 1 or still >= STILL:
                break
        self.avoid[:] = [p for p in self.avoid if p not in self._left_out]
        self._left_out.clear()
        self._freed.clear()
        self._tried.clear()
        self.rung = 0
        self.again()

    def lock_met(self, obs: dict[str, Any]) -> str | None:
        """The locked door met on this walk that may be why she is stuck here, not one far back on the way."""
        close = sorted((dist_xy(obs["pos"], at), ref) for ref, at in self.locks.items())
        return close[0][1] if close and close[0][0] <= LOCK_NEAR else None

    def _bar(self, obs: dict[str, Any], goal: list[float]) -> str:
        """Between two linked points of the paths the link gets a price, for this walk and the later ones:
        "round" when the plan now leads another way, "through" when it still leads over this link and has to
        be freed. "unknown" when it is no such link.

        Not with somebody standing there: they move on."""
        grid, points = self.grid, self.points
        if not points or self.left_from is None or not hasattr(grid, "block") or in_the_way(obs, points[0]):
            return "unknown"
        ahead = list(points[0])
        if not grid.block(list(self.left_from), ahead) and not grid.block(list(obs["pos"]), ahead):
            return "unknown"
        way = near.route(grid, obs["pos"], goal, self.avoid, off_factor=near.OFF_GRID_LAND)
        first = way[:2] if len(way) > 1 and dist_xy(way[0], obs["pos"]) <= WAYPOINT_ARRIVE else way[:1]
        return "through" if not way or ahead in [list(p) for p in first] else "round"

    def _other_side(self, obs: dict[str, Any], goal: list[float]) -> bool:
        """Come at the next point from another side, when no way does without it. Once for each point."""
        points = self.points
        if not self.indoors or not points or tuple(points[0]) in self._turned or not hasattr(
                self.grid, "other_side") or not self._splits(goal):
            return False
        self._turned.add(tuple(points[0]))
        way = self.grid.other_side(obs["pos"], points[0], self.avoid)
        if not way or route_length(obs["pos"], way, points[0]) > ROUND_MAX:
            return False
        self.lay(obs, [*way, *points], goal)
        return True

    def _splits(self, goal: list[float]) -> bool:
        """Whether the paths fall in two without the next point."""
        points = self.points
        return hasattr(self.grid, "splits") and self.grid.splits(
            points[0], points[1] if len(points) > 1 else goal)

    def _leave_out(self, goal: list[float]) -> None:
        if self.points:
            if not self._splits(goal):
                self._left_out.append(list(self.points[0]))
                self.avoid.append(self._left_out[-1])
        elif self.left_from is not None:
            self._left_out.append(list(self.left_from))
            self.avoid.append(self._left_out[-1])

    def _end(self, outcome: str, **more: Any) -> ActionResult:
        return ActionResult.from_legacy(WORD, {"outcome": outcome, **more})


def in_the_way(obs: dict[str, Any], ahead: Any) -> list[dict[str, Any]]:
    """Who stands close by, between her and the spot she walks to. Not somebody beside or behind her: the
    guard at the gate of Castle Anvil was taken for the reason while she walked at the closed gate."""
    if not obs.get("pos"):
        return []
    left = dist_xy(obs["pos"], ahead)
    return [r for r in P.nearby_raw(obs) if r["type"] in ("NPC_", "CREA") and not r["dead"]
            and r["dist"] <= IN_THE_WAY and dist_xy(r["pos"], ahead) < left]


def going_round(link: str) -> str:
    return {"round": "something bars the way: takes another one",
            "through": "something bars the only way: tries to get past it"}.get(
                link, "something is in the way: looks for a way round it")
