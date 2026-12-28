"""Offline Claude Monitor regression. Run with pytest -q tools/test_claude_monitor.py."""

import sys
import time

import pytest

from vibqa.ops import chat_harness
from vibqa.ops.chat_harness import LeadChatCoordinator
from vibqa.ops.store import OpsStore

LEAD = "claude-lead"
_CLIENT = r"""
import json, sys, time
from pathlib import Path

def send(**data):
    print(json.dumps(data),flush=True)

def request():
    msg = json.loads(input())
    send(**msg, isReplay=True)
    return msg['message']['content'].splitlines()[-1]

def finish(value):
    send(type="stream_event",event={"delta":{"type":"text_delta","text":value}})
    send(type="assistant",message={"content":[{"type":"text","text":value}]})
    send(type="result",result=value)

initial = json.loads(input())
first = initial["message"]["content"]
if first == "resume":
    assert "--resume" in sys.argv
    send(type="user",isReplay=True,uuid="previous",message={"role":"user","content":"old"})
    send(type="result",result="")
    send(type="system",subtype="background_tasks_changed",tasks=[])
    send(type="system",subtype="status",status="requesting")
    send(**initial,isReplay=True)
    send(type="system",subtype="background_tasks_changed",tasks=[{"task_id":"monitor"}])
    finish("working")
    assert request() == "still there?"
    send(type="system",subtype="background_tasks_changed",tasks=[])
    finish("yes")
    assert not sys.stdin.read()
    sys.exit(0)
send(**initial,isReplay=True)
send(type="system",subtype="background_tasks_changed",tasks=[{"task_id":"m1"},{"task_id":"m2"}])
send(type="system",subtype="task_started",task_id="m1",is_backgrounded=True)
send(type="system",subtype="task_notification",task_id="m1",status="completed")
finish("monitoring")
if first == "stop":
    time.sleep(18)
    sys.exit(1)
follow = request()
assert follow == "question", follow
while not Path("continue").exists():
    time.sleep(.02)
finish("answer")
assert request() == "first"
finish("first result")
assert request() == "peer"
finish("peer result")
send(type="system",subtype="background_tasks_changed",tasks=[])
send(type="system",subtype="status",status="requesting")
send(type="system",subtype="background_tasks_changed",tasks=[{"task_id":"m3"}])
finish("renewed")
assert request() == "last"
finish("last result")
send(type="system",subtype="background_tasks_changed",tasks=[])
assert not sys.stdin.read()
"""


def wait_for(store, check):
    until = time.monotonic() + 5
    while time.monotonic() < until:
        rows = store.list_chat_messages(LEAD)
        if check(rows):
            return rows
        time.sleep(0.025)
    pytest.fail(str(rows))


@pytest.fixture
def chat(tmp_path, monkeypatch):
    script = tmp_path / "claude.py"
    script.write_text(_CLIENT, encoding="utf8")
    monkeypatch.setattr(chat_harness, "discover_cli_binaries", lambda: {"claude": sys.executable})
    build = LeadChatCoordinator._build_command

    def cmd(**kwargs):
        args, prompt = build(**kwargs)
        return [sys.executable, str(script), *args[1:]], prompt

    monkeypatch.setattr(LeadChatCoordinator, "_build_command", staticmethod(cmd))
    coordinator = LeadChatCoordinator(
        OpsStore(tmp_path / "ops.sqlite", pool_root=tmp_path / "pool"), workdir=tmp_path
    )
    try:
        yield coordinator
    finally:
        coordinator.interrupt(LEAD)


