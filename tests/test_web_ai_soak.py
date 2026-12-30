import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.play.soak import ChapterWriter, QuarantineLedger
from vibqa.web import ai_soak
from vibqa.web.ai import register_ai_routes


def put(path, *items):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(item) + "\n" for item in items))


def test_single_process_releases_and_pid_reuse(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_soak, "probe_process", lambda pid: ("alive", 122))
    home = tmp_path / "_careers/hero"
    parts = [dict(session=s, code=code, game_since=100) for s, code in zip("abc", "xyy", strict=True)]
    put(home / "career.json", dict(sessions=parts))
    game = dict(pid=5, born=122, since=100, build=40, sessions=list("abc"))
    put(home / "game.json", game)
    for i, sid in enumerate("abc"):
        put(
            tmp_path / sid / "proc_metrics.jsonl",
            dict(
                pid=5,
                born=122,
                at=200 + i,
                private_mb=50 + i,
                working_set_mb=31 - i,
                handles=162,
                loads=i,
                cell_loads=i * 11,
            ),
        )
    put(tmp_path / "a/result.json", dict(running=game, finished_at=200, handover=True))
    put(tmp_path / "c/result.json", dict(running=game, finished_at=202, handover=True))
    put(tmp_path / "old/proc_metrics.jsonl", dict(pid=5, born=111, at=20, loads=2))
    live, old = ai_soak.report(tmp_path, now=100 + 24 * 3600)["runs"]
    assert live["sessions"] == list("abc") and live["live"]
    assert live["uptime_s"] == 86400 and live["build"] == 40
    assert live["releases"] == live["handovers"] == 1
    assert live["loads"] == 2 and live["cell_loads"] == 22
    assert live["metrics"]["working_set_mb"]["peak"] == 31
    assert live["metrics"]["private_mb"]["latest"] == 52
    assert live["metrics"]["handles"]["start"] == 162
    assert old["sessions"] == ["old"] and not old["live"]
    assert old["cell_loads"] is None and old["gb_per_100h"] is None


def test_seals_rate_ledger_and_caching(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_soak, "probe_process", lambda pid: ("dead", None))
    root = tmp_path / "ai_sessions"
    folder = root / "a"
    put(folder / "proc_metrics.jsonl", dict(pid=9, born=31, at=1))
    ledger = QuarantineLedger(clock=lambda: 0, base_s=100)
    ledger.fail("unlock", "chest", "stage", "stuck")
    ledger.publish(folder)
    now = json.loads((folder / "quarantine.jsonl").read_bytes())["at"]
    clock = 0
    with ChapterWriter(folder, clock=lambda: clock) as writer:
        for stream in ("turns", "status", "driver_io"):
            writer.append(stream, {"turn": 0})
        chapter = writer.current
        clock = 1800
    size = sum(p.stat().st_size for p in chapter.glob("*.jsonl*"))
    put(folder / "chapters/000002/seal.json", {})
    put(folder / "chapters/000003/turns.jsonl", {"turn": 1})
    app = FastAPI()
    register_ai_routes(app, tmp_path)
    with TestClient(app) as client:
        response = client.get("/api/ai/soak")
        (run,) = response.json()["runs"]
        assert run["chapters"] == run["invalid"] == 1 and run["bytes"] == size
        assert run["gb_per_100h"] == pytest.approx(size * 200 / 1e9)
        assert run["cooldowns"][0]["target_id"] == "chest"
        assert run["cooldowns"][0]["expires_at"] == now + 100
        assert (
            client.get("/api/ai/soak", headers={"If-None-Match": response.headers["etag"]}).status_code == 304
        )
    assert not ai_soak.report(root, now=now + 100)["runs"][0]["cooldowns"]


def test_final_loads_from_result_and_parking_note_do_not_double_count(tmp_path, monkeypatch):
    monkeypatch.setattr(ai_soak, "probe_process", lambda pid: ("dead", None))
    game = dict(pid=5, born=55, since=100, build=406)
    put(tmp_path / "a/result.json", dict(running=dict(game, loads=1, cell_loads=15), finished_at=201))
    put(tmp_path / "a/proc_metrics.jsonl", dict(game, at=200, loads=1, cell_loads=12))
    (run,) = ai_soak.report(tmp_path)["runs"]
    assert (run["cell_loads"], run["loads"], run["samples"]) == (15, 1, 1)
    put(tmp_path / "_careers/hero/game.json", dict(game, sessions=["a", "b"], loads=2, cell_loads=21))
    put(tmp_path / "b/result.json", dict(running=dict(game, loads=2), finished_at=203))
    (run,) = ai_soak.report(tmp_path)["runs"]
    assert run["sessions"] == ["a", "b"]
    assert (run["cell_loads"], run["loads"], run["samples"]) == (21, 2, 1)
