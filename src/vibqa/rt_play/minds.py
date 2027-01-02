"""The two models of `rt-play`: one that chooses at once, and one that plans while the game goes on (AI-526).

`DecisionMind` picks from a list of moves. With Gemini Decision 2 that takes about a fifth of a second and no
output tokens, and the same request answers yes-or-no questions such as whether the plan still holds.
`PlannerMind` (Sonnet) reads the journal, the goals and the surroundings, and writes the next steps. Nobody
waits for it: the character plays on with what she has, and the plan is taken over when it is there.

`RtMinds` is what a `PlaySession` holds as its driver. It never answers a turn itself.
"""

from __future__ import annotations

import json
import tempfile
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, get_args

import httpx

from vibqa.play import drivers
from vibqa.play import v3 as V3
from vibqa.play.brain import (
    Approach,
    PlannerRequest,
    PlanStep,
    VisualDiagnosis,
    build_vision_prompt,
    parse_visual_diagnosis,
)
from vibqa.play.codex_driver import CodexCliDriver
from vibqa.play.drivers import ClaudeCliDriver, Decision, DecisionRequest
from vibqa.play.session import sessions_root
from vibqa.play.situation_v1.context import PREPARATION_PROMPT
from vibqa.rt_play import commitment, ledger
from vibqa.rt_play.providers import image_blocks, ordered_frames

# Models that answer without writing: where, the name of the key, and how a text and a picture are sent.
APIS = {
    "gemini-decision": ("https://generativelanguage.googleapis.com/v1beta/decisions", "GEMINI_API_KEY"),
    "openai-decision": ("https://api.openai.com/v1/decisions", "OPENAI_API_KEY"),
}
USD = 0.10 / 1_000_000  # an input token, the same at both
ANSWER_S = 5.0  # seconds for one request
TRIES = 2
PLAN_S = 60.0
PLAN_TOKENS = 3000  # for a planner that is asked through an API
KEY = "next"
MOST_STEPS = 8
OFFLINE = "heuristic-soak"  # the provider without a model: always the first move
# What a step of the plan may be. Clicks, turns and everything else that needs the live view is left out. So
# is "protect": it needs an enemy close by, and then it is a move at hand. 18 of 26 did nothing (AI-678).
STEPS = ("travel", "survey", "fast_travel", "ask", "wait_hour", "loot", "gather", "brew", "repair",
         "practice", "spar", "sell", "buy", "heal", "attack", "follow", "sit", "listen", "charm", "go_to",
         "recover_magicka", "stash", "drink", "drop", "wear", "cast", "carry")


@dataclass(slots=True)
class Choice:
    key: str | None
    sure: float = 0.0  # the probability it gave this move
    all: dict[str, float] = field(default_factory=dict)
    says: dict[str, float] = field(default_factory=dict)  # yes-or-no questions: how sure of yes
    tokens: int = 0
    cost_usd: float | None = 0.0
    latency_s: float = 0.0
    error: str | None = None


