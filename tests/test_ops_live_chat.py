"""Exercise real pipes, process lifetimes and SQLite without starting any provider."""

from __future__ import annotations

import sys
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
def chat(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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
    store = OpsStore(tmp_path / "ops.sqlite", pool_root=tmp_path / "pool")
    coordinator = LeadChatCoordinator(store, workdir=tmp_path)
    yield coordinator
    for lead in store.list_chat_leads():
        coordinator.interrupt(lead["lead_id"])


def wait_for(chat, lid, key="status", value="idle"):
    deadline = time.monotonic() + 8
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
