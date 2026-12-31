"""AI Sessions store and WebUI routes: active/lost detection, the events tail, ETag 304s, frame serving and
path rejection."""

from __future__ import annotations

import asyncio
import json
import os
import threading
import time
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from PIL import Image

from vibqa.play import store, viewer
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
    return TestClient(app, base_url="http://127.0.0.1")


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


def test_vitals_stream_changes_during_one_turn_and_preserves_last_complete_sample(tmp_path):
    live = _session(tmp_path, "live")
    other = _session(tmp_path, "other")
    path = live / "vitals.jsonl"
    first = dict(hp=60, max_hp=120, mp=0, max_mp=80, fatigue=135, max_fatigue=180)
    second = {**first, "hp": 0, "mp": 30, "fatigue": -2}
    path.write_bytes((json.dumps(first) + "\n").encode())
    expected = {**first, "revision": path.stat().st_size}
    client = _client(tmp_path)
    url = "/api/ai/sessions/live"
    response = client.get(url)
    assert response.json()["session"]["vitals"] == expected
    cards = client.get("/api/ai/sessions").json()["active"]
    assert next(c for c in cards if c["session_id"] == "live")["vitals"] == expected

    async def watch():
        stream = ai_web._vitals_stream([live, other])
        try:
            event = await asyncio.wait_for(anext(stream), timeout=2)
            assert json.loads(event.removeprefix("data: ")) == {"live": expected}
            with path.open("ab", buffering=0) as writer:
                writer.write(json.dumps(second).encode())
                assert ai_web._live_vitals(live)["hp"] == 60
                writer.write(b"\n")
            event = await asyncio.wait_for(anext(stream), timeout=2)
            assert json.loads(event.removeprefix("data: ")) == {
                "live": {**second, "revision": path.stat().st_size}
            }
        finally:
            await stream.aclose()

    asyncio.run(watch())
    changed = client.get(url, headers={"If-None-Match": response.headers["etag"]})
    assert changed.json()["session"]["hp"] == 0
    assert client.get("/api/ai/vitals?sid=..").status_code == 404


def test_vitals_legacy_uses_current_attempt_without_guessing_a_maximum(tmp_path):
    d = _session(tmp_path, "old", result=True)
    status = d / "status.json"
    status.write_text(json.dumps({**json.loads(status.read_bytes()), "seq": 2, "attempt": 1}))
    mailbox = d / "mailbox_attempt1"
    mailbox.mkdir()
    obs = dict(hp=43, mp=0, fatigue=55, possessions=dict(max_hp=130, max_mp=88))
    (mailbox / "obs_000002.json").write_text(json.dumps(obs))
    card = _client(tmp_path).get("/api/ai/sessions").json()["recent"][0]
    assert card["vitals"] == dict(hp=43, max_hp=130, mp=0, max_mp=88, fatigue=55, revision=1_000_003)


def test_run_limits_do_not_label_legacy_sessions_unlimited(tmp_path):
    _session(tmp_path, "legacy")
    for sid, wall in (("open", None), ("timed", 1800)):
        d = _session(tmp_path, sid)
        opts = dict(max_turns=None, max_active_ms=None, wall_limit_s=wall)
        (d / "manifest.json").write_text(json.dumps({"options": opts}))
    body = _client(tmp_path).get("/api/ai/sessions").json()
    cards = {row["session_id"]: row for row in body["active"]}
    assert cards["open"]["unlimited"]
    assert not cards["legacy"]["unlimited"] and not cards["timed"]["unlimited"]
    assert cards["timed"]["wall_limit_s"] == 1800


def _checkpoint(d, turn, level):
    import hashlib

    name = f"{d.name}_t{turn:05d}"
    folder = d.parent / "_nodes" / name
    folder.mkdir(parents=True)
    data = f"test {name}".encode()
    (folder / "save.ess").write_bytes(data)
    receipt = dict(node_id=name, session_id=d.name, turn=turn, created_at="2026-12-16T12:01:02Z",
                   advancement=dict(level=level), save_sha256=hashlib.sha256(data).hexdigest())
    (folder / "node.json").write_text(json.dumps(receipt), encoding="utf-8")
    return receipt