class DecisionMind:
    """Chooses one of the moves. Never raises: `error` says why there is no answer."""

    def __init__(self, provider: str, model: str, *, key: str = "", effort: str = "low",
                 write: Callable[..., tuple[str, dict[str, int]]] | None = None,
                 http: httpx.Client | None = None, ledger_at: Path | None = None) -> None:
        self.provider, self.model, self.effort = provider, model, effort
        self.ledger_at, self.session = ledger_at, None  # whose calls these are: nobody's are a test
        self._key, self._write = key, write
        self._http = http or httpx.Client(timeout=ANSWER_S)

    def choose(self, text: str, moves: dict[str, str], asks: dict[str, str] | None = None,
               image: bytes | None = None, about: Callable[[], str] | None = None,
               *, frames: Sequence[bytes] = ()) -> Choice:
        """`about` tells once the answer is there what it was for."""
        if not moves:
            return Choice(None, error="nothing to choose from")
        if len(moves) == 1 or self.provider == OFFLINE:
            return Choice(next(iter(moves)), sure=1.0)
        began, last = time.monotonic(), "no answer"
        for attempt in range(TRIES):
            try:
                out = (self._answered if self.provider in APIS else self._written)(
                    text, moves, asks or {}, ordered_frames(frames, image), about)
                out.latency_s = time.monotonic() - began
                return out
            except httpx.HTTPStatusError as exc:
                last = f"http {exc.response.status_code}: {exc.response.text[:160]}"
                if exc.response.status_code not in (408, 429) and exc.response.status_code < 500:
                    break
            except Exception as exc:  # noqa: BLE001 - the character plays on without an answer
                last = f"{type(exc).__name__}: {exc}"[:200]
            if attempt + 1 < TRIES:
                time.sleep(0.2)
        return Choice(None, latency_s=time.monotonic() - began, error=last, cost_usd=0.0)

    def _answered(self, text: str, moves: dict[str, str], asks: dict[str, str],
                  frames: Sequence[bytes], about: Callable[[], str] | None = None) -> Choice:
        url, _ = APIS[self.provider]
        began = time.monotonic()
        google = self.provider == "gemini-decision"
        blocks: list[dict[str, Any]] = [{"type": "text" if google else "input_text", "text": text}]
        blocks.extend(image_blocks(self.provider, frames))
        questions = {KEY: {"type": "choice", "instructions": CHOOSE, "criteria": moves},
                     **{k: {"type": "noul", "instructions": v} for k, v in asks.items()}}
        headers = {"x-goog-api-key": self._key} if google else {"Authorization": f"Bearer {self._key}"}
        reply = self._http.post(url, headers=headers,
                                json={"model": self.model, "input": blocks, "questions": questions})
        reply.raise_for_status()
        doc = reply.json()
        usage = doc.get("usage") or {}
        tokens = int(usage.get("total_input_tokens") or usage.get("input_tokens") or 0)
        usd = round(tokens * USD, 7)
        # Before the answer is looked at: a useless one has been paid for as well.
        ledger.note(self.ledger_at, provider=self.provider, model=self.model, session=self.session,
                    about=about() if about else ledger.CHOICE if self.session else ledger.TEST, tokens=tokens,
                    usd=usd, latency_s=time.monotonic() - began, moves=len(moves))
        answers = doc.get("answers") or {}
        odds = {str(k): float(v) for k, v in ((answers.get(KEY) or {}).get("probabilities") or {}).items()
                if k in moves}
        key = max(odds, key=lambda k: odds[k]) if odds else (answers.get(KEY) or {}).get("choice")
        if key not in moves:
            raise ValueError(f"the answer names no move: {str(key)[:60]}")
        says = {k: float(v) for k in asks
                if isinstance(v := (answers.get(k) or {}).get("noul"), (int, float))}
        return Choice(key, odds.get(key, 1.0), odds, says, tokens, usd)

    def _written(self, text: str, moves: dict[str, str], asks: dict[str, str],
                 frames: Sequence[bytes], *_: Any) -> Choice:
        """A model that writes: the same questions as text, one JSON object back."""
        if self._write is None:
            raise RuntimeError(f"{self.provider} cannot be asked")
        prompt = "\n".join([
            text, "", CHOOSE, "Moves:", *(f"- {k}: {v}" for k, v in moves.items()),
            *(["Also answer, 0 for no to 1 for yes:", *(f"- {k}: {v}" for k, v in asks.items())]
              if asks else []),
            f'Reply with one JSON object only: {{"{KEY}": "<a move>"'
            + "".join(f', "{k}": 0.0' for k in asks) + "}"])
        raw, usage = self._write(self.provider, self.model, prompt, effort=self.effort,
                                 **({"frames": frames} if frames else {}))
        doc = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        key = str(doc.get(KEY))
        if key not in moves:
            raise ValueError(f"the answer names no move: {key[:60]}")
        says = {k: float(doc[k]) for k in asks if isinstance(doc.get(k), (int, float))}
        return Choice(key, 1.0, {}, says, int(usage.get("input_tokens") or 0), None)

    def close(self) -> None:
        self._http.close()


CHOOSE = (
    "Choose the move that brings this character nearer to what she wants. First stay alive: with little "
    "health left and an enemy close, heal, protect yourself or get away. Then the plan: take its next step "
    "when it can be done now. Finish what is under way before starting something else. Whatever she does "
    "suits her moral compass, which stands with who she is: good brings evil down, evil the good. In a talk, "
    "accept such quests, hear people out and leave when nothing new is left. In a menu, do what she opened "
    "it for and close it. Do not repeat a move that has just failed or changed nothing."
)

