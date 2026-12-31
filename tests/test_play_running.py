"""One running game for many sessions (AI-880): the park, the take-over and the load, against a game that
speaks the shim's side of it and shows the menus the real one shows."""

from __future__ import annotations

import json
import threading
import time
from pathlib import Path
from typing import Any

import pytest

from vibqa.play import career, running
from vibqa.play import protocol as P

SIZE = (640, 480)


def _tile(i: int, text: str, y: float, p: int = -1) -> dict[str, Any]:
    return {"i": i, "p": p, "x": 200.0, "y": y, "w": 200.0, "h": 40.0, "v": 1, "tg": 1, "s": text}


def _read(path: Path) -> str:
    """Like the shim: an open that loses the race with a rename is tried again."""
    for _ in range(500):
        try:
            return path.read_text(encoding="ascii")
        except OSError:
            time.sleep(0.002)
    return path.read_text(encoding="ascii")


def _drop(path: Path) -> None:
    for _ in range(500):
        try:
            path.unlink()
            return
        except PermissionError:
            time.sleep(0.002)


class Menus:
    """The shim's gate and the game's menus. `start` is what is on the screen when it is parked."""

    def __init__(self, place: Path, *, start: str = "dead", dies: bool = False, rows: bool = True) -> None:
        self.place, self.screen, self.dies, self.rows = place, start, dies, rows
        self.box = place / "first"
        self.box.mkdir(parents=True)
        (place / "Saves").mkdir()
        self.pid, self.returncode, self.seq = 1, None, 0
        self.args = ["Oblivion64.exe"]
        self.cursor, self.unread = [0, 0], False
        self.save: bytes | None = None
        self.listed: bytes | None = None
        self.adopted: list[dict[str, str]] = []
        self.clicks: list[str] = []
        threading.Thread(target=self._loop, daemon=True).start()

    def poll(self) -> int | None:
        return self.returncode

    def _tiles(self) -> list[dict[str, Any]]:
        row = [_tile(1, "weye\nPlay Time: 1:00", 100.0)] if self.rows else []
        return {
            "old_list": [_tile(1, "weye\nPlay Time: 0:10", 100.0), _tile(2, "Return", 700.0)],
            "forced": row,
            "pause": [_tile(1, "Save", 100.0), _tile(2, "Load", 200.0), _tile(3, "Options", 300.0)],
            "list": [*row, _tile(2, "Return", 700.0)],
            "ask": [_tile(1, "Load this game?", 100.0), _tile(2, "Yes", 200.0), _tile(3, "No", 300.0)],
            "notice": [_tile(1, "You are over-encumbered.", 100.0), _tile(2, "Done", 200.0)],
            "journal": [_tile(1, "Quest completed", 100.0), _tile(2, "Continue", 200.0)],
        }.get(self.screen, [])

    def _obs(self) -> dict[str, Any]:
        menu = {"old_list": 1038, "forced": 1038, "list": 1038, "pause": 1013, "ask": 1001,
                "notice": 1001, "journal": 1011}.get(self.screen, 0)
        return {"seq": self.seq, "mode": 2 if menu else 1, "top_menu": menu,
                "hp": 0.0 if self.screen == "dead" else 50.0, "cell_id": "0x1",
                "cursor": list(self.cursor), "menu_tiles": self._tiles()}

    def _write(self) -> None:
        running._put(self.box / f"obs_{self.seq:06d}.json", json.dumps(self._obs()))

    def _act(self, text: str) -> None:
        for line in text.splitlines():
            at = line.split()
            if not at or not at[0].isdigit():
                continue
            if at[1] == "mouse_move":
                self.cursor = [self.cursor[0] + int(at[2]), self.cursor[1] + int(at[3])]
            elif at[1:] == ["mouse_button", "0", "down"]:
                x, y = (c * 2 for c in self.cursor)
                hit = [t for t in self._tiles()
                       if t["x"] <= x < t["x"] + t["w"] and t["y"] <= y < t["y"] + t["h"]]
                self._click(hit[0]["s"].split("\n")[0] if hit else "")
            elif at[1:] == ["key_down", "0x01"] and self.screen in ("play", "alive", "journal"):
                self.unread, self.screen = self.unread or self.screen == "journal", "pause"

    def _click(self, what: str) -> None:
        self.clicks.append(what)
        if self.screen == "ask" and what == "Yes" and self.dies:
            self.returncode = 0xC0000005
        elif self.screen == "ask" and what == "Yes" and self.unread:
            self.screen = "journal"  # and nothing is loaded
        elif self.screen == "ask" and what == "Yes":
            self.screen, self.save = "alive", self.listed
        elif what == "Load":
            self.screen, self.listed = "list", (self.place / "Saves" / "weye.ess").read_bytes()
        elif what == "weye":  # the game opens the file of the row by its name, however old the list is
            self.screen, self.listed = "ask", (self.place / "Saves" / "weye.ess").read_bytes()
        elif what == "Return":
            self.screen = "pause"
        elif what in ("Done", "Continue"):
            self.screen = "play"

    def _loop(self) -> None:
        self._write()
        while self.returncode is None:
            time.sleep(0.001)
            if (self.box / "park").is_file():
                self._parked()
                continue
            act = self.box / f"act_{self.seq:06d}.txt"
            if act.is_file():
                self._act(_read(act))
                if self.returncode is not None:
                    return
                self.seq += 1
                if self.screen == "dead":
                    self.screen = "old_list"
                self._write()

    def _parked(self) -> None:
        place = Path(_read(self.box / "park").strip())
        running._put(place / "parked.json", "{}")
        while True:
            time.sleep(0.001)
            if (place / "stop").is_file():
                self.returncode = 0
                return
            if (place / "adopt.txt").is_file():
                rows = _read(place / "adopt.txt").splitlines()
                assert rows[-1] == "end"
                self.adopted.append(dict(r.split(" ", 1) for r in rows[:-1]))
                _drop(place / "adopt.txt")
                self.box, self.seq = Path(self.adopted[-1]["dir"]), 0
                _drop(place / "parked.json")
                self._write()
                return


