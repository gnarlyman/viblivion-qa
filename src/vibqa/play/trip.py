"""One request, one trip (AI-368, docs/AI_PLAY_NAVIGATION.md, step 1).

The walkers in skills.py stop for many reasons, and most of them are no reason to end the trip. Of 730 walks
in nine Kvatch runs 21 percent ended at our own timer and 12 percent at a trap warning, and 91 such warnings
cost 8 health. Of 1,894 walks cut off by the timer in all sessions 1,432 were getting nearer. Here it is one
walk, with one memory of what was in the way, for as long as she gets somewhere and is not badly hurt. Only an
enemy that does not come, or something beside the way, makes it several legs.

An enemy within a storey of her level ends the trip: 73 of 79 such that ended a walk came at her within 8
seconds. One farther up or down does not, see reach.apart. Every enemy about is watched at every step.

The user: "does this mean when she decides to go somewhere she will ignore everything else". The timer had
given her a look around: after 641 of 1,916 such stops she asked for something else. So the walkers ask
`heed` at every step whether something has come up. A quest that moves on ends the trip. A useful thing beside
the way is taken in passing (wayside.py).

VIBQA_TRIP=0 gives the single walks back, VIBQA_WAYSIDE=0 trips without stops on the way.
"""

from __future__ import annotations

import math
import os
from collections.abc import Callable
from typing import Any

from vibqa.play import breath, companions, foes, hazards, heels, hurting, levers, lifts, reach
from vibqa.play import protocol as P
from vibqa.play.combat.movement import WalkResult
from vibqa.play.nav import ask, traps
from vibqa.play.nav.memory import fall_place
from vibqa.play.state.memory import world_memory

ON = os.environ.get("VIBQA_TRIP", "1") != "0"
STOPS = os.environ.get("VIBQA_WAYSIDE", "1") != "0"
GAIN = 50.0  # units nearer to the goal than ever before on this trip: she gets somewhere
GROUND = (200.0, 150.0)  # new ground is a square this wide and high that this trip has not been in
STILL = 10.0  # units: she has not moved
MOVES = 150.0  # units: a goal that went this far LATELY is on the move
PATIENCE = 8 * P.SHIM_FPS  # neither nearer nor on new ground: she gets nowhere. The old timer, in effect
# Over new ground but no nearer: a way round, about a town wall for example. Not for ever, and longer when it
# is far. Of 2,485 recorded walks over 8 seconds that arrived, 30 seconds would have ended 16. These end none.
NO_GAIN, NO_GAIN_FAR = 45 * P.SHIM_FPS, 0.1  # and frames for each unit still to go
NO_GAIN_MOVING = 10 * P.SHIM_FPS  # a target that keeps its distance is as fast as she is
LATELY = 5 * P.SHIM_FPS  # MOVES in this time: it is on the move now, not only when she set out
PACE = 0.6  # of her own way in that time. A bandit strolling at under half her speed does not get away
LOOK_AHEAD = 700.0  # units between two looks for traps that have come into sight
LONGEST = 600 * P.SHIM_FPS
ROOTED, ON_THE_SPOT = 20 * P.SHIM_FPS, 60.0  # frames of walking within so many units: she is held fast
MEET = 1500.0  # engagement.CONTACT: an enemy farther off than this is no matter yet
NEAR = 700.0  # one on another floor that sets out towards us matters from here on
FIT = 0.6  # share of full health below which a hit ends the trip
SPEND = 0.3  # share of full health one trip may cost before the player is asked
PRESSED = 0.15  # and with less than this not even a run past enemies goes on, once nothing is left to drink
MET = "An enemy is coming and ended this walk. Meet it here, or go on if the way is clear."
OUTRUN = "It keeps its distance: it is as fast as you, or faster. Wait for it to stop, or let it go."
MOVED_ON = "The quest moved on while you walked. See what it asks for now. The same request walks on."
BESIDE = "beside_the_way"  # never leaves this module
MAP_AGAIN = "map_again"  # for preparation.ride alone
AWAY = 4000.0  # units from where the game first refused the map because of enemies: look at it again


