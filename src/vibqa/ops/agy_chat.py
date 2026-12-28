"""Antigravity ACP session with overlapping prompts for live steering."""

from __future__ import annotations

import json
import subprocess
from collections import deque
from pathlib import Path
from typing import Any, TextIO


def supports_acp(exe: str | None) -> bool:
    if not exe:
        return False
    try:
        probe = subprocess.run(
            [exe, "acp", "--help"],
            capture_output=True,
            timeout=3,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    return probe.returncode == 0 and b"--process-per-session" in probe.stdout + probe.stderr


class AgyTurn:
    """A second session/prompt completes the preceding RPC while its tools keep running."""

    def __init__(self, pipe: TextIO, cwd: Path, session: str, model: str, prompt: str):
        self.pipe = pipe
        self.cwd = cwd
        self.session = session
        self.model = model
        self.prompt = prompt
        self.ready = False
        self.prompts: deque[int | str] = deque()
        self.last_message = ""
        self.last_thought = ""

    @property
    def outstanding(self) -> set[int | str]:
        return set(self.prompts)

    @property
    def active_prompt(self) -> int | str | None:
        return self.prompts[0] if self.prompts else None

    @property
    def finished(self) -> bool:
        return self.ready and not self.prompts

    def discard_prompt(self, key: int | str) -> None:
        if key in self.prompts:
            self.prompts.remove(key)

    def _request(self, key: int | str, method: str, **params: Any) -> None:
        request = {"jsonrpc": "2.0", "method": method, "id": key, "params": params}
        self.pipe.write(json.dumps(request) + "\n")
        self.pipe.flush()

    def start(self) -> None:
        self._request(1, "initialize", protocolVersion=1, clientCapabilities={})

    def steer(self, key: int | str, prompt: str) -> None:
        if key not in self.prompts:
            self.prompts.append(key)
        self._request(
            key, "session/prompt", sessionId=self.session, prompt=[{"type": "text", "text": prompt}]
        )

    def consume(self, event: dict[str, Any], output: dict[str, Any]) -> None:
        key = event.get("id")
        if method := event.get("method"):
            if key is not None:
                # No interactive permission UI. Never auto-grant an unexpected provider request.
                error = {"code": -32601, "message": f"Unsupported client method: {method}"}
                self.pipe.write(json.dumps({"jsonrpc": "2.0", "id": key, "error": error}) + "\n")
                self.pipe.flush()
            params = event.get("params") or {}
            if method == "session/update" and params.get("sessionId") == self.session:
                self._update(params.get("update") or {}, output)
            return
        result = event.get("result") or {}
        if error := event.get("error"):
            raise RuntimeError(f"Antigravity ACP: {error.get('message', error)}")
        if key == 1:
            args = {"cwd": str(self.cwd), "mcpServers": []}
            if self.session:
                self._request(2, "session/resume", sessionId=self.session, **args)
            else:
                self._request(2, "session/new", **args)
        elif key == 2:
            if self.session and result.get("sessionId", self.session) != self.session:
                raise RuntimeError("Antigravity resumed a different conversation")
            self.session = self.session or result["sessionId"]
            if self.model:
                self._request(3, "session/set_model", sessionId=self.session, modelId=self.model)
            else:
                self._set_mode()
        elif key == 3:
            self._set_mode()
        elif key == 4:
            self.ready = True
            self.steer(5, self.prompt)
        elif key in self.prompts:
            self.prompts.remove(key)
            if result.get("stopReason") != "end_turn":
                raise RuntimeError(f"Antigravity stopped: {result.get('stopReason')}")
            output["usage"].update(result.get("usage") or {})

    def _set_mode(self) -> None:
        self._request(4, "session/set_mode", sessionId=self.session, modeId="auto")

    def _update(self, update: dict[str, Any], output: dict[str, Any]) -> None:
        kind = update.get("sessionUpdate")
        if kind == "agent_message_chunk":
            text = (update.get("content") or {}).get("text")
            if text:
                mid = update.get("messageId", "")
                parts = output["acc_text"]
                if parts and mid and mid != self.last_message:
                    parts.append("\n\n")
                self.last_message = mid
                parts.append(text)
        elif kind == "agent_thought_chunk":
            text = (update.get("content") or {}).get("text")
            if text:
                mid = update.get("messageId", "")
                parts = output.setdefault("acc_thoughts", [])
                if parts and mid and mid != self.last_thought:
                    parts.append("\n\n")
                self.last_thought = mid
                parts.append(text)
        elif kind in ("tool_call", "tool_call_update"):
            calls = output["tool_calls"]
            cid = update["toolCallId"]
            tool = next((t for t in calls if t["id"] == cid), None)
            if tool is None:
                tool = {
                    "id": cid,
                    "name": update.get("name") or update.get("title") or "tool",
                    "status": "running",
                    "args": "",
                }
                calls.append(tool)
            if args := update.get("rawInput") or update.get("args"):
                tool["args"] = json.dumps(args, ensure_ascii=False)[:240]
            if status := update.get("status"):
                tool["status"] = {"completed": "done", "failed": "error"}.get(status, "running")
