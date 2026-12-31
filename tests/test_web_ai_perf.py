"""Polling a moving journal must cost no more as a career gets longer."""

import json
import os
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI
from fastapi.testclient import TestClient

from vibqa.play import store
from vibqa.play.decision_stats import DecisionStatsCollector
from vibqa.play.situation_v1 import watch
from vibqa.rt_play import doings, ledger
from vibqa.web import ai, ai_soak


def _write(path, *rows):
    path.write_bytes(b"".join(json.dumps(r).encode() + b"\n" for r in rows))


def _client(root, monkeypatch):
    monkeypatch.setattr(store, "viblivion_processes", lambda: [])
    app = FastAPI()
    ai.register_ai_routes(app, root)
    return TestClient(app, base_url="http://127.0.0.1")


def _session(root):
    d = root / "ai_sessions" / "knight"
    folder = d / "situation"
    folder.mkdir(parents=True)
    at = datetime.now(UTC).isoformat()
    _write(
        d / "status.json",
        dict(
            session_id="knight",
            state="playing",
            pid=os.getpid(),
            turn=4,
            driver="rt-play",
            model="decision + planner",
            updated_at=at,
            wall_s=200,
            records=42,
            t_ms=70000,
        ),
    )
    _write(d / "manifest.json", dict(decision_mode="rt-play"))
    _write(
        d / "turns.tail.jsonl",
        dict(
            turn=42,
            actor="skill",
            compiled="turn 42\ncarry 12\n",
            after=dict(frames_run=20, gap_frames=8, settle_frames=2),
        ),
    )
    _write(folder / "choices.jsonl", dict(turn=4, at=at, tokens=250, sure=0.7, latency_s=0.25))
    _write(folder / "plans.jsonl", dict(turn=4, epoch=3, latency_s=8.5, plan={"strategy": "Find a route"}))
    _write(folder / "decisions.jsonl", dict(turn=4, source="decision", action={"type": "travel"}))
    _write(folder / "overtaken.jsonl", dict(stood_s=2, t_ms=68000))
    return d


def test_shared_tail_and_real_etag(tmp_path, monkeypatch):
    d = _session(tmp_path)
    reads = []
    records = watch.records

    def read(path, size):
        reads.append(size)
        return records(path, size)

    monkeypatch.setattr(watch, "records", read)
    url = "/api/ai/sessions/knight"
    with _client(tmp_path, monkeypatch) as client:
        first = client.get(url)
        stats = first.json()["decision_stats"]
        assert stats["schema"] == "decision-stats/1"
        assert stats["live"]["plan_epoch"] == 3
        assert stats["recent_decisions"][0]["latency_ms"] == 250
        loop = stats["window_60s"]["loop"]
        assert loop["controlled_frames"] == 12 and loop["stand_by_s"] == 2
        assert stats["session"]["loop"]["steps"] == 42
        assert stats["session"]["loop"]["duty_cycle_pct"] is None
        card = client.get("/api/ai/sessions").json()["active"][0]
        assert card["decision_health"]["duty_cycle_60s_pct"] == 60
        assert card["decision_health"]["carry_drops_60s"] == 1
        headers = {"If-None-Match": first.headers["etag"]}
        clock = time.monotonic
        with monkeypatch.context() as patch:
            patch.setattr(ai.time, "monotonic", lambda: clock() + 10)
            assert client.get(url, headers=headers).status_code == 304
        _write(d / "situation" / "overtaken.jsonl", dict(stood_s=22, t_ms=69000))
        assert (
            client.get(url, headers=headers).json()["decision_stats"]["window_60s"]["loop"]["stand_by_s"]
            == 22
        )
        assert len(reads) == 1
        _write(d / "turns.tail.jsonl", dict(after=dict(frames_run=30, gap_frames=0)))
        assert client.get(url).json()["session"]["decision_health"]["gap_60s_pct"] == 0
        assert len(reads) == 2


def test_native_stats_override_sample_and_invalidate_tag(tmp_path, monkeypatch):
    d = _session(tmp_path)
    status = json.loads((d / "status.json").read_bytes())
    status["decision_health"] = dict(health="healthy", active_layer="planner")
    _write(d / "status.json", status)
    url = "/api/ai/sessions/knight"
    with _client(tmp_path, monkeypatch) as client:
        assert (
            client.get("/api/ai/sessions").json()["active"][0]["decision_health"] == status["decision_health"]
        )
        response = client.get(url)
        snapshot = dict(schema="decision-stats/1", live={"active_layer": "planner"}, recent_decisions=[])
        _write(d / "decision_stats.json", snapshot)
        new = client.get(url, headers={"If-None-Match": response.headers["etag"]})
        assert new.json()["decision_stats"] == snapshot
        assert client.get(url, headers={"If-None-Match": new.headers["etag"]}).status_code == 304


def test_final_background_replay_changes_etag_even_after_stopping(tmp_path, monkeypatch):
    d = _session(tmp_path)
    path = d / "turns.tail.jsonl"
    path.write_bytes(b" " * watch.TAIL + b"\n" + path.read_bytes())
    url = "/api/ai/sessions/knight"
    with _client(tmp_path, monkeypatch) as client:
        first = client.get(url)
        with path.open("ab") as f:
            f.write(b'{"after":{"frames_run":20,"gap_frames":0}}\n')
        pending = client.get(url, headers={"If-None-Match": first.headers["etag"]})
        assert pending.status_code == 200
        for _ in range(100):
            updated = client.get(url, headers={"If-None-Match": pending.headers["etag"]})
            if updated.status_code == 200:
                break
            time.sleep(0.01)
        assert updated.json()["session"]["decision_health"]["gap_60s_pct"] == 20
        assert client.get(url, headers={"If-None-Match": updated.headers["etag"]}).status_code == 304