PLANNER = """\
You plan for a character who plays The Elder Scrolls IV: Oblivion by herself, in a test of the game.

The game never waits for you. A fast decision model picks her next move from a list several times a minute. It
sees her surroundings, your `strategy` and your `steps`. It cannot write, look things up or remember. You see
the journal, her goals, her readiness and what happened lately, and you give it the larger aim. When your
answer arrives she has played on for ten seconds or so. So write steps that stay right: names of people,
places and things, never "the door on the left".

`strategy`: at most 70 words for the decision model: what she is after now and why, what to answer in the talk
or menu that is coming, what to leave alone, and how to handle local blockers without abandoning the quest.
`steps`: the next 2 to 8 moves in order, each one an action she can carry out, with `why` (at most 20 words).
A step that waits for a menu, such as `sell`, comes after the step that opens it.
`needs`, with a step: the name of the one thing she must carry for it to make sense, such as the stone that
she is to bring to somebody. Without that thing the step is left out.
`look_up`: at most 3 things to read, when you lack a fact. The answers are in `looked_up` when you plan again:
after your steps, or at once when you leave `steps` empty because she can begin nothing before you know.
`who`: in your first answer, at most 45 words that the decision model reads before every choice, in place of
her goals: who she is, how she fights and heals, what she never does.
`errand` and `goal`: see below.
`quest`: the title of the quest that the steps serve, as her log writes it. Always name it while
`quest_under_way` or `expedition` holds; leave it out for chores only when no quest holds her.
`quest_under_way`, where you see it, is the quest she is on. Stay with it until its journal entry moves or a
verified `leaves` reason proves she must pause it. A failed step is no reason to abandon the quest: when a
plan or route fails, write a better plan for the same quest using `expedition.untried_ways` (considering
`way_left` vs `way_back_later`). `"unreachable"` is for the harness to prove, not for you to conclude from
one failed step. Optional `aside` side jobs (`repair`, `loot`, `gather`, `brew`, `buy`, `sell`, `heal`,
`recover_magicka`) inside a quest plan skip cleanly if unavailable without failing the quest plan. When the
quest has to wait for an hour of the day, use `wait_hour`.
`leaves` (optional, null or omitted while staying with the quest/expedition): required whenever `steps` or
`goal` leave `quest_under_way` or exit an active `expedition` region (`fast_travel`, town `stash`, or travel
outside the site). Pass `{"reason": "journal" | "needs_thing" | "needs_hour" | "too_strong" |
"no_way_left" | "compass", "about": "<item, ref, hour, or fact>"}`; the harness verifies it against game
data and refuses unverified departures.
`quests_on_hold`, where present, lists quests or leads she already put aside because something is
missing; plans for them are refused until `wait_until` changes. While open quests wait in
`quests_on_hold`, take `fresh_leads_first` (or `ask` unasked people for work) first instead of cycling
back to held quests.

Actions for `steps`:
- `travel {"query"}` goes to a person, a thing, a building or a place by its name, through doors and over
  the map, and asks a person once there. Ask for the last place, not for the first door. There is no quest
  marker to follow: name what the journal says the quest is after now ("Focus Crystal", not the title). The
  title of a quest works only where its log says `travel with query`. With
  `"on_foot": true` she walks, for a quest that sends her along a road, unless it is very far. With
  `"past_enemies": true` she runs on past enemies and drinks healing potions on the way, for when time presses
  or a fight cannot be won. They may come after her. So to get away name a place outside or a town, never one
  deeper in: there are more of them there. With `"outside": true` she stops before the door of a building and
  stays out, for somebody or something in front of it. Without it she goes in. A bed, rented or free:
  `"query": "bed"`. To rent one, `ask` the innkeeper with `"topic": "Bed"` first and say yes. Never write a
  separate step to activate a lift switch: `travel` or `go_to` to the destination above or below calls and
  rides the lift automatically, and toggling a switch manually sends an arrived lift away.
- `fast_travel {"query"}` leaves the building and goes to a town or place she has found before.
- `survey {"query"}` looks for a thing, a kind of thing or a person near and far ("bed", "Glow Dust").
- `ask {"query"}` goes to a person by name and asks about everything. With `ref` instead it is somebody
  listed in `nearby`. Always say whom. With `"topic"` she says only that line of their list. `follow {"ref"}`,
  `charm {"ref"}`, `sit {"ref"}`, `attack {"ref", "style": "tactical"}`, `go_to {"ref"}` also take a ref
  from there. `attack {"query", "style": "tactical"}` goes to a person by name and attacks them, though they
  mean her no harm: only for an evil character, and only when a quest is about their death or to draw the Dark
  Brotherhood, with nobody looking on. `carry {"ref"}` takes hold of a thing whose row says `carry_it` and
  holds it into every place around it that waits for it, one after the other.
- `wait_hour {"until"}` waits until that hour of the day, 0 to 23. `listen` hears a scene out.
  `listen {"unseen": true}` does it crouched, for people who must not notice her: she waits up to an hour of
  the game for them to speak. They are often late: listen again before you give the night up. First a step to
  a place near where they meet, within 13 m and out of their sight. No `ask` and no `travel` to those people
  before: they would see her.
  `listen {"endure": true}` stands still and takes the blows, for a trial in which she must not strike back,
  or stays beside a teacher under water for a trial of breath while renewing her breathing magic.
  Be healthy and at the place first. It ends when the journal moves on, or at a third of her health.
- `loot`, `gather`, `brew`, `repair`, `practice`, `spar`, `heal` and `recover_magicka` take no
  arguments.
- With Armorer 75 or more, `repair` away from a smith brings gear to 125 percent: a blade hits an eighth
  harder, armor protects a quarter better, and both last longer in a fight. A smith stops at 100.
- `sell` and `buy` work in an open Barter menu. `buy {"item"}` also learns a spell, by its name, from a mage
  who sells it.
- `drink {"query"}` drinks one potion she carries, by its name or by what it does: "Cure Disease" when she is
  ill, "Water Breathing" right before a dive. For health use `heal`. Invisibility ends as soon as she opens a
  door, strikes, casts, or takes or uses anything: drink it on the far side of the door, not before it.
  It also eats one ingredient, by its exact name, for a quest that wants it eaten.
- `drop {"item"}` puts one thing she carries, by its name, on the ground where she stands: for a quest that
  wants it left somewhere. First the step that goes to that exact place.
- `wear {"item"}` puts on or takes in hand one thing she carries, by its name: for a quest that wants it worn
  or wielded, such as an amulet to sleep with. Make it a step of its own before the step that needs it.
  Ordinary armor and weapons she changes by herself, and she puts her sigil stones on them by herself too.
  Do not write wear before attack for a quest weapon or arrow that kills in one hit: attack equips the blade
  or bow and arrow by itself and puts her weapon back afterward.
- `cast {"item"}` (or `cast {"item", "ref"}` with a live person's `ref` from `nearby` when a quest gave
  her a spell meant for other people) casts a spell or power that a quest gave her to use, one of her
  own spells or powers that works on herself, or reads a carried scroll that works on herself or by
  script, or casts a spell or scroll that opens the lock before her, by its name, when a lock needs it,
  somebody asks to see it, or `guide` says so. When casting a quest spell on people will provoke a
  guard to arrest her at once, tell `strategy` to choose going to jail rather than paying the fine:
  going to jail is fine, while paying the fine takes her away and can fail the quest. Everything else
  she casts by herself.
- `stash` takes no arguments: she goes to the nearest storage-ready home or guild container in `your_stash`
  and puts in what `would_go_in`. A walk there alone puts nothing away. Each city's house keeps its own
  stored gear tracked in `your_stash`, and bedroom-furnished houses provide a free legal `"bed"`. When
  `your_stash` names something `first`, a chest here waits for that thing, and `stash` puts it in.
- One house with storage is enough: do not buy another house once `your_homes` already has one with
  `has_storage: true`, and never spend gold on cosmetic furnishings (dining, sitting, wall hangings,
  study, kitchen). Open house-furnishing quests at stage 20 are optional and do not bind you. If you
  bought an unfurnished house (`stage_state == "visit_first"`), go inside it once (`travel` to its owned
  name in `your_homes`) to reach stage 20 before buying its `Storage Area`; the merchant's shop is NOT
  your house.
`guide` in what you see says what each open quest wants now. Follow it, also when it says why somebody will
not come along or talk yet. `look_up` tells more:
it takes {"topic", "query"} with the topics journal (the title of a quest), guide (a quest or place),
jobs, supplies, trade, inventory, spells, completed.

Her moral compass is for life. Choose the quests and the ways to do them that suit it. A theft that it allows
is done by `travel` with the title of the quest, which takes the thing while nobody sees.

The quest comes first, whatever the quest is. While its next step lies in this building or this town, take
that step before you leave, also for gear, gains or readiness: she would only have to come back. `ask` wins
people over by itself, with persuasion, a Charm and gold. Never put it off for the sake of a level.
An enemy left behind is no unfinished business. Do not repeat a
step that `recent` shows failing: find out why, or go another way about it. When she is `stalled`, change the
way, not the aim.
`suspected_issue` (optional, leave out or null when play is normal): only when `recent`, `journal` or `nearby`
proves a clear contradiction (for example an NPC refusing a quest topic despite meeting disposition, a missing
quest item after its trigger, or a door/script failing three times), report `{"kind": "engine_bug" |
"harness_or_ai_bug", "summary": "<one factual sentence>", "ref": "<FormID or NPC/place>"}` while still
choosing a sensible workaround in `steps`.
""" + PREPARATION_PROMPT.replace("With every\n    reply, put in `goal`", "Put in `goal`")

