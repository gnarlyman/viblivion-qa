"""What the characters did with the decision model at the wheel, for the All Sessions page.

"What for" said "choosing the next move" for nearly every call, which tells nobody anything. Each choice names
the action that came of it, and each step says how long it took. So the calls and the time played are told by
what the character was busy with.
"""

from __future__ import annotations

import json
import tempfile
import threading
import time
from collections import Counter
from collections.abc import Iterable, Iterator
from contextlib import suppress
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

    def _steps(self, size):
        # A first-time background backfill can encounter very large histories.
        # Never materialize an entire events file, or advance over a torn row.
        if size <= self.events.read_to:
            return
        try:
            with self.events.path.open("rb") as stream:
                stream.seek(self.events.read_to)
                while stream.tell() < size:
                    line = stream.readline(size - stream.tell())
                    if not line.endswith(b"\n"):
                        break
                    self.events.read_to += len(line)
                    yield from _lines(line.decode("utf-8", "replace"))
        except OSError:
            return

    def update(self) -> None:
        # A choice is written before its step, so the steps read after it hold every menu it needs.
        chosen, anew = self.choices.more()
        try:
            size = self.events.path.stat().st_size
        except OSError:
            size = self.events.read_to
        if anew or size < self.events.read_to:  # another run under the same name
            self.__init__(self.folder)
            chosen = self.choices.more()[0]
        for row in self._steps(size):
            turn, at, action = row.get("model_turn"), row.get("t_ms"), row.get("action")
            menu = ((row.get("model_obs") or {}).get("menu") or {}).get("kind")
            if isinstance(turn, int) and menu:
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


def _empty():
    return {what: Counter() for what in (*SHOWN, STAND_BY)}


def _contribution(session):
    return {k: Counter(calls=session.calls[k], tokens=session.tokens[k], usd=session.usd[k],
                       ms=session.ms[k]) for k in (*SHOWN, STAND_BY)}


def _signature(folder):
    result = []
    for path in (folder / "events.jsonl", folder / "situation" / "choices.jsonl"):
        try:
            st = path.stat()
            result.extend((st.st_mtime_ns, st.st_size))
        except OSError:
            result.extend((0, 0))
    return result


class Doings:
    """Keep exact all-time totals. Build missing history off the polling thread once.

    Finished runs need only a signature and six counters. Until the initial
    backfill completes, omit the breakdown rather than show partial totals.
    """

    FRESH = 5.0

    def __init__(self, root: Path) -> None:
        self.root = root
        self._sessions = {}
        self._pending = set()
        self._totals = _empty()
        self._finished = {}
        self._lock, self._told, self._at = threading.Lock(), None, 0.0
        self._working = False
        self._cache = root / "_cache" / "doings-v1.json"

    def summary(self, sessions: Iterable[str]) -> dict[str, dict[str, Any]] | None:
        """Newly charged sessions plus active runs with steps that need no model."""
        with self._lock:
            self._pending.update(name for name in sessions if name and Path(name).name == name
                                 and name not in (".", ".."))
            if self._working or (self._told is not None and time.monotonic() - self._at <= self.FRESH):
                return self._told
            names = self._pending | self._sessions.keys()
            self._pending.clear()
            if len(names) > 8 or sum(sum(_signature(self.root / n)[1::2]) for n in names
                                     if n not in self._sessions) > 256 * 1024:
                self._working = True
                threading.Thread(target=self._refresh, args=(names,), name="ai-doings", daemon=True).start()
                return self._told
            self._update(names)
            return self._told

    def _refresh(self, names):
        try:
            self._update(names)
        finally:
            with self._lock:
                self._working = False

    def _update(self, names):
        cached = {}
        if self._told is None and names:
            try:
                cached = json.loads(self._cache.read_bytes())
                if not isinstance(cached, dict):
                    cached = {}
            except (OSError, ValueError):
                pass
        changed = False
        for name in names:
            folder = self.root / name
            old = self._finished.pop(name, None)
            session = self._sessions.get(name)
            if old or session:
                previous = old["groups"] if old else _contribution(session)
                for k, total in self._totals.items():
                    total.subtract(previous[k])
            saved = old or cached.get(name)
            done = (folder / "result.json").is_file()
            if done and saved and saved.get("sig") == _signature(folder):
                groups = saved["groups"]
                self._finished[name] = saved
            else:
                session = session or _Session(folder)
                session.update()
                groups = _contribution(session)
                if done:
                    self._sessions.pop(name, None)
                    self._finished[name] = dict(sig=_signature(folder), groups=groups)
                    changed = True
                else:
                    self._sessions[name] = session
            for k, total in self._totals.items():
                total.update(groups[k])
        self._told = {k: dict(calls=t["calls"], tokens=t["tokens"], usd=round(t["usd"], 6),
                              played_s=round(t["ms"] / 1000)) for k, t in self._totals.items()}
        self._at = time.monotonic()
        if changed:
            tmp = None
            try:
                self._cache.parent.mkdir(parents=True, exist_ok=True)
                with tempfile.NamedTemporaryFile(dir=self._cache.parent, delete=False) as f:
                    tmp = Path(f.name)
                    f.write(json.dumps(self._finished).encode())
                tmp.replace(self._cache)
            except OSError:
                if tmp is not None:
                    with suppress(OSError):
                        tmp.unlink()
