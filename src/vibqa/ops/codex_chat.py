"""One stdio app-server connection per Ops turn. The native thread outlives it."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, TextIO


def _input(text: str) -> list[dict[str, str]]:
    return [{"type": "text", "text": text}]


class CodexTurn:
    def __init__(self, pipe: TextIO, lead: dict[str, Any], cwd: Path, prompt: str):
        self.pipe = pipe
        self.lead = lead
        self.cwd = cwd
        self.prompt = prompt
        self.thread_id = ""
        self.turn_id = ""
        self.finished = False
        self._streamed: set[str] = set()

    def _send(self, method: str, request_id: int | str | None, **params: Any) -> None:
        request: dict[str, Any] = {"method": method, "params": params}
        if request_id is not None:
            request["id"] = request_id
        self.pipe.write(json.dumps(request) + "\n")
        self.pipe.flush()

    def start(self) -> None:
        self._send("initialize", 1, clientInfo={"name": "vibqa_ops", "version": "1.0"})

    def steer(self, key: str, text: str) -> None:
        self._send(
            "turn/steer", key, threadId=self.thread_id, expectedTurnId=self.turn_id, input=_input(text)
        )

    def consume(self, event: dict[str, Any], text: list[str]) -> dict[str, Any] | None:
        """Handle RPC lifecycle and normalize notifications for the shared transcript parser."""
        if "method" not in event:
            if failure := event.get("error"):
                raise RuntimeError(failure.get("message") or str(failure))
            result = event.get("result") or {}
            if event.get("id") == 1:
                self._send("initialized", None)
                params = {"cwd": str(self.cwd), "approvalPolicy": "never", "sandbox": "danger-full-access"}
                if self.lead["model"]:
                    params["model"] = self.lead["model"]
                if sid := self.lead["native_session_id"]:
                    self._send("thread/resume", 2, threadId=sid, **params)
                else:
                    self._send("thread/start", 2, **params)
            elif event.get("id") == 2:
                self.thread_id = result["thread"]["id"]
                self._send(
                    "turn/start",
                    3,
                    threadId=self.thread_id,
                    input=_input(self.prompt),
                    effort=self.lead["effort"] or None,
                )
                return {"type": "thread.started", "thread_id": self.thread_id}
            elif event.get("id") == 3:
                self.turn_id = result["turn"]["id"]
            return None

        method = event["method"]
        params = event.get("params") or {}
        if "id" in event:
            # Never leave a headless turn waiting on an unsupported client interaction.
            raise RuntimeError(f"Codex requested interactive input ({method})")
        if params.get("threadId") != self.thread_id or not self.turn_id:
            return None
        if params.get("turnId", self.turn_id) != self.turn_id:
            return None
        if method == "turn/completed":
            turn = params["turn"]
            if turn["id"] == self.turn_id:
                self.finished = True
                if turn["status"] != "completed":
                    raise RuntimeError((turn.get("error") or {}).get("message") or turn["status"])
        elif method == "thread/tokenUsage/updated":
            return {"type": "turn.completed", "usage": params["tokenUsage"]["total"]}
        elif method == "item/agentMessage/delta":
            key = params["itemId"]
            if key not in self._streamed:
                self._streamed.add(key)
                if text:
                    text.append("\n\n")
            text.append(params["delta"])
        elif method in ("item/started", "item/completed"):
            item = params["item"]
            kind = item["type"]
            if kind == "agentMessage" and item["id"] in self._streamed:
                return None
            return {
                "type": method.replace("/", "."),
                "item": {
                    **item,
                    "type": {
                        "agentMessage": "agent_message",
                        "commandExecution": "command_execution",
                        "mcpToolCall": "mcp_tool_call",
                    }.get(kind, kind),
                    "text": item.get("text") or "\n".join(item.get("summary") or []),
                    "aggregated_output": item.get("aggregatedOutput"),
                },
            }
        return None
