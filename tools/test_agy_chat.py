"""ACP prompt lifetimes, session identity and tool continuation without real accounts."""

import json
from io import StringIO

import pytest

from vibqa.ops.agy_chat import AgyTurn


@pytest.mark.parametrize("session", ["", "existing"])
def test_overlapping_prompts_preserve_tool_and_session(tmp_path, session):
    pipe = StringIO()
    output = {"tool_calls": [], "acc_text": [], "usage": {}}
    agy = AgyTurn(pipe, tmp_path, session, "gemini-pro-orchestrator", "first")
    sid = session or "created"

    def reply(key, **result):
        agy.consume({"id": key, "result": result}, output)

    def update(kind, **fields):
        params = {"sessionId": sid, "update": {"sessionUpdate": kind, **fields}}
        agy.consume({"method": "session/update", "params": params}, output)

    agy.start()
    reply(1)
    reply(2, sessionId=sid)
    reply(3)
    assert not agy.ready
    reply(4)
    update("tool_call", toolCallId="call", name="shell", status="in_progress")
    agy.steer("a", "follow-up")
    reply(5, stopReason="end_turn")
    assert not agy.finished
    update("tool_call_update", toolCallId="call", status="completed")
    update("agent_message_chunk", messageId="one", content={"text": "hel"})
    update("agent_message_chunk", messageId="one", content={"text": "lo"})
    update("agent_message_chunk", messageId="two", content={"text": "world"})
    reply("a", stopReason="end_turn", usage={"totalTokens": 50})
    assert agy.finished
    assert output["usage"]["totalTokens"] == 50
    assert "".join(output["acc_text"]) == "hello\n\nworld"
    assert [tool["status"] for tool in output["tool_calls"]] == ["done"]
    requests = [json.loads(line) for line in pipe.getvalue().splitlines()]
    assert [r["method"] for r in requests] == [
        "initialize",
        "session/resume" if session else "session/new",
        "session/set_model",
        "session/set_mode",
        "session/prompt",
        "session/prompt",
    ]
    assert [r["params"]["sessionId"] for r in requests[2:]] == [sid] * 4
    assert requests[-1]["params"]["prompt"][0]["text"] == "follow-up"


def test_resume_never_silently_starts_another_session(tmp_path):
    pipe = StringIO()
    agy = AgyTurn(pipe, tmp_path, "existing", "", "prompt")
    with pytest.raises(RuntimeError, match="different conversation"):
        agy.consume({"id": 2, "result": {"sessionId": "wrong"}}, {})
    assert not pipe.getvalue()


def test_overlapping_prompts_fifo_active_prompt_and_thought_chunks(tmp_path):
    pipe = StringIO()
    output = {"tool_calls": [], "acc_text": [], "acc_thoughts": [], "usage": {}}
    agy = AgyTurn(pipe, tmp_path, "existing", "gemini-pro-orchestrator", "first")

    def reply(key, **result):
        agy.consume({"id": key, "result": result}, output)

    def update(kind, **fields):
        params = {"sessionId": "existing", "update": {"sessionUpdate": kind, **fields}}
        agy.consume({"method": "session/update", "params": params}, output)

    agy.start()
    reply(1)
    reply(2, sessionId="existing")
    reply(3)
    reply(4)
    assert agy.active_prompt == 5
    update("agent_thought_chunk", messageId="t1", content={"text": "plan "})
    update("agent_thought_chunk", messageId="t1", content={"text": "one"})
    update("agent_thought_chunk", messageId="t2", content={"text": "plan two"})
    agy.steer("a", "follow-a")
    agy.steer("bad", "follow-bad")
    agy.discard_prompt("bad")
    agy.steer("b", "follow-b")
    assert agy.active_prompt == 5
    reply(5, stopReason="end_turn")
    assert agy.active_prompt == "a"
    assert not agy.finished
    reply("a", stopReason="end_turn")
    assert agy.active_prompt == "b"
    assert not agy.finished
    reply("b", stopReason="end_turn")
    assert agy.active_prompt is None
    assert agy.finished
    assert "".join(output["acc_thoughts"]) == "plan one\n\nplan two"
