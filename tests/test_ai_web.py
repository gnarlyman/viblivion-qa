"""AI Sessions store and WebUI routes: active/lost detection, the events tail, ETag 304s, frame serving and
path rejection."""

from __future__ import annotations

import json
import os
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from vibqa.play import store
from vibqa.web import ai as ai_web

DEAD_PID = 2_000_000_000


def _session(
    root: Path,
    sid: str,
    *,
    state: str = "playing",
    pid: int | None = None,
    result: bool = False,
    turns: int = 3,
) -> Path:
    d = root / "ai_sessions" / sid
    (d / "frames").mkdir(parents=True)
    Image.new("RGB", (800, 450), (40, 90, 160)).save(d / "frames" / "t0007.png")
    status = {
        "session_id": sid,
        "state": state,
        "goal": "go_fish",
        "goal_text": "Help the fisherman.",
        "driver": "mock",
        "model": "mock:go_fish",
        "turn": turns,
        "pid": os.getpid() if pid is None else pid,
        "latest_frame": "frames/t0007.png",
        "model_obs": {"mode": "game", "hp": 99.0, "quest": {"name": "Go Fish"}, "last": {"action": "go_to"}},
    }
    (d / "status.json").write_text(json.dumps(status), encoding="utf-8")
    (d / "manifest.json").write_text(json.dumps({"options": {"label": "t", "senses": 3}}), encoding="utf-8")
    with (d / "events.jsonl").open("w", encoding="utf-8") as fh:
        for i in range(turns):
            fh.write(
                json.dumps({"model_turn": i, "action": {"type": "wait"}, "frame": "frames/t0007.png"}) + "\n"
            )
    if result:
        (d / "result.json").write_text(
            json.dumps({"verdict": "passed", "stop_reason": "done"}), encoding="utf-8"
        )
    return d


def _client(root: Path) -> TestClient:
    app = FastAPI()
    ai_web.register_ai_routes(app, root)
    return TestClient(app)


