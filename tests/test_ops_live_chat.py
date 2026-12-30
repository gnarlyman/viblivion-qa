"""Exercise real pipes, process lifetimes and SQLite without starting any provider."""

from __future__ import annotations

import sys
import threading
import time
from pathlib import Path

import pytest

from vibqa.ops import chat_harness
from vibqa.ops.chat_harness import LeadChatCoordinator
from vibqa.ops.store import OpsStore

_CHILD = r"""
import json, sys, time
from pathlib import Path

def send(**event):
    print(json.dumps(event), flush=True)

def read():
    return json.loads(input())

def record(prompt):
    with Path("turns").open("a", encoding="utf8") as f:
        print(json.dumps([prompt, session]), file=f)

harness, session = sys.argv[1:]
if harness == "claude":
    first = read()
    prompt = first["message"]["content"]
    record(prompt)
    send(type="system", session_id="claude-thread")
    if prompt == "start":
        send(type="assistant", message={"content":[{"type":"text","text":"Before"}]})
        follow = read()
        assert follow["message"]["content"].endswith("follow")
        send(type="user", isReplay=True, uuid=follow["uuid"], message=follow["message"])
        send(type="assistant", message={"content":[{"type":"text","text":"After"}]})
    elif prompt == "crash":
        read()
        sys.exit(2)
    send(type="result", result="complete")
    assert not sys.stdin.read()
elif harness == "agy":
    prompt = read()["message"]["content"]
    record(prompt)
    send(event="init", conversation_id="agy-thread")
    if prompt == "start":
        out = {"step_type":"agent_response", "text_delta":"working"}
        send(event="step_update", step_update=out)
        time.sleep(12)
    send(event="result", result={"response":prompt})
else:
    assert read()["method"] == "initialize"
    send(id=1, result={})
    assert read()["method"] == "initialized"
    thread = read()
    assert thread["method"] == ("thread/resume" if session else "thread/start")
    if session:
        assert thread["params"]["threadId"] == "thread"
    send(id=2, result={"thread":{"id":"thread"}})
    turn = read()
    prompt = turn["params"]["input"][0]["text"]
    record(prompt)
    send(id=3, result={"turn":{"id":"turn"}})
    if prompt in ("start", "reject"):
        steer = read()
        assert steer["method"] == "turn/steer"
        assert steer["params"]["expectedTurnId"] == "turn"
        assert steer["params"]["threadId"] == "thread"
        if prompt == "reject":
            send(id=steer["id"], error={"message":"turn already ended"})
        else:
            send(id=steer["id"], result={"turnId":"turn"})
    params = {"threadId":"thread", "turnId":"turn"}
    send(method="item/agentMessage/delta", params=dict(params, itemId="item",delta="answer"))
    item = {"id":"item","type":"agentMessage","text":"answer"}
    send(method="item/completed", params=dict(params,item=item))
    send(method="turn/completed", params={"threadId":"other","turn":{"id":"turn","status":"failed"}})
    send(method="turn/completed", params={"threadId":"thread","turn":{"id":"turn","status":"completed"}})
    assert not sys.stdin.read()
"""


