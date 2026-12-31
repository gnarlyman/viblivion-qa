from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from vibqa.play import career, running
from vibqa.play import session as S


class Game:
    """A process that runs."""

    returncode: int | None = None
    pid = os.getpid()

    def poll(self) -> int | None:
        return self.returncode


def _session(tmp_path: Path, **kw: Any) -> Any:
    s = S.PlaySession.__new__(S.PlaySession)
    s.__dict__.update(dir=tmp_path, mailbox=tmp_path / "mailbox", sandbox=tmp_path / "sandbox", proc=Game(),
                      opt=SimpleNamespace(keep_game=True), running={"pid": Game.pid, "born": 1.0, "loads": 2},
                      nodes=[], cur={"world_frame": 900}, turn_index=31, _ctl_pos=0, _ctl_cmd=None, **kw)
    s.mailbox.mkdir()
    return s


def _tell(s: Any, *cmds: str) -> None:
    with (s.dir / "control.jsonl").open("a", encoding="utf-8") as f:
        f.writelines(json.dumps({"cmd": c}) + "\n" for c in cmds)


# --- A stop for newer code leaves the game to the next session ---

def test_a_stopped_session_leaves_its_game(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    asked: list[Path] = []
    monkeypatch.setattr(running, "park", lambda mailbox, place, proc: asked.append(place) or True)
    s = _session(tmp_path)
    assert s._leave_running("stopped") and asked == [s.sandbox]
    for cause in ("error", "driver_error", "driver_timeout", "driver_invalid"):
        assert s._leave_running(cause)
    assert not s._leave_running("game_exited")
    s.opt.keep_game = False
    assert not s._leave_running("stopped")
    s.opt.keep_game = True
    (s.mailbox / "stop").write_text("stop\n")  # `vibqa play stop --kill-game`: the game quits on this
    assert not s._leave_running("stopped") and len(asked) == 5


def test_the_hand_over_waits_for_the_next_save(tmp_path: Path) -> None:
    s = _session(tmp_path)
    s.nodes.append({"node_id": "x_t1"})  # an old save: what she did since then would be lost
    _tell(s, "handover")
    s._honour_control()
    s.nodes.append({"error": "the save was not written"})
    s._honour_control()
    s.nodes.append({"node_id": "x_t2"})
    with pytest.raises(S.SessionEnd) as end:
        s._honour_control()
    assert end.value.reason == "stopped" and s.handed_over


def test_a_hand_over_that_was_asked_for_is_a_reason_to_save(tmp_path: Path) -> None:
    """batch1_knight_143 went round in circles, so no save was made, and the code that would have helped
    waited for one for five minutes (AI-964)."""
    s = _session(tmp_path, new_game=True, _last_save_turn=0, progress=SimpleNamespace(alert="same place"))
    s.cur["mode"] = 1
    walked = {"result": {"outcome": "arrived"}}
    assert s._reason_to_save("go_to", walked, 50) is None
    s._handover_from = 0
    assert s._reason_to_save("go_to", walked, 50) == "handover"
    s._handover_from, s.progress.alert = None, None
    assert s._reason_to_save("go_to", walked, 50) == "routine"
    assert s._reason_to_save("attack", {"result": {"outcome": "killed"}}, 50) == "encounter_ended"
    assert s._reason_to_save("go_to", walked, 3) is None


def test_a_stop_still_stops_at_once(tmp_path: Path) -> None:
    s = _session(tmp_path)
    _tell(s, "handover", "stop")
    with pytest.raises(S.SessionEnd) as end:
        s._honour_control()
    assert end.value.reason == "stopped" and s.forced_stop and not s.handed_over


def _ended(**kw: Any) -> dict[str, Any]:
    return {"session_id": "a_001", "stop_reason": "stopped", "nodes": [{"node_id": "a_t9"}], **kw}


def test_a_career_goes_on_after_a_hand_over_and_halts_after_a_stop() -> None:
    state = {**career.fresh("a", "knight", 1), "node": "a_t1", "part": career.LIFE}
    assert career.settle(state, _ended(handover=True)) == "on" and state["node"] == "a_t9"
    assert career.settle(state, _ended(handover=False)) == "halt"


def test_asking_reaches_the_session_that_plays(tmp_path: Path) -> None:
    state = {**career.fresh("a", "knight", 1), "sessions": [{"session": "a_001", "ended": "dead"},
                                                           {"session": "a_002"}]}
    career.save(career.folder(tmp_path, "a"), state)
    (tmp_path / "a_002").mkdir()
    s = _session(tmp_path / "a_002")
    assert career.ask_handover(tmp_path, "a") == "a_002"
    assert s._control() is None and s._handover_from == 0
    state["sessions"][-1]["ended"] = "stopped"
    career.save(career.folder(tmp_path, "a"), state)
    with pytest.raises(ValueError, match="not being played"):
        career.ask_handover(tmp_path, "a")


# --- Both sides must mean the same ---

def test_another_version_of_the_hand_over_needs_a_new_game(tmp_path: Path) -> None:
    game = {"build": 1, "shim": "a", "size": [1, 1], "handover_version": running.HANDOVER_VERSION + 1}
    asked: dict[str, Any] = {"build": 1, "shim": "a", "size": (1, 1), "env": {}, "ini": []}
    assert running.differs(game, **asked) == "another version of the hand-over"
    assert running.differs({**game, "handover_version": running.HANDOVER_VERSION}, **asked) is None
    (tmp_path / "parked.json").write_text(json.dumps({"v": running.HANDOVER_VERSION + 1}))
    with pytest.raises(running.CannotTakeOver, match="version"):
        running.adopt(tmp_path, tmp_path / "box", Game(), log=tmp_path / "log")
    assert not (tmp_path / "adopt.txt").exists()


# --- The code of the next session ---

def _git(at: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(at), "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args],
                   check=True, capture_output=True)


@pytest.fixture
def checkout(tmp_path: Path) -> Path:
    origin, here = tmp_path / "origin.git", tmp_path / "checkout"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "main", str(origin)], check=True)
    subprocess.run(["git", "init", "-q", "-b", "main", str(here)], check=True)
    _git(here, "remote", "add", "origin", str(origin))
    _change(here, "src/vibqa/a.py", "one")
    _publish(here)
    return here


