"""Drivers that choose one action per turn (spec section 8).

A driver sees only the DecisionRequest (goal text, fixed rules, recent turn summaries, its own note,
the model-facing observation and an optional screenshot). It never sees the shim observation, the
goal's private identities or the judge. Its reply is validated by the session, not here.
"""

from __future__ import annotations

import base64
import copy
import json
import os
import shutil
import subprocess
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

from vibqa.play.protocol import REPLY_SCHEMA

RECENT_TURNS = 8
MODEL_DRIVERS = ("claude-cli", "codex-cli", "openai-compatible", "deepseek")
# Those, and the two models of `rt-play` (rt_play.minds), which are no driver anybody can choose by itself.
PLAYED_BY_MODEL = (*MODEL_DRIVERS, "rt-play")
# Drivers backed by ChatDriver and its OpenAI/DeepSeek-compatible Chat Completions evidence format.
CHAT_DRIVERS = ("openai-compatible", "deepseek")


@dataclass(slots=True)
class DecisionRequest:
    goal_text: str
    rules_text: str
    recent: list[dict[str, Any]]
    note: str
    observation: dict[str, Any]
    turn: int
    repair_error: str | None = None
    cancel: Callable[[], bool] = field(default=lambda: False)
    screenshot: Path | None = None
    deadline: float | None = None

    def time_left(self, timeout_s: float) -> float:
        if self.deadline is None:
            return timeout_s
        return max(0.0, min(timeout_s, self.deadline - time.monotonic()))


@dataclass(slots=True)
class Decision:
    reply: Any  # parsed reply object (or a raw string the session will reject)
    raw: str = ""
    usage: dict[str, Any] = field(default_factory=dict)
    cost_usd: float | None = 0.0
    latency_s: float = 0.0
    source: str = "model"  # model | mock | external
    error: str | None = None  # transport error (no reply)
    prompt: str = ""
    model_id: str | None = None


class Driver(Protocol):
    name: str
    model: str

    def decide(self, request: DecisionRequest) -> Decision: ...


def user_prompt(request: DecisionRequest) -> str:
    """The stateless per-turn user prompt: goal, recent turns, note, observation (and a repair note)."""
    parts = [
        f"Goal: {request.goal_text}",
        "Recent turns (oldest first): " + json.dumps(request.recent, separators=(",", ":")),
        "Your note from last turn: " + json.dumps(request.note),
        "Observation: " + json.dumps(request.observation, separators=(",", ":")),
    ]
    if request.repair_error:
        parts.append(
            "Your previous reply was rejected: "
            + request.repair_error
            + ". Reply again with one valid JSON object."
        )
    return "\n".join(parts)


# ---- mock ----


