"""One running game for many sessions of a character (AI-880).

A player who dies loads a save and plays on in the same game. A session used to quit the game instead, so
neither a load in a running game nor hours in one process was ever tested. Now a session that is over parks
its game: the shim holds it still, and lets the next session take it over. That one loads the save it begins
from through the game's own menus, in a mailbox of its own, and then starts at turn 0 as every session does.
A new build, another shim or a crash still means a new process. Newer code of the harness does not: what the
two sides must agree on is HANDOVER_VERSION.
"""

from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from vibqa.crash_dumps import is_crash_exit_code
from vibqa.play import protocol as P
from vibqa.play import store
from vibqa.procinfo import probe_process
from vibqa.sandbox import safe_remove_sandbox

# What the note on a parked game (`game.json`) and the shim's own (`parked.json`, its `v`) mean, and how a
# save is loaded in it. Raise it when older and newer code could not go on in the same game.
HANDOVER_VERSION = 1
METER_S = 60.0
# How a session ends whose game is still good to play on with. A stop that is to end the game too leaves its
# word in the mailbox, and the game quits on that.
KEPT = frozenset(("dead", "load_menu", "stalled", "give_up", "loop_guard", "max_turns", "max_active_ms",
                  "wall_limit", "complete", "exited", "done", "stopped", "hung",
                  "error", "driver_timeout", "driver_error", "driver_invalid"))
HUNG_S = 480.0  # of computing without a step. The game gives up on a session after 900
BUSY = 0.5  # of a core. One that waits for a model takes next to nothing
# What a start gives the game that belongs to one session, or only matters while it starts.
OWN_ENV = frozenset((
    "TES4_USER_DIR", "VIBQA_SHIM_LOG", "VIBQA_TURN_DIR", "VIBQA_TURN_VITALS", "VIBQA_TURN_WATCH",
    "VIBQA_TURN_OWNER_PID", "VIBQA_TURN_NO_BMP",
    "VIBQA_ANCHOR_MODE", "VIBQA_TURN_NEW_GAME", "ALSOFT_DRIVERS"))
START_INI = frozenset(("sintrosequence", "smainmenumovieintro", "smainmenumovie", "fharnessquitafter",
                       "sharnessloadsave", "fharnessloaddelay"))
PARK_S, ADOPT_S = 20.0, 60.0
RENEW_S = 480.0  # a parked game quits by itself after twenty minutes
SAVE_NAME = "weye"  # the save a sandbox starts from; it is not kept with a session's own
LOAD_MENU, PAUSE_MENU, MESSAGE = 1038, 1013, 1001
LOAD_STEPS = 60
ESCAPE, TAB = 0x01, P.KEY_DIK["tab"]
STEP_FRAMES = 30
LEAST_WIDTH = 320  # of a game's window. It has small ones of its own that nobody sees


class CannotTakeOver(Exception):
    """The game cannot be played on with. A new one can."""


class GameDied(Exception):
    """The game ended while a save was loaded in it."""

    def __init__(self, message: str, *, exit_code: int | None = None) -> None:
        super().__init__(message)
        self.exit_code = exit_code


class Attached:
    """A game that another process started, with what a session uses of `subprocess.Popen`."""

    def __init__(self, pid: int, exe: str) -> None:
        self.pid, self.args, self.returncode = pid, [exe], None
        self._handle: Any = None
        if sys.platform == "win32":
            import ctypes
            from ctypes import wintypes

            self._k32 = ctypes.WinDLL("kernel32", use_last_error=True)
            self._k32.OpenProcess.restype = wintypes.HANDLE
            self._k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
            self._k32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
            self._k32.GetExitCodeProcess.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
            # SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION
            self._handle = self._k32.OpenProcess(0x00100000 | 0x1000, False, pid)
            if not self._handle:
                raise CannotTakeOver(f"process {pid} cannot be opened")

    def poll(self) -> int | None:
        if self.returncode is None and self._handle and not self._k32.WaitForSingleObject(self._handle, 0):
            import ctypes
            from ctypes import wintypes

            code = wintypes.DWORD(0)
            self._k32.GetExitCodeProcess(self._handle, ctypes.byref(code))
            self.returncode = int(code.value)
        return self.returncode

    def wait(self, timeout: float | None = None) -> int:
        end = None if timeout is None else time.monotonic() + timeout
        while (code := self.poll()) is None:
            if end is not None and time.monotonic() >= end:
                raise subprocess.TimeoutExpired(self.args, timeout or 0.0)
            time.sleep(0.05)
        return code