def _change(at: Path, name: str, text: str) -> None:
    (at / name).parent.mkdir(parents=True, exist_ok=True)
    (at / name).write_text(text)


def _publish(at: Path) -> None:
    _git(at, "add", "-A")
    _git(at, "commit", "-q", "-m", "x")
    _git(at, "push", "-q", "-u", "origin", "main")


def test_only_a_published_main_is_a_release(checkout: Path) -> None:
    first = career.release(checkout)
    assert first
    _change(checkout, "docs/ISSUE_TRACKER.md", "a row")
    _publish(checkout)
    assert career.release(checkout) == first  # nothing a session plays with
    _change(checkout, "src/vibqa/a.py", "half done")
    assert career.release(checkout) is None
    _git(checkout, "commit", "-q", "-am", "x")
    assert career.release(checkout) is None  # not pushed
    _git(checkout, "push", "-q")
    second = career.release(checkout)
    assert second and second != first
    _git(checkout, "checkout", "-q", "-b", "feature")
    assert career.release(checkout) is None
    assert career.release(checkout.parent / "nowhere") is None


def test_the_next_session_gets_released_code_that_can_be_started(checkout: Path, tmp_path: Path) -> None:
    home, released = tmp_path / "home", career.release(checkout)
    code = career.snapshot(home, checkout)
    tried: list[Path] = []

    def works(copy: Path) -> bool:
        tried.append(copy)
        return "broken" not in (copy / "src/vibqa/a.py").read_text()

    assert career.newer(home, checkout, code, released, works) == (code, released) and not tried
    _change(checkout, "src/vibqa/a.py", "broken")
    _publish(checkout)
    same, bad = career.newer(home, checkout, code, released, works)
    assert same == code and bad != released and len(tried) == 1
    assert career.newer(home, checkout, same, bad, works) == (code, bad) and len(tried) == 1  # not again
    _change(checkout, "src/vibqa/a.py", "two")
    _publish(checkout)
    new, good = career.newer(home, checkout, same, bad, works)
    assert new != code and (new / "src/vibqa/a.py").read_text() == "two" and good == career.release(checkout)


