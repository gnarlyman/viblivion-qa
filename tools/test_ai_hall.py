"""All-time progress and crash evidence are both scoped to the session that earned them."""

import json
import sqlite3
import time

from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.web import ai_hall as hall
from vibqa.web import build_stability as tracker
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
    assert result["lives"] == 1
    assert result["branches"] == result["main"] == 2
    assert len(result["wins"]) == result["completed"] == 1
    assert result["wins"][0]["sid"] == "origin"
    assert result["main_shared"]
    inherited = hall.hall(data, {"build": "398"})
    assert (inherited["lives"], inherited["branches"]) == (1, 2)
    assert inherited["main"] == 2 and not inherited["wins"] and not inherited["main_shared"]
    unrelated = [dict(p, start="missing_t00001") if p["sid"] == "left" else p for p in data]
    assert not hall.hall(unrelated, {})["main_shared"]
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


def test_origins_distinguish_new_games_and_group_repeated_seed_loads(tmp_path):
    for sid in ("fresh1", "fresh2", "import1", "import2", "import3"):
        session(tmp_path, sid)
        save(tmp_path, sid)
        if sid.startswith("import"):
            path = tmp_path / sid / "manifest.json"
            digest = ("b" if sid == "import3" else "a") * 64
            write(path, dict(json.loads(path.read_bytes()), seed_save_sha256=digest))
    cache = {}
    data = hall.history(tmp_path, cache, lambda *_: None)
    report = hall.hall(data, {})
    assert (report["lives"], report["branches"], report["sessions"]) == (4, 5, 5)
    for entry in cache["rows"].values():
        del entry["data"]["seed"]
    assert hall.history(tmp_path, cache, lambda *_: None) == data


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
    assert result["lives"] == result["branches"] == result["deaths"] == result["main"] == 1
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


def test_dumps_without_results_and_duplicate_wer_reports(tmp_path, monkeypatch):
    from types import SimpleNamespace

    root = tmp_path / "ai_sessions"
    folder = tmp_path / "dumps"
    folder.mkdir()
    session(root, "early", day=1)
    session(root, "later", day=4)
    session(root, "abort", day=2, game={"final": {"exit_code": 0x40000015}})
    session(root, "trap", day=2, game={"final": {"exit_code": 0x80000003}})
    write(root / "lost" / "manifest.json", {"session_id": "lost", "build": {"id": 398}})
    write(root / "lost" / "status.json", {"session_id": "lost", "state": "lost"})
    cfg = SimpleNamespace(repo_root=tmp_path)
    stamp = tracker._time("2026-12-03T01:00:00Z")

    def dump(pid, owner, suffix="", **kwargs):
        return dict(
            {
                "dump": f"private/Oblivion64.exe{suffix}.{pid}.dmp",
                "code": "0x40000015",
                "state": "kept",
                "at": "OpenAL32.dll+0x27714b",
                "issue": "G-209",
                "build": 398,
                "who": owner,
                "when": stamp,
                "ours": False,
            },
            **kwargs,
        )

    calls = []

    def listing(*args, **kwargs):
        calls.append(1)
        return [
            dump(1, "abort", ours=True),
            dump(1, "abort", "(1)"),
            dump(2, "ai_lost"),
            dump(2, "ai_lost", "(1)"),
            dump(3, "ai_lost", build=397),
            dump(4, "unattributed", build=None),
        ]

    monkeypatch.setattr(tracker, "local_dump_folder", lambda _: folder)
    monkeypatch.setattr(tracker.crashes, "listing", listing)
    cache = {}
    data = stability(root, cache, lambda *_: None, cfg)
    result = build_report(data, tmp_path / "none", 398)
    assert result["ai"]["exits"] == 2
    assert result["total_crashes"] == 3
    assert result["ai"]["since"] == 5000
    assert tracker._time(result["latest"]) == stamp
    assert [d["sid"] for d in result["extra"]] == ["lost"]
    assert "private" not in json.dumps(result)
    assert build_report(data, tmp_path / "none", 397)["extra"][0]["sid"] == ""
    stability(root, cache, lambda *_: None, cfg)
    assert len(calls) == 1
    (folder / "new.dmp").touch()
    stability(root, cache, lambda *_: None, cfg)
    assert len(calls) == 2