def test_idle_events_read_nothing_and_reverse_stops_at_cursor(tmp_path, monkeypatch):
    path = tmp_path / "events.jsonl"
    _write(path, *[dict(model_turn=n, payload="a" * 10000) for n in range(100)])
    assert store.last_event(tmp_path)["model_turn"] == 99
    orig = Path.open
    reads = []

    def tracked(p, *args, **kw):
        f = orig(p, *args, **kw)
        if p == path:
            read = f.read

            def bounded(size=-1):
                reads.append(size)
                return read(size)

            f.read = bounded
        return f

    monkeypatch.setattr(Path, "open", tracked)
    assert not store.tail_events(tmp_path, since=99) and not reads
    assert [r["model_turn"] for r in store.tail_events(tmp_path, since=97)] == [98, 99]
    assert reads == [65536]


def test_ledger_increments_expiry_and_truncation(tmp_path, monkeypatch):
    path = tmp_path / "calls.jsonl"
    now = time.time()
    monkeypatch.setattr(ledger.time, "time", lambda: now)
    reader = ledger.Reader(path)
    for offset in (-120, -3, -4, 0):
        row = {
            "at": datetime.fromtimestamp(now + offset, UTC).isoformat(),
            "for": "choice",
            "usd": 0.024,
            "tokens": 300,
            "session": "knight",
        }
        with path.open("a") as f:
            f.write(json.dumps(row) + "\n")
        assert reader.summary() == ledger.summary(ledger.read(path), now)
    assert reader.changed_choices() == {"knight"}
    assert not reader.changed_choices()
    now += 61
    assert reader.summary() == ledger.summary(ledger.read(path), now)
    _write(path, dict(row, calls=5, span_s=125))
    assert reader.summary() == ledger.summary(ledger.read(path), now)


def test_doings_backfills_off_request_and_reuses_finished_totals(tmp_path, monkeypatch):
    folder = tmp_path / "one"
    (folder / "situation").mkdir(parents=True)
    _write(folder / "result.json", {"verdict": "done"})
    _write(
        folder / "events.jsonl",
        dict(action={"type": "travel"}, t_ms=0, data="a" * 300000),
        dict(action={"type": "travel"}, t_ms=3000),
    )
    _write(folder / "situation" / "choices.jsonl", dict(tokens=10, action={"type": "travel"}))
    update = doings._Session.update
    threads = []

    def record(session):
        threads.append(threading.current_thread())
        update(session)

    monkeypatch.setattr(doings._Session, "update", record)
    for _ in range(2):
        busy = doings.Doings(tmp_path)
        assert busy.summary(["one"]) is None
        for _ in range(100):
            if not busy._working:
                break
            time.sleep(0.01)
        assert busy.summary([])["explore"]["played_s"] == 3
    assert len(threads) == 1 and threads[0] != threading.current_thread()


def test_metrics_reuse_immutable_rows(tmp_path, monkeypatch):
    path = tmp_path / "proc_metrics.jsonl"
    reads = []
    monkeypatch.setattr(ai_soak, "legacy", lambda p: reads.append(p) or [dict(size=p.stat().st_size)])
    path.write_bytes(b"{}\n")
    assert ai_soak._samples(path) == ai_soak._samples(path) == ({"size": 3},)
    assert reads == [path]
    path.write_bytes(b"{}\n{}\n")
    assert ai_soak._samples(path) == ({"size": 6},)
    assert len(reads) == 2


def test_infinite_legacy_metric_cannot_break_polling(tmp_path, monkeypatch):
    d = _session(tmp_path)
    _write(d / "result.json", {"nodes": [{"stash": {"quest_calls": {"spire": {"at": -float("inf")}}}}]})
    _write(d / "situation" / "forecasts.jsonl", {"scores": [0.2]})
    with _client(tmp_path, monkeypatch) as client:
        data = client.get("/api/ai/sessions/knight").json()
        assert data["situation"]["forecast"]["scores"] == [0.2]
        assert data["verdict"]["nodes"][0]["stash"]["quest_calls"]["spire"]["at"] is None


def test_commitment_changes_use_existing_card_and_detail_etags(tmp_path, monkeypatch):
    d = _session(tmp_path)
    status = json.loads((d / "status.json").read_bytes())
    ds = DecisionStatsCollector()
    ds.on_commitment_change(event="acquire", turn=4, quest="Aid", site="Gate")
    _write(d / "status.json", dict(status, decision_health=ds.card_summary()))
    _write(d / "decision_stats.json", ds.snapshot())
    url = "/api/ai/sessions/knight"
    with _client(tmp_path, monkeypatch) as client:
        card = client.get("/api/ai/sessions").json()["active"][0]
        assert "Gate" in card["decision_health"]["commitment"]
        first = client.get(url)
        assert first.json()["decision_stats"]["live"]["commitment"]["quest"] == "Aid"
        headers = {"If-None-Match": first.headers["etag"]}
        assert client.get(url, headers=headers).status_code == 304
        ds.on_commitment_change(event="reject_leave", turn=4, reason="An untried exit")
        _write(d / "decision_stats.json", ds.snapshot())
        changed = client.get(url, headers=headers)
        assert changed.json()["decision_stats"]["live"]["commitment"]["reason"] == "An untried exit"
        assert client.get(url, headers={"If-None-Match": changed.headers["etag"]}).status_code == 304
