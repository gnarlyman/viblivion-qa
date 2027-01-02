"""`rt-play` for a character with a life of her own: v1's senses and skills, and no freeze (AI-526).

`situation-v1` knows the journal, the goals, the places, the fights and the chores, and it stops the game for
every question to Sonnet. The first `rt-play` never stopped, and knew none of that: it walked straight ahead
and opened the journal over and over. This is both. `SituationController` still reads the situation, takes the
steps that need no thought (`onward`) and goes on with a fight (`reflex`). Only its question to the model is
replaced:

- Decision 2 picks the next move from a list (`moves`). She lives on meanwhile: each tenth of a second is an
  ordinary turn, with her shield up when an enemy is close. When the world changes first, the question is
  asked anew (`protocol.Overtaken`).
- Sonnet plans in a thread of its own: at the start, during the last step, when the journal moves on, when a
  step fails, or when Decision 2 is in doubt. Its steps join the list when they are there.
- In doubt she does what there is to do on the spot, and does not walk off before the plan is there. Left
  alone with a list where nothing stood out, she went up and down a well and in and out of a shop for five
  minutes, each time 20 to 35 percent sure (AI-533).
- A question needs something to decide. The next step of a new plan, with nobody in the way and nothing new at
  hand, is taken as it stands. Of 237 questions in rt_shara_06 the answer was that step 61 times and "stand
  by" 64 times (AI-549).
"""

from __future__ import annotations

import hashlib
import io
import json
import math
import os
import re
import threading
import time
from collections import deque
from collections.abc import Callable, Container, Mapping
from copy import copy
from dataclasses import asdict, dataclass, field, replace
from datetime import UTC, datetime
from pathlib import Path
from queue import Empty
from statistics import median
from typing import Any

from vibqa.play import (
    afoot,
    alignment,
    archery,
    belongings,
    breath,
    care,
    chores,
    companions,
    duel,
    errands,
    field_repair,
    hearsay,
    heels,
    lava,
    leveling,
    levers,
    lifts,
    locks,
    loot,
    market,
    onward,
    potions,
    preparation,
    quest_guide,
    quest_log,
    quest_news,
    quest_spots,
    quest_targets,
    quest_things,
    quest_uses,
    results,
    revisits,
    shed,
    skills,
    stash,
    talk,
    told,
    tracker,
    turning,
    vision,
    whereabouts,
)
from vibqa.play import protocol as P
from vibqa.play import v3 as V3
from vibqa.play.brain import (
    Arbiter,
    AsyncPlanner,
    BrainState,
    Failure,
    PlannerRequest,
    PlanStep,
    build_vision_prompt,
    onward_state,
)
from vibqa.play.drivers import Decision
from vibqa.play.nav import traps
from vibqa.play.nav.walker import blades_about
from vibqa.play.quests import DialogueOwner, struck
from vibqa.play.results import ActionCause, ActionResult, ActionStatus, StateDelta, Until
from vibqa.play.situation_v1.runner import SituationController
from vibqa.play.soak import ChurnDetector, QuarantineLedger, StuckLoopAlert, notify_play_incident
from vibqa.play.state import WorldSnapshot
from vibqa.play.state.memory import world_memory
from vibqa.play.ui import screen
from vibqa.play.viewer import on_disk
from vibqa.rt_play import commitment, focus, housing_cues, ledger
from vibqa.rt_play import moves as M
from vibqa.rt_play.minds import MOST_STEPS, PLAN_S, STEPS, Choice

THINK_FRAMES = 6  # of one turn while an answer is on its way
GUARD_NEAR = 450.0  # an enemy this close: the shield goes up while she thinks
STARTLED = 0.06  # share of full health lost while an answer was on its way
NEW_FOE = 1500.0
OVERTAKEN = 3  # times in a row, after which the next answer stands
UP = "swim_up"  # for air
AGAIN = 3  # the same move so often lately leaves the list for a while
DOORS = 2  # the same for a door: in and out, and in again
LATELY = 14  # moves
PAGES = 10  # decisions in lists of things without a thing gained, sold, worn or dropped
TRIES = 2  # of one step of the plan
CUT_SHORT = 8  # times a step may be broken off by something else
PLAN_REST_S = 1.5  # between two plans
PLAN_FAILED_S = 20.0  # after an error
PLAN_OLD = 15  # decisions without a step done
FRESH = 5  # decisions a plan is left alone, unless its steps are done
AFRESH = 2  # and at the least
ALWAYS = frozenset({"attack", "heal"})  # never used up
JUST_PAST = 4.0  # hours: "wait until six" at half past six would cost a day
LOOK_UPS = 3
OF_THE_JOURNAL = ("journal", "guide")  # what is read there holds until the journal moves on
OF_THE_PACK = ("inventory", "supplies", "trade", "alchemy", "gear")  # and there until her things change
ROUNDS = 2  # plans in a row that only ask to look something up
# On the plan the decision model gives its choice more than 0.5 and "the plan no longer fits" less than 0.3.
# When she was lost it was 0.2 to 0.35, and 0.45 to 0.72.
UNCLEAR, UNSURE, SURE = 0.35, 0.45, 0.6
DOUBTS = 2  # times in a row it has to say so with enemies about
PATIENCE = (12.0, 20.0)  # seconds in one place for one plan: least and most
SLOWER = 1.4  # times what this planner usually takes. Sonnet needs 6 to 10 seconds, Astra 10 to 16
LEAVES = frozenset({"go_to", "travel", "fast_travel", "ask", "rejoin_path", "wait_hour"})
# `onward` goes on with these: the last end counts
FOLLOWED = frozenset({"travel", "fast_travel", "ask", "gather"})
GOES = frozenset({"travel", "fast_travel"})
RUNS = frozenset({"travel", "go_to"})  # and can run past enemies
IN_A_FIGHT = frozenset({"attack", "heal", "follow", "spar", "practice", "recover_magicka"})
# While one of these is under way the next plan can be written, and those of the second kind are over at once.
# rt_shara_41 stood still for 200 of 3,143 seconds, mostly behind a plan that ended with a search (AI-664).
TAKES_TIME = FOLLOWED | {"brew", "loot", "carry", "practice", "wait_hour", "repair", "sell"}
AT_ONCE = frozenset({"survey", "heal", "drink"})
# And these often are, where there is nothing to do: rt_life_48 stood still for 67 of 1,000 seconds behind
# plans that ended with "travel, gather, brew". They stay in front of what the next plan says (AI-724).
MAY_BE_OVER = frozenset({"gather", "brew", "loot", "repair"})
RESTS_ON = GOES | {"go_to", "ask", "attack", "activate", "cast"}  # if failed, later steps make no sense
ON_THE_SPOT = frozenset({  # a step for the place the step before it went to
    "loot", "gather", "ask", "sell", "buy", "sit", "listen", "charm", "follow", "attack", "go_to", "drop",
    "carry"})
PERSONAL = frozenset({"ask", "follow", "charm"})  # a step with somebody
BY_NAME = PERSONAL | {"attack"}  # and what else can name them
_MECHANISM_WAITS = tuple(
    w for name in ("MECHANISM", "MECHANISM_READY") if (w := getattr(Until, name, None)) is not None
)
WAITS = frozenset({
    Until.KEY,
    Until.LATER,
    Until.SUPPLIED,
    Until.OPEN,
    Until.SAFE,
    Until.HEALED,
    *_MECHANISM_WAITS,
})
FOR = {
    Until.KEY: "the key",
    Until.LATER: "a later hour",
    Until.SUPPLIED: "a thing she can get",
    Until.OPEN: "the gate or door to open",
    Until.SAFE: "danger to pass",
    Until.HEALED: "her health to recover",
    **dict.fromkeys(_MECHANISM_WAITS, "the mechanism or lift to arrive"),
}
STATE = "plan_state.jsonl"
MENU = "a menu opened or closed"
BLAMED = 2  # plans that have to say so before the game counts as at fault for a quest
OF_THE_PLACE = frozenset({"loot", "gather", "listen", "go_to", "attack", "activate", "carry"})  # for here
ANYWHERE = frozenset({"brew", "repair", "survey", "heal", "drink", "wait_hour", "wear", "cast"})
# What may be worth more than the next step of the plan. Barrels, guards and her own pack are not
AT_HAND = ("loot_", "ask_", "fight_", "take_", "carry_", "use_", "heal", "lighten")
WHILE_WAITING = (*AT_HAND, "open_", "prepare_", "activate_target")  # and what fills the time without a plan
WELL = 0.6  # share of full health with which she goes on without a thought
MOVED_ON = "the journal has moved on"
AFTER_A_LOSS = "she goes on from an earlier save. "


def _urgent_plan_reason(why: str | None) -> bool:
    return bool(why) and (why == MOVED_ON or why.startswith(AFTER_A_LOSS))
FLIGHTS = ("survey_road_escape", "escape_via_travel", "way_back", "withdraw_via_")  # out of here, wherever to
CARRY_ON = 2  # times a step broken off by something else is taken up again without a question
RENEWS = {"attack": "repair", "spar": "repair", "gather": "brew", "loot": "brew"}  # there is work again
FAR_OFF = 4000.0  # outdoors: no longer there
SMITH_ONLY = "only a smith can mend what is worn down, for gold: go to one"
FOR_A_LEVEL = re.compile(rf"\blevel|\b(?:{'|'.join(leveling.VALUE)})\b", re.IGNORECASE)
OUTSIDE = re.compile(r"\b(?:outside|exterior|in front of)\b", re.IGNORECASE)
_LEAVE_PLACE = re.compile(r"\bleave\s+this\s+place\b", re.IGNORECASE)
_LOST_WHERE = re.compile(r"\bYou (?:died(?: here)?|got stuck):\s*([^.,]+)", re.IGNORECASE)
LAST_STEP = "the last steps are under way: plan only what comes after them"
NOT_FIT = "the decision model says the plan no longer fits"
NO_MOVE = "no move at hand stood out"
FAILED = "a step failed: "
HERE = 2500.0  # units within which a thing that is still to come is worth waiting for
SAME_TALK = 3.0  # hours in which somebody has nothing new to say, unless the journal has moved on
COUNTER = {"repair": "Repair", "sell": "Barter", "buy": "Barter"}  # what a merchant's talk calls it
OFFER = "this shop has better armor than hers: say now what to buy, before she leaves"

FROM_HERE = 800.0


def __getattr__(name: str):
    """Compatibility for callers of the old membership API. No second outcome vocabulary."""
    status = {"DONE": ActionStatus.DONE, "SETTLED": ActionStatus.NOTHING_TO_DO,
              "CUT": ActionStatus.INTERRUPTED}.get(name)
    if status is not None:
        return tuple(word for word in results.words() if results.meaning("", {"outcome": word})[0] is status)
    if name == "NO_WAY":
        return tuple(word for word in results.words() if _route_failure(_receipt("go_to", word)))
    raise AttributeError(name)


def _route_failure(result: ActionResult) -> bool:
    return _failed(result) and result.cause in (
        ActionCause.NO_ROUTE, ActionCause.OUT_OF_REACH, ActionCause.SHUT, ActionCause.TIME)


def _receipt(kind: str, value: ActionResult | str) -> ActionResult:
    if isinstance(value, ActionResult):
        return value
    return ActionResult.from_legacy(kind, {"outcome": value})


def _label(result: ActionResult) -> str:
    return str(result.detail.get("outcome") or result.status.value)


def _settled(result: ActionResult) -> bool:
    return result.status is ActionStatus.NOTHING_TO_DO and result.goal_met is not False


def _failed(result: ActionResult) -> bool:
    if result.goal_met is True or result.status is ActionStatus.INTERRUPTED:
        return False
    return result.goal_met is False or result.status in (ActionStatus.FAILED, ActionStatus.IMPOSSIBLE)


SKIP = frozenset({  # read elsewhere in the brief, or of no use for one choice
    "v", "turn", "stop_reason", "t_ms", "mode", "cell", "pos", "yaw_deg", "looking_down_deg", "nearby",
    "survey", "survey_query", "situation", "stash", "conditions", "gear_priorities", "readiness",
    "your_goals", "menu", "last", "armor_pieces_worn", "observed_hp_peak", "recent_areas", "pathgrid",
    "stash_chore",
    "last_checkpoint", "compass", "hp", "max_hp", "mp", "max_mp", "carry_weight", "carry_capacity", "place",
    "game_clock", "interior", "body", "recent_speech_and_notices", "your_errand", "current_area", "target",
    "hud", "recently_completed", "walkthrough", "guide_check",
    "places_that_killed_you",  # for the planner. Of the one she is in, "lost_before" tells
})
MOST_WORDS = 300  # letters of one line of the brief
SAID = 240  # letters of what somebody said to her
MOST_SPOKEN = 12  # lines that people said around her since the last plan
JUST_NOW_MS, JUST_NOW = 20_000, 3  # and what of it a single choice gets to read
WHO = 400  # letters of her goal, until the planner has said who she is

ASKS = {
    "new_plan": "Has the plan stopped making sense because its next required step is physically "
                "impossible from here right now?",
    "step_done": "Judging by what happened lately, has the next step of the plan already been carried out?",
}
LOOK_EVERY_S = 10.0  # by herself, for the colors of a fault
LOOK_ASK_S = 60.0  # by the decision model, when nothing seems wrong
LOOKS = {  # QA on the picture. Beside the game: a picture makes an answer take 0.7 seconds and not 0.15
    "qa_missing_asset": "Is a bright magenta missing texture or a giant yellow '!' missing-mesh diamond "
                        "visible?",
    "qa_render_corruption": "Is the 3D scene severely corrupted (exploded vertices, or a solid black or "
                            "white view behind the HUD)?",
}
GUARD = "Nothing on this list is worth doing now. Stand by for a moment: a new plan is on its way"


@dataclass(slots=True)
class Step:
    action: dict[str, Any]
    why: str
    state: str = "open"  # open | done | failed | superseded
    tries: int = 0
    cut: int = 0
    looked: int = 0  # tries that only found the place, with no step towards it yet
    place: tuple[Any, bool, list[float]] | None = None  # where it led: cell, indoors, position
    back: int = 0  # how often she had left there with something still to do
    needs: str = ""  # what she must carry for it
    sent: bool = False  # the game moved a quest on, and this goes to where that one points now
    until: Until | None = None  # what it waits for, when it failed only for want of that

    def told(self) -> dict[str, Any]:
        return {"action": self.action, "why": self.why, "state": self.state, **(
            {"tries": self.tries} if self.tries else {}), **({"needs": self.needs} if self.needs else {}), **(
                {"waits_for": self.until.value} if self.until else {})}


@dataclass(slots=True)
class Plan:
    strategy: str
    steps: list[Step]
    goal: str | None = None
    quest: str | None = None
    turn: int = 0
    journal: Any = None
    went_on: int = 0  # the decision at which a step of it was last done
    clock: tuple[float, float] | None = None  # `_clock` when it was asked for

    @property
    def open(self) -> list[Step]:
        return [s for s in self.steps if s.state == "open"]


@dataclass(slots=True, eq=False)
class PlanJob:
    """One isolated request. Only a current broker reply can commit its rich decision."""
    planner: Any
    recent: list[dict]
    strategy: str
    about: dict
    turn: int
    done: threading.Event | None = None
    result: Decision | None = None
    cancel_event: threading.Event = field(default_factory=threading.Event, compare=False)
    enqueued_at: float = field(default_factory=time.monotonic, compare=False)
    started_at: float = field(default=0.0, compare=False)
    session_ref: Any = field(default=None, compare=False)


def _plan(request: PlannerRequest) -> tuple[PlanStep, ...]:
    job = request.context
    if isinstance(job, VisualJob):
        job.run()
        if not job.diagnosis.steps or job.diagnosis.decision.error:
            raise ValueError("Invalid visual plan")
        return job.diagnosis.steps
    assert isinstance(job, PlanJob)
    job.started_at = time.monotonic()
    cancel_ev = job.cancel_event
    if getattr(job.planner, "supports_cancel", False) is True and cancel_ev is not None:
        try:
            job.result = job.planner.plan(
                request.goal, job.recent, job.strategy, job.about, job.turn, cancel=cancel_ev.is_set
            )
        except TypeError:
            job.result = job.planner.plan(request.goal, job.recent, job.strategy, job.about, job.turn)
    else:
        job.result = job.planner.plan(request.goal, job.recent, job.strategy, job.about, job.turn)
    if cancel_ev is None or not cancel_ev.is_set():
        ds = getattr(job.session_ref, "decision_stats", None)
        if getattr(ds, "supports_planner_ready", False) is True:
            ds.on_planner_ready()
    parsed = read_plan(job.result.reply) if job.result and not job.result.error else None
    if not parsed:
        raise ValueError("Invalid plan")
    return tuple(PlanStep(step.action["type"], "RtPilot", M.same(step.action)) for step in parsed[0].steps)


class Later:
    """A call in a thread of its own. The game and the session go on."""

    def __init__(self, call: Callable[[], Any]) -> None:
        self.done, self.result, self.error, self.began = threading.Event(), None, None, time.monotonic()

        def run() -> None:
            try:
                self.result = call()
            except Exception as exc:  # noqa: BLE001 - told to the one who waits
                self.error = f"{type(exc).__name__}: {exc}"[:200]
            finally:
                self.done.set()

        threading.Thread(target=run, daemon=True).start()


COUNTS = frozenset({"steps", "frames", "unstuck", "replans", "legs", "rules"})  # only for the harness


def _without_counts(row: dict[str, Any]) -> dict[str, Any]:
    """A past action without what only the harness counts."""
    last = row.get("last")
    if not isinstance(last, dict) or not isinstance(last.get("result"), dict):
        return row
    return {**row, "last": {**{k: v for k, v in last.items() if k not in COUNTS},
                            "result": {k: v for k, v in last["result"].items() if k not in COUNTS}}}


def _worth_telling(seen: dict[str, Any], recent: list[dict[str, Any]]) -> dict[str, Any]:
    """What the planner reads of this moment. Of 144 requests, 140 held the last result twice, and the gear
    she always wears and has on is nothing to decide (AI-750)."""
    out = {k: v for k, v in seen.items() if k not in ("situation", "pathgrid", "stash", "survey")}
    if recent and out.get("last") and P.told(out).get("last") == P.told(recent[-1]).get("last"):
        del out["last"]
    ready = out.get("readiness")
    if isinstance(ready, dict) and (gear := ready.get("bonus_gear")):
        rest = [x for x in gear if not x.get("on")]
        out["readiness"] = {**{k: v for k, v in ready.items() if k != "bonus_gear"},
                            **({"bonus_gear": rest} if rest else {})}
    return out


@dataclass(slots=True)
class Strike:
    what: str
    route_failure: bool
    count: int
    cell: str | None
    pos: tuple[float, ...]
    path: str | None
    approach: str | None = None

    def local(self, obs: dict) -> bool:
        pos = obs.get("pos")
        return self.cell == obs.get("cell_id") and (
            not self.pos or not pos or math.dist(self.pos, pos) <= FROM_HERE)


@dataclass(slots=True)
class Diagnosis:
    key: tuple[str, str, str]
    strike: Strike
    request: PlannerRequest
    paths: tuple[str, ...]
    decision: Decision
    epoch: int = 0
    steps: tuple[PlanStep, ...] = ()

    def run(self, minds: Any, folder: Any) -> None:
        # Frame conversion runs asynchronously in rt-play. Never sleep on the controller thread.
        pictures = []
        for path in self.paths:
            for _ in range(12):
                actual = on_disk(folder, path)
                if image := small_jpeg(folder / actual):
                    pictures.append((actual, image))
                    break
                time.sleep(0.025)
        self.paths = tuple(path for path, _ in pictures)
        if not pictures:
            self.decision.error = "No readable screenshot"
            return
        self.request = replace(self.request, frames=tuple(frame for _, frame in pictures))
        self.decision.prompt = build_vision_prompt(self.request)
        # RtMinds returns only the diagnosis and steps. Capture usage at its provider
        # boundary on an isolated copy so concurrent planner and QA calls are untouched.
        driver = copy(minds)
        mind = copy(driver.planner or driver.decision)
        if driver.planner:
            driver.planner = mind
        else:
            driver.decision = mind
        self.decision.model_id = getattr(mind, "model", None)
        if writer := getattr(mind, "_write", None):
            def measured(*args, **kwargs):
                raw, usage = writer(*args, **kwargs)
                self.decision.raw, self.decision.usage = raw, usage
                return raw, usage
            mind._write = measured
        if chooser := getattr(mind, "choose", None):
            def selected(*args, **kwargs):
                choice = chooser(*args, **kwargs)
                self.decision.usage = {"input_tokens": choice.tokens}
                self.decision.cost_usd = choice.cost_usd
                self.decision.error = choice.error
                return choice
            mind.choose = selected
        diagnosis, steps = driver.diagnose_visually(self.request)
        self.steps = tuple(steps)
        self.decision.reply = asdict(diagnosis) if diagnosis else {"steps": [asdict(x) for x in steps]}
        if not self.decision.raw and steps:
            self.decision.raw = json.dumps(self.decision.reply)
        if not steps and not self.decision.error:
            self.decision.error = "No usable visual replan"


@dataclass(slots=True, eq=False)
class VisualJob:
    diagnosis: Diagnosis
    run: Callable[[], None]
    began: float
    done: threading.Event | None = None


_LOCKED_IN_PREFIX = "every way out of here is locked:"


@dataclass(frozen=True, slots=True)
class _WaitGoal:
    step: Step
    door_ref: str | None
    person_name: str | None
    person_ref: str | None
    cell: str
    stage: str
    turn: int


@dataclass(frozen=True, slots=True)
class _LockedIn:
    cell: str
    owner_active: bool
    doors_off: frozenset[str]
    locked_refs: frozenset[str]
    open_refs: frozenset[str]
    dead_refs: frozenset[str]
    seen_dead_n: int


