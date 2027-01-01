"""H-535 regression coverage using temporary stores and an in-process server."""

from __future__ import annotations

import asyncio
import json
import os
import sqlite3
import threading
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from fastapi.testclient import TestClient

from tests.test_ai_web import _checkpoint, _client, _session
from tests.test_web_api import _make_test_cfg
from vibqa.db import Database
from vibqa.live.streamer import message
from vibqa.ops import chat_harness, quotas
from vibqa.ops.store import OpsStore
from vibqa.web import ai, ai_video
from vibqa.web.app import create_app
from vibqa.web.comparison_history import ComparisonHistory
from vibqa.web.metrics import WebUiMetrics, storage_health


@pytest.fixture
def app(tmp_path):
    return create_app(_make_test_cfg(tmp_path))


def test_retention_roll_drain_and_preserve_legacy_vacuum_mode(tmp_path):
    db = Database(tmp_path / "vibqa.sqlite")
    db.init_schema()
    insert = "INSERT INTO events(topic, created_at) VALUES (?, '')"
    with db.connect() as conn:
        assert conn.execute("PRAGMA auto_vacuum").fetchone()[0] == 2
        conn.execute("BEGIN")
        conn.executemany(insert, [("event",)] * 4010)
        assert tuple(conn.execute("SELECT min(id), max(id) FROM events").fetchone()) == (11, 4010)
        conn.execute("DROP TRIGGER events_roll")
        conn.executemany(insert, [("event",)] * 130)
        conn.commit()
    db.init_schema()
    db.drain_old_events(threading.Event())
    events = db.fetch_events_since(0, 5000)
    assert len(events) == 4000 and events[0]["id"] == 141 and events[-1]["id"] == 4140

    old = Database(tmp_path / "old.sqlite")
    with old.connect() as conn:
        conn.execute("CREATE TABLE legacy(id INTEGER)")
    old.init_schema()
    with old.connect() as conn:
        assert conn.execute("PRAGMA auto_vacuum").fetchone()[0] == 0


def test_stream_delta_omits_unchanged_fields_and_terminal_is_complete(tmp_path):
    store = OpsStore(tmp_path / "ops.sqlite")
    mid = store.add_chat_message(lead_id="agy-lead", role="assistant", status="streaming")["id"]
    delta = chat_harness._StreamDelta()
    output = dict(acc_text=[], acc_thoughts=["x" * 40000], tool_calls=[], usage={})
    store.update_chat_message(mid, **delta.changes(output))
    output["acc_text"].append("hello")
    fields = delta.changes(output)
    assert fields == {"content": "hello"}
    store.update_chat_message(mid, **fields)
    assert not delta.changes(output)
    output["tool_calls"].append({"status": "running"})
    assert set(delta.changes(output)) == {"tool_calls"}
    output["tool_calls"][0]["status"] = "done"
    output["usage"]["tokens"] = 123
    assert set(delta.changes(output)) == {"tool_calls", "usage"}
    event = store.fetch_events_since(0)[-1]
    assert event["topic"] == "chat_delta"
    partial = event["payload"]["message"]
    assert partial["partial"] and partial["thoughts_len"] == 40000
    assert partial["content"] == "hello"
    assert not {"thoughts", "tool_calls", "usage", "context"}.intersection(partial)
    done = store.update_chat_message(mid, status="done")
    assert store.fetch_events_since(0)[-1]["payload"] == {"message": done}
    assert done["thoughts"] == "x" * 40000 and "partial" not in done