_LEAVES_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "reason": {"type": "string", "enum": list(commitment.LEAVE_REASONS)},
        "about": {"type": "string"},
    },
    "required": ["reason", "about"],
    "additionalProperties": False,
}

PLAN_SCHEMA: dict[str, Any] = {
    "type": "object",
    "properties": {
        "strategy": {"type": "string"},
        "who": {"type": "string"},
        "steps": {"type": "array", "items": {
            "type": "object",
            "properties": {
                "action": {
                    "type": "object",
                    "properties": {
                        "type": {"type": "string", "enum": list(STEPS)},
                        **{k: {"type": "string"} for k in ("query", "ref", "style", "item", "topic")},
                        "until": {"type": "integer"},
                        "count": {"type": "integer"},
                        **{k: {"type": "boolean"} for k in (*V3.WALKS, "unseen", "endure")},
                    },
                    "required": ["type"],
                    "additionalProperties": False,
                },
                "needs": {"type": "string"},
                "why": {"type": "string"},
            },
            "required": ["action", "why"],
            "additionalProperties": False,
        }},
        "look_up": {"type": "array", "items": {
            "type": "object",
            "properties": {"topic": {"type": "string", "enum": list(V3.TOPICS)}, "query": {"type": "string"}},
            "required": ["topic"],
            "additionalProperties": False,
        }},
        "errand": {"type": "string"},
        "quest": {"type": "string"},
        "goal": {"type": "string"},
        "leaves": {"anyOf": [_LEAVES_SCHEMA, {"type": "null"}]},
        "suspected_issue": {
            "type": "object",
            "properties": {
                "kind": {"type": "string", "enum": ["engine_bug", "harness_or_ai_bug"]},
                "summary": {"type": "string"},
                "ref": {"type": "string"},
            },
            "required": ["kind", "summary"],
            "additionalProperties": False,
        },
    },
    "required": ["strategy", "steps"],
    "additionalProperties": False,
}