def test_cyrodiil_projection_reads_inclusive_world_bounds(tmp_path):
    import struct

    from vibqa.web import ai_map

    master = tmp_path / "Oblivion.esm"
    archive = tmp_path / ai_map._ARCHIVE
    assert ai_map.bounds(master) is None
    archive.touch()
    icon = b"Menus\\Map\\world\\Cyrodiil_Resized.dds\0"
    mnam = struct.pack("<II4h", 2055, 1830, -59, 47, 59, -58)
    record = struct.pack("<4sH", b"ICON", len(icon)) + icon + struct.pack("<4sH", b"MNAM", len(mnam)) + mnam
    master.write_bytes(struct.pack("<4s4I", b"WRLD", len(record), 0, 0x3C, 0) + record)
    area = ai_map.bounds(master)
    assert area["west"] == -59 and area["north"] == 48
    assert area["columns"] == 119 and area["rows"] == 106
    assert area["width"] == 2055 and area["height"] == 1830
    assert area["url"].startswith("/api/ai/hall/cyrodiil.jpg?v=")
    # A missing texture must not turn a request into an arbitrary file read.
    app = FastAPI()
    register_ai_routes(app, tmp_path, master=master)
    with TestClient(app) as client:
        assert client.get(area["url"]).status_code == 404
    master.write_bytes(master.read_bytes().replace(b"Cyrodiil", b"WrongMap") + b"\0")
    assert ai_map.bounds(master) is None


def test_hall_lab_modes_keep_the_last_regular_save(tmp_path, monkeypatch):
    session(tmp_path, "regular", ms=1000)
    origin = save(tmp_path, "regular")
    session(tmp_path, "arena_lab_1", origin, reason="dead", ms=3000)
    save(tmp_path, "arena_lab_1")

    def saved(path, digest):
        kills = 5 if path.parent.name == origin else 17
        return dict(quests=[], stats={"People Killed": 0, "Creatures Killed": kills})

    monkeypatch.setattr(hall, "_saved", saved)
    cache = {}
    data = hall.history(tmp_path, cache, lambda *_: None)
    regular = hall.hall(data, {})
    assert (regular["lives"], regular["kills"], regular["deaths"], regular["play"]) == (1, 5, 0, 1000)
    assert regular["lab_sessions"] == 0
    all_sessions = hall.hall(data, {"labs": "include"})
    assert all_sessions["lives"] == 1 and all_sessions["kills"] == 17
    labs = hall.hall(data, {"labs": "only", "build": "398"})
    assert (labs["sessions"], labs["kills"], labs["deaths"]) == (1, 12, 1)
    assert labs["records"]["Longest survival"][0]["value"] == 3000
    assert hall.hall(data, {"labs": "only", "build": "399"})["sessions"] == 0
    # The Hall of Fame filter never drops lab evidence from build stability.
    assert len(stability(tmp_path, {}, lambda *_: None)["sessions"]) == 2


def test_lab_flag_legacy_labels_and_existing_index(tmp_path):
    for sid, options in (
        ("explicit", {"lab": True}),
        ("probe", {"lab": False, "label": "AI-480 LAB"}),
        ("lab-test", {}),
        ("collaboration", {"label": "label check"}),
        ("labyrinth", {}),
    ):
        session(tmp_path, sid)
        path = tmp_path / sid / "manifest.json"
        write(path, dict(json.loads(path.read_bytes()), options=options))
    cache = {}
    data = hall.history(tmp_path, cache, lambda *_: None)
    assert {p["sid"] for p in data if p["lab"]} == {"explicit", "probe", "lab-test"}
    assert hall.hall(data, {})["sessions"] == 2
    for entry in cache["rows"].values():
        del entry["data"]["lab"]
    assert hall.history(tmp_path, cache, lambda *_: None) == data