def test_sse_merges_fields_at_last_position_and_terminal_replaces(app):
    db = app.state.db

    def emit(mid, **fields):
        msg = {"lead_id": "agy-lead", "id": mid, **fields}
        return db.emit_event("ops_chat_delta", {"ops_event_id": db.max_event_id() + 10, "message": msg})

    start = db.max_event_id()
    emit(1, partial=True, thoughts="idea")
    emit(2, partial=True, thoughts="stale")
    middle = db.emit_event("job", {"ok": True})
    last = emit(1, partial=True, content="answer")
    terminal = emit(2, content="finished", status="done")
    response = TestClient(app).get(f"/api/events?since_id={start}&max_polls=1")
    rows = [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")][1:]
    assert [e["id"] for e in rows] == [middle, last, terminal]
    assert rows[0]["topic"] == "job" and rows[1]["payload"]["ops_event_id"] == last + 9
    assert rows[1]["payload"]["message"] == dict(
        id=1, lead_id="agy-lead", partial=True, content="answer", thoughts="idea"
    )
    assert rows[2]["payload"]["message"] == dict(id=2, lead_id="agy-lead", status="done", content="finished")


def test_compact_chat_and_lead_scoped_full_message(app):
    client = TestClient(app)
    store = app.state.ops_store
    url = "/api/ops/chat/agy-lead"
    long = "x" * 2000
    done, live = [
        store.add_chat_message(lead_id="agy-lead", role="assistant", thoughts=long, status=status)
        for status in ("done", "streaming")
    ]
    assert client.get(url).json()["messages"] == [done, live]
    compact = client.get(url + "?compact=true").json()["messages"]
    assert compact == [
        {**done, "thoughts": long[:1600], "thoughts_len": 2000, "thoughts_truncated": True},
        live,
    ]
    path = f"/messages/{done['id']}"
    assert client.get(url + path).json() == {"message": done}
    assert client.get("/api/ops/chat/codex-lead" + path).status_code == 404


def test_telemetry_bucket_skips_character_and_incident_reads(tmp_path, monkeypatch):
    folder = _session(tmp_path, "pilot")
    _checkpoint(folder, 1, 2)
    log = folder / "flight_log" / "telemetry_10hz.jsonl"
    log.parent.mkdir()
    log.write_bytes(b'{"seq":1}\n')
    stamp = 1_800_000_000_000_000_000
    os.utime(log, ns=(stamp, stamp))
    client = _client(tmp_path)
    url = "/api/ai/sessions/pilot?since=-1&limit=120"
    first = client.get(url)
    assert first.status_code == 200
    headers = {"If-None-Match": first.headers["etag"]}
    log.write_bytes(b'{"seq":1}\n{"seq":2}\n')
    os.utime(log, ns=(stamp, stamp + 200_000_000))
    with monkeypatch.context() as patch:
        for name in ("_character", "_saved_header", "_incidents_list", "_rt_snapshot_cached", "_stats"):
            patch.setattr(ai, name, Mock(side_effect=AssertionError(name)))
        assert client.get(url, headers=headers).status_code == 304
    os.utime(log, ns=(stamp, stamp + 1_000_000_000))
    assert client.get(url, headers=headers).json()["rt"]["telemetry"]["seq"] == 2


def test_ready_frame_bypasses_saturated_waiters(tmp_path):
    folder = _session(tmp_path, "live")

    async def probe():
        blocked = asyncio.Semaphore(0)
        return await asyncio.wait_for(ai._awaited(folder, "t0007.png", blocked), timeout=1)

    assert asyncio.run(probe()) == folder / "frames" / "t0007.png"


def test_history_cache_invalidates_on_database_directory_or_oracle_change(app, monkeypatch):
    cfg, db = app.state.cfg, app.state.db
    history = ComparisonHistory(cfg, db)
    scan = Mock(wraps=history._scan)
    monkeypatch.setattr(history, "_scan", scan)
    assert history.completed([]) == history.completed([]) == []
    assert scan.call_count == 1
    db.create_build(engine_kind="viblivion", label="fresh")
    history.completed([])
    history.completed([], oracle={"version": 1})
    assert scan.call_count == 3
    stamp = cfg.artifacts_dir.stat().st_mtime_ns
    os.utime(cfg.artifacts_dir, ns=(stamp, stamp + 2_000_000_000))
    history.completed([], oracle={"version": 1})
    assert scan.call_count == 4
    history._expires = 0
    history.completed([], oracle={"version": 1})
    assert scan.call_count == 5


def test_metrics_storage_and_reset(app, monkeypatch):
    cfg = app.state.cfg
    app.state.db.emit_event("test", {})
    app.state.ops_store.emit_event("test", {})
    (cfg.artifacts_root / "runtime" / "export").mkdir(parents=True)
    queries = []
    connect = sqlite3.connect

    def trace(*args, **kwargs):
        conn = connect(*args, **kwargs)
        conn.set_trace_callback(queries.append)
        return conn

    with monkeypatch.context() as patch:
        patch.setattr(sqlite3, "connect", trace)
        storage = storage_health(cfg)
    assert queries and not any("COUNT(" in q.upper() for q in queries)
    # EventStore also mirrors its event into the WebUI log.
    for name, span in (("vibqa.sqlite", 2), ("ops.sqlite", 1)):
        info = storage[name]
        assert info["size_bytes"] > 0 and info["wal_bytes"] >= 0 and info["page_count"] > 0
        assert info["event_id_span"] == span and info["auto_vacuum"] == 2
        assert info["free_bytes"] == info["freelist_count"] * info["page_size"]
    assert storage["runtime_exports_count"] == 1

    with TestClient(app) as client:
        response = client.get("/api/ops/chat/agy-lead")
        assert response.headers["server-timing"].startswith("app;dur=")
        stats = client.get("/api/perf/webui").json()
        assert stats["requests"]["2xx"] == 1 and stats["requests"]["bytes_sent"] > 0
        assert stats["routes"]["/api/ops/chat/{lead_id}"]["samples"] == 1
        assert stats["storage"]["runtime_exports_count"] == 1
        assert client.post("/api/perf/webui/reset").json()["ok"]
        assert client.get("/api/perf/webui").json()["requests"]["total"] == 0


def test_metrics_buffers_are_bounded():
    metrics = WebUiMetrics()
    for i in range(1000):
        metrics.record(f"/api/{i}", 100, 304, 0)
    snapshot = metrics.snapshot()
    assert snapshot["requests"]["304"] == 1000
    assert snapshot["requests"]["samples"] == 512
    assert len(snapshot["routes"]) == 64 and snapshot["routes"]["other"]["samples"] == 128
    assert len(snapshot["slow_requests"]) == 50


def test_video_gauge_survives_reset_and_counts_packets():
    metrics = WebUiMetrics()
    socket = SimpleNamespace(
        app=SimpleNamespace(state=SimpleNamespace(webui_metrics=metrics)), send_bytes=AsyncMock()
    )

    async def watch():
        reader = asyncio.StreamReader()
        task = asyncio.create_task(ai_video._relay(reader, socket))
        await asyncio.sleep(0)
        metrics.reset()
        assert metrics.snapshot()["video_relay"]["active_viewers"] == 1
        reader.feed_data(message("F", b"frame") + message("S", b"sound"))
        reader.feed_eof()
        await task

    asyncio.run(watch())
    video = metrics.snapshot()["video_relay"]
    assert video["active_viewers"] == video["errors"] == 0
    assert video["frames_relayed"] == video["audio_packets_relayed"] == 1


def test_worker_and_bridge_tail_skip_cut_records(tmp_path, monkeypatch):
    diag = tmp_path / "diagnostics"
    diag.mkdir()
    log = diag / "bridge-1.jsonl"
    log.write_bytes(b"x" * 70000 + b'\n{"type":"event","content":"last"}\n')
    worker = {"worker_id": "one", "path": str(log)}
    monkeypatch.setattr(chat_harness, "list_recent_worker_peeks", lambda **kw: [worker])
    tail = chat_harness.read_worker_tail("one")
    assert tail["entries"] == [{"kind": "event", "summary": "last"}]
    status = quotas.read_bridge_and_stack_status(
        state_dir_override=tmp_path, cli_server_json_override=tmp_path / "missing", check_ports=False
    )
    assert status["bridge"]["recent_events"] == [{"type": "event", "content": "last"}]


def test_cli_environment_and_bridge_override_bypass_caches(monkeypatch, tmp_path):
    find = Mock(return_value={"codex": "test"})
    monkeypatch.setattr(chat_harness, "_find_cli_binaries", find)
    monkeypatch.setattr(chat_harness, "_CLI_CACHE", None)
    for name in ("a", "b"):
        monkeypatch.setenv("MULTI_AGENT_BRIDGE_CODEX_BIN", name)
        assert chat_harness.discover_cli_binaries() == chat_harness.discover_cli_binaries()
    assert find.call_count == 2
    bridge = Mock(return_value={"bridge": {}})
    monkeypatch.setattr(quotas, "_bridge_status", bridge)
    monkeypatch.setattr(quotas, "_BRIDGE_CACHE", {})
    for _ in range(2):
        quotas.read_bridge_and_stack_status()
        quotas.read_bridge_and_stack_status(state_dir_override=tmp_path)
    assert bridge.call_count == 3