def drawn_size(pid: int) -> tuple[int, int] | None:
    """The picture this game draws, in pixels. It makes a window smaller that does not fit on the desktop: of
    1440 x 1080 on a screen of 1920 x 1080 the frame leaves 1388 x 1041."""
    if sys.platform != "win32":
        return None
    import ctypes
    from ctypes import wintypes

    user32, sizes = ctypes.WinDLL("user32", use_last_error=True), []
    visit = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    @visit
    def look(window: int, _: int) -> bool:
        owner, rect = wintypes.DWORD(0), wintypes.RECT()
        user32.GetWindowThreadProcessId(wintypes.HWND(window), ctypes.byref(owner))
        if owner.value == pid and user32.GetClientRect(wintypes.HWND(window), ctypes.byref(rect)):
            sizes.append((rect.right, rect.bottom))
        return True

    user32.EnumWindows(look, 0)
    width, height = max(sizes, key=lambda s: s[0] * s[1], default=(0, 0))
    return (width, height) if width >= LEAST_WIDTH else None


def usage(pid: int) -> dict[str, int]:
    """What the process holds now: memory in MB and handles. A leak shows over the hours."""
    if sys.platform != "win32":
        return {}
    import ctypes
    from ctypes import wintypes

    class Counters(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in (
                "peak_set", "set", "a", "b", "c", "d", "pagefile", "peak_pagefile", "private")]

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.DWORD)
    k32.K32GetProcessMemoryInfo.argtypes = (wintypes.HANDLE, ctypes.POINTER(Counters), wintypes.DWORD)
    k32.GetProcessHandleCount.argtypes = (wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD))
    k32.CloseHandle.argtypes = (wintypes.HANDLE,)
    handle = k32.OpenProcess(0x1000, False, pid)
    if not handle:
        return {}
    try:
        out: dict[str, int] = {}
        memory, handles = Counters(cb=ctypes.sizeof(Counters)), wintypes.DWORD(0)
        if k32.K32GetProcessMemoryInfo(handle, ctypes.byref(memory), memory.cb):
            out.update(private_mb=memory.private >> 20, working_set_mb=memory.set >> 20)
        if k32.GetProcessHandleCount(handle, ctypes.byref(handles)):
            out["handles"] = int(handles.value)
        return out
    finally:
        k32.CloseHandle(handle)


class CellLoads:
    """Count observed changes of the player's cell, independent of save loads.

    The first valid cell following launch or adoption is a baseline. Read each
    completed turn once, including intermediate skill steps between meter ticks.
    """

    def __init__(self) -> None:
        self.game = None
        self.index = 0
        self.last = None

    def sample(self, source: Any, row: dict[str, Any]) -> None:
        game = getattr(source, "running", None)
        if not game or any(game.get(k) != row.get(k) for k in ("pid", "born")):
            return
        if getattr(source, "cell_counter", None) is not None:
            # Ring-backed sessions count on append, before the meter could miss an eviction.
            row["cell_loads"] = game.get("cell_loads", 0)
            return
        turns = getattr(source, "turns", ())
        end = len(turns)
        attempt = getattr(source, "attempt", None)
        self.observe(game, (turns[i] for i in range(self.index, end)), attempt)
        self.index = end
        row["cell_loads"] = game["cell_loads"]

    def observe(self, game, turns, attempt):
        if not game:
            return
        if self.game is not game:
            self.game, self.last = game, None
        count = game.get("cell_loads") or 0
        for turn in turns:
            if turn.get("attempt", attempt) != attempt:
                continue
            for key in ("before", "after"):
                cell = (turn.get(key) or {}).get("cell_id")
                if cell in (None, "", 0, "00000000"):
                    continue
                if self.last is not None and cell != self.last:
                    count += 1
                self.last = cell
        # The career writes this same running-game record to game.json when parked.
        game["cell_loads"] = count


