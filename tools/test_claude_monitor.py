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

first = json.loads(input())["message"]["content"]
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
        _, prompt = build(**kwargs)
        return [sys.executable, str(script)], prompt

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
    rows = wait_for(chat.store, lambda rows: chat.store.get_chat_lead(LEAD)["status"] == "idle")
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