class MockDriver:
    """Deterministic plans for transport tests and controls (no model)."""

    def __init__(
        self,
        plan: str,
        *,
        fixed_list: list[dict[str, Any]] | None = None,
        no_activate: bool = False,
        inner: Driver | None = None,
        scan_step_deg: float = -30.0,
    ) -> None:
        if plan not in (
            "noop",
            "fixed_list",
            "scan_then_activate",
            "stale",
            "bad_replies",
            "goto_door",
            "go_fish",
            "venerable_vintage",
        ):
            raise ValueError(f"unknown mock plan {plan!r}")
        if plan == "fixed_list" and fixed_list is None:
            raise ValueError("fixed_list needs a list of replies (--mock-file)")
        if plan == "stale" and inner is None:
            raise ValueError("stale wraps another driver")
        self.plan = plan
        self.fixed = list(fixed_list or [])
        self.no_activate = no_activate
        self.inner = inner
        self.scan_step = scan_step_deg
        self.name = "mock"
        self.model = f"mock:{plan}" if inner is None else f"mock:stale({inner.model})"
        self._i = 0
        self._first_obs: dict[str, Any] | None = None
        self._scanned = 0.0
        self._fish = _GoFishBot()
        self._wine = _WineBot()

    def decide(self, request: DecisionRequest) -> Decision:
        t0 = time.monotonic()
        reply = self._reply(request)
        if isinstance(reply, Decision):
            return reply
        return Decision(
            reply=reply,
            raw=json.dumps(reply) if not isinstance(reply, str) else reply,
            latency_s=time.monotonic() - t0,
            source="mock",
            prompt=user_prompt(request),
        )

    def _reply(self, request: DecisionRequest) -> Any:
        obs = request.observation
        if self.plan == "noop":
            return {"action": {"type": "wait", "ms": 500}, "why": "noop"}
        if self.plan == "fixed_list":
            if self._i >= len(self.fixed):
                return {"action": {"type": "done", "claim": "fixed list finished"}, "why": "end of list"}
            r = self.fixed[self._i]
            self._i += 1
            return r
        if self.plan == "bad_replies":
            bad = [
                "{not json",
                {"action": {"type": "look", "yaw_deg": 999}, "why": "out of range"},
                {"action": {"type": "teleport"}, "why": "unknown action"},
            ]
            r = bad[self._i % len(bad)]
            self._i += 1
            return r
        if self.plan == "stale":
            if self._first_obs is None:
                self._first_obs = obs
            assert self.inner is not None
            stale = DecisionRequest(
                goal_text=request.goal_text,
                rules_text=request.rules_text,
                recent=[],
                note="",
                observation=self._first_obs,
                turn=request.turn,
                repair_error=request.repair_error,
                cancel=request.cancel,
                deadline=request.deadline,
            )
            d = self.inner.decide(stale)
            d.source = "model"
            return d
        if self.plan == "go_fish":
            return self._fish.reply(obs)
        if self.plan == "venerable_vintage":
            return self._wine.reply(obs)
        if self.plan == "goto_door":
            # Senses v2 bot (spec 14.6 control 2): go_to the nearest DOOR in nearby, activate it once it
            # is the target, then done once outside. No model.
            if obs.get("cell") and obs.get("interior") is False:
                return {"action": {"type": "done", "claim": "outside"}, "why": "exterior cell"}
            tgt = obs.get("target") or {}
            if obs.get("mode") == "game" and tgt.get("type") == "DOOR":
                if self.no_activate:
                    return {
                        "action": {"type": "wait", "ms": 250},
                        "why": "door is target; activation disabled",
                    }
                return {"action": {"type": "activate"}, "why": "door under crosshair"}
            doors = [n for n in obs.get("nearby") or [] if n.get("type") == "DOOR"]
            if not doors or self._i >= 6:
                return {"action": {"type": "give_up", "reason": "no door reached"}, "why": "bot"}
            self._i += 1
            return {"action": {"type": "go_to", "ref": doors[0]["ref"]}, "why": "nearest door"}
        # scan_then_activate: turn until the target type is DOOR, then activate.
        tgt = obs.get("target") or {}
        if obs.get("mode") == "game" and tgt.get("type") == "DOOR":
            if self.no_activate:
                return {"action": {"type": "wait", "ms": 250}, "why": "door found; activation disabled"}
            return {"action": {"type": "activate"}, "why": "door under crosshair"}
        if obs.get("cell") and obs.get("interior") is False:
            return {"action": {"type": "done", "claim": "outside"}, "why": "exterior cell"}
        if self._scanned >= 720.0:
            return {"action": {"type": "give_up", "reason": "no door in two full turns"}, "why": "scanned"}
        self._scanned += abs(self.scan_step)
        return {
            "action": {"type": "look", "yaw_deg": self.scan_step, "stop_on_target": True},
            "why": "scanning",
        }


FORGIVE = 2