class Meter(threading.Thread):
    """Writes down what the game holds, once a minute, also while nothing else happens. `read` tells which
    process it is and how far it has come, or None when there is no game."""

    def __init__(self, path: Path, read: Callable[[], dict[str, Any] | None],
                 every_s: float = METER_S) -> None:
        super().__init__(name="game-meter", daemon=True)
        self.path, self.read, self.every_s = path, read, every_s
        self._over = threading.Event()
        # The existing bound PlaySession callback returns a copy of the process fields.
        self._source = getattr(read, "__self__", None)
        self._cells = CellLoads()

    def sample(self) -> bool:
        row = self.read()
        if not row:
            return False
        self._cells.sample(self._source, row)
        line = json.dumps({"at": datetime.now(UTC).isoformat(), **row, **usage(int(row["pid"]))})
        with contextlib.suppress(OSError), self.path.open("a", encoding="utf-8") as stream:
            stream.write(line + "\n")
        return True

    def run(self) -> None:
        pause = 0.0
        while not self._over.wait(pause):
            pause = self.every_s if self.sample() else min(1.0, self.every_s)

    def finish(self) -> None:
        """The last sample, while the game is still there."""
        self._over.set()
        if self.is_alive():
            self.join(5.0)
        self.sample()


class HangWatch(threading.Thread):
    """Ends a session that computes and computes while the game stands still: its walk to an open door began
    again for ever, and no limit counts what takes no turn. `step` tells how far it has come, or None while
    it does not play."""

    def __init__(self, step: Callable[[], int | None], end: Callable[[], None], every_s: float = 15.0,
                 clock: Callable[[], float] = time.monotonic,
                 work: Callable[[], float] = time.process_time) -> None:
        super().__init__(name="hang-watch", daemon=True)
        self.step, self.end, self.every_s, self.clock, self.work = step, end, every_s, clock, work
        self._over = threading.Event()
        self._last: tuple[int | None, float, float] = (None, 0.0, 0.0)

    def look(self) -> bool:
        step, now, work = self.step(), self.clock(), self.work()
        last, since, done = self._last
        if step is None or step != last:
            self._last = step, now, work
            return False
        if now - since < HUNG_S or work - done < BUSY * (now - since):
            return False
        self._last = None, now, work
        self.end()
        return True

    def run(self) -> None:
        while not self._over.wait(self.every_s):
            self.look()

    def finish(self) -> None:
        self._over.set()


def raise_in(thread: int, error: type[BaseException]) -> None:
    """Let this error come up in another thread, at its next line of Python."""
    import ctypes

    ctypes.pythonapi.PyThreadState_SetAsyncExc(ctypes.c_ulong(thread), ctypes.py_object(error))


def alive(game: dict[str, Any]) -> bool:
    state, born = probe_process(int(game["pid"]))
    return state == "alive" and (game.get("born") is None or born is None or born == game["born"])


def waits(note: Path) -> bool:
    """Whether the game this note tells of is there and still parked."""
    try:
        game = json.loads(note.read_text(encoding="utf-8"))
        return (Path(game["place"]) / "parked.json").exists() and alive(game)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def differs(game: dict[str, Any], *, build: Any, shim: str, env: dict[str, str],
            ini: list[Any]) -> str | None:
    """Why a session cannot go on in this game: what it was started with is not what the session asks for.

    Its window is no reason, whatever was asked for: a session goes by what the game draws. The stream moved
    on from one career to another. Each asked for the size of the other then, and lost a sound game for it,
    one of them after 17 hours."""
    if game.get("handover_version", 1) != HANDOVER_VERSION:
        return "another version of the hand-over"
    if game.get("build") != build:
        return "another build"
    if game.get("shim") != shim:
        return "another shim"

    def lasting(e: dict[str, str]) -> dict[str, str]:
        return {k: v for k, v in e.items() if k.startswith(("VIBQA_", "TES4_")) and k not in OWN_ENV}

    def settings(rows: list[Any]) -> dict[tuple[str, str], str]:
        return {(s.casefold(), k.casefold()): str(v) for s, k, v in rows
                if k.casefold() not in START_INI
                and (s.casefold(), k.casefold()) != ("audio", "bmusicenabled")}

    launch = game.get("launch") or {}
    if lasting(launch.get("env") or {}) != lasting(env):
        return "other settings of the shim"
    if settings(launch.get("ini_overrides") or []) != settings(ini):
        return "other settings of the game"
    return None