def test_legacy_stamina_updates_before_status_and_uses_only_the_pinned_save(tmp_path):
    parent = _session(tmp_path, "parent", result=True)
    node = _checkpoint(parent, 1, 8)
    node["advancement"]["attributes"] = dict(Strength=55, Willpower=55, Agility=30, Endurance=68)
    path = parent.parent / "_nodes" / node["node_id"] / "node.json"
    path.write_text(json.dumps(node))
    d = _session(tmp_path, "duel")
    manifest = dict(from_node=node["node_id"], seed_save_sha256=node["save_sha256"])
    (d / "manifest.json").write_text(json.dumps(manifest))
    status = d / "status.json"
    st = json.loads(status.read_bytes())
    status.write_text(json.dumps({**st, "seq": 0, "checkpoint_id": node["node_id"]}))
    mailbox = d / "mailbox"
    mailbox.mkdir()
    (mailbox / "obs_000000.json").write_text('{"fatigue":136.762}')
    client = _client(tmp_path)
    first = client.get("/api/ai/sessions").json()["active"][0]["vitals"]
    assert first == dict(fatigue=136.762, max_fatigue=208, fatigue_estimated=True, revision=1)
    assert client.get("/api/ai/sessions/duel").json()["session"]["vitals"] == first
    assert ai_web._stream_snapshot(d) == first
    (mailbox / "obs_000001.json").write_text('{"fatigue":104}')
    assert ai_web._stream_snapshot(d) == {**first, "fatigue": 104, "revision": 2}
    (d / "manifest.json").write_text(json.dumps({**manifest, "seed_save_sha256": "wrong"}))
    assert "max_fatigue" not in ai_web._stream_snapshot(d)
    (mailbox / "obs_000002.json").write_text('{"fatigue":104, "max_fatigue":220}')
    assert ai_web._stream_snapshot(d) == dict(fatigue=104, max_fatigue=220, revision=3)


def test_character_stays_with_its_session_and_persists_in_menus(tmp_path, monkeypatch):
    d = _session(tmp_path, "a")
    _checkpoint(_session(tmp_path, "a_t00001"), 500, 6)
    client = _client(tmp_path)
    base = "/api/ai/sessions/a"
    # Two nodes can be published in the same filesystem timestamp tick on Windows.
    nodes = d.parent / "_nodes"
    stamp = nodes.stat().st_mtime_ns
    monkeypatch.setattr(ai_web.time, "time_ns", lambda: stamp)
    first = client.get(base)
    assert first.json()["character"] is None
    receipt = _checkpoint(d, 1, 2)
    os.utime(nodes, ns=(stamp, stamp))
    calls = []

    def read(root, path):
        calls.append(path.parent.name)
        return dict(level=2, name="T", records={"Murders": 0}, skills={"Blade": 37})

    monkeypatch.setattr(ai_web, "_read_character", read)
    second = client.get(base, headers={"If-None-Match": first.headers["ETag"]})
    assert second.status_code == 200
    body = second.json()
    assert body["session"]["level"] == 2
    assert body["character"]["records"]["Murders"] == 0
    assert body["character"]["node_id"] == receipt["node_id"]
    monkeypatch.setattr(ai_web.time, "time_ns", lambda: stamp + 1_000_000_000)
    assert client.get(base, headers={"If-None-Match": second.headers["ETag"]}).status_code == 304
    assert calls == ["a_t00001"]
    cards = client.get("/api/ai/sessions").json()["active"]
    assert {c["session_id"]: c["level"] for c in cards} == {"a": 2, "a_t00001": 6}
    assert len(calls) == 1
    (d.parent / "_nodes" / receipt["node_id"] / "save.ess").write_bytes(b"changed")
    assert client.get(base).json()["character"] is None
    assert len(calls) == 1


def test_location_prefers_latest_live_status_then_visible_place_then_checkpoint(tmp_path):
    d = _session(tmp_path, "pilot")
    path = d / "status.json"
    status = json.loads(path.read_bytes())
    status["model_obs"]["place"] = "Market"
    path.write_text(json.dumps(status), encoding="utf-8")
    assert ai_web._card(d)["location"] == "Market"
    status["location"] = "Near Priory"
    path.write_text(json.dumps(status), encoding="utf-8")
    assert ai_web._card(d)["location"] == "Near Priory"
    status.pop("location")
    status["model_obs"] = {"current_area": "open world", "cell": "00012345"}
    path.write_text(json.dumps(status), encoding="utf-8")
    assert ai_web._card(d)["location"] == "Cyrodiil wilderness"