class _GoFishBot:
    """Senses v3 control for the go_fish goal (spec section 16): the quest done by rules over the model-facing
    observation alone (names and labels a player reads; no private goal data). It shows that the actions
    suffice; a model has to find the same steps from the goal text, what it hears and the journal."""

    QUEST = "Go Fish"
    SCALES = "Rumare Slaughterfish Scales"
    REWARD = "Jewel of the Rumare"
    GIVER = "Aelwin Merowald"
    TOPICS = ("About those scales...", "How can I help?")

    def __init__(self) -> None:
        self.accepted = False
        self.looted: set[str] = set()
        self.trying: str | None = None
        self.tries: dict[str, int] = {}
        self.fails: dict[str, int] = {}  # attacks on a ref that ended without a kill
        self.idle = 0  # go_to marker -> already_here in a row
        self.forgiven: dict[str, int] = {}  # second chances given to a skipped ref

    @staticmethod
    def _act(action: dict[str, Any], why: str) -> dict[str, Any]:
        return {"action": action, "why": why}

    def reply(self, obs: dict[str, Any]) -> dict[str, Any]:
        inv = obs.get("inventory") or {}
        scales = int(inv.get(self.SCALES) or 0)
        if inv.get(self.REWARD):
            return self._act({"type": "done", "claim": "reward received"}, "the reward is in the inventory")
        menu = obs.get("menu")
        if menu:
            return self._menu(obs, menu, scales)
        quest = (obs.get("quest") or {}).get("name")
        near = obs.get("nearby") or []
        tgt = (obs.get("target") or {}).get("ref")
        giver = next((n for n in near if n.get("name") == self.GIVER), None)
        if quest != self.QUEST and not scales:
            if self.accepted:
                return self._act({"type": "press", "key": "map"}, "make the new quest active in the journal")
            if giver is not None:
                if tgt == giver["ref"]:
                    return self._act({"type": "activate"}, "talk to him")
                return self._act({"type": "go_to", "ref": giver["ref"]}, "walk to him")
            door = next((n for n in near if n.get("type") == "DOOR"), None)
            if obs.get("interior") and door is not None:
                if tgt == door["ref"]:
                    return self._act({"type": "activate"}, "go outside")
                return self._act({"type": "go_to", "ref": door["ref"]}, "walk to the door")
            return self._act({"type": "give_up", "reason": "no way to the quest giver"}, "bot")
        last0 = obs.get("last") or {}
        if (last0.get("result") or {}).get("outcome") == "at_door" and (obs.get("target") or {}).get(
            "type"
        ) == "DOOR":
            return self._act({"type": "activate"}, "the marker is behind this door: go through")
        if scales >= 12 and giver is not None:
            if tgt == giver["ref"]:
                return self._act({"type": "activate"}, "hand in the scales")
            return self._act({"type": "go_to", "ref": giver["ref"]}, "back to the quest giver")
        body = obs.get("body") or {}
        if isinstance(body.get("breath_pct"), int) and body["breath_pct"] < 35:
            return self._act({"type": "surface"}, "air")
        last = obs.get("last") or {}
        if last.get("action") == "attack" and (last.get("result") or {}).get("outcome") in (
            "timeout",
            "stuck",
        ):
            r = str(last.get("ref"))
            self.fails[r] = self.fails.get(r, 0) + 1
        # Idle at the marker with only skipped fish around (X3_bot5 waited 40 turns by a fish it had given
        # up on, the marker's own target): give them another chance.
        if last.get("action") == "go_to" and (last.get("result") or {}).get("outcome") == "already_here":
            self.idle += 1
            # At most FORGIVE times per fish: X3_walk_full1 retried one stranded behind a rock for 90 turns.
            again = [r for r in self.fails if self.forgiven.get(r, 0) < FORGIVE]
            if self.idle >= 2 and again:
                for r in again:
                    del self.fails[r]
                    self.forgiven[r] = self.forgiven.get(r, 0) + 1
                self.idle = 0
        else:
            self.idle = 0
        fish = [
            n
            for n in near
            if self.fails.get(n["ref"], 0) < 3
            if n.get("type") == "CREA"
            and not n.get("dead")
            and n["dist"] < 900
            and (n.get("hostile") or "Slaughterfish" in str(n.get("name")))
        ]
        if fish and scales < 12:
            return self._act({"type": "attack", "ref": fish[0]["ref"]}, "kill it for its scales")
        # Anything hostile close by stops travel (go_to ends with hostile_near): fight it off first.
        attackers = [
            n
            for n in near
            if n.get("hostile")
            and not n.get("dead")
            and n["dist"] < 600
            and n.get("type") in ("CREA", "NPC_")
            and self.fails.get(n["ref"], 0) < 3
        ]
        if attackers:
            return self._act({"type": "attack", "ref": attackers[0]["ref"]}, "it is attacking me")
        corpses = [
            n
            for n in near
            if n.get("type") == "CREA" and n.get("dead") and n["dist"] < 1500 and n["ref"] not in self.looted
        ]
        if corpses and scales < 12:
            ref = corpses[0]["ref"]
            if tgt == ref:
                self.trying = ref
                self.tries[ref] = self.tries.get(ref, 0) + 1
                if self.tries[ref] >= 5:
                    self.looted.add(ref)
                return self._act({"type": "activate"}, "search the body")
            return self._act({"type": "go_to", "ref": ref}, "walk to the body")
        if obs.get("compass"):
            return self._act({"type": "go_to", "marker": 0}, "follow the quest marker")
        return self._act({"type": "wait", "ms": 3000}, "let the quest update")

    def _menu(self, obs: dict[str, Any], menu: dict[str, Any], scales: int) -> dict[str, Any]:
        labels = [o.get("label") for o in menu.get("options") or []]

        def pick(label: str, why: str) -> dict[str, Any]:
            return self._act({"type": "menu_select", "option": labels.index(label)}, why)

        kind = menu.get("kind")
        if kind == "dialogue":
            for t in self.TOPICS:
                if t in labels:
                    if t == self.TOPICS[0] and not scales:
                        self.accepted = True
                    return pick(t, "ask about the task")
            if "Goodbye" in labels:
                return pick("Goodbye", "nothing more to say")
        elif kind == "container":
            if "Take All" in labels:
                if self.trying:
                    self.looted.add(self.trying)
                return pick("Take All", "take the scales")
        elif kind == "map":
            if (obs.get("quest") or {}).get("name") == self.QUEST:
                return self._act({"type": "press", "key": "tab"}, "quest is active")
            if self.QUEST in labels:
                return pick(self.QUEST, "make it the active quest")
            if "Current quests tab" in labels:
                return pick("Current quests tab", "list my quests")
        elif labels and kind in ("message", "generic"):
            return self._act({"type": "menu_select", "option": 0}, "dismiss the message")
        return self._act({"type": "press", "key": "tab"}, "close the menu")


