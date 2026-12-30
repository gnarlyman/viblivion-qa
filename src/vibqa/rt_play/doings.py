"""What the characters did with the decision model at the wheel, for the All Sessions page.

"What for" said "choosing the next move" for nearly every call, which tells nobody anything. Each choice names
the action that came of it, and each step says how long it took. So the calls and the time played are told by
what the character was busy with.
"""

from __future__ import annotations

import json
import threading
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from pathlib import Path
from typing import Any

from .ledger import Tail

EXPLORE, FIGHT, TALK, GATHER, WORK, STAND_BY = "explore", "fight", "talk", "gather", "work", "stand_by"
SHOWN = (EXPLORE, FIGHT, TALK, GATHER, WORK)
_ACTIONS = {
    FIGHT: ("attack", "retreat", "evade", "heal", "protect", "recover_magicka", "drink", "yield"),
    TALK: ("ask", "listen", "charm", "cast"),
    GATHER: ("loot", "gather", "drop", "wear", "stash"),
    WORK: ("practice", "spar", "brew", "repair", "enchant", "sell", "buy", "wait_hour", "set_hours",
           "set_quantity", "name_character", "bind_hotkey", "carry"),
    STAND_BY: ("wait", "stand"),
}
_OF = {action: group for group, actions in _ACTIONS.items() for action in actions}
_MENUS = {"dialogue": TALK, "persuasion": TALK, "container": GATHER, "lockpick": GATHER,
          None: EXPLORE, "message": EXPLORE, "book": EXPLORE, "map": EXPLORE}


def group(action: str | None, menu: str | None) -> str:
    """What a step belongs to. A click belongs to the menu it was made in; what is left is getting about."""
    if action in ("menu_select", "press"):
        return _MENUS.get(menu, WORK)  # her pack, a level gained, the alchemy table
    return _OF.get(action or "", EXPLORE)


def _lines(text: str) -> Iterator[dict[str, Any]]:
    for line in text.splitlines():
        try:
            row = json.loads(line)
        except ValueError:
            continue
        if isinstance(row, dict):
            yield row


class _Session:
    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.choices = Tail(folder / "situation" / "choices.jsonl")
        self.events = Tail(folder / "events.jsonl")
        self.calls: Counter[str] = Counter()
        self.tokens: Counter[str] = Counter()
        self.usd: Counter[str] = Counter()
        self.ms: Counter[str] = Counter()
        self.menus: dict[int, str | None] = {}  # the menu that was open after a turn
        self.at: float | None = None

    def update(self) -> None:
        # A choice is written before its step, so the steps read after it hold every menu it needs.
        (chosen, anew), (steps, afresh) = self.choices.more(), self.events.more()
        if anew or afresh:  # another run under the same name
            self.__init__(self.folder)
            chosen, steps = self.choices.more()[0], self.events.more()[0]
        for row in _lines(steps):
            turn, at, action = row.get("model_turn"), row.get("t_ms"), row.get("action")
            menu = ((row.get("model_obs") or {}).get("menu") or {}).get("kind")
            if isinstance(turn, int):
                self.menus[turn] = menu
            if not isinstance(action, dict) or at is None:
                continue
            if self.at is not None and at > self.at:
                self.ms[group(action.get("type"), self._menu_before(turn))] += at - self.at
            self.at = at
        for row in _lines(chosen):
            if row.get("tokens"):  # the others needed no model
                what = group((row.get("action") or {}).get("type"), self._menu_before(row.get("turn")))
                self.calls[what] += 1
                self.tokens[what] += int(row["tokens"])
                self.usd[what] += row.get("cost_usd") or 0.0

    def _menu_before(self, turn: Any) -> str | None:
        return self.menus.get(turn - 1) if isinstance(turn, int) else None


class Doings:
    """Over all sessions. The page asks often, so files are read on from where they were, at most every
    `FRESH` seconds."""

    FRESH = 5.0

    def __init__(self, root: Path) -> None:
        self.root = root
        self._sessions: dict[str, _Session] = {}
        self._lock, self._told, self._at = threading.Lock(), None, 0.0

    def summary(self, sessions: Iterable[str]) -> dict[str, dict[str, Any]]:
        """Each group with its calls, tokens, cost and the time played."""
        with self._lock:
            if self._told is None or time.monotonic() - self._at > self.FRESH:
                for name in sessions:
                    if name not in self._sessions:
                        self._sessions[name] = _Session(self.root / name)
                    self._sessions[name].update()
                self._told = {what: self._sum(what) for what in (*SHOWN, STAND_BY)}
                self._at = time.monotonic()
            return self._told

    def _sum(self, what: str) -> dict[str, Any]:
        own = self._sessions.values()
        return {"calls": sum(s.calls[what] for s in own), "tokens": sum(s.tokens[what] for s in own),
                "usd": round(sum(s.usd[what] for s in own), 6),
                "played_s": round(sum(s.ms[what] for s in own) / 1000)}