def test_equipped_durability_tracks_verified_save_and_unique_live_copies(tmp_path, monkeypatch):
    from vibqa.play.apparel import Catalog, Piece, Weapon

    d = _session(tmp_path, "gear")
    catalog = Catalog(
        {"helm": Piece("Helm", 1, 3, 2, False, health=80),
         "boots": Piece("Boots", 32, 2, 2, False, health=50),
         "shirt": Piece("Shirt", 4, 0, 1, False)},
        {"axe": Weapon("Axe", "Blunt", False, 12, 1, 200, 5, False)},
    )
    monkeypatch.setattr(ai_web, "_apparel_catalog", lambda: catalog)
    items = [dict(id=key, ft=ft, count=1, equipped=True)
             for key, ft in (("axe", 33), ("helm", 20), ("boots", 20), ("shirt", 22))]

    def write_turn(complete=True):
        pos = dict(items=items, items_complete=complete)
        (d / "turns.jsonl").write_text(json.dumps(dict(turn=12, after=dict(possessions=pos))))

    write_turn()
    client = _client(tmp_path)
    url = "/api/ai/sessions/gear"
    assert client.get(url).json()["equipment"]["weapons"][0]["durability_pct"] is None
    wear = {"axe": 135.9, "helm": None, "shirt": None}
    monkeypatch.setattr(ai_web, "_read_character", lambda *_: dict(level=2, _wear=wear.copy()))
    _checkpoint(d, 7, 2)
    first = client.get(url)
    eq = first.json()["equipment"]
    assert eq["turn"] == 12 and first.json()["character"]["turn"] == 7
    assert eq["weapons"][0]["durability_pct"] == 67
    assert [row["durability_pct"] for row in eq["armor"]] == [100, None]
    assert "durability_pct" not in eq["other"][0]

    # A new checkpoint can change durability even when the live inventory hasn't changed.
    wear.update(axe=0, helm=100)
    _checkpoint(d, 11, 2)
    second = client.get(url, headers={"If-None-Match": first.headers["ETag"]})
    eq = second.json()["equipment"]
    assert eq["weapons"][0]["durability_pct"] == 0
    assert eq["armor"][0]["durability_pct"] == 125
    write_turn(complete=False)
    assert client.get(url).json()["equipment"]["weapons"][0]["durability_pct"] is None
    items[0]["count"] = 2
    items.append({**items[1], "equipped": False})
    write_turn()
    eq = client.get(url).json()["equipment"]
    assert eq["weapons"][0]["durability_pct"] == 0  # two of it, and the save marks the worn one (AI-850)
    assert eq["armor"][0]["durability_pct"] is None


def test_enchanted_gear_uses_only_the_verified_checkpoint(tmp_path, monkeypatch):
    import struct
    from types import SimpleNamespace

    from vibqa.compare import ess_diff
    from vibqa.play import affiliations, records

    def sub(tag, data):
        return tag + struct.pack("<H", len(data)) + data

    def parse(path):
        name = path.parent.name.encode()
        weapon = sub(b"FULL", name + b" dagger\0") + sub(b"DATA", struct.pack(
            "<IffIIIfH", 0, 1.4, 0.6, 0, 10, 200, 2.0, 19))
        helm = (sub(b"FULL", b"Helmet of Warding\0") + sub(b"BMDT", b"\x03\x00\x80\x00")
                + sub(b"DATA", struct.pack("<HIIf", 750, 100, 100, 12.0)))
        bodies = [("WEAP", 0xFF000001, 0, weapon), ("ARMO", 0xFF000002, 0, helm)]
        return SimpleNamespace(pc_name="Hero", pc_location="Town", parse_complete=True,
                               raw_extras={"created_form_bodies": bodies})

    monkeypatch.setattr(ess_diff, "parse_ess", parse)
    monkeypatch.setattr(ai_web.advancement, "snapshot", lambda _: {"level": 2})
    monkeypatch.setattr(affiliations, "profile", lambda *_: {})
    monkeypatch.setattr(records, "snapshot", lambda _: {})
    monkeypatch.setattr(ai_web, "inventory_and_wear", lambda _: ({}, {"FF000001": 250, "FF000002": 90}))
    monkeypatch.setattr(ai_web, "_apparel_catalog", lambda: None)
    client = _client(tmp_path)
    for sid in ("one", "two"):
        d = _session(tmp_path, sid)
        items = [dict(id=fid, ft=ft, count=1, equipped=True) for fid, ft in (
            ("FF000001", 33), ("FF000002", 20), ("FF000003", 22))]
        pos = dict(items=items, items_complete=True)
        (d / "turns.jsonl").write_text(json.dumps(dict(turn=10, after=dict(possessions=pos))))
        url = f"/api/ai/sessions/{sid}"
        for turn in (2, 7):
            node = _checkpoint(d, turn, 2)
            result = client.get(url).json()
            assert "_made" not in result["character"]
            eq = result["equipment"]
            assert eq["weapons"][0]["name"] == node["node_id"] + " dagger"
            assert eq["weapons"][0]["durability_pct"] == 125
            assert eq["armor"][0]["slots"] == ["head"]
            assert eq["armor"][0]["durability_pct"] == 90
            assert eq["heavy_count"] == 1 and eq["base_armor_total"] == 7.5
            assert [r["id"] for r in eq["other"]] == ["FF000003"]
        (d.parent / "_nodes" / node["node_id"] / "save.ess").write_bytes(b"wrong save")
        eq = client.get(url).json()["equipment"]
        assert not eq["weapons"] and not eq["armor"]