class _WineBot:
    """Senses v3 control for the venerable_vintage goal (SQ08 "A Venerable Vintage"): out of the Weye house,
    into the Wawnet Inn, talk to Nerussa, ask about Wine (she takes the quest, stage 20), ask about Wine again
    (with six bottles she buys them: stage 100, 1000 gold), say goodbye. Rules over the model-facing
    observation alone (names a player reads: nearby names, the load door's `Door to <place>`, topic labels,
    the inventory counts); no private goal data. Interior routing in the inn is go_to's (skills.py)."""

    GIVER = "Nerussa"
    INN = "Wawnet Inn"
    TOPIC = "Wine"
    WINE = "Shadowbanish Wine"
    GOLD = "Gold"
    REWARD_GOLD = 1000
    MAX_TOPIC_ASKS = 3  # Wine twice is the quest; one spare in case a line is cut short
    MAX_GO_TO = 8  # go_to calls on one ref before the bot gives up on it

    def __init__(self) -> None:
        self.gold0: int | None = None
        self.asks = 0
        self.entered_inn = False
        self.goes: dict[str, int] = {}

    @staticmethod
    def _act(action: dict[str, Any], why: str) -> dict[str, Any]:
        return {"action": action, "why": why}

    def paid(self, obs: dict[str, Any]) -> bool:
        inv = obs.get("inventory") or {}
        gold = inv.get(self.GOLD)
        return (
            self.gold0 is not None
            and isinstance(gold, int)
            and gold - self.gold0 >= self.REWARD_GOLD
            and not inv.get(self.WINE)
        )

    def _go(self, ref: str, why: str) -> dict[str, Any]:
        self.goes[ref] = self.goes.get(ref, 0) + 1
        if self.goes[ref] > self.MAX_GO_TO:
            return self._act({"type": "give_up", "reason": f"could not reach {ref}"}, "bot")
        return self._act({"type": "go_to", "ref": ref}, why)

    def reply(self, obs: dict[str, Any]) -> dict[str, Any]:
        inv = obs.get("inventory") or {}
        if self.gold0 is None and isinstance(inv.get(self.GOLD), int):
            self.gold0 = int(inv[self.GOLD])
        menu = obs.get("menu")
        if menu:
            return self._menu(obs, menu)
        if self.paid(obs):
            return self._act({"type": "done", "claim": "Nerussa paid for the six bottles"}, "gold received")
        near = obs.get("nearby") or []
        tgt = (obs.get("target") or {}).get("ref")
        giver = next((n for n in near if n.get("name") == self.GIVER), None)
        if giver is not None:
            if tgt == giver["ref"]:
                return self._act({"type": "activate"}, "talk to her")
            return self._go(giver["ref"], "walk to her")
        doors = [n for n in near if n.get("type") == "DOOR"]
        inn_door = next((n for n in doors if self.INN in str(n.get("name") or "")), None)
        if inn_door is not None and not (obs.get("interior") and self.entered_inn):
            if tgt == inn_door["ref"]:
                self.entered_inn = True
                return self._act({"type": "activate"}, "go into the inn")
            return self._go(inn_door["ref"], "walk to the inn door")
        if obs.get("interior") and self.entered_inn:
            return self._act({"type": "give_up", "reason": "Nerussa is not in sight in the inn"}, "bot")
        if obs.get("interior") and doors:
            door = doors[0]
            if tgt == door["ref"]:
                return self._act({"type": "activate"}, "go outside")
            return self._go(door["ref"], "walk to the door")
        return self._act({"type": "give_up", "reason": "no way to the inn"}, "bot")

    def _menu(self, obs: dict[str, Any], menu: dict[str, Any]) -> dict[str, Any]:
        labels = [o.get("label") for o in menu.get("options") or []]

        def pick(label: str, why: str) -> dict[str, Any]:
            return self._act({"type": "menu_select", "option": labels.index(label)}, why)

        kind = menu.get("kind")
        if kind == "dialogue":
            if not self.paid(obs) and self.TOPIC in labels and self.asks < self.MAX_TOPIC_ASKS:
                self.asks += 1
                return pick(self.TOPIC, "ask her about wine" if self.asks == 1 else "offer her the bottles")
            if "Goodbye" in labels:
                return pick("Goodbye", "nothing more to say")
        elif labels and kind in ("message", "generic"):
            return self._act({"type": "menu_select", "option": 0}, "dismiss the message")
        return self._act({"type": "press", "key": "tab"}, "close the menu")