def rushing(session: Any) -> bool:
    """She runs past enemies: no stop for a fight, and healing potions on the way. The Great Gate stood open,
    and each walk to it ended after a few steps, because an enemy was near or had hit her (AI-682)."""
    return bool(getattr(session, "_past_enemies", False))


def _foes(obs: dict[str, Any], *, let_go: bool = False) -> list[tuple[str, dict[str, Any]]]:
    """Living enemies after us, with `let_go` also those marked `away`."""
    out = []
    for actor in obs.get("nearby") or ():
        ref = P.parse_hex_id(actor.get("ref"))
        after_us = actor.get("hostile") == 1 or let_go and actor.get("hostile_game") == 1
        if (after_us and ref and ref != P.PLAYER_REF and actor.get("ft") in (35, 36) and actor.get("pos")
                and not actor.get("dead")):
            out.append((P.fmt_id(ref), actor))
    return out


def _about(obs: dict[str, Any]) -> set[str]:
    """Every enemy within MEET, those that were let go too."""
    pos = obs.get("pos")
    return {ref for ref, foe in _foes(obs, let_go=True) if math.dist(pos[:3], foe["pos"][:3]) <= MEET
            } if pos else set()


def coming(session: Any, obs: dict[str, Any], *, walking: bool = False) -> str | None:
    """An enemy the trip has to stop for: on her level, more or less, or near and getting nearer. While she is
    `walking`, one on her level that is still far off has to have set out."""
    if rushing(session):
        return None
    pos = obs.get("pos")
    for ref, foe in _foes(obs) if pos else ():
        gap = math.dist(pos[:3], foe["pos"][:3])
        if gap > MEET:
            continue
        near, level = gap <= NEAR, not reach.apart(obs, foe)
        if (level and (near or not walking) or (level or near) and reach.closing(session, obs, ref)) and not (
                levers.kept_from_her(session, foe["pos"])):
            return ref
    return None


def _quest(obs: dict[str, Any]) -> tuple:
    return obs.get("active_quest"), obs.get("active_quest_stage")