def test_only_verified_parent_can_supply_a_resumed_character(tmp_path, monkeypatch):
    receipt = _checkpoint(_session(tmp_path, "parent"), 3, 2)
    monkeypatch.setattr(ai_web, "_read_character", lambda *_: {"level": 2})
    client = _client(tmp_path)
    # Real manifests are write-once. Distinct children avoid same-size rewrites
    # within one filesystem timestamp tick hitting the previous cached manifest.
    for child, node, sha, expected in [
        ("escape", "../parent_t00003", receipt["save_sha256"], None),
        ("mismatch", "parent_t00003", "0" * 64, None),
        ("verified", "parent_t00003", receipt["save_sha256"], 2),
    ]:
        d = _session(tmp_path, child)
        manifest = {"from_node": node, "seed_save_sha256": sha}
        (d / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
        data = client.get(f"/api/ai/sessions/{child}").json()
        assert (data["character"] or {}).get("level") == expected
        assert data["session"]["level"] == expected


def test_ai_plans_are_session_local_and_survive_a_menu_and_empty_poll(tmp_path):
    d = _session(tmp_path, "first")
    _session(tmp_path, "another")
    client = _client(tmp_path)
    base = "/api/ai/sessions/"
    title = "Stock up <carefully>"
    goal = dict(horizon="short", goal=title, reason="Lost supplies", difficulty="medium",
                need="healing", minimum=2)
    change = dict(model_turn=3, actor="model", outcome="planned", action=dict(type="plan", goals=[goal]))
    check = dict(need="healing", minimum=2, observed=1, met=False, source="inventory")
    with (d / "events.jsonl").open("a", encoding="utf-8") as writer:
        for ev in (change, dict(model_turn=4, model_obs=dict(your_plan=dict(short=dict(
                goal=title, personal_check=check)))), dict(model_turn=5, model_obs=dict(mode="menu"))):
            writer.write(json.dumps(ev) + "\n")
    res = client.get(base + "first?since=5")
    body = res.json()
    assert not body["events"] and body["session"]["priority"] == title
    assert body["plan"]["goals"][0]["personal_check"] == check
    assert body["plan"]["model_turn"] == 3 and body["plan"]["source_session"] == "first"
    assert client.get(base + "another").json()["plan"] is None
    cached = client.get(base + "first?since=5", headers={"If-None-Match": res.headers["etag"]})
    assert cached.status_code == 304
    with (d / "events.jsonl").open("a", encoding="utf-8") as writer:
        writer.write(json.dumps({**change, "model_turn": 6, "action": dict(type="plan", goals=[])}) + "\n")
    assert client.get(base + "first").json()["plan"] is None
    status = json.loads((d / "status.json").read_bytes())
    plan = dict(source_session="ancestor", model_turn=42, goals=[dict(horizon="long", goal="Reach the city",
                reason="Find work", difficulty="unknown")])
    (d / "status.json").write_text(json.dumps({**status, "plan": plan}))
    assert client.get(base + "first").json()["plan"] == plan
    # Keep the inherited plan visible, but only promote it for a matching campaign goal.
    assert client.get(base + "first").json()["session"]["priority"] == "Help the fisherman"
    ancestor = _session(tmp_path, "ancestor")
    manifest = ancestor / "manifest.json"
    manifest.write_text(json.dumps({"goal": "new_game"}))
    assert client.get(base + "first").json()["session"]["priority"] == "Help the fisherman"
    manifest.write_text(json.dumps({"goal": "go_fish"}))
    assert client.get(base + "first").json()["session"]["priority"] == "Reach the city"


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


def test_frame_urls_include_session_birth_version_when_present(tmp_path: Path) -> None:
    d = _session(tmp_path, "reused", turns=2)
    status_path = d / "status.json"
    st = json.loads(status_path.read_text(encoding="utf-8"))
    born_a, born_b = 134431207147155389, 134431210991234567
    st["pid_started"] = born_a
    status_path.write_text(json.dumps(st), encoding="utf-8")
    c = _client(tmp_path)

    detail_a = c.get("/api/ai/sessions/reused").json()
    assert detail_a["session"]["frame"] == f"/api/ai/sessions/reused/frames/t0007.png?v={born_a:x}"
    want_thumb = f"/api/ai/sessions/reused/frames/t0007.png?v={born_a:x}&w=160"
    assert detail_a["events"][0]["frame_url"] == want_thumb
    assert c.get(detail_a["session"]["frame"]).status_code == 200
    assert c.get(detail_a["events"][0]["frame_url"]).status_code == 200

    st["pid_started"] = born_b
    status_path.write_text(json.dumps(st), encoding="utf-8")
    detail_b = c.get("/api/ai/sessions/reused").json()
    assert detail_b["session"]["frame"] == f"/api/ai/sessions/reused/frames/t0007.png?v={born_b:x}"
    assert detail_b["session"]["frame"] != detail_a["session"]["frame"]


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
def test_rejects_outside_or_missing(tmp_path: Path, url: str, monkeypatch) -> None:
    monkeypatch.setattr(ai_web, "FRAME_WAIT_S", 0.0)
    _session(tmp_path, "s")
    (tmp_path / "ai_sessions" / "_tmp").mkdir()
    (tmp_path / "ai_sessions" / "_tmp" / "status.json").write_text("{}", encoding="utf-8")
    assert _client(tmp_path).get(url).status_code == 404


@pytest.mark.parametrize("query", ["", "?w=160"])
def test_a_picture_named_before_it_is_ready_is_waited_for(tmp_path: Path, query: str) -> None:
    """AI-640: in real time a turn names its picture before it is converted, and the page asks at once."""
    d = _session(tmp_path, "s")
    c, whole = _client(tmp_path), (d / "frames" / "t0007.png").read_bytes()
    (d / "frames" / "t0008.png").write_bytes(whole[:-40])  # half of it is on disk
    later = threading.Timer(0.3, (d / "frames" / "t0008.png").write_bytes, [whole])
    later.start()
    got = c.get(f"/api/ai/sessions/s/frames/t0008.png{query}")
    later.join()
    assert got.status_code == 200
    assert got.content == c.get(f"/api/ai/sessions/s/frames/t0007.png{query}").content
    (d / "result.json").write_text("{}", encoding="utf-8")  # it is over: nothing more will come
    began = time.monotonic()
    assert c.get(f"/api/ai/sessions/s/frames/t0009.png{query}").status_code == 404
    assert time.monotonic() - began < 1.0


def test_a_picture_is_written_when_all_of_it_is_there(tmp_path: Path, monkeypatch) -> None:
    bmp, png = tmp_path / "f.bmp", tmp_path / "t0001.png"
    Image.new("RGB", (64, 48), (1, 2, 3)).save(bmp)
    there, real = [], Image.Image.save

    def save(im, at, *a, **kw):
        real(im, at, *a, **kw)
        there.append(png.exists())

    monkeypatch.setattr(Image.Image, "save", save)
    assert viewer.bmp_to_png(bmp, png) and there == [False] and ai_web._written(png)
    bmp.write_bytes(b"BM")
    assert not viewer.bmp_to_png(bmp, tmp_path / "t0002.png")
    assert sorted(p.name for p in tmp_path.iterdir()) == ["f.bmp", "t0001.png"]


def test_non_png_frame_not_served(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.setattr(ai_web, "FRAME_WAIT_S", 0.0)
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


def test_tracked_goals_are_passed_on_and_malformed_ones_are_not(tmp_path):
    from vibqa.web import ai

    goal = {"id": "hammers", "goal": "Repair hammers", "have": 1, "target": 10, "state": "open",
            "horizon": "now"}
    plan = {"tracked": True, "goals": [goal, *({**goal, "horizon": "later"} for _ in range(17))]}
    assert ai._session_plan(tmp_path, {"plan": plan}) == plan
    assert ai._session_plan(tmp_path, {"plan": {**plan, "goals": [{**goal, "horizon": "short"}]}}) is None


def _lines(path: Path, *rows: dict) -> None:
    path.parent.mkdir(exist_ok=True)
    path.write_text("".join(json.dumps(row) + "\n" for row in rows), encoding="utf-8")


def test_turns_and_the_current_action_name_what_they_are_about(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Actions carry only a reference or a list position. The observation before the turn has the name."""
    monkeypatch.setattr(ai_web, "_LIST_TTL_S", 0)
    d = _session(tmp_path, "s")
    wolf = {"ref": "FF000F5C", "name": "Wolf", "type": "CREA", "dist": 300}
    door = {"ref": "0001A", "name": "Wood Door", "type": "DOOR", "leads_to": "Tamriel"}
    seen = [
        {"nearby": [wolf], "target": door, "menu": {}},
        {"nearby": [], "target": None, "menu": {"options": [{"i": 4, "label": "Rumors"}]}},
        {"nearby": [{**wolf, "dead": True}], "survey": [{"i": 0, "name": "Chorrol", "ref": "0002B"}]},
    ]
    actions = [{"type": "wait"}, {"type": "attack", "ref": "FF000F5C"}, {"type": "menu_select", "option": 4}]
    _lines(d / "events.jsonl", *(
        {"model_turn": i, "action": action, "model_obs": obs, "frame": "frames/t0007.png"}
        for i, (action, obs) in enumerate(zip(actions, seen, strict=True))
    ))  # fmt: skip
    decisions = d / "situation" / "decisions.jsonl"
    _lines(decisions, {"turn": 3, "source": "model", "action": {"type": "travel", "option": 0}, "why": "Go"})
    c = _client(tmp_path)
    body = c.get("/api/ai/sessions/s").json()
    assert [ev.get("target") for ev in body["events"]] == [
        None, {"name": "Wolf", "type": "CREA", "ref": "FF000F5C"}, {"name": "Rumors"}
    ]  # fmt: skip
    # The turn before is read for its observation. It is not sent again.
    later = c.get("/api/ai/sessions/s?since=0&limit=1").json()["events"]
    assert [ev["model_turn"] for ev in later] == [2]
    first = c.get("/api/ai/sessions/s?since=0").json()["events"]
    assert [ev["model_turn"] for ev in first] == [1, 2] and first[0]["target"]["name"] == "Wolf"
    assert body["session"]["now"] == {
        "turn": 3, "source": "model", "action": {"type": "travel", "option": 0}, "why": "Go", "note": None,
        "target": {"name": "Chorrol", "ref": "0002B"},
    }  # fmt: skip

    # A new decision is news, also for the list, though neither the status nor the events changed.
    tag = c.get("/api/ai/sessions?recent=0").headers["etag"]
    _lines(decisions, {"turn": 3, "source": "model", "action": {"type": "attack", "ref": "FF000F5C"}})
    later = c.get("/api/ai/sessions?recent=0", headers={"If-None-Match": tag})
    assert later.status_code == 200
    assert later.json()["active"][0]["now"]["target"] == {
        "name": "Wolf", "type": "CREA", "ref": "FF000F5C", "dead": True
    }  # fmt: skip


@pytest.mark.parametrize(
    ("rows", "now"),
    [
        ([], None),  # Classic does not log its decisions
        ([{"turn": 2, "action": {"type": "wait"}}], {"turn": 3, "thinking": True}),
        ([{"turn": None, "action": "torn"}], {"turn": 3, "thinking": True}),
    ],
)
def test_a_session_between_two_turns_is_thinking(tmp_path: Path, rows: list, now: dict | None) -> None:
    d = _session(tmp_path, "s")
    if rows:
        _lines(d / "situation" / "decisions.jsonl", *rows)
    c = _client(tmp_path)
    assert c.get("/api/ai/sessions/s").json()["session"]["now"] == now
    assert c.get("/api/ai/sessions").json()["active"][0]["now"] == now


def test_the_first_turn_is_zero(tmp_path: Path) -> None:
    d = _session(tmp_path, "s", turns=0)
    _lines(d / "situation" / "decisions.jsonl", {"turn": 0, "source": "model", "action": {"type": "wait"}})
    now = _client(tmp_path).get("/api/ai/sessions/s").json()["session"]["now"]
    assert now["turn"] == 0 and now["action"] == {"type": "wait"}


def test_a_picture_still_being_written_is_not_named(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The shim names a picture before its last byte is on disk. The dashboard then answered 404 (AI-395)."""
    monkeypatch.setattr(ai_web, "_LIST_TTL_S", 0)
    d = _session(tmp_path, "s")
    frames = d / "frames"
    whole = (frames / "t0007.png").read_bytes()
    status = json.loads((d / "status.json").read_text(encoding="utf-8"))
    status["latest_frame"] = "frames/t0008.png"
    (d / "status.json").write_text(json.dumps(status), encoding="utf-8")
    c = _client(tmp_path)

    def shown() -> list[str]:
        cards = [c.get("/api/ai/sessions/s").json()["session"], c.get("/api/ai/sessions").json()["active"][0]]
        return [card["frame"].rsplit("/", 1)[-1] for card in cards]

    assert shown() == ["t0007.png"] * 2  # not there yet
    (frames / "t0008.png").write_bytes(whole[:-20])
    assert shown() == ["t0007.png"] * 2  # half of it
    (frames / "t0008.png").write_bytes(whole)
    assert shown() == ["t0008.png"] * 2


def test_old_sessions_are_found_by_the_words_in_their_names(tmp_path: Path) -> None:
    for i, sid in enumerate(("lab_gate", "gauntlet_boar_backpedal", "lab_night", "gauntlet_troll_backpedal")):
        d = _session(tmp_path, sid, result=True)
        os.utime(d, (1_000 + i, 1_000 + i))
    _session(tmp_path, "lab_backpedal_live")
    client = _client(tmp_path)

    def found(words: str) -> list[str]:
        return [r["session_id"] for r in client.get("/api/ai/find", params={"q": words}).json()["recent"]]

    both = {"gauntlet_troll_backpedal", "gauntlet_boar_backpedal"}
    assert set(found("back-pedal")) == set(found("BACKPEDAL")) == both
    assert found("troll")[0] == "gauntlet_troll_backpedal"
    assert set(found("lab")) == {"lab_gate", "lab_night"}
    assert found("") == found("dragon") == found("-") == []
    # The page shows the label. The folders of the lab fights are only dates.
    d = _session(tmp_path, "20261218_225058_46bf", result=True)
    (d / "manifest.json").write_text(json.dumps({"options": {"label": "lab-backpedal-17"}}), encoding="utf-8")
    for words in ("lab-backpedal", "lab backpedal", "lab-backpedal-17"):
        assert found(words)[0] == "20261218_225058_46bf"
    assert both < set(found("lab-backpedal"))


def test_a_session_whose_pictures_were_cleaned_up_names_none(tmp_path: Path) -> None:
    d = _session(tmp_path, "old", result=True)
    client = _client(tmp_path)
    assert client.get("/api/ai/find", params={"q": "old"}).json()["recent"][0]["frame"]
    (d / "frames" / "t0007.png").unlink()
    (d / "frames").rmdir()
    assert client.get("/api/ai/find", params={"q": "old"}).json()["recent"][0]["frame"] is None
    detail = client.get("/api/ai/sessions/old").json()
    assert detail["events"] and all(e["frame_url"] is None for e in detail["events"])


def test_the_rarer_word_of_a_search_counts_for_more() -> None:
    names = [Path(n) for n in ("lab_a", "lab_b", "lab_c", "lab_d", "boar_backpedal", "troll_backpedal")]
    assert [d.name for d in ai_web.matching(names, "lab backpedal")] == [
        "boar_backpedal", "troll_backpedal", "lab_a", "lab_b", "lab_c", "lab_d"]
    assert ai_web.matching([], "lab") == []


def test_the_situation_is_that_of_the_last_step_not_of_the_last_decision(tmp_path: Path) -> None:
    """A whole fight is one decision: the page said "None nearby" in the middle of it (AI-775)."""
    foe = {"ref": "0xFF000DC0", "base": "0x0003DB27", "ft": 35, "pos": [0, 90, 0], "hostile": 1, "dead": 0,
           "hp": 12}
    step = {"world_frame": 600, "cell_id": "0x00003156", "mode": 1, "pos": [0, 0, 0], "rot": [0, 0], "hp": 90,
            "nearby": [foe], "body": {"weapon_out": 1}}
    for sid in ("fight", "classic"):
        d = _session(tmp_path, sid)
        _lines(d / "events.jsonl", {"model_turn": 1, "model_obs": {
            "mode": "game", "cell": "00003156", "pos": [9, 9, 9], "body": {"weapon_out": False},
            "nearby": [{"ref": "FF000DC0", "name": "Plugin Marauder"}]}})
        _lines(d / "turns.jsonl", {"turn": 1, "after": step})
    _lines(tmp_path / "ai_sessions/fight/situation/beliefs.jsonl", {"revision": 7, "hostiles": []})
    client = _client(tmp_path)
    body = client.get("/api/ai/sessions/fight").json()
    belief = body["situation"]["belief"]
    assert [(h["name"], h["dist"], h["hp"]) for h in belief["hostiles"]] == [("Plugin Marauder", 90.0, 12.0)]
    exchange = body["situation"]["forecast"]["exchange"]
    assert belief["revision"] == 7 and exchange["focus_order"] == ["FF000DC0"]
    assert body["observation"]["pos"] == [0, 0, 0] and body["observation"]["body"]["weapon_out"] is True
    # A session without the model gets the same view, and one with nothing but odd records keeps its page.
    assert client.get("/api/ai/sessions/classic").json()["situation"]["belief"]["hostiles"]
    _lines(tmp_path / "ai_sessions/classic/turns.jsonl", {"after": {"world_frame": 1, "cell_id": 5, "mode": 1,
                                                                    "pos": ["x"], "nearby": [{}]}})
    assert client.get("/api/ai/sessions/classic").json()["situation"] is None


def test_a_listed_session_has_the_name_of_its_character(tmp_path: Path) -> None:
    receipt = _checkpoint(_session(tmp_path, "a"), 3, 2)
    save = tmp_path / "ai_sessions/_nodes" / receipt["node_id"] / "save.ess"
    head = b"TES4SAVEGAME" + bytes(2 + 16 + 12)
    save.write_bytes(head + b"\x06Elara\x00" + (3).to_bytes(2, "little") + b"\x05Weye\x00")
    _session(tmp_path, "new")
    cards = {c["session_id"]: c for c in _client(tmp_path).get("/api/ai/sessions").json()["active"]}
    assert (cards["a"]["character_name"], cards["a"]["level"]) == ("Elara", 2)
    assert cards["new"]["character_name"] is None


def test_what_they_were_doing_is_told_by_calls_and_time_played(tmp_path) -> None:
    from vibqa.rt_play import doings, ledger

    d = tmp_path / "ai_sessions" / "rt_a"
    (d / "situation").mkdir(parents=True)

    def step(turn: int, s: float, action: str, menu: str | None = None) -> str:
        return json.dumps({"model_turn": turn, "t_ms": s * 1000, "action": {"type": action},
                           "model_obs": {"menu": {"kind": menu}} if menu else {}})

    def choice(turn: int, action: str, tokens: int = 1000) -> str:
        ledger.note(tmp_path / "ai_sessions" / ledger.NAME, provider="p", model="m", about=ledger.CHOICE,
                    tokens=tokens, usd=0.0001, session="rt_a")
        return json.dumps({"turn": turn, "action": {"type": action}, "tokens": tokens, "cost_usd": 0.0001})

    steps, choices = d / "events.jsonl", d / "situation" / "choices.jsonl"
    steps.write_text("\n".join([step(1, 10, "travel"), step(2, 40, "ask", "dialogue"),
                                step(3, 45, "menu_select", "dialogue"), step(4, 65, "attack"), ""]))
    choices.write_text("\n".join([choice(2, "ask"), choice(3, "menu_select"), choice(4, "attack", 0), ""]))
    client = _client(tmp_path)
    told = client.get("/api/ai/usage").json()["doing"]
    assert told["talk"] == {"calls": 2, "tokens": 2000, "usd": 0.0002, "played_s": 35}
    assert told["fight"] == {"calls": 0, "tokens": 0, "usd": 0, "played_s": 20}  # a step without a question
    assert set(told) == {*doings.SHOWN, doings.STAND_BY}

    # Only what was added is read, and a session that begins anew is not counted twice.
    busy = doings.Doings(tmp_path / "ai_sessions")
    busy.FRESH = -1.0
    assert busy.summary(["rt_a", "gone"])["talk"]["calls"] == 2
    with steps.open("a") as f:
        f.write(step(5, 70, "loot", "container") + "\n" + step(6, 72, "press"))
    with choices.open("a") as f:
        f.write(choice(5, "loot") + "\n" + choice(6, "press") + "\n")
    told = busy.summary(["rt_a"])
    assert told["gather"]["calls"] == 2 and told["gather"]["played_s"] == 5 and told["talk"]["calls"] == 2
    steps.write_text(step(1, 5, "travel") + "\n")
    choices.write_text(choice(1, "travel") + "\n")
    told = busy.summary(["rt_a"])
    assert told["explore"]["calls"] == 1 and told["talk"]["calls"] == 0


def test_every_action_belongs_to_something_the_page_shows() -> None:
    from vibqa.play.v3 import ACTION_TYPES_CLEAN
    from vibqa.rt_play import doings

    about = {"look", "move", "activate", "go_to", "surface", "survey", "travel", "fast_travel", "rejoin_path",
             "follow", "press", "menu_select", "plan", "consult", "inspect", "sit", "snap_pathgrid",
             "console", "done", "give_up"}
    left = {a for a in ACTION_TYPES_CLEAN if doings.group(a, None) == doings.EXPLORE}
    assert left <= about, "say in doings._ACTIONS what these belong to"

def test_tail_window_ignores_partial_records_and_refreshes_on_finish(tmp_path, monkeypatch):
    from vibqa.web import ai

    path = tmp_path / "turns.tail.jsonl"
    path.write_bytes(b'{"turn":1}\n{"turn":2}\n{"turn":3')
    assert ai._tail_rows(path, 1) == [{"turn": 2}]
    monkeypatch.setattr(ai.time, "monotonic", lambda: 15.0)
    key = ai._tail_key(tmp_path, path)
    with path.open("ab") as stream:
        stream.write(b"}\n")
    assert ai._tail_key(tmp_path, path) == key
    monkeypatch.setattr(ai.time, "monotonic", lambda: 16.6)
    assert ai._tail_key(tmp_path, path) != key
    (tmp_path / "result.json").touch()
    assert ai._tail_key(tmp_path, path) == ai._sig(path)
