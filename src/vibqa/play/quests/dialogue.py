"""A conversation consumes one observation per decision. Start a new cursor for each speaker."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass, replace
from typing import Any

from vibqa.play.results import ActionCause, ActionResult, ActionStatus, Retry, StateDelta
from vibqa.play.state import WorldSnapshot

_DIALOGUE, _PERSUASION = 1009, 1034
_BOXES = (1001, 1011)  # a message with its answers, and the notice of a quest or a lesson
_PAUSE, _TITLE = 1013, 1044
_TAB_CLOSES = (1002, 1008)  # the pack and a container: Escape would open the pause menu on top
TAB, ESCAPE = 0x0F, 0x01
# The game's own words: "Are you sure you want to load this game? All unsaved progress will be lost." and
# "Return to the main menu?  Unsaved data will be lost."
LEAVES_GAME = re.compile(r"\bload (?:this |a )?(?:game|save)|\bunsaved\b", re.I)
Observation = Mapping[str, Any]


@dataclass(frozen=True, slots=True)
class DialogueCursor:
    asked: frozenset[str] = frozenset()
    attempts: int = 0
    rounds: int = 0
    advances: int = 0
    closing: bool = False
    returning: bool = False


@dataclass(frozen=True, slots=True)
class DialogueStep:
    kind: str
    cursor: DialogueCursor
    tile: int | None = None
    topic: str = ""
    quest: str | None = None
    disposition: int | None = None
    result: ActionResult | None = None
    source_menu: int = _DIALOGUE


def _interrupted():
    return ActionResult(ActionStatus.INTERRUPTED, ActionCause.MENU, goal_met=False, retry=Retry.NOW)


def _tiles(obs):
    return [t for t in obs.get("menu_tiles") or () if t.get("v", True)]


def _unsafe(obs, *, persuasion=False, closed=False):
    top = obs.get("top_menu")
    if top != _DIALOGUE and not (persuasion and top == _PERSUASION):
        if not (closed and top == 0 and obs.get("mode") != 2):
            return True
    return _hijacked(obs)


def _hijacked(obs):
    if (
        obs.get("modal")
        or obs.get("load_confirm")
        or obs.get("LoadMenu")
        or obs.get("load_menu")
        or obs.get("menu_class") not in (None, 0, obs.get("top_menu"))
    ):
        return True
    # Every message box holds its text in a tile of this name. Over a conversation it is a box on top of it.
    names = {"confirm", "load_confirm", "LoadMenu"}
    if obs.get("top_menu") not in _BOXES:
        names.add("message_text")
    return any(t.get("n") in names or LEAVES_GAME.search(str(t.get("s", ""))) for t in _tiles(obs))


def _speaking(obs):
    return any(t.get("n") == "dialog_topics" and t.get("vt") == 1 for t in _tiles(obs))


def _topics(obs):
    if "topics" in obs:
        yield from obs["topics"] or ()
        return
    tiles = _tiles(obs)
    labels = {t["p"]: t.get("s") for t in tiles if t.get("n") == "topic_text" and "p" in t}
    for t in tiles:
        if t.get("tg") and t.get("li", -1) >= 0 and t.get("i") in labels:
            yield dict(t, label=labels[t["i"]], tile=t["i"])


def _key(label):
    return " ".join(label.casefold().split())


def _disposition(obs):
    score = obs.get("disposition")
    if type(score) is int:
        return score
    for t in _tiles(obs):
        if t.get("n") == "persuasion_disposition_text" and str(t.get("s")).isdigit():
            return int(t["s"])
    return None


@dataclass(frozen=True, slots=True)
class DialogueOwner:
    max_persuasion: int = 2
    max_topics: int = 24
    max_advances: int = 8

    @staticmethod
    def guard(obs: Observation, menu: Observation | None = None) -> DialogueStep | None:
        """Allow dialogue, and every message box that does not leave the running game: only a click on one
        of its answers closes a box, so whoever decides has to see them."""
        if obs.get("mode") == 1 and not obs.get("top_menu") and not _hijacked(obs):
            return None
        if obs.get("top_menu") in (*_BOXES, _DIALOGUE) and menu and not _hijacked(obs):
            text = " ".join(str(t) for t in menu.get("text") or ())
            if (
                menu.get("kind") in ("generic", "message")
                and menu.get("options")
                and not LEAVES_GAME.search(text)
            ):
                return None
        if _unsafe(obs) or (menu and menu.get("kind") not in (None, "dialogue")):
            return DialogueStep("cancel", DialogueCursor(), result=_interrupted())
        return None

    @staticmethod
    def refusal(obs: Observation, menu: Observation) -> int | None:
        """The answer that turns a message box down, or the button that leaves a menu: Tab does nothing in the
        pause menu and before a teacher of spells. On the title screen "Exit" would end the game."""
        top = obs.get("top_menu")
        if top in _BOXES:
            answers = ("no", "cancel")
        elif top == _PAUSE:
            answers = ("return",)
        else:
            answers = () if top == _TITLE or _hijacked(obs) else ("exit", "close")
        for option in menu.get("options") or ():
            if str(option.get("label")).casefold() in answers:
                return option["i"]
        return None

    @staticmethod
    def way_out(obs: Observation) -> int:
        """The key that leaves what came instead of a talk."""
        return TAB if obs.get("top_menu") in _TAB_CLOSES and not _hijacked(obs) else ESCAPE

    @staticmethod
    def free_round(obs: Observation) -> bool:
        return obs.get("free_round") in (True, 1)

    def plan(
        self, obs: Observation, snapshot: WorldSnapshot, cursor: DialogueCursor = DialogueCursor()
    ) -> DialogueStep:
        if _unsafe(obs, persuasion=cursor.attempts > 0) or cursor.closing:
            return DialogueStep("cancel", cursor, result=_interrupted())
        controls = {t["n"]: t["i"] for t in _tiles(obs) if t.get("tg") and "i" in t and "n" in t}
        score = _disposition(obs)
        if obs["top_menu"] == _PERSUASION:
            if cursor.returning:
                return DialogueStep("cancel", cursor, result=_interrupted())
            # Only free attempts are permitted. Never choose a bribe or a default response.
            if self.free_round(obs) and cursor.rounds < self.max_persuasion:
                return DialogueStep(
                    "persuade",
                    replace(cursor, rounds=cursor.rounds + 1),
                    disposition=score,
                    source_menu=_PERSUASION,
                )
            return DialogueStep(
                "return_dialogue",
                replace(cursor, attempts=self.max_persuasion, returning=True),
                controls.get("persuasion_exit_button"),
                source_menu=_PERSUASION,
            )
        if _speaking(obs) and not obs.get("greeting_only") and cursor.advances < self.max_advances:
            return DialogueStep(
                "advance", replace(cursor, advances=cursor.advances + 1), controls.get("dialog_text_layout")
            )
        candidates = []
        blocked = bool(obs.get("disposition_blocked"))
        if not (obs.get("greeting_only") or _speaking(obs)) and len(cursor.asked) < self.max_topics:
            for topic in _topics(obs):
                label = str(topic.get("label") or "").strip()
                key = _key(label)
                if not key or key in cursor.asked or topic.get("asked") or topic.get("hidden"):
                    continue
                threshold = topic.get("min_disposition")
                if topic.get("disposition_blocked") or (
                    threshold is not None and score is not None and score < threshold
                ):
                    blocked = True
                    continue
                if topic.get("disabled"):
                    continue
                quest = topic.get("quest")
                if quest:
                    quest = str(quest).upper().removeprefix("0X").zfill(8)
                active = bool(quest and quest == snapshot.active_quest)
                relevant = bool(active or topic.get("quest_relevant") or quest)
                priority = (not active, not relevant, not topic.get("new"), topic.get("li", 0), key)
                candidates.append((priority, label, quest, topic.get("tile")))
            if candidates:
                _, label, quest, tile = min(candidates, key=lambda row: row[0])
                updated = replace(cursor, asked=cursor.asked | {_key(label)}, advances=0)
                return DialogueStep("ask", updated, tile, label, quest)
            if (
                blocked
                and cursor.attempts < self.max_persuasion
                and ("dialog_persuade" in controls or obs.get("can_persuade"))
            ):
                return DialogueStep(
                    "persuade",
                    replace(cursor, attempts=cursor.attempts + 1),
                    controls.get("dialog_persuade"),
                    disposition=score,
                )
        return DialogueStep("close", replace(cursor, closing=True), controls.get("dialog_goodbye"))

    def settle(
        self, obs: Observation, before: WorldSnapshot, after: WorldSnapshot, step: DialogueStep | None = None
    ) -> ActionResult:
        """An observed stage change, reply, disposition gain or close verifies the corresponding step."""
        if step and step.result:
            return step.result
        kind = step.kind if step else "ask"
        if _unsafe(obs, persuasion=kind == "persuade", closed=True):
            return _interrupted()
        form = (step.quest if step else None) or before.active_quest or after.active_quest
        old = next((q for q in before.quests or () if q.quest == form), None)
        new = next((q for q in after.quests or () if q.quest == form), None)
        stage = None
        if old and new and old.stage is not None and new.stage is not None and new.stage != old.stage:
            stage = (form, old.stage, new.stage)
        completed = bool(old and new and old.completed is False and new.completed is True)
        top = obs["top_menu"]
        start = step.source_menu if step else _DIALOGUE
        effect = StateDelta(quest=stage, menu=(start, top) if top != start else None)
        if kind == "close":
            met = top == 0
        elif kind == "advance":
            met = not _speaking(obs)
        elif kind == "return_dialogue":
            met = top == _DIALOGUE
        elif kind == "persuade":
            score = _disposition(obs)
            met = step.disposition is not None and score is not None and score > step.disposition
        else:
            replied = bool(step and step.topic and _key(obs.get("last_topic") or "") == _key(step.topic))
            started = bool(new and not old and before.quests_complete and before.quests is not None)
            met = bool(stage or completed or started or replied or (step and _speaking(obs)))
        return ActionResult(
            ActionStatus.DONE if met else ActionStatus.FAILED,
            ActionCause.NONE if met else ActionCause.UNCONFIRMED,
            effect,
            goal_met=met,
        )