class RtPilot(SituationController):
    """The controller of a session with `decision_mode == "rt-play"`."""

    def __init__(self, session: Any) -> None:
        super().__init__(session)
        self.minds = session.driver
        self.minds.decision.session = session.dir.name
        self.plan: Plan | None = None
        self.brain = BrainState()
        self.planner = AsyncPlanner(_plan, timeout_s=PLAN_S, backoff_s=PLAN_FAILED_S, max_backoff_s=120)
        self._glide_frames_this_call = 0
        self.planning: PlanJob | None = None
        self._pending_reply = None
        self._plan_stage = None
        self._lineage = None
        self._frame = None
        self._boundary = None
        self._asked: tuple[int, str, Any] = (0, "", None)  # the turn it was ordered, why, the journal then
        self.looked_up: list[dict[str, Any]] = []
        self._read_at: list[Any] = []  # the journal when each of them was read
        self.lately: deque[tuple[str, ActionResult]] = deque(maxlen=LATELY)
        self.since_plan: list[str] = []
        self._news_from = 0  # how much of that the planner has been told
        self._listened = 0  # up to when the planner knows what people said around her
        self._words = ""  # what the person said whom she has just talked to
        self._chosen: Choice | None = None  # by the decision model, for the figures
        self._doing: tuple[str, str, Step | None] | None = None  # what, the kind of action, the step
        self._ends: list[ActionResult] = []
        self._origin: dict[str, Any] | None = None
        self._key: tuple[str, str, str] | None = None
        self.quarantine = QuarantineLedger()
        self.churn = ChurnDetector()
        self._strikes: dict[tuple[str, str, str], Strike] = {}
        self._diagnosing: VisualJob | None = None
        self._detour: deque[PlanStep] = deque()
        self._left: Any = None  # the menu that was open when she chose last
        self._aloft: tuple[float, Any, bool] = (0.0, None, False)  # how long in the air, where, whether stuck
        self._place = ""  # where the map has taken her with it
        self._spoke: str | None = None  # whom `onward` asked on the way of this move
        self._patience = PATIENCE[0]
        self._took: list[float] = []  # seconds for each of the last plans
        self._looking: Later | None = None
        self._looked = self._look_asked = -LOOK_ASK_S
        self._who = ""  # in the planner's words, for the decision model
        self._led: tuple[Any, list[str]] = (None, [])  # quests with a way on, and where that was found
        self._offered: set[str] = set()  # what she could have done instead since this plan came
        self._overtaken = self._rounds = self._plans = self._pages = 0
        self._plan_after, self._plan_failed = 0.0, False
        self.focus: focus.Focus | None = None
        self.expedition: commitment.Expedition | None = None
        self._dismissed_expedition: dict[str, Any] | None = None
        self._last_commitment_event: str | None = None
        self._wish: str | None = None  # why Decision 2 or the harness wants a new plan
        self._doubts = 0  # how often in a row Decision 2 said that the plan no longer fits
        self._last_doubt_sig: tuple[Any, ...] | None = None
        self._sent: tuple[Any, str] = (None, "")  # the journal, and what has come into it since the plan
        self._stands_for: dict[str, Step] = {}  # a move that carries out a step under another name
        self._trades: set[str] = set()  # talks that are for a purchase
        self._sought: str | None = None  # what she looked for last, in this plan
        self._were_open: list[Step] = []  # steps, when the plan that is being written was asked for
        self._last: list[Step] = []  # the steps under way then, when it is for what comes after them
        self._asked_in: Any = None  # the cell she was in then
        self._asked_at: tuple[float, float] | None = None  # and what the clock said
        self._asked_z: float | None = None
        self._asked_step_idx: int | None = None
        self._asked_locked_ref: str | None = None
        self._asked_shut_doors: frozenset[str] = frozenset()
        self._in_a_talk = False  # and whether somebody was speaking to her then
        self._before: Any = None  # what `_news` said when her move began
        self._kept_from = ""  # the one she could not talk to for an enemy
        self._told: dict[str, tuple[Any, Any]] = {}  # who told her all they had: the journal and hour then
        self._talk: tuple[str, Any] | None = None  # who waits for her answer, and the journal before it
        # The quest and its entry, how many plans blamed the game for it, and the decision of the last one.
        self._blamed: tuple[Any, int, int] = (None, 0, 0)
        self._began = False  # whether `_go_on` has looked for the plan of the save she started from
        self._death_noted = False
        self._no_getaway: tuple[str, frozenset[str]] | None = None
        self._locked_in: _LockedIn | None = None
        self._locked_in_last_sig: tuple[Any, ...] | None = None
        self._last_lock_goal: _WaitGoal | None = None
        self._waited_for: _WaitGoal | None = None
        self._resumed_wait_step: Step | None = None
        self._led_here: tuple[Any, frozenset[str]] = (None, frozenset())
        self._idle_wait = False
        self._combat_news_epoch: int | None = None
        self._rested_cache: tuple[Any, frozenset[str]] = (None, frozenset())
        self._lead_attempt: tuple[str, int, bool] | None = None
        self._kept: dict[str, Any] | None = None  # the last row of STATE
        self.errors = 0

    def _rested_titles_fast(self) -> frozenset[str]:
        if not commitment.has_rested_quests(self.session):
            self._rested_cache = (None, frozenset())
            return frozenset()
        obs = self.session.cur or {}
        poss = obs.get("possessions") or {}
        gh = obs.get("game_hour")
        key = (
            self._stage(),
            obs.get("cell_id"),
            len(poss.get("items") or ()),
            belongings.gold_count(poss),
            int(float(gh) * 2) if isinstance(gh, int | float) and not isinstance(gh, bool) else None,
            self._player_level(),
        )
        if self._rested_cache[0] != key:
            active = frozenset(commitment.active_rested_quests(self.session, obs))
            self._rested_cache = (key, active)
        return self._rested_cache[1]

    def _player_level(self) -> int:
        stats = getattr(self.session, "saved_stats", None)
        lvl = stats.get("level") if isinstance(stats, dict) else None
        return int(lvl) if isinstance(lvl, int) and lvl > 0 else 1

    def _lift_in_transit(self, obs: dict[str, Any] | None = None) -> dict[str, Any] | None:
        cur = obs if isinstance(obs, dict) else self.session.cur
        if callable(probe := getattr(lifts, "in_transit", None)):
            try:
                transit = probe(self.session, cur)
            except TypeError:
                transit = probe(self.session)
            if isinstance(transit, dict) and transit:
                return dict(transit)
        return None

    def _validate_expedition_candidate(self, cand: dict[str, str] | None) -> dict[str, str] | None:
        if cand is None:
            return None
        s = self.session
        world = getattr(s, "world", None)
        out = {
            "quest": str(cand["quest"]),
            "kind": str(cand["kind"]),
            "root_cell": commitment.norm_cell(cand["root_cell"]),
        }
        if out["kind"] != "oblivion" and hasattr(world, "site") and hasattr(world, "space_of"):
            cand_site = world.site(out["root_cell"])
            if not cand_site:
                return None
            goes_on = commitment.quest_goes_on_in_site(s, out["quest"], cand_site)
            if goes_on is False:
                return None
            if (
                goes_on is None
                and out["kind"] == "city_interior"
                and self.plan is not None
                and str(self.plan.goal or "").strip().casefold() in commitment.CHORE_GOALS
            ):
                return None
        return out

    def _expedition_here(
        self, obs: dict[str, Any] | None = None, quest: str | None = None
    ) -> dict[str, str] | None:
        cur = obs if isinstance(obs, dict) else self.session.cur
        target_q = quest or (self.focus.quest if self.focus else None)
        s = self.session
        world = getattr(s, "world", None)
        if callable(probe := getattr(afoot, "expedition", None)) and hasattr(world, "site"):
            found = probe(s, cur, target_q)
            if found is None:
                return None
            if (
                isinstance(found, dict)
                and found.get("quest")
                and found.get("kind")
                and found.get("root_cell")
            ):
                return self._validate_expedition_candidate({
                    "quest": str(found["quest"]),
                    "kind": str(found["kind"]),
                    "root_cell": commitment.norm_cell(found["root_cell"]),
                })
        cell_id = commitment.norm_cell(cur.get("cell_id"))
        if not cell_id:
            return None
        journal_now = quest_log.current(s)
        active_q = target_q if target_q and target_q in journal_now else None
        if hasattr(world, "behind_gate") and world.behind_gate(cur.get("cell_id")):
            af = afoot.quest(s, cur)
            q_name = active_q or (
                af["title"] if isinstance(af, dict) and af.get("title") in journal_now else None
            )
            if q_name is None and len(journal_now) == 1:
                q_name = next(iter(journal_now))
            if q_name:
                return self._validate_expedition_candidate(
                    {"quest": q_name, "kind": "oblivion", "root_cell": cell_id}
                )
        if not P.is_interior(cur):
            return None
        spots_here = quest_spots.in_here(s) if hasattr(world, "same_space") else []
        spot_q = next(
            (
                str(r["name"])
                for r in spots_here
                if r.get("name") in journal_now and (not active_q or r["name"] == active_q)
            ),
            None,
        )
        city_flag = afoot.in_city(s, cur)
        if city_flag is False:
            af = afoot.quest(s, cur)
            q_name = (
                spot_q
                or active_q
                or (af["title"] if isinstance(af, dict) and af.get("title") in journal_now else None)
            )
            if q_name:
                return self._validate_expedition_candidate(
                    {"quest": q_name, "kind": "dungeon", "root_cell": cell_id}
                )
            return None
        if spot_q:
            return self._validate_expedition_candidate(
                {"quest": spot_q, "kind": "city_interior", "root_cell": cell_id}
            )
        if active_q and hasattr(world, "same_space"):
            for mod in (quest_things, quest_uses):
                for row in mod.rows(s, active_q) or ():
                    if row.get("cell") and world.same_space(cell_id, row["cell"]):
                        return self._validate_expedition_candidate(
                            {"quest": active_q, "kind": "city_interior", "root_cell": cell_id}
                        )
        return None

    def _open_ways(
        self, region_cells: set[str] | tuple[str, ...] | list[str], target: str | None = None
    ) -> dict[str, Any]:
        cells = {commitment.norm_cell(c) for c in region_cells if c}
        if callable(probe := getattr(onward, "open_ways", None)):
            res = probe(self.session, cells, target)
            if isinstance(res, dict):
                return {
                    "untried": [str(x) for x in (res.get("untried") or ()) if str(x).strip()],
                    "way_left": res.get("way_left"),
                    "way_back_later": res.get("way_back_later"),
                }
        s = self.session
        off = {str(r).upper() for r in levers.doors_off(s)} | {
            str(r).upper() for r in told.shut(s)
        }
        tried: set[str] = set()
        for done, end in self.lately:
            try:
                act = json.loads(done)
            except ValueError:
                act = None
            if isinstance(act, dict) and act.get("ref"):
                rec = _receipt(str(act.get("type") or ""), end)
                if rec.status is ActionStatus.DONE or _failed(rec):
                    tried.add(commitment.norm_cell(act["ref"]))
        stage = self._stage()
        for key in self._strikes:
            if key[0] == "go_to" and key[2] == stage and self.quarantine.remaining(*key):
                tried.add(commitment.norm_cell(key[1]))
        untried: list[str] = []
        seen_refs: set[str] = set()
        world = getattr(s, "world", None)
        by_ref = getattr(world, "_by_ref", None)
        if isinstance(by_ref, dict) and cells:
            for rec in by_ref.values():
                if getattr(rec, "kind", None) != "DOOR" or not getattr(rec, "link", None):
                    continue
                src = commitment.norm_cell(getattr(rec, "cell", None))
                if src not in cells:
                    continue
                ref_s = commitment.norm_cell(getattr(rec, "ref", None))
                if not ref_s or ref_s in seen_refs or ref_s in off or ref_s in tried:
                    continue
                other = by_ref.get(rec.link)
                dst = commitment.norm_cell(getattr(other, "cell", None)) if other is not None else ""
                if dst and dst in cells and dst != src:
                    continue
                seen_refs.add(ref_s)
                label = str(getattr(rec, "name", "") or "Door").strip()
                untried.append(f"{label} {ref_s}".strip())
        for row in P.nearby_raw(s.cur):
            is_door = row.get("form_type") == 24 or row.get("type") == "DOOR"
            if not is_door or row.get("back_to_previous") or row.get("locked") or row.get("no_way"):
                continue
            ref_s = commitment.norm_cell(row.get("ref"))
            if not ref_s or ref_s in seen_refs or ref_s in off or ref_s in tried:
                continue
            seen_refs.add(ref_s)
            label = str(row.get("name") or s.name_of(ref_s, None) or "Door").strip()
            untried.append(f"{label} {ref_s}".strip())
        return {"untried": untried[:8], "way_left": None, "way_back_later": None}

    def _emit_commitment(self, event: str, turn: int, **kwargs: Any) -> None:
        self._last_commitment_event = event
        exp = getattr(self, "expedition", None)
        foc = getattr(self, "focus", None)
        default_site = ""
        if exp is not None:
            world = getattr(self.session, "world", None)
            cur_cell = (getattr(self.session, "cur", None) or {}).get("cell_id") or exp.root_cell
            place_name = str(world.place(cur_cell) or "") if hasattr(world, "place") else ""
            default_site = place_name or exp.root_cell
        payload: dict[str, Any] = {
            "event": event,
            "turn": turn,
            "quest": kwargs.pop("quest", exp.quest if exp else (foc.quest if foc else None)),
            "expedition_id": kwargs.pop("expedition_id", exp.id if exp else None),
            "site": kwargs.pop("site", default_site),
            "phase": kwargs.pop("phase", exp.kind if exp else ""),
            "milestone": kwargs.pop("milestone", exp.milestone if exp else ""),
            "blocker": kwargs.pop("blocker", exp.paused_for or "" if exp else ""),
            "untried_ways": tuple(kwargs.pop("untried_ways", ())),
            "reason": kwargs.pop("reason", ""),
            **kwargs,
        }
        self._log("commitment.jsonl", {"at": _now(), **{k: (list(v) if isinstance(v, tuple) else v)
                                                        for k, v in payload.items()}})
        ds = getattr(self.session, "decision_stats", None)
        if callable(hook := getattr(ds, "on_commitment_change", None)):
            hook(**payload)

    def _record_quest_progress(self, quest: str) -> bool:
        s = self.session
        journal = quest_log.current(s)
        entry = journal.get(quest)
        watch_book = commitment.ui_memory.ledger(s).setdefault("quest_progress_watch", {})
        rec = watch_book.get(quest)
        try:
            short_now = {str(k): int(v) for k, v in (errands.short(s) or {}).items()}
        except Exception:  # noqa: BLE001 - mock sessions in tests may omit errand indexes
            short_now = {}
        ranks_now = {
            str(k): int(v)
            for k, v in ((getattr(s, "saved_stats", None) or {}).get("faction_ranks") or {}).items()
            if isinstance(v, int) and not isinstance(v, bool)
        }
        if not isinstance(rec, dict) or rec.get("entry") != entry:
            watch_book[quest] = {
                "entry": entry,
                "short": dict(short_now),
                "ranks": dict(ranks_now),
                "sites": [],
            }
            return False
        progressed = False
        prev_short = rec.get("short") or {}
        if any(short_now.get(k, 0) < v for k, v in prev_short.items()):
            progressed = True
        prev_ranks = rec.get("ranks") or {}
        if any(v > prev_ranks.get(k, -1) for k, v in ranks_now.items()):
            progressed = True
        rec["short"] = dict(short_now)
        rec["ranks"] = dict(ranks_now)
        if progressed:
            spent = (commitment.ui_memory.ledger(s).get("visits") or {}).get("spent")
            if isinstance(spent, dict):
                spent.pop(quest, None)
        return progressed

    def _effective_silent(self, quest: str) -> str | None:
        progressed = self._record_quest_progress(quest)
        raw = quest_spots.silent(self.session, quest)
        if not raw:
            return None
        if "decisions, and it did not move" not in str(raw):
            return raw
        if progressed:
            return None
        s = self.session
        obs = getattr(s, "cur", None) or {}
        exp = getattr(self, "expedition", None)
        if exp is not None and exp.quest.casefold() == quest.casefold():
            cur_cell = commitment.norm_cell(obs.get("cell_id"))
            world = getattr(s, "world", None)
            site = (
                world.site(exp.root_cell)
                if hasattr(world, "site") and hasattr(world, "space_of")
                else ()
            )
            on_site = bool(
                cur_cell
                and (
                    cur_cell in {commitment.norm_cell(c) for c in exp.region_cells}
                    or (site and world.space_of(cur_cell) in site)
                )
            )
            if on_site:
                untried = self._open_ways(exp.region_cells, exp.quest)["untried"]
                watch_book = commitment.ui_memory.ledger(s).setdefault("quest_progress_watch", {})
                rec = watch_book.get(quest)
                if (
                    exp.root_cell
                    and isinstance(rec, dict)
                    and exp.root_cell not in rec.setdefault("sites", [])
                    and untried
                ):
                    rec["sites"].append(exp.root_cell)
                    spent = (commitment.ui_memory.ledger(s).get("visits") or {}).get("spent")
                    if isinstance(spent, dict):
                        spent.pop(quest, None)
                    return None
                if untried:
                    return None
                door_refs = [
                    r["ref"] for r in P.nearby_raw(obs) if r.get("type") == "DOOR" and r.get("ref")
                ]
                if M.refused_door_refs(s, door_refs):
                    return None
        return raw

    def _sync_expedition(self, seen: dict[str, Any] | None, turn: int) -> None:
        s, obs = self.session, self.session.cur
        journal_now = quest_log.current(s)
        if self.expedition is None:
            saved = commitment.session_expedition(s)
            if saved is not None and (not journal_now or saved.quest in journal_now):
                self.expedition = saved
        exp = self.expedition
        cur_cell = commitment.norm_cell(obs.get("cell_id"))
        world = getattr(s, "world", None)
        world_has_sites = hasattr(world, "site") and hasattr(world, "space_of")
        if exp is not None:
            if journal_now and exp.quest not in journal_now:
                old_id, old_q, old_cell = exp.id, exp.quest, exp.root_cell
                self.expedition = None
                commitment.store_session_expedition(s, None)
                errands.protect_expedition(s, active=False)
                self._emit_commitment(
                    "close", turn, quest=old_q, expedition_id=old_id, site=old_cell, reason="quest_closed"
                )
                self._keep_state()
                exp = None
            elif exp.kind == "oblivion" and hasattr(world, "behind_gate") and cur_cell and not (
                    world.behind_gate(obs.get("cell_id"))):
                old_id, old_q, old_cell = exp.id, exp.quest, exp.root_cell
                self.expedition = None
                commitment.store_session_expedition(s, None)
                errands.protect_expedition(s, active=False)
                self._emit_commitment(
                    "close", turn, quest=old_q, expedition_id=old_id, site=old_cell, reason="exited_gate"
                )
                self._keep_state()
                exp = None
            elif exp.kind != "oblivion" and (silent_why := self._effective_silent(exp.quest)):
                old_id, old_q, old_cell, old_entry = exp.id, exp.quest, exp.root_cell, exp.entry
                self.expedition = None
                commitment.store_session_expedition(s, None)
                errands.protect_expedition(s, active=False)
                commitment.rest_quest(
                    s,
                    old_q,
                    entry=journal_now.get(old_q, old_entry),
                    silent_reason=str(silent_why) if isinstance(silent_why, str) else "",
                    turn=turn,
                    obs=obs,
                )
                self._rested_cache = (None, frozenset())
                why_stop = (
                    f"standstill:{silent_why}"
                    if isinstance(silent_why, str) and silent_why
                    else "standstill"
                )
                self._emit_commitment(
                    "close",
                    turn,
                    quest=old_q,
                    expedition_id=old_id,
                    site=old_cell,
                    reason=why_stop,
                )
                self._keep_state()
                exp = None
            elif journal_now and journal_now.get(exp.quest) != exp.entry:
                here_now = self._expedition_here(obs, exp.quest)
                if here_now and here_now["quest"] == exp.quest:
                    exp.entry = journal_now[exp.quest]
                    exp.milestone = commitment.expedition_milestone(s, exp.quest, exp.entry)
                    exp.rejections = 0
                    exp.last_reject_sig = ""
                    if (
                        not world_has_sites
                        or exp.kind == "oblivion"
                        or (cur_cell and world.space_of(cur_cell) in world.site(exp.root_cell))
                    ):
                        exp.note_cell(cur_cell)
                    commitment.store_session_expedition(s, exp)
                    self._emit_commitment("advance", turn, reason="journal_stage")
                    self._keep_state()
                else:
                    old_id, old_q, old_cell = exp.id, exp.quest, exp.root_cell
                    self.expedition = None
                    commitment.store_session_expedition(s, None)
                    errands.protect_expedition(s, active=False)
                    self._emit_commitment(
                        "close", turn, quest=old_q, expedition_id=old_id, site=old_cell, reason="journal"
                    )
                    self._keep_state()
                    exp = None

        exp_site = (
            world.site(exp.root_cell)
            if exp is not None and world_has_sites
            else frozenset()
        )
        has_real_site = bool(exp_site)
        if exp is not None and exp.kind != "oblivion" and world_has_sites and not has_real_site:
            old_id, old_q, old_cell = exp.id, exp.quest, exp.root_cell
            self.expedition = None
            commitment.store_session_expedition(s, None)
            errands.protect_expedition(s, active=False)
            self._emit_commitment(
                "close", turn, quest=old_q, expedition_id=old_id, site=old_cell, reason="invalid_site"
            )
            self._keep_state()
            exp = None
        elif (
            exp is not None
            and exp.kind != "oblivion"
            and has_real_site
            and commitment.quest_goes_on_in_site(s, exp.quest, exp_site) is False
        ):
            old_id, old_q, old_cell = exp.id, exp.quest, exp.root_cell
            self.expedition = None
            commitment.store_session_expedition(s, None)
            errands.protect_expedition(s, active=False)
            self._emit_commitment(
                "close", turn, quest=old_q, expedition_id=old_id, site=old_cell, reason="site_done"
            )
            self._keep_state()
            exp = None

        cur_space = world.space_of(cur_cell) if exp is not None and has_real_site and cur_cell else None
        in_exp_site = cur_space is not None and cur_space in exp_site
        if exp is not None and exp.kind != "oblivion" and has_real_site and cur_cell and not in_exp_site:
            cur_other_site = bool(world.site(cur_cell))
            at_doorstep = bool(
                not cur_other_site
                and (
                    cur_cell == exp.origin_cell
                    or (
                        hasattr(world, "doors_between")
                        and any(world.doors_between(cur_cell, rc) for rc in exp.region_cells)
                    )
                )
            )
            other_focus = bool(self.focus is not None and self.focus.quest != exp.quest)
            if cur_other_site or other_focus or not at_doorstep:
                old_id, old_q, old_cell = exp.id, exp.quest, exp.root_cell
                self.expedition = None
                commitment.store_session_expedition(s, None)
                errands.protect_expedition(s, active=False)
                self._emit_commitment(
                    "close", turn, quest=old_q, expedition_id=old_id, site=old_cell, reason="left_site"
                )
                self._keep_state()
                exp = None

        if exp is not None:
            pruned = commitment.sanitize_expedition_region(exp, world)
            fresh_ms = commitment.expedition_milestone(s, exp.quest, exp.entry)
            ms_changed = bool(fresh_ms and fresh_ms != exp.milestone)
            if ms_changed:
                exp.milestone = fresh_ms
            if pruned or ms_changed:
                commitment.store_session_expedition(s, exp)
                self._keep_state()
            if has_real_site:
                same_site = in_exp_site
            else:
                same_site = (
                    (exp.kind == "oblivion" and (not hasattr(world, "behind_gate")
                                                 or world.behind_gate(obs.get("cell_id"))))
                    or (
                        exp.kind != "oblivion"
                        and P.is_interior(obs)
                        and (
                            not hasattr(world, "same_space")
                            or any(world.same_space(cur_cell, rc) for rc in exp.region_cells)
                        )
                    )
                )
            if cur_cell and same_site and exp.note_cell(cur_cell):
                commitment.store_session_expedition(s, exp)
                self._emit_commitment("advance", turn, reason=f"entered:{cur_cell}")
                self._keep_state()
            blocker = (
                "combat" if self._foes()
                else "over_encumbered" if (seen or {}).get("over_encumbered") or obs.get("over_encumbered")
                else "lift_in_transit" if self._lift_in_transit(obs)
                else None
            )
            if blocker != exp.paused_for:
                prev = exp.paused_for
                exp.paused_for = blocker
                commitment.store_session_expedition(s, exp)
                if blocker:
                    self._emit_commitment("pause", turn, blocker=blocker, reason=blocker)
                elif prev:
                    self._emit_commitment("resume", turn, reason=prev)
            return

        here = self._expedition_here(obs, self.focus.quest if self.focus else None)
        dismissed = getattr(self, "_dismissed_expedition", None) or commitment.load_dismissed_expedition(s)
        if here is None:
            if dismissed is not None:
                self._dismissed_expedition = None
                commitment.clear_dismissed_expedition(s)
            return
        q_name = here["quest"]
        entry = journal_now.get(q_name, self.focus.entry if self.focus and self.focus.quest == q_name else "")
        if journal_now and q_name not in journal_now:
            return
        if dismissed is not None:
            same_quest_entry = (
                q_name.casefold() == str(dismissed.get("quest") or "").casefold()
                and entry == str(dismissed.get("entry") or "")
            )
            known_cells = {
                commitment.norm_cell(c) for c in (dismissed.get("region_cells") or ()) if c
            } | {commitment.norm_cell(dismissed.get("root_cell"))}
            here_root = commitment.norm_cell(here["root_cell"])
            prev_cell = commitment.norm_cell((self._origin or {}).get("cell_id"))
            linked_exit = bool(
                prev_cell
                and prev_cell in known_cells
                and hasattr(world, "doors_between")
                and world.doors_between(prev_cell, here_root)
            )
            if same_quest_entry and (
                here_root in known_cells or (cur_cell and cur_cell in known_cells) or linked_exit
            ):
                if linked_exit and here_root and here_root not in known_cells:
                    dismissed["region_cells"] = sorted({*known_cells, here_root} - {""})
                    commitment.ui_memory.ledger(s)["dismissed_expedition"] = dict(dismissed)
                self._dismissed_expedition = dismissed
                return
            self._dismissed_expedition = None
            commitment.clear_dismissed_expedition(s)
        hour_clock = self._clock()
        origin = commitment.norm_cell((self._origin or {}).get("cell_id"))
        if origin == here["root_cell"]:
            origin = ""
        self.expedition = commitment.Expedition(
            quest=q_name,
            entry=entry,
            kind=here["kind"],
            root_cell=here["root_cell"],
            origin_cell=origin,
            region_cells=[here["root_cell"], *([cur_cell] if cur_cell else [])],
            milestone=commitment.expedition_milestone(s, q_name, entry),
            started_turn=turn,
            started_hour=hour_clock[0] if hour_clock else None,
        )
        if self.focus is None or self.focus.quest != q_name:
            self.focus = focus.Focus(q_name, entry)
        commitment.store_session_expedition(s, self.expedition)
        errands.protect_expedition(s, active=True)
        ways = self._open_ways(self.expedition.region_cells, self.expedition.quest)
        self._emit_commitment("acquire", turn, untried_ways=ways["untried"], reason=here["kind"])
        self._keep_state()

    def invalidate_planning(self, reason: str) -> None:
        if self.planning is not None and getattr(self.planning, "cancel_event", None) is not None:
            self.planning.cancel_event.set()
        epoch = self.planner.invalidate(reason)
        self.planning = self._pending_reply = self._diagnosing = None
        self.brain = BrainState()
        self._detour.clear()
        if reason == MOVED_ON:
            self._wish = MOVED_ON
        else:
            if reason == "death" and not self._death_noted:
                self._death_noted = True
                commitment.record_death(
                    self.session,
                    obs=self.session.cur,
                    fallback_obs=self._origin,
                    level=self._player_level(),
                )
                self._keep_state(last_event="death")
            elif reason == "handover":
                self._keep_state(last_event="handover")
            self.plan = self.focus = self._doing = self._key = self._origin = None
            self.expedition = None
            self._dismissed_expedition = None
            if reason == "reload":
                self._began = False
                self._death_noted = False
            self._ends.clear()
            self._strikes.clear()
            self.churn.reset()
            self._last.clear()
            self._plan_failed = False
            self._no_getaway = None
            self._locked_in = None
            self._locked_in_last_sig = None
            self._led_here = (None, frozenset())
            self._idle_wait = False
            self._combat_news_epoch = None
            self._rested_cache = (None, frozenset())
            self._lead_attempt = None
            self.lately.clear()
            onward_state(self.session).plan = None
        if not self._plan_failed:
            self._plan_after = 0.0
        self._log("planner.jsonl", {"event": "invalidate", "epoch": epoch, "reason": reason})
        self._count_plan("invalidate", epoch, reason=reason)

    def _poll_planner(self) -> None:
        if self._pending_reply is None:
            self._pending_reply = self.planner.poll()

    def _advance_planner(self) -> None:
        """Check identity before taking a reply, including while onward owns the turn."""
        s = self.session
        obs = s.cur
        stage = self._stage()
        game = getattr(s, "running", None) or {}
        lineage = (getattr(s, "attempt", 0), game.get("pid"), game.get("loads"), obs.get("save_loads"))
        frame = obs.get("world_frame")
        reason = None
        if getattr(s, "handed_over", False):
            reason = "handover"
        elif obs.get("dead") or isinstance(obs.get("hp"), (int, float)) and obs["hp"] <= 0:
            reason = "death"
        elif self._lineage is not None and (
                lineage != self._lineage or (frame is not None and self._frame is not None
                                             and frame < self._frame)):
            reason = "reload"
        elif obs.get("discontinuity"):
            reason = str(obs["discontinuity"])
        elif self._plan_stage is not None and self._plan_stage != stage:
            reason = MOVED_ON
        self._lineage, self._plan_stage, self._frame = lineage, stage, frame
        boundary = (reason, frame, obs.get("seq")) if reason else None
        if reason and (reason == MOVED_ON or boundary != self._boundary):
            self.invalidate_planning(reason)
        self._boundary = boundary
        self._poll_planner()

    # --- one decision ---

    def _preempt(self, seen: dict, turn: int, note: str, *, record: bool = False):
        s, obs = self.session, self.session.cur
        state = onward_state(s)
        menu = seen.get("menu") or {}
        top = screen(obs)
        kind = menu.get("kind")
        # Existing skills own known screens. A mismatched screen or modal never inherits that ownership.
        known = kind and kind == V3.SCREENS.get(top)
        fresh_title = bool(known and top == 1044 and not getattr(s, "_entered_world", True))
        owned = (top is None and kind == "dialogue") or fresh_title or (
            known and kind not in ("pause", "title", "message", "generic"))
        if top in (1001, 1011):
            owned = DialogueOwner.guard(obs, menu) is None
        signals = {**obs, "menu": menu}
        if top is not None:
            signals["top_menu"] = top
        for flag in ("load_menu", "LoadMenu", "load_confirm", "modal"):
            if seen.get(flag):
                signals[flag] = True
        if top == 1009 and kind not in (None, "dialogue"):
            signals["modal"] = True
        if obs.get("mode") == 1:
            signals["in_lava"] = obs.get("in_lava") or lava.inside(s, obs)
            signals["in_trap"] = traps.firing(s)
            signals["drowning"] = obs.get("drowning") or breath.due(s, obs)
            signals["hangs"] = self._hangs(obs)
        choice = Arbiter.preempt(self.brain, WorldSnapshot.from_obs(obs), obs=signals, owned_menu=owned)
        if record or choice:
            self._log("arbiter.jsonl", {
                "turn": turn, "epoch": self.planner.epoch, "tier": choice.tier if choice else "delegate",
                "action": choice.action if choice else None, "onward": (state.plan or {}).get("next"),
                "lava_tries": state.lava_tries, "planner_pending": self.brain.refresh_pending})
        if choice is None:
            return None
        self.brain = choice.state
        if choice.action == "cancel":
            no = DialogueOwner.refusal(obs, menu)
            action = {"type": "press", "key": "tab"} if no is None else {"type": "menu_select", "option": no}
        elif choice.action == "escape_lava":
            if state.lava_tries >= lava.TRIES:
                return None
            state.lava_tries += 1
            ended = (seen.get("last") or {}).get("result") or {}
            action = lava.way_off(
                s, obs, _label(ended) if isinstance(ended, ActionResult) else ended.get("outcome"))
        elif choice.action == "leave_trap":
            action = {"type": "rejoin_path"}
        elif choice.action == "surface":
            rescue = breath.rescue(s, obs)
            action = rescue["action"] if rescue else {"type": "surface"}
        elif choice.action == "brace":
            action = {"type": "wait", "ms": 250}
        else:
            return None
        self._judge(turn, seen)
        state.plan = None
        self.tracker.state.active_commitment = None
        self.last_action, self.last_spot_key = action, None
        s._attack_max_frames = None
        reply = {"action": action, "why": choice.reason, "note": note}
        self._log("decisions.jsonl", {"turn": turn, "source": "arbiter", **reply, "latency_s": 0.0})
        return reply, {"source": "arbiter", "tier": choice.tier, "calls": [], "latency_s": 0.0}

    def decide(self, mobs: dict[str, Any], model_turn: int, note: str, **kw: Any) -> tuple[dict, dict]:
        self._advance_planner()
        self._hear(mobs)
        self._judge_visits(mobs)
        if urgent := self._preempt(mobs, model_turn, note, record=True):
            self._count_end(mobs, model_turn)
            return self._counted(model_turn, *urgent)
        last = mobs.get("last") or {}
        if isinstance(native := last.get("result"), ActionResult):
            mobs = {**mobs, "last": {**last, "result": dict(native.detail, outcome=_label(native))}}
        reply, dec = super().decide(mobs, model_turn, note, **kw)
        self._overtaken = 0
        return reply, dec

    def _counted(self, turn: int, reply: dict, dec: dict, **more: Any) -> tuple[dict, dict]:
        plan, chosen = self.plan, self._chosen if dec["source"] in ("decision", "fallback") else None
        self._chosen = None
        return super()._counted(turn, reply, dec, **{
            "goal": plan.goal if plan else "", "intent": plan.strategy if plan else "",
            "plan_open": len(plan.open) if plan else 0, "plan_total": len(plan.steps) if plan else 0,
            **({"model": self.minds.decision.model, "tokens_in": chosen.tokens,
                "cost_usd": chosen.cost_usd or 0.0} if chosen else {}), **more})

    def _count_plan(self, event: str, epoch: int, **figures: Any) -> None:
        if (ds := getattr(self.session, "decision_stats", None)) is not None:
            ds.on_planner_event(event=event, epoch=epoch, model=getattr(
                self.minds.planner, "model", None) or "", **figures)

    def _judge_visits(self, mobs: dict[str, Any]) -> None:
        last = mobs.get("last") or {}
        end = last.get("result") or {}
        revisits.observe(self.session, self.focus.quest if self.focus else None, {
            **last,
            "result": dict(end.detail, outcome=_label(end)) if isinstance(end, ActionResult) else end})

    def _keep_state(self, *, last_event: str | None = None) -> None:
        """How the plan and expedition commitment stand, for a session starting from a save of this one."""
        rested = commitment.serialize_rested_quests(self.session)
        if (
            self.plan is None and self.expedition is None and self.focus is None and not rested
            or getattr(self.session, "turn_index", None) is None
        ):
            return
        row = commitment.build_plan_state_row(
            strategy=self.plan.strategy if self.plan else "",
            goal=self.plan.goal if self.plan else None,
            who=self._who,
            steps=[{**x.told(), "sent": x.sent} for x in (self.plan.steps if self.plan else ())],
            focus_state=self.focus.to_dict() if self.focus else None,
            expedition=self.expedition,
            plan_quest=(
                self.plan.quest
                if self.plan and self.plan.quest
                else (
                    self.focus.quest
                    if self.focus
                    else (self.expedition.quest if self.expedition else None)
                )
            ),
            plan_turn=self.plan.turn if self.plan else None,
            last_event=last_event if last_event is not None else self._last_commitment_event,
            rested_quests=rested or None,
        )
        if row != self._kept:
            self._kept = row
            self._log(STATE, {"t": self.session.turn_index, **row})

    def _steps_away_from_loss(
        self,
        steps: list[Step],
        *,
        lost: str,
        seen: dict[str, Any],
        old_strategy: str,
        plan_quest: str | None,
        restored_focus: focus.Focus | None,
        restored_exp: commitment.Expedition | None,
        journal_now: Mapping[str, str],
    ) -> list[Step]:
        """Drop open steps leading back to the place `lost` says to leave for later (AI-1182)."""
        if not steps or not _LEAVE_PLACE.search(lost):
            return steps
        s = self.session
        last_loss = next((r for r in reversed(commitment.career_losses(s)) if not r.get("alive")), None)
        dead_cell = commitment.norm_cell(last_loss.get("cell")) if last_loss else ""
        dead_place = str(last_loss.get("place") or "").strip() if last_loss else ""
        if not dead_place and (m := _LOST_WHERE.search(lost)):
            dead_place = m.group(1).strip()

        def _norm(text: Any) -> str:
            return " ".join(str(text or "").casefold().split())

        generic = {"", "the wilds", "cyrodiil wilderness", "cyrodiil", "tamriel"}
        p_norm = _norm(dead_place)
        p_base = p_norm.removeprefix("near ").strip()
        place_names = [
            x
            for x in dict.fromkeys((p_base, p_base.split(",", 1)[0].strip(), p_norm))
            if x not in generic and len(x) >= 3
        ]

        def names_dead_place(text: Any) -> bool:
            hay = _norm(text)
            return bool(hay and any(name in hay for name in place_names))

        world = getattr(s, "world", None)
        dead_spaces = world.site(dead_cell) if dead_cell and hasattr(world, "site") else frozenset()

        def in_dead_site(cid: Any) -> bool:
            nc = commitment.norm_cell(cid)
            if not (dead_cell and nc):
                return False
            if nc == dead_cell:
                return True
            if dead_spaces and hasattr(world, "space_of") and world.space_of(nc) in dead_spaces:
                return True
            return bool(hasattr(world, "same_space") and world.same_space(dead_cell, nc))

        here_cell = commitment.norm_cell(s.cur.get("cell_id"))
        in_here = in_dead_site(here_cell) or names_dead_place(seen.get("place"))
        exp_there = restored_exp is not None and (
            in_dead_site(restored_exp.root_cell)
            or any(in_dead_site(c) for c in restored_exp.region_cells)
            or names_dead_place(restored_exp.entry)
        )
        if in_here or exp_there:
            return []

        def quest_goes_there(title: str | None) -> bool:
            if not title:
                return False
            q_key = next((k for k in journal_now if k.casefold() == title.casefold()), None)
            if names_dead_place(journal_now.get(q_key or title, "")):
                return True
            if (
                restored_focus
                and restored_focus.quest.casefold() == title.casefold()
                and names_dead_place(restored_focus.entry)
            ):
                return True
            target_q = q_key or title
            for mod in (quest_spots, quest_things, quest_uses, hearsay):
                try:
                    rows = mod.rows(s, target_q) or ()
                except Exception:
                    rows = ()
                for r in rows:
                    if isinstance(r, Mapping) and (
                        in_dead_site(r.get("cell"))
                        or names_dead_place(r.get("where"))
                        or names_dead_place(r.get("place"))
                        or names_dead_place(r.get("name"))
                    ):
                        return True
            return False

        unknown_place = not place_names and not dead_cell
        plan_goes_there = (
            unknown_place
            or names_dead_place(old_strategy)
            or (restored_focus is not None and names_dead_place(restored_focus.entry))
            or quest_goes_there(plan_quest)
        )
        nearby_by_ref = {
            commitment.norm_cell(r.get("ref")): r
            for r in (seen.get("nearby") or ())
            if isinstance(r, Mapping) and r.get("ref")
        }
        moves_toward = GOES | {"go_to", "activate", "rejoin_path"}
        for idx, st in enumerate(steps):
            kind = st.action["type"]
            q = str(st.action.get("query") or "").strip()
            near = nearby_by_ref.get(commitment.norm_cell(st.action.get("ref"))) or {}
            if (
                names_dead_place(q)
                or names_dead_place(st.why)
                or (
                    near
                    and (
                        names_dead_place(near.get("leads_to"))
                        or names_dead_place(near.get("name"))
                        or in_dead_site(near.get("dest_cell"))
                    )
                )
                or (kind in GOES and q and quest_goes_there(q))
                or (plan_goes_there and kind in moves_toward)
            ):
                return steps[:idx]
        return steps

    def _go_on(self, seen: dict[str, Any], turn: int) -> None:
        """Take up the commitment and plan that stood when this save was made, honoring node lineage."""
        s, self._began = self.session, True
        journal_now = quest_log.current(s)
        lost = str(seen.get("lost_before") or "")
        from_node = str(getattr(s.opt, "from_node", None) or "").strip()
        snap = (
            commitment.read_lineage_plan_state(s.dir.parent, from_node)
            if from_node and isinstance(getattr(s, "dir", None), Path)
            else None
        )
        restored_focus = focus.Focus.from_dict(snap.get("focus")) if isinstance(snap, dict) else None
        if restored_focus and (not journal_now or restored_focus.holds(journal_now)):
            self.focus = getattr(self, "focus", None) or restored_focus
        restored_exp = (
            commitment.Expedition.from_dict(snap.get("expedition")) if isinstance(snap, dict) else None
        ) or commitment.session_expedition(s)
        if restored_exp and (not journal_now or restored_exp.quest in journal_now):
            if journal_now and restored_exp.quest in journal_now:
                restored_exp.entry = journal_now[restored_exp.quest]
            self.expedition = restored_exp
            commitment.store_session_expedition(s, restored_exp)
            errands.protect_expedition(s, active=True)
            if getattr(self, "focus", None) is None:
                self.focus = focus.Focus(restored_exp.quest, restored_exp.entry)
        if isinstance(snap, dict):
            self._who = self._who or str(snap.get("who") or "")
            commitment.store_rested_quests(s, snap.get("rested_quests"))
            self._rested_cache = (None, frozenset())
        if self.plan is not None or not isinstance(snap, dict):
            return
        open_steps = [
            x for x in (snap.get("steps") or ()) if isinstance(x, dict) and x.get("state") == "open"
        ]
        old = read_plan({**snap, "steps": open_steps})
        if not old or not old[0].steps or old[0].steps[0].action["type"] == "attack":
            return  # whom she fought then may not be there, or was too much for her
        old_strategy = old[0].strategy
        self.plan = old[0]
        saved_quest = str(
            snap.get("plan_quest") or (restored_focus.quest if restored_focus else "")
        ).strip()
        self.plan.quest = (
            focus.serves({"quest": saved_quest, "strategy": self.plan.strategy}, journal_now)
            or (saved_quest or None)
        )
        before_n = len(self.plan.steps)
        self.plan.steps = self._steps_away_from_loss(
            self.plan.steps,
            lost=lost,
            seen=seen,
            old_strategy=old_strategy,
            plan_quest=self.plan.quest,
            restored_focus=self.focus,
            restored_exp=self.expedition,
            journal_now=journal_now,
        )
        dropped = len(self.plan.steps) < before_n
        self.plan.strategy = " ".join(f"{lost} {self.plan.strategy}".split())
        self.plan.journal, self.plan.turn, self._wish = self._journal(), turn - FRESH, (
            f"she goes on from an earlier save. {lost}".strip())
        self.since_plan.append(
            "she is back at an earlier save; dropped old steps leading to that place"
            if dropped
            else "she is back at an earlier save, with the plan of then"
        )

    def _with_housing(self, seen: dict[str, Any]) -> dict[str, Any]:
        s = self.session
        updates: dict[str, Any] = {}
        if note := housing_cues.shop_note(s, s.cur):
            updates["not_your_house"] = note
        if (cue := housing_cues.stash_chore_cue(s, s.cur, seen)) and (
            seen.get("menu") or not self._sync_locked_in(seen) or self._stash_is_here(seen)
        ):
            updates["stash_chore"] = cue
        return {**seen, **updates} if updates else seen

    def consult(self, seen: dict[str, Any], turn: int, note: str, *, nearby_refs: set[str] | None = None,
                n_markers: int | None = None, n_options: int | None = None) -> tuple[dict, dict]:
        """In place of the question to Sonnet, with the game running."""
        s = self.session
        if urgent := self._preempt(seen, turn, note):
            return urgent
        self._judge(turn, seen)
        self._take_vision()
        if not self._began:
            self._go_on(seen, turn)
        self._sync_expedition(seen, turn)
        # Only between two moves: a walk that is under way belongs to the plan before.
        self._take_plan(turn, seen)
        self._resume_waited_step(seen, turn)
        self._sync_expedition(seen, turn)
        self._retire_obsolete_steps()
        self._keep_place()
        seen = self._with_housing(seen)
        s.plan_buys = {str(x.action["item"]): x.action.get("count") or 1 for x in (
            self.plan.open if self.plan else ()) if x.action["type"] == "buy" and x.action.get("item")}
        allowed = self._allowed(seen, nearby_refs, n_markers, n_options)
        if not seen.get("menu"):
            self._settle(seen, allowed)
        had_idle_wait = self._idle_wait
        woke = False
        if not self._diagnosing and not (self._detour and self._may_detour(seen)):
            self._wake_planner(seen, turn)
            woke = True
        self._await_news(seen, turn, allowed)
        rows = self._moves(seen, allowed)
        self._take_vision()
        if move := self._visual_move(seen, rows, allowed):
            choice = Choice(move.key, sure=1.0)
            self._note(turn, rows, move, choice, "", "obvious", 0.0)
            return self._go(seen, turn, note, move, choice, "vision")
        if len(rows) == 1 and rows[0].key == "wait":
            self._wish = self._wish or NO_MOVE
            self._idle_wait = True
            was_planning = self.planning is not None
            quarantined_all = rows[0].action.get("ms") == 500.0
            if not self._diagnosing and not was_planning and (
                not woke
                or (
                    not had_idle_wait
                    and self.plan is not None
                    and (bool(self.plan.open) or quarantined_all)
                )
            ):
                if not self._plan_failed:
                    self._plan_after = 0.0
                self._wake_planner(seen, turn)
            if (
                was_planning
                and not seen.get("menu")
                and self._patience > 0
                and getattr(self.planning, "done", None) is not None
            ):
                self._stand_by(until_unblocked=True)
        if not self._diagnosing:
            self._look(seen, turn)
        if move := self._obvious(seen, rows):
            if self._too_soon(move):
                move = self._idle()
            if move.key == "stand_by":
                self._stand_by()
            choice = Choice(move.key, sure=1.0)
            self._note(turn, rows, move, choice, "", "obvious", 0.0)
            return self._go(seen, turn, note, move, choice, "obvious")
        text = brief(seen, str(s.goal["goal_text"]), self.plan, s._recent(), self._who and (
            f"{alignment.of(s).name}. {self._who}"),
                     planned=self.minds.planner is not None)
        if spoken := s.overheard.since(s._t_ms() - JUST_NOW_MS, seen.get("heard") or (), JUST_NOW):
            text += "\nSAID AROUND HER JUST NOW: " + " / ".join(spoken)
        asks = ASKS if self.plan and self.plan.open else {}
        began = time.monotonic()
        about = [ledger.CHOICE]
        asking = Later(lambda: self.minds.decision.choose(text, {m.key: m.text for m in rows}, asks,
                                                          about=lambda: about[0]))
        self._glide_frames_this_call = 0
        can_glide = (
            not seen.get("menu")
            and s.cur.get("mode") == 1
            and s.flows()
            and float(getattr(s, "_cut_walk_clear_ahead", 0.0) or 0.0) >= 220.0
        )
        try:
            self._live_on(asking.done.wait, glide=can_glide)
        except P.Overtaken:
            about[0] = ledger.DROPPED
            raise
        if urgent := self._preempt(seen, turn, note):
            about[0] = ledger.DROPPED
            return urgent
        choice: Choice = asking.result or Choice(None, error=asking.error or "no answer")
        move = next((m for m in rows if m.key == choice.key), None)
        source = "decision"
        if move is None:  # she never stands still for an error, and it does not pass for a decision
            self.errors += 1
            move, source = rows[0], "fallback"
        elif self._in_doubt(seen, turn, move, choice):
            move = self._idle()
        self._note(turn, rows, move, choice, text, source, time.monotonic() - began)
        if move.key == "stand_by":
            self._stand_by()
        if choice.says.get("step_done", 0) >= SURE and self.plan and self.plan.open and (
                self.plan.open[0].tries or self.plan.open[0].cut):
            self.plan.open[0].state = "done"
        return self._go(seen, turn, note, move, choice, source)

    def _stood_for(self, move: M.Move) -> Step | None:
        if step := self._stands_for.get(move.same):
            return step
        if move.action.get("past_enemies"):
            plain = M.same({k: v for k, v in move.action.items() if k != "past_enemies"})
            return self._stands_for.get(plain)
        return None

    def _go(self, seen: dict[str, Any], turn: int, note: str, move: M.Move, choice: Choice,
            source: str) -> tuple[dict, dict]:
        """Her move, as `SituationController` wants it, and which step of the plan it is."""
        self._keep_state()
        s, self._chosen = self.session, choice
        step = self._stood_for(move) or next(
            (x for x in self.plan.open if M.same(x.action) == move.same), None) if self.plan else None
        self._doing = None if move.source == "idle" else (self._what(move, seen), move.action["type"], step)
        self._origin = {**s.cur, "pos": tuple(s.cur.get("pos") or ())}
        self._key = self._move_key(move, seen, self._stage()) if self._doing else None
        self._ends, self._spoke, self._before = [], None, self._news()
        self._sought = move.action.get("query") or self._sought
        if move.action.get("type") == "wait_hour":
            self._detour.clear()
            target_step = self._find_step_for_wait(seen)
            if target_step is not None:
                d_ref, p_name, p_ref = self._extract_wait_target(target_step, seen)
                last_lock = getattr(self, "_last_lock_goal", None)
                if (
                    last_lock is not None
                    and last_lock.stage == self._stage()
                    and self._in_current_space(last_lock.cell, seen)
                ):
                    d_ref = d_ref or last_lock.door_ref
                    p_name = p_name or last_lock.person_name
                    p_ref = p_ref or last_lock.person_ref
                if d_ref or p_name or p_ref:
                    self._waited_for = _WaitGoal(
                        step=Step(dict(target_step.action), target_step.why, needs=target_step.needs),
                        door_ref=d_ref,
                        person_name=p_name,
                        person_ref=p_ref,
                        cell=commitment.norm_cell(self.session.cur.get("cell_id") or seen.get("cell")),
                        stage=self._stage(),
                        turn=turn,
                    )
                    self._resumed_wait_step = None
        if step and step.state == "open":
            self._order_ahead(self.plan.open[self.plan.open.index(step):], seen, turn)
        why = " ".join(move.text.split()[:P.WHY_MAX_WORDS])
        note = " ".join((step.why if step else self.plan.strategy if self.plan else note).split()[
            :P.NOTE_MAX_WORDS])
        goal = {"goal": tracker.serve(s, move.action, self.plan.goal if step and self.plan else None)} if (
            preparation.active(s.goal)) else {}
        errands.take(s, None)  # one more decision on the errand she has
        return {"action": move.action, "why": why, "note": note}, {
            **goal, "why": why, "note": note, "source": source, "from": move.source,
            "sure": round(choice.sure, 3), "latency_s": round(choice.latency_s, 3),
            "calls": [{"call": 0, "error": choice.error, "latency_s": round(choice.latency_s, 3),
                       "source": source}]}

    def _order_ahead(self, last: list[Step], seen: dict[str, Any], turn: int) -> None:
        """Order the next plan while the last long step of this one goes on."""
        if self._wish or last[0].action["type"] not in TAKES_TIME or any(
                x.action["type"] not in AT_ONCE | MAY_BE_OVER for x in last[1:]):
            return
        self._wish, self._last = LAST_STEP, [x for x in last if x.action["type"] not in AT_ONCE]
        self._wake_planner(seen, turn)

    def _goes_without_saying(self, action: dict[str, Any], seen: dict[str, Any], turn: int) -> None:
        """`onward` goes on with a step, or begins the one behind it: to ask whom she has walked to. In 146 of
        293 plans that ran out nobody had ordered the next, and she stood for ten seconds after each."""
        step = self._doing[2] if self._doing else None
        if not self.plan or step not in self.plan.open:
            return
        rest = self.plan.open[self.plan.open.index(step):]
        if rest[0].action["type"] != action["type"]:
            rest = rest[1:]
        if rest and rest[0].action["type"] == action["type"]:
            self._order_ahead(rest, seen, turn)

    def _obvious(self, seen: dict[str, Any], rows: list[M.Move]) -> M.Move | None:
        """The move that needs no question: the next step of the plan, or to wait for the plan."""
        if seen.get("menu"):
            return self._at_counter(seen, rows[0])
        # Each bite calls the question off and starts it again, and she runs on meanwhile. batch1_knight_048
        # lost 90 of its last 140 health so, before it had an answer (AI-824).
        if (foe := heels.chaser(self.session)) and (fight := next((
                row for row in rows if row.action["type"] == "attack" and row.action.get("ref") == foe["ref"]
                and not self._used_up(self._what(row, seen), TRIES)[0]), None)):
            return fight
        if self.minds.planner is None or self._foes() or (
                seen.get("situation") or {}).get("hostiles") or seen.get("stalled"):
            return None
        new = {row.key for row in rows} - self._offered
        self._offered |= new
        hp, full = seen.get("hp"), seen.get("max_hp")
        if isinstance(hp, (int, float)) and isinstance(full, (int, float)) and hp < WELL * full:
            return None
        if potions.cure_due(self.session, self.session.cur) and (cure := next((
                row for row in rows if row.key == "cure" and not self._used_up(row.same, TRIES)[0]), None)):
            return cure
        step = next(iter(self.plan.open), None) if self.plan else None
        if step is None or self._waits():
            idle = next((row for row in rows if row.key in ("stand_by", UP)), None)
            return idle if self._patience > 0 and not any(k.startswith(WHILE_WAITING) for k in new) else None
        if (step.tries or step.cut > CARRY_ON or self._wish or self.plan.journal != self._journal()
                or rows[0].source != "plan" or seen.get("over_encumbered")):
            return None
        if rows[0].key != "plan_1":  # the next step cannot be done now, and the ones behind it may rest on it
            return None
        if step is getattr(self, "_resumed_wait_step", None):
            return rows[0]
        stood = self._stood_for(rows[0])
        if (stood if stood is not None else step) is not step or (
                self._used_up(self._what(rows[0], seen), TRIES)[0]):
            return None
        here = {row.key for row in rows if row.key in new and row.key.startswith(AT_HAND)
                and "they told all they had" not in row.text and "Guard" not in row.key}
        return None if here - {rows[0].key} else rows[0]

    def _at_counter(self, seen: dict[str, Any], first: M.Move) -> M.Move | None:
        """What the plan wants from this merchant."""
        step = self._stood_for(first) or next(iter(self.plan.open), None) if self.plan else None
        if first.source != "plan" or step is None or step.action["type"] not in COUNTER or (
                step.tries or step.cut > CARRY_ON or self._used_up(self._what(first, seen), 1)[0]):
            return None
        return first

    def _leaves_shop(self, menu: dict[str, Any], move: M.Move) -> bool:
        """She is about to go, and what to buy here is still being thought over.

        rt_shara_07 closed the shop while Sonnet wrote "buy the Dwarven Greaves". It went out of the city,
        back in and across it to the smith again (AI-551)."""
        row = next((r for r in menu.get("options") or () if r.get("i") == move.action.get("option")), {})
        goes = move.key == "close" or move.action["type"] == "menu_select" and row.get("label") in (
            "Goodbye", "Exit")
        return goes and _shop(menu) and self._patience > 0 and (
            self.planning is not None or self._wish == OFFER)

    def _doubt_signature(self, seen: dict[str, Any]) -> tuple[Any, ...] | None:
        if not (self.plan and self.plan.open):
            return None
        first = self.plan.open[0]
        idx = self.plan.steps.index(first)
        working = ((seen.get("your_goals") or {}).get("working_on") or {}).get("goal")
        basis = str(working or self.plan.goal or "")
        cell = commitment.norm_cell(self.session.cur.get("cell_id"))
        return (self.plan.turn, idx, M.same(first.action), first.tries, first.cut, cell, self._stage(), basis)

    def _in_doubt(self, seen: dict[str, Any], turn: int, move: M.Move, choice: Choice) -> bool:
        """Whether to stay here until the plan is there. What she can do on the spot goes on."""
        doubted = choice.says.get("new_plan", 0) >= UNSURE
        self._doubts = self._doubts + 1 if doubted and move.source != "plan" else 0
        if self._too_soon(move):
            return True
        if self.minds.planner is None or move.source == "plan":
            return False
        if move.key == "wait":  # nothing is left to do here, whatever the plan says
            self._wish = self._wish or NO_MOVE
            if self.planning is None:
                self._idle_wait = True
            return False
        if seen.get("menu"):
            return self._leaves_shop(seen["menu"], move)
        if doubted and self.plan and self.plan.open:
            sig = self._doubt_signature(seen)
            if sig is not None and sig == getattr(self, "_last_doubt_sig", None):
                return False
            if self._doubts < DOUBTS:
                return False
            self._last_doubt_sig = sig
        if doubted:
            self._wish = NOT_FIT
            if choice.sure >= SURE:
                # It is as sure of this move as of an answer. rt_life_09 stood beside the Mysterium Xarxes, 82
                # percent for taking it, and waited until the whole cult was upon her (AI-597).
                return False
        elif choice.sure < UNCLEAR:
            self._wish = NO_MOVE
        elif self.plan and self.plan.open:
            return False
        if move.action["type"] not in LEAVES or self._foes() or self._patience <= 0:
            return False
        self._wake_planner(seen, turn)
        # Between two plans there is a rest. She does not walk off in it either.
        return self.planning is not None or time.monotonic() < self._plan_after and not (
            self.plan and turn - self.plan.turn < AFRESH)  # too early for another one: that would be in vain

    def _too_soon(self, move: M.Move) -> bool:
        """She would leave for another town on a plan that is just being replaced.

        batch1_knight_055 asked the jailor of Bruma for a visit. He agreed and went to open the gate, and
        she set out for Chorrol: "if lawful access fails" was the next step of the old plan. The new one,
        eleven seconds later, said to wait for him. 41 of 77 such trips were not what the new plan began
        with (AI-835).
        A plan ordered because the last step has begun is no reason: that step is this trip."""
        return self.planning is not None and move.action["type"] == "fast_travel" and (
            self._asked[1] != LAST_STEP and self._patience > 0 and not self._foes())

    def _idle(self) -> M.Move:
        """To wait for the plan, where there is air to breathe. batch1_knight_015 stood by under water, with
        the surface an arm's length above it, and drowned (AI-779)."""
        obs = self.session.cur
        if breath.held(obs) and not self._used_up(M.same({"type": "surface"}), LATELY + 1)[0]:
            return M.Move(UP, f"Swim up to the air: she has {obs['body']['breath']:.0f} seconds of it left",
                          {"type": "surface"}, "here")
        return M.Move("stand_by", GUARD, {"type": "wait", "ms": 1000.0}, "idle")

    def _stand_by(self, *, until_unblocked: bool = False) -> None:
        """Wait in one go until the plan is there, and then look again. rt_shara_06 chose, waited a second and
        chose again, six times in a row on its arrival in Skingrad (AI-547)."""
        began = time.monotonic()
        until = began + max(self._patience, 1.0)
        active_q = len(self.quarantine.snapshot()["cooldowns"]) if until_unblocked else 0

        def over(seconds: float) -> bool:
            if until_unblocked and len(self.quarantine.snapshot()["cooldowns"]) < active_q:
                return True
            if self.planning is not None:
                self._poll_planner()
                there = self._pending_reply is not None or self.planning.done.wait(seconds)
            else:
                time.sleep(seconds)
                there = time.monotonic() >= self._plan_after
            return there or time.monotonic() >= until

        try:
            self._live_on(over)
        finally:
            self._patience -= (stood := time.monotonic() - began)
        self._log("overtaken.jsonl", {"why": "stood by", "stood_s": round(stood, 2),
                                      "t_ms": self.session._t_ms()})
        if (ds := getattr(self.session, "decision_stats", None)) is not None:
            ds.on_stand_by(stood_s=stood)
        raise P.Overtaken("she has stood by for the plan")

    def _live_on(self, over: Callable[[float], bool], *, glide: bool = False) -> None:
        """The game runs until it is `over`: the answer is there. In a menu it stands still by itself.

        When `glide=True` (short DecisionMind choices only), keep walking forward for up to 12 frames
        (200 ms) if the previous step carried forward motion and no hostile/hazard is close."""
        s, start = self.session, self.session.cur
        glided = 0
        while not over(0.01):
            s._honour_control()
            s._check_wall()
            if over_now := s._game_over() if hasattr(s, "_game_over") else None:
                self._log("overtaken.jsonl", {"why": over_now, "t_ms": s._t_ms()})
                raise P.Overtaken("game over")
            if start.get("mode") == 1 and s.cur.get("mode") != 1:  # "Martin has been slain": a box came up
                self._log("overtaken.jsonl", {"why": MENU, "t_ms": s._t_ms()})
                raise P.Overtaken(MENU)
            if s.cur.get("mode") != 1 or not s.flows():
                s._check_shim_end()
                over(0.05)
                continue
            can_glide = glide and glided < 12
            tf = self._stance(glide=can_glide)
            did_glide = "0 key_down 0x11" in tf.lines
            if did_glide:
                glided += tf.frames
                self._glide_frames_this_call += tf.frames
                s._pending_glide_frames = getattr(s, "_pending_glide_frames", 0) + tf.frames
                s._cut_walk_clear_ahead = max(
                    0.0, float(getattr(s, "_cut_walk_clear_ahead", 0.0) or 0.0) - tf.frames * 8.5
                )
            s.execute({"type": "wait", "ms": THINK_FRAMES * 1000 / P.SHIM_FPS}, actor="harness",
                      phase="think", turnfile=tf)
            why = "she is running out of air" if breath.due(s, s.cur) else startled(start, s.cur)
            if why and self._overtaken < OVERTAKEN:
                self._overtaken += 1
                self._log("overtaken.jsonl", {"why": why, "t_ms": s._t_ms()})
                raise P.Overtaken(why)

    def _stance(self, *, glide: bool = False) -> P.TurnFile:
        obs = self.session.cur
        close = [r for r in P.nearby_raw(obs) if r.get("hostile") and not r.get("dead")
                 and r["dist"] <= GUARD_NEAR]
        up = bool(close) and (obs.get("body") or {}).get("weapon_out") == 1
        if (
            glide
            and not close
            and obs.get("mode") == 1
            and float(getattr(self.session, "_cut_walk_clear_ahead", 0.0) or 0.0) >= 220.0
            and not (obs.get("body") or {}).get("swimming")
            and not breath.held(obs)
            and not (obs.get("target") or {}).get("ref")
            and not blades_about(self.session, obs)
        ):
            hp, full = obs.get("hp"), obs.get("max_hp")
            healthy = not (
                isinstance(hp, (int, float))
                and isinstance(full, (int, float))
                and full > 0
                and hp < WELL * full
            )
            if healthy:
                end = THINK_FRAMES - 1
                lines = ["0 key_down 0x11", f"{end} key_up 0x11"]
                if getattr(self.session, "_last_step_carried_run", True):
                    lines.extend(["0 key_down 0x2A", f"{end} key_up 0x2A"])
                return care.on_the_go(self.session, P.TurnFile(
                    self.session.seq, THINK_FRAMES, False, lines))
        return care.on_the_go(self.session, P.TurnFile(
            self.session.seq, THINK_FRAMES, False, ["0 mouse_button 1 down"] if up else [],
            keep_buttons=2 if up else 0))

    # --- what she can do ---

    def _allowed(self, seen: dict[str, Any], refs: set[str] | None, n_markers: int | None,
                 n_options: int | None) -> M.Allowed:
        s = self.session

        def check(action: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
            reply = {"action": action, "why": "", "note": ""}
            try:
                belongings.check_transfer_action(seen, reply)
                if preparation.active(s.goal):
                    stash.check_action(s, s.cur, seen, reply)
                menu_kind = s._menu_kind_for(reply, seen)
                if (
                    menu_kind is None
                    and getattr(s, "new_game", False)
                    and not seen.get("menu")
                    and isinstance(action, Mapping)
                    and action.get("type") == "fast_travel"
                ):
                    menu_kind = "map"
                return (
                    P.validate_reply(
                        reply, senses=s.opt.senses, nearby_refs=refs, clean=s.new_game,
                        n_results=len(seen.get("survey") or ()), menu_kind=menu_kind,
                        n_markers=n_markers, n_options=n_options,
                    )["action"],
                    None,
                )
            except P.ActionError as exc:
                return None, str(exc)

        def allowed(action: dict[str, Any]) -> dict[str, Any] | None:
            return check(action)[0]

        allowed.why = lambda action: check(action)[1]  # type: ignore[attr-defined]
        return allowed

    def _moves(self, seen: dict[str, Any], allowed: M.Allowed) -> list[M.Move]:
        s = self.session
        in_world = not seen.get("menu")
        locked_in = in_world and self._sync_locked_in(seen)
        stage = self._stage()
        # Old frequency limits must not extend an expired or out-of-scope quarantine.
        released = {hit.what for key, hit in self._strikes.items() if key[2] != stage
                    or not hit.local(s.cur) or (hit.count >= TRIES and not self.quarantine.remaining(*key))}
        if released:
            self.lately = deque(((what, r) for what, r in self.lately if what not in released
                                 or not _failed(_receipt("", r))), maxlen=LATELY)
        dealer = self._settle(seen) if in_world else None
        sent = self._retire_obsolete_steps()
        urged = sent if in_world else None
        steps, self._stands_for, self._trades = [], {}, set()
        # In order: the one after the next only when that has failed, is used up, or cannot be done here.
        wants = {
            self._sought,
            *(x.action.get("query") for x in self.plan.steps if x.state not in ("done", "superseded")),
        } if self.plan else None
        waiting = self._waits()
        first = next(iter(self.plan.open), None) if self.plan else None
        open_plan = (
            self.plan.open
            if self.plan and not (in_world and (waiting or self._combat_bailing_news(seen)))
            else ()
        )
        open_plan_queries = {
            str(x.action.get("query") or "").casefold() for x in open_plan if x.action.get("query")
        }
        if (
            locked_in
            and seen.get("survey")
            and str(seen.get("survey_query") or "").casefold() not in open_plan_queries
        ):
            seen = {
                **seen,
                "survey": [
                    r for r in seen["survey"] if isinstance(r, Mapping) and self._survey_row_is_here(r, seen)
                ],
            }

        def blocked(move: M.Move) -> bool:
            key = self._move_key(move, seen, stage)
            strike = self._strikes.get(key)
            return bool(self.quarantine.remaining(*key) and (not strike or strike.local(s.cur)))

        for x in open_plan:
            action, how = self._in_world_step(x, seen, allowed, dealer) if in_world else (x.action, "")
            if in_world and x is urged and action["type"] in RUNS and self._foes() and not heels.no_run(s):
                action, how = {**action, "past_enemies": True}, f"{how}, with no stop for a fight"
            if not in_world and (row := _counter(
                    action, seen["menu"], allowed, market.the_spell(s, x.action.get("item")))) and (
                    action["type"] != "repair" or preparation.mending(s, sound=100)[0]):
                action, how = {"type": "menu_select", "option": row["i"]}, f": choose \"{row['label']}\""
            if in_world and blocked(M.Move("", "", action, "plan")):
                if x is first and action["type"] == "attack" and self.planning is None and not self._wish:
                    self._wish = f"{FAILED}{said(x.action)} (unreachable)"
                if action["type"] in RESTS_ON:
                    break
                continue
            if in_world and dealer and dealer["for"] == "buy" == x.action["type"]:
                self._trades.add(M.same(action))  # however often they were asked about other things (AI-744)
            elif in_world and action["type"] not in ALWAYS:
                over, ends = self._used_up(self._what(M.Move("", "", action, "plan"), seen),
                                           goes=action["type"] in GOES)
                if any(map(_settled, ends)):
                    x.state = "done"
                    self.since_plan.append(f"{said(x.action)} -> nothing to do there")
                if over:
                    continue  # it hid the steps behind it: "repair" first, and no way to Adrienne (AI-547)
            # `_settle` has looked at the first one only. When that one is used up, the next is no less in
            # vain: batch1_neutral_048 went to hand over a letter that she did not have (AI-822).
            if in_world and x is not first and (self._in_vain(x, seen) or action["type"] in GOES and (
                    self._is_there(seen, str(action.get("query") or "")))):
                if x.action["type"] == "cast" or (
                    x.action["type"] == "buy"
                    and housing_cues.premature_furnishing_reason(s, x.action.get("item"))
                ):
                    break
                continue  # 24 clicks to look for something to repair, on the way to other things (AI-556)
            if (
                in_world
                and not steps
                and allowed(action) is None
                and (bad := self._unofferable_in_world(x, seen, allowed, dealer))
            ):
                self._fails(x, bad)
                if x.state == "failed":
                    break
                continue
            if action is not x.action:
                self._stands_for[M.same(action)] = x
                wants.add(action.get("query"))
            asked = str(action.get("query")).casefold() if in_world and action["type"] in GOES else None
            if asked and asked == just_found(seen) and not action.get("past_enemies"):
                # What was found is offered itself. rt_life_01 looked for the same shaman three times running,
                # and each time the list of two was before her (AI-572).
                ways = [
                    way
                    for row in M.found(seen)
                    if allowed(way := {"type": "travel", "option": row.get("i")}) is not None
                    and not blocked(M.Move("", "", way, "survey"))
                    and not self._used_up(M.same(way), AGAIN, goes=True)[0]
                ]
                if ways:
                    if x is getattr(self, "_resumed_wait_step", None) and len(ways) == 1:
                        action = ways[0]
                        self._stands_for[M.same(action)] = x
                    else:
                        self._stands_for |= {M.same(way): x for way in ways}
                        break
            n = len(steps) + 1
            steps.append((f"plan_{n}", f"{'NEXT STEP' if n == 1 else 'Later step'} of the plan: "
                          f"{said(x.action)}{how}. {x.why}", action))
            if action["type"] in GOES and action.get("query") == seen.get("survey_query"):
                self._stands_for |= {M.same({"type": "travel", "option": row.get("i")}): x
                                     for row in (seen.get("survey") or ())[:M.SURVEYED]}
            if not (x.tries or x.cut) and allowed(action) is not None:
                break
        if wants is not None and str(seen.get("survey_query")).casefold() not in {
                str(want).casefold() for want in wants}:
            seen = {**seen, "survey": ()}  # looked up for a plan that is no more
        quests = self._leads_on() if in_world else ()
        if locked_in and quests:
            quests = self._quest_leads_here(list(quests), seen)
        unasked = {r["ref"] for r in talk.people(s)} if in_world else None
        wanted = " ".join([self.plan.strategy, *(x[1] for x in steps)]) if self.plan else ""
        kind = (seen.get("menu") or {}).get("kind")
        result = (seen.get("last") or {}).get("result") or {}
        if isinstance(result, ActionResult):
            result = result.detail
        self._pages = self._pages + 1 if kind in M.PAGES and not result.get("inventory_change") else 0
        face, before = M.face(seen), self._left
        self._left = face
        no_getaway = in_world and self._getaway_spent(seen)
        extra_seen: dict[str, Any] = {}
        if locked_in:
            if seen.get("stash_chore") and not self._stash_is_here(seen):
                extra_seen["stash_chore"] = None
            if isinstance(sit := seen.get("situation"), Mapping) and isinstance(
                sit.get("options"), list | tuple
            ):
                kept_opts = [
                    opt
                    for opt in sit["options"]
                    if not isinstance(opt, Mapping) or self._situation_option_is_here(opt, seen)
                ]
                if len(kept_opts) != len(sit["options"]):
                    extra_seen["situation"] = {**sit, "options": kept_opts}
        if getattr(self, "expedition", None) is not None and in_world:
            extra_seen["expedition_active"] = True
            extra_seen["hammers_carried"] = (
                belongings.item_count(s.cur.get("possessions") or {}, 0xC) > 0
            )
        if no_getaway:
            extra_seen["no_getaway"] = True
        if in_world and hasattr(self, "tracker"):
            foe_speeds = {
                str(t.ref_id).upper(): float(t.threat.move_speed)
                for t in self.tracker.state.live_hostiles()
                if getattr(t, "threat", None) is not None
            }
            if foe_speeds:
                extra_seen["foe_speeds"] = foe_speeds
        if in_world and seen.get("survey") and commitment.career_losses(s):
            updated_survey = []
            changed_survey = False
            for r in seen["survey"]:
                if (
                    isinstance(r, Mapping)
                    and not r.get("danger")
                    and (
                        hits := commitment.way_deaths(
                            s,
                            r,
                            origin_cell=s.cur.get("cell_id"),
                            origin_pos=s.cur.get("pos"),
                        )
                    )
                ):
                    updated_survey.append({**r, "way_deaths": commitment.format_way_deaths(hits)})
                    changed_survey = True
                else:
                    updated_survey.append(r)
            if changed_survey:
                extra_seen["survey"] = updated_survey
        listed_seen = {**seen, **extra_seen} if extra_seen else seen
        nearby_items = listed_seen.get("nearby") or ()
        door_refs = [r.get("ref") for r in nearby_items if r.get("type") == "DOOR" and r.get("ref")]
        refused_doors = M.refused_door_refs(s, door_refs) if in_world else ()
        unlootable = M.unlootable_corpse_refs(s, nearby_items) if in_world else ()
        target_level = (listed_seen.get("target") or {}).get("lock_prompt") if in_world else None
        lock_action = (
            {"type": "cast", "item": sp.name}
            if target_level
            and locks.picks_carried(s) == 0
            and (sp := locks.opener(s, target_level)) is not None
            else None
        )
        rows = M.listed(
            listed_seen, plan=steps, quests=quests, unasked=unasked, allowed=allowed, wanted=wanted,
            lost=self._pages > PAGES, emptied=loot.emptied(s), victims=self._victims(seen),
            in_vain=self.last_action if face and face == before else None, blocked=blocked,
            refused_doors=refused_doors, unlootable=unlootable, lock_action=lock_action,
        )
        if locked_in and not preparation._plants(s.cur, s):
            rows = [row for row in rows if row.key != "gather_now"]
        if kind == "dialogue" and seen["menu"].get("options") and not talk.more(
                s, seen["menu"], getattr(talk._memory(s), "_speaker", None)):
            rows = [row for row in rows if row.action["type"] != "ask"]  # they have said it all (AI-778)
        if in_world and any(row.action["type"] == "heal" for row in rows) and care.no_heal_now(s):
            rows = [row for row in rows if row.action["type"] != "heal"]
        if in_world and hasattr(s, "in_world_refusal"):
            kept = [row for row in rows if not s.in_world_refusal(row.action)]
            if kept:
                rows = kept
        if in_world:  # what a search found, and the doors around her
            leads = {r.get("ref"): r for r in seen.get("nearby") or ()} | {
                r.get("i"): r for r in seen.get("survey") or ()}
            rows = [row for row in rows if row.source == "plan" or row.action["type"] not in RUNS or not (
                at := leads.get(row.action.get("ref", row.action.get("option", "")))) or not (
                revisits.in_vain(s, at, seen.get("survey_query")))]
        off = levers.doors_off(s) if in_world else ()
        rows = [row for row in rows if row.action.get("ref") not in off]
        if in_world:
            rows = [
                row
                for row in rows
                if not (
                    (wdoor := self._withdraw_door(row, seen))
                    and duel._back_to_them(s, s.cur, wdoor)
                )
            ]
        rows = M.on_the_way(rows, (seen.get("floor_route") or {}).get("doors") if in_world else None)
        if in_world and M.surrounded(seen):
            if (back := self._way_back(off)) and not any(row.same == back.same for row in rows):
                rows.append(back)
            rows = [row for row in rows if row.action["type"] != "retreat"] or rows
        rows = M.no_escape(rows, seen) if in_world else rows
        if in_world and self._combat_bailing_news(seen):
            hp_now, full_now = seen.get("hp"), seen.get("max_hp")
            above_emergency = not (
                isinstance(hp_now, (int, float))
                and isinstance(full_now, (int, float))
                and full_now > 0
                and hp_now < 0.25 * full_now
            )
            if above_emergency and any(
                row.action["type"] in ("attack", "heal", "drink", "protect") and not blocked(row)
                for row in rows
            ):
                rows = [
                    row
                    for row in rows
                    if not row.key.startswith(FLIGHTS) and row.action["type"] != "retreat"
                ] or rows
        if in_world and (friends := {ref for ref, _ in companions.turned(s, s.cur)}) and (
                alignment.of(s).moral != "evil"):  # her own blow made them fight her (AI-614)
            rows = [row for row in rows if row.action["type"] != "attack" or (
                row.action.get("ref") not in friends)]
        if in_world:  # no second word to those who have told all, unless a step wants it (AI-598)
            at = (seen.get("target") or {}).get("ref")
            rows = [row for row in rows if row.source == "plan" or not (
                row.action["type"] in ("ask", "activate") and self._heard_out(row.action.get("ref") or at))]
        # A door inside a room is behind her once she has been there. rt_life_10 went from one to the other of
        # two and back again, 28 seconds, with nothing behind them (AI-600).
        inside = {r.get("ref") for r in seen.get("nearby") or () if r.get("type") == "DOOR" and not (
            r.get("leads_to"))}
        fresh = []
        for row in rows:
            most = AGAIN if not row.key.startswith("door_") else 1 if row.action["ref"] in inside else DOORS
            goes = row.source == "plan" and row.action["type"] in GOES
            over, ends = self._used_up(self._what(row, seen), most, goes)
            if over and row.key != "close" and not (
                    row.action["type"] in ALWAYS or row.same in self._trades):
                continue
            fresh.append(row if not ends else M.Move(
                row.key, f"{row.text} [done {len(ends)}x lately, last: {_label(ends[-1])}]",
                row.action, row.source))
        rows = fresh or rows
        idle = self._idle() if in_world else None
        if idle and (idle.key == UP or waiting and not self._foes()):
            rows.append(idle)
        elif not rows:
            rows.append(M.Move("wait", "Wait a second: there is nothing you can do right now",
                               {"type": "wait", "ms": 1000.0}, "idle"))
        return M.available(rows, blocked)

    def _victims(self, seen: dict[str, Any]) -> dict[str, str]:
        """Whom she may attack though they mean her no harm, and why."""
        s = self.session
        return {} if seen.get("menu") or alignment.of(s).moral != "evil" else {
            row["ref"]: why for row in seen.get("nearby") or () if row.get("type") == "NPC_"
            and not row.get("dead") and (why := alignment.may_attack_person(s, row.get("ref")))}

    def _may_strike(self, ref: str, seen: dict[str, Any]) -> bool:
        row = next((row for row in seen.get("nearby") or () if row.get("ref") == ref), {})
        return bool(row.get("hostile") or row.get("enemy") or alignment.may_attack_person(self.session, ref))

    def _news_to_come(self, seen: dict[str, Any] | None = None) -> bool:
        """Whether the journal moved on or she resumed after a loss, and that plan is in flight."""
        return (
            not (seen or {}).get("menu")
            and self.planning is not None
            and _urgent_plan_reason(self._asked[1])
        )

    def _combat_bailing_news(self, seen: dict[str, Any] | None = None) -> bool:
        if not self._news_to_come(seen):
            return False
        cur_epoch = getattr(getattr(self, "planner", None), "epoch", None)
        return cur_epoch is not None and getattr(self, "_combat_news_epoch", None) == cur_epoch

    def _await_news(self, seen: dict[str, Any], turn: int, allowed: M.Allowed) -> bool:
        """Keep the game running live while waiting for an urgent replacement plan."""
        if not self._news_to_come(seen):
            return False
        cur_epoch = getattr(self.planner, "epoch", None)
        if cur_epoch is not None and self._combat_news_epoch == cur_epoch:
            return False
        s, job = self.session, self.planning
        if job is None:
            return False
        budget = (
            float(getattr(self.planner, "_timeout", None) or PLAN_S)
            if isinstance(job, PlanJob)
            else self._patience
        )
        if budget <= 0:
            return False
        start_obs = getattr(s, "cur", None) or {}
        start_hp = start_obs.get("hp")
        full_hp = (start_obs.get("possessions") or {}).get("max_hp") or seen.get("max_hp") or 0.0
        flows = callable(getattr(s, "flows", None)) and bool(s.flows())
        until = time.monotonic() + budget
        before = self.plan
        self._advance_planner()
        while time.monotonic() < until:
            if self.planning is None and _urgent_plan_reason(self._wish) and not self._plan_failed:
                self._plan_after = 0.0
                self._wake_planner(seen, turn)
            job = self.planning
            if job is None:
                break
            while time.monotonic() < until:
                self._poll_planner()
                if self._pending_reply is not None or job.done.is_set():
                    break
                cur = getattr(s, "cur", None) or {}
                if hasattr(s, "_game_over") and (over_now := s._game_over()):
                    self._log("overtaken.jsonl", {"why": over_now, "t_ms": s._t_ms()})
                    raise P.Overtaken("game over")
                if start_obs.get("mode", 1) == 1 and cur.get("mode", 1) != 1:
                    self._log("overtaken.jsonl", {"why": MENU, "t_ms": s._t_ms()})
                    raise P.Overtaken(MENU)
                if flows and breath.due(s, cur):
                    self._log("overtaken.jsonl", {"why": "she is running out of air", "t_ms": s._t_ms()})
                    raise P.Overtaken("she is running out of air")
                cur_hp = cur.get("hp")
                if (
                    isinstance(start_hp, (int, float))
                    and isinstance(cur_hp, (int, float))
                    and (
                        start_hp - cur_hp > max(15.0, 0.08 * float(full_hp or 100.0))
                        or (full_hp and cur_hp < 0.35 * float(full_hp) and cur_hp < start_hp - 1.0)
                    )
                ):
                    self._combat_news_epoch = getattr(self.planner, "epoch", None)
                    return False
                rem = until - time.monotonic()
                if rem <= 0:
                    break
                if flows and cur.get("mode", 1) == 1:
                    if job.done.wait(min(0.005, rem)):
                        self._poll_planner()
                        break
                    s.execute(
                        {"type": "wait", "ms": THINK_FRAMES * 1000 / P.SHIM_FPS},
                        actor="harness",
                        phase="think",
                        turnfile=self._stance(),
                    )
                    self._advance_planner()
                    if self.planning is not job:
                        break
                else:
                    if job.done.wait(min(0.05, rem)):
                        self._poll_planner()
                        break
                s._honour_control()
                s._check_wall()
                if hasattr(s, "_check_shim_end"):
                    s._check_shim_end()
            self._poll_planner()
            if self.planning is None and _urgent_plan_reason(self._wish) and not self._plan_failed:
                continue
            if self._pending_reply is None and not (not isinstance(job, PlanJob) and job.done.is_set()):
                return False
            self._take_plan(turn, seen)
            if self._plan_failed:
                return False
            if self.plan is not before or (self.planning is None and not _urgent_plan_reason(self._wish)):
                break
        if self.plan is before:
            return False
        self._sync_expedition(seen, turn)
        self._retire_obsolete_steps()
        self._keep_place()
        s.plan_buys = {
            str(x.action["item"]): x.action.get("count") or 1
            for x in (self.plan.open if self.plan else ())
            if x.action["type"] == "buy" and x.action.get("item")
        }
        if not seen.get("menu"):
            self._settle(seen, allowed)
        return True

    def _withdraw_door(self, row: M.Move, seen: Mapping[str, Any]) -> str | None:
        """The door behind a `withdraw_via_*` move, including when it is under the crosshair (`activate`)."""
        if not row.key.startswith("withdraw_via_"):
            return None
        if ref := row.action.get("ref"):
            return str(ref)
        sit = seen.get("situation") if isinstance(seen.get("situation"), Mapping) else {}
        spot_id = row.key.removeprefix("withdraw_via_")
        for opt in sit.get("options") or ():
            if not isinstance(opt, Mapping):
                continue
            meta = opt.get("meta") if isinstance(opt.get("meta"), Mapping) else {}
            if opt.get("id") == row.key or (spot_id and meta.get("spot_id") == spot_id):
                act = opt.get("action")
                if isinstance(act, Mapping) and (oref := act.get("ref")):
                    return str(oref)
                skey = str(meta.get("spot_key") or "")
                if skey.startswith("door:") and len(skey) > 5:
                    return skey[5:]
        for opt in getattr(self, "last_options", None) or ():
            meta = getattr(opt, "metadata", None)
            if isinstance(meta, Mapping) and (
                getattr(opt, "option_id", None) == row.key
                or (spot_id and meta.get("spot_id") == spot_id)
            ):
                skey = str(meta.get("spot_key") or "")
                if skey.startswith("door:") and len(skey) > 5:
                    return skey[5:]
        if row.action.get("type") == "activate":
            target = seen.get("target") if isinstance(seen.get("target"), Mapping) else {}
            if target.get("type") in (None, "DOOR") and (tref := target.get("ref")):
                return str(tref)
        return None

    def _way_back(self, off: Container[str]) -> M.Move | None:
        """The run to the door she came in by. The list of what is near ends with the twelfth thing, so in a
        pack the door is not on it: batch1_good_085 had run 130 m past seven Daedra for 9 health, and then
        stepped back from one after the other until she was dead (AI-871)."""
        s = self.session
        ref = getattr(s, "came_by", None)
        door = skills._find(s.cur, ref) if ref else None
        if not door or ref in off or heels.no_run(s) or not skills.refuge(s, ref) or (
                skills.shut_to_her(s, s.cur, ref)):
            return None
        return M.Move("way_back", f"Run back out by the door you came in by, past them all: "
                      f"{s.name_of(ref, None) or 'the door'}, {M._far(door)}",
                      {"type": "go_to", "ref": ref, "past_enemies": True}, "here")

    def _quest_is_over(self, title: str) -> bool:
        s = self.session
        low = title.casefold()
        if any(str(t).casefold() == low for t in getattr(s, "completed_quests", None) or ()):
            return True
        catalog = getattr(s, "quest_catalog", None)
        if isinstance(catalog, Mapping) and catalog:
            over_forms = quest_log.over(s)
            forms = [f for f, q in catalog.items() if getattr(q, "title", "").casefold() == low]
            if forms:
                return all(f in over_forms for f in forms)
        updates = getattr(s, "quest_updates", None)
        if getattr(updates, "quests", None) is not None and isinstance(catalog, Mapping):
            return False
        return getattr(s, "quest_catalog", None) is None and getattr(updates, "quests", None) is None

    def _plan_quest_moved(self, plan: Plan) -> str | None:
        if plan.journal is None or (now := self._journal()) == plan.journal:
            return None
        before = dict(plan.journal)
        now_map = dict(now)
        raw_quest = (
            plan.quest
            or (
                self.focus.quest
                if self.focus and before.get(self.focus.quest) == self.focus.entry
                else None
            )
            or (
                self.expedition.quest
                if self.expedition and before.get(self.expedition.quest) == self.expedition.entry
                else None
            )
            or (focus.serves({"strategy": plan.strategy}, before) if before else None)
        )
        matched = (
            next((q for q in before if q.casefold() == raw_quest.casefold()), None)
            if raw_quest
            else None
        )
        if matched is not None:
            if now_map.get(matched) == before[matched]:
                return None
            return (
                f'"{matched}" is complete'
                if matched not in now_map and self._quest_is_over(matched)
                else f'"{matched}" moved on'
            )
        if any(x.state == "done" and not x.sent for x in plan.steps):
            if disappeared := next((q for q in before if q not in now_map), None):
                return (
                    f'"{disappeared}" is complete'
                    if self._quest_is_over(disappeared)
                    else f'"{disappeared}" moved on'
                )
            if moved := next((q for q, v in now_map.items() if before.get(q) != v), None):
                return f'"{moved}" moved on'
        return None

    def _retire_obsolete_steps(self) -> Step | None:
        if (plan := self.plan) is None:
            return None
        urged = self._sent_on()
        if plan.open and (why := self._plan_quest_moved(plan)):
            changed = False
            for x in list(plan.open):
                if x is urged or x.sent:
                    continue
                x.state = "superseded"
                self.since_plan.append(f"{said(x.action)} -> not run: {why}")
                changed = True
            if changed:
                self._keep_state()
        return urged

    def _sent_on(self) -> Step | None:
        """The step that goes where the journal has just sent her. What is left of a fight before it is over.
        "The Great Gate has opened! I must enter it at once." The plan had that as its fourth step, two were
        on the list, and a new plan takes ten seconds. In them rt_life_30 turned to flee to Chorrol, and
        Martin was slain (AI-683). Only what the entry says counts. Its title is no place: batch1_knight_003
        ran on into the fort with "Leyawiin Recommendation", hurt and with two mages behind her (AI-771)."""
        if (plan := self.plan) is None:
            return None
        now, before = self._journal(), dict(plan.journal or ())
        if now != self._sent[0]:
            if now != plan.journal:
                self._sent = now, " ".join(
                    str(text) for title, text in now if before.get(title) != text).casefold()
            elif self._sent[0] is None:
                self._sent = now, ""
        for n, x in enumerate(steps := plan.open):
            name = str(x.action.get("query") or "").casefold()
            if x.action["type"] in RUNS and len(name) > 3 and name in self._sent[1]:
                for y in steps[:n]:
                    y.state = "done"
                    self.since_plan.append(f"{said(y.action)} -> not done: the journal sent her on to {name}")
                return x
            if x.action["type"] not in IN_A_FIGHT or not self._foes():
                break
        return self._sent_past(plan)

    def _sent_past(self, plan: Plan) -> Step | None:
        """The same when no step of the plan leads there: to what the quest that has moved on is about now, by
        the game data, for Decision 2 to weigh against the fight. Four plans of batch1_knight for the battle
        for Bruma had only foes in them and "stay with Martin". The Great Gate opened, the next plan was ten
        seconds away, and he was dead after 4, 9, 20 and 45. Once she is there the old plan is over: in the
        fifth try she got in, and turned back at once to follow him.

        A place that the entry only names sends her nowhere. While a quest is about somebody at her side, she
        stays with them."""
        s, before = self.session, dict(plan.journal or ())
        if went := next((x for x in plan.steps if x.sent), None):
            for y in plan.open if went.state == "done" else ():
                y.state = "done"
                self.since_plan.append(f"{said(y.action)} -> not done: the journal sent her on")
            return went if went.state == "open" else None
        new = {title: str(text) for title, text in self._journal() if before.get(title) != text}
        if not new or not self._foes():
            return None
        about: dict[str, set[int]] = {}
        for ref, title in quest_spots.aimed_at(s).items():
            about.setdefault(title, set()).add(ref)
        here = {P.parse_hex_id(row["ref"]) for row in P.nearby_raw(s.cur)}
        for title, text in new.items():
            if (refs := about.get(title)) and refs.isdisjoint(here):
                step = Step({"type": "travel", "query": title}, f"The journal has just moved on: "
                            f"{' '.join(text.split()[:30])}", sent=True)
                plan.steps.insert(0, step)
                return step
        return None

    def _leads_on(self) -> list[str]:
        """The quests of her log that have somewhere to go to from here. Those who can tell of The Antipodean
        Hammer live in the Shivering Isles. rt_life_23 chose to go on with it four times, twice in the middle
        of Oblivion, and each time only looked for its title (AI-657)."""
        s = self.session
        here = s.cur.get("cell_id"), self._news()
        if self._led[0] != here:
            titles = dict.fromkeys(row[0] for row in (
                *quest_spots.waiting(s), *quest_uses.waiting(s), *hearsay.waiting(s),
                *quest_spots.aiming(s)))
            self._led = here, [title for title in titles if any(
                not row.get("no_way") for row in (
                    *quest_spots.rows(s, title), *quest_uses.rows(s, title), *hearsay.rows(s, title),
                    *quest_spots.rows(s, title, quest_spots.aiming)))]
        rested = self._rested_titles_fast()
        return [title for title in self._led[1] if not (
            title.casefold() in rested
            or housing_cues.is_optional_house_quest(s, title)
            or self._effective_silent(title)
            or quest_news.stuck(s, title)
            or quest_things.locked_away(s, title))]

    def _waits(self) -> bool:
        """A plan is on its way, and of the old one nothing is left, or only what rests on a step that has
        just failed. rt_life_12 had not found the necromancers, and set out for the reward (AI-612)."""
        if self.planning is None:
            return False
        steps = self.plan.steps if self.plan else []
        n = next((n for n, x in enumerate(steps) if x.state == "open"), None)
        return (n is None or (n > 0 and steps[n - 1].state == "failed" and (
            steps[n - 1].action["type"] in RESTS_ON))) and self._patience > 0

    def _used_up(self, what: str, most: int = AGAIN, goes: bool = False) -> tuple[bool, list[ActionResult]]:
        """Whether she has done this often enough lately, or found nothing in it. And how it ended.

        `goes`: a way there that something broke off does not count, for she has not been there. Three enemies
        stopped rt_shara_53 on the way to a Sigil Stone. The step left the list, the one behind it was "after
        the gate is closed, ask the count for soldiers", and she walked out of the tower (AI-711)."""
        ends = [_receipt("", end) for done, end in self.lately if done == what]
        if goes:
            ends = [r for r in ends if r.status is not ActionStatus.INTERRUPTED]
        failed = sum(map(_failed, ends))
        return len(ends) >= most or failed >= TRIES or any(map(_settled, ends)) or self._no_way(what), ends

    def _no_way(self, what: str) -> bool:
        """Whether she has set out for this from here and got stuck, twice, with nothing new since."""
        if not self._strikes or not any(hit.what == what for hit in self._strikes.values()):
            return False
        stage = self._stage()
        return any(hit.what == what and key[2] == stage and hit.local(self.session.cur)
                   and hit.route_failure and self.quarantine.remaining(*key)
                   for key, hit in self._strikes.items())

    def _meant(self, x: Step, seen: dict[str, Any]) -> tuple[dict[str, Any], str]:
        """What a step asks for that says "ask" and not by which reference: the planner cannot know it while
        they are not near. It means the one it names, or the one the step before went to (AI-547)."""
        action = x.action
        if action["type"] == "stash":
            return stash.next_step(self.session, self.session.cur, seen) or action, ""
        if action["type"] in GOES and (name := self._to_come(seen, str(action.get("query") or ""))):
            return {"type": "listen"}, (f": {name} is not there yet, and the quest brings it. Wait for it, "
                                        "and leave those alone who see to it")
        if action["type"] not in BY_NAME or action.get("ref"):
            return action, ""
        steps = self.plan.steps
        before = steps[:next(n for n, y in enumerate(steps) if y is x)]
        whom = action.get("query") or next((y.action["query"] for y in reversed(before) if y.action.get(
            "query") and y.action["type"] in ("travel", "survey")), None)
        if not whom or self._is_there(seen, str(whom)):
            return action, ""
        if row := self._near(seen, str(whom)):
            return {**{k: v for k, v in action.items() if k != "query"}, "ref": row["ref"]}, (
                "" if action.get("query") else f" {row['name']}")
        return {"type": "travel", "query": whom}, f", who is {whom}: go there"

    def _to_come(self, seen: dict[str, Any], place: str) -> str | None:
        """The name of what she looks for, when it belongs right here and its quest has yet to bring it. What
        has come is in the survey as a thing she sees, without that note.

        Rythe was painting the way out of his picture. rt_shara_15 did not find it, talked to him instead, and
        that broke off his work for good (AI-598)."""
        if not place or place.casefold() != str(seen.get("survey_query")).casefold():
            return None
        rows = [r for r in seen.get("survey") or () if place.casefold() in str(r.get("name")).casefold()]
        now, world = self.session.cur, getattr(self.session, "world", None)
        if world is None or not now.get("pos") or not all(r.get("there") for r in rows):
            return None
        return next((r["name"] for r in rows if r.get("pos") and world.same_space(
            str(now.get("cell_id")), r["cell"]) and math.dist(r["pos"], now["pos"]) <= HERE), None)

    @staticmethod
    def _near(seen: dict[str, Any], whom: str) -> dict[str, Any] | None:
        return next((r for r in seen.get("nearby") or () if r.get("type") == "NPC_"
                     and (r.get("rises") or not r.get("dead"))
                     and str(r.get("name")).casefold() == whom.casefold()), None)

    def _elsewhere(self, action: dict[str, Any], allowed: M.Allowed) -> str | None:
        """The name of a person whom a step means by reference and who is not near. "Ask 0002D743" fell off
        the list once Erthor was two rooms away, and she left the cave without him (AI-545)."""
        if action["type"] not in ("ask", "follow", "protect") or not action.get("ref") or allowed(action):
            return None
        return self.session.name_of(action["ref"], None)

    def _elsewhere_ref(self, action: dict[str, Any], allowed: M.Allowed) -> str | None:
        """Formatted static FormID when a `go_to` target ref is out of sight (AI-1122)."""
        if action.get("type") != "go_to" or "ref" not in action or "marker" in action or allowed(action):
            return None
        rid = P.parse_hex_id(action["ref"])
        if rid is None or rid <= 0 or rid >= 0xFF000000:
            return None
        world = getattr(self.session, "world", None)
        if (
            world is not None
            and isinstance(getattr(world, "_placed", None), Mapping)
            and callable(person_rec := getattr(world, "_person_record", None))
            and rid not in world._placed
            and person_rec(rid) is None
        ):
            return None
        return P.fmt_id(rid)

    def _in_world_step(
        self,
        x: Step,
        seen: dict[str, Any],
        allowed: M.Allowed,
        dealer: dict[str, Any] | None = None,
    ) -> tuple[dict[str, Any], str]:
        s = self.session
        action, how = self._meant(x, seen)
        if dealer and action["type"] == dealer["for"]:
            action = {"type": "ask", "ref": dealer["ref"]}
            how = f", with {dealer['name']}: walk there and talk"
        if whom := self._elsewhere(action, allowed):
            # The day jailor was at work, and she woke the night jailor, who had the same name and
            # could not let her in (AI-839).
            many = getattr(getattr(s, "world", None), "how_many", lambda name: 1)(whom) > 1
            action = {"type": "travel", "query": action["ref"] if many else whom}
            how = f", who is {whom}: go there"
        elif away_ref := self._elsewhere_ref(action, allowed):
            world = getattr(s, "world", None)
            label = getattr(s, "name_of", lambda _r, _b: None)(away_ref, None) or (
                getattr(world, "placed_name", lambda _r: None)(away_ref)
            )
            action = {
                "type": "travel",
                "query": away_ref,
                **({"past_enemies": True} if action.get("past_enemies") else {}),
            }
            how = f" ({label}): travel there" if label else ": travel there"
        return action, how

    def _unofferable_in_world(
        self,
        x: Step,
        seen: dict[str, Any],
        allowed: M.Allowed,
        dealer: dict[str, Any] | None = None,
    ) -> str | None:
        if not callable(why_not := getattr(allowed, "why", None)):
            return None
        action, _ = self._in_world_step(x, seen, allowed, dealer)
        if allowed(action) is not None:
            return None
        if action.get("type") in ("sell", "buy"):
            try:
                P.validate_reply(
                    {"action": action, "why": "", "note": ""},
                    senses=self.session.opt.senses,
                    clean=self.session.new_game,
                    menu_kind="container",
                )
            except P.ActionError as exc:
                return str(exc)
            if any(
                isinstance(r, Mapping)
                and r.get("type") == "NPC_"
                and not r.get("dead")
                and not r.get("hostile")
                for r in seen.get("nearby") or ()
            ):
                return None
        return why_not(action) or "step cannot be offered here"

    def _settle(self, seen: dict[str, Any], allowed: M.Allowed | None = None) -> dict[str, Any] | None:
        """Close the steps that have nothing left to do, and say who would buy from her here. "Travel to
        Borba's" was the next step of someone who stood in Borba's, and "sell" came after it with nothing
        left to sell: she went in and out of the shop three times (AI-541)."""
        steps = self.plan.open if self.plan else []
        has_open_before = False
        for n, x in enumerate(steps):
            kind, place = x.action["type"], str(x.action.get("query") or "")
            then = steps[n + 1].action if n + 1 < len(steps) else {}
            if kind == "survey" and place and place.casefold() == just_found(seen):
                x.state = "done"
                self.since_plan.append(f"{said(x.action)} -> that list is before her")
                continue
            if kind in GOES and (self._is_there(seen, place) or then.get("type") in PERSONAL
                                 and self._near(seen, place)):
                x.state = "done"
                self.since_plan.append(f"{said(x.action)} -> already there")
                continue
            if whom := self._dead(x):
                self._fails(x, f"{whom} is dead: go to somebody else")
                continue
            why = self._in_vain(x, seen)
            if why == SMITH_ONLY and (smith := next(iter(market.smiths(self.session)), None)):
                return {**smith, "for": kind}
            if why:
                premature_buy = (
                    kind == "buy"
                    and housing_cues.premature_furnishing_reason(self.session, x.action.get("item")) == why
                )
                if kind == "cast" or premature_buy:
                    self._fails(x, why)
                    if x.state == "failed":
                        break
                    continue
                x.state = "done"
                self.since_plan.append(f"{said(x.action)} -> {why}")
                continue
            if kind == "sell":
                return next(({**r, "for": kind} for r in market.takers(self.session)), None)
            if kind == "buy" and x.action.get("item"):
                name, near = errands.the_name(self.session, x.action["item"]), market.who_has(
                    self.session, x.action["item"])
                if left := [r for r in near if not market.sold_out(self.session, r["name"], name)]:
                    return {**left[0], "for": kind}
                if near:
                    self._fails(x, f"{near[0]['name']} has no more of it")
                    if x.state == "failed":
                        break
                    continue
            if (
                allowed is not None
                and not has_open_before
                and (bad := self._unofferable_in_world(x, seen, allowed))
            ):
                self._fails(x, bad)
                if x.state == "failed":
                    break
                continue
            if kind != "heal":  # that can be done anywhere, and she may be where the step after it leads
                break
            has_open_before = True
        return None

    def _done_with(self, x: Step) -> tuple[str, str] | None:
        """(name, quest), when this step goes to somebody for a quest that wants nothing more of them."""
        name = str(x.action.get("query") or "") or (
            self.session.name_of(x.action["ref"], None) if x.action.get("ref") else None)
        why = set(re.findall(r"[^\W_]{5,}", x.why.casefold()))
        return next(((who, title) for who, title in quest_targets.done_with(self.session, name or "")
                     if why & set(re.findall(r"[^\W_]{5,}", title.casefold()))), None)

    def _handled_by_fated_attack(self, x: Step, what: str) -> str | None:
        if self.plan is None or x not in self.plan.open:
            return None
        after = self.plan.open[self.plan.open.index(x) + 1:]
        if not any(y.action.get("type") == "attack" for y in after):
            return None
        want = belongings._name_words(what)
        if not want:
            return None
        s = self.session
        fates = getattr(getattr(s, "quest_uses", None), "fates", None) or {}
        if not isinstance(fates, Mapping) or not fates:
            return None
        open_forms = {form for form, *_ in quest_spots.open_stages(s)}
        active = [
            f
            for f in fates.values()
            if getattr(f, "quest", None) in open_forms and archery._holds(s, getattr(f, "form", ""))
        ]
        if not active:
            return None
        if any(want <= belongings._name_words(str(getattr(f, "name", ""))) for f in active):
            return "attack equips it for the shot or blow by itself"
        if any(getattr(f, "arrow", False) for f in active):
            gear = getattr(s, "apparel", None)
            weapons = getattr(gear, "weapons", None)
            if isinstance(weapons, Mapping):
                for row in (s.cur.get("possessions") or {}).get("items") or ():
                    if not isinstance(row, Mapping) or (row.get("count") or 0) <= 0:
                        continue
                    bow = weapons.get(str(row.get("id")))
                    if (
                        bow is not None
                        and getattr(bow, "skill", None) == "Marksman"
                        and want <= belongings._name_words(str(getattr(bow, "name", "")))
                    ):
                        return "attack equips the bow and arrow for the shot by itself"
        return None

    def _in_vain(self, x: Step, seen: dict[str, Any]) -> str | None:
        """Why this step would come to nothing now."""
        kind = x.action["type"]
        if x.needs and belongings.lacks(self.session, x.needs):
            # "Once the stone is secured, deliver it to Martin": rt_life_23 had not got into the room with the
            # stone, and rode to him without it (AI-657).
            return f"she does not carry it yet: {x.needs}"
        if kind == "buy" and (why := housing_cues.premature_furnishing_reason(
                self.session, x.action.get("item"))):
            return why
        if kind == "buy" and (why := housing_cues.unneeded_furnishing_reason(
                self.session, x.action.get("item"))):
            return why
        if kind == "buy" and (spell := market.only_a_spell(self.session, x.action.get("item"))) and (
                market.knows(self.session, spell)):
            return "she knows this spell"
        if kind == "ask" and (
            why := housing_cues.redundant_house_topic_reason(self.session, x.action.get("topic"))
        ):
            return why
        if kind in GOES | PERSONAL and (done := self._done_with(x)):
            return f'{done[0]} has given all that "{done[1]}" wants of them'  # (AI-734)
        if str(x.action.get("query")).casefold() in onward.BEDS and FOR_A_LEVEL.search(x.why) and (
                seen.get("hp") or 0) >= (seen.get("max_hp") or math.inf) and leveling.plan(
                leveling.current(self.session)).get("state") == "building":
            return "no level is waiting: she has slept"  # the plan was written before she did (AI-566)
        if kind == "attack" and x.action.get("query") and (
                ref := self._meant(x, seen)[0].get("ref")) and not self._may_strike(ref, seen):
            return "they mean her no harm, and it does not suit her to attack them, or somebody looks on"
        if kind == "wait_hour" and self._just_past(x.action.get("until")):
            return "it is that time already"
        if why := quest_guide.too_soon(self.session, x.action, self.focus.quest if self.focus else None):
            return why
        if kind == "sell" and not market.unused(self.session):
            return "nothing left to sell"
        if kind == "brew" and not chores.recipes(self.session, x.action.get("query")):
            return "no batch: too few of two ingredients that go together"
        if kind == "heal" and (hp := seen.get("hp")) and hp >= (seen.get("max_hp") or math.inf):
            return "her health is full"
        if kind == "heal" and care.no_heal_now(self.session) == "silenced":
            return care.MUTE
        if kind == "drink":
            query = str(x.action.get("query"))
            if not potions.find(self.session.cur, getattr(self.session, "magic", None), query):
                return f"she carries no potion for \"{query}\""
        if kind == "drop":
            what = str(x.action.get("item") or "")
            if not what or belongings.lacks(self.session, what):
                return f"she does not carry it: {what}" if what else "it does not say what"
        if kind == "cast":
            item = str(x.action.get("item") or "")
            if not quest_uses.castable(self.session, item):
                want = " ".join(item.casefold().split())
                if (
                    want
                    and (self.session.cur.get("body") or {}).get("swimming") == 1
                    and any(
                        want == " ".join(it.name.casefold().split())
                        for _, it in struck.spells(self.session, locks.OPENS, ashore=True)
                    )
                ):
                    return (
                        "nobody casts at a distance while swimming, "
                        "and from dry ground it bursts on the water"
                    )
                return (
                    "no open quest gave her a spell of that name to cast, "
                    "she knows no self-spell or power of that name, "
                    "she carries no scroll of that name for herself, "
                    "and it opens no lock before her"
                )
        if kind == "wear":
            what = str(x.action.get("item") or "")
            if by_attack := self._handled_by_fated_attack(x, what):
                return by_attack
            if not (got := shed.to_wear(self.session, what)):
                return f"she carries nothing to wear that is called {what}"
            if got[1]:
                return f"she has it on: {got[0]}"
        if kind == "repair":
            return self._sound()
        if kind == "stash" and not stash.next_step(self.session, self.session.cur, seen):
            return (
                "nothing of hers would go in: what she never uses is for a merchant"
                if stash.own(self.session)
                else housing_cues.unfurnished_stash_reason(self.session)
                or "she has no storage of her own"
            )  # (AI-593)
        if kind == "loot" and not x.action.get("ref") and loot.finished(self.session):
            return "she has searched this building, and it has nothing more for her"  # (AI-572)
        if kind == "go_to" and levers.needless(self.session, x.action.get("ref")):
            # rt_life_01 had walked through the gate when the plan sent her back to its button, and that
            # shut it again (AI-571).
            return "what it opens stands open, and using it again would shut that"
        if kind == "go_to" and turning.left(self.session, x.action.get("ref")) == 0:
            return "its statue faces the right way, and one more pull would turn it away"
        if kind == "go_to" and (seal := told.shut(self.session).get(x.action.get("ref"))):
            return f"it is shut off {seal}"  # (AI-697)
        if kind == "go_to" and (refused := M.refused_door_text(self.session, x.action.get("ref"))):
            return f'that door refused to open ("{refused}"): finish what it asks for first'
        if kind == "go_to" and levers.shut_passage(self.session, x.action.get("ref")):
            return "it is locked, and she can neither pick it nor has the key: take another way"  # (AI-799)
        if kind == "fast_travel" and (why := levers.locked_in(self.session)):
            return why  # the map works outdoors only
        if kind == "go_to" and x.action.get("ref") in levers.doors_off(self.session):
            return "a shut gate bars the way to it, and no switch for that gate is known"  # (AI-573)
        if kind in GOES and str(x.action.get("query")).casefold() == just_found(seen):
            if gate := onward.shut_in(seen["survey"], x.action["query"]):
                return f"it is shut off {gate}" + (
                    ": look for another way out of here" if gate.startswith("by the ") else ""
                )  # (AI-584, 697)
            if (rows := M.found(seen)) and (
                d_ref := (
                    (rows[0].get("getting_there") or {}).get("ref")
                    or rows[0].get("via_ref")
                    or (rows[0].get("ref") if rows[0].get("type") == "DOOR" else None)
                )
            ) and (refused := M.refused_door_text(self.session, d_ref)):
                return f'the way out refused to open ("{refused}"): finish what it asks for first'
        if kind in GOES and str(x.action.get("query")).casefold() == just_found(seen) and (
                title := vision.only_a_title(seen["survey"], x.action["query"])):
            return (f'nothing of that name is known, only a book or letter: "{title}". To go for that one, '
                    "give its full title")  # (AI-812)
        if kind in GOES | PERSONAL and self._kept_from and self._foes() and self._kept_from == str(
                self.session.name_of(ref, None) if (ref := x.action.get("ref")) else x.action.get("query")
                ).casefold():
            return "no talk with an enemy this near: fight it or lose it first"  # (AI-810)
        if kind in GOES and (why := next((
                why for title in quest_log.current(self.session)
                if title.casefold() == str(x.action.get("query")).casefold()
                and (why := self._effective_silent(title))), None)):
            return why
        if kind in GOES:
            name = x.action.get("query")
            rows = M.found(seen) if str(name).casefold() == just_found(seen) else [{"name": name}]
            if rows and (why := revisits.in_vain(self.session, rows[0], name)):
                return why
        if kind in GOES and (shut := quest_things.locked_away(self.session, str(x.action.get("query")))):
            return shut  # (AI-589)
        if x.action.get("past_enemies") and kind == "travel" and heels.chaser(self.session):
            return "one of them keeps up with her and would kill her on the way: fight it first"  # (AI-801)
        if x.action.get("past_enemies") and kind in GOES and heels.hemmed_in(self.session):
            return "they hold her where she is: fight, drink, or take a door beside her"  # (AI-819)
        if kind in ("go_to", "travel") and self._no_way(M.same(x.action)):
            return "she got stuck on the way there twice, and nothing has changed since: look for another way"
        if kind == "ask" and not x.action.get("topic") and (
                whom := self._heard_out(self._meant(x, seen)[0].get("ref")) or self._heard_from(
                    x.action.get("query"))):
            return f"{whom} has told all they had, just now"
        if kind in GOES and (whom := self._heard_of(x)):
            return f"{whom} has told all they had, just now"
        return None

    def _step_after(self, x: Step) -> str | None:
        steps = self.plan.steps if self.plan else []
        return next((steps[n + 1].action["type"] for n, y in enumerate(steps[:-1]) if y is x), None)

    def _dead(self, x: Step) -> str | None:
        """The dead one with whom this step wants to talk or trade. Their body may still be worth a visit."""
        whom, kind = str(x.action.get("query") or ""), x.action["type"]
        with_them = kind in PERSONAL or kind in GOES and self._step_after(x) in PERSONAL | COUNTER.keys()
        return whom if whom and with_them and whereabouts.all_dead(self.session, whom) else None

    def _heard_of(self, x: Step) -> str | None:
        """The one a step goes to only for a talk that she has just had. rt_shara_16 asked the Count of
        Cheydinhal while the next plan was being written, and that plan sent her to ask again (AI-602)."""
        after = self._step_after(x)
        if after != "ask" and (after in COUNTER or after in PERSONAL or not re.search(r"\bask|\btalk|\bspeak",
                                                                                    x.why.casefold())):
            return None
        return self._heard_from(x.action.get("query"))

    def _heard_from(self, whom: Any) -> str | None:
        """The full name of the one she asks for by this one, when they have told all they had."""
        words = set(str(whom or "").casefold().split())
        return next((name for ref in self._told if (name := self._heard_out(ref)) and words and words <= set(
            name.casefold().split())), None)

    def _sound(self) -> str | None:
        """Why there is nothing for "repair" to do here. None: there is, or nobody knows."""
        s = self.session
        worst = field_repair.worst(s)
        if worst is None or chores.better_carried(s):
            return None
        if belongings.item_count(s.cur.get("possessions") or {}, 0xC) != 0 and (
                worst < field_repair.worn_down(s) or chores.blade_to_mend(s)):
            return None
        return SMITH_ONLY if preparation.mending(s)[0] else "nothing she wears needs it, or she has no hammer"

    def _clock(self) -> tuple[float, float] | None:
        """The hour of the day, and the hours of the whole game (0 where nobody counts them)."""
        hour, kept = self.session.cur.get("game_hour"), getattr(self.session, "_stash", None)
        total = kept.get("hours") if isinstance(kept, dict) else None
        return (hour, float(total or 0.0)) if isinstance(hour, (int, float)) else None

    def _heard_out(self, ref: str | None) -> str | None:
        """The name of the one she is to ask, when they have told all they had and nothing has happened since.
        rt_shara_07 asked Thaurron, and the plan that was being written meanwhile sent her back (AI-551)."""
        news, then = self._told.get(ref or "") or (None, None)
        now = self._clock()
        if then is None or now is None or news != self._news():
            return None
        # The hours of the whole game, where they are counted: Sinderion was asked again the next day for the
        # elixir he had promised, 25 hours later, and that was "just now" by the hour of the day (AI-885).
        (hour, total), (hour0, total0) = now, then if isinstance(then, tuple) else (then, None)
        if (total - total0 if total and total0 else (hour - hour0) % 24) >= SAME_TALK:
            return None
        return self.session.name_of(ref, None) or "that person"

    def _is_a_quest(self, title: str) -> bool:
        """Whether this is a quest that goes on at a known spot. "Miscarcand" is the ruin, and it is the quest
        for the stone three halls further down: at the entrance she was "already there" (AI-955)."""
        s, name = self.session, title.casefold().strip()
        return any(name == known.casefold() for _, known, _ in quest_spots.open_stages(s)) and bool(
            quest_spots.rows(s, title) or quest_uses.rows(s, title) or quest_things.rows(s, title))

    def _is_there(self, seen: dict[str, Any], place: str) -> bool:
        resolved = housing_cues.meant_place(self.session, place)
        if resolved and resolved.casefold() != str(place or "").strip().casefold():
            cur_cell = commitment.norm_cell((self.session.cur or {}).get("cell_id"))
            for home in housing_cues.evaluate(self.session):
                names = (
                    str(home.get("name") or "").casefold(),
                    str(home.get("entrance_query") or "").casefold(),
                )
                if resolved.casefold() in names and cur_cell in {
                    commitment.norm_cell(c) for c in home.get("cells") or ()
                }:
                    return True
            place = resolved
        # rt_shara_16 stood at the door of the guild in Leyawiin, and a plan from before the journey had her
        # take the map to Leyawiin: back to the town gate, 45 seconds of walking (AI-608).
        if place.casefold().strip() in onward.TOWNS and onward._is_in(self.session, place):
            return True
        if not place or self._is_a_quest(place):
            return False
        if not seen.get("interior"):
            return onward.is_here(self.session, place, self.session.cur, seen)
        hall = getattr(getattr(self.session, "world", None), "in_town", lambda name: None)(place)
        return place.casefold() == str(seen.get("place")).casefold() or bool(hall) and P.parse_hex_id(
            hall[1]) == P.parse_hex_id(self.session.cur.get("cell_id"))

    def _just_past(self, until: Any) -> bool:
        """rt_shara_06 was to watch somebody from six in the morning. The plan was written at three, she came
        to it at nine, and she waited 21 hours (AI-543). An hour that was over before the plan was written
        means the next one: at ten to two batch1_neutral_143 was to wait for eleven at night (AI-952)."""
        now, then = self._clock(), self.plan.clock if self.plan else None
        if now is None or not isinstance(until, (int, float)):
            return False
        ago = (now[0] - until) % 24
        since = JUST_PAST if then is None else max(now[1] - then[1], (now[0] - then[0]) % 24)
        return ago < 1 or ago < JUST_PAST and ago <= since

    def _foes(self) -> bool:
        return bool(skills._hostiles(self.session.cur, NEW_FOE))

    def _live_foe_refs(self, seen: Mapping[str, Any] | None = None) -> frozenset[str]:
        obs = getattr(self.session, "cur", None) or {}
        refs: set[str] = set()
        for row in (*P.nearby_raw(obs), *((seen or {}).get("nearby") or ())):
            if isinstance(row, Mapping) and row.get("hostile") and not row.get("dead"):
                if norm := commitment.norm_cell(row.get("ref")):
                    refs.add(norm)
        return frozenset(refs)

    def _getaway_spent(self, seen: Mapping[str, Any]) -> bool:
        state = getattr(self, "_no_getaway", None)
        if state is None:
            return False
        bad_cell, bad_foes = state
        obs = getattr(self.session, "cur", None) or {}
        here = commitment.norm_cell(obs.get("cell_id"))
        world = getattr(self.session, "world", None)
        same_sp = getattr(world, "same_space", None)
        same_place = here == bad_cell or bool(
            P.is_interior(obs) is False
            and callable(same_sp)
            and bad_cell
            and here
            and same_sp(bad_cell, here)
        )
        now_foes = self._live_foe_refs(seen)
        if not now_foes or not same_place or not (bad_foes <= now_foes):
            self._no_getaway = None
            return False
        return True

    def _in_current_space(self, cell_id: Any, seen: Mapping[str, Any] | None = None) -> bool:
        target = commitment.norm_cell(cell_id)
        obs = getattr(self.session, "cur", None) or {}
        here = commitment.norm_cell(obs.get("cell_id") or (seen or {}).get("cell"))
        if not target or not here:
            return False
        if target == here:
            return True
        world = getattr(self.session, "world", None)
        same_sp = getattr(world, "same_space", None)
        return bool(callable(same_sp) and same_sp(here, target))

    def _door_states(self, seen: Mapping[str, Any] | None = None) -> dict[str, tuple[bool, bool]]:
        obs = getattr(self.session, "cur", None) or {}
        grouped: dict[str, list[Mapping[str, Any]]] = {}
        for row in (
            *P.nearby_raw(obs),
            obs.get("target"),
            *((seen or {}).get("nearby") or ()),
            (seen or {}).get("target"),
        ):
            if not isinstance(row, Mapping):
                continue
            rtype = row.get("type") or P.FORM_TYPES.get(row.get("form_type") or row.get("ft"))
            if rtype not in ("DOOR", "ACTI"):
                continue
            if ref := commitment.norm_cell(row.get("ref")):
                grouped.setdefault(ref, []).append(row)
        out: dict[str, tuple[bool, bool]] = {}
        for ref, rows in grouped.items():
            is_locked = any(bool(r.get("locked")) for r in rows if "locked" in r)
            is_open = any(
                r.get("open_state") in (1, 2)
                or str(r.get("door_state") or "").casefold() in ("open", "opening")
                or bool(r.get("stands_open"))
                for r in rows
            )
            out[ref] = (is_locked, is_open)
        return out

    def _dead_actor_refs(self, seen: Mapping[str, Any] | None = None) -> frozenset[str]:
        obs = getattr(self.session, "cur", None) or {}
        refs: set[str] = set()
        for row in (*P.nearby_raw(obs), *((seen or {}).get("nearby") or ())):
            if isinstance(row, Mapping) and row.get("dead"):
                if ref := commitment.norm_cell(row.get("ref")):
                    refs.add(ref)
        return frozenset(refs)

    def _seen_dead_count(self) -> int:
        return len(world_memory(self.session).seen_dead)

    def _sync_locked_in(self, seen: Mapping[str, Any] | None = None) -> bool:
        obs = getattr(self.session, "cur", None) or {}
        if obs.get("interior") is False or (seen or {}).get("interior") is False:
            self._locked_in = None
            return False
        last = (seen or {}).get("last")
        act = outcome = hint = ""
        detail: Mapping[str, Any] = {}
        sig: tuple[Any, ...] | None = None
        if isinstance(last, Mapping) and last:
            raw_res = last.get("result")
            if isinstance(raw_res, ActionResult):
                outcome = str(_label(raw_res) or "").casefold()
                detail = raw_res.detail if isinstance(raw_res.detail, Mapping) else {}
            elif isinstance(raw_res, Mapping):
                outcome = str(raw_res.get("outcome") or "").casefold()
                detail = raw_res
            hint = str(detail.get("hint") or "")
            act = str(last.get("action") or "")
            sig = (
                getattr(self.session, "turn_index", None),
                len(getattr(self.session, "turns", None) or ()),
                act,
                outcome,
                hint,
            )
        is_new_last = sig is not None and sig != getattr(self, "_locked_in_last_sig", None)
        if is_new_last:
            self._locked_in_last_sig = sig
        here = commitment.norm_cell(obs.get("cell_id") or (seen or {}).get("cell"))
        cur_doors_off = frozenset(
            commitment.norm_cell(r) or str(r) for r in (levers.doors_off(self.session) or ())
        )
        doors = self._door_states(seen)
        dead_refs = self._dead_actor_refs(seen)
        seen_dead_n = self._seen_dead_count()
        snap = getattr(self, "_locked_in", None)
        if snap is not None:
            cell_changed = (bool(snap.cell) and bool(here) and here != snap.cell) or (
                is_new_last and outcome == "cell_changed"
            )
            owner_cleared = snap.owner_active and not levers.locked_in(self.session)
            doors_off_shrank = bool(snap.doors_off) and not (snap.doors_off <= cur_doors_off)
            door_opened = (
                (is_new_last and (outcome in ("opened", "unlocked") or detail.get("opened") is True))
                or any(ref in snap.locked_refs and not is_locked for ref, (is_locked, _) in doors.items())
                or any(is_open and ref not in snap.open_refs for ref, (_, is_open) in doors.items())
            )
            foe_died = (
                (is_new_last and outcome in ("killed", "other_killed"))
                or bool(dead_refs - snap.dead_refs)
                or seen_dead_n > snap.seen_dead_n
            )
            if cell_changed or owner_cleared or doors_off_shrank or door_opened or foe_died:
                self._locked_in = None
                snap = None
            else:
                new_locked = frozenset(ref for ref, (is_locked, _) in doors.items() if is_locked)
                if new_locked - snap.locked_refs:
                    self._locked_in = replace(snap, locked_refs=snap.locked_refs | new_locked)
        if (
            getattr(self, "_locked_in", None) is None
            and is_new_last
            and outcome == "no_route"
            and hint.casefold().startswith(_LOCKED_IN_PREFIX)
        ):
            locked_refs = frozenset(ref for ref, (is_locked, _) in doors.items() if is_locked)
            open_refs = frozenset(ref for ref, (_, is_open) in doors.items() if is_open)
            self._locked_in = _LockedIn(
                cell=here,
                owner_active=bool(levers.locked_in(self.session)),
                doors_off=cur_doors_off,
                locked_refs=locked_refs,
                open_refs=open_refs,
                dead_refs=dead_refs,
                seen_dead_n=seen_dead_n,
            )
        return getattr(self, "_locked_in", None) is not None

    def _stash_is_here(self, seen: Mapping[str, Any]) -> bool:
        s = self.session
        step = stash.next_step(s, s.cur, dict(seen)) or {}
        if step.get("type") in ("stash", "go_to"):
            return True
        return any(
            isinstance(row, Mapping) and self._in_current_space(row.get("cell"), seen)
            for row in stash.own(s).values()
        )

    def _situation_option_is_here(self, opt: Mapping[str, Any], seen: dict[str, Any]) -> bool:
        act = opt.get("action")
        if not isinstance(act, Mapping):
            return True
        atype = str(act.get("type") or "")
        q = str(act.get("query") or "").strip()
        if atype not in ("survey", "travel", "fast_travel", "consult") and not (atype == "gather" and q):
            return True
        if atype in ("fast_travel", "consult"):
            return False
        s = self.session
        base_id = str(opt.get("id") or "").removeprefix("prepare_")
        if base_id == "store":
            return self._stash_is_here(seen)
        if base_id == "sell":
            return bool(market.takers(s))
        if base_id in ("smith", "steel_shield", "buy_shield", "learn_heal"):
            return bool(q and self._near(seen, q))
        if base_id == "cure":
            if q.casefold() == "altar of the nine":
                return True
            if atype == "gather" and q:
                q_low = q.casefold()
                return any(
                    isinstance(r, Mapping) and q_low in str(r.get("name") or "").casefold()
                    for r in (*(seen.get("nearby") or ()), *P.nearby_raw(s.cur))
                )
            return False
        if base_id == "rest":
            if any(
                isinstance(r, Mapping) and "bed" in str(r.get("name") or "").casefold()
                for r in (*(seen.get("nearby") or ()), *P.nearby_raw(s.cur))
            ):
                return True
            return any(
                home.get("has_bed")
                and any(self._in_current_space(c, seen) for c in home.get("cells") or ())
                for home in housing_cues.evaluate(s)
            )
        return bool(q and (self._is_there(seen, q) or self._near(seen, q)))

    def _survey_row_is_here(self, row: Mapping[str, Any], seen: Mapping[str, Any]) -> bool:
        if row.get("can_approach") is False:
            return False
        if row.get("cell"):
            return self._in_current_space(row.get("cell"), seen)
        return True

    def _quest_leads_here(self, titles: list[str], seen: Mapping[str, Any] | None = None) -> list[str]:
        s = self.session
        key = (s.cur.get("cell_id"), self._news(), tuple(titles))
        cached = getattr(self, "_led_here", (None, frozenset()))
        if cached[0] != key:
            kept: set[str] = set()
            for title in titles:
                rows = (
                    *quest_spots.rows(s, title),
                    *quest_uses.rows(s, title),
                    *hearsay.rows(s, title),
                    *quest_spots.rows(s, title, quest_spots.aiming),
                    *quest_things.rows(s, title),
                )
                if any(
                    isinstance(row, Mapping)
                    and not row.get("no_way")
                    and self._in_current_space(row.get("cell"), seen)
                    for row in rows
                ):
                    kept.add(title)
            cached = (key, frozenset(kept))
            self._led_here = cached
        return [title for title in titles if title in cached[1]]

    @staticmethod
    def _what(move: M.Move, seen: dict[str, Any]) -> str:
        """The same move again. A menu row by its words, because the numbers change. And `activate` by what is
        before her: three ladders of the Emma May used it up, and the way off the ship, with Gable behind
        batch1_knight_010 and the door before it, was not on the list any more (AI-780)."""
        menu = seen.get("menu") or {}
        if menu and "option" in move.action:
            row = next((r for r in menu.get("options") or () if r.get("i") == move.action["option"]), {})
            title = menu.get("text")
            title = title[0] if isinstance(title, list) and title else title
            return f"{move.action['type']}:{menu.get('kind')}:{title}:{row.get('label')}"
        if move.action["type"] == "activate" and (at := (seen.get("target") or {}).get("ref")):
            return M.same({**move.action, "ref": at})
        return move.same

    def _hear(self, mobs: dict[str, Any]) -> None:
        self._sync_locked_in(mobs)
        last = mobs.get("last") or {}
        native = last.get("result")
        if isinstance(native, ActionResult):
            last = {**last, "result": native.detail}
        sat = last.get("action") == "sit" and bool((last.get("result") or {}).get("speaker"))
        if sat:  # and spoke with them from her seat (see `seats._talk`)
            last = {**last, "action": "ask"}
        if last.get("action") == "ask":
            end = last.get("result") or {}
            self._kept_from = str(end.get("whom") or "").casefold() if (
                end.get("outcome") == "hostile_near") else ""
            ref = ((last.get("result") or {}).get("speaker") or {}).get("ref")
            self._talk = (ref, self._news()) if ref and last["result"].get("outcome") == "choice" else None
        elif self._talk and not mobs.get("menu"):
            # She answered, and the talk is over. rt_shara_16 had promised Mazoga to fetch Weebam-Na, and the
            # plan still wanted her to talk to Mazoga, so she went off to another quest (AI-613).
            (ref, news), self._talk = self._talk, None
            if last.get("clicked_label") == "Goodbye" or news != self._news():
                self._told[ref] = self._news(), self._clock()
        # `onward` may wait a little afterwards. That is not how her move ended.
        if self._doing is not None and (last.get("action") != "wait" or self._doing[1] == "wait"):
            result = last.get("result") or {}
            self._place = str(result.get("place") or "") if last.get("action") == "travel" else ""
            kind = last.get("action") or self._doing[1]
            if isinstance(native, ActionResult):
                receipt = native
                if self._origin and not receipt.effect and receipt.effect.moved is None:
                    receipt = replace(native, effect=StateDelta.between(self._origin, self.session.cur))
            else:
                word = "seated" if sat else ended(kind, result)
                receipt = ActionResult.from_legacy(kind, dict(result, outcome=word),
                                                   self._origin, self.session.cur)
                if isinstance(result.get("goal_met"), bool):
                    receipt = replace(receipt, goal_met=result["goal_met"])
                # A search can be exhausted while the quest item is still missing.
                if kind == "loot" and word == "found_nothing" and self._doing[1] in GOES:
                    receipt = replace(receipt, goal_met=False)
            self._ends.append(receipt)
            if last.get("action") == "loot" and not result.get("took") and (why := result.get("hint")):
                self._words = str(why)[:SAID]
            if (
                last.get("action") == "attack"
                and result.get("outcome")
                in ("other_killed", "no_hit", "refused", "no_shot", "not_put_on", "hit", "missed")
                and (why := result.get("hint"))
            ):
                self._words = str(why)[:SAID]
            if (
                last.get("action") == "cast"
                and result.get("outcome") != "cast"
                and (why := result.get("hint"))
            ):
                self._words = str(why)[:SAID]
            if last.get("action") == "retreat":
                if (
                    result.get("outcome") in ("escaped", "danger", "blocked")
                    and (why := result.get("hint"))
                ):
                    self._words = str(why)[:SAID]
                if M.retreat_pointless({"last": last}):
                    foes = self._live_foe_refs(mobs)
                    self._no_getaway = (
                        (commitment.norm_cell(self.session.cur.get("cell_id")), foes) if foes else None
                    )
                elif result.get("outcome") == "escaped":
                    self._no_getaway = None
            if last.get("action") == "go_to" and (why := result.get("height")):
                self._words = str(why)[:SAID]
            if last.get("action") == "ask" and isinstance(said_so := result.get("greeting"), list):
                self._words = " ".join(map(str, said_so))[:SAID]
            if (
                last.get("action") == "ask"
                and result.get("outcome") in ("done", "greeting_only", "choice")
                and (ref := (result.get("speaker") or {}).get("ref"))
            ):
                self._spoke = ref  # only a greeting or a question: she reached and spoke to them (AI-1117)
                if result.get("outcome") != "choice":
                    if self._before and self._before[1] - self._news()[1]:
                        # A quest ended with it. As long as that ran, Kud-Ei spoke of nothing else, and
                        # rt_shara_21 left without the amulet for the other one (AI-630).
                        self._told.pop(ref, None)
                    else:
                        self._told[ref] = self._news(), self._clock()
            if result.get("better_than_yours"):
                self._wish = OFFER
            self._on_the_way(result)

    def _on_the_way(self, result: dict[str, Any]) -> None:
        """One action does more than its name says: a talk with a smith mends, sells and buys. The steps for
        that are done then."""
        did = {"repair": result.get("repairs"), "sell": result.get("sold")}
        bought, looked = result.get("bought"), result.get("errand") or {}
        for x in self.plan.open if self.plan else ():
            kind = x.action["type"]
            how = looked.get(errands.the_name(self.session, x.action.get("item"))) if kind == "buy" else None
            if how and not how.startswith("bought"):
                self._fails(x, how)
                continue
            if how or did.get(kind) or kind == "buy" and isinstance(bought, dict) and (
                    x.action.get("item") in bought):
                x.state = "done"
                self.since_plan.append(f"{said(x.action)} -> done in the talk")

    def _is_aside_step(self, step: Step | None, seen: dict[str, Any] | None = None) -> bool:
        """Whether `step` is an optional side job inside an active expedition that skips cleanly."""
        if step is None or getattr(self, "expedition", None) is None:
            return False
        kind = step.action.get("type")
        if kind not in commitment.ASIDE_STEPS:
            return False
        obs = self.session.cur or {}
        if (seen or {}).get("over_encumbered") or obs.get("over_encumbered"):
            return False
        if (seen or {}).get("disarmed") or (obs.get("body") or {}).get("disarmed"):
            return False
        if kind == "loot" and (ref := step.action.get("ref")):
            norm_ref = commitment.norm_cell(ref)
            for row in (*(seen or {}).get("nearby", ()), *P.nearby_raw(obs)):
                if isinstance(row, dict) and commitment.norm_cell(row.get("ref")) == norm_ref:
                    if row.get("quest_item") or row.get("take_it"):
                        return False
        if self.plan is not None and step in self.plan.steps:
            idx = self.plan.steps.index(step)
            later_needs = [
                x.needs.casefold() for x in self.plan.steps[idx + 1:] if x.state == "open" and x.needs
            ]
            if later_needs:
                if kind == "buy" and (item := str(step.action.get("item") or "").strip().casefold()):
                    if any(item in n or n in item for n in later_needs):
                        return False
                elif kind in ("loot", "gather", "brew", "buy"):
                    return False
        return True

    def _fails(self, step: Step, why: str) -> None:
        if self._is_aside_step(step):
            step.state = "done"
            self.since_plan.append(f"{said(step.action)} -> skipped aside ({why})")
            return
        step.state = "failed"
        self.since_plan.append(f"{said(step.action)} -> {why}")
        self._wish = f"{FAILED}{said(step.action)} ({why})"

    def _stage(self) -> str:
        obs = self.session.cur
        stages = sorted((str(q.get("id")), q.get("stage"), q.get("completed"))
                        for q in obs.get("active_quests") or ())
        return hashlib.sha256(json.dumps((stages, self._journal()), default=str).encode()).hexdigest()[:16]

    def _move_key(self, move: M.Move, seen: dict, stage: str) -> tuple[str, str, str]:
        action = move.action
        kind = action["type"]
        target = next((action[k] for k in ("ref", "query", "item", "marker", "dir") if k in action), None)
        if kind == "activate":
            target = (seen.get("target") or {}).get("ref") or target
        if kind == "travel" and "option" in action:
            match = next((r for r in seen.get("survey") or () if r.get("i") == action["option"]), {})
            target = match.get("ref") or match.get("name") or seen.get("survey_query")
        target = self._what(move, seen) if target is None else str(target)
        return kind, target.casefold(), stage

    def _observe_result(
        self, what: str, kind: str, result: ActionResult, turn: int, *, aside: bool = False
    ) -> ActionResult:
        s, obs = self.session, self.session.cur
        key, self._key = self._key, None
        self._origin = None
        if key is None:
            try:
                action = json.loads(what)
            except ValueError:
                action = None
            key = (self._move_key(M.Move("", "", action, ""), {}, self._stage())
                   if isinstance(action, dict) and "type" in action else (kind, what, self._stage()))
        delta = result.effect
        walking = kind in ("move", "walk", "go_to", "travel", "fast_travel")
        progress = bool(delta.quest or delta.cell or delta.items or delta.gold or delta.menu or
                        (walking and (delta.moved or 0) >= 8))
        if (walking and not self._spoke and not progress and result.goal_met is None
                and result.status is ActionStatus.DONE
                and delta.moved is not None and _label(result) in ("done", "completed")):
            result = replace(result, goal_met=False, cause=ActionCause.UNCONFIRMED)
        old = self._strikes.get(key)
        if key[2] != self._stage() or result.status is ActionStatus.INTERRUPTED:
            return result
        # The arbiter owns strike thresholds. Retain only the local frame and route context here.
        local = old and old.local(obs)
        failures = tuple(f for f in self.brain.failures if local or (f.action, f.target) != key[:2])
        active = PlanStep(kind, "nav" if walking else "RtPilot", key[1],
                          approach=old.approach if local else None)
        decision = Arbiter.next(BrainState(active=active, failures=failures), WorldSnapshot.from_obs(obs),
                                obs={}, result=result, spatial_bucket=obs.get("cell_id"),
                                progressed=progress or not _failed(result))
        self.brain = replace(self.brain, failures=decision.state.failures)
        if result.goal_met or progress or (
                not _failed(result) and result.status is not ActionStatus.INTERRUPTED):
            if old:
                self._strikes.pop(key)
                self.lately = deque(((name, r) for name, r in self.lately if name != old.what
                                     or not _failed(_receipt("", r))), maxlen=LATELY)
                self.quarantine.success(*key)
                if old.count >= TRIES:
                    self._publish()
            return result
        if old and not old.local(obs):
            self.quarantine.success(*key)
            if old.count >= TRIES:
                self._publish()
            old = None
        images = getattr(s.opt, "driver_images", False)
        path = s._latest_frame() if images else None
        count = decision.state.failures[-1].strikes
        strike = Strike(what, _route_failure(result), count, obs.get("cell_id"),
                        tuple(obs.get("pos") or ()),
                        path, old.approach if old else None)
        self._strikes.pop(key, None)
        self._strikes[key] = strike
        if len(self._strikes) > 32:
            self._strikes.pop(next(iter(self._strikes)))
        if decision.request_plan and not aside:
            self._wish = self._wish or decision.failure_summary
        if aside or not decision.request_vision or self.quarantine.remaining(*key):
            return result
        self.quarantine.fail(*key, reason=_label(result))
        self._publish()
        local_walk = kind in ("move", "walk", "go_to", "travel")
        if (
            not local_walk
            or result.status is ActionStatus.IMPOSSIBLE
            or not images
            or self._diagnosing
            or not hasattr(self.minds, "diagnose_visually")
        ):
            return result
        paths = tuple(dict.fromkeys(p for p in (old.path if old else None, path) if p))
        if not paths:
            return result
        failed = decision.failure
        summary = (f"{decision.failure_summary}. Last result {_label(result)}. "
                   "For a physical detour use action walk, owner nav and the intended target.")
        request = PlannerRequest(turn, WorldSnapshot.from_obs(obs), str(s.goal["goal_text"]),
                                 failure_summary=summary, blocked=failed)
        job = Diagnosis(key, strike, request, paths, Decision(None, cost_usd=None), self.planner.epoch)
        self._vision = job
        self._detour.clear()
        # Visual replans supersede text. The broker waits for the old callable to return.
        self.planning = self._pending_reply = None
        self.brain = replace(self.brain, refresh_pending=True)
        work = VisualJob(job, lambda: job.run(self.minds, s.dir), time.monotonic())
        work.done = self.planner.request(request.snapshot, goal=request.goal, context=work,
                                         blocked=failed, failure_summary=summary)
        self._diagnosing = work
        return result

    def _ops_db_path(self) -> Path | None:
        if env := os.environ.get("VIBQA_OPS_DB"):
            return Path(env)
        sess_dir = getattr(self.session, "dir", None)
        if isinstance(sess_dir, Path):
            cand = sess_dir.parents[1] / "db" / "ops.sqlite"
            if cand.is_file():
                return cand
        return None

    def _build_id(self) -> int | None:
        bid = (getattr(self.session, "build", None) or {}).get("id")
        return bid if isinstance(bid, int) else None

    def _publish(self) -> None:
        try:
            self.quarantine.publish(self.session.dir)
        except OSError:
            self.errors += 1
        sid = getattr(getattr(self.session, "dir", None), "name", "") or ""
        build_id = self._build_id()
        ops_db = self._ops_db_path()
        while True:
            try:
                anom = self.quarantine.anomalies.get_nowait()
            except Empty:
                break
            if anom.failures < 2 or ops_db is None:
                continue
            try:
                from vibqa.ops.store import OpsStore

                anom.submit(OpsStore(ops_db), session_id=sid, build_id=build_id)
            except Exception:
                pass

    def _record_churn_alert(self, alert: StuckLoopAlert, *, turn: int) -> None:
        s = self.session
        obs = s.cur
        self._log(
            "suspected_issues.jsonl",
            {**asdict(alert), "at": _now(), "source": "play.churn", "kind": "stuck_loop"},
        )
        self._wish = (
            f"stuck loop ({alert.dry_turns} decisions without progress: {alert.top_summary}): "
            "diagnose the obstacle and change the way without abandoning the quest"
        )
        if (
            getattr(s.opt, "driver_images", False)
            and not self._diagnosing
            and hasattr(self.minds, "diagnose_visually")
        ):
            latest = s._latest_frame() if hasattr(s, "_latest_frame") else None
            paths = tuple(dict.fromkeys(p for p in (alert.start_frame, latest) if p))
            if paths:
                key = ("stuck_loop", alert.top_target.casefold(), alert.quest_stage_hash)
                strike = Strike(
                    alert.top_summary,
                    False,
                    alert.fail_turns,
                    obs.get("cell_id"),
                    tuple(obs.get("pos") or ()),
                    latest,
                )
                self._strikes.pop(key, None)
                self._strikes[key] = strike
                if len(self._strikes) > 32:
                    self._strikes.pop(next(iter(self._strikes)))
                failed = Failure(
                    "stuck_loop",
                    alert.top_target,
                    obs.get("cell_id"),
                    max(2, alert.fail_turns),
                    ActionStatus.FAILED,
                    ActionCause.UNCONFIRMED,
                    None,
                )
                summary = (
                    f"{alert.summary}. "
                    "For a physical detour use action walk, owner nav and the intended target."
                )
                request = PlannerRequest(
                    turn,
                    WorldSnapshot.from_obs(obs),
                    str(s.goal["goal_text"]),
                    failure_summary=summary,
                    blocked=failed,
                )
                job = Diagnosis(
                    key, strike, request, paths, Decision(None, cost_usd=None), self.planner.epoch
                )
                self._vision = job
                self._detour.clear()
                self.planning = self._pending_reply = None
                self.brain = replace(self.brain, refresh_pending=True)
                work = VisualJob(job, lambda: job.run(self.minds, s.dir), time.monotonic())
                work.done = self.planner.request(
                    request.snapshot, goal=request.goal, context=work,
                    blocked=failed, failure_summary=summary,
                )
                self._diagnosing = work
        if ops_db := self._ops_db_path():
            try:
                from vibqa.ops.store import OpsStore

                sid = getattr(getattr(s, "dir", None), "name", "") or ""
                evidence = str(getattr(s, "dir", "") or "")
                inc = alert.submit(
                    OpsStore(ops_db),
                    session_id=sid,
                    build_id=self._build_id(),
                    evidence_path=evidence,
                )
                notify_play_incident(
                    ops_db,
                    dedupe_key=alert.dedupe_key,
                    session_id=sid,
                    incident_id=inc.get("id"),
                    kind="stuck_loop",
                    summary=alert.summary,
                    evidence_path=evidence,
                )
            except Exception:
                pass

    def _take_vision(self) -> None:
        pending = self._diagnosing
        if not pending:
            return
        self._poll_planner()
        reply = self._pending_reply
        if reply is None:
            return
        self._pending_reply = self._diagnosing = None
        self.brain = self.planner.apply_reply(self.brain, reply)
        if reply.error == "timeout":
            self._log("planner.jsonl", {"event": "timeout", "epoch": reply.epoch, "source": "vision"})
            return
        job, s = pending.diagnosis, self.session
        d = job.decision
        d.latency_s = time.monotonic() - pending.began
        d.error = d.error or reply.error
        valid = bool(job.steps and not d.error and self._current(job))
        if job.paths:
            s._account(d)
        s._append("driver_io.jsonl", {
            "turn": job.request.epoch, "call": 0, "at": _now(), "source": "vision",
            "driver": getattr(self.minds.planner or self.minds.decision, "provider", ""),
            "model_id": d.model_id, "prompt": d.prompt, "raw": d.raw, "diagnosis": d.reply,
            "screenshot": job.paths[-1] if job.paths else None, "screenshots": list(job.paths),
            "usage": d.usage, "cost_usd": d.cost_usd, "latency_s": round(d.latency_s, 3),
            "error": d.error, "valid": valid})
        job.request = replace(job.request, frames=())
        if valid:
            self._detour.extend(job.steps)
            self.since_plan.append(f"Visual diagnosis for {job.key[1]}: {d.reply}")

    def _hangs(self, obs: dict) -> bool:
        """Whether the game says that she falls while she stays where she is. A foe had pushed Urzara up into
        a rock: there was nothing to brace for, and each session waited until it counted as stalled."""
        fell, pos = (obs.get("body") or {}).get("fall_time") or 0.0, obs.get("pos")
        if fell != self._aloft[0]:
            last, last_pos, _ = self._aloft
            stuck = (
                fell > last > 0
                and pos is not None
                and last_pos is not None
                and math.dist(pos[:3], last_pos[:3]) < 50.0 * (fell - last)
            )
            self._aloft = fell, (tuple(pos[:3]) if pos is not None else None), stuck
        return self._aloft[2]

    def _current(self, job: Diagnosis) -> bool:
        return (job.epoch == self.planner.epoch and self._strikes.get(job.key) is job.strike
                and job.key[2] == self._stage()
                and job.strike.local(self.session.cur))

    def _may_detour(self, seen: dict) -> bool:
        """Whether she is free to walk a detour now: no menu, no enemy, no danger. While not, the detour
        waits, and the planner must not wait with it: Veyra stood for two minutes beside a gnarl that no blow
        could hurt, with a detour in hand, no move that was allowed, and nobody asked for a plan."""
        s, obs = self.session, self.session.cur
        return not (
            seen.get("menu") or obs.get("mode") != 1 or obs.get("top_menu") or self._foes()
            or seen.get("over_encumbered") or (seen.get("situation") or {}).get("hostiles")
            or breath.held(obs) or lava.inside(s, obs) or obs.get("in_lava") or traps.firing(s)
            or obs.get("long_fall")
            or ((obs.get("body") or {}).get("fall_time") or 0) > 0.5
            or (seen.get("hp") or 0) < WELL * (seen.get("max_hp") or 0))

    def _mover_ahead(self, seen: Mapping[str, Any]) -> bool:
        """Whether a moving lift, opening door, or living actor ahead could clear the path."""
        obs = getattr(self.session, "cur", None) or {}
        if self._lift_in_transit(obs):
            return True
        pos = obs.get("pos")
        has_pos = (
            isinstance(pos, list | tuple)
            and len(pos) >= 2
            and all(isinstance(v, int | float) for v in pos[:2])
        )
        yaw = P.yaw_deg_of(obs)
        if yaw is None:
            raw_yaw = seen.get("yaw_deg")
            yaw = float(raw_yaw) if isinstance(raw_yaw, int | float) else None
        rad = math.radians(yaw) if yaw is not None else None
        fx, fy = (math.sin(rad), math.cos(rad)) if rad is not None else (0.0, 0.0)
        target_ref = commitment.norm_cell((seen.get("target") or obs.get("target") or {}).get("ref"))
        for row in (
            seen.get("target"),
            *(seen.get("nearby") or ()),
            obs.get("target"),
            *P.nearby_raw(obs),
        ):
            if not isinstance(row, Mapping):
                continue
            dist = row.get("dist")
            d = float(dist) if isinstance(dist, int | float) else math.inf
            door_state = str(row.get("door_state") or "").casefold()
            if (door_state in ("opening", "closing") or row.get("open_state") in (2, 4)) and (
                d <= 350.0 or commitment.norm_cell(row.get("ref")) == target_ref
            ):
                return True
            rtype = row.get("type") or P.FORM_TYPES.get(row.get("form_type") or row.get("ft"))
            if rtype in ("NPC_", "CREA") and not row.get("dead"):
                if commitment.norm_cell(row.get("ref")) == target_ref and d <= 250.0:
                    return True
                if d <= 90.0:
                    return True
                rpos = row.get("pos")
                if (
                    d <= 250.0
                    and has_pos
                    and rad is not None
                    and isinstance(rpos, list | tuple)
                    and len(rpos) >= 2
                    and all(isinstance(v, int | float) for v in rpos[:2])
                ):
                    if (float(rpos[0]) - float(pos[0])) * fx + (
                        float(rpos[1]) - float(pos[1])
                    ) * fy >= 0.0:
                        return True
        return False

    def _visual_move(self, seen: dict, rows: list[M.Move], allowed: M.Allowed) -> M.Move | None:
        if not self._detour and not self._diagnosing:
            return None
        s, obs = self.session, self.session.cur
        if not self._current(self._vision) or not getattr(s.opt, "driver_images", False):
            self._detour.clear()
            return None
        if not self._may_detour(seen):
            return None
        if self._diagnosing:
            blocked = self._vision.request.blocked
            if (
                (blocked is None or blocked.status is not ActionStatus.IMPOSSIBLE)
                and self._mover_ahead(seen)
                and time.monotonic() - self._diagnosing.began < 2.0
            ):
                return M.Move("observe", "Watch for changes at the obstacle",
                              {"type": "wait", "ms": 400.0}, "idle")
            return None
        while self._detour:
            step = self._detour.popleft()
            if step.approach and step.action in ("move", "walk", "go_to", "travel", "flank", "reposition"):
                if step.approach == self._vision.strike.approach or not obs.get("pos"):
                    continue
                yaw = P.yaw_deg_of(obs)
                if yaw is None:
                    yaw = seen.get("yaw_deg") or 0
                move = M.detour(step.approach, step.avoid, obs["pos"], yaw, allowed)
                if move and not self.quarantine.remaining(*self._move_key(move, seen, self._stage())):
                    self._vision.strike.approach = step.approach
                    return move
            # Only already offered, validated local actions may follow a detour.
            for row in rows:
                if row.action["type"] != step.action or step.action not in ("go_to", "survey", "travel"):
                    continue
                key = self._move_key(row, seen, self._stage())
                if key != self._vision.key and step.target and key[1] == step.target.casefold():
                    return replace(row, source="vision")
        return None

    def _needs_final_go_to(
        self, step: Step, kind: str, end: str, seen: dict[str, Any] | None = None
    ) -> bool:
        if step.action["type"] != "go_to" or kind != "travel":
            return True
        if end != "arrived" or step.cut > 0 or not (ref := step.action.get("ref")):
            return False
        norm_ref = commitment.norm_cell(ref)
        rows = (
            *((seen or {}).get("nearby") or ()),
            *P.nearby_raw(self.session.cur),
            *(self.session.cur.get("nearby") or ()),
        )
        return any(
            isinstance(row, Mapping)
            and commitment.norm_cell(row.get("ref")) == norm_ref
            and (
                row.get("type") in ("DOOR", "ACTI")
                or P.FORM_TYPES.get(row.get("form_type") or row.get("ft")) in ("DOOR", "ACTI")
            )
            for row in rows
        )

    def _extract_wait_target(
        self, step: Step, seen: Mapping[str, Any] | None
    ) -> tuple[str | None, str | None, str | None]:
        obs = getattr(self.session, "cur", None) or {}
        tgt = (seen or {}).get("target") if isinstance((seen or {}).get("target"), Mapping) else {}
        door_ref = commitment.norm_cell((seen or {}).get("locked_door") or skills.locked_target(obs))
        if not door_ref and tgt.get("type") == "DOOR" and (tgt.get("lock_prompt") or tgt.get("lock_note")):
            door_ref = commitment.norm_cell(tgt.get("ref"))
        if not door_ref and step.action.get("type") == "go_to" and step.action.get("ref"):
            want_ref = commitment.norm_cell(step.action.get("ref"))
            for row in (*((seen or {}).get("nearby") or ()), *P.nearby_raw(obs)):
                if isinstance(row, Mapping) and commitment.norm_cell(row.get("ref")) == want_ref:
                    rtype = row.get("type") or P.FORM_TYPES.get(row.get("form_type") or row.get("ft"))
                    if rtype == "DOOR":
                        door_ref = want_ref
                        break
        if not door_ref:
            nearest_dist = math.inf
            for row in (seen or {}).get("nearby") or ():
                if (
                    isinstance(row, Mapping)
                    and row.get("type") == "DOOR"
                    and row.get("locked")
                ):
                    dist = row.get("dist")
                    d = float(dist) if isinstance(dist, int | float) else math.inf
                    if d <= 200.0 and d < nearest_dist:
                        nearest_dist = d
                        door_ref = commitment.norm_cell(row.get("ref"))

        act = step.action
        kind = act.get("type")
        person_name: str | None = None
        person_ref: str | None = None
        if act.get("ref") and (
            kind in ("ask", "follow", "protect")
            or any(
                isinstance(r, Mapping)
                and commitment.norm_cell(r.get("ref")) == commitment.norm_cell(act.get("ref"))
                and r.get("type") == "NPC_"
                for r in ((seen or {}).get("nearby") or ())
            )
        ):
            person_ref = commitment.norm_cell(act.get("ref")) or None
            if person_ref:
                raw_name = getattr(self.session, "name_of", lambda _r, _b: None)(person_ref, None)
                person_name = str(raw_name).strip() if raw_name else None
        elif q := str(act.get("query") or "").strip():
            q_low = q.casefold()
            if (
                kind in BY_NAME | PERSONAL
                or self._step_after(step) in PERSONAL | COUNTER.keys()
                or bool(re.search(r"\bask|\btalk|\bspeak", step.why.casefold()))
                or any(
                    isinstance(r, Mapping)
                    and r.get("type") == "NPC_"
                    and str(r.get("name") or "").strip().casefold() == q_low
                    for r in (*((seen or {}).get("survey") or ()), *((seen or {}).get("nearby") or ()))
                )
            ):
                person_name = q
        if not person_name and kind in BY_NAME and not act.get("ref") and self.plan:
            before = self.plan.steps[:next((n for n, y in enumerate(self.plan.steps) if y is step), 0)]
            prev_q = next(
                (
                    str(y.action.get("query") or "").strip()
                    for y in reversed(before)
                    if y.action.get("query") and y.action.get("type") in ("travel", "survey")
                ),
                "",
            )
            person_name = prev_q or None
        return (door_ref or None, person_name or None, person_ref or None)

    def _find_step_for_wait(self, seen: Mapping[str, Any] | None) -> Step | None:
        prep = {"wait_hour", "drop", "wear", "heal", "drink", "repair", "cast"}
        last_lock = getattr(self, "_last_lock_goal", None)
        last_lock_local = (
            last_lock
            if last_lock is not None
            and last_lock.stage == self._stage()
            and self._in_current_space(last_lock.cell, seen)
            else None
        )
        if self.plan and self.plan.open:
            rem = [st for st in self.plan.open if st.action.get("type") not in prep]
            if rem:
                first = rem[0]
                if first.action.get("type") == "survey" and (
                    q_low := str(first.action.get("query") or "").strip().casefold()
                ):
                    for nxt in rem[1:]:
                        if nxt.action.get("type") == "survey":
                            continue
                        nq = str(nxt.action.get("query") or "").strip().casefold()
                        nref = nxt.action.get("ref")
                        nname = (
                            str(getattr(self.session, "name_of", lambda _r, _b: None)(nref, None) or "")
                            .strip()
                            .casefold()
                            if nref
                            else ""
                        )
                        if nq == q_low or nname == q_low:
                            return nxt
                if (
                    last_lock_local is not None
                    and M._lock_wait_until(seen or {}) is not None
                    and self._extract_wait_target(first, seen) == (None, None, None)
                ):
                    return last_lock_local.step
                return first
        return last_lock_local.step if last_lock_local is not None else None

    def _wait_goal_ready(self, goal: _WaitGoal, seen: Mapping[str, Any] | None) -> str | None:
        obs = getattr(self.session, "cur", None) or {}
        if goal.stage != self._stage():
            self._waited_for = None
            self._resumed_wait_step = None
            return None
        here = commitment.norm_cell(obs.get("cell_id") or (seen or {}).get("cell"))
        if goal.cell and here and not self._in_current_space(goal.cell, seen):
            world = getattr(self.session, "world", None)
            crossed = bool(
                goal.door_ref
                and hasattr(world, "doors_between")
                and any(
                    commitment.norm_cell(r) == goal.door_ref
                    for r in world.doors_between(goal.cell, here)
                )
            )
            if crossed and not (
                goal.step.action.get("type") == "go_to"
                and commitment.norm_cell(goal.step.action.get("ref")) == goal.door_ref
            ):
                return "door_crossed"
            self._waited_for = None
            self._resumed_wait_step = None
            return None
        if goal.step.action.get("type") == "ask" and not goal.step.action.get("topic") and (
            (goal.person_ref and self._heard_out(goal.person_ref))
            or (goal.person_name and self._heard_from(goal.person_name))
        ):
            self._waited_for = None
            self._resumed_wait_step = None
            return None
        if goal.step.action.get("type") in GOES | PERSONAL and self._done_with(goal.step):
            self._waited_for = None
            self._resumed_wait_step = None
            return None
        for row in (
            (seen or {}).get("target"),
            *((seen or {}).get("nearby") or ()),
            obs.get("target"),
            *P.nearby_raw(obs),
        ):
            if not isinstance(row, Mapping):
                continue
            rtype = row.get("type") or P.FORM_TYPES.get(row.get("form_type") or row.get("ft"))
            if rtype != "NPC_" or (row.get("dead") and not row.get("rises")):
                continue
            if goal.person_ref and commitment.norm_cell(row.get("ref")) == goal.person_ref:
                return "person_here"
            if (
                goal.person_name
                and str(row.get("name") or "").strip().casefold() == goal.person_name.casefold()
            ):
                return "person_here"
        if goal.door_ref:
            now_locked = commitment.norm_cell((seen or {}).get("locked_door") or skills.locked_target(obs))
            tgt = (seen or {}).get("target") if isinstance((seen or {}).get("target"), Mapping) else {}
            if now_locked == goal.door_ref:
                return None
            if commitment.norm_cell(tgt.get("ref")) == goal.door_ref and tgt.get("lock_prompt"):
                return None
            if (
                commitment.norm_cell(tgt.get("ref")) == goal.door_ref
                and tgt.get("type") in ("DOOR", None)
                and not tgt.get("lock_prompt")
            ):
                return "door_open"
            for row in (*((seen or {}).get("nearby") or ()), *P.nearby_raw(obs)):
                if not isinstance(row, Mapping) or commitment.norm_cell(row.get("ref")) != goal.door_ref:
                    continue
                if (
                    str(row.get("door_state") or "").casefold() in ("open", "opening")
                    or row.get("open_state") in (1, 2)
                    or bool(row.get("stands_open"))
                ):
                    return "door_open"
            for row in (seen or {}).get("nearby") or ():
                if (
                    isinstance(row, Mapping)
                    and commitment.norm_cell(row.get("ref")) == goal.door_ref
                    and row.get("type") == "DOOR"
                    and not row.get("locked")
                    and not skills.shut_to_her(self.session, obs, goal.door_ref)
                ):
                    return "door_open"
        return None

    def _clear_wait_blockers(self, goal: _WaitGoal, seen: Mapping[str, Any] | None) -> None:
        self.lately = deque(
            (
                (name, r)
                for name, r in self.lately
                if not (
                    isinstance(r, ActionResult)
                    and (
                        r.cause in (ActionCause.LOCKED, ActionCause.TIME)
                        or r.until is Until.LATER
                        or _label(r) == "locked_door"
                    )
                )
            ),
            maxlen=LATELY,
        )
        obs = getattr(self.session, "cur", None) or {}
        stage = self._stage()
        step_key = self._move_key(M.Move("", "", goal.step.action, "plan"), dict(seen or {}), stage)
        door_k = goal.door_ref.casefold() if goal.door_ref else ""
        person_k = goal.person_name.casefold() if goal.person_name else ""
        for key in list(self._strikes):
            strike = self._strikes[key]
            if (
                strike.local(obs)
                or key == step_key
                or (door_k and key[1] == door_k)
                or (person_k and key[1] == person_k)
            ):
                self._strikes.pop(key, None)
                self.quarantine.success(*key)
        self._detour.clear()

    def _resume_waited_step(self, seen: dict[str, Any], turn: int) -> None:
        goal = getattr(self, "_waited_for", None)
        if goal is None or seen.get("menu") or turn <= goal.turn:
            return
        ready = self._wait_goal_ready(goal, seen)
        if not ready:
            self._resumed_wait_step = None
            return
        self._clear_wait_blockers(goal, seen)
        if self._wish and (
            self._wish.startswith(FAILED)
            or self._wish.startswith("stuck loop (")
            or self._wish in (NOT_FIT, NO_MOVE)
        ):
            self._wish = None
        overloaded = bool(seen.get("over_encumbered"))
        if self.plan is None:
            resumed = Step(dict(goal.step.action), goal.step.why, needs=goal.step.needs)
            self.plan = Plan(
                goal.step.why,
                [resumed],
                quest=self.focus.quest if self.focus else None,
                turn=turn,
                journal=self._journal(),
            )
            self._resumed_wait_step = resumed
            return
        goal_sig = _same_step(goal.step)
        goal_person = goal.person_name.casefold() if goal.person_name else ""
        found_now = just_found(seen)
        for st in list(self.plan.open):
            if _same_step(st) == goal_sig:
                break
            skind = st.action.get("type")
            if skind == "wait_hour" or (
                skind == "survey"
                and goal_person
                and str(st.action.get("query") or "").strip().casefold() == goal_person
                and (ready == "person_here" or found_now == goal_person)
            ):
                st.state = "done"
                self.since_plan.append(f"{said(st.action)} -> not needed: {ready} after waiting")
        target = next((st for st in self.plan.steps if _same_step(st) == goal_sig), None)
        if target is not None:
            target.state = "open"
            target.tries = 0
            target.cut = 0
            target.looked = 0
            target.until = None
        else:
            target = Step(dict(goal.step.action), goal.step.why, needs=goal.step.needs)
            self.plan.steps.append(target)
        insert_at = next(
            (
                i
                for i, st in enumerate(self.plan.steps)
                if st.state == "open" and not (overloaded and st.action.get("type") == "drop")
            ),
            len(self.plan.steps),
        )
        cur_idx = self.plan.steps.index(target)
        if cur_idx > insert_at:
            self.plan.steps.pop(cur_idx)
            self.plan.steps.insert(insert_at, target)
        self._resumed_wait_step = target

    def _judge(self, turn: int = 0, seen: dict[str, Any] | None = None) -> None:
        """How the last choice ended, with what `onward` made of it. "Travel Vidkun" was done when he was
        found in the data, and nobody noticed that the walk to him got stuck (AI-533)."""
        if self._doing is None or not self._ends:
            return
        (what, kind, step), self._doing = self._doing, None
        receipt = _receipt(kind, self._ends[-1 if kind in FOLLOWED else 0])
        last = _receipt(kind, self._ends[-1])
        self._ends.clear()
        end = _label(receipt)
        it_said = (seen or {}).get("it_said")
        if (
            receipt.goal_met is None
            and kind in (*GOES, "go_to")
            and end in ("arrived", "at_door", "done")
            and isinstance(it_said, Mapping)
            and (it_said.get("said") or it_said.get("hint"))
        ):
            words = ". ".join(
                str(part).strip().rstrip(".")
                for part in (it_said.get("said"), it_said.get("hint"))
                if str(part or "").strip()
            )
            receipt = ActionResult.from_legacy(
                kind,
                {**dict(receipt.detail), "outcome": "refused", **({"hint": words} if words else {})},
            )
            if words:
                self._words = words[:SAID]
        elif receipt.goal_met is None and kind in GOES and end == "arrived" and skills.locked_target(
                self.session.cur):
            receipt = _receipt(kind, "locked_door")
        elif receipt.goal_met is None and kind == "attack" and end == lava.NAME:
            # A pursuit across lava cannot resume safely from this shore.
            receipt = ActionResult(ActionStatus.IMPOSSIBLE, ActionCause.HAZARD,
                                   effect=receipt.effect, detail=receipt.detail)
        move_target = self._key[1] if self._key else ""
        is_aside = self._is_aside_step(step)
        receipt = self._observe_result(what, kind, receipt, turn, aside=is_aside)
        world = getattr(self.session, "world", None)
        place = (
            str(world.place(self.session.cur.get("cell_id")) or "")
            if world is not None and hasattr(world, "place")
            else ""
        )
        frame = (
            self.session._latest_frame()
            if getattr(self.session.opt, "driver_images", False) and hasattr(self.session, "_latest_frame")
            else None
        )
        if alert := self.churn.observe(
            turn=turn,
            kind=kind,
            target=move_target,
            result=receipt,
            obs=self.session.cur,
            quest_stage_hash=self._stage(),
            place=place,
            frame_path=frame,
        ):
            self._record_churn_alert(alert, turn=turn)
        end = _label(receipt)
        self.lately.append((what, receipt))
        success = receipt.goal_met is True or (receipt.goal_met is None and (
            receipt.status is ActionStatus.DONE or _settled(receipt)))
        spoken = last.cause not in (ActionCause.MISSING, ActionCause.LOCKED, ActionCause.OUT_OF_REACH)
        self.since_plan.append(f"{what[:110]} -> {end}" + (
            f"{', and said' if spoken else ''}: {self._words}" if self._words else ""))
        self._words = ""
        if kind == "drop" and end in ("not_enough", "still_over_encumbered"):
            self._wish = "she carries too much to walk, and dropping her spare things was not enough"
        if kind in RENEWS:
            work = M.same({"type": RENEWS[kind]})
            self.lately = deque((x for x in self.lately if x[0] != work), maxlen=LATELY)
        if step is None or step.state != "open":
            return
        cut = step.cut
        if kind in ("travel", "go_to") and step.action["type"] != kind and (
                success and end in ("arrived", "at_door", "done") and not self._spoke) and (
                self._needs_final_go_to(step, kind, end, seen)):
            # She has come to the person or the chest, or through the last door before them, and not done yet
            # what for. rt_shara_16 stood in her guild tower twice, and left again with all of it (AI-604).
            step.cut += 1
        elif kind == "ask" and step.action["type"] == "buy" and success:
            self._fails(step, "they did not trade")  # `_on_the_way` has seen to it otherwise
        elif kind == "listen" and step.action["type"] in GOES:
            step.cut += 1  # she waits for what the quest is to bring there
        elif kind == "menu_select" and step.action["type"] in COUNTER and (
                end == "clicked" or step.action["type"] == "buy"):
            step.cut += 1  # the counter is open. Now for the thing itself
        elif kind in GOES and end == "searched":
            # Found on the map, and the walk there did not begin: she has not been there yet.
            step.tries, step.looked = step.tries + 1, step.looked + 1
        elif kind == "travel" and end == "travelled" and not self._at_the_mark(step):
            step.cut += 1  # the map took her near it, and something stopped her there
        elif step.action["type"] in (*GOES, "go_to") and success and (
                onward_state(self.session).told.get("not_there_yet")):
            step.cut += 1  # through a door or two on the way there, and stopped behind it (AI-731)
        elif step.action["type"] == "ask" and self._spoke not in (None, step.action.get("ref", self._spoke)):
            step.cut += 1  # she has asked somebody else on the way there (AI-839)
        elif success or end == "choice" and (
            step.action.get("topic") or step.action["type"] in GOES and self._spoke
        ):  # she has asked: the answer is next
            step.state = "done"
            self.plan.went_on = turn
            self._doubts, self._last_doubt_sig = 0, None
            if self._lead_attempt is not None:
                self._lead_attempt = (self._lead_attempt[0], self._lead_attempt[1], True)
            if self._wish in (NOT_FIT, NO_MOVE):
                self._wish = None  # that was about the way to this step, and here she is
            follows = next(iter(self.plan.open), None) if self.plan else None
            if (
                self._spoke
                and end != "choice"
                and kind in {*GOES, "sit"}
                and follows
                and follows.action["type"] == "ask"
                and follows.action.get("ref") in (None, self._spoke)
            ):
                follows.state = "done"  # `onward` asked them on arrival
        elif receipt.status is ActionStatus.INTERRUPTED and not (kind == "cast" and end == "gone"):
            step.cut += 1
        elif is_aside:
            step.state = "done"
            self.since_plan.append(f"{said(step.action)} -> skipped aside ({end})")
            return
        else:
            step.tries += 1
            self._wish = f"{FAILED}{said(step.action)} ({end})"
        if kind in ("travel", "go_to") and step.cut > cut:
            # On her way, so the search before it did not fail. A bear stopped batch1_neutral_125 before a
            # wayshrine that she had picked from two, and the next plan dropped the trip.
            step.tries, step.looked = step.tries - step.looked, 0
        if step.tries >= TRIES or step.cut >= CUT_SHORT:
            if is_aside:
                step.state = "done"
                self.since_plan.append(f"{said(step.action)} -> skipped aside ({end})")
            else:
                step.state, step.until = "failed", self._only_waits(receipt)
                self._wish = f"{FAILED}{said(step.action)} ({end})"
                if self._lead_attempt is not None:
                    self._lead_attempt = (self._lead_attempt[0], self._lead_attempt[1], True)
        if kind != "wait_hour" and (
            end == "locked_door"
            or receipt.cause in (ActionCause.LOCKED, ActionCause.TIME)
            or receipt.until is Until.LATER
        ):
            d_ref, p_name, p_ref = self._extract_wait_target(step, seen)
            if d_ref or p_name or p_ref:
                self._last_lock_goal = _WaitGoal(
                    step=Step(dict(step.action), step.why, needs=step.needs),
                    door_ref=d_ref,
                    person_name=p_name,
                    person_ref=p_ref,
                    cell=commitment.norm_cell(
                        (getattr(self.session, "cur", None) or {}).get("cell_id")
                        or (seen or {}).get("cell")
                    ),
                    stage=self._stage(),
                    turn=turn,
                )
        waited = getattr(self, "_waited_for", None)
        if waited is not None and _same_step(step) == _same_step(waited.step):
            if step.state == "done" or success or end == "locked_door" or _failed(receipt):
                self._waited_for = None
                self._resumed_wait_step = None

    def _only_waits(self, receipt: ActionResult) -> Until | None:
        """What would make this step work, when that is known: the hour at which they open or come, the thing
        that is asked for, or the key to the lock before her. A lock without a known key is simply shut."""
        if receipt.until not in WAITS:
            return None
        if receipt.until is not Until.KEY:
            return receipt.until
        s, door = self.session, skills.locked_target(self.session.cur)
        if door and vision.shop_shut(s, door):
            return Until.LATER
        return Until.KEY if door and skills.lock_hint(s, s.cur, door) else None

    def _at_the_mark(self, step: Step) -> bool:
        """The map took her to the very place that the step names. For batch1_neutral_118 "travel Strange
        Door" stayed open there. It went in, and the step led it back out (AI-910)."""
        want = set(re.findall(r"\w+", str(step.action.get("query") or "").casefold()))
        return bool(want) and want <= set(re.findall(r"\w+", self._place.casefold()))

    def _keep_place(self) -> None:
        """She has gone away from where the next step waits: the way there is the next step again. "Loot" was
        for the body in the well, and she did it in the shop (AI-533)."""
        steps = self.plan.steps if self.plan else []
        n = next((n for n, x in enumerate(steps) if x.state == "open"), 0)
        came = next((x for x in reversed(steps[:n]) if x.action["type"] in {*GOES, "go_to"}), None)
        # A "go to" may have been a door. rt_shara_08 was through it, and was sent back to the hall before it.
        if came is None or came.action["type"] not in GOES or came.state != "done" or (
                steps[n].action["type"] not in ON_THE_SPOT):
            return
        obs = self.session.cur
        here = obs.get("cell_id"), P.is_interior(obs), list(obs.get("pos") or (0, 0, 0))
        if came.place is None:
            came.place = here
        elif away(came.place, here) and came.back < TRIES:
            came.state, came.place, came.back = "open", None, came.back + 1

    # --- the plan ---

    def _wake_planner(self, seen: dict[str, Any], turn: int) -> None:
        """Start a new plan when there is a reason, and never two at once."""
        self._advance_planner()
        if self.minds.planner is None or self.planning is not None or self._diagnosing or (
                getattr(self.session, "handed_over", False) or self.session.cur.get("dead")
                or (self.session.cur.get("hp") is not None and self.session.cur["hp"] <= 0)):
            return
        # What the journal says now is worth a plan at once, unless the last call failed.
        if time.monotonic() < self._plan_after and (
                self._plan_failed or self.plan is None or (
                    self._wish not in (MOVED_ON, LAST_STEP) and self.plan.journal == self._journal())):
            return
        if not (why := self._why_plan(seen, turn)):
            return
        self._sync_expedition(seen, turn)
        s, self._wish, self._idle_wait = self.session, None, False
        has_hostiles = (
            self._foes()
            or bool((seen.get("situation") or {}).get("hostiles"))
            or bool(skills._hostiles(s.cur, skills.HOSTILE_NEAR))
        )
        if not has_hostiles and (refresh := getattr(s, "planner_view", None)):
            seen = refresh(seen)
        past = s._recent()
        on_q = self._on_quest()
        about = {
            **_worth_telling(seen, past),
            "why_you_are_asked": why,
            "plan_so_far": [x.told() for x in self.plan.steps] if self.plan else [],
            "since_that_plan": self.since_plan[-16:],
            **({"said_around_her_since_then": spoken} if (spoken := s.overheard.since(
                self._listened, (*(seen.get("heard") or ()), *(seen.get("recent_speech_and_notices") or ())),
                MOST_SPOKEN)) else {}),
            **({"looked_up": read} if (read := self._still_true()) else {}),
            **({"quest_under_way": self.focus.quest} if on_q and self.focus else {}),
            **({"doubt_scope": f"keep quest {self.focus.quest}: only adjust steps"}
               if why == NOT_FIT and on_q and self.focus else {}),
        }
        if self.expedition is not None:
            ways = self._open_ways(
                self.expedition.region_cells, self.expedition.quest
            )
            about["expedition"] = {
                "id": self.expedition.id,
                "quest": self.expedition.quest,
                "kind": self.expedition.kind,
                "root_cell": self.expedition.root_cell,
                "milestone": self.expedition.milestone,
                "untried_ways": ways["untried"],
                **({"way_left": ways["way_left"]} if ways.get("way_left") else {}),
                **({"way_back_later": ways["way_back_later"]} if ways.get("way_back_later") else {}),
            }
        if storage := stash.brief(s):
            about["your_stash"] = storage
        if homes := housing_cues.homes_brief(s, s.cur):
            about["your_homes"] = homes
        if shop_warn := housing_cues.shop_note(s, s.cur):
            about["not_your_house"] = shop_warn
        if places := revisits.told(s):
            about["been_there_for_nothing"] = places
        journal_now = quest_log.current(s)
        rested_map = commitment.active_rested_quests(s, s.cur, journal=journal_now)
        self._rested_cache = (None, frozenset(rested_map))
        if rested_map:
            about["quests_on_hold"] = {
                rq.quest: {
                    "left_because": rq.reason,
                    "wait_until": commitment.quest_rest_waits_for(rq),
                }
                for rq in rested_map.values()
            }
            if fresh_leads := commitment.fresh_lead_cards(
                s, rested=rested_map, journal=journal_now, limit=6
            ):
                about["fresh_leads_first"] = fresh_leads
        if guide := quest_guide.brief(s, json.dumps(about["plan_so_far"]) + (
                self.plan.strategy if self.plan else "")):
            about["guide"] = guide
        self._news_from, self._listened = len(self.since_plan), s._t_ms()
        goal = str(s.goal["goal_text"])
        strategy, self._asked = self.plan.strategy if self.plan else "", (turn, why, self._journal())
        self._were_open = self.plan.open if self.plan else []
        self._asked_in, self._asked_at = s.cur.get("cell_id"), self._clock()
        pos = s.cur.get("pos")
        self._asked_z = (
            float(pos[2])
            if isinstance(pos, list | tuple) and len(pos) >= 3 and isinstance(pos[2], int | float)
            else None
        )
        self._asked_step_idx = self._find_asked_step_idx(why)
        locked = skills.locked_target(s.cur)
        self._asked_locked_ref = str(locked.get("ref") or "") if isinstance(locked, dict) else (
            str(locked) if locked else None
        )
        self._asked_shut_doors = frozenset(str(r) for r in levers.doors_off(s))
        self._in_a_talk = (seen.get("menu") or {}).get("kind") == "dialogue"
        recent = [_without_counts(row) for row in past]
        job = PlanJob(self.minds.planner, recent, strategy, about, turn, session_ref=s)
        job.done = self.planner.request(WorldSnapshot.from_obs(s.cur), goal=goal, context=job)
        self.planning = job
        self.brain = replace(self.brain, refresh_pending=True)
        self._log("planner.jsonl", {"turn": turn, "epoch": self.planner.epoch, "event": "request",
                                    "reason": why, "deadline_s": PLAN_S})
        self._count_plan("request", self.planner.epoch, reason=why)

    def _why_plan(self, seen: dict[str, Any], turn: int) -> str | None:
        plan = self.plan
        if plan is None:
            return "there is no plan yet"
        if self._wish == MOVED_ON or plan.journal != self._journal():
            return MOVED_ON
        if self._wish and self._wish.startswith(focus.STAY):
            return self._wish
        if not plan.open:
            return self._wish or "every step is done or failed"
        if self._wish and (
            turn - plan.turn >= AFRESH
            or self._wish in (OFFER, LAST_STEP)
            or getattr(self, "_idle_wait", False)
            or (self._wish.startswith(FAILED) and any(x.state == "failed" for x in plan.steps))
        ):
            return self._wish
        if turn - plan.turn < FRESH:
            return None
        if seen.get("stalled"):
            return f"she is stalled: {str(seen['stalled'])[:200]}"
        return "the plan is old" if turn - max(plan.turn, plan.went_on) >= PLAN_OLD else None

    def _find_asked_step_idx(self, why: str) -> int | None:
        if self.plan is None or not self.plan.steps:
            return None
        if why.startswith(FAILED):
            tail = why[len(FAILED):]
            for idx, st in enumerate(self.plan.steps):
                if tail.startswith(f"{said(st.action)} (") or tail == said(st.action):
                    return idx
            for idx in range(len(self.plan.steps) - 1, -1, -1):
                if self.plan.steps[idx].state == "failed" or self.plan.steps[idx].tries:
                    return idx
        for idx, st in enumerate(self.plan.steps):
            if st.state == "open":
                return idx
        return len(self.plan.steps) - 1

    def _stale_premise_cleared(self, why: str, seen: dict[str, Any] | None) -> str | None:
        if not (
            why.startswith(FAILED)
            or why.startswith("she is stalled:")
            or why.startswith("stuck loop (")
        ):
            return None
        obs = self.session.cur or {}
        if transit := self._lift_in_transit(obs):
            return f"lift_in_transit:{transit.get('dir') or 'moving'}"
        pos = obs.get("pos")
        if (
            "lift_away" in why
            and self._asked_z is not None
            and isinstance(pos, list | tuple)
            and len(pos) >= 3
            and isinstance(pos[2], int | float)
            and callable(here_lifts := getattr(lifts, "here", None))
            and here_lifts(self.session)
        ):
            body = obs.get("body") or {}
            falling = bool(obs.get("long_fall") or (body.get("fall_time") or 0) > 0.5)
            swimming = bool(body.get("swimming") or body.get("underwater"))
            same_cell = not self._asked_in or (
                commitment.norm_cell(obs.get("cell_id")) == commitment.norm_cell(self._asked_in)
            )
            if same_cell and not falling and not swimming and abs(float(pos[2]) - self._asked_z) >= (
                    commitment.Z_SHIFT_CLEAR):
                return f"floor_changed:{self._asked_z:.1f}->{float(pos[2]):.1f}"
        step: Step | None = None
        if (
            self.plan is not None
            and self._asked_step_idx is not None
            and 0 <= self._asked_step_idx < len(self.plan.steps)
        ):
            step = self.plan.steps[self._asked_step_idx]
        if step is not None:
            kind = step.action.get("type")
            if kind in GOES and (place := str(step.action.get("query") or "")) and self._is_there(
                    seen or {}, place):
                return "target_reached"
            if kind == "go_to" and (ref := str(step.action.get("ref") or "")):
                if self._was_the_way_out(step.action):
                    return "door_crossed"
                if ref in self._asked_shut_doors and ref not in levers.doors_off(self.session):
                    return "gate_opened"
                for row in (seen or {}).get("nearby") or ():
                    if (
                        isinstance(row, dict)
                        and commitment.norm_cell(row.get("ref")) == commitment.norm_cell(ref)
                        and not row.get("unreachable")
                        and not row.get("no_way")
                        and (row.get("dist") or math.inf) <= 250.0
                        and any(tag in why for tag in ("lift_away", "out_of_reach", "wrong_floor", "no_path"))
                    ):
                        return "target_reachable"
            if (step.until is Until.SAFE or "hostile_near" in why or "enemies_near" in why) and not (
                    self._foes()):
                return "enemies_cleared"
            if (
                any(tag in why for tag in ("locked_door", "no_route", "stuck loop"))
                and (p_name := self._extract_wait_target(step, seen)[1])
                and self._near(seen or {}, p_name)
            ):
                return "person_appeared"
        if self._asked_locked_ref:
            locked_ref = commitment.norm_cell(self._asked_locked_ref)
            here = obs.get("cell_id")
            world = getattr(self.session, "world", None)
            if (
                self._asked_in
                and here
                and commitment.norm_cell(self._asked_in) != commitment.norm_cell(here)
                and hasattr(world, "doors_between")
                and any(
                    commitment.norm_cell(r) == locked_ref
                    for r in world.doors_between(self._asked_in, here)
                )
            ):
                return "door_crossed"
            now_locked = skills.locked_target(obs)
            now_locked_ref = commitment.norm_cell(
                now_locked.get("ref") if isinstance(now_locked, dict) else now_locked
            )
            if now_locked_ref != locked_ref:
                tgt = (seen or {}).get("target")
                if (
                    isinstance(tgt, Mapping)
                    and commitment.norm_cell(tgt.get("ref")) == locked_ref
                    and tgt.get("type") in ("DOOR", None)
                    and not tgt.get("lock_prompt")
                ):
                    return "door_opened"
                for row in (
                    (seen or {}).get("target"),
                    *((seen or {}).get("nearby") or ()),
                    obs.get("target"),
                    *(obs.get("nearby") or ()),
                ):
                    if (
                        isinstance(row, dict)
                        and commitment.norm_cell(row.get("ref")) == locked_ref
                        and str(row.get("door_state") or "").casefold() in ("open", "opening")
                    ):
                        return "door_opened"
        return None

    def _on_quest(self) -> bool:
        """Whether the quest she is on still binds her."""
        if (
            self.focus is None
            or housing_cues.is_optional_house_quest(self.session, self.focus.quest)
            or not self.focus.holds(quest_log.current(self.session))
            or self._effective_silent(self.focus.quest)
            or quest_news.stuck(self.session, self.focus.quest)
            or revisits.holds_back(self.session, self.focus.quest)
        ):
            return False
        if getattr(self, "expedition", None) is not None:
            return True
        return not any(
            x.state == "failed" and not x.until and not self._is_aside_step(x)
            for x in (self.plan.steps if self.plan else ())
        )

    def _leave_evidence(self) -> dict[str, bool]:
        waits = {x.until for x in (self.plan.steps if self.plan else ()) if x.until}
        causes = {r.cause for _, r in self.lately if isinstance(r, ActionResult)}
        untils = {r.until for _, r in self.lately if isinstance(r, ActionResult) and r.until}
        obs = self.session.cur or {}
        hp, full = obs.get("hp"), obs.get("max_hp") or (obs.get("possessions") or {}).get("max_hp")
        low_hp = isinstance(hp, int | float) and isinstance(full, int | float) and full > 0 and (
            hp < 0.45 * full
        )
        no_heal = bool(low_hp and care.no_heal_now(self.session))
        return {
            "had_wait_later": Until.LATER in (waits | untils) or ActionCause.TIME in causes,
            "had_shut": Until.OPEN in (waits | untils) or ActionCause.SHUT in causes,
            "combat_deficit": ActionCause.TOO_STRONG in causes,
            "no_healing": no_heal,
            "alignment_refused": ActionCause.REFUSED in causes,
        }

    def _strays(self, reply: Any, why: str, *, turn: int = 0) -> bool:
        """Verify whether `reply` leaves the active quest/expedition without a game-verified reason."""
        journal = quest_log.current(self.session)
        exp = getattr(self, "expedition", None)
        prev_focus = self.focus
        evidence = self._leave_evidence()
        raw_quest = reply.get("quest") if isinstance(reply, dict) else None
        quest = (
            focus.serves(reply, journal)
            if isinstance(raw_quest, str) and raw_quest.strip()
            else None
        )
        reply_goal = str(reply.get("goal") or "").strip().casefold() if isinstance(reply, dict) else ""
        leaves_obj = reply.get("leaves") if isinstance(reply, dict) else None
        explicit_block_leave = isinstance(leaves_obj, Mapping) and str(
            leaves_obj.get("reason") or ""
        ).strip() in ("needs_thing", "needs_hour", "too_strong", "no_way_left", "compass")
        waits = next((x.until for x in (self.plan.steps if self.plan else ()) if x.until), None)
        journal_moved = why == MOVED_ON or (self.focus is not None and not self.focus.holds(journal))
        guard_applies = not journal_moved and self._on_quest() and (
            exp is not None or waits is not None or not why.startswith(FAILED)
        )
        departed_quest: str | None = None
        if guard_applies and self.focus is not None:
            departs, depart_why = (
                commitment.step_leaves_expedition(reply, exp, self.session, journal=journal)
                if exp is not None
                else (self.focus.strays(quest, journal), "quest_changed")
            )
            if not departs and self.focus.strays(quest, journal):
                departs, depart_why = True, "quest_changed"
            if departs:
                ways = (
                    self._open_ways(exp.region_cells, exp.quest)
                    if exp is not None
                    else {"untried": [], "way_left": None, "way_back_later": None}
                )
                waits_text = FOR.get(waits, str(waits)) if waits else ""
                verdict = self.focus.admit_leave(
                    leaves_spec=leaves_obj,
                    expedition=exp,
                    journal=journal,
                    journal_moved=journal_moved,
                    session=self.session,
                    obs=self.session.cur,
                    untried_ways=ways["untried"],
                    way_left=ways.get("way_left"),
                    way_back_later=ways.get("way_back_later"),
                    waits_text=waits_text,
                    depart_why=depart_why,
                    player_level=self._player_level(),
                    **evidence,
                )
                if not verdict.allowed:
                    self._wish, self._plan_after = verdict.message, 0.0
                    if exp is not None:
                        commitment.store_session_expedition(self.session, exp)
                    self._emit_commitment(
                        "reject_leave",
                        turn,
                        untried_ways=ways["untried"],
                        reason=f"{depart_why}:{verdict.reason}",
                        way_left=ways.get("way_left") or "",
                        way_back_later=ways.get("way_back_later") or "",
                    )
                    self._keep_state()
                    return True
                event = "surrender" if verdict.surrender else "close"
                old_exp = exp
                departed_quest = old_exp.quest if old_exp else self.focus.quest
                if exp is not None:
                    self._dismissed_expedition = commitment.dismiss_expedition(self.session, exp)
                    self.expedition = None
                    commitment.store_session_expedition(self.session, None)
                    errands.protect_expedition(self.session, active=False)
                if quest is None or quest.casefold() != departed_quest.casefold():
                    self.focus = None
                resolved_after = focus.serves(reply, journal)
                if (
                    departed_quest
                    and quest is None
                    and resolved_after
                    and resolved_after.casefold() == departed_quest.casefold()
                ):
                    resolved_after = None
                is_chore_detour = (
                    resolved_after is None
                    and not (isinstance(raw_quest, str) and raw_quest.strip())
                    and reply_goal in (commitment.CHORE_GOALS - {"quests"})
                    and not verdict.surrender
                    and not explicit_block_leave
                )
                if (
                    (resolved_after is None or resolved_after.casefold() != departed_quest.casefold())
                    and not is_chore_detour
                ):
                    commitment.rest_quest(
                        self.session,
                        departed_quest,
                        entry=journal.get(departed_quest, ""),
                        leaves_spec=leaves_obj,
                        verdict_reason=verdict.reason,
                        surrender=verdict.surrender,
                        evidence=evidence,
                        turn=turn,
                        obs=self.session.cur,
                    )
                    self._rested_cache = (None, frozenset())
                self._emit_commitment(
                    event,
                    turn,
                    quest=departed_quest,
                    expedition_id=old_exp.id if old_exp else None,
                    site=old_exp.root_cell if old_exp else "",
                    phase=old_exp.kind if old_exp else "",
                    untried_ways=ways["untried"],
                    reason=verdict.reason,
                )
        resolved = focus.serves(reply, journal)
        if departed_quest and quest is None and resolved and resolved.casefold() == departed_quest.casefold():
            resolved = None
        if not guard_applies and prev_focus is not None and prev_focus.holds(journal):
            if resolved is None or resolved.casefold() != prev_focus.quest.casefold():
                has_raw_q = bool(isinstance(raw_quest, str) and raw_quest.strip())
                is_chore_detour = (
                    resolved is None
                    and not has_raw_q
                    and reply_goal in (commitment.CHORE_GOALS - {"quests"})
                    and not why.startswith(FAILED)
                )
                if not is_chore_detour and (
                    commitment.is_quest_blocked(self.session, prev_focus.quest)
                    or why.startswith(FAILED)
                    or has_raw_q
                ):
                    silent_why = str(self._effective_silent(prev_focus.quest) or "")
                    commitment.rest_quest(
                        self.session,
                        prev_focus.quest,
                        entry=prev_focus.entry,
                        leaves_spec=leaves_obj,
                        verdict_reason=why,
                        silent_reason=silent_why,
                        evidence=evidence,
                        turn=turn,
                        obs=self.session.cur,
                    )
                    self._rested_cache = (None, frozenset())
        if resolved and (self.focus is None or self.focus.quest != resolved or not self.focus.holds(journal)):
            self.focus = focus.Focus(resolved, journal[resolved])
        elif not resolved:
            self.focus = None
        return False

    def _should_check_strays(self, reply: Any, plan: Plan, wants: list[dict[str, Any]]) -> bool:
        if plan.steps:
            return True
        if not isinstance(reply, dict):
            return False
        has_leaves = reply.get("leaves") is not None
        raw_q = str(reply.get("quest") or "").strip()
        exp = getattr(self, "expedition", None)
        foc = getattr(self, "focus", None)
        active_q = exp.quest if exp is not None else (foc.quest if foc is not None else "")
        explicit_other_quest = bool(raw_q and active_q and raw_q.casefold() != active_q.casefold())
        if wants:
            return has_leaves or explicit_other_quest
        return exp is not None or has_leaves or explicit_other_quest

    def _news(self) -> Any:
        """Which quests she has, and how often one moved on. The text of what a talk itself brought is read a
        moment later, and with `_journal` that was a reason to ask the same person again (AI-598)."""
        updates = getattr(self.session, "quest_updates", None)
        titles = {t.casefold() for t in quest_log.current(self.session)} | set(
            getattr(updates, "pending", None) or ())
        return getattr(updates, "moves", 0), frozenset(titles)

    def _journal(self) -> Any:
        return tuple(sorted(quest_log.current(self.session).items()))

    def _take_plan(self, turn: int, seen: dict[str, Any] | None = None) -> None:
        self._advance_planner()
        job = self.planning
        if job is None:
            return
        asked, why, journal = self._asked
        if isinstance(job, PlanJob):
            reply = self._pending_reply
            if reply is None:
                return
            self._pending_reply = None
            self.brain = self.planner.apply_reply(self.brain, reply)
            if self.brain.refresh_pending:
                return
            d = job.result if not reply.error or (reply.error != "timeout" and job.done.is_set()) else None
            if d is None:
                d = Decision(reply=None, error=reply.error or "no plan")
            elif reply.error and not d.error:
                d.error = "not a plan"
        elif job.done.is_set():  # compatibility with callers supplying an already-completed decision
            d = job.result or Decision(reply=None, error=job.error or "no plan")
        else:
            return
        self.planning = None
        self._plan_failed = d.error is not None
        self._plan_after = time.monotonic() + (PLAN_FAILED_S if self._plan_failed else PLAN_REST_S)
        s = self.session
        s._account(d)
        new = read_plan(d.reply) if d.error is None else None
        s._append("driver_io.jsonl", {
            "turn": asked, "call": 0, "at": _now(), "source": "planner",
            "driver": self.minds.planner.provider,
            "model_id": d.model_id or self.minds.planner.model, "prompt": d.prompt, "screenshot": None,
            "raw": d.raw[-20000:], "usage": d.usage, "cost_usd": d.cost_usd,
            "latency_s": round(d.latency_s, 3), "error": d.error, "valid": new is not None})
        self._log("plans.jsonl", {
            "epoch": self.planner.epoch, "turn": asked, "taken_over": turn, "why": why,
            "latency_s": round(d.latency_s, 2),
            "cost_usd": d.cost_usd, "error": d.error or (None if new else "not a plan"), "plan": d.reply})
        qwait_ms = (
            max(0.0, (job.started_at - job.enqueued_at) * 1000.0)
            if isinstance(job, PlanJob) and job.started_at > 0.0
            else 0.0
        )
        self._count_plan(
            "timeout" if d.error == "timeout" else "done", self.planner.epoch, reason=why,
            latency_ms=1000.0 * d.latency_s, queue_wait_ms=qwait_ms,
            tokens_in=int(d.usage.get("input_tokens") or 0),
            tokens_out=int(d.usage.get("output_tokens") or 0), cost_usd=d.cost_usd or 0.0,
            error=d.error or ("" if new else "not a plan"))
        if new is None:
            return
        if issue := read_suspected_issue(d.reply):
            self._record_planner_issue(issue, turn=turn, seen=seen)
        plan, wants, errand = new
        self._took = [*self._took[-4:], d.latency_s]
        waited = getattr(self, "_waited_for", None)
        wait_cleared = (
            f"wait_{w_ready}"
            if waited is not None
            and asked <= waited.turn
            and turn > waited.turn
            and (w_ready := self._wait_goal_ready(waited, seen))
            else None
        )
        if cleared := (wait_cleared or self._stale_premise_cleared(why, seen)):
            if cleared.startswith("wait_"):
                self._resume_waited_step(seen or {}, turn)
            elif (
                self.plan is not None
                and self._asked_step_idx is not None
                and 0 <= self._asked_step_idx < len(self.plan.steps)
            ):
                old_step = self.plan.steps[self._asked_step_idx]
                if cleared in ("target_reached", "door_crossed"):
                    old_step.state = "done"
                else:
                    old_step.state = "open"
                    old_step.tries = 0
                    old_step.cut = 0
                    old_step.until = None
                step_key = self._move_key(M.Move("", "", old_step.action, "plan"), seen or {}, self._stage())
                self._strikes.pop(step_key, None)
                self.quarantine.success(*step_key)
            self._wish = None
            self.since_plan.append(
                f"dropped stale recovery plan ({cleared}): premise of '{why}' cleared"
            )
            self._log("plans.jsonl", {
                "epoch": self.planner.epoch,
                "turn": asked,
                "taken_over": turn,
                "why": why,
                "event": "stale_premise_dropped",
                "reason": cleared,
            })
            self._emit_commitment("stale_premise_dropped", turn, reason=cleared, blocker=why)
            self._keep_state()
            return
        raw_quest = str(d.reply.get("quest") or "").strip() if isinstance(d.reply, dict) else ""
        journal_now = quest_log.current(s)
        matched_quest = (
            next((t for t in journal_now if t.casefold() == raw_quest.casefold()), None)
            if raw_quest
            else None
        )
        if matched_quest and (silent_why := self._effective_silent(matched_quest)):
            if self.focus is not None and self.focus.quest == matched_quest:
                self.focus = None
            commitment.rest_quest(
                s,
                matched_quest,
                entry=journal_now[matched_quest],
                silent_reason=str(silent_why),
                turn=turn,
                obs=s.cur,
            )
            self._rested_cache = (None, frozenset())
            self._wish = (
                f'quest "{matched_quest}" is at a standstill ({silent_why}): '
                'set "quest" to another open quest or omit "quest" to look for new work'
            )
            self._plan_after = 0.0
            self._log("plans.jsonl", {
                "epoch": self.planner.epoch,
                "turn": asked,
                "taken_over": turn,
                "why": why,
                "event": "silent_quest_refused",
                "quest": matched_quest,
                "reason": silent_why,
            })
            self._keep_state()
            return
        rested_map = commitment.active_rested_quests(s, s.cur, journal=journal_now)
        if rested_map and raw_quest:
            held_rq = rested_map.get(raw_quest.casefold()) or (
                rested_map.get(matched_quest.casefold()) if matched_quest else None
            )
            in_gate_same = (
                held_rq is not None
                and self.expedition is not None
                and self.expedition.kind == "oblivion"
                and self.expedition.quest.casefold() == held_rq.quest.casefold()
            )
            if held_rq is not None and not in_gate_same:
                if self.focus is not None and self.focus.quest.casefold() == held_rq.quest.casefold():
                    self.focus = None
                waits_for = commitment.quest_rest_waits_for(held_rq)
                self._wish = (
                    f'quest "{held_rq.quest}" is on hold ({held_rq.reason}; wait until {waits_for}): '
                    'choose an unblocked quest or start one from fresh_leads_first'
                )
                self._plan_after = 0.0
                self._log("plans.jsonl", {
                    "epoch": self.planner.epoch,
                    "turn": asked,
                    "taken_over": turn,
                    "why": why,
                    "event": "rested_quest_refused",
                    "quest": held_rq.quest,
                    "reason": held_rq.reason,
                    "wait_until": waits_for,
                })
                self._keep_state()
                return
        if self._should_check_strays(d.reply, plan, wants) and self._strays(d.reply, why, turn=turn):
            return
        self._doubts, self._last_doubt_sig = 0, None
        plan.clock = self._asked_at
        asked_journal = dict(journal or ())
        if raw_quest and not any(t.casefold() == raw_quest.casefold() for t in journal_now):
            plan.quest = raw_quest
        else:
            plan.quest = (
                focus.serves(d.reply, asked_journal)
                or focus.serves(d.reply, journal_now)
                or plan.quest
            )
        prev_lead = self._lead_attempt
        new_lead = (
            plan.quest
            if plan.quest and not any(t.casefold() == plan.quest.casefold() for t in journal_now)
            else None
        )
        if prev_lead is not None:
            old_title, old_count, old_ran = prev_lead
            done_ci = {str(c).casefold() for c in (getattr(s, "completed_quests", None) or ())}
            still_unstarted = (
                not any(t.casefold() == old_title.casefold() for t in journal_now)
                and old_title.casefold() not in done_ci
            )
            if still_unstarted and (new_lead is None or new_lead.casefold() != old_title.casefold()):
                if old_ran or old_count >= 2:
                    commitment.rest_quest(
                        s,
                        old_title,
                        entry=commitment.UNSTARTED_ENTRY,
                        verdict_reason="tried lead without quest starting",
                        turn=turn,
                        obs=s.cur,
                    )
                    self._rested_cache = (None, frozenset())
        if new_lead is not None:
            if prev_lead and prev_lead[0].casefold() == new_lead.casefold():
                self._lead_attempt = (new_lead, prev_lead[1] + 1, prev_lead[2])
            else:
                self._lead_attempt = (new_lead, 1, False)
        else:
            self._lead_attempt = None
        plan.turn, plan.journal, self._patience = turn, journal, min(
            max(PATIENCE[0], SLOWER * median(self._took)), PATIENCE[1])
        self._who = " ".join(str(d.reply.get("who") or "").split()[:60]) or self._who if isinstance(
            d.reply, dict) else self._who
        if plan.steps or self.plan is None:
            behind = self._catch_up(plan, bool(seen and seen.get("menu")))
            if why == LAST_STEP:
                named = {_same_step(x) for x in plan.steps}
                plan.steps[:0] = [x for x in self._last if x.state == "open" and not x.tries
                                  and _same_step(x) not in named]
            self._trade_first(plan, seen or {})
            # What happened while it was being written, it does not know of.
            news = self.since_plan[self._news_from:]
            self.plan, self.since_plan, self._sought, self._offered = plan, news + behind, None, set()
            self._wish = self._still_wished(plan)
            self._idle_wait = False
            self._combat_news_epoch = None
            self._plans += 1
        if errand:
            errands.take(s, errand)
        # With steps to begin with, the answers wait for the next plan. 44 of 298 plans were asked for only
        # because an answer was there, and 31 of them began with the same step as the one before (AI-721).
        waits = bool(wants) and not plan.steps
        self._rounds = self._rounds + 1 if waits else 0
        if wants and self._rounds <= ROUNDS and not self._foes():
            self._look_up(wants)
            if waits:
                self._wish, self._plan_after = "what you asked to look up is there", 0.0
                self.plan.turn = turn - AFRESH

    def _record_planner_issue(
        self, issue: dict[str, str], *, turn: int, seen: dict[str, Any] | None
    ) -> None:
        cell = (seen or {}).get("cell") or ""
        place = (seen or {}).get("place") or ""
        row = {
            "at": _now(),
            "turn": turn,
            "cell": cell,
            "place": place,
            **issue,
        }
        self._log("suspected_issues.jsonl", row)
        open_quests = quest_log.current(self.session) if issue["kind"] == "engine_bug" else {}
        ref = (issue.get("ref") or "").strip()
        matched = next((q for q in open_quests if q.casefold() == ref.casefold()), "") if ref else ""
        quest = matched or (self.focus.quest if self.focus else "")
        about = issue.get("ref") or issue["summary"][:48]
        quest_stage: int | None = None
        if issue["kind"] == "engine_bug" and quest:  # one fault of a scene, whomever of it she names
            # One plan can be wrong. It counts when a later one, after more tries, says so of the same stage.
            now = quest, open_quests.get(quest)
            was, times, at = self._blamed
            if was != now or turn - at >= FRESH:
                self._blamed = now, times + 1 if was == now else 1, turn
            if self._blamed[1] >= BLAMED:
                quest_spots.broken(self.session, quest)
            about = quest
            quest_stage = next((st for _, t, st in quest_spots.open_stages(self.session) if t == quest), None)
        if ops_db := self._ops_db_path():
            try:
                from vibqa.ops.store import OpsStore

                sid = getattr(getattr(self.session, "dir", None), "name", "") or ""
                evidence = str(getattr(self.session, "dir", "") or "")
                if issue["kind"] == "engine_bug" and quest:
                    st_part = "" if quest_stage is None else str(quest_stage)
                    dk = f"planner:engine_bug:quest:{st_part}:{quest}"
                else:
                    dk = f"planner:{issue['kind']}:{cell}:{about}"
                inc = OpsStore(ops_db).record_raw_incident(
                    source="planner",
                    kind=issue["kind"],
                    summary=issue["summary"],
                    dedupe_key=dk,
                    session_id=sid,
                    severity="medium",
                    evidence_path=evidence,
                    meta=row,
                )
                if inc.get("status") != "promoted" and (
                        issue["kind"] == "engine_bug" or int(inc.get("hit_count") or 1) >= 2):
                    notify_play_incident(
                        ops_db,
                        dedupe_key=dk,
                        session_id=sid,
                        incident_id=inc.get("id"),
                        kind=issue["kind"],
                        summary=issue["summary"],
                        evidence_path=evidence,
                        target_lead="agy-lead" if issue["kind"] == "engine_bug" else "claude-lead",
                    )
            except Exception:
                pass

    def _still_wished(self, plan: Plan) -> str | None:
        """What was wrong with the plan before is no reason to replace this one. rt_life_51 had begun the last
        step of the old plan while the new one was being written. Two steps into the new one, the planner was
        told to plan only what comes after the last steps, and "travel Vantus Prelius" was lost (AI-747)."""
        wish = self._wish or ""
        if wish in (LAST_STEP, NOT_FIT, NO_MOVE) or wish.startswith(focus.STAY):
            return None
        if wish.startswith(FAILED) and not any(
                wish.startswith(f"{FAILED}{said(x.action)} (") for x in plan.open):
            return None
        return self._wish

    def _catch_up(self, plan: Plan, in_menu: bool = False) -> list[str]:
        """What she has done while the plan was being written is no step of it any more. rt_shara_09 flew to
        Cloud Ruler Temple, and the new plan began with somebody in Chorrol, where it had been written
        (AI-566). rt_shara_45 walked to her guild meanwhile. The new plan began with "gather the plants near
        here", and she left the guild again for them (AI-676). Returns what to tell the planner of the steps
        she has left behind."""
        done = [x for x in self._were_open if x.state == "done"]
        did, left = [_same_step(x) for x in done], []
        flown = next((_same_step(x) for x in reversed(done) if x.action["type"] == "fast_travel"), None)
        gone = next((_same_step(x) for x in reversed(done) if x.action["type"] in GOES), None)
        behind = 0  # steps of the new plan
        if self._in_a_talk and not in_menu and plan.steps and plan.steps[0].action["type"] == "ask" and not (
                plan.steps[0].action.keys() & {"ref", "query"}):
            plan.steps[0].state, behind = "done", 1  # "ask" on: that talk is over
        elif not in_menu and plan.steps and self._was_the_way_out(plan.steps[0].action):
            plan.steps[0].state, behind = "done", 1
            left.append(f"{said(plan.steps[0].action)} -> done: she had already gone through it")
        for n, x in enumerate(plan.steps[behind:], behind):
            if (key := _same_step(x)) in did and (n == behind or key == flown):
                did.remove(key)
                for y in plan.steps[behind:n + 1]:
                    y.state = "done"
                left += [f"{said(y.action)} -> not done: she had already gone on to {x.action['query']}"
                         for y in plan.steps[behind:n]]
                behind = n + 1
            elif key == gone and key in did and all(
                    y.action["type"] in OF_THE_PLACE | ANYWHERE for y in plan.steps[behind:n]):
                did.remove(key)
                x.state = "done"
                for y in plan.steps[behind:n]:
                    if y.action["type"] in OF_THE_PLACE:
                        y.state = "done"
                        left.append(f"{said(y.action)} -> not done: she had already gone on to "
                                    f"{x.action['query']}")
                behind = n + 1
        return left

    def _was_the_way_out(self, action: dict[str, Any]) -> bool:
        """The step is a door that she has come through since the plan was asked for. batch1_neutral_117 went
        out for herbs meanwhile. "Leave by the Door to The Heartlands" then took her back in, and out again
        (AI-906)."""
        s, here = self.session, self.session.cur.get("cell_id")
        world = getattr(s, "world", None)
        if action["type"] not in {*GOES, "go_to"} or not self._asked_in or not here or not hasattr(
                world, "doors_between"):
            return False
        want = " ".join(str(action.get("query") or "").casefold().split())
        return any(action.get("ref") == ref or want and want == str(s.name_of(ref, None) or "").casefold()
                   for ref in world.doors_between(self._asked_in, here))

    def _trade_first(self, plan: Plan, seen: dict[str, Any]) -> None:
        """The business of the shop she stands in comes before a step that leads out of it. rt_life_50 had
        just come in for a repair, and a new plan began with a porter in the street (AI-742)."""
        if not seen.get("interior") or seen.get("menu"):
            return
        at = next((n for n, x in enumerate(plan.steps) if x.state == "open" and x.action["type"] in GOES
                   and self._is_there(seen, str(x.action.get("query") or ""))), None)
        if at is None or not any(x.state == "open" and x.action["type"] in GOES | PERSONAL
                                 for x in plan.steps[:at]):
            return
        end = next((n for n, x in enumerate(plan.steps[at + 1:], at + 1) if x.action["type"] in GOES),
                   len(plan.steps))
        while end > at and plan.steps[end - 1].action["type"] not in COUNTER:
            end -= 1  # only as far as the last thing done over the counter
        here = plan.steps[at:end]
        if here and not any(x.needs for x in here):
            plan.steps[:] = here + plan.steps[:at] + plan.steps[end:]

    def _look_up(self, wants: list[dict[str, Any]]) -> None:
        """What the planner wants to read. It costs the character no move."""
        for want in wants[:LOOK_UPS]:
            self.looked_up.append({**want, "answer": self._read(want)})
            self._read_at.append(self._as_of(want.get("topic")))
        self.looked_up, self._read_at = self.looked_up[-6:], self._read_at[-6:]

    def _read(self, want: dict[str, Any]) -> str:
        s = self.session
        try:
            action = P.validate_reply({"action": {"type": "consult", **want}, "why": "", "note": ""},
                                      senses=s.opt.senses, clean=s.new_game)["action"]
            s._skill_phase = "consult"
            answer = s._skill_for(action)()
        except P.ActionError as exc:
            answer = {"outcome": "refused", "hint": str(exc)}
        return json.dumps({k: v for k, v in answer.items() if k not in ("frames", "steps")},
                          separators=(",", ":"), ensure_ascii=False)[:2400]

    def _as_of(self, topic: str | None) -> Any:
        """What an answer about this holds for."""
        if topic in OF_THE_PACK:
            return tuple(sorted(loot.belongings_counts(self.session).items()))
        return self._journal() if topic in OF_THE_JOURNAL else None

    def _still_true(self) -> list[dict[str, Any]]:
        """What the planner has read, as far as it holds. rt_life_14 had read the guide to a quest at stage
        35. At stage 45 it still said "sleep in a bed there", beside what comes now (AI-636).

        What she carries is read again when it has changed. rt_shara_59 had bought the Glow Dust for Azura,
        and the answer from before that still said that she had none. She went to buy another (AI-741)."""
        out = []
        for n, (row, then) in enumerate(zip(self.looked_up, self._read_at, strict=True)):
            topic = row.get("topic")
            if (now := self._as_of(topic)) != then:
                if topic not in OF_THE_PACK:
                    continue
                row = {**row, "answer": self._read({k: v for k, v in row.items() if k != "answer"})}
                self.looked_up[n], self._read_at[n] = row, now
            out.append(row)
        return out

    # --- the record ---

    def _look(self, seen: dict[str, Any], turn: int) -> None:
        """Ask now and then whether the picture is broken, without waiting for the answer."""
        if self._looking is not None and self._looking.done.is_set():
            (asked, frame), got, self._looking = self._look_at, self._looking.result, None
            if got is not None:
                self.session._account(Decision(reply=None, usage={"input_tokens": got.tokens},
                                               cost_usd=got.cost_usd, latency_s=got.latency_s))
                self._log("looks.jsonl", {"turn": asked, "frame": frame, "error": got.error, "says": {
                    k: round(v, 3) for k, v in got.says.items()}, "latency_s": round(got.latency_s, 3)})
        now = time.monotonic()
        if self._looking is None and now - self._looked >= LOOK_EVERY_S and (picture := self._picture(seen)):
            self._looked = now
            if now - self._look_asked < LOOK_ASK_S and not odd(picture):
                return
            self._look_asked, self._look_at = now, (turn, self.session._latest_frame())
            self._looking = Later(lambda: self.minds.decision.choose(
                "A picture from the game.", {"sound": "It looks as it should", "broken": "It is broken"},
                LOOKS, picture, about=lambda: ledger.PICTURE))

    def _picture(self, seen: dict[str, Any]) -> bytes | None:
        s = self.session
        if seen.get("menu") or not getattr(s.opt, "driver_images", False):
            return None
        path = s._latest_frame()
        return small_jpeg(s.dir / on_disk(s.dir, path)) if path else None

    def _note(self, turn: int, rows: list[M.Move], move: M.Move, choice: Choice, text: str, source: str,
              waited: float) -> None:
        s = self.session
        if source == "obvious":
            return self._log("choices.jsonl", {
                "turn": turn, "at": _now(), "chosen": move.key, "from": move.source, "source": source,
                "action": move.action, "text": move.text, "moves": len(rows), "tokens": 0, "cost_usd": 0.0,
                "error": None, "plan": self._plans})
        d = Decision(reply=choice.key, raw=json.dumps({"next": choice.key, "says": choice.says}),
                     usage={"input_tokens": choice.tokens}, cost_usd=choice.cost_usd,
                     latency_s=choice.latency_s, error=choice.error, prompt=text)
        s._account(d)
        best = sorted(choice.all.items(), key=lambda kv: -kv[1])[:5]
        s._append("driver_io.jsonl", {
            "turn": turn, "call": 0, "at": _now(), "source": source, "driver": self.minds.decision.provider,
            "model_id": self.minds.decision.model,
            "prompt": text + "\nMoves:\n" + "\n".join(f"- {m.key}: {m.text}" for m in rows),
            "screenshot": None, "raw": d.raw, "usage": d.usage, "cost_usd": d.cost_usd,
            "latency_s": round(d.latency_s, 3), "error": d.error, "valid": choice.key is not None})
        self._log("choices.jsonl", {
            "turn": turn, "at": _now(), "chosen": move.key, "from": move.source, "source": source,
            "action": move.action, "text": move.text, "sure": round(choice.sure, 3),
            "best": {k: round(v, 3) for k, v in best},
            "says": {k: round(v, 3) for k, v in choice.says.items()},
            "moves": len(rows), "tokens": choice.tokens, "cost_usd": choice.cost_usd,
            "latency_s": round(choice.latency_s, 3), "waited_s": round(waited, 3), "error": choice.error,
            "plan": self._plans})


# --- helpers without a session ---

def _now() -> str:
    return datetime.now(UTC).isoformat()


def ended(kind: str, result: dict[str, Any]) -> str:
    end = str(result.get("outcome") or "")
    if kind == "loot" and end == "done" and not result.get("took") and not result.get("searched"):
        return "not_reached" if result.get("not_reached") else "found_nothing"
    if kind == "ask" and end == "done" and result.get("told_before") and not any(
            result.get(k) for k in ("asked", "sold", "bought", "quest_news", "held_back")):
        return "nothing_new"
    return end


def _shop(menu: dict[str, Any]) -> bool:
    return bool(menu.get("barter") or menu.get("repair_service")) or menu.get("kind") == "dialogue" and any(
        r.get("label") in ("Barter", "Repair", market.SPELLS) for r in menu.get("options") or ())


def _counter(action: dict[str, Any], menu: dict[str, Any], allowed: M.Allowed,
             spell: str | None = None) -> dict[str, Any] | None:
    """The line of a merchant's talk that leads to this step, when it cannot be done before that."""
    if menu.get("kind") != "dialogue" or not (label := COUNTER.get(action["type"])) or allowed(action):
        return None
    rows = {r.get("label"): r for r in menu.get("options") or ()}
    return (rows.get(market.SPELLS) if spell else None) or rows.get(label)


def away(there: tuple[Any, bool, list[float]], here: tuple[Any, bool, list[float]]) -> bool:
    if there[1] or here[1]:
        return there[0] != here[0]
    return math.dist(there[2][:2], here[2][:2]) > FAR_OFF


def startled(before: dict[str, Any], now: dict[str, Any]) -> str | None:
    """What makes an answer to the question before worthless.

    A hit does when it comes out of nowhere. In a fight the question was about just that, the answer is a
    fifth of a second away, and to ask again takes a second or more: batch1_good_147 was hit three times over
    each of two questions, stood still for four seconds each time, and lost 374 health of 479."""
    if now.get("mode") != before.get("mode") or now.get("top_menu") != before.get("top_menu"):
        return MENU
    if now.get("cell_id") != before.get("cell_id") and P.is_interior(now) != P.is_interior(before):
        return "she is somewhere else"
    foes = [r for r in P.nearby_raw(before) if r.get("hostile")]
    hp, had, full = now.get("hp"), before.get("hp"), (now.get("possessions") or {}).get("max_hp") or 0
    if (isinstance(hp, (int, float)) and isinstance(had, (int, float))
            and had - hp > max(4.0, STARTLED * full) and all(r.get("dead") for r in foes)):
        return "she was hit"
    known = {r["ref"] for r in foes}
    if any(r.get("hostile") and not r.get("dead") and r["dist"] <= NEW_FOE and r["ref"] not in known
           for r in P.nearby_raw(now)):
        return "an enemy appeared"
    return None


def just_found(seen: dict[str, Any]) -> str | None:
    """What she has looked for a moment ago, when the list of it is before her."""
    end = ((seen.get("last") or {}).get("result") or {}).get("outcome")
    query = seen.get("survey_query")
    return str(query).casefold() if end == "searched" and query and seen.get("survey") else None


def _same_step(x: Step) -> str:
    """Two plans call the same thing by the same name, and one flies where the other one walks."""
    return f"go:{str(x.action.get('query')).casefold()}" if x.action["type"] in GOES else M.same(x.action)


def said(action: dict[str, Any]) -> str:
    rest = [k.replace("_", " ") if v is True else str(v) for k, v in action.items()
            if k not in ("type", "style") and v is not False]
    return " ".join([str(action.get("type")).replace("_", " "), *rest])


def read_plan(reply: Any) -> tuple[Plan, list[dict[str, Any]], str] | None:
    """(the plan, what to look up, the errand), or None when it is no plan. Steps out of reach are dropped."""
    if isinstance(reply, str):
        try:
            reply = json.loads(reply)
        except ValueError:
            return None
    if not isinstance(reply, dict) or not isinstance(reply.get("strategy"), str):
        return None
    steps = []
    for row in reply.get("steps") or ():
        action = row.get("action") if isinstance(row, dict) else None
        if isinstance(action, dict) and action.get("type") in STEPS:
            clean = {k: v for k, v in action.items() if v not in (None, "")}
            steps.append(Step(clean, " ".join(str(row.get("why") or "").split()[:24]),
                              needs=" ".join(str(row.get("needs") or "").split()[:8])))
    for i, step in enumerate(steps):
        # batch1_neutral_124 went into the chapel and out again, to ask somebody who stands before it.
        if step.action["type"] == "travel" and any(OUTSIDE.search(x.why) for x in steps[i:i + 2]):
            step.action.setdefault("outside", True)
    wants = [{k: v for k, v in w.items() if k in ("topic", "query") and v} for w in reply.get("look_up") or ()
             if isinstance(w, dict) and w.get("topic") in V3.TOPICS]
    goal = reply.get("goal") if isinstance(reply.get("goal"), str) else None
    raw_quest = reply.get("quest")
    quest = raw_quest.strip() if isinstance(raw_quest, str) and raw_quest.strip() else None
    return (Plan(" ".join(reply["strategy"].split()[:90]), steps[:MOST_STEPS], goal, quest=quest), wants,
            str(reply.get("errand") or ""))


def read_suspected_issue(reply: Any) -> dict[str, str] | None:
    """Extract optional `suspected_issue` reported inline by `PlannerMind` (`0` extra input tokens)."""
    if isinstance(reply, str):
        try:
            reply = json.loads(reply)
        except ValueError:
            return None
    if not isinstance(reply, dict):
        return None
    raw = reply.get("suspected_issue")
    if not isinstance(raw, dict):
        return None
    kind = str(raw.get("kind") or "").strip()
    summary = " ".join(str(raw.get("summary") or "").split())[:280]
    if kind not in ("engine_bug", "harness_or_ai_bug") or not summary:
        return None
    out = {"kind": kind, "summary": summary}
    if ref := " ".join(str(raw.get("ref") or "").split())[:80]:
        out["ref"] = ref
    return out


def small_jpeg(path: Any, width: int = 640) -> bytes | None:
    """The latest picture, small enough to send in no time. None while it is still being written."""
    from PIL import Image

    try:
        with Image.open(path) as im:
            im = im.convert("RGB")
            im.thumbnail((width, width))
            out = io.BytesIO()
            im.save(out, "JPEG", quality=70)
            return out.getvalue()
    except (OSError, SyntaxError, ValueError):
        return None


def odd(picture: bytes) -> bool:
    """Whether the colors of a missing texture (magenta) or mesh (yellow) are in the picture, or next to
    nothing is. Costs nothing, so it is done six times as often as asking the decision model."""
    from PIL import Image, ImageStat

    with Image.open(io.BytesIO(picture)) as im:
        im = im.convert("RGB").resize((160, 120))
    view = im.crop((0, 0, 160, 84))  # without the bars and the compass
    raw = view.tobytes()
    strange = sum(1 for r, g, b in zip(raw[::3], raw[1::3], raw[2::3], strict=True)
                  if r > 190 and (g < 70 and b > 190 or g > 170 and b < 50))
    return strange > 0.01 * len(raw) / 3 or max(ImageStat.Stat(view).stddev) < 2.0


def brief(seen: dict[str, Any], goal: str, plan: Plan | None, recent: list[dict[str, Any]], who: str = "",
          planned: bool = False) -> str:
    """The situation in half a page, for a choice in a fraction of a second. What the list of moves says
    already, such as who stands near, is not repeated. A note that some part of the harness adds to the
    observation gets here by itself.

    With a planner (`planned`) her whole goal stays out: he has read it, and his plan says what of it counts
    now. Her sheet and her goals were half of every request, also for a click on "Ok" (AI-549)."""
    def short(value: Any, most: int = MOST_WORDS) -> str:
        text = value if isinstance(value, str) else json.dumps(value, separators=(", ", ": "),
                                                              ensure_ascii=False).replace('"', "")
        return text if len(text) <= most else text[:most] + "..."

    def share(now: str, full: str) -> str:
        a, b = seen.get(now), seen.get(full)
        known = isinstance(a, (int, float)) and isinstance(b, (int, float))
        return f"{a:.0f} of {b:.0f}" if known else str(a)

    ahead = bool(plan and plan.open)
    lines = [f"WHO SHE IS: {who or short(goal, WHO)}" if planned else (
        f"WHO SHE IS AND WHAT SHE WANTS: {goal}")]
    if plan:
        superseded_only = not plan.open and any(x.state == "superseded" for x in plan.steps)
        if not superseded_only:
            lines.append(f"THE PLAN: {plan.strategy}")
        if past := [f"{said(x.action)} ({x.state})" for x in plan.steps if x.state in ("done", "failed")]:
            lines.append(f"STEPS BEHIND HER: {'; '.join(past)}")
        if plan.open:
            lines.append("STEPS AHEAD, IN ORDER: " + "; ".join(said(x.action) for x in plan.open))
    if not (planned and (ahead or seen.get("menu"))):
        if errand := (seen.get("your_errand") or {}).get("errand"):
            lines.append(f"HER ERRAND: {errand}")
        goals = seen.get("your_goals") or {}
        for row in [goals.get("working_on"), *(goals.get("open") or ())][:4]:
            if row:
                lines.append(f"GOAL {row['goal']}: {short(row.get('how') or '')}")
        if missing := (seen.get("readiness") or {}).get("missing"):
            lines.append(f"STILL MISSING: {short(missing)}")
    if told := [_line(r) for r in recent[-5:]]:
        lines.append("LATELY, OLDEST FIRST:\n" + "\n".join(f"- {t}" for t in told))
    if result := (seen.get("last") or {}).get("result"):
        lines.append(f"HOW THE LAST MOVE ENDED: {short(result, 450)}")
    body = seen.get("body") or {}
    lines.append(
        f"NOW: {seen.get('place') or 'the wilds'}{', indoors' if seen.get('interior') else ''}, "
        f"{seen.get('game_clock') or ''}. Health {share('hp', 'max_hp')}, magicka {share('mp', 'max_mp')}, "
        f"weight {share('carry_weight', 'carry_capacity')}"
        + "".join(f", {k.replace('_', ' ')}" for k in ("weapon_out", "sneaking", "swimming", "underwater")
                  if body.get(k)) + ".")
    fight = (seen.get("situation") or {}).get("exchange_forecast") or {}
    if foes := (seen.get("situation") or {}).get("hostiles"):
        lines.append(f"ENEMIES: {short(foes, 700)}")
        lines.append(f"IF SHE FIGHTS: {short(fight)}")
    if menu := seen.get("menu"):
        lines.append("THE OPEN MENU: " + short({k: v for k, v in menu.items() if k != "options"}, 700))
    if target := seen.get("target"):
        lines.append(f"IN FRONT OF HER: {short(target)}")
    lines += [f"{k.replace('_', ' ').upper()}: {short(v)}" for k, v in seen.items()
              if k not in SKIP and v not in (None, "", [], {}, False)]
    return "\n".join(lines)


def _line(row: dict[str, Any]) -> str:
    last = row.get("last") or {}
    result = last.get("result") or {}
    end = result.get("outcome") or row.get("stop_reason") or ""
    label = last.get("clicked_label")
    more = result.get("hint") or result.get("inventory_change") or ""
    more = more if isinstance(more, str) else json.dumps(more, separators=(",", ":")).replace('"', "")
    return (said(row.get("action") or {}) + (f" \"{label}\"" if label else "") + f": {end}"
            + (f" ({more[:150]})" if more else ""))