def test_code_that_cannot_be_imported_is_not_played_with(tmp_path: Path) -> None:
    repo = Path(career.__file__).resolve().parents[3]
    assert career.loads(tmp_path, {**os.environ, "PYTHONPATH": str(repo / "src")})
    (tmp_path / "vibqa").mkdir()
    (tmp_path / "vibqa" / "__init__.py").write_text("raise SystemError")
    assert not career.loads(tmp_path, {**os.environ, "PYTHONPATH": str(tmp_path)})


# --- What the game holds, over the hours ---

def test_the_meter_writes_while_nothing_else_happens(tmp_path: Path) -> None:
    s = _session(tmp_path)
    meter = running.Meter(tmp_path / "proc_metrics.jsonl", s._game_now, every_s=0.02)
    meter.start()
    end = time.monotonic() + 10.0
    while time.monotonic() < end and len(_rows(tmp_path)) < 3:
        time.sleep(0.01)
    meter.finish()
    rows = _rows(tmp_path)
    assert len(rows) >= 3 and not meter.is_alive()
    assert {k: rows[0][k] for k in ("pid", "born", "loads", "world_frame", "turn")} == {
        "pid": Game.pid, "born": 1.0, "loads": 2, "world_frame": 900, "turn": 31}
    if os.name == "nt":
        assert rows[0]["private_mb"] > 0 and rows[0]["handles"] > 0


def _rows(at: Path) -> list[dict[str, Any]]:
    path = at / "proc_metrics.jsonl"
    text = path.read_text(encoding="utf-8") if path.exists() else ""
    return [json.loads(line) for line in text.splitlines(keepends=True) if line.endswith("\n")]


def test_without_a_game_the_meter_says_nothing(tmp_path: Path) -> None:
    s = _session(tmp_path)
    for change in ({"proc": None}, {"proc": SimpleNamespace(poll=lambda: 1)}, {"running": {}}):
        s.__dict__.update(proc=Game(), running={"pid": 1, "born": 1.0, "loads": 0})
        s.__dict__.update(change)
        assert not running.Meter(tmp_path / "proc_metrics.jsonl", s._game_now).sample()
    assert _rows(tmp_path) == []


# --- A parked game waits as long as its next session gets ready ---

def _shim(place: Path, over: threading.Event) -> None:
    """What the shim does with a parked game: it goes to the mailbox it is told, and parks if that says so."""
    while not over.wait(0.002):
        order = place / "adopt.txt"
        if not order.is_file():
            continue
        box = Path(order.read_text().splitlines()[0].removeprefix("dir "))
        order.unlink()
        (place / "parked.json").unlink()
        if (box / "park").read_text().strip() == str(place):
            (place / "parked.json").write_text('{"v":1}')


def test_a_parked_game_waits_while_the_next_session_reads(tmp_path, monkeypatch) -> None:
    """Three careers read 4,000 saves each, and their games would have quit after twenty minutes (AI-1049)."""
    monkeypatch.setattr(running, "alive", lambda game: True)
    game, over = {"pid": 1, "place": str(tmp_path)}, threading.Event()
    assert not running.renew(game)  # not parked
    note = tmp_path / "parked.json"
    note.write_text('{"v":1}')
    os.utime(note, (1000, 1000))
    shim = threading.Thread(target=_shim, args=(tmp_path, over), daemon=True)
    shim.start()
    waiting = running.Waiting(game, every_s=0.02)
    waiting.start()
    end = time.monotonic() + 5.0
    while time.monotonic() < end and len(list(tmp_path.glob("waiting_*"))) < 2:
        time.sleep(0.005)
    waiting.finish()
    boxes = len(list(tmp_path.glob("waiting_*")))
    assert boxes >= 2 and not waiting.is_alive() and note.is_file() and note.stat().st_mtime > 1000
    time.sleep(0.1)
    assert len(list(tmp_path.glob("waiting_*"))) == boxes  # the next session has it for itself now
    (tmp_path / "stop").write_text("stop")
    assert not running.renew(game)  # it is to quit
    over.set()
    shim.join()