@pytest.fixture
def fake_providers(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    child = tmp_path / "provider.py"
    child.write_text(_CHILD, encoding="utf8")
    monkeypatch.setattr(
        chat_harness,
        "discover_cli_binaries",
        lambda: dict.fromkeys(("claude", "codex", "agy"), sys.executable),
    )
    build = LeadChatCoordinator._build_command

    def command(**kwargs):
        cmd, payload = build(**kwargs)
        if kwargs["harness"] == "claude":
            assert "--replay-user-messages" in cmd
        if kwargs["harness"] == "codex":
            assert cmd[1:] == ["app-server", "--listen", "stdio://"]
        if kwargs["harness"] == "agy":
            assert "--no-server" in cmd
        if kwargs["harness"] == "agy" and kwargs["native_session_id"]:
            assert cmd[-2:] == ["--conversation", "agy-thread"]
        return [sys.executable, str(child), kwargs["harness"], kwargs["native_session_id"]], payload

    monkeypatch.setattr(LeadChatCoordinator, "_build_command", staticmethod(command))


@pytest.fixture
def chat(tmp_path: Path, fake_providers):
    store = OpsStore(tmp_path / "ops.sqlite", pool_root=tmp_path / "pool")
    coordinator = LeadChatCoordinator(store, workdir=tmp_path)
    yield coordinator
    for lead in store.list_chat_leads():
        coordinator.interrupt(lead["lead_id"])


def wait_for(chat, lid, key="status", value="idle"):
    deadline = time.monotonic() + 30
    while time.monotonic() < deadline:
        if chat.store.get_chat_lead(lid)[key] == value:
            return chat.store.list_chat_messages(lid)
        time.sleep(0.02)
    pytest.fail(str(chat.store.list_chat_messages(lid)))


@pytest.mark.parametrize("lid", ["claude-lead", "codex-lead"])
def test_live_send_preserves_task_and_queues_peers(chat, lid):
    chat.send_user_message(lid, "start")
    sent = chat.send_user_message(lid, "follow", context={"route": "ai"})
    assert not sent["queued"] and sent["user_message"]["delivery"] == "pending"
    assert chat.send_user_message(lid, "later", delivery="queue")["queued"]
    assert chat.send_user_message(lid, "peer", context={"peer_from": "@agy-lead"})["queued"]
    messages = wait_for(chat, lid)
    assert messages[2]["delivery"] == "delivered"
    assert all(m["status"] == "done" for m in messages)
    answers = [m["content"] for m in messages if m["role"] == "assistant" and m["content"]]
    assert answers == (
        ["Before", "After", "complete", "complete"] if lid == "claude-lead" else ["answer"] * 3
    )
    assert len((chat.workdir / "turns").read_text().splitlines()) == 3


def test_rejected_steer_becomes_one_followup_on_same_thread(chat):
    chat.send_user_message("codex-lead", "reject")
    chat.send_user_message("codex-lead", "retry")
    messages = wait_for(chat, "codex-lead")
    assert messages[2]["delivery"] == ""
    assert messages[-1]["content"] == "answer"
    assert (chat.workdir / "turns").read_text().splitlines() == ['["reject", ""]', '["retry", "thread"]']


def test_lost_ack_is_not_retried(chat):
    chat.send_user_message("claude-lead", "crash")
    chat.send_user_message("claude-lead", "uncertain")
    messages = wait_for(chat, "claude-lead")
    assert messages[1]["status"] == "error"
    assert messages[2]["delivery"] == "unconfirmed"
    assert len(messages) == 3


def test_agy_force_targets_only_current_turn_and_keeps_fifo(chat):
    lid = "agy-lead"
    first = chat.send_user_message(lid, "start")
    turn = first["assistant_message"]["id"]
    wait_for(chat, lid, "native_session_id", "agy-thread")
    for _ in range(100):
        if chat.store.list_chat_messages(lid)[1]["content"]:
            break
        time.sleep(0.02)
    assert chat.store.list_chat_messages(lid)[1]["content"] == "working"
    assert chat.send_user_message(lid, "later")["queued"]
    assert not chat.interrupt(lid, expected_turn_id=turn + 1)["interrupted"]
    with pytest.raises(ValueError):
        chat.reset_session(lid)
    for target, expected, ctx in (
        (lid, turn + 1, {}),
        (lid, None, {}),
        (lid, turn, {"peer_from": "codex-lead"}),
        ("claude-lead", turn, {}),
        ("codex-lead", turn, {}),
    ):
        with pytest.raises(ValueError):
            chat.send_user_message(target, "bad", delivery="force", expected_turn_id=expected, context=ctx)
    force = chat.send_user_message(lid, "urgent", delivery="force", expected_turn_id=turn)
    assert force["user_message"]["delivery"] == "priority"
    messages = wait_for(chat, lid)
    answers = [m for m in messages if m["role"] == "assistant"]
    assert answers[0]["status"] == "interrupted"
    assert [m["content"] for m in answers[1:]] == ["urgent", "later"]
    assert (chat.workdir / "turns").read_text().splitlines()[1:] == [
        '["urgent", "agy-thread"]',
        '["later", "agy-thread"]',
    ]


def test_stop_cancels_without_sending(chat):
    lid = "agy-lead"
    first = chat.send_user_message(lid, "start")
    wait_for(chat, lid, "native_session_id", "agy-thread")
    assert chat.interrupt(lid, expected_turn_id=first["assistant_message"]["id"])["interrupted"]
    assert wait_for(chat, lid)[-1]["status"] == "interrupted"


def test_restart_recovers_only_unsent_inputs(tmp_path):
    store = OpsStore(tmp_path / "ops.sqlite")
    for state in ("pending", "sending"):
        store.add_chat_message(lead_id="claude-lead", role="user", delivery=state)
    LeadChatCoordinator(store, workdir=tmp_path, auto_drain_queued=False)
    first, second = store.list_chat_messages("claude-lead")
    assert first["status"] == "queued"
    assert second["delivery"] == "unconfirmed"


def test_ui_restart_preserves_live_input_queued_work_and_events(tmp_path, fake_providers, monkeypatch):
    from fastapi import FastAPI
    from fastapi.testclient import TestClient

    from vibqa.config import AppConfig
    from vibqa.db import Database
    from vibqa.ops.chat_service import ChatClient, serve
    from vibqa.web.ops import register_ops_routes

    cfg = AppConfig(
        repo_root=tmp_path,
        artifacts_root=tmp_path / "var",
        game_dir=tmp_path / "game",
        retail_exe=tmp_path / "game" / "Oblivion.exe",
        standins_dir=tmp_path / "standins",
        viblivion_repo=tmp_path / "viblivion",
    )
    db = Database(cfg.db_path)
    db.init_schema()
    store = OpsStore(cfg.artifacts_root / "db" / "ops.sqlite")
    client = ChatClient(store, tmp_path)
    stop = threading.Event()
    owner = threading.Thread(target=serve, args=(cfg.artifacts_root, tmp_path, stop), daemon=True)
    owner.start()
    for _ in range(200):
        if client.status()["online"]:
            break
        time.sleep(0.02)
    assert client.status()["online"]

    def new_web():
        app = FastAPI()
        register_ops_routes(app, cfg, db)
        return TestClient(app)

    def no_spawn(*args, **kwargs):
        pytest.fail("A second chat service was started")

    monkeypatch.setattr(
        ChatClient, "_start_if_needed", lambda self: None if self.status()["online"] else no_spawn()
    )
    url = "/api/ops/chat/claude-lead"
    try:
        with new_web() as web:
            first = web.post(url + "/send", json={"text": "start"}).json()
            turn = first["assistant_message"]["id"]
            assert web.post(url + "/send", json={"text": "later", "delivery": "queue"}).json()["queued"]
        # A duplicate owner must exit before trying to reconcile the running turn.
        duplicate = threading.Thread(target=serve, args=(cfg.artifacts_root, tmp_path, stop), daemon=True)
        duplicate.start()
        duplicate.join(timeout=2)
        assert not duplicate.is_alive()
        with new_web() as web:
            assert web.get(url).json()["lead"]["active_turn_id"] == turn
            assert web.post(url + "/reset").status_code == 409
            assert web.post(url + "/interrupt?expected_turn_id=999").json()["interrupted"] is False
            assert web.post(url + "/send", json={"text": "bad", "delivery": "force"}).status_code == 422
            assert not web.post(url + "/send", json={"text": "follow"}).json()["queued"]
        messages = wait_for(client, "claude-lead")
        assert [m["content"] for m in messages if m["role"] == "assistant"] == ["Before", "After", "complete"]
        assert all(m["status"] == "done" for m in messages)
        assert [m["content"] for m in messages if m["delivery"] == "delivered"] == ["follow"]
        assert any(e["topic"] == "ops_chat_delta" for e in db.fetch_events_since(0, 100))
        with new_web() as web:
            assert web.get(url).json()["messages"] == messages
            assert web.post(url + "/reset").json()["lead"]["native_session_id"] == ""
    finally:
        stop.set()
        owner.join(timeout=3)
    assert not client.status()["online"]


def test_reading_history_cannot_reconcile_or_spawn(tmp_path, monkeypatch):
    from vibqa.ops import chat_service
    from vibqa.ops.chat_service import ChatClient, ChatUnavailable

    store = OpsStore(tmp_path / "db" / "ops.sqlite")
    entry = store.add_chat_message(lead_id="agy-lead", role="assistant", status="streaming")
    store.update_chat_lead("agy-lead", status="running", active_turn_id=entry["id"])
    client = ChatClient(store, tmp_path)
    assert not client.status()["online"]
    monkeypatch.setattr(client, "_start_if_needed", lambda: None)
    monkeypatch.setattr(chat_service, "_REQUEST_SECONDS", 0.05)
    with pytest.raises(ChatUnavailable, match="not sent"):
        client.request("interrupt", "agy-lead", expected_turn_id=entry["id"])
    with store._conn() as conn:
        assert not conn.execute("SELECT * FROM chat_requests").fetchall()
    assert store.list_chat_messages("agy-lead")[-1]["status"] == "streaming"


_ACP_CHILD = r"""
import json, sys, time
from pathlib import Path

gate = Path(sys.argv[1])
sid = "agy-acp-thread"

def send(obj):
    print(json.dumps(obj), flush=True)

def read():
    return json.loads(input())

def update(fields):
    send({"method": "session/update", "params": {"sessionId": sid, "update": fields}})

assert read()["method"] == "initialize"
send({"id": 1, "result": {}})
new_req = read()
assert new_req["method"] == "session/new"
send({"id": 2, "result": {"sessionId": sid}})
assert read()["method"] == "session/set_model"
send({"id": 3, "result": {}})
assert read()["method"] == "session/set_mode"
send({"id": 4, "result": {}})
first = read()
assert first["method"] == "session/prompt"
first_id = first["id"]
update({"sessionUpdate": "agent_thought_chunk", "messageId": "t0", "content": {"text": "Initial plan"}})
update({"sessionUpdate": "tool_call", "toolCallId": "c1", "name": "shell", "status": "in_progress"})
update({"sessionUpdate": "agent_message_chunk", "messageId": "m0", "content": {"text": "Before"}})
steer = read()
assert steer["method"] == "session/prompt"
steer_id = steer["id"]
# Real agy acp resolves the preceding session/prompt when accepting a steer while keeping steer_id open.
send({"id": first_id, "result": {"stopReason": "end_turn", "usage": {"thoughtTokens": 10}}})
update({
    "sessionUpdate": "agent_thought_chunk",
    "messageId": "t1",
    "content": {"text": "Incorporating follow-up"},
})
update({"sessionUpdate": "tool_call_update", "toolCallId": "c1", "status": "completed"})
deadline = time.monotonic() + 30
while not gate.exists() and time.monotonic() < deadline:
    time.sleep(0.02)
update({"sessionUpdate": "agent_message_chunk", "messageId": "m1", "content": {"text": "After"}})
send({"id": steer_id, "result": {"stopReason": "end_turn", "usage": {"thoughtTokens": 20}}})
assert not sys.stdin.read()
"""


@pytest.mark.parametrize("stop_mid_turn", [False, True])
def test_agy_acp_steer_delivers_immediately_streams_thoughts_and_survives_stop(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stop_mid_turn: bool
):
    child = tmp_path / "acp_provider.py"
    gate = tmp_path / "release_steer"
    child.write_text(_ACP_CHILD, encoding="utf8")
    monkeypatch.setattr(chat_harness, "discover_cli_binaries", lambda: {"agy": sys.executable})
    real_popen = chat_harness.subprocess.Popen

    def fake_popen(cmd, *args, **kwargs):
        assert cmd[1:3] == ["acp", "--process-per-session"]
        return real_popen([sys.executable, str(child), str(gate)], *args, **kwargs)

    monkeypatch.setattr(chat_harness.subprocess, "Popen", fake_popen)
    store = OpsStore(tmp_path / "ops.sqlite", pool_root=tmp_path / "pool")
    coordinator = LeadChatCoordinator(store, workdir=tmp_path, steer_peers=True, agy_acp=True)
    lid = "agy-lead"
    try:
        first = coordinator.send_user_message(lid, "start")
        turn_id = first["assistant_message"]["id"]
        wait_for(coordinator, lid, "native_session_id", "agy-acp-thread")
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if store.list_chat_messages(lid)[1]["content"] == "Before":
                break
            time.sleep(0.02)
        steer = coordinator.send_user_message(lid, "follow-up")
        steer_id = steer["user_message"]["id"]
        assert not steer["queued"] and steer["user_message"]["delivery"] == "pending"

        # While steer_id's RPC is STILL open (gate file absent), verify immediate delivery and thoughts.
        deadline = time.monotonic() + 30
        mid_msgs = []
        while time.monotonic() < deadline:
            mid_msgs = store.list_chat_messages(lid)
            if (
                len(mid_msgs) == 4
                and mid_msgs[2]["delivery"] == "delivered"
                and "Incorporating follow-up" in mid_msgs[3]["thoughts"]
            ):
                break
            time.sleep(0.02)
        assert len(mid_msgs) == 4, mid_msgs
        assert mid_msgs[1]["status"] == "done"
        assert mid_msgs[1]["content"] == "Before"
        assert mid_msgs[1]["usage"] == {"thoughtTokens": 10}
        assert mid_msgs[2]["id"] == steer_id
        assert mid_msgs[2]["delivery"] == "delivered"
        assert mid_msgs[3]["status"] == "streaming"
        assert "Incorporating follow-up" in mid_msgs[3]["thoughts"]

        if stop_mid_turn:
            assert coordinator.interrupt(lid, expected_turn_id=turn_id)["interrupted"]
            final_msgs = wait_for(coordinator, lid)
            assert final_msgs[2]["delivery"] == "delivered"
            assert final_msgs[3]["status"] == "interrupted"
        else:
            gate.write_text("go", encoding="utf8")
            final_msgs = wait_for(coordinator, lid)
            assert final_msgs[2]["delivery"] == "delivered"
            assert final_msgs[3]["status"] == "done"
            assert final_msgs[3]["content"] == "After"
            assert final_msgs[3]["usage"] == {"thoughtTokens": 20}
    finally:
        gate.write_text("go", encoding="utf8")
        coordinator.interrupt(lid)


def test_code_refresh_waits_for_every_pipe_and_queued_turn(tmp_path, monkeypatch, fake_providers):
    from vibqa.ops import chat_service as service

    client = service.ChatClient(OpsStore(tmp_path / "db/ops.sqlite"), tmp_path)
    stop = threading.Event()
    owner = threading.Thread(target=service.serve, args=(tmp_path, tmp_path, stop), daemon=True)
    monkeypatch.setattr(service, "supports_acp", lambda _: False)
    monkeypatch.setattr(service, "_code_sha", lambda: "original")
    owner.start()
    try:
        for _ in range(200):
            if client.status()["online"]:
                break
            time.sleep(0.02)
        assert client.status()["code_sha"] == "original"
        for lid in ("claude-lead", "codex-lead"):
            client.request("send", lid, text="start")
        client.request("send", "claude-lead", text="later", delivery="queue")
        monkeypatch.setattr(service, "_code_sha", lambda: "updated")
        client.request("send", "claude-lead", text="follow")
        messages = wait_for(client, "claude-lead")
        assert messages[-1]["content"] == "complete"
        assert all(m["status"] == "done" for m in messages)
        assert client.status()["online"]
        client.request("send", "codex-lead", text="follow")
        assert all(m["status"] == "done" for m in wait_for(client, "codex-lead"))
        owner.join(timeout=5)
        assert not owner.is_alive()
        assert not client.status()["online"]
    finally:
        stop.set()
        owner.join(timeout=4)


@pytest.mark.parametrize("exported", [False, True])
def test_idle_owner_hands_unclaimed_request_to_fresh_service(tmp_path, monkeypatch, exported):
    from vibqa.ops import chat_service as service

    store = OpsStore(tmp_path / "db/ops.sqlite")
    client = service.ChatClient(store, tmp_path)
    stop = threading.Event()
    owners = []

    def launch(*args, **kwargs):
        worker = threading.Thread(target=service.serve, args=(tmp_path, tmp_path, stop), daemon=True)
        owners.append(worker)
        worker.start()

    def digest():
        if threading.current_thread() is owners[0]:
            return "old" if exported or not changed else "new"
        return "new" if exported or len(owners) > 1 else "old"

    changed = False
    monkeypatch.setattr(service, "supports_acp", lambda _: False)
    monkeypatch.setattr(service, "_code_sha", digest)
    monkeypatch.setattr(service.subprocess, "Popen", launch)
    launch()
    try:
        for _ in range(200):
            if client.status()["online"]:
                break
            time.sleep(0.02)
        assert client.status()["code_sha"] == "old"
        changed = True
        client.request("reset", "claude-lead")
        assert len(owners) == 2
        assert client.status()["code_sha"] == "new"
        assert len(store.list_chat_messages("claude-lead")) == 1
        with store._conn() as conn:
            assert not conn.execute("SELECT * FROM chat_requests").fetchall()
    finally:
        stop.set()
        for worker in owners:
            worker.join(timeout=4)


def test_legacy_heartbeat_cannot_authorize_replacing_owner(tmp_path, monkeypatch):
    from vibqa.ops import chat_service as service

    store = OpsStore(tmp_path / "ops.sqlite")
    with store._conn() as conn:
        conn.execute("DROP TABLE chat_capabilities")
        conn.execute(
            "CREATE TABLE chat_capabilities(singleton INTEGER PRIMARY KEY, pid INTEGER, steering TEXT)"
        )
        conn.execute("INSERT INTO chat_capabilities VALUES(1,123,'[]')")
        conn.execute("INSERT INTO chat_service VALUES(1,123,?)", (time.time(),))
    client = service.ChatClient(OpsStore(store.db_path), tmp_path)
    monkeypatch.setattr(service.subprocess, "Popen", lambda *a, **kw: pytest.fail("duplicate owner"))
    assert client.status()["code_sha"] is None
    client._start_if_needed()
    with store._conn() as conn:
        conn.execute("INSERT OR REPLACE INTO chat_capabilities VALUES(1,123,'[]')")
        service._advertise(conn, {"claude"}, "new")
        assert conn.execute("SELECT code_sha FROM chat_capabilities").fetchone()[0] == "new"


def test_event_window_drains_backlog_and_keeps_chat_history(tmp_path):
    store = OpsStore(tmp_path / "ops.sqlite")
    msg = store.add_chat_message(lead_id="claude-lead", role="user", content="keep me")
    with store._conn() as conn:
        conn.execute("DROP TRIGGER ops_events_roll")
        with conn:
            conn.execute("BEGIN")
            conn.executemany(
                "INSERT INTO ops_events(id,topic,created_at) VALUES(?,'old','')",
                [(i * 2,) for i in range(2, 2082)],
            )
    store = OpsStore(store.db_path)
    stop = threading.Event()
    with store._conn() as conn:
        conn.execute("BEGIN IMMEDIATE")
        worker = threading.Thread(target=store.drain_old_events, args=(stop,), daemon=True)
        worker.start()
        store.emit_event("concurrent", {}, conn=conn)
        conn.commit()
    worker.join(timeout=5)
    assert not worker.is_alive()
    newest = store.emit_event("final", {})
    events = store.fetch_events_since(0, 3000)
    assert len(events) == 2000
    assert events[0]["id"] == (2082 - 1998) * 2
    assert [e["id"] for e in events[-2:]] == [newest - 1, newest]
    assert store.list_chat_messages("claude-lead") == [msg]


def test_ops_digest_tracks_module_changes_only(tmp_path, monkeypatch):
    from vibqa.ops import chat_service as service

    source = tmp_path / "chat_service.py"
    monkeypatch.setattr(service, "__file__", str(source))
    source.write_text("original")
    before = service._code_sha()
    (tmp_path / "chat.log").write_text("event")
    assert service._code_sha() == before
    helper = tmp_path / "helper.py"
    helper.write_text("helper")
    assert service._code_sha() != before
    helper.unlink()
    assert service._code_sha() == before
    source.write_text("changed")
    assert service._code_sha() != before