# ---- external ----


class ExternalDriver:
    """Writes pending_<turn>_<call>.json and waits for `vibqa play act` to supply the matching
    reply_<turn>_<call>.json. Every file is created once under a fresh name and read in place: nothing is
    renamed over or deleted, so a reader never breaks the session (AI-3)."""

    def __init__(self, session_dir: Path, *, poll_s: float = 0.2) -> None:
        self.dir = Path(session_dir)
        self.poll_s = poll_s
        self.name = "external"
        self.model = "external"
        self.calls = 0

    def decide(self, request: DecisionRequest) -> Decision:
        t0 = time.monotonic()
        pending = {
            "turn": request.turn,
            "goal": request.goal_text,
            "rules": request.rules_text,
            "recent": request.recent,
            "note": request.note,
            "observation": request.observation,
            "repair_error": request.repair_error,
            "reply_with": f"vibqa play act {self.dir.name} '<json>'",
        }
        self.calls += 1
        key = f"{request.turn:04d}_{self.calls:03d}"
        pending["key"] = key
        pending["reply_with"] = f"vibqa play act {self.dir.name} '<json>'"
        create_new(self.dir / f"pending_{key}.json", json.dumps(pending, indent=1))
        reply_path = self.dir / f"reply_{key}.json"
        retries = 0
        while True:
            delay = self.poll_s
            if reply_path.is_file():
                try:
                    raw = reply_path.read_text(encoding="utf-8")
                    break
                except PermissionError:
                    # Windows can briefly deny reads after a file appears under its final name.
                    if retries >= 5:
                        raise
                    retries += 1
                    delay = 0.02 * retries
            if request.cancel():
                return Decision(
                    reply=None, error="cancelled", source="external", latency_s=time.monotonic() - t0
                )
            time.sleep(delay)
        try:
            reply: Any = json.loads(raw)
        except json.JSONDecodeError:
            reply = raw
        return Decision(
            reply=reply,
            raw=raw,
            source="external",
            latency_s=time.monotonic() - t0,
            prompt=user_prompt(request),
        )