# Which fields go together in a step, for a planner whose reply is held to a closed schema.
SHAPES: tuple[tuple[tuple[str, ...], tuple[str, ...]], ...] = (
    ((), ("ask", "listen", "loot", "gather", "brew", "repair", "practice", "spar", "sell", "heal",
          "recover_magicka", "stash")),
    (("query",), ("travel", "fast_travel", "survey", "ask", "drink")),
    (("query", "topic"), ("ask",)),
    (("ref", "topic"), ("ask",)),
    (("query", "on_foot"), ("travel",)),
    (("query", "past_enemies"), ("travel",)),
    (("query", "outside"), ("travel",)),
    (("ref",), ("ask", "follow", "charm", "sit", "go_to", "loot", "carry")),
    (("ref", "style"), ("attack",)),
    (("query", "style"), ("attack",)),
    (("item", "count"), ("buy",)),
    (("item",), ("drop", "wear", "cast")),
    (("item", "ref"), ("cast",)),
    (("until",), ("wait_hour",)),
    (("unseen",), ("listen",)),
    (("endure",), ("listen",)),
)


def closed_plan() -> dict[str, Any]:
    """`PLAN_SCHEMA` with one shape for each kind of step, and the steps last."""
    whole = PLAN_SCHEMA["properties"]
    step = whole["steps"]["items"]
    fields = step["properties"]["action"]["properties"]
    actions = [
        {
            "type": "object",
            "required": ["type", *keys],
            "properties": {
                "type": {"type": "string", "enum": list(kinds)},
                **{k: fields[k] for k in keys},
            },
            "additionalProperties": False,
        }
        for keys, kinds in SHAPES
    ]
    steps = {"type": "array", "items": {**step, "properties": {**step["properties"],
                                                               "action": {"anyOf": actions}}}}
    top_props = {
        k: (_LEAVES_SCHEMA if k == "leaves" else v)
        for k, v in whole.items()
        if k != "steps"
    }
    return {**PLAN_SCHEMA, "properties": {**top_props, "steps": steps}}