def _over(tmp_path: Path, game: Menus) -> dict[str, Any]:
    save, folder = tmp_path / "node.ess", tmp_path / "session"
    save.write_bytes(b"the save to play from")
    (folder / "mailbox").mkdir(parents=True)
    assert running.park(game.box, game.place, game)
    note = {"place": str(game.place), "size": list(SIZE), "pid": 1}
    return running.take_over(note, save, folder, folder / "mailbox", game, vitals=folder / "vitals.jsonl",
                             log=folder / "shim.log", watch="i0000000F", timeout_s=10.0)


@pytest.mark.parametrize("start", ["dead", "old_list", "play", "notice", "journal"])
def test_the_save_is_loaded_in_the_running_game(tmp_path: Path, start: str) -> None:
    game = Menus(tmp_path / "game", start=start)
    told = _over(tmp_path, game)
    assert game.save == b"the save to play from"  # the list was read after the save was put there
    assert game.clicks[-3:] == ["Load", "weye", "Yes"]
    assert told["steps"] > 0 and game.returncode is None
    first = tmp_path / "session" / "mailbox" / "obs_000000.json"
    for _ in range(500):
        if first.is_file():
            break
        time.sleep(0.01)
    assert json.loads(first.read_text(encoding="utf-8"))["hp"] == 50.0
    assert game.adopted[-1]["watch"] == "i0000000F" and "vitals" in game.adopted[-1]
    assert "vitals" not in game.adopted[0]  # the way through the menus is no part of the record