def create_new(p: Path, text: str) -> None:
    """Write `p` under a name nothing holds yet: tmp, then a rename that fails if `p` exists. The file
    appears whole, and no existing file is replaced."""
    tmp = p.with_name(p.name + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    os.rename(tmp, p)


def open_external_request(session_dir: Path) -> dict[str, Any] | None:
    """The newest pending_<key>.json without its reply_<key>.json, or None."""
    d = Path(session_dir)
    for p in sorted(d.glob("pending_*.json"), reverse=True):
        key = p.stem[len("pending_") :]
        if not (d / f"reply_{key}.json").exists():
            try:
                doc = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                return None
            return doc if isinstance(doc, dict) else None
        return None  # the newest request is answered: nothing is waiting
    return None


def write_external_reply(session_dir: Path, key: str, text: str) -> Path:
    """`vibqa play act`: hand one reply to the waiting request `key` (pending_<key>.json)."""
    p = Path(session_dir) / f"reply_{key}.json"
    create_new(p, text)
    return p


# ---- claude-cli ----


def find_claude_exe() -> Path | None:
    """The Claude Code executable. On Windows `claude` is a .cmd wrapper that would re-quote arguments, so
    prefer the npm package's claude.exe next to it."""
    w = shutil.which("claude")
    if not w:
        return None
    p = Path(w)
    if p.suffix.lower() in (".cmd", ".ps1", ".bat", ""):
        cand = p.parent / "node_modules" / "@anthropic-ai" / "claude-code" / "bin" / "claude.exe"
        if cand.is_file():
            return cand
    return p


def _child_env() -> dict[str, str]:
    # Inherit the login, not the parent Claude Code session's identity.
    drop = ("CLAUDECODE", "CLAUDE_CODE_", "CLAUDE_PID")
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(drop)}
    # No turn reads what the last one cached beyond the fixed rules, and those are read every few seconds. An
    # entry kept for an hour costs twice the input to write, one kept for five minutes a quarter more.
    return {**env, "FORCE_PROMPT_CACHING_5M": "1"}


def _image_input(prompt: str, image_data: str) -> str:
    """One SDK user-message line on stdin. Keep this separate from the text logged as the prompt."""
    return (
        json.dumps(
            {
                "type": "user",
                "message": {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": prompt},
                        {
                            "type": "image",
                            "source": {"type": "base64", "media_type": "image/png", "data": image_data},
                        },
                    ],
                },
                "parent_tool_use_id": None,
            },
            separators=(",", ":"),
        )
        + "\n"
    )


def _image_result(stream: str, image_data: str) -> str:
    # Only the result is logged. Other events may contain an echo of the user message.
    for line in reversed(stream.splitlines()):
        try:
            doc = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(doc, dict) and doc.get("type") == "result":
            return line.replace(image_data, "[image omitted]")
    return ""


def once(driver: Any, rules: str, schema: dict[str, Any], request: DecisionRequest) -> Decision:
    """One question of another kind to the model that plays, such as who a new character is."""
    if ask := getattr(driver, "once", None):  # the planner of rt-play
        return ask(rules, schema, request)
    if driver.name in CHAT_DRIVERS:
        other = copy.copy(driver)
        other.rules = f"{rules}\nReturn just one object matching this JSON Schema.\n" + json.dumps(
            schema, separators=(",", ":"))
        return other.decide(request)
    if driver.workdir:
        driver.workdir.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix="once_", dir=driver.workdir))
    return type(driver)(driver.model, rules, timeout_s=driver.timeout_s, workdir=folder, exe=driver.exe,
                        effort=driver.effort, schema=schema).decide(request)