class PlannerMind:
    """Writes a plan. Slow, and called from its own thread."""

    supports_cancel = True

    def __init__(self, provider: str, model: str, *, effort: str = "low", workdir: Path | None = None,
                 write: Callable[..., tuple[str, dict[str, int]]] | None = None,
                 driver: Any = None) -> None:
        self.provider, self.model, self.effort, self._write = provider, model, effort, write
        cli = {"claude-cli": ClaudeCliDriver, "codex-cli": CodexCliDriver}.get(provider)
        if cli is CodexCliDriver and workdir is None:
            workdir = Path(tempfile.mkdtemp(prefix="vibqa_plan_"))
        self._driver = driver or (cli(
            model, PLANNER, timeout_s=PLAN_S, workdir=workdir, effort=effort or None,
            schema=closed_plan() if cli is CodexCliDriver else PLAN_SCHEMA) if cli else None)

    def plan(self, goal: str, recent: list[dict[str, Any]], strategy: str, seen: dict[str, Any],
             turn: int, *, cancel: Callable[[], bool] | None = None) -> Decision:
        request = DecisionRequest(goal_text=goal, rules_text=PLANNER, recent=recent, note=strategy,
                                  observation=seen, turn=turn,
                                  **({"cancel": cancel} if cancel is not None else {}))
        return self._driver.decide(request) if self._driver is not None else self._written(
            PLANNER, PLAN_SCHEMA, request)

    def once(self, rules: str, schema: dict[str, Any], request: DecisionRequest) -> Decision:
        """One question that is not about the plan."""
        return drivers.once(self._driver, rules, schema, request) if self._driver is not None else (
            self._written(rules, schema, request))

    def _written(self, rules: str, schema: dict[str, Any], request: DecisionRequest) -> Decision:
        prompt = drivers.user_prompt(request)
        began = time.monotonic()
        try:
            if self._write is None:
                raise RuntimeError(f"{self.provider} cannot plan")
            raw, usage = self._write(
                self.provider, self.model, f"{rules}\nReply with one JSON object of this shape: "
                f"{json.dumps(schema, separators=(',', ':'))}\n\n{prompt}", effort=self.effort,
                max_tokens=PLAN_TOKENS)
            reply = json.loads(raw[raw.index("{"):raw.rindex("}") + 1])
        except Exception as exc:  # noqa: BLE001 - she plays on without a plan
            return Decision(reply=None, error=f"{type(exc).__name__}: {exc}"[:200], prompt=prompt,
                            latency_s=time.monotonic() - began)
        return Decision(reply=reply, raw=raw, usage=usage, cost_usd=None, prompt=prompt,
                        latency_s=time.monotonic() - began)


def _visual_reply(mind: PlannerMind | DecisionMind, request: PlannerRequest):
    """Reduce input only on an explicit model capability rejection, never on a generic API failure."""
    try:
        raw, usage = mind._write(mind.provider, mind.model, build_vision_prompt(request),
                                 effort=mind.effort, max_tokens=PLAN_TOKENS, frames=request.frames)
        return raw, usage, bool(request.frames) and not usage.get("text_only")
    except httpx.HTTPStatusError as exc:
        if exc.response.status_code not in (400, 422) or not request.frames:
            raise
        message = exc.response.text[:1024].lower()
        if len(request.frames) > 1 and any(s in message for s in (
            "only one image", "only supports one image", "at most 1 image",
            "multiple images are not supported"
        )):
            frames = request.frames[-1:]
        elif any(s in message for s in (
            "does not support images", "does not support image input", "image inputs are not supported"
        )):
            frames = ()
        else:
            raise
    return _visual_reply(mind, replace(request, frames=frames))


