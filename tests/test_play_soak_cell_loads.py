import json
from types import SimpleNamespace

from vibqa.play import career, running
from vibqa.play.session import PlaySession
from vibqa.play.soak import EngineProcessRun


def turn(before, after, attempt=1):
    return dict(attempt=attempt, before={"cell_id": before}, after={"cell_id": after})


def source(game):
    player = PlaySession.__new__(PlaySession)
    player.running = game
    player.proc = SimpleNamespace(poll=lambda: None)
    player.cur = {}
    player.turn_index = 0
    player.attempt = 1
    player.turns = []
    return player


def test_meter_carries_cell_changes_through_real_park_record(tmp_path, monkeypatch):
    monkeypatch.setattr(running, "usage", lambda pid: {})
    game = dict(pid=12, born=100, build=406, loads=0, sessions=["a"])
    run = EngineProcessRun(12, 100, 406)
    for sid, initial in (("a", 0), ("b", 3)):
        folder = tmp_path / sid
        folder.mkdir()
        (folder / "manifest.json").write_text(json.dumps({"code": sid}))
        player = source(game)
        meter = running.Meter(folder / "proc_metrics.jsonl", player._game_now)
        assert meter.sample()
        player.turns.extend([turn(None, "A"), turn("A", "B"), turn("B", "C"), turn("C", "C")])
        assert meter.sample() and meter.sample()
        player.turns.extend([turn("C", "00000000"), turn(None, "C"), turn("C", "D")])
        meter.finish()
        rows = (folder / "proc_metrics.jsonl").read_text().splitlines()
        assert [json.loads(line)["cell_loads"] for line in rows] == [
            initial,
            initial + 2,
            initial + 2,
            initial + 3,
        ]
        result = {"running": dict(player.running, parked=True), "handover": True}
        (folder / "result.json").write_text(json.dumps(result))
        note = career.kept_game(tmp_path, result)
        game = json.loads(note.read_bytes())
        assert game["cell_loads"] == initial + 3
        assert game["loads"] == (sid == "b")
        game.update(loads=1, sessions=["a", "b"])
        run.ingest_session(folder)
    summary = run.summary()
    assert (summary.cell_loads, summary.save_loads, summary.handovers) == (6, 1, 1)


def test_meter_does_not_carry_a_reused_pid_or_recount_previous_attempt(tmp_path, monkeypatch):
    monkeypatch.setattr(running, "usage", lambda pid: {})
    player = source(dict(pid=12, born=100, loads=0))
    player.turns.append(turn("A", "B"))
    meter = running.Meter(tmp_path / "metrics", player._game_now)
    assert meter.sample() and player.running["cell_loads"] == 1
    player.running = dict(pid=12, born=200, loads=0)
    player.attempt = 2
    player.turns.extend([turn("B", "C"), turn("A", "A", 2)])
    assert meter.sample() and player.running["cell_loads"] == 0


def test_park_receipt_survives_missing_meter_file(tmp_path):
    run = EngineProcessRun(12, 100, 406)
    (tmp_path / "manifest.json").write_text("{}")
    game = dict(pid=12, born=100, build=406, loads=2, cell_loads=37)
    (tmp_path / "result.json").write_text(json.dumps({"running": game}))
    assert run.ingest_session(tmp_path) == 0
    assert (run.summary().cell_loads, run.summary().save_loads) == (37, 2)