def _put(path: Path, text: str) -> None:
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(text, encoding="ascii")
    store.replace_retry(tmp, path)


def park(mailbox: Path, place: Path, proc: Any, *, timeout_s: float = PARK_S) -> bool:
    """Hold the game still for another session. False: it does not (an older shim), or it is gone."""
    note = place / "parked.json"
    for old in (note, place / "adopt.txt", place / "stop"):
        old.unlink(missing_ok=True)  # in the sandbox, no record of a session
    _put(mailbox / "park", f"{place}\n")
    end = time.monotonic() + timeout_s
    while time.monotonic() < end and proc.poll() is None:
        if note.is_file():
            return True
        time.sleep(0.01)
    if note.is_file() and proc.poll() is None:
        return True
    _put(place / "stop", "stop\n")  # should it park yet, it quits
    return False


def adopt(place: Path, mailbox: Path, proc: Any, *, log: Path, vitals: Path | None = None, watch: str = "",
          timeout_s: float = ADOPT_S, no_bmp: bool = False) -> None:
    """Take a parked game over into this mailbox. Its first look is on its way when this returns."""
    with contextlib.suppress(OSError, ValueError):
        told = json.loads((place / "parked.json").read_text(encoding="utf-8")).get("v", HANDOVER_VERSION)
        if told != HANDOVER_VERSION:
            raise CannotTakeOver(f"the shim parks in version {told}, not {HANDOVER_VERSION}")
    lines = [f"dir {mailbox}", f"owner {os.getpid()}", f"log {log}", f"no_bmp {int(no_bmp)}"]
    if vitals:
        lines.append(f"vitals {vitals}")
    if watch:
        lines.append(f"watch {watch}")
    _put(place / "adopt.txt", "\n".join([*lines, "end", ""]))
    end = time.monotonic() + timeout_s
    while (place / "parked.json").exists():
        if (code := proc.poll()) is not None:
            raise GameDied(f"exit code {code} while parked", exit_code=code)
        if time.monotonic() > end:
            raise CannotTakeOver("the parked game does not answer")
        time.sleep(0.005)


def renew(game: dict[str, Any], *, timeout_s: float = PARK_S) -> bool:
    """Start the wait of a parked game anew: take it over into a mailbox that already says to park it."""
    place = Path(game["place"])
    note, order = place / "parked.json", place / "adopt.txt"
    if not alive(game) or not note.is_file() or order.exists() or (place / "stop").exists():
        return False
    since = note.stat().st_mtime_ns
    box = place / f"waiting_{since}"
    box.mkdir()
    _put(box / "park", f"{place}\n")
    _put(order, "\n".join([f"dir {box}", f"owner {os.getpid()}", f"log {box / 'shim.log'}", "no_bmp 1",
                           "end", ""]))
    end = time.monotonic() + timeout_s
    while time.monotonic() < end and alive(game):
        with contextlib.suppress(OSError):
            if not order.exists() and note.stat().st_mtime_ns != since:
                return True
        time.sleep(0.01)
    return False


class Waiting(threading.Thread):
    """Keeps a parked game waiting while the session that will take it over still gets ready. After a change
    of the code that judges the saves, three careers read 4,000 of them each for twenty minutes (AI-1049)."""

    def __init__(self, game: dict[str, Any], every_s: float = RENEW_S) -> None:
        super().__init__(name="waiting", daemon=True)
        self.game, self.every_s, self._over = game, every_s, threading.Event()

    def run(self) -> None:
        while not self._over.wait(self.every_s):
            with contextlib.suppress(OSError):
                renew(self.game)

    def finish(self) -> None:
        """Before the game is taken over in earnest: two sessions must not ask for it at once."""
        self._over.set()
        if self.is_alive():
            self.join(PARK_S + 5.0)