class RtMinds:
    """The driver of an `rt-play` session: both models, and the name they are recorded under."""

    name = "rt-play"

    def __init__(self, decision: DecisionMind, planner: PlannerMind | None) -> None:
        self.decision, self.planner = decision, planner
        self.model = f"{decision.model or decision.provider}" + (f" + {planner.model}" if planner else "")
        self.effort = planner.effort if planner else None

    def diagnose_visually(
        self, request: PlannerRequest
    ) -> tuple[VisualDiagnosis | None, tuple[PlanStep, ...]]:
        """Call on the planner worker. No frames, invalid answers or unavailable models yield no plan."""
        if not request.frames:
            return None, ()
        mind = self.planner or self.decision
        blocked = request.blocked
        previous = blocked.approach if blocked else None
        if mind.provider in APIS:
            # Choice-only endpoints cannot generate a diagnosis. Offer navigation tactics
            # and an explicit abstention without inventing a cause or a new destination.
            if not blocked or blocked.action not in ("walk", "travel", "go_to"):
                return None, ()
            moves = {a: a.replace("_", " ") for a in get_args(Approach) if a != previous}
            moves["unknown"] = "No safe change is visible"
            choice = self.decision.choose(
                f"Choose a different safe route from these views, oldest first. {request.goal}\n"
                f"{request.failure_summary or blocked.summary()}", moves, frames=request.frames,
                about=lambda: ledger.PICTURE)
            if choice.key in get_args(Approach) and choice.key in moves:
                return None, (PlanStep(blocked.action, "nav", blocked.target, approach=choice.key),)
            return None, ()
        if mind.provider in (OFFLINE, "jev-api") or mind.model.startswith("typesafe/jev") or not mind._write:
            return None, ()
        began = time.monotonic()
        try:
            raw, usage, visual = _visual_reply(mind, request)
            ledger.note(self.decision.ledger_at, provider=mind.provider, model=mind.model,
                        session=self.decision.session, about=ledger.PICTURE, usd=None,
                        tokens=int(usage.get("input_tokens") or 0), latency_s=time.monotonic() - began)
            diagnosis = parse_visual_diagnosis(raw, previous_approach=previous)
        except Exception:  # Provider failures and invalid diagnoses must never issue game inputs.
            return None, ()
        return (diagnosis if visual else None), diagnosis.steps

    def told(self) -> dict[str, Any]:
        """For the manifest."""
        return {"decision_provider": self.decision.provider, "decision_model": self.decision.model,
                "planner_provider": self.planner.provider if self.planner else "off",
                "planner_model": self.planner.model if self.planner else ""}

    def decide(self, request: DecisionRequest) -> Decision:
        raise RuntimeError("rt-play chooses in its own loop (vibqa.rt_play.pilot)")


Minds = RtMinds


def make(cfg: Any, *, decision_provider: str, decision_model: str = "", planner_provider: str = "off",
         planner_model: str = "", decision_effort: str = "low", planner_effort: str = "low",
         workdir: Path | None = None) -> RtMinds:
    """The two models by the provider IDs of `vibqa rt-play providers`."""
    from vibqa.rt_play.providers import (
        PROVIDERS_BY_ID,
        ProviderExecutor,
        provider_readiness,
        resolve_api_key,
    )

    if decision_provider == "jev-api" and not resolve_api_key(cfg, "TYPESAFE_API_KEY"):
        decision_provider, decision_model = "openrouter", "typesafe/jev-latest"
    for provider in (decision_provider, planner_provider):
        if provider in PROVIDERS_BY_ID and not (ready := provider_readiness(cfg, provider))["ready"]:
            raise ValueError(f"{PROVIDERS_BY_ID[provider].label}: {ready['reason']}")
    spec = PROVIDERS_BY_ID[decision_provider]
    key = resolve_api_key(cfg, APIS[decision_provider][1]) if decision_provider in APIS else ""
    decision = DecisionMind(decision_provider, decision_model or spec.default_decision_model, key=key,
                            effort=decision_effort, write=ProviderExecutor(cfg)._generate_json_text,
                            ledger_at=sessions_root(cfg) / ledger.NAME)
    if planner_provider == "same":
        planner_provider, planner_model = decision_provider, planner_model or decision.model
    if planner_provider in ("", "off", OFFLINE, *APIS):  # these cannot write a plan
        return RtMinds(decision, None)
    return RtMinds(decision, PlannerMind(
        planner_provider, planner_model or PROVIDERS_BY_ID[planner_provider].default_planner_model,
        effort=planner_effort, workdir=workdir,
        write=ProviderExecutor(cfg, timeout_s=PLAN_S)._generate_json_text))