class ClaudeCliDriver:
    """One `claude -p` subprocess per turn, stateless prompts, structured output (spec section 8).

    Flags differ from the spec's list where the CLI requires it (see docs/AI_PLAY_POC_SPEC.md section 8):
    `--disallowedTools "*"` also denies the structured-output tool, so built-in tools are removed with
    `--tools ""` instead; structured output takes two model turns, so `--max-turns 2`; and
    `--setting-sources ""` keeps user and project settings and memory files out of the model's context.
    """

    def __init__(
        self,
        model: str,
        rules_text: str,
        *,
        timeout_s: float = 120.0,
        workdir: Path | None = None,
        exe: Path | None = None,
        schema: dict[str, Any] | None = None,
        effort: str | None = None,
    ) -> None:
        self.model = model
        self.schema = schema or REPLY_SCHEMA
        self.rules = rules_text
        self.timeout_s = float(timeout_s)
        self.workdir = Path(workdir) if workdir else None
        self.exe = exe or find_claude_exe()
        self.effort = effort or None
        self.name = "claude-cli"
        self._rules_file: Path | None = None

    def rules_file(self) -> Path:
        """The rules go in a file: on the command line they pass Windows' 32 KB limit (WinError 206)."""
        if self._rules_file is None or not self._rules_file.is_file():
            folder = self.workdir or Path(tempfile.mkdtemp(prefix="vibqa_claude_"))
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / "system_prompt.txt"
            path.write_text(self.rules, encoding="utf-8", newline="\n")
            self._rules_file = path
        return self._rules_file

    def command(self, *, image: bool = False) -> list[str]:
        if self.exe is None:
            raise FileNotFoundError("claude CLI not found on PATH")
        return [
            str(self.exe),
            "-p",
            "--model",
            self.model,
            *(["--effort", self.effort] if self.effort else []),
            "--system-prompt-file",
            str(self.rules_file()),
            "--tools",
            "",
            "--setting-sources",
            "",
            "--max-turns",
            "2",
            "--json-schema",
            json.dumps(self.schema, separators=(",", ":")),
            "--output-format",
            "stream-json" if image else "json",
            "--no-session-persistence",
            *(["--input-format", "stream-json", "--verbose", "--strict-mcp-config"] if image else []),
        ]

    def decide(self, request: DecisionRequest) -> Decision:
        prompt = user_prompt(request)
        t0 = time.monotonic()
        image_data = None
        stdin = prompt
        if request.screenshot is not None:
            try:
                data = request.screenshot.read_bytes()
            except OSError:
                return Decision(
                    reply=None, error="screenshot_unreadable", latency_s=time.monotonic() - t0, prompt=prompt
                )
            if not data.startswith(b"\x89PNG\r\n\x1a\n"):
                return Decision(
                    reply=None, error="screenshot_not_png", latency_s=time.monotonic() - t0, prompt=prompt
                )
            image_data = base64.b64encode(data).decode("ascii")
            stdin = _image_input(prompt, image_data)
        if self.workdir is not None:
            self.workdir.mkdir(parents=True, exist_ok=True)
        try:
            res = subprocess.run(
                self.command(image=image_data is not None),
                input=stdin,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
                env=_child_env(),
                cwd=str(self.workdir) if self.workdir else None,
                timeout=request.time_left(self.timeout_s),
            )
        except subprocess.TimeoutExpired:
            return Decision(
                reply=None, error="driver_timeout", latency_s=time.monotonic() - t0, prompt=prompt
            )
        except OSError as exc:
            return Decision(
                reply=None, error=f"launch_failed: {exc}", latency_s=time.monotonic() - t0, prompt=prompt
            )
        lat = time.monotonic() - t0
        raw = res.stdout or ""
        if image_data is not None:
            raw = _image_result(raw, image_data)
            if not raw:
                return Decision(
                    reply=None,
                    error=f"missing stream result rc={res.returncode}",
                    latency_s=lat,
                    prompt=prompt,
                )
        try:
            doc = json.loads(raw)
        except json.JSONDecodeError:
            return Decision(
                reply=raw,
                raw=raw,
                latency_s=lat,
                prompt=prompt,
                error=None if raw.strip() else f"empty output rc={res.returncode}: {res.stderr[:300]}",
            )
        usage = doc.get("usage") or {}
        cost = float(doc.get("total_cost_usd") or 0.0)
        if doc.get("is_error") or "structured_output" not in doc:
            return Decision(
                reply=doc.get("result"),
                raw=raw,
                usage=usage,
                cost_usd=cost,
                latency_s=lat,
                prompt=prompt,
                error=f"cli_error: {doc.get('subtype')} {doc.get('errors') or ''}".strip(),
            )
        return Decision(
            reply=doc["structured_output"], raw=raw, usage=usage, cost_usd=cost, latency_s=lat, prompt=prompt
        )