@pytest.fixture(autouse=True)
def _no_tasklist(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(store, "viblivion_processes", lambda: [])


def test_active_lost_and_finished(tmp_path: Path) -> None:
    live = _session(tmp_path, "live")
    lost = _session(tmp_path, "lost", pid=DEAD_PID)
    done = _session(tmp_path, "done", result=True)
    assert store.is_active(live)
    assert not store.is_active(lost)
    assert not store.is_active(done)
    rows = store.active_sessions(tmp_path / "ai_sessions")
    assert [r["session_id"] for r in rows] == ["live"]
    assert store.active_sessions(tmp_path / "ai_sessions", exclude="live") == []
    slots = store.slots_in_use(tmp_path / "ai_sessions", tmp_path / "db" / "vibqa.sqlite")
    assert slots["in_use"] == 1 and slots["play_sessions"] == ["live"]

    body = _client(tmp_path).get("/api/ai/sessions").json()
    assert [c["session_id"] for c in body["active"]] == ["live"]
    states = {c["session_id"]: c["state"] for c in body["recent"]}
    assert states == {"lost": "lost", "done": "playing"}
    assert next(c for c in body["recent"] if c["session_id"] == "done")["verdict"] == "passed"


def test_tail_events_since_and_limit(tmp_path: Path) -> None:
    d = _session(tmp_path, "s", turns=50)
    assert [e["model_turn"] for e in store.tail_events(d, limit=5)] == [45, 46, 47, 48, 49]
    assert [e["model_turn"] for e in store.tail_events(d, since=47, limit=40)] == [48, 49]
    assert store.tail_events(d, since=49) == []
    # A long file is read from its tail only, and still answers a far `since`.
    with (d / "events.jsonl").open("a", encoding="utf-8") as fh:
        for i in range(50, 3000):
            fh.write(json.dumps({"model_turn": i, "why": "x" * 60}) + "\n")
    got = store.tail_events(d, since=10, limit=400)
    assert len(got) == 400 and got[-1]["model_turn"] == 2999


def test_detail_etag_and_since(tmp_path: Path) -> None:
    _session(tmp_path, "s", turns=4)
    c = _client(tmp_path)
    r = c.get("/api/ai/sessions/s")
    assert r.status_code == 200
    body = r.json()
    assert body["goal_text"] == "Help the fisherman."
    assert [e["model_turn"] for e in body["events"]] == [0, 1, 2, 3]
    assert body["events"][0]["frame_url"] == "/api/ai/sessions/s/frames/t0007.png?w=160"
    tag = r.headers["etag"]
    assert c.get("/api/ai/sessions/s", headers={"If-None-Match": tag}).status_code == 304
    assert [e["model_turn"] for e in c.get("/api/ai/sessions/s?since=2").json()["events"]] == [3]

    lst = c.get("/api/ai/sessions")
    assert c.get("/api/ai/sessions", headers={"If-None-Match": lst.headers["etag"]}).status_code == 304


def test_frames_and_thumbnails(tmp_path: Path) -> None:
    _session(tmp_path, "s")
    c = _client(tmp_path)
    full = c.get("/api/ai/sessions/s/frames/t0007.png")
    assert full.status_code == 200 and full.headers["content-type"] == "image/png"
    assert "immutable" in full.headers["cache-control"]
    thumb = c.get("/api/ai/sessions/s/frames/t0007.png?w=300")
    assert thumb.headers["content-type"] == "image/jpeg"
    from io import BytesIO

    with Image.open(BytesIO(thumb.content)) as im:
        assert im.width == 320
    assert c.get("/api/ai/sessions/s/frames/t0007.png?w=300").content == thumb.content


@pytest.mark.parametrize(
    "url",
    [
        "/api/ai/sessions/nope",
        "/api/ai/sessions/_tmp",
        "/api/ai/sessions/s/frames/status.json",
        "/api/ai/sessions/s/frames/..%2Fstatus.json",
        "/api/ai/sessions/s/frames/t0099.png",
        "/api/ai/sessions/..%2F..%2Fdb/frames/t0007.png",
        "/api/ai/sessions/s/timeline.html",
    ],
)
def test_rejects_outside_or_missing(tmp_path: Path, url: str) -> None:
    _session(tmp_path, "s")
    (tmp_path / "ai_sessions" / "_tmp").mkdir()
    (tmp_path / "ai_sessions" / "_tmp" / "status.json").write_text("{}", encoding="utf-8")
    assert _client(tmp_path).get(url).status_code == 404


def test_non_png_frame_not_served(tmp_path: Path) -> None:
    d = _session(tmp_path, "s")
    (d / "frames" / "t0008.png").write_bytes(b"<script>alert(1)</script>")
    c = _client(tmp_path)
    assert c.get("/api/ai/sessions/s/frames/t0008.png").status_code == 404
    assert c.get("/api/ai/sessions/s/frames/t0008.png?w=160").status_code == 404


def test_replace_retry_survives_reader(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    # X3_bot3 ended with PermissionError: the WebUI had status.json open as the session renamed over it.
    real = os.replace
    fails = {"n": 2}

    def flaky(a, b):  # noqa: ANN001
        if fails["n"]:
            fails["n"] -= 1
            raise PermissionError(5, "Access is denied")
        real(a, b)

    monkeypatch.setattr(store.os, "replace", flaky)
    tmp, dst = tmp_path / "status.json.tmp", tmp_path / "status.json"
    tmp.write_text("{}", encoding="utf-8")
    store.replace_retry(tmp, dst)
    assert dst.read_text(encoding="utf-8") == "{}" and fails["n"] == 0

    monkeypatch.setattr(store, "REPLACE_TRIES", 3)
    fails["n"] = 99
    tmp.write_text("{}", encoding="utf-8")
    with pytest.raises(PermissionError):
        store.replace_retry(tmp, dst)


def test_timeline_sandboxed(tmp_path: Path) -> None:
    d = _session(tmp_path, "s")
    (d / "timeline.html").write_text("<html><script>x()</script></html>", encoding="utf-8")
    r = _client(tmp_path).get("/api/ai/sessions/s/timeline.html")
    assert r.status_code == 200 and "sandbox" in r.headers["content-security-policy"]


def test_guide_distinguishes_delivery_from_legacy_after_observation(tmp_path: Path) -> None:
    d = _session(tmp_path, "guide", turns=0)
    sent = {"step": 1, "total": 2, "instruction": "Find the inn."}
    later = {"step": 2, "total": 2, "instruction": "Ask the innkeeper."}
    current = {"turn": 2, "hint": later}
    status = d / "status.json"
    status.write_text(json.dumps({**json.loads(status.read_bytes()), "guidance": current}), encoding="utf-8")
    with (d / "events.jsonl").open("a", encoding="utf-8") as fh:
        for event in [
            {"model_turn": 0, "model_obs": {"walkthrough": sent}},
            {
                "model_turn": 1,
                "guidance": {"turn": 1, "hint": sent},
                "model_obs": {"walkthrough": later},
                "guide_change": {"seq": 7, "evidence": "Entered the inn"},
                "next_hint": later,
            },
        ]:
            fh.write(json.dumps(event) + "\n")
    client = _client(tmp_path)
    result = client.get("/api/ai/sessions/guide").json()
    old, now = result["events"]
    assert old["after_hint"] == sent and "guidance" not in old
    assert now["guidance"]["hint"] == sent and now["next_hint"] == later
    assert result["guidance"] == current and result["observation"]["walkthrough"] == later
    assert client.get("/api/ai/sessions/guide?since=1").json()["guidance"] == current


def test_breadcrumb_exposure_evidence_and_review_are_independent(tmp_path: Path) -> None:
    d = _session(tmp_path, "crumbs", turns=0)
    manifest = d / "manifest.json"
    original = json.loads(manifest.read_bytes())
    snapshot = {"sha256": "abc", "entries": [{"status": "retired"}, {"status": "candidate"}]}
    manifest.write_text(json.dumps({**original, "options": {"breadcrumbs": snapshot}}), encoding="utf-8")
    hint = {
        "id": "prison-retreat",
        "turn": 4,
        "advice": "Back away from the gate.",
        "expected": "The Emperor opens a conversation.",
        "confidence": 0.4,
        "status": "candidate",
        "source": {"session_id": "NG_full_03", "turn": 2},
    }
    status = json.loads((d / "status.json").read_bytes())
    journal = d / "status.jsonl"
    journal.write_text(json.dumps({**status, "breadcrumb": hint}) + "\n", encoding="utf-8")
    events = d / "events.jsonl"
    events.write_text(json.dumps({"model_turn": 4, "breadcrumb": hint}) + "\n", encoding="utf-8")

    client = _client(tmp_path)
    url = "/api/ai/sessions/crumbs"
    before = client.get(url).json()
    assert before["breadcrumb_batch"] == {"sha256": "abc", "available": 1}
    assert before["breadcrumb"] == hint
    assert before["events"][0]["breadcrumb"] == hint
    assert "breadcrumb_events" not in before["events"][0]
    assert before["breadcrumbs_review"] is None

    evidence = {
        "id": hint["id"],
        "turn": 5,
        "shown_turn": 4,
        "state": "verified",
        "reason": "Dialogue opened with the Emperor.",
        "confidence": 0.4,
        "source": hint["source"],
        "advice": hint["advice"],
        "expected": hint["expected"],
    }
    with events.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({"model_turn": 5, "breadcrumb_events": [evidence]}) + "\n")
    with journal.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps({**status, "turn": 5}) + "\n")
    after = client.get(f"{url}?since=4").json()
    assert after["breadcrumb"] is None
    assert after["events"][0]["breadcrumb_events"] == [evidence]

    end_url = f"{url}?since=5"
    tag = client.get(end_url).headers["etag"]
    change = {"id": hint["id"], "before": 0.4, "after": 0.6, "status": "candidate", "reason": "Verified"}
    review = {"changes": [change]}
    (d / "breadcrumbs_review.json").write_text(json.dumps(review), encoding="utf-8")
    updated = client.get(end_url, headers={"If-None-Match": tag})
    assert updated.status_code == 200 and updated.headers["etag"] != tag
    assert updated.json()["breadcrumbs_review"] == review
    assert updated.json()["events"] == []