def test_the_clicks_go_by_the_size_the_game_draws(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """batch1_knight_177: 1440 x 1080 was ordered, the desktop left 1388 x 1041, and Exit was missed."""
    monkeypatch.setitem(_over.__globals__, "SIZE", (1440, 1080))
    monkeypatch.setattr(running, "drawn_size", lambda pid: (640, 480))  # as `Menus` reads the clicks
    game = Menus(tmp_path / "game", start="play")
    _over(tmp_path, game)
    assert game.clicks == ["Load", "weye", "Yes"]


def test_the_load_menu_of_a_failed_quest_has_no_return(tmp_path: Path) -> None:
    """batch1_good_121: "Martin has been slain." The game shows its list with nothing but the saves on it."""
    game = Menus(tmp_path / "game", start="forced")
    _over(tmp_path, game)
    assert game.save == b"the save to play from"
    assert game.clicks == ["weye", "Yes"] and game.returncode is None


@pytest.mark.parametrize("start", ["dead", "forced"])
def test_a_save_that_is_not_listed_is_no_crash_wherever_it_starts(tmp_path: Path, start: str) -> None:
    game = Menus(tmp_path / "game", start=start, rows=False)
    with pytest.raises(running.CannotTakeOver):
        _over(tmp_path, game)
    game.returncode = 0


def test_a_crash_while_loading_is_the_games(tmp_path: Path) -> None:
    game = Menus(tmp_path / "game", dies=True)
    with pytest.raises(running.GameDied):
        _over(tmp_path, game)


def test_a_game_nobody_goes_on_with_quits_and_leaves_nothing(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    game = Menus(tmp_path / "game")
    note = {"pid": 1, "place": str(game.place)}
    monkeypatch.setattr(running, "Attached", lambda pid, exe: game)
    monkeypatch.setattr(running, "alive", lambda _game: game.poll() is None)
    assert not running.quit_parked(note, timeout_s=0.1) and game.poll() is None  # it is being played in
    assert running.park(game.box, game.place, game)
    assert running.quit_parked(note, timeout_s=10.0)
    assert game.poll() == 0 and not game.place.exists()


def test_an_older_shim_does_not_park(tmp_path: Path) -> None:
    class Deaf:
        def poll(self) -> int | None:
            return None

    box, place = tmp_path / "box", tmp_path / "place"
    box.mkdir()
    place.mkdir()
    assert not running.park(box, place, Deaf(), timeout_s=0.1)
    assert (place / "stop").exists()  # should it park late, it quits


GAME = {"build": 399, "shim": "a", "size": [640, 480], "launch": {
    "env": {"VIBQA_TURN_DIR": "old", "VIBQA_SHIM_FPS": "60", "VIBQA_ANCHOR_MODE": "boot"},
    "ini_overrides": [["General", "sHarnessLoadSave", ""], ["General", "bHarnessGodMode", "0"]]}}
ASKED: dict[str, Any] = {
    "build": 399, "shim": "a", "size": (640, 480),
    "env": {"VIBQA_TURN_DIR": "new", "VIBQA_SHIM_FPS": "60", "VIBQA_ANCHOR_MODE": "world", "PATH": "x"},
    "ini": [("General", "sHarnessLoadSave", "weye"), ("General", "bHarnessGodMode", "0")]}


@pytest.mark.parametrize(("change", "why"), [
    ({}, None),
    ({"build": 400}, "another build"),
    ({"shim": "b"}, "another shim"),
    ({"size": (1280, 960)}, "another window size"),
    ({"env": {**ASKED["env"], "VIBQA_SHIM_FPS": "30"}}, "other settings of the shim"),
    ({"ini": [("General", "bHarnessGodMode", "1")]}, "other settings of the game"),
])
def test_only_a_game_started_the_same_way_is_played_on_with(change: dict[str, Any], why: str | None) -> None:
    assert running.differs(GAME, **{**ASKED, **change}) == why


def test_the_career_passes_the_game_on_and_quits_one_nobody_wants(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    quits: list[dict[str, Any]] = []
    monkeypatch.setattr(running, "quit_parked", lambda game, on_crash: quits.append(game) or True)
    left = {"pid": 7, "place": str(tmp_path), "parked": True}
    note = career.kept_game(tmp_path, {"running": left})
    assert note is not None and json.loads(note.read_text(encoding="utf-8")) == left and not quits
    state = {**career.fresh("x", "knight", 1), "node": "n_t1"}
    argv = career.command(state, {"parts": {"story": "a knight"}}, "x_001", tmp_path / "c.json", game=note)
    assert argv[argv.index("--take-over") + 1] == str(note) and "--keep-game" in argv
    assert career.kept_game(tmp_path, {"running": {**left, "parked": False}}) is None
    assert quits == [left] and not note.exists()
    assert career.kept_game(tmp_path) is None and len(quits) == 1


def test_a_session_that_breaks_at_its_start_costs_no_running_game(
        tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # batch1_knight_174 could not read the save, and the game that had run for 13 hours was told to quit.
    quits: list[dict[str, Any]] = []
    monkeypatch.setattr(running, "quit_parked", lambda game, on_crash: quits.append(game) or True)
    monkeypatch.setattr(running, "alive", lambda game: True)
    note, broke = tmp_path / "game.json", {"stop_reason": career.NO_RESULT}
    note.write_text(json.dumps({"pid": 7, "place": str(tmp_path)}), encoding="utf-8")
    (tmp_path / "parked.json").write_text("{}", encoding="utf-8")
    assert career.kept_game(tmp_path, broke) == note and not quits
    (tmp_path / "parked.json").unlink()  # it was taken over, and nobody plays in it any more
    assert career.kept_game(tmp_path, broke) is None and len(quits) == 1


def test_only_computing_without_a_step_is_a_hang() -> None:
    now = {"step": 5, "clock": 0.0, "work": 0.0}
    ends: list[float] = []
    watch = running.HangWatch(lambda: now["step"], lambda: ends.append(now["clock"]),
                              clock=lambda: now["clock"], work=lambda: now["work"])

    def on(step: int | None, share: float, seconds: float = running.HUNG_S) -> bool:
        watch.look()
        now.update(step=step, clock=now["clock"] + seconds, work=now["work"] + share * seconds)
        return watch.look()

    assert not on(5, 0.02)  # it waits for a model
    assert not on(6, 1.0) and not on(None, 1.0) and not on(None, 1.0)
    assert not on(7, 1.0)
    assert not on(7, 1.0, running.HUNG_S / 2) and not ends
    assert on(7, 1.0, running.HUNG_S / 2) and len(ends) == 1


def test_the_error_comes_up_in_the_thread_that_computes() -> None:
    from vibqa.play.session import Hung

    got: list[str] = []

    def endless() -> None:
        try:
            while True:
                pass
        except Hung as exc:
            got.append(exc.reason)

    thread = threading.Thread(target=endless, daemon=True)
    thread.start()
    running.raise_in(thread.ident or 0, Hung)
    thread.join(10.0)
    assert got == ["hung"] and "hung" in running.KEPT


def test_escape_is_the_key_of_the_pause_menu() -> None:
    assert running.ESCAPE == 0x01 and running.TAB == P.KEY_DIK["tab"]