def test_background_monitor_accepts_followups_and_drains_one_per_result(chat):
    original = chat.send_user_message(LEAD, "start")["assistant_message"]["id"]
    wait_for(chat.store, lambda rows: rows[-1]["content"] == "monitoring")
    assert not chat.send_user_message(LEAD, "question")["queued"]
    wait_for(chat.store, lambda rows: any(m["delivery"] == "delivered" for m in rows))
    assert chat.send_user_message(LEAD, "first", delivery="queue")["queued"]
    assert chat.send_user_message(LEAD, "peer", context={"peer_from": "@agy-lead"})["queued"]
    assert chat.store.list_chat_messages(LEAD)[-2]["status"] == "queued"
    (chat.workdir / "continue").touch()
    wait_for(chat.store, lambda rows: rows[-1]["content"].endswith("renewed"))
    assert chat.store.get_chat_lead(LEAD)["active_turn_id"] != original
    assert not chat.interrupt(LEAD, expected_turn_id=original)["interrupted"]
    assert chat.send_user_message(LEAD, "last", delivery="queue")["queued"]
    wait_for(chat.store, lambda _: chat.store.get_chat_lead(LEAD)["status"] == "idle")
    rows = chat.store.list_chat_messages(LEAD)
    assert [m["content"] for m in rows if m["role"] == "assistant"] == [
        "monitoring",
        "answer",
        "first result",
        "peer result\n\nrenewed",
        "last result",
    ]
    assert [m["content"] for m in rows if m["delivery"] == "delivered"] == [
        "question",
        "first",
        "peer",
        "last",
    ]
    assert all(m["status"] == "done" for m in rows)


def test_stop_after_monitor_result(chat):
    mid = chat.send_user_message(LEAD, "stop")["assistant_message"]["id"]
    wait_for(chat.store, lambda rows: rows[-1]["content"] == "monitoring")
    assert chat.interrupt(LEAD, expected_turn_id=mid)["interrupted"]
    wait_for(chat.store, lambda rows: rows[-1]["status"] == "interrupted")


def test_resumed_cleanup_result_before_initial_replay_keeps_input_open(chat):
    chat.store.update_chat_lead(LEAD, native_session_id="existing-session")
    chat.send_user_message(LEAD, "resume")
    rows = wait_for(chat.store, lambda rows: "working" in rows[-1]["content"])
    assert rows[-1]["content"] == "working"
    assert not chat.send_user_message(LEAD, "still there?")["queued"]
    wait_for(chat.store, lambda _: chat.store.get_chat_lead(LEAD)["status"] == "idle")
    rows = chat.store.list_chat_messages(LEAD)
    assert [m["content"] for m in rows] == ["resume", "working", "still there?", "yes"]
    assert rows[2]["delivery"] == "delivered"
    assert all(m["status"] == "done" for m in rows)


def test_paragraphs_between_claude_updates():
    activity = chat_harness._ClaudeActivity()
    parts = []

    def send(kind, **fields):
        event = {"type": kind, **fields}
        activity.observe(event)
        LeadChatCoordinator._consume_stream_line(
            "claude", event, claude=activity, acc_text=parts, acc_thoughts=[], tool_calls=[], usage={}
        )

    def stream(kind, **fields):
        send("stream_event", event={"type": kind, **fields})

    def block(*chunks):
        stream("content_block_start", content_block={"type": "text", "text": ""})
        for chunk in chunks:
            stream("content_block_delta", delta={"type": "text_delta", "text": chunk})
        send("assistant", message={"content": [{"type": "text", "text": "".join(chunks)}]})
        stream("content_block_stop")

    stream("message_start")
    block("Checking", " the ", "status.")
    send("assistant", message={"content": [{"type": "tool_use", "id": "read"}]})
    stream("message_stop")
    send("user", message={"content": [{"type": "tool_result", "tool_use_id": "read"}]})
    stream("message_start")
    stream("content_block_start", content_block={"type": "thinking"})
    assert "".join(parts) == "Checking the status."
    block("**Gre", "en**", "\n")
    block("One\n", "two\n\n")
    stream("message_stop")
    send("result", result="One\ntwo")
    send("assistant", message={"content": [{"type": "text", "text": "Another update."}]})
    assert "".join(parts) == "Checking the status.\n\n**Green**\n\nOne\ntwo\n\nAnother update."
