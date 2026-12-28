"""All-time progress and crash evidence are both scoped to the session that earned them."""

import json
import sqlite3
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.web import ai_hall as hall
from vibqa.web.ai import register_ai_routes
from vibqa.web.build_stability import build_report, stability


def write(path, value):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(value) + "\n", encoding="utf-8")


def session(root, sid, start=None, *, reason="stopped", game=None, build=398, day=1, ms=5000):
    folder = root / sid
    write(
        folder / "manifest.json",
        {
            "session_id": sid,
            "from_node": start,
            "seed_save_sha256": "a" * 64 if start else None,
            "build": {"id": build},
            "created_at": f"2026-12-{day:02d}T00:00:00Z",
        },
    )
    write(
        folder / "result.json",
        {
            "stop_reason": reason,
            "virtual_ms": ms,
            "finished_at": f"2026-12-{day:02d}T02:00:00Z",
            "game": game or {"final": {"exit_code": 0}},
            "outcome": {"ended": {"place": "Mine"}, "done": {"foes_killed": [{"name": "Rat"}]}},
        },
    )


def save(root, sid, turn=1):
    nid = f"{sid}_t{turn:05d}"
    folder = root / "_nodes" / nid
    write(
        folder / "node.json",
        {
            "session_id": sid,
            "node_id": nid,
            "turn": turn,
            "save_sha256": "a" * 64,
            "character_sheet": {"name": "Hero", "race": "Orc", "class": "Knight"},
            "advancement": {"level": 12, "skills": {"Blade": 100}},
        },
    )
    (folder / "save.ess").touch()
    result = root / sid / "result.json"
    write(result, dict(json.loads(result.read_bytes()), nodes=[{"node_id": nid}]))
    write(root / sid / "status.jsonl", {"t_ms": 4000, "checkpoint_id": nid})
    return nid


def test_fork_counts_gains_once_and_retains_inherited_quest(tmp_path, monkeypatch):
    root = tmp_path / "ai_sessions"
    session(root, "origin", build=395)
    start = save(root, "origin")
    session(root, "left", start)
    left = save(root, "left")
    session(root, "right", start, day=2)
    right = save(root, "right")
    session(root, "died", right, reason="dead")
    kills = {start: 10, left: 12, right: 13}
    calls = []

    def read(path, digest):
        calls.append(path)
        return dict(
            quests=[hall.MAIN], stats={"Creatures Killed": kills[path.parent.name], "People Killed": 1}
        )

    monkeypatch.setattr(hall, "_saved", read)
    cache = {}
    data = hall.history(root, cache, lambda *_: None)
    result = hall.hall(data, {})
    assert result["lives"] == result["main"] == 2
    assert len(result["wins"]) == result["completed"] == 1
    assert result["wins"][0]["sid"] == "origin"
    assert result["kills"] == 16
    assert result["deaths"] == 1 and result["play"] == 20000
    assert result["foes"] == [("Rat", 4)]
    assert (
        result["records"]["Longest survival"][0]["value"] == 13000
    )  # origin and right to their saves, then the fatal attempt
    assert result["skills"] == [("Blade", 2)]
    assert hall.hall(data, {"build": "398"})["kills"] == 5
    assert hall.hall(data, {"race": "Orc", "since": "2026-12-02"})["kills"] == 3
    assert hall.hall(data, {"role": "Mage"})["sessions"] == 0
    assert hall.history(root, cache, lambda *_: None) == data
    assert len(calls) == 3


def test_missing_start_and_retry(tmp_path, monkeypatch):
    session(tmp_path, "first", "absent_t00001", reason="dead")
    start = save(tmp_path, "first")
    session(tmp_path, "second", start)
    save(tmp_path, "second")
    monkeypatch.setattr(
        hall,
        "_saved",
        lambda *a: dict(quests=[hall.MAIN], stats={"People Killed": 30, "Creatures Killed": 2}),
    )
    monkeypatch.setattr(hall, "_attempt", lambda r, s, m: ("first" if s == "second" else None, {}, None))
    data = hall.history(tmp_path, {}, lambda *_: None)
    result = hall.hall(data, {})
    assert result["lives"] == result["deaths"] == result["main"] == 1
    assert result["kills"] == 0 and not result["wins"]
    assert result["measured"] == 1
    assert data[-1]["streak"] == 5000


def test_stability_separates_shutdown_crashes_timeout_and_ambiguous_exits(tmp_path):
    session(tmp_path, "crash", game={"final": {"exit_code": -1073741819}}, day=2)
    session(tmp_path, "timeout", reason="obs_timeout", game={"final": {"exit_code": 1, "killed": True}})
    session(tmp_path, "forced", game={"final": {"exit_code": 0xFFFFFFFF, "killed": True}})
    session(tmp_path, "failed", game={"final": {"exit_code": -1}})
    session(tmp_path, "early", day=1)
    session(tmp_path, "other", build=399, game={"final": {"crash_dump": "private.dmp"}})
    session(tmp_path, "ok", day=3, reason="dead")
    db = tmp_path / "test.sqlite"
    with sqlite3.connect(db) as conn:
        conn.execute("CREATE TABLE runs(id,scenario_name,status,exit_code,started_at,finished_at,build_id)")
        conn.executemany(
            "INSERT INTO runs VALUES(1,'test',?,?,NULL,'2026-12-01',398)",
            [("timeout", 1), ("failed", 0xC0000005), ("cancelled", 1), ("failed", 0xFFFFFFFF)],
        )
    data = stability(tmp_path, {}, lambda *_: None)
    result = build_report(data, db, 398)
    assert result["ai"]["counts"] == dict(crash=1, timeout=1, forced=1, other=1, clean=2)
    assert result["ai"]["since"] == 5000
    assert result["ai"]["recent"][0]["sid"] == "crash"
    assert result["runs"]["counts"] == dict(crash=1, timeout=1, other=1)
    assert "private.dmp" not in str(data)
    assert build_report(data, db, 399)["ai"]["exits"] == 1


def test_lazy_report_etag_and_empty_history(tmp_path):
    app = FastAPI()
    register_ai_routes(app, tmp_path)
    with TestClient(app) as client:
        for path in ("/api/ai/hall", "/api/builds/398/stability"):
            for _ in range(100):
                response = client.get(path)
                if response.json()["report"]:
                    break
                time.sleep(0.01)
            assert response.json()["report"]
            assert client.get(path, headers={"If-None-Match": response.headers["etag"]}).status_code == 304