def quit_parked(game: dict[str, Any], *, timeout_s: float = 40.0,
                on_crash: Callable[[int], None] = lambda code: None) -> bool:
    """End a parked game that nobody takes over, and clear its folder. Only that very process, and only while
    it is parked: another session may be playing in it."""
    place, proc = Path(game["place"]), None
    if alive(game) and (place / "parked.json").exists():
        with contextlib.suppress(CannotTakeOver):
            proc = Attached(int(game["pid"]), game.get("exe") or "Oblivion64.exe")
        _put(place / "stop", "stop\n")
        end = time.monotonic() + timeout_s
        while (alive(game) or proc is not None and proc.poll() is None) and time.monotonic() < end:
            time.sleep(0.1)
    if alive(game):
        return False
    if proc is not None and is_crash_exit_code(proc.poll()):
        on_crash(int(proc.returncode or 0))
    for _ in range(20):  # Windows lets go of the files of a process a moment after it is gone
        try:
            safe_remove_sandbox(place)
            break
        except (OSError, RuntimeError):
            time.sleep(0.25)
    return True


class Hand:
    """Steps in a mailbox of its own: they are no part of the session's record of play."""

    def __init__(self, box: Path, proc: Any, size: tuple[int, int], timeout_s: float) -> None:
        self.box, self.proc, self.size, self.timeout_s = box, proc, size, timeout_s
        self.seq, self.told = 0, []
        self.obs = self._look()

    def _look(self) -> dict[str, Any]:
        path, end = self.box / f"obs_{self.seq:06d}.json", time.monotonic() + self.timeout_s
        while True:
            if path.is_file():
                try:
                    return json.loads(path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    pass
            if (code := self.proc.poll()) is not None:
                raise GameDied(f"exit code {code} while loading a save", exit_code=code)
            if (self.box / "gate_error.json").is_file() or (self.box / "shim_exit.json").is_file():
                raise CannotTakeOver("the shim gave up")
            if time.monotonic() > end:
                raise CannotTakeOver(f"no answer from the game for {self.timeout_s:.0f} s")
            time.sleep(0.005)

    def step(self, what: str, lines: list[str] | None = None, frames: int = STEP_FRAMES) -> dict[str, Any]:
        _put(self.box / f"act_{self.seq:06d}.txt", P.TurnFile(self.seq, frames, False, lines or []).text())
        self.seq += 1
        self.obs = self._look()
        self.told.append({"did": what, "mode": self.obs.get("mode"), "menu": top_menu(self.obs),
                          "hp": self.obs.get("hp"), "cell": self.obs.get("cell_id")})
        return self.obs

    def press(self, dik: int, what: str) -> None:
        self.step(what, [f"0 key_down 0x{dik:02X}", f"4 key_up 0x{dik:02X}"])

    def click(self, tile: dict[str, Any], what: str) -> None:
        from vibqa.play.skills import _mouse_lines
        from vibqa.play.v3 import _px_scale

        sx, sy = _px_scale(*self.size)
        goal = ((tile["x"] + tile["w"] / 2) * sx, (tile["y"] + tile["h"] / 2) * sy)
        if (self.obs.get("cursor") or [0, 0]) == [0, 0]:  # after a load it is not told before it moves
            self.step("find the cursor", ["0 mouse_move 1 1"], 6)
        at = self.obs.get("cursor")
        if not at:
            raise CannotTakeOver("no cursor in the menu")
        lines, n = _mouse_lines(round(goal[0] - at[0]), round(goal[1] - at[1]))
        press = [f"{n + 4} mouse_button 0 down", f"{n + 8} mouse_button 0 up"]
        self.step(what, [*lines, *press], n + STEP_FRAMES)


def top_menu(obs: dict[str, Any]) -> int:
    return int(obs.get("menu_class") or obs.get("top_menu") or 0) if obs.get("mode") != 1 else 0


def tile_named(obs: dict[str, Any], *words: str) -> dict[str, Any] | None:
    """The thing to click whose own words, or those written on it, begin with one of these."""
    tiles = [t for t in obs.get("menu_tiles") or () if t.get("v")]
    by_i = {t["i"]: t for t in tiles}
    for word in words:
        for t in tiles:
            first = str(t.get("s") or "").strip().casefold().split("\n")[0]
            if first != word.casefold():
                continue
            while t is not None and not t.get("tg"):
                t = by_i.get(t.get("p"))
            if t is not None:
                return t
    return None


def load_save(hand: Hand) -> None:
    """Load SAVE_NAME as a player does: the pause menu, Load, the save, Yes. The list is read when the menu
    opens, so one that is open already (the game shows it after a death) is closed first. The one a failed
    quest forces on her cannot be closed; its row does as well, as the game opens the file by its name."""
    listed = selected = asked = False
    escapes = 0
    for _ in range(LOAD_STEPS):
        obs, menu = hand.obs, top_menu(hand.obs)
        if obs.get("mode") == 1:
            if asked and (obs.get("hp") or 0) > 0 and obs.get("cell_id"):
                return
            if asked or (obs.get("hp") or 0) <= 0:
                hand.step("wait", frames=STEP_FRAMES)  # it loads, or the menu comes by itself after a death
            else:
                hand.press(ESCAPE, "open the pause menu")
        elif menu == LOAD_MENU:
            if not listed and (button := tile_named(obs, "return", "back", "cancel")):
                hand.click(button, "close the old list")
            elif row := tile_named(obs, SAVE_NAME):
                hand.click(row, "choose the save")
                selected = True
            elif escapes < 3:
                escapes += 1
                if back := tile_named(obs, "return", "back", "cancel"):
                    hand.click(back, "refresh the list")
                else:
                    hand.press(ESCAPE, "close the stale list")
                listed = selected = False
            else:
                raise CannotTakeOver("the save is not in the list")
        elif menu == PAUSE_MENU:
            button = tile_named(obs, "load")
            if button is None:
                if escapes >= 3:
                    raise CannotTakeOver("the pause menu has no Load")
                escapes += 1
                hand.press(ESCAPE, "close incomplete pause menu")
                continue
            hand.click(button, "open the list of saves")
            listed = True
        elif menu == MESSAGE:
            button = tile_named(obs, "yes") if selected else tile_named(
                obs, "no", "cancel", "ok", "done", "continue")
            if button is None:
                raise CannotTakeOver("a message without a known answer")
            hand.click(button, "yes, load it" if selected else "close a message")
            asked = asked or selected
            selected = False
        elif asked:
            hand.step("wait", frames=STEP_FRAMES)
        else:
            escapes += 1
            if escapes > 6:
                raise CannotTakeOver(f"menu {menu} stays open")
            # The pause menu opens over a notice, but the game loads nothing as long as that one waits.
            if last := tile_named(
                    obs, "goodbye", "continue", "return", "exit menu", "cancel", "back", "done"):
                hand.click(last, "say goodbye, or that she has read it")
            else:
                hand.press(TAB if escapes % 2 else ESCAPE, "close a menu")
    raise CannotTakeOver(f"no save loaded after {LOAD_STEPS} steps")


def take_over(game: dict[str, Any], save: Path, folder: Path, mailbox: Path, proc: Any, *, vitals: Path,
              log: Path, watch: str, timeout_s: float,
              on_box: Callable[[Path], None] = lambda box: None, no_bmp: bool = False) -> dict[str, Any]:
    """Load this save in the parked game and hand the game to the mailbox. Returns what was done."""
    place, began = Path(game["place"]), time.monotonic()
    target = place / "Saves" / f"{SAVE_NAME}.ess"
    shutil.copyfile(save, target)
    os.utime(target)  # the newest is the first in the list
    box = folder / "loading"
    box.mkdir(parents=True)
    on_box(box)
    adopt(place, box, proc, log=log, no_bmp=no_bmp)
    hand = Hand(box, proc, drawn_size(proc.pid) or tuple(game["size"]), timeout_s)
    try:
        load_save(hand)
    finally:
        (folder / "loading.json").write_text(json.dumps(hand.told), encoding="utf-8")
    if not park(box, place, proc):
        if (code := proc.poll()) is not None:
            raise GameDied(f"exit code {code} after the load", exit_code=code)
        raise CannotTakeOver("does not park again")
    on_box(mailbox)
    adopt(place, mailbox, proc, log=log, vitals=vitals, watch=watch, no_bmp=no_bmp)
    return {"steps": hand.seq, "seconds": round(time.monotonic() - began, 1)}