class _Trip:
    def __init__(self, session: Any, where: Callable[[], list[float] | None], goal: str | None):
        obs = session.cur
        self.session, self.where, self.goal = session, where, goal
        self.hp0, self.quest = obs.get("hp"), _quest(obs)
        self.best, self.ground = self.gap(), {self.square()}
        self.left = math.inf  # the least there was still to go along the planned way
        # The frames at which she was last nearer than ever, and last on ground this trip had not seen.
        self.gained = self.fresh = obs.get("world_frame")
        # Where the goal was LATELY, and she.
        self.goals = [(self.fresh, list(goal), obs.get("pos"))] if (goal := where()) else []
        self.traps_at = obs.get("pos")  # where she last looked for traps
        self.breathless = _short_of_air(obs)
        self.falls = len(self.fallen())  # noted before this trip
        self.over = False  # she gets nowhere
        self.blocked: list[list[float]] = []  # where she ran into something
        self.spot: tuple[int, list[float], int] | None = None  # she walks about here: since when, until when
        self.worked: set[str] = set()  # the gates and lifts whose switch she has tried
        self.passed: list[str] = []  # what would have ended the walk before
        self.ended: tuple[Any, list[float]] | None = None  # how and where the last leg did
        # Someone who walks about does not wait. In meet_b_3 she had a guard under the crosshair and turned
        # back to a shelf three times.
        self.stops = STOPS and bool(getattr(session, "_errand", False)) and not (
            rushing(session) or _alive(obs, self.goal))
        self.dry = False  # nothing left to drink on a run past enemies
        self.heels = heels.Heels(self.hp0)  # who strikes her on such a run
        self.busy = False  # at something beside the way
        self.must = False  # and the way leads on only when that is done
        self.spent = 0  # frames of that
        self.looked: int | None = None
        self.beside: dict[str, Any] = {}
        self.took: dict[str, int] = {}
        self.tried: set[str] = world_memory(session).wayside_tried

    def fallen(self) -> list[Any]:
        """The spots in this place at which she fell."""
        spots = getattr(self.session, "fall_spots", None) or {}
        return spots.get(fall_place(self.session, self.session.cur.get("cell_id")), [])

    def square(self) -> tuple | None:
        pos = self.session.cur.get("pos")
        wide, high = GROUND
        return pos and (self.session.cur.get("cell_id"), pos[0] // wide, pos[1] // wide, pos[2] // high)

    def gap(self) -> float:
        pos, goal = self.session.cur.get("pos"), self.where()
        return math.dist(pos[:3], goal[:3]) if pos and goal else math.inf

    def outrun(self) -> bool:
        """The goal is on the move, and about as fast as she is."""
        goal, pos = self.where(), self.session.cur.get("pos")
        if not goal or not self.goals:
            return False
        _, then, mine = self.goals[0]
        went = math.dist(goal[:3], then[:3])
        return went > MOVES and (not pos or not mine or went >= PACE * math.dist(pos[:3], mine[:3]))

    def stalled(self, obs: dict[str, Any], left: float | None = None) -> bool:
        """Whether she gets nowhere: not even on new ground for a while, or no nearer for a long while. Nearer
        is also less to go than ever along the planned way, `left`. shara_after_018 walked from Anvil's
        harbor round the town, away from her goal for 88 seconds, and was stopped with half the way done."""
        now = obs.get("world_frame")
        if not isinstance(now, int) or not isinstance(self.gained, int):
            return False
        gap, square = self.gap(), self.square()
        if left is not None and left < self.left - GAIN:
            self.left, self.gained, self.fresh = left, now, now
        if goal := self.where():
            self.goals.append((now, list(goal), self.session.cur.get("pos")))
            while len(self.goals) > 1 and now - self.goals[1][0] >= LATELY:
                self.goals.pop(0)
        if gap < self.best - GAIN:
            self.best, self.gained, self.fresh = gap, now, now
        elif square not in self.ground:
            self.fresh = now
        self.ground.add(square)
        limit = NO_GAIN_MOVING if self.outrun() else NO_GAIN + (
            NO_GAIN_FAR * self.best if math.isfinite(self.best) else 0.0)
        self.over = now - self.fresh >= PATIENCE or now - self.gained >= limit
        return self.over

    def rooted(self, obs: dict[str, Any]) -> bool:
        """Whether she has walked on one spot for ROOTED, on whatever errand. `stalled` does not look while
        she is on her way to a switch, and batch1_good_073 pushed at a door for ten minutes (AI-861)."""
        now, pos = obs.get("world_frame"), obs.get("pos")
        if not isinstance(now, int) or not pos:
            return False
        since, spot, last = self.spot or (now, pos, now)
        if math.dist(spot[:3], pos[:3]) > ON_THE_SPOT or not 0 <= now - last <= 2 * P.SHIM_FPS:
            since, spot = now, pos  # elsewhere, or she has stood waiting for something
        self.spot = since, list(spot), now
        return now - since >= ROOTED

    def another_way(self) -> None:
        """The way was blocked and she takes another: ground she has seen is new again. Before, 2,000 units
        back out of a dead end were cut off after 8 seconds, and every next request ran in again."""
        self.ground, self.fresh = {self.square()}, self.session.cur.get("world_frame")

    def fit(self, obs: dict[str, Any], share: float = FIT) -> bool:
        """Whether she has this share of her health left and the trip has not cost her too much of it."""
        hp, full = obs.get("hp"), (obs.get("possessions") or {}).get("max_hp")
        if not isinstance(hp, (int, float)) or not isinstance(full, (int, float)) or full <= 0:
            return share == 0.0
        if rushing(self.session):
            return hp > PRESSED * full or not self.dry
        spent = self.hp0 - hp if isinstance(self.hp0, (int, float)) else 0.0
        return hp >= share * full and spent <= SPEND * full

    def thirsty(self) -> bool:
        """On a run past enemies: hurt enough for a potion, with what works in her already counted in."""
        from vibqa.play import care, combat_magic, preparation

        if not rushing(self.session) or self.dry:
            return False
        coming_up, working = combat_magic.healing_to_come(self.session.cur)
        return working < care.AT_ONCE and preparation.nearly_dead(self.session, coming_up)

    def run_down(self, obs: dict[str, Any]) -> dict[str, Any] | None:
        """How a run past enemies ends when one of them would kill her before she is there."""
        if not rushing(self.session):
            return None
        row, hint = self.heels.feel(self.session, obs, self.gap()), heels.HINT
        if row is None:
            row, hint = self.heels.hemmed(self.session, obs), heels.HEMMED
        return row and {"outcome": "hostile_near", "hostile": row["ref"], "hint": hint}

    def drink(self) -> dict[str, Any]:
        """The game stands still while she is in her pack."""
        from vibqa.play import care

        began = self.session.cur.get("world_frame")
        out = care.drink_under_fire(self.session)
        self.dry = not out["uses"]
        self.stood(began)
        return out

    def goes_on(self, leg: dict[str, Any]) -> bool:
        """Whether this end of a leg is no end of the trip."""
        session, why = self.session, leg.get("outcome")
        obs = session.cur
        if (why not in ("timeout", "hazard_near", "hostile_near", "hp_drop") or not leg.get("frames")
                or obs.get("mode") != 1 or obs.get("fade_lock") or self.over or hurting.turn_back(session)
                or coming(session, obs, walking=why in ("timeout", "hazard_near"))):
            return False
        before, self.ended = self.ended, (why, list(obs.get("pos") or ()))
        if before and before[0] == why and math.dist(before[1], self.ended[1]) < STILL:
            return False  # the same again without a step
        if why == "timeout":  # she may have set out wounded, but not go on while she is losing health
            return self.fit(obs, 0.0) and not self.stalled(obs)
        if not self.fit(obs):
            return False
        # Hurt by something unknown: better look first.
        return why != "hp_drop" or rushing(session) or bool(
            _about(obs) or hazards.nearby(session, obs, limit=hazards.HURTS))

    def sees_something(self, obs: dict[str, Any]) -> bool:
        """Whether something worth a few steps aside lies beside her now."""
        from vibqa.play import wayside

        now = obs.get("world_frame")
        if not self.stops or self.spent >= wayside.SPEND or not isinstance(now, int) or (
                self.looked is not None and 0 <= now - self.looked < wayside.LOOK):
            return False
        self.looked = now
        if _about(obs) or not self.fit(obs):
            return False
        self.beside = wayside.spot(self.session, obs, self.tried | {self.goal}, self.where()) or {}
        return bool(self.beside)

    def stood(self, since: Any) -> None:
        """The time since then was no walking, so it says nothing about how she gets on."""
        self.spot = None
        if isinstance(self.gained, int) and isinstance(since, int):
            self.fresh = self.session.cur.get("world_frame", since)
            self.gained += self.fresh - since

    def work(self, gate: Any) -> dict[str, Any]:
        """Go to the lever of this gate and use it."""
        self.busy = self.must = True
        began = self.session.cur.get("world_frame")
        try:
            out = levers.pull(self.session, gate)
        finally:
            self.busy = self.must = False
        self.stood(began)
        self.another_way()
        return out

    def call(self, ref: str) -> dict[str, Any]:
        """Have the lift come that this way leads onto."""
        self.busy = True
        began = self.session.cur.get("world_frame")
        try:
            out = lifts.call(self.session, ref)
        finally:
            self.busy = False
        self.stood(began)
        self.another_way()
        return out

    def land(self) -> dict[str, Any]:
        """After a fall: "landed" when she is unhurt and still on a mapped path. She runs down steep steps
        faster than she drops, so stairs in Bruma and two guild houses ended nine walks as falls (AI-440)."""
        from vibqa.play import navguide, skills

        session, before = self.session, self.session.cur
        down = _land(session)
        obs, mapped = session.cur, None
        hurt = (before.get("hp") or 0) - (obs.get("hp") or 0)
        if (obs.get("mode") == 1 and obs.get("pos") and obs.get("cell_id") == before.get("cell_id")
                and self.passed.count("fell") < STAIRS and hurt < 5):
            mapped = navguide._nearest_segment(skills.nav_for(session, obs), obs["pos"])
        if (not mapped or max(mapped["distance"], mapped["dz"]) > ON_PATH
                or coming(session, obs, walking=True)):
            return {**down, "outcome": "fell"}
        # What was noted as a ledge to keep away from is a flight of steps.
        del self.fallen()[self.falls:]
        self.another_way()
        return {**down, "outcome": "landed"}

    def step_aside(self) -> dict[str, Any]:
        from vibqa.play import wayside

        self.tried.add(self.beside["ref"])
        self.busy, began = True, self.session.cur.get("world_frame")
        try:
            out = wayside.take(self.session, self.beside)
        finally:
            self.busy = False
        self.stood(began)
        self.spent += int(out.get("frames") or 0)
        for name, n in (out.get("took") or {}).items():
            self.took[name] = self.took.get(name, 0) + n
        return out


def _alive(obs: dict[str, Any], ref: str | None) -> bool:
    return bool(ref) and any(
        r["ref"] == ref and r["type"] in ("NPC_", "CREA") and not r.get("dead") for r in P.nearby_raw(obs))


def _short_of_air(obs: dict[str, Any]) -> bool:
    from vibqa.play import skills

    left = skills._breath_pct(obs)
    return left is not None and left < skills.LOW_BREATH_PCT


def on(session: Any) -> bool:
    return getattr(session, "_trip", None) is not None


def because(session: Any, why: str | None, ref: str | None = None) -> None:
    """Why the next steps of a skill are taken goes into their records. rt_life_03 looked at the floor twenty
    times, and its log had twenty looks and no word of what she was looking for (AI-578)."""
    session.why = {"why": why, **({"ref": ref} if ref else {})} if why else None


def another_way(session: Any) -> None:
    """A walker tells that something was in the way, and that it goes round."""
    if trip := getattr(session, "_trip", None):
        if pos := session.cur.get("pos"):
            trip.blocked.append(list(pos))
        trip.another_way()


def waited(session: Any, since: Any) -> None:
    """A walker tells that it stood still on purpose. shara_kv_tr5 and tr6 let a patrol pass, ten seconds, and
    the trip ended after eight of them because she got nowhere."""
    if trip := getattr(session, "_trip", None):
        trip.stood(since)


def new_traps(session: Any, obs: dict[str, Any], grid: Any) -> bool:
    """Whether traps have come into sight since the way was planned, so that it has to be planned again. A
    trip does not stop at them any more, so nothing else would make her look: in a probe she ran over a plant
    3,000 units on, with a way round it 450 aside."""
    trip, pos = getattr(session, "_trip", None), obs.get("pos")
    if not trip or trip.busy or not pos or not hasattr(grid, "risk") or (
            trip.traps_at and math.dist(pos[:3], trip.traps_at[:3]) < LOOK_AHEAD):
        return False
    trip.traps_at, known = list(pos), len(grid.risk)
    hazards.prepare(session, obs, grid)
    return len(grid.risk) > known


def heed(session: Any, obs: dict[str, Any], left: float | None = None, goal: Any = None
         ) -> dict[str, Any] | None:
    """Asked at each step of a walk: has something come up that ends this leg? `left` is what is still to go
    along the planned way to `goal`."""
    trip = getattr(session, "_trip", None)
    if not trip or obs.get("mode") != 1:
        return None
    if rushing(session):
        if over := trip.run_down(obs):
            return over
        if trip.thirsty():
            return {"outcome": "hp_drop"}
    elif told := companions.heed(session, obs):
        return told
    if foe := coming(session, obs, walking=True):
        return {"outcome": "hostile_near", "hostile": foe, "hint": MET}
    if hurting.turn_back(session):
        return {"outcome": hurting.NAME}
    if traps.within(session):  # that has a price, and nothing else says whether to go on
        if not traps.paying(session, left, goal):
            return {"outcome": "hp_drop"}
    elif not trip.fit(obs, 0.0):
        return {"outcome": "hp_drop"}
    # One who sets out like that has been told.
    if breath.ends(session, obs, left=left) and not trip.breathless:
        return {"outcome": "low_breath"}
    if trip.rooted(obs):
        return {"outcome": "timeout"}
    if trip.busy:
        return None
    if _quest(obs) != trip.quest:
        return {"outcome": "quest_moved_on", "hint": MOVED_ON}
    if trip.stalled(obs, left):
        return {"outcome": "timeout"}
    if (refused := getattr(session, "_map_refused_at", None)) and not _about(obs) and (
            math.dist(refused[0][:2], obs["pos"][:2]) >= refused[1]) and not foes.blockers(session, obs):
        return {"outcome": MAP_AGAIN}
    return {"outcome": BESIDE} if trip.sees_something(obs) else None


def met(session: Any, obs: dict[str, Any]) -> str | None:
    """An enemy that has come up while she aims, or waits for a door to open, on a trip."""
    return coming(session, obs, walking=True) if getattr(session, "_trip", None) else None


def past(session: Any, obs: dict[str, Any], risk: dict[str, Any]) -> bool:
    """Whether she walks on past this trap. The warning comes once, and only real damage ends a trip. A thing
    beside the way is not worth one. A lever is: the darts along the hall to the handle of the drawbridge in
    Fangs of the Serpent warned three times, and shara_after_046 was told that it was out of reach.

    Nor does it end a flight. The way there keeps off every trap it can, and to stop beside one with enemies
    behind her is worse than the trap: batch1_good_147 set out twice from four of them, stood still both
    times for the darts of the same corridor, and died there. Nor does it in the area of a trap that fires at
    her already: each stop there costs more, and whether she can pay for the walk is asked at each step."""
    if getattr(session, "_running_from", None) or traps.within(session):
        return True
    trip = getattr(session, "_trip", None)
    if not trip or trip.busy and not trip.must or not trip.fit(obs) or coming(session, obs, walking=True):
        return False
    trip.passed.append("hazard_near")
    return True


# What ends a leg without saying anything about the way itself.
CAME_UP = ("menu_opened", "hostile_near", "hp_drop", "low_breath", "quest_moved_on", BESIDE, MAP_AGAIN,
           companions.ATTACKED)


def errand(session: Any, walk: Callable[[], dict[str, Any]], *, past_enemies: bool = False) -> dict[str, Any]:
    """A walk the player asked for. Only these stop for what lies beside the way, not the walks of a fight, a
    flight or a search."""
    session._errand, session._past_enemies = True, past_enemies
    try:
        return walk()
    finally:
        session._errand = session._past_enemies = False


KEEPER = 1500.0  # units from a locked door: somebody on the way to it
KEEPER_LOOK, KEEPER_LOOKS = P.SHIM_FPS // 2, 40


def let_in(session: Any, door: str | None) -> dict[str, Any]:
    """Wait at a locked door while somebody walks up to open it. The jailor of Bruma told shara_after_048 that
    she could see the prisoner, got up and followed her to the door. She had given up after six seconds."""
    from vibqa.play import skills

    out = {"outcome": "locked_door", "steps": 0, "frames": 0}
    before: dict[str, float] = {}
    came, idle = False, 0
    while door and idle < (6 if came else 3) and out["steps"] < KEEPER_LOOKS and session.cur.get("mode") == 1:
        rows = P.nearby_raw(session.cur)
        at = next((r["pos"] for r in rows if r["ref"] == door), None)
        now = {r["ref"]: math.dist(r["pos"][:2], at[:2]) for r in rows if at and r["type"] == "NPC_"
               and not r["dead"] and not r["hostile"]}
        if skills.gate_seen(session, door) == "open":
            return {**out, "outcome": "let_in"}
        if not any(far <= KEEPER for far in now.values()) or met(session, session.cur):
            break
        nearer = any(far <= KEEPER and before.get(ref, 0.0) - far >= STILL for ref, far in now.items())
        came, idle, before = came or nearer, 0 if nearer else idle + 1, now
        obs = session.step(P.TurnFile(session.seq, KEEPER_LOOK, False), "let_in")
        out["steps"] += 1
        out["frames"] += int(obs.get("frames_run") or KEEPER_LOOK)
    return out


STAIRS, ON_PATH = 3, 120.0  # so many flights of steps on one trip, and units from a mapped path
LANDING = 10  # frames between two looks at whether she has landed
LONGEST_FALL = 10 * P.SHIM_FPS


def _land(session: Any) -> dict[str, int]:
    """Nothing can be decided in the air. stop_a_s2 was asked for three decisions during one fall."""
    frames = steps = 0
    while frames < LONGEST_FALL and session.cur.get("mode") == 1 and (pos := session.cur.get("pos")):
        obs = session.step(P.TurnFile(session.seq, LANDING, False), "land")
        steps, frames = steps + 1, frames + int(obs.get("frames_run") or LANDING)
        if not obs.get("pos") or pos[2] - obs["pos"][2] <= LANDING:  # slower than a walk downhill
            break
    return {"steps": steps, "frames": frames}


def run(session: Any, leg: Callable[[], dict[str, Any]], where: Callable[[], list[float] | None],
        go: Callable[[list[float]], dict[str, Any]] | None = None, goal: str | None = None) -> dict[str, Any]:
    """Walk legs until one of them ends for a reason. `where` tells where the goal is now, `goal` is its ref,
    and `go` walks to the place at which a target went out of sight."""
    began = session.cur.get("cell_id"), session.cur.get("pos")
    out = _run(session, leg, where, go, goal)
    if began[1] and session.cur.get("cell_id") == began[0] and out.get("outcome") != "fell":
        levers.passed(session, began[1])
    if ON and out.get("outcome") == "fell" and "legs" not in out and not getattr(session, "_trip", None):
        down = _land(session)
        out = {**out, **{k: int(out.get(k) or 0) + down[k] for k in down}}
    return out


AT_IT = ("arrived", "arrived_no_target", "wrong_floor")  # the walk is over, and it may stand under a cage


def _run(session: Any, leg: Callable[[], dict[str, Any]], where: Callable[[], list[float] | None],
         go: Callable[[list[float]], dict[str, Any]] | None, goal: str | None) -> dict[str, Any]:
    from vibqa.play import navguide

    if (not ON or not getattr(session, "new_game", False) or getattr(session, "_trip", None)
            or getattr(session, "_walk_under_fire", False) or coming(session, session.cur, walking=True)):
        return leg()
    session._trip = trip = _Trip(session, where, goal)
    parts, passed, gates, stops, worked = [], trip.passed, [], 0, trip.worked
    way, seen = leg, None  # what she walks now, and where a target went out of sight
    # The walkers' own timer rests: `heed` tells when she gets nowhere.
    budget, session.walk_frames = getattr(session, "walk_frames", None), LONGEST

    def walk(part: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        parts.append(out := part())
        gates.extend(out.get("gates") or ())
        return out

    def home(goal_at: Any) -> dict[str, Any] | None:
        """First her own trail, where the path grid knows no way back. What ended it, or None to go on."""
        if not goal_at or not navguide.own_way(session, goal_at):
            return None
        got = walk(lambda: navguide.back(session, goal_at))
        return got if WalkResult.read(got).cut_short or session.cur.get("mode") != 1 else None

    def shut(out: dict[str, Any] | None) -> Any:
        """The gate across the way that a lever opens: it ended this walk, or she knows it from before."""
        goal = where()
        gate = (levers.known_shut(session, goal) or levers.shorter(session, goal)) if out is None else (
            levers.met(session, out, goal) or (
                levers.caged(session, goal) if out.get("outcome") in AT_IT else None))
        if gate and (out is None and reach.over_the_bars(session, trip.goal)
                     or gate.locked and gate.ref == trip.goal):
            return None  # she need not get through it
        return gate if gate and gate.ref not in worked else None

    try:
        if goal_at := where():
            if round_by := ask.off_the_paths(session, session.cur, trip.goal, goal_at):
                return {"outcome": "wrong_floor", "steps": 0, "frames": 0, **round_by}
            if over := trip.run_down(session.cur):
                return {"steps": 0, "frames": 0, **over}
            began = session.cur.get("world_frame")
            levers.settle(session, goal_at)
            trip.stood(began)
        out = {} if (gate := shut(None)) else home(goal_at) or walk(leg)
        while sum(int(x.get("frames") or 0) for x in parts) < LONGEST:
            if out.get("outcome") == BESIDE:
                stops += 1
                got = walk(trip.step_aside)
                if session.cur.get("mode") != 1:
                    out = {"outcome": "menu_opened"}
                    break
                if foe := coming(session, session.cur, walking=True):
                    out = {"outcome": "hostile_near", "hostile": foe, "hint": MET}
                    break
                if WalkResult.read(got).ends_trip and not trip.goes_on(got):
                    out = {k: v for k, v in got.items() if k in ("outcome", "hazard", "hint")}
                    break
            elif gate := gate or shut(out):
                worked.add(gate.ref)
                got = walk(lambda at=gate: trip.work(at))
                if got["outcome"] == levers.OVER:
                    passed.append(f"{got['used']} opened {gate.name}")
                    if gate := shut(None):  # the next one: a raised bridge does not tell that it is up
                        continue
                elif got["outcome"] != levers.SHUT or gate.over or (
                        levers.across(session, where())):  # no way round it
                    out = got
                    break
                gate = None
            elif out.get("outcome") == "lost" and out.get("last_seen") and go and seen is None:
                seen = out["last_seen"]
                way, trip.where = (lambda at=seen: go(at)), (lambda at=seen: where() or at)
                passed.append("lost")
            elif out.get("outcome") == "arrived" and way is not leg:
                way = leg  # nobody here: look once more
            elif out.get("outcome") == "locked_door" and out.get("blocked_by") not in worked and walk(
                    lambda at=out.get("blocked_by"): let_in(session, at))["outcome"] == "let_in":
                worked.add(out["blocked_by"])  # once: an open door that still ends the walk ends the trip
                passed.append("somebody opened the door")
            elif out.get("outcome") == lifts.AWAY and out["lift"] not in worked:
                worked.add(out["lift"])
                if walk(lambda at=out["lift"]: trip.call(at))["outcome"] != lifts.CALLED:
                    break
                passed.append("called the lift")
            elif out.get("outcome") in ("hp_drop", "hostile_near") and (over := trip.run_down(session.cur)):
                out = {**out, **over}
                break
            elif out.get("outcome") == "hp_drop" and trip.thirsty() and walk(trip.drink)["uses"]:
                passed.append("drank")
            elif trip.goes_on(out) or out.get("outcome") == "fell" and walk(trip.land)["outcome"] == "landed":
                passed.append(out["outcome"])
            else:
                break
            out = walk(way)
        if out.get("outcome") == BESIDE:  # LONGEST is over
            out = {**out, "outcome": "timeout"}
        if way is not leg and out.get("outcome") in ("arrived", "stuck", "timeout", "wrong_floor"):
            out = {**out, "outcome": "lost"}
        if seen and (way is not leg or out.get("outcome") == "lost"):
            out = {**out, "last_seen": seen}
        if out.get("outcome") in ("timeout", "hazard_near") and (
                foe := coming(session, session.cur, walking=True)):
            # climb_b_2: nine legs, then "timeout". The next request ran into the enemy that had ended it.
            out = {**out, "outcome": "hostile_near", "hostile": foe, "hint": MET}
        if out.get("outcome") == "hp_drop" and hurting.turn_back(session):
            out = {**out, "outcome": hurting.NAME}
        if out.get("outcome") == "timeout" and trip.outrun():
            out = {**out, "hint": OUTRUN}
        if len(parts) == 1:
            return {**out, "went_on_after": passed} if passed else out
        out = {**out, **{k: sum(int(x.get(k) or 0) for x in parts) for k in ("steps", "frames")},
               "legs": len(parts) - stops, "went_on_after": passed}
        if stops:
            out.update(stops_on_the_way=stops, took_on_the_way=trip.took)
        if gates:
            out["gates"] = gates
        return out
    finally:
        session._trip, session.walk_frames = None, budget
